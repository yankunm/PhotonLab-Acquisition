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
    settings = normalized_settings(snapshot)
    raw_settings = stable_settings(snapshot)
    required = ('wide-scan:scan-begin', 'wide-scan:scan-end', 'wide-scan:speed',
                'wide-scan:recorder-stepsize', 'recorder:inputs:channel1:signal',
                'recorder:inputs:channel2:signal', 'recorder:inputs:channelx:signal')
    laser = settings.get('toptica', {})
    missing = [key for key in required if key not in laser or isinstance(laser[key], dict)]
    if missing:
        raise ValueError('Essential compatibility settings unavailable: ' + ', '.join('toptica.' + key for key in missing))
    for key in ('wide-scan:scan-begin', 'wide-scan:scan-end', 'wide-scan:speed', 'wide-scan:recorder-stepsize'):
        if isinstance(laser[key], bool) or not isinstance(laser[key], (float, int)) or not np.isfinite(laser[key]):
            raise ValueError('Invalid/nonfinite actual scan setting: ' + key)
    if laser['wide-scan:speed'] <= 0 or laser['wide-scan:recorder-stepsize'] <= 0 or laser['wide-scan:scan-begin'] == laser['wide-scan:scan-end']:
        raise ValueError('Invalid actual scan range, speed or step')
    for key in ('recorder:inputs:channel1:signal','recorder:inputs:channel2:signal','recorder:inputs:channelx:signal'):
        if isinstance(laser[key],bool) or not isinstance(laser[key],int):
            raise ValueError('Invalid essential compatibility setting: toptica.' + key)
    if not classification or not all(isinstance(v, str) for v in classification.values()) or not any(v.strip() for v in classification.values()):
        raise ValueError('Explicit dataset classification required')
    for name, values in settings.items():
        essential = required if name == 'toptica' else ('autorange', 'range_W', 'averaging_count', 'wavelength_nm')
        for key in essential:
            value = raw_settings.get(name, {}).get(key)
            if value is None or isinstance(value, (dict, bool)) and key != 'autorange':
                raise ValueError(f'Essential compatibility setting unavailable: {name}.{key}')
            if isinstance(value, dict):
                raise ValueError(f'Essential compatibility setting unavailable: {name}.{key}')
        if name == 'thorlabs':
            for key in ('range_W','averaging_count','wavelength_nm'):
                value = values.get(key)
                if isinstance(value,bool) or not isinstance(value,(float,int)) or not np.isfinite(value) or value <= 0:
                    raise ValueError(f'Invalid essential compatibility setting: {name}.{key}')
            if values.get('autorange') not in (0,1,False,True):
                raise ValueError('Invalid essential compatibility setting: thorlabs.autorange')
        # Unsupported optional diagnostics are retained in the raw snapshot, not the fingerprint.
        settings[name] = {key: value for key, value in values.items()
                          if not (isinstance(value, dict) and 'error' in value)}
    if 'thorlabs' in settings:
        meter = settings['thorlabs']
        if not all(isinstance(meter.get(key),dict) and isinstance(meter[key].get('serial'),str) and meter[key]['serial'].strip() for key in ('meter_identity', 'sensor_identity')):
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
    commanded_keys = [k for k,ch in channels.items() if ch == {'name':'CTL Set Wavelength','unit':'nm'}]
    if len(commanded_keys) > 1:
        raise ValueError('Ambiguous set-wavelength channel')
    if commanded_keys:
        commanded = np.asarray(data[commanded_keys[0]],float)
        direction = np.sign(x[-1]-x[0])
        if commanded.shape != x.shape or not np.all(np.isfinite(commanded)) or not direction or np.any(direction*np.diff(commanded)<0):
            raise ValueError('Recorded set-wavelength channel contains return/reversal or invalid samples')
    from photonlab.analysis.wavelength import prepare_wavelength
    x, y, _ = prepare_wavelength(x, y)
    return x, y


