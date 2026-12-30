"""Conservative, read-only discovery. Folder names alone are not provenance."""
import csv
import hashlib
import json
from pathlib import Path

import numpy as np


def file_hash(path):
    digest = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(block)
    return digest.hexdigest()


def stable_settings(snapshot):
    """Only declared acquisition configuration, never changing telemetry."""
    laser_keys = (
        'firmware', 'controller', 'wide-scan:scan-begin', 'wide-scan:scan-end',
        'wide-scan:speed', 'wide-scan:recorder-stepsize',
        'wide-scan:continuous-mode', 'recorder:inputs:channel1:signal',
        'recorder:inputs:channel2:signal', 'recorder:inputs:channelx:signal',
    )
    meter_keys = ('autorange', 'range_W', 'averaging_count', 'averaging_time_s',
                  'wavelength_nm', 'responsivity_A_W', 'attenuation',
                  'analog_slope', 'input_filter', 'dark_offset', 'current_range_A')
    result = {}
    for name, values in snapshot.items():
        keys = laser_keys if name == 'toptica' else meter_keys
        result[name] = {key: values[key] for key in keys if key in values}
        if name == 'thorlabs':
            for key in ('meter_identity', 'sensor_identity'):
                if key in values:
                    result[name][key] = values[key]
    return result


def compatibility(snapshot, classification):
    settings = stable_settings(snapshot)
    required = ('wide-scan:scan-begin', 'wide-scan:scan-end', 'wide-scan:speed',
                'wide-scan:recorder-stepsize', 'recorder:inputs:channel1:signal',
                'recorder:inputs:channel2:signal', 'recorder:inputs:channelx:signal')
    laser = settings.get('toptica', {})
    if any(key not in laser or isinstance(laser[key], dict) for key in required):
        raise ValueError('Actual scan/channel settings unavailable; refresh instruments')
    if not classification or not all(isinstance(v, str) for v in classification.values()):
        raise ValueError('Explicit dataset classification required')
    if any(isinstance(value, dict) and 'error' in value for values in settings.values() for value in values.values()):
        raise ValueError('Instrument settings contain unsupported/unknown values')
    if 'thorlabs' in settings:
        meter = settings['thorlabs']
        if not all(meter.get(key, {}).get('serial') for key in ('meter_identity', 'sensor_identity')):
            raise ValueError('Actual meter/sensor identity unavailable; cannot establish compatibility')
    return {'schema': 1, 'classification': classification, 'settings': settings,
            'signal': {'wavelength': 'CTL Wavelength', 'wavelength_unit': 'nm',
                       'signal': 'Fine In 1', 'signal_unit': 'V'},
            'calibration': 'raw_voltage_uncalibrated'}


def spectrum(trace):
    channels, data = trace['channels'], trace['data']
    def key(name, unit):
        keys = [k for k, ch in channels.items() if ch == {'name': name, 'unit': unit}]
        if len(keys) != 1:
            raise ValueError('Unsupported or ambiguous analysis channel: ' + name)
        return keys[0]
    x = np.asarray(data[key('CTL Wavelength', 'nm')], dtype=float)
    y = np.asarray(data[key('Fine In 1', 'V')], dtype=float)
    if x.ndim != 1 or x.shape != y.shape or len(x) < 3:
        raise ValueError('Incomplete spectrum')
    if not np.all(np.isfinite(x)) or not np.all(np.isfinite(y)):
        raise ValueError('Nonfinite spectrum')
    difference = np.diff(x)
    if not (np.all(difference > 0) or np.all(difference < 0)):
        raise ValueError('Native wavelengths must be strictly monotonic; return/duplicate data rejected')
    if x[0] > x[-1]:
        x, y = x[::-1], y[::-1]
    return x, y


def validate_trace(trace, settings):
    x, y = spectrum(trace)
    low, high = sorted((float(settings['wide-scan:scan-begin']),
                        float(settings['wide-scan:scan-end'])))
    step = abs(float(settings['wide-scan:recorder-stepsize']))
    if step <= 0 or high <= low:
        raise ValueError('Invalid native scan range/step')
    tolerance = max(2 * step, 0.005)
    if x[0] > low + tolerance or x[-1] < high - tolerance:
        raise ValueError('Native measured wavelength coverage incomplete')
    if x[0] < low - tolerance or x[-1] > high + tolerance:
        raise ValueError('Native trace extends beyond requested forward scan')
    if np.max(np.diff(x)) > max(4 * step, 0.01):
        raise ValueError('Native wavelength gap too large')
    return x, y


def discover(folder, expected):
    accepted, excluded, seen = [], [], set()
    for path in sorted(Path(folder).glob('*_metadata.json')):
        try:
            record = json.loads(path.read_text(encoding='utf-8'))
            if record.get('schema_version') != 3:
                raise ValueError('legacy or unsupported metadata schema; provenance requires review')
            if record.get('status') != 'complete':
                raise ValueError('not complete')
            if not expected or record.get('details', {}).get('compatibility') != expected:
                raise ValueError('missing/ambiguous provenance or incompatible settings')
            result = record['result']
            if result.get('validation', {}).get('accepted') is not True:
                raise ValueError('native completeness/freshness not validated')
            files = record.get('files', {})
            name = result['native_file']
            if name not in files or not files:
                raise ValueError('missing integrity manifest')
            for filename, checksum in files.items():
                if Path(filename).name != filename:
                    raise ValueError('unsafe manifest filename')
                target = path.parent / filename
                if target.is_symlink() or target.resolve().parent != path.parent.resolve():
                    raise ValueError('external manifest file')
                if file_hash(target) != checksum:
                    raise ValueError('file missing or hash mismatch')
            if files[name] in seen:
                raise ValueError('duplicate native content')
            with (path.parent / name).open(newline='', encoding='utf-8') as stream:
                reader = csv.reader(stream, delimiter=';')
                headers = next(reader)
                rows = np.asarray(list(reader), dtype=float)
            channels = result['native_channels']
            keys = result['native_keys']
            if headers != [f"{channels[k]['name']} ({channels[k]['unit']})" for k in keys]:
                raise ValueError('channel header mismatch')
            if rows.ndim != 2 or rows.shape != (result['native_samples'], len(keys)):
                raise ValueError('file completeness mismatch')
            trace = {'channels': channels, 'data': {k: rows[:, i] for i, k in enumerate(keys)}}
            x, y = validate_trace(trace, expected['settings']['toptica'])
            seen.add(files[name])
            accepted.append({'path': str(path), 'hash': files[name], 'x': x, 'y': y})
        except (ValueError, KeyError, TypeError, OSError, StopIteration) as exc:
            excluded.append({'path': path.name, 'reason': str(exc)})
    return accepted, excluded
