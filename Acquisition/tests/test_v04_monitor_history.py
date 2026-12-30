import json
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch
from photonlab.acquisition.monitor import monitor
from photonlab.acquisition.worker import InstrumentWorker
from photonlab.instruments.simulated import SimulatedInstrument
from photonlab.storage.history import discover, clear_history_cache
import tests.test_storage as storage_tests


class MonitorGuarantees(unittest.TestCase):
    def test_pause_submits_no_commands_then_resume(self):
        device = SimulatedInstrument('thorlabs')
        worker = InstrumentWorker(lambda: device)
        stop, paused, received = threading.Event(), threading.Event(), threading.Event()
        paused.set()
        self.addCleanup(lambda: (stop.set(), worker.close()))
        def publish(*args):
            received.set()
            stop.set()
        with patch('pathlib.Path.mkdir', side_effect=AssertionError('Monitor created a folder')), patch('builtins.open', side_effect=AssertionError('Monitor opened an experimental file')):
            thread = threading.Thread(target=monitor, args=({'thorlabs': worker}, stop, .01, publish, paused))
            thread.start()
            time.sleep(.08)
            self.assertEqual(device.calls, [])
            paused.clear()
            self.assertTrue(received.wait(1))
            thread.join(1)
        self.assertEqual(device.calls, ['read'])

    def test_one_failure_does_not_stop_other_instrument(self):
        failed, valid = SimulatedInstrument('thorlabs'), SimulatedInstrument('toptica')
        failed.fail_read = True
        workers = {name: InstrumentWorker(lambda d=device: d) for name, device in [('thorlabs', failed), ('toptica', valid)]}
        for worker in workers.values():
            self.addCleanup(worker.close)
        stop, events = threading.Event(), []
        def publish(name, details):
            events.append((name, details))
            if name == 'monitor_scope':
                stop.set()
        monitor(workers, stop, .01, publish)
        self.assertIn('monitor_error', [name for name, _ in events])
        self.assertIn('monitor_scope', [name for name, _ in events])
        self.assertFalse(any(isinstance(call, tuple) or call in ('start_scan', 'stop_scan') for device in (valid, failed) for call in device.calls))


class HistoricalEdgeTests(unittest.TestCase):
    def setUp(self):
        self.helper = storage_tests.StorageTests(methodName='runTest')
        self.helper.setUp()
        self.addCleanup(self.helper.doCleanups)
        self.folder, self.expected = self.helper.folder, self.helper.expected
        clear_history_cache()

    def test_hundreds_of_finalized_records_deduplicate_without_modification(self):
        self.helper.save()
        for _ in range(199):
            self.helper.save()
        before = {p.name: p.stat().st_mtime_ns for p in self.folder.iterdir()}
        accepted, excluded = discover(self.folder, self.expected)
        self.assertEqual(len(accepted), 1)
        self.assertEqual(len(excluded), 199)
        self.assertEqual(before, {p.name: p.stat().st_mtime_ns for p in self.folder.iterdir()})

    def test_two_hundred_distinct_compatible_sweeps_plus_new(self):
        from photonlab.analysis.convergence import SpectralConvergence
        from photonlab.storage.history import spectrum
        for index in range(200):
            self.helper.laser.scan_count = index
            self.helper.save()
        accepted, excluded = discover(self.folder, self.expected)
        self.assertEqual(len(accepted), 200)
        self.assertFalse(excluded)
        analysis = SpectralConvergence()
        self.assertEqual(analysis.extend([(item['x'], item['y']) for item in accepted])['count'], 200)
        self.helper.laser.scan_count = 201
        self.assertEqual(analysis.add(*spectrum(self.helper.laser.read_wide_scan()))['count'], 201)

    def test_corrupt_json_and_nonobject_metadata_are_explained(self):
        self.folder.mkdir()
        for index, value in enumerate(['{', '[]', 'null', '123']):
            (self.folder / f'{index:03d}_metadata.json').write_text(value)
        accepted, excluded = discover(self.folder, self.expected)
        self.assertFalse(accepted)
        self.assertEqual(len(excluded), 4)
        self.assertTrue(all(item['reason'] for item in excluded))

    def test_orphan_file_reported_as_missing_metadata(self):
        self.folder.mkdir()
        (self.folder / '001_TOP TICA.csv').write_text('not scientific data')
        accepted, excluded = discover(self.folder, self.expected)
        self.assertFalse(accepted)
        self.assertIn('missing metadata', excluded[0]['reason'])

    def test_parsing_cache_never_bypasses_hash_reverification(self):
        store, number = self.helper.save()
        self.assertEqual(len(discover(self.folder, self.expected)[0]), 1)
        path = store.path(number, 'TOPTICA_WideScan')
        path.write_bytes(path.read_bytes().replace(b'1510', b'9999', 1))
        self.assertFalse(discover(self.folder, self.expected)[0])

    def test_traversal_and_unowned_finalization_rejected(self):
        store, number = self.helper.save()
        with self.assertRaises(ValueError):
            store.finalize('../outside', 'complete', {})
        with self.assertRaises(ValueError):
            store.finalize('999', 'complete', {})

    def test_finalize_interrupted_keeps_original_incomplete_metadata(self):
        from photonlab.storage.dataset import DatasetStore
        store = DatasetStore(self.folder)
        number = store.reserve()
        with patch('pathlib.Path.replace', side_effect=OSError('disk full / interrupted replace')):
            with self.assertRaises(OSError):
                store.finalize(number, 'complete', {})
        record = json.loads(store.metadata_path(number).read_text())
        self.assertEqual(record['status'], 'incomplete')
        self.assertTrue(store.metadata_path(number).with_suffix('.json.tmp').exists())

    def test_nonfinite_scan_settings_never_establish_compatibility(self):
        from photonlab.storage.history import compatibility, validate_trace
        settings = self.helper.laser.read_settings()
        settings['wide-scan:recorder-stepsize'] = float('nan')
        with self.assertRaises(ValueError):
            compatibility({'toptica': settings}, {'experiment': 'explicit'})
        with self.assertRaises(ValueError):
            validate_trace(self.helper.laser.read_wide_scan(), settings)

    def test_nonfinite_metadata_is_null_with_explicit_warning(self):
        from photonlab.storage.dataset import DatasetStore
        store = DatasetStore(self.folder)
        number = store.reserve({'unknown_uncertainty': float('nan')})
        store.finalize(number, 'failed', {'unknown_current': float('nan')})
        text = store.metadata_path(number).read_text()
        self.assertNotIn('NaN', text)
        record = json.loads(text)
        self.assertIsNone(record['result']['unknown_current'])
        self.assertTrue(record['serialization_warnings'])

    def test_simulation_provenance_is_explicit(self):
        store, number = self.helper.save()
        record = json.loads(store.metadata_path(number).read_text())
        self.assertTrue(record['details']['compatibility']['simulation'])

    def test_changed_mode_or_file_association_is_excluded(self):
        store, number = self.helper.save()
        path = store.metadata_path(number)
        original = json.loads(path.read_text())
        for field, value in [('mode', 'signal_display'), ('native_file', '999_TOP TICA.csv')]:
            record = json.loads(json.dumps(original))
            if field == 'mode':
                record['details'][field] = value
            else:
                record['result'][field] = value
            path.write_text(json.dumps(record))
            self.assertFalse(discover(self.folder, self.expected)[0])