def validate_trace(trace, settings, report=None):
    actual_keys = [k for k, ch in trace['channels'].items() if ch == {'name': 'CTL Wavelength', 'unit': 'nm'}]
    if len(actual_keys) != 1:
        raise ValueError('Missing or ambiguous actual wavelength channel')
    actual_key = actual_keys[0]
    actual = np.asarray(trace['data'][actual_key], dtype=float)
    if actual.ndim != 1 or len(actual) < 3:
        raise ValueError('Incomplete actual wavelength channel')
    if (actual[-1]-actual[0]) * (float(settings['wide-scan:scan-end'])-float(settings['wide-scan:scan-begin'])) <= 0:
        raise ValueError('Actual scan direction disagrees with requested forward scan')
    x, y = spectrum(trace)
    low, high = sorted((float(settings['wide-scan:scan-begin']),
                        float(settings['wide-scan:scan-end'])))
    step = abs(float(settings['wide-scan:recorder-stepsize']))
    if not np.all(np.isfinite([step, low, high])) or step <= 0 or high <= low:
        raise ValueError('Invalid native scan range/step')
    floating_tolerance = np.finfo(float).eps * max(1., float(np.max(np.abs(x)))) * 32
    commanded_keys = [k for k,ch in trace['channels'].items() if ch == {'name':'CTL Set Wavelength','unit':'nm'}]
    coverage_axis = x
    tolerance = max(2*step, floating_tolerance)
    coverage_policy = 'actual-only legacy coverage; two recorder increments'
    if commanded_keys:
        commanded = np.asarray(trace['data'][commanded_keys[0]],float)
        direction = np.sign(float(settings['wide-scan:scan-end'])-float(settings['wide-scan:scan-begin']))
        if commanded.shape != actual.shape or not np.all(np.isfinite(commanded)) or np.any(direction*np.diff(commanded)<0):
            raise ValueError('Commanded native scan is not an ordered forward-only trajectory')
        coverage_axis = np.sort(np.unique(commanded))  # command ordering already verified above
        # Recorder sampling need not land on the exact programmed endpoint. Bound both
        # the omitted sample intervals AND relative span; do not extrapolate either axis.
        tolerance = max(5*step, floating_tolerance)
        if (coverage_axis[-1]-coverage_axis[0])/(high-low) < .9999:
            raise ValueError('Recorded set-wavelength span covers less than 99.99% of requested scan')
        if np.max(np.diff(coverage_axis)) > max(4*step,floating_tolerance):
            raise ValueError('Recorded set-wavelength gap too large')
        coverage_policy = 'ordered set axis; endpoint within five recorder increments AND >=99.99% commanded span'
    if coverage_axis[0] > low+tolerance or coverage_axis[-1] < high-tolerance:
        raise ValueError('Native measured wavelength coverage incomplete')
    if coverage_axis[0] < low-tolerance or coverage_axis[-1] > high+tolerance:
        raise ValueError('Native trace extends beyond requested forward scan')
    if np.max(np.diff(x)) > max(4*step,floating_tolerance):
        raise ValueError('Native wavelength gap too large')
    if report is not None:
        report.update(coverage_policy=coverage_policy, measured_range_nm=[float(x[0]),float(x[-1])],
                      forward_axis_range_nm=[float(coverage_axis[0]),float(coverage_axis[-1])],
                      commanded_span_coverage=float((coverage_axis[-1]-coverage_axis[0])/(high-low)))
        if commanded_keys:
            report['maximum_actual_set_disagreement_nm'] = float(np.max(np.abs(actual-commanded)))
            report['warning'] = 'Actual and set wavelengths are distinct readouts; tracking disagreement is recorded, not treated as return contamination or an accuracy calibration.'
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
            if not expected or not compatible_record(record.get('details', {}).get('compatibility'), expected):
                raise ValueError('missing/ambiguous provenance or incompatible settings')
            if bool(record.get('simulation', False)) != bool(expected.get('simulation', False)):
                raise ValueError('simulation provenance differs')
            result = record['result']
            if not isinstance(result, dict):
                raise ValueError('result metadata must be an object')
            if result.get('settings_after') is not None and normalized_settings(result['settings_after']) != expected['settings']:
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


def normalized_settings(snapshot):
    return {name: {key: value for key, value in values.items() if key not in ('responsivity_A_W', 'averaging_time_s', 'current_range_A', 'current_autorange') and not (isinstance(value, dict) and 'error' in value)}
            for name, values in stable_settings(snapshot).items()}


def compatible_record(record, expected):
    if not isinstance(record, dict):
        return False
    normalized = dict(record)
    normalized['settings'] = normalized_settings(record.get('settings', {}))
    return normalized == expected
