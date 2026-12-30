import unittest
from types import SimpleNamespace
from photonlab.instruments.thorlabs_adapter import ThorlabsInstrument
from photonlab.instruments.settings import SettingsApplicationError
from photonlab.instruments.simulated import SimulatedInstrument
from photonlab.analysis.uncertainty import UncertaintyComponent, VoltageCalibration, observed_motion_intervals


class MeterAdapterTests(unittest.TestCase):
    def meter(self):
        simulation = SimulatedInstrument('thorlabs')
        actual = simulation.read_settings()
        actual.update(input_filter=0, current_autorange=1)
        calls = []
        functions = ThorlabsInstrument._setting_functions()
        getters = {definition[1]: key for key, definition in functions.items()}
        limits = {'range_W': (1e-6, 1.), 'current_range_A': (1e-9, .1),
                  'averaging_time_s': (.001, 10.), 'wavelength_nm': (400., 2000.)}
        def read(function, dtype, *args):
            if function == 'TLPM_getDarkOffset':
                return 0.
            key = getters[function]
            attribute = args[0].value if args and hasattr(args[0], 'value') else args[0] if args else 0
            if attribute in (1, 2):
                return limits[key][attribute - 1]
            return actual[key]
        library = SimpleNamespace()
        for key, (setter, _, _, _) in functions.items():
            def write(handle, value, name=key, api=setter):
                calls.append((api, value.value))
                actual[name] = value.value
                return 0
            setattr(library, setter, write)
        device = SimpleNamespace(configuration=lambda: dict(actual), identities=lambda: {
            'meter_identity': actual['meter_identity'], 'sensor_identity': actual['sensor_identity']},
            read=read, lib=library, handle=0, check=lambda status, operation: status)
        meter = ThorlabsInstrument()
        meter.device, meter.connected = device, True
        return meter, actual, calls

    def test_manufacturer_setter_names_and_per_write_readback(self):
        meter, actual, calls = self.meter()
        result = meter.apply_settings({'autorange': False, 'range_W': .1, 'input_filter': True})
        self.assertEqual(calls, [('TLPM_setPowerAutoRange', 0), ('TLPM_setPowerRange', .1), ('TLPM_setInputFilterState', 1)])
        self.assertEqual(result['actual']['range_W'], .1)

    def test_no_write_for_out_of_sensor_range_or_implicit_manual_mode(self):
        meter, actual, calls = self.meter()
        for proposed in ({'wavelength_nm': 99999.}, {'range_W': .1}, {'averaging_count': 3, 'averaging_time_s': .2}, {'responsivity_A_W': 2.}):
            with self.subTest(proposed=proposed), self.assertRaises(ValueError):
                meter.apply_settings(proposed)
        self.assertFalse(calls)

    def test_readback_failure_exposes_partial_state(self):
        meter, actual, calls = self.meter()
        meter.device.lib.TLPM_setPowerRange = lambda *args: 0
        with self.assertRaises(SettingsApplicationError) as caught:
            meter.apply_settings({'autorange': False, 'range_W': .1})
        self.assertEqual(caught.exception.applied, ['autorange'])
        self.assertEqual(caught.exception.actual['autorange'], 0)
        self.assertEqual(caught.exception.actual['range_W'], .01)


class UncertaintyTests(unittest.TestCase):
    def test_calibration_requires_evidence_and_valid_domain(self):
        with self.assertRaises(ValueError):
            VoltageCalibration('', 1., 0., 0., '', (1500, 1600)).convert([1.], [1550.])
        calibration = VoltageCalibration('SYNTHETIC-ONLY', 2., .1, .01, 'synthetic test evidence only', (1500., 1600.))
        self.assertAlmostEqual(calibration.convert([1.], [1550.])[0], 1.8)
        with self.assertRaises(ValueError):
            calibration.convert([1.], [1700.])

    def test_no_uncertainty_component_without_evidence(self):
        with self.assertRaises(ValueError):
            UncertaintyComponent('power', .1, 'W', '')

    def test_host_motion_hints_do_not_claim_precise_cropping(self):
        observations = [dict(read_started_unix_s=float(i), read_finished_unix_s=i + .1,
                             status={'value-act': value}) for i, value in enumerate([1510., 1511., 1510.5])]
        result = observed_motion_intervals(observations, 1510., 1511.)
        self.assertEqual([row['hint'] for row in result], ['forward-trending', 'return-trending'])
        self.assertTrue(all('not a validated' in row['interpretation'] for row in result))
