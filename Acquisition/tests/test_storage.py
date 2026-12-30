import copy
import json
import tempfile
import unittest
from pathlib import Path
from photonlab.storage.dataset import DatasetStore
from photonlab.storage.history import compatibility, discover, validate_trace, stable_settings, file_hash
from photonlab.instruments.simulated import SimulatedInstrument


class StorageTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.folder = Path(self.temp.name) / 'measurements'
        self.laser = SimulatedInstrument('toptica')
        self.expected = compatibility({'toptica': self.laser.read_settings()},
                                      dict(experiment='explicit', subcategory='X', measurement='sample'))

    def save(self, status='complete', expected=None):
        store = DatasetStore(self.folder, context={'simulation': True})
        number = store.reserve({'mode': 'wide_scan', 'compatibility': expected or self.expected})
        trace = self.laser.read_wide_scan()
        store.save_trace(number, 'TOPTICA_WideScan', trace)
        store.finalize(number, status, dict(native_file=f'{number}_TOPTICA_WideScan.csv',
            native_samples=101, native_channels=trace['channels'], native_keys=list(trace['data']),
            validation={'accepted': True, 'scan_activation_observed': True, 'recorder_content_changed': True, 'native_coverage_checked': True}))
        return store, number

    def test_missing_destination_does_not_create(self):
        self.assertEqual(discover(self.folder, self.expected), ([], []))
        self.assertFalse(self.folder.exists())

    def test_complete_roundtrip(self):
        self.save()
        accepted, excluded = discover(self.folder, self.expected)
        self.assertEqual(len(accepted), 1)
        self.assertFalse(excluded)

    def test_deduplication(self):
        self.save()
        self.save()
        accepted, excluded = discover(self.folder, self.expected)
        self.assertEqual(len(accepted), 1)
        self.assertIn('duplicate', excluded[0]['reason'])

    def test_polarization_not_guessed(self):
        other = copy.deepcopy(self.expected)
        other['classification']['subcategory'] = 'Y'
        self.save(expected=other)
        accepted, excluded = discover(self.folder, self.expected)
        self.assertFalse(accepted)
        self.assertIn('provenance', excluded[0]['reason'])

    def test_legacy_excluded(self):
        self.folder.mkdir()
        (self.folder / '001_metadata.json').write_text(json.dumps({'status': 'complete', 'details': {}}))
        self.assertEqual(len(discover(self.folder, self.expected)[1]), 1)

    def test_bad_states(self):
        for status in ['aborted', 'failed', 'incomplete']:
            self.save(status)
        self.assertEqual(len(discover(self.folder, self.expected)[1]), 3)

    def test_hash_and_missing_file(self):
        store, number = self.save()
        path = store.path(number, 'TOPTICA_WideScan')
        path.write_text(path.read_text() + '1;2;3\n')
        self.assertIn('hash mismatch', discover(self.folder, self.expected)[1][0]['reason'])
        path.unlink()
        self.assertEqual(len(discover(self.folder, self.expected)[1]), 1)

    def test_wrong_settings(self):
        self.save()
        expected = copy.deepcopy(self.expected)
        expected['settings']['toptica']['wide-scan:speed'] = 100
        self.assertFalse(discover(self.folder, expected)[0])

    def test_incomplete_native(self):
        self.laser.incomplete = True
        with self.assertRaises(ValueError):
            validate_trace(self.laser.read_wide_scan(), self.laser.settings)

    def test_return_in_trace_rejected(self):
        trace = self.laser.read_wide_scan()
        trace['data']['x'][-1] = 1510.1
        with self.assertRaises(ValueError):
            validate_trace(trace, self.laser.settings)

    def test_unsafe_name_rejected(self):
        store = DatasetStore(self.folder)
        with self.assertRaises(ValueError):
            store.path('001', '../escape')
        with self.assertRaises(ValueError):
            store.path('../001', 'trace')

    def test_no_overwrite_and_reservations(self):
        store, number = self.save()
        with self.assertRaises(FileExistsError):
            store.save_trace(number, 'TOPTICA_WideScan', self.laser.read_wide_scan())
        with self.assertRaises(ValueError):
            store.finalize(number, 'complete', {})
        self.assertEqual(store.reserve(), '002')

    def test_readonly_discovery(self):
        self.save()
        before = {p.name: (p.read_bytes(), p.stat().st_mtime_ns) for p in self.folder.iterdir()}
        discover(self.folder, self.expected)
        self.assertEqual(before, {p.name: (p.read_bytes(), p.stat().st_mtime_ns) for p in self.folder.iterdir()})

    def test_unverified_channels(self):
        settings = self.laser.read_settings()
        settings.pop('recorder:inputs:channelx:signal')
        with self.assertRaises(ValueError):
            compatibility({'toptica': settings}, {'experiment': 'X'})

    def test_dynamic_timestamp_ignored(self):
        a = self.laser.read_settings()
        b = self.laser.read_settings()
        self.assertEqual(stable_settings({'toptica': a}), stable_settings({'toptica': b}))

    def test_manifest_completeness(self):
        self.save()
        path = self.folder / '001_metadata.json'
        record = json.loads(path.read_text())
        record['result']['native_samples'] = 100
        path.write_text(json.dumps(record))
        self.assertIn('completeness', discover(self.folder, self.expected)[1][0]['reason'])
