import json
import tempfile
import threading
import time
import unittest
from pathlib import Path
from photonlab.acquisition.worker import InstrumentWorker
from photonlab.acquisition.coordinator import AcquisitionCoordinator
from photonlab.acquisition.monitor import monitor
from photonlab.acquisition.progress import SeriesProgress, hms
from photonlab.acquisition.settling import wait_until_stable
from photonlab.acquisition.recorder import ContinuousRecorder
from photonlab.storage.dataset import DatasetStore
from photonlab.storage.history import compatibility, discover
from photonlab.instruments.simulated import SimulatedInstrument


class AcquisitionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.folder = Path(self.temp.name) / 'output'
        self.devices, self.workers = {}, {}
        for name in ('toptica', 'thorlabs'):
            device = SimulatedInstrument(name)
            self.devices[name] = device
            worker = InstrumentWorker(lambda d=device: d)
            worker.call('connect')
            self.workers[name] = worker
            self.addCleanup(worker.close)

    def coordinator(self, callback=None, combined=False):
        workers = self.workers if combined else {'toptica': self.workers['toptica']}
        expected = compatibility({name: worker.call('read_settings') for name, worker in workers.items()},
                                 dict(experiment='SIMULATION', subcategory='', measurement='test'))
        return AcquisitionCoordinator(workers, DatasetStore(self.folder), callback, expected)

    def run_scan(self, coordinator, **kwargs):
        coordinator.run_wide_scan(settling_seconds=0, settling_timeout=1, supervised=True, **kwargs)

    def test_finalization_precedes_analysis(self):
        events = []
        def callback(name, details):
            events.append(name)
            if name == 'sweep_saved':
                record = json.loads((self.folder / '001_metadata.json').read_text())
                self.assertEqual(record['status'], 'complete')
                self.assertTrue(record['files'])
        c = self.coordinator(callback)
        self.run_scan(c)
        self.assertLess(events.index('sweep_saved'), events.index('sweep_finished'))
        self.assertEqual(len(discover(self.folder, c.compatibility)[0]), 1)

    def test_combined_scan(self):
        c = self.coordinator(combined=True)
        self.run_scan(c)
        record = json.loads((self.folder / '001_metadata.json').read_text())
        self.assertEqual(record['status'], 'complete')
        self.assertGreater(record['result']['thorlabs']['samples'], 0)
        self.assertEqual(len(record['files']), 2)

    def test_no_supervision_no_scan(self):
        with self.assertRaises(RuntimeError):
            self.coordinator().run_wide_scan()
        self.assertNotIn('start_scan', self.devices['toptica'].calls)

    def test_graceful_stop_finishes_one(self):
        c = self.coordinator()
        c.on_event = lambda name, data: c.request_stop() if name == 'scan_progress' else None
        self.run_scan(c, repetitions=3)
        records = list(self.folder.glob('*_metadata.json'))
        self.assertEqual(len(records), 1)
        self.assertEqual(json.loads(records[0].read_text())['status'], 'complete')

    def test_abort_stops_scan_and_excludes(self):
        c = self.coordinator()
        c.on_event = lambda name, data: c.request_abort() if name == 'scan_progress' else None
        self.run_scan(c)
        self.assertIn('stop_scan', self.devices['toptica'].calls)
        self.assertEqual(json.loads((self.folder / '001_metadata.json').read_text())['status'], 'aborted')
        self.assertFalse(discover(self.folder, c.compatibility)[0])

    def test_incomplete_trace_preserved_with_separate_qc(self):
        self.devices['toptica'].incomplete = True
        c = self.coordinator()
        self.run_scan(c)
        self.assertTrue((self.folder / '001_TOPTICA_WideScan.csv').exists())
        record = json.loads((self.folder / '001_metadata.json').read_text())
        self.assertEqual(record['status'], 'complete')
        self.assertFalse(record['result']['analysis_eligible'])
        self.assertFalse(record['result']['scientific_qc']['accepted'])

    def test_stale_recorder_rejected(self):
        self.devices['toptica'].scan_count = 1
        self.devices['toptica'].stale = True
        self.run_scan(self.coordinator())
        record = json.loads((self.folder / '001_metadata.json').read_text())
        self.assertEqual(record['status'], 'failed')
        self.assertIn('freshness', record['result']['error'])

    def test_changed_settings_failed(self):
        self.devices['toptica'].change_settings = True
        self.run_scan(self.coordinator())
        self.assertEqual(json.loads((self.folder / '001_metadata.json').read_text())['status'], 'failed')

    def test_changed_settings_before_scan_no_files(self):
        c = self.coordinator()
        self.devices['toptica'].settings['wide-scan:speed'] = 20
        with self.assertRaises(RuntimeError):
            self.run_scan(c)
        self.assertFalse(list(self.folder.iterdir()))

    def test_monitor_readonly_each_instrument_and_both(self):
        for selected in [('toptica',), ('thorlabs',), ('toptica', 'thorlabs')]:
            with self.subTest(selected=selected):
                stopped, events = threading.Event(), []
                for device in self.devices.values():
                    device.calls.clear()
                def publish(name, details):
                    events.append(name)
                    if len(events) >= (3 if len(selected) == 2 else (2 if selected[0] == 'toptica' else 1)):
                        stopped.set()
                monitor({name: self.workers[name] for name in selected}, stopped, .01, publish)
                self.assertIn('monitor_sample', events)
                self.assertFalse(self.folder.exists())
                self.assertFalse(any('start_scan' in d.calls for d in self.devices.values()))

    def test_monitor_connection_failure(self):
        self.devices['thorlabs'].fail_read = True
        with self.assertRaises(ConnectionError):
            monitor({'thorlabs': self.workers['thorlabs']}, threading.Event(), .01, lambda *args: None)

    def test_worker_closed_rejects_calls(self):
        self.assertTrue(self.workers['toptica'].close())
        with self.assertRaises(RuntimeError):
            self.workers['toptica'].call('read')

    def test_worker_serializes_concurrent_reads(self):
        futures = [self.workers['thorlabs'].submit('read') for _ in range(20)]
        self.assertTrue(all('power_W' in f.result(1) for f in futures))

    def test_recorder_failure_metadata(self):
        self.devices['thorlabs'].fail_read = True
        self.run_scan(self.coordinator(combined=True))
        self.assertEqual(json.loads((self.folder / '001_metadata.json').read_text())['status'], 'failed')

    def test_settling_timeout(self):
        with self.assertRaises(TimeoutError):
            wait_until_stable(lambda: 1, 2, .01, timeout=.01, interval=.001)

    def test_settling_cancel(self):
        with self.assertRaises(InterruptedError):
            wait_until_stable(lambda: 1, 1, .01, cancelled=lambda: True)


    def test_stop_during_pre_scan_event_never_starts_scan(self):
        coordinator = self.coordinator()
        coordinator.on_event = lambda event, details: coordinator.request_stop() if event == 'sweep_started' else None
        self.run_scan(coordinator)
        self.assertNotIn('start_scan', self.devices['toptica'].calls)
        self.assertEqual(json.loads((self.folder / '001_metadata.json').read_text())['status'], 'incomplete')

    def test_stop_during_old_recorder_retrieval_never_starts_scan(self):
        device = self.devices['toptica']
        device.scan_count = 1
        original = device.read_wide_scan
        coordinator = self.coordinator()
        def retrieve():
            coordinator.request_stop()
            return original()
        device.read_wide_scan = retrieve
        self.run_scan(coordinator)
        self.assertNotIn('start_scan', device.calls)
        self.assertFalse(list(self.folder.glob('*_metadata.json')))


class ProgressTests(unittest.TestCase):
    def test_observed_full_cycle_refines_eta(self):
        now = [0.]
        p = SeriesProgress(3, 10, clock=lambda: now[0])
        self.assertEqual(p.snapshot()['remaining'], 30)
        now[0] = 20  # includes settling, return, retrieval and saving
        p.finalized('complete')
        self.assertEqual(p.snapshot()['remaining'], 40)
        now[0] = 25
        self.assertEqual(p.snapshot()['remaining'], 35)
        self.assertEqual(p.snapshot()['estimated_total'], 60)

    def test_failed_does_not_increment(self):
        p = SeriesProgress(2)
        p.finalized('failed')
        self.assertEqual(p.completed, 0)
        self.assertEqual(p.status, 'failed')

    def test_format(self):
        self.assertEqual(hms(3661), '01:01:01')
        self.assertEqual(hms(None), 'unknown')
        self.assertEqual(hms(-20), '00:00:00')
