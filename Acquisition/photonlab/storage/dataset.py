import csv
import json
import os
import re
import time
from datetime import datetime
from pathlib import Path
from .history import file_hash
from photonlab import __version__
import math


def metadata_safe(value, warnings, location='metadata'):
    if isinstance(value, float) and not math.isfinite(value):
        warnings.append(location + ': nonfinite value recorded as null; original CSV preserved')
        return None
    if isinstance(value, dict):
        return {key: metadata_safe(item, warnings, location + '.' + str(key)) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [metadata_safe(item, warnings, location + f'[{index}]') for index, item in enumerate(value)]
    return value


def timestamp():
    return datetime.now().astimezone().isoformat()


class DatasetStore:

    def __init__(self, folder, context=None):
        self.folder = Path(folder).resolve()
        self.folder.mkdir(parents=True, exist_ok=True)
        self.context = context or {}
        self.owned = set()

    def metadata_path(self, acquisition_id):
        if not re.fullmatch(r'[0-9]{1,12}', str(acquisition_id)):
            raise ValueError('Invalid acquisition ID')
        path = self.folder / f'{acquisition_id}_metadata.json'
        if path.is_symlink() or path.resolve().parent != self.folder:
            raise ValueError('External metadata path')
        return path

    def reserve(self, metadata=None):
        numbers = []

        for path in self.folder.iterdir():
            match = re.match(r"^(\d+)_", path.name)
            if match:
                numbers.append(int(match.group(1)))

        number = max(numbers, default=0) + 1

        while True:
            acquisition_id = f"{number:03d}"
            path = self.folder / (
                acquisition_id + "_metadata.json"
            )

            record = {
                "acquisition_id": acquisition_id,
                "created_at": timestamp(),
                "status": "incomplete",
                'schema_version': 4,
                'software_version': __version__,
                'simulation': bool(self.context.get('simulation', False)),
                'processing_configuration': self.context,
                "details": metadata or {}
            }
            warnings = []
            record = metadata_safe(record, warnings)
            if warnings:
                record['serialization_warnings'] = warnings

            try:
                with path.open(
                    "x", encoding="utf-8"
                ) as file:
                    json.dump(record, file, indent=4, allow_nan=False)
                    file.flush()
                    os.fsync(file.fileno())

                self.owned.add(acquisition_id)
                return acquisition_id

            except FileExistsError:
                number += 1

    def path(self, acquisition_id, name):
        if not re.fullmatch(r"[A-Za-z0-9_-]+", name):
            raise ValueError("Invalid measurement filename")

        if not re.fullmatch(r'[0-9]{1,12}', str(acquisition_id)):
            raise ValueError("Invalid acquisition ID")

        return self.folder / (
            f"{acquisition_id}_{name}.csv"
        )

    def save_trace(self, acquisition_id, name, trace):
        if acquisition_id not in self.owned:
            raise ValueError('This store did not reserve the acquisition')
        path = self.path(acquisition_id, name)
        channels = trace["channels"]
        data = trace["data"]
        keys = list(data)

        if not keys:
            raise ValueError("Empty trace")

        lengths = [len(data[k]) for k in keys]

        if len(set(lengths)) != 1 or not lengths[0]:
            raise ValueError("Invalid channel lengths")

        headers = [
            f"{channels[k]['name']} ({channels[k]['unit']})"
            for k in keys
        ]

        with path.open(
            "x", newline="", encoding="utf-8"
        ) as file:
            writer = csv.writer(file, delimiter=";")
            writer.writerow(headers)
            writer.writerows(
                zip(*(data[k] for k in keys))
            )
            file.flush()
            os.fsync(file.fileno())

        return path

    def open_log(self, acquisition_id, name):
        if acquisition_id not in self.owned:
            raise ValueError('This store did not reserve the acquisition')
        return self.path(acquisition_id, name).open(
            "x", newline="", encoding="utf-8"
        )

    def finalize(self, acquisition_id, status, details):
        if status not in [
            "complete", "incomplete", "aborted", "failed"
        ]:
            raise ValueError("Invalid acquisition status")

        path = self.metadata_path(acquisition_id)
        if acquisition_id not in self.owned:
            raise ValueError('This store did not reserve the acquisition; historical records are immutable')

        record = json.loads(
            path.read_text(encoding="utf-8")
        )
        if record.get('status') != 'incomplete' or 'finished_at' in record:
            raise ValueError('Acquisition already finalized; metadata is immutable')

        record["status"] = status
        record["finished_at"] = timestamp()
        record["result"] = details
        record['schema_version'] = 4
        record['files'] = {file.name: file_hash(file)
                           for file in self.folder.glob(f'{acquisition_id}_*.csv')}

        temporary = path.with_suffix(".json.tmp")

        with temporary.open('w', encoding='utf-8') as file:
            warnings = []
            record = metadata_safe(record, warnings)
            if warnings:
                record['serialization_warnings'] = warnings
            json.dump(record, file, indent=4, allow_nan=False)
            file.flush()
            os.fsync(file.fileno())

        temporary.replace(path)
