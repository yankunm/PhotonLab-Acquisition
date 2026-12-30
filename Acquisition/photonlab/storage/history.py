"""Conservative, read-only discovery. Folder names alone are not provenance."""
import csv
import hashlib
import json
from collections import OrderedDict
from threading import Lock
from pathlib import Path

import numpy as np


_parsed = OrderedDict()
_cache_lock = Lock()
_cache_bytes = 0
_cache_limit = 256 * 1024 * 1024


def clear_history_cache():
    global _cache_bytes
    with _cache_lock:
        _parsed.clear()
        _cache_bytes = 0


def _load_native(path, result, digest, expected):
    """Only reuse parsing after all on-disk hashes have been verified again."""
    global _cache_bytes
    channels, keys = result['native_channels'], result['native_keys']
    cache_key = (digest, json.dumps(channels, sort_keys=True), tuple(keys), result['native_samples'], json.dumps(expected, sort_keys=True))
    with _cache_lock:
        cached = _parsed.get(cache_key)
        if cached is not None:
            _parsed.move_to_end(cache_key)
            return cached
    with path.open(newline='', encoding='utf-8-sig') as stream:
        headers = next(csv.reader(stream, delimiter=';'))
        if headers != [f"{channels[k]['name']} ({channels[k]['unit']})" for k in keys]:
            raise ValueError('channel header mismatch')
        rows = np.loadtxt(stream, delimiter=';', ndmin=2)
    if rows.shape != (result['native_samples'], len(keys)):
        raise ValueError('file completeness mismatch')
    trace = {'channels': channels, 'data': {key: rows[:, i] for i, key in enumerate(keys)}}
    x, y = validate_trace(trace, expected['settings']['toptica'])
    x, y = x.copy(), y.copy()
    x.flags.writeable = y.flags.writeable = False
    size = x.nbytes + y.nbytes
    with _cache_lock:
        if cache_key not in _parsed and size <= _cache_limit:
            while _parsed and _cache_bytes + size > _cache_limit:
                _, (old_x, old_y) = _parsed.popitem(last=False)
                _cache_bytes -= old_x.nbytes + old_y.nbytes
            _parsed[cache_key] = (x, y)
            _cache_bytes += size
    return x, y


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
                  'analog_slope', 'input_filter', 'dark_offset', 'current_range_A', 'current_autorange')
    result = {}
    for name, values in snapshot.items():
        keys = laser_keys if name == 'toptica' else meter_keys
        result[name] = {key: values[key] for key in keys if key in values}
        if name == 'thorlabs':
            for key in ('meter_identity', 'sensor_identity'):
                if key in values:
                    result[name][key] = values[key]
    return result


def confirmation_settings(snapshot, include_setpoint=True):
    result = stable_settings(snapshot)
    if 'toptica' in snapshot:
        laser = result['toptica']
        for key in ('wide-scan:recorder-stepsize-set', 'scope:timescale', 'scope:channel1:signal',
                    'scope:channel2:signal', 'scope:channelx:xy-signal'):
            if key in snapshot['toptica']:
                laser[key] = snapshot['toptica'][key]
        if include_setpoint and 'ctl:wavelength-set' in snapshot['toptica']:
            laser['ctl:wavelength-set'] = snapshot['toptica']['ctl:wavelength-set']
    return result


