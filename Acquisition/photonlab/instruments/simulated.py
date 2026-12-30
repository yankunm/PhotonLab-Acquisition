"""Deterministic offline instruments. Never import or connect vendor transports."""
import copy
import time
import numpy as np
from .registry import InstrumentRegistry


class SimulatedInstrument:
    def __init__(self, name):
        self.name, self.connected, self.calls = name, False, []
        self.scan_started, self.scan_count = None, 0
        self.fail_read, self.stale, self.incomplete, self.change_settings = False, False, False, False
        self.settings = ({
            'firmware': 'SIMULATED', 'controller': 'SIMULATED',
            'ctl:wavelength-set': 1510., 'ctl:wavelength-act': 1510.,
            'ctl:wavelength-min': 1500., 'ctl:wavelength-max': 1640.,
            'wide-scan:speed-min': .01, 'wide-scan:speed-max': 20.,
            'wide-scan:recorder-stepsize-set': .01, 'scope:timescale': 1.,
            'wide-scan:value-unit': 'nm',
            'wide-scan:scan-begin': 1510., 'wide-scan:scan-end': 1511.,
            'wide-scan:speed': 2., 'wide-scan:duration': .5,
            'wide-scan:recorder-stepsize': .01, 'wide-scan:continuous-mode': False,
            'recorder:inputs:channel1:signal': 1, 'recorder:inputs:channel2:signal': 2,
            'recorder:inputs:channelx:signal': 0,
        } if name == 'toptica' else {
            'autorange': 1, 'current_autorange': 1, 'range_W': .01, 'averaging_count': 10,
            'averaging_time_s': .01, 'wavelength_nm': 1510.,
            'responsivity_A_W': .8, 'attenuation': 0., 'analog_slope': 1.,
            'input_filter': 0, 'dark_offset': 0., 'current_range_A': .01,
            'meter_identity': {'model': 'SIMULATED', 'serial': 'SIMULATED-METER'},
            'sensor_identity': {'name': 'SIMULATED', 'serial': 'SIMULATED-SENSOR'}})

    def connect(self):
        self.connected = True
        return self.read_settings()

    def disconnect(self):
        self.connected = False

    def read_settings(self):
        self.calls.append('read_settings')
        result = copy.deepcopy(self.settings)
        result['simulation'] = True
        if self.change_settings and self.scan_count:
            result['wide-scan:speed'] = 3.
        result['verified_at_unix'] = time.time()
        return result

    def settings_capabilities(self):
        from .settings import SettingSpec
        if self.name == 'toptica':
            definitions = [('ctl:wavelength-set', 1500., 1640.), ('wide-scan:scan-begin', 1500., 1640.),
                           ('wide-scan:scan-end', 1500., 1640.), ('wide-scan:speed', .01, 20.),
                           ('wide-scan:duration', .05, 100.), ('wide-scan:recorder-stepsize-set', .000001, 1.),
                           ('scope:timescale', .000001, 1000.)]
            specs = [SettingSpec(key, key, minimum=low, maximum=high, source='SIMULATED') for key, low, high in definitions]
        else:
            specs = [SettingSpec('autorange', 'Power autorange', kind='bool', source='SIMULATED'),
                     SettingSpec('range_W', 'Power range', minimum=.000001, maximum=1., source='SIMULATED'),
                     SettingSpec('averaging_count', 'Averaging count', kind='int', minimum=1, maximum=32767, source='SIMULATED'),
                     SettingSpec('wavelength_nm', 'Wavelength correction', minimum=400., maximum=2000., source='SIMULATED')]
        return dict(actual=self.read_settings(), editable=specs, unavailable={'channels': 'Signal ID enumeration deliberately not guessed'}, hardware_validation='SIMULATION')

    def apply_settings(self, proposed):
        from .settings import apply_verified
        def write(key, value):
            self.calls.append(('write', key, value))
            self.settings[key] = value
            return 0
        return apply_verified(proposed, self.settings_capabilities()['editable'], self.read_settings, write)

    def read(self):
        self.calls.append('read')
        if self.fail_read:
            raise ConnectionError('Simulated connection loss')
        if self.name == 'thorlabs':
            return dict(power_W=2.5e-4, current_A=2e-4, power_timestamp=time.time(), current_timestamp=time.time())
        return dict(wavelength_actual_nm=self.settings['ctl:wavelength-set'], wavelength_set_nm=self.settings['ctl:wavelength-set'], timestamp=time.time())

    def scan_status(self):
        active = self.scan_started is not None and time.monotonic() - self.scan_started < .35
        return {'scan-begin': 1510., 'scan-end': 1511., 'duration': .5,
                'state-txt': 'Scanning' if active else 'Disabled',
                'recorded_samples': 101 if self.scan_count else 0,
                'progress': 50 if active else 100, 'continuous-mode': False, 'value-unit': 'nm'}

    def start_scan(self, supervised=False):
        if not supervised:
            raise RuntimeError('Physical supervision required')
        self.calls.append('start_scan')
        self.scan_started = time.monotonic()
        if not self.stale:
            self.scan_count += 1

    def stop_scan(self):
        self.calls.append('stop_scan')
        self.scan_started = None

    def read_wide_scan(self):
        self.calls.append('read_wide_scan')
        x = np.linspace(1510, 1510.5 if self.incomplete else 1511, 101)
        y = .5 + .1 * np.sin((x - 1510) * 4) + .00001 * self.scan_count
        return {'channels': {'x': {'name': 'CTL Wavelength', 'unit': 'nm'},
                             'y': {'name': 'Fine In 1', 'unit': 'V'},
                             'Y': {'name': 'Internal Power', 'unit': 'mW'}},
                'data': {'x': x.tolist(), 'y': y.tolist(), 'Y': (y * 10).tolist()}}

    def read_signal_display(self):
        self.calls.append('read_signal_display')
        trace = self.read_wide_scan()
        trace['channels']['x'] = {'name': 'Time', 'unit': 's'}
        trace['data']['x'] = np.linspace(0, 1, 101).tolist()
        return trace


def simulated_registry():
    registry = InstrumentRegistry()
    registry.simulation = True
    for name in ('toptica', 'thorlabs'):
        registry.register(name, lambda n=name: SimulatedInstrument(n))
    return registry
