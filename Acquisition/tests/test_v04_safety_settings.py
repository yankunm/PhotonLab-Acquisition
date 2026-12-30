import threading
import time
import unittest
from types import SimpleNamespace
from photonlab.acquisition.worker import InstrumentWorker
from photonlab.instruments.settings import SettingSpec, apply_verified, SettingsApplicationError
from photonlab.instruments.simulated import SimulatedInstrument
from photonlab.instruments.toptica_adapter import TopticaInstrument


class TimeoutSafetyTests(unittest.TestCase):
    def test_optional_laser_settings_do_not_swallow_sdk_timeout(self):
        from laser_controller import LaserController
        from toptica.lasersdk.client import DeviceTimeoutError
        calls = []
        def get(key):
            calls.append(key)
            if key.startswith('laser1:'):
                raise DeviceTimeoutError('Synthetic timeout during configuration')
            return 'SIMULATED'
        laser = LaserController.__new__(LaserController)
        laser.prefix, laser.client = 'laser1:', SimpleNamespace(get=get)
        with self.assertRaises(DeviceTimeoutError):
            laser.configuration()
        self.assertEqual(len(calls), 3)

    def test_visa_timeout_is_not_treated_as_unsupported_feature(self):
        from thorlabs import PowerMeter
        meter = PowerMeter.__new__(PowerMeter)
        with self.assertRaises(TimeoutError):
            meter.check(-1073807339, 'Synthetic VISA read')

    def test_write_timeout_does_not_issue_automatic_followup_reads(self):
        reads = []
        def read():
            reads.append(True)
            return {'a': 1.}
        def write(key, value):
            raise TimeoutError('Synthetic lost reply')
        with self.assertRaises(SettingsApplicationError) as caught:
            apply_verified({'a': 2.}, [SettingSpec('a', 'A')], read, write)
        self.assertEqual(len(reads), 1)
        self.assertTrue(caught.exception.actual['readback_unavailable'])
    def test_sdk_specific_timeout_quarantines_session(self):
        from toptica.lasersdk.client import DeviceTimeoutError
        def fail():
            raise DeviceTimeoutError('Synthetic SDK timeout')
        worker = InstrumentWorker(lambda: SimpleNamespace(read=fail, disconnect=lambda: None, start_scan=lambda: None))
        self.addCleanup(worker.close)
        with self.assertRaises(DeviceTimeoutError):
            worker.call('read')
        self.assertTrue(worker.faulted)
        with self.assertRaisesRegex(RuntimeError, 'quarantined'):
            worker.call('start_scan')

    def test_wrapped_partial_write_error_quarantines_session(self):
        def fail():
            raise SettingsApplicationError('Synthetic failed write', [], {'value': 2}, 'value')
        worker = InstrumentWorker(lambda: SimpleNamespace(apply_settings=fail, disconnect=lambda: None))
        self.addCleanup(worker.close)
        with self.assertRaises(SettingsApplicationError):
            worker.call('apply_settings')
        self.assertTrue(worker.faulted)
    def test_timeout_cancels_queued_scan_and_quarantines_session(self):
        gate, entered, calls = threading.Event(), threading.Event(), []
        def blocked():
            entered.set()
            gate.wait(2)
        device = SimpleNamespace(read=blocked, start_scan=lambda: calls.append('scan'), disconnect=lambda: calls.append('disconnect'))
        worker = InstrumentWorker(lambda: device)
        self.addCleanup(lambda: (gate.set(), worker.close()))
        worker.submit('read')
        self.assertTrue(entered.wait(1))
        with self.assertRaises(TimeoutError):
            worker.call('start_scan', timeout=.01)
        self.assertTrue(worker.faulted)
        with self.assertRaisesRegex(RuntimeError, 'quarantined'):
            worker.call('start_scan')
        gate.set()
        self.assertTrue(worker.close())
        self.assertNotIn('scan', calls)

    def test_running_timeout_is_not_treated_as_cancellation(self):
        gate = threading.Event()
        worker = InstrumentWorker(lambda: SimpleNamespace(read=lambda: gate.wait(2), disconnect=lambda: None))
        self.addCleanup(lambda: (gate.set(), worker.close()))
        with self.assertRaises(TimeoutError):
            worker.call('read', timeout=.01)
        self.assertFalse(worker.close(timeout=.01))
        gate.set()
        self.assertTrue(worker.close())

    def test_disconnect_failure_reported(self):
        def fail():
            raise RuntimeError('Disconnect failed')
        worker = InstrumentWorker(lambda: SimpleNamespace(disconnect=fail))
        self.assertFalse(worker.close())
        self.assertEqual(worker.close_error, 'Disconnect failed')


