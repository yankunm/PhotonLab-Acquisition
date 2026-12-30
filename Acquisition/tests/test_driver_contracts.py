"""Mock C ABI and settings tests; no DLL loaded and no hardware calls."""
import ctypes as c
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from thorlabs import PowerMeter, find_driver
from power_config import apply_power_settings
from photonlab.storage.history import compatibility
from photonlab.instruments.simulated import SimulatedInstrument


class DriverTests(unittest.TestCase):
    def test_driver_discovery_configured(self):
        with tempfile.TemporaryDirectory() as root:
            (Path(root) / 'TLPM_64.dll').touch()
            self.assertEqual(find_driver(root), str(Path(root).resolve()))

    def test_missing_driver_friendly(self):
        with patch('thorlabs.os.environ', {}), patch('thorlabs.DRIVER_PATH', 'X:/nonexistent'):
            with self.assertRaisesRegex(RuntimeError, 'TLPM_64.dll not found'):
                find_driver('X:/nonexistent')

    def test_resource_discovery_signatures(self):
        meter = PowerMeter.__new__(PowerMeter)
        meter.handle = c.c_uint32()
        def find(handle, count):
            count._obj.value = 2
            return 0
        def name(handle, index, buffer):
            buffer.value = ('SIMULATED-' + str(index.value)).encode()
            return 0
        meter.lib = SimpleNamespace(TLPM_findRsrc=find, TLPM_getRsrcName=name)
        self.assertEqual(meter.discover(), ['SIMULATED-0', 'SIMULATED-1'])

    def test_actual_identity_buffers(self):
        meter = PowerMeter.__new__(PowerMeter)
        meter.handle = c.c_uint32()
        def identity(handle, *buffers):
            for buffer, value in zip(buffers, [b'TEST', b'SIMULATED', b'SIM-M', b'TEST-FW']):
                buffer.value = value
            return 0
        def sensor(handle, name, serial, message, kind, subtype, flags):
            name.value, serial.value, message.value = b'TEST-SENSOR', b'SIM-S', b'SIMULATION'
            kind._obj.value = 1
            return 0
        meter.lib = SimpleNamespace(TLPM_identificationQuery=identity, TLPM_getSensorInfo=sensor)
        result = meter.identities()
        self.assertEqual(result['meter_identity']['serial'], 'SIM-M')
        self.assertEqual(result['sensor_identity']['serial'], 'SIM-S')

    def test_identity_required_for_combined_history(self):
        laser, meter = SimulatedInstrument('toptica'), SimulatedInstrument('thorlabs')
        meter.settings.pop('sensor_identity')
        with self.assertRaisesRegex(ValueError, 'identity unavailable'):
            compatibility({'toptica': laser.settings, 'thorlabs': meter.settings}, {'experiment': 'TEST'})

    def test_identity_change_incompatible(self):
        laser, meter = SimulatedInstrument('toptica'), SimulatedInstrument('thorlabs')
        a = compatibility({'toptica': laser.settings, 'thorlabs': meter.read_settings()}, {'experiment': 'TEST'})
        meter.settings['sensor_identity']['serial'] = 'OTHER-SIMULATED-SENSOR'
        b = compatibility({'toptica': laser.settings, 'thorlabs': meter.read_settings()}, {'experiment': 'TEST'})
        self.assertNotEqual(a, b)


class FakeMeter:
    def __init__(self):
        self.writes = []
        self.actual = dict(autorange=1, averaging_count=1, wavelength_nm=1500., range_W=.01)
        def set_wavelength(handle, value):
            self.writes.append('wavelength')
            self.actual['wavelength_nm'] = value.value
            return 0
        self.lib, self.handle = SimpleNamespace(TLPM_setWavelength=set_wavelength), 0

    def read(self, function, dtype, attr):
        return (1000. if attr == 1 else 2000.) if function == 'TLPM_getWavelength' else (.001 if attr == 1 else 1.)

    def check(self, status, operation):
        if status < 0:
            raise RuntimeError(operation)

    def configuration(self):
        return dict(self.actual)

    def set_manual_range(self, value):
        self.writes.append('range')
        self.actual.update(autorange=0, range_W=value)

    def set_autorange(self, value):
        self.writes.append('autorange')
        self.actual['autorange'] = int(value)

    def set_averaging_count(self, value):
        self.writes.append('averaging')
        self.actual['averaging_count'] = value


class SettingsTests(unittest.TestCase):
    def test_all_invalid_values_precede_writes(self):
        base = dict(range_mode='manual', wavelength_nm=1550., averaging_count=10, range_W=.01)
        for changes in [dict(range_W=-1), dict(range_W=float('nan')), dict(wavelength_nm=400),
                        dict(wavelength_nm=float('nan')), dict(averaging_count=0),
                        dict(averaging_count=True), dict(range_mode='bad')]:
            meter = FakeMeter()
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                apply_power_settings(meter, dict(base, **changes))
            self.assertEqual(meter.writes, [])

    def test_valid_writes_read_back(self):
        meter = FakeMeter()
        result = apply_power_settings(meter, dict(range_mode='manual', wavelength_nm=1550., averaging_count=10, range_W=.01))
        self.assertEqual(result['wavelength_nm'], 1550)
        self.assertEqual(result['averaging_count'], 10)

    def test_mismatched_readback_raises(self):
        meter = FakeMeter()
        meter.set_averaging_count = lambda value: None
        with self.assertRaises(RuntimeError):
            apply_power_settings(meter, dict(range_mode='auto', wavelength_nm=1550., averaging_count=10))
