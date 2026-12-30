import csv
import json
import os
import re
import time
from datetime import datetime
from pathlib import Path
from .history import file_hash


def timestamp():
    return datetime.now().astimezone().isoformat()


class DatasetStore:

    def __init__(self, folder):
        self.folder = Path(folder).resolve()
        self.folder.mkdir(parents=True, exist_ok=True)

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
                "details": metadata or {}
            }

            try:
                with path.open(
                    "x", encoding="utf-8"
                ) as file:
                    json.dump(record, file, indent=4)

                return acquisition_id

            except FileExistsError:
                number += 1

    def path(self, acquisition_id, name):
        if not re.fullmatch(r"[A-Za-z0-9_-]+", name):
            raise ValueError("Invalid measurement filename")

        if not str(acquisition_id).isdigit():
            raise ValueError("Invalid acquisition ID")

        return self.folder / (
            f"{acquisition_id}_{name}.csv"
        )

    def save_trace(self, acquisition_id, name, trace):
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
        return self.path(acquisition_id, name).open(
            "x", newline="", encoding="utf-8"
        )

    def finalize(self, acquisition_id, status, details):
        if status not in [
            "complete", "incomplete", "aborted", "failed"
        ]:
            raise ValueError("Invalid acquisition status")

        path = self.folder / (
            f"{acquisition_id}_metadata.json"
        )

        record = json.loads(
            path.read_text(encoding="utf-8")
        )
        if record.get('status') != 'incomplete' or 'finished_at' in record:
            raise ValueError('Acquisition already finalized; metadata is immutable')

        record["status"] = status
        record["finished_at"] = timestamp()
        record["result"] = details
        record['schema_version'] = 3
        record['files'] = {file.name: file_hash(file)
                           for file in self.folder.glob(f'{acquisition_id}_*.csv')}

        temporary = path.with_suffix(".json.tmp")

        with temporary.open('w', encoding='utf-8') as file:
            json.dump(record, file, indent=4)
            file.flush()
            os.fsync(file.fileno())

        temporary.replace(path)