def compatibility(snapshot, classification):
    settings = stable_settings(snapshot)
    required = ('wide-scan:scan-begin', 'wide-scan:scan-end', 'wide-scan:speed',
                'wide-scan:recorder-stepsize', 'recorder:inputs:channel1:signal',
                'recorder:inputs:channel2:signal', 'recorder:inputs:channelx:signal')
    laser = settings.get('toptica', {})
    if any(key not in laser or isinstance(laser[key], dict) for key in required):
        raise ValueError('Actual scan/channel settings unavailable; refresh instruments')
    for key in ('wide-scan:scan-begin', 'wide-scan:scan-end', 'wide-scan:speed', 'wide-scan:recorder-stepsize'):
        if isinstance(laser[key], bool) or not isinstance(laser[key], (float, int)) or not np.isfinite(laser[key]):
            raise ValueError('Invalid/nonfinite actual scan setting: ' + key)
    if laser['wide-scan:speed'] <= 0 or laser['wide-scan:recorder-stepsize'] <= 0 or laser['wide-scan:scan-begin'] == laser['wide-scan:scan-end']:
        raise ValueError('Invalid actual scan range, speed or step')
    if not classification or not all(isinstance(v, str) for v in classification.values()) or not any(v.strip() for v in classification.values()):
        raise ValueError('Explicit dataset classification required')
    if any(isinstance(value, dict) and 'error' in value for values in settings.values() for value in values.values()):
        raise ValueError('Instrument settings contain unsupported/unknown values')
    if 'thorlabs' in settings:
        meter = settings['thorlabs']
        if not all(meter.get(key, {}).get('serial') for key in ('meter_identity', 'sensor_identity')):
            raise ValueError('Actual meter/sensor identity unavailable; cannot establish compatibility')
    return {'schema': 1, 'classification': classification, 'settings': settings,
            'simulation': any(values.get('simulation', False) is True for values in snapshot.values()),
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
    if not np.all(np.isfinite([step, low, high])) or step <= 0 or high <= low:
        raise ValueError('Invalid native scan range/step')
    floating_tolerance = np.finfo(float).eps * max(1., float(np.max(np.abs(x)))) * 32
    tolerance = max(2 * step, floating_tolerance)
    if x[0] > low + tolerance or x[-1] < high - tolerance:
        raise ValueError('Native measured wavelength coverage incomplete')
    if x[0] < low - tolerance or x[-1] > high + tolerance:
        raise ValueError('Native trace extends beyond requested forward scan')
    if np.max(np.diff(x)) > max(4 * step, floating_tolerance):
        raise ValueError('Native wavelength gap too large')
    return x, y


def discover(folder, expected):
    accepted, excluded, seen = [], [], set()
    metadata = sorted(Path(folder).glob('*metadata.json'))
    metadata_ids = {path.name.removesuffix('_metadata.json') for path in metadata}
    for path in metadata:
        try:
            if path.is_symlink() or path.resolve().parent != Path(folder).resolve():
                raise ValueError('external metadata file')
            record = json.loads(path.read_text(encoding='utf-8'))
            if not isinstance(record, dict):
                raise ValueError('metadata must be an object')
            if record.get('schema_version') not in (3, 4):
                raise ValueError('legacy or unsupported metadata schema; provenance requires review')
            if record.get('status') != 'complete':
                raise ValueError('not complete')
            acquisition_id = record.get('acquisition_id')
            if not isinstance(acquisition_id, str) or not acquisition_id.isascii() or not acquisition_id.isdigit() or path.name != f'{acquisition_id}_metadata.json':
                raise ValueError('metadata acquisition ID/filename association mismatch')
            if record.get('details', {}).get('mode') != 'wide_scan':
                raise ValueError('not a finalized wavelength wide-scan acquisition')
            if not expected or record.get('details', {}).get('compatibility') != expected:
                raise ValueError('missing/ambiguous provenance or incompatible settings')
            if bool(record.get('simulation', False)) != bool(expected.get('simulation', False)):
                raise ValueError('simulation provenance differs')
            result = record['result']
            if not isinstance(result, dict):
                raise ValueError('result metadata must be an object')
            if result.get('settings_after') is not None and stable_settings(result['settings_after']) != expected['settings']:
                raise ValueError('settings after measurement disagree with compatibility provenance')
            if result.get('validation', {}).get('accepted') is not True:
                raise ValueError('native completeness/freshness not validated')
            if not all(result['validation'].get(key) is True for key in ('scan_activation_observed', 'recorder_content_changed', 'native_coverage_checked')):
                raise ValueError('scan activation, recorder freshness or native coverage evidence missing')
            files = record.get('files', {})
            name = result['native_file']
            if name != f'{acquisition_id}_TOPTICA_WideScan.csv':
                raise ValueError('native file/acquisition association mismatch')
            if not isinstance(files, dict):
                raise ValueError('integrity manifest must be an object')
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
            x, y = _load_native(path.parent / name, result, files[name], expected)
            seen.add(files[name])
            accepted.append({'path': str(path), 'hash': files[name], 'x': x, 'y': y})
        except (ValueError, KeyError, TypeError, OSError, StopIteration, AttributeError, IndexError) as exc:
            excluded.append({'path': path.name, 'reason': str(exc)})
    orphan_ids = set()
    for path in sorted(Path(folder).glob('*.csv')):
        acquisition = path.name.split('_', 1)[0]
        if acquisition not in metadata_ids and acquisition not in orphan_ids:
            orphan_ids.add(acquisition)
            excluded.append({'path': path.name, 'reason': 'missing metadata; experimental classification and completeness cannot be inferred'})
    return accepted, excluded