class SettingsContractTests(unittest.TestCase):
    def test_nonfinite_actual_readback_prevents_every_write(self):
        writes = []
        with self.assertRaises(SettingsApplicationError):
            apply_verified({'a': 2.}, [SettingSpec('a', 'A')], lambda: {'a': float('nan')}, lambda *args: writes.append(args))
        self.assertFalse(writes)
    def test_all_validation_before_any_write(self):
        writes = []
        specs = [SettingSpec('a', 'A', minimum=0, maximum=10), SettingSpec('b', 'B', kind='int', minimum=1, maximum=10)]
        for proposed in [dict(a=3, b=1.5), dict(a=float('nan')), dict(b=True), dict(a=20), {'zero_detector': True}]:
            with self.subTest(proposed=proposed), self.assertRaises(ValueError):
                apply_verified(proposed, specs, lambda: dict(a=1, b=2), lambda *args: writes.append(args))
        self.assertEqual(writes, [])

    def test_partial_application_reports_actual_and_attempted(self):
        actual = dict(a=1., b=1.)
        def write(key, value):
            actual[key] = value
            if key == 'b':
                raise RuntimeError('Reply lost after write')
        with self.assertRaises(SettingsApplicationError) as caught:
            apply_verified(dict(a=2., b=3.), [SettingSpec('a', 'A'), SettingSpec('b', 'B')],
                           lambda: dict(actual), write)
        self.assertEqual(caught.exception.applied, ['a'])
        self.assertEqual(caught.exception.actual['b'], 3.)
        self.assertEqual(caught.exception.attempted, 'b')

    def test_coupled_write_cannot_silently_undo_previous_setting(self):
        actual = dict(a=1., b=1.)
        def write(key, value):
            actual[key] = value
            if key == 'b':
                actual['a'] = 99.
        with self.assertRaises(SettingsApplicationError):
            apply_verified(dict(a=2., b=3.), [SettingSpec('a', 'A'), SettingSpec('b', 'B')], lambda: dict(actual), write)

    def test_simulated_editor_contract_reads_first_and_verifies(self):
        meter = SimulatedInstrument('thorlabs')
        cap = meter.settings_capabilities()
        self.assertTrue(cap['editable'])
        self.assertFalse(any(isinstance(c, tuple) for c in meter.calls))
        result = meter.apply_settings({'averaging_count': 5})
        self.assertEqual(result['actual']['averaging_count'], 5)
        self.assertIn(('write', 'averaging_count', 5), meter.calls)

    def laser(self):
        simulation = SimulatedInstrument('toptica')
        values = simulation.read_settings()
        values.update({'wide-scan:state-txt': 'Disabled', 'wide-scan:state': 0,
                       'wide-scan:progress': 0, 'wide-scan:value-act': 1510., 'wide-scan:remaining-time': 0,
                       'wide-scan:scan-begin': 1510., 'wide-scan:scan-end': 1511.,
                       'wide-scan:continuous-mode': False, 'recorder:state-txt': 'Ready',
                       'recorder:data:recorded-sample-count': 0})
        writes = []
        def write(name, value):
            key = name.removeprefix('laser1:')
            writes.append((key, value))
            values[key] = value
            return 0
        device = SimpleNamespace(configuration=lambda: dict(values), get=lambda key: values[key],
                                 client=SimpleNamespace(set=write), prefix='laser1:')
        laser = TopticaInstrument()
        laser.connected, laser.device = True, device
        return laser, values, writes

    def test_documented_toptica_writes_and_readback(self):
        laser, values, writes = self.laser()
        result = laser.apply_settings({'ctl:wavelength-set': 1510.5})
        self.assertEqual(writes, [('ctl:wavelength-set', 1510.5)])
        self.assertEqual(result['actual']['ctl:wavelength-set'], 1510.5)

    def test_toptica_rejects_limits_unknown_ids_and_coupled_requests(self):
        for proposed in [{'ctl:wavelength-set': 9999}, {'scope:channel1:signal': 123456},
                         {'wide-scan:speed': 1., 'wide-scan:duration': 2.}]:
            laser, values, writes = self.laser()
            with self.subTest(proposed=proposed), self.assertRaises(ValueError):
                laser.apply_settings(proposed)
            self.assertEqual(writes, [])

    def test_active_laser_scan_blocks_edits(self):
        laser, values, writes = self.laser()
        values['wide-scan:state-txt'] = 'Scanning'
        with self.assertRaises(RuntimeError):
            laser.apply_settings({'ctl:wavelength-set': 1510.5})
        self.assertFalse(writes)
