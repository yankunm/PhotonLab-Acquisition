import copy
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import numpy as np
from photonlab.analysis.wavelength import prepare_wavelength
from photonlab.storage.history import compatibility, compatible_record, validate_trace
from photonlab.instruments.simulated import SimulatedInstrument
from photonlab.acquisition.timing import CycleEstimator, timing_signature
from photonlab.acquisition.progress import SeriesProgress
from photonlab import local_config


class WavelengthTests(unittest.TestCase):
    def test_exact_duplicates_mean_signals(self):
        x,y,q = prepare_wavelength([1,1,2,2,3,3], [2,4,6,8,10,12])
        np.testing.assert_array_equal(x,[1,2,3]);np.testing.assert_allclose(y,[3,7,11],rtol=1e-15)
        self.assertEqual(q['duplicate_samples'],3)

    def test_descending_duplicates(self):
        x,y,q=prepare_wavelength([3,3,2,1,1],[12,10,7,4,2])
        np.testing.assert_allclose(y,[3,7,11],rtol=1e-15);self.assertEqual(q['direction'],'descending')

    def test_raw_arrays_unchanged(self):
        x=np.array([1.,1.,2.,3.]);y=np.array([1.,3.,5.,8.]);copy_x=x.copy();copy_y=y.copy()
        prepare_wavelength(x,y);np.testing.assert_array_equal(x,copy_x);np.testing.assert_array_equal(y,copy_y)

    def test_true_return_rejected_before_sort(self):
        with self.assertRaisesRegex(ValueError,'reversal'):
            prepare_wavelength([1,2,3,4,3,2],[1]*6)

    def test_return_to_start_rejected(self):
        with self.assertRaises(ValueError):prepare_wavelength([1,2,3,2,1],[1]*5)

    def test_small_fluctuation_default_is_not_guessed(self):
        with self.assertRaises(ValueError):prepare_wavelength([1,2,1.9999,3],[1]*4)

    def test_bounded_fluctuation_requires_independent_evidence(self):
        with self.assertRaisesRegex(ValueError,'evidence'):prepare_wavelength([1,2,1.9999,3],[1]*4,.001)
        with self.assertRaisesRegex(ValueError,'set-wavelength'):prepare_wavelength([1,2,1.9999,3],[1]*4,.001,'qualified measurement bound')

    def test_qualified_small_fluctuation(self):
        x,y,q=prepare_wavelength([1,2,1.9999,3],[1]*4,.001,'synthetic qualified bound',[1,1.5,2,3])
        self.assertEqual(q['local_reversals'],1);self.assertTrue(np.all(np.diff(x)>0))

    def test_cumulative_drawdown_rejects_small_step_return(self):
        with self.assertRaisesRegex(ValueError,'reversal'):
            prepare_wavelength([1,2,1.9995,1.999,1.9985,3],[1]*6,.001,'synthetic bound',[1,1.2,1.4,1.6,1.8,3])

    def test_false_command_order_rejected(self):
        with self.assertRaisesRegex(ValueError,'Set-wavelength'):
            prepare_wavelength([1,2,1.9999,3],[1]*4,.001,'synthetic bound',[1,2,1,3])

    def test_nonfinite_and_insufficient_unique_rejected(self):
        for x in ([1,1,1],[1,float('nan'),3],[1,1,2]):
            with self.assertRaises(ValueError):prepare_wavelength(x,[1]*len(x))

    def test_extreme_finite_duplicate_means(self):
        _,y,_=prepare_wavelength([1,1,2,3],[1e308,1e308,1e308,1e308])
        self.assertTrue(np.all(np.isfinite(y)))


class CompatibilityTests(unittest.TestCase):
    def setUp(self):
        self.snapshot={n:SimulatedInstrument(n).read_settings() for n in ('toptica','thorlabs')}
        self.classification={'measurement':'explicit synthetic context'}

    def test_unsupported_optional_diagnostic_not_essential(self):
        self.snapshot['thorlabs']['responsivity_A_W']={'error':'unsupported by sensor'}
        expected=compatibility(self.snapshot,self.classification)
        self.assertNotIn('responsivity_A_W',expected['settings']['thorlabs'])

    def test_unknown_essential_names_exact_field(self):
        self.snapshot['thorlabs']['range_W']={'error':'unsupported'}
        with self.assertRaisesRegex(ValueError,'thorlabs.range_W'):compatibility(self.snapshot,self.classification)

    def test_identity_unknown_still_rejected(self):
        self.snapshot['thorlabs']['sensor_identity']={'error':'missing'}
        with self.assertRaisesRegex(ValueError,'identity'):compatibility(self.snapshot,self.classification)

    def test_optional_diagnostic_known_vs_unsupported_matches(self):
        a=compatibility(self.snapshot,self.classification)
        self.snapshot['thorlabs']['responsivity_A_W']={'error':'unsupported'}
        self.assertTrue(compatible_record(a,compatibility(self.snapshot,self.classification)))

    def test_nonfinite_or_text_essential_rejected(self):
        for value in (float('nan'),float('inf'),'unknown',True):
            self.snapshot['thorlabs']['range_W']=value
            with self.assertRaisesRegex(ValueError,'thorlabs.range_W'):compatibility(self.snapshot,self.classification)

    def test_unknown_channel_value_rejected(self):
        self.snapshot['toptica']['recorder:inputs:channel1:signal']='unknown'
        with self.assertRaisesRegex(ValueError,'channel1'):compatibility(self.snapshot,self.classification)

    def test_different_essential_setting_never_matches(self):
        a=compatibility(self.snapshot,self.classification)
        self.snapshot['thorlabs']['range_W']*=2
        self.assertFalse(compatible_record(a,compatibility(self.snapshot,self.classification)))


class TimingTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        p=Path(self.temp.name)
        for key,value in [('CONFIG_DIR',p),('CONFIG_PATH',p/'configuration.json')]:
            q=patch.object(local_config,key,value);q.start();self.addCleanup(q.stop)
        self.snapshot={'toptica':{'wide-scan:scan-begin':1510.,'wide-scan:scan-end':1630.,'wide-scan:speed':5.,'wide-scan:duration':24.}}
        self.estimator=CycleEstimator(timing_signature(self.snapshot,'Combined Wide Scan',3,.1))

    def test_comparable_full_cycle_reference(self):self.assertEqual(self.estimator.estimate(24)[0],42.)

    def test_other_configuration_not_hardcoded(self):
        self.snapshot['toptica']['wide-scan:scan-end']=1511.
        model=CycleEstimator(timing_signature(self.snapshot,'Combined Wide Scan',3,.1))
        self.assertNotEqual(model.estimate(.2)[0],42.)

    def test_success_only_persistent_history(self):
        self.estimator.observe(54,'failed');self.assertEqual(self.estimator.estimate(24)[0],42.)
        self.estimator.observe(40);self.estimator.observe(44);self.assertEqual(self.estimator.estimate(24)[0],42.)
        self.estimator.observe(48);self.estimator.observe(500);self.assertEqual(self.estimator.estimate(24)[0],44.)

    def test_failed_cycle_excluded_from_series_average(self):
        now=[0.];p=SeriesProgress(2,42,lambda:now[0]);now[0]=54;p.finalized('failed');self.assertFalse(p.cycles)

    def test_device_phase_remaining_is_lower_bound_with_finalization(self):
        now=[0.];p=SeriesProgress(1,42,lambda:now[0]);now[0]=40;p.device_remaining=10
        self.assertGreater(p.snapshot()['remaining'],10)

    def test_overrun_is_explicit_not_zero_countdown(self):
        now=[0.];p=SeriesProgress(1,42,lambda:now[0]);now[0]=45
        self.assertIsNone(p.snapshot()['remaining']);self.assertTrue(p.snapshot()['overrun'])


class DuplicateAcquisitionTests(unittest.TestCase):
    def setUp(self):
        import tests.test_acquisition as harness
        self.harness=harness.AcquisitionTests(methodName='runTest');self.harness.setUp()
        self.addCleanup(self.harness.doCleanups)

    def test_duplicate_capture_complete_and_history_eligible(self):
        import json
        from photonlab.storage.history import discover
        h=self.harness;device=h.devices['toptica'];original=device.read_wide_scan
        def quantized():
            trace=original();trace['data']['x']=np.round(np.asarray(trace['data']['x'])*50)/50
            trace['data']['x']=trace['data']['x'].tolist();return trace
        device.read_wide_scan=quantized;c=h.coordinator();h.run_scan(c)
        record=json.loads((h.folder/'001_metadata.json').read_text())
        self.assertEqual(record['status'],'complete');self.assertTrue(record['result']['analysis_eligible'])
        self.assertGreater(record['result']['wavelength_qc_diagnostics']['duplicate_samples'],0)
        self.assertEqual(len(discover(h.folder,c.compatibility)[0]),1)

    def test_return_capture_saved_but_convergence_excluded(self):
        import json
        from photonlab.storage.history import discover
        h=self.harness;device=h.devices['toptica'];original=device.read_wide_scan
        def contaminated():
            trace=original()
            for key,values in trace['data'].items():trace['data'][key]=list(values)+list(values[-2:-25:-1])
            return trace
        device.read_wide_scan=contaminated;c=h.coordinator();h.run_scan(c,repetitions=3)
        self.assertEqual(len(list(h.folder.glob('*_metadata.json'))),1)
        record=json.loads((h.folder/'001_metadata.json').read_text())
        self.assertEqual(record['status'],'complete');self.assertFalse(record['result']['analysis_eligible'])
        self.assertFalse(discover(h.folder,c.compatibility)[0]);self.assertTrue(record['files'])


class CommandAxisCoverageTests(unittest.TestCase):
    def trace(self):
        command=np.linspace(100.001,179.996,80000)
        actual=command+np.linspace(0,.2,len(command))
        return {'channels':{'s':{'name':'CTL Set Wavelength','unit':'nm'},'a':{'name':'CTL Wavelength','unit':'nm'},'v':{'name':'Fine In 1','unit':'V'}},
                'data':{'s':command,'a':actual,'v':np.ones(len(command))}}

    def settings(self):return {'wide-scan:scan-begin':100.,'wide-scan:scan-end':180.,'wide-scan:recorder-stepsize':.00101}

    def test_set_axis_proves_forward_despite_actual_tracking_offset(self):
        trace=self.trace();report={};x,y=validate_trace(trace,self.settings(),report)
        self.assertGreater(x[-1],180);self.assertGreater(report['maximum_actual_set_disagreement_nm'],.19)
        self.assertGreater(report['commanded_span_coverage'],.9999)

    def test_command_return_rejected_even_with_monotonic_actual(self):
        trace=self.trace();trace['data']['s'][-20:]=trace['data']['s'][-20:][::-1]
        with self.assertRaisesRegex(ValueError,'set-wavelength'):validate_trace(trace,self.settings())

    def test_truncation_not_hidden_by_measured_offset(self):
        trace=self.trace()
        for key in trace['data']:trace['data'][key]=trace['data'][key][:-100]
        with self.assertRaisesRegex(ValueError,'99.99|coverage'):validate_trace(trace,self.settings())
