import ctypes as c
import time
import math
from .settings import SettingSpec, apply_verified
from photonlab.acquisition.worker import uncertain_communication

from thorlabs import PowerMeter
from .base import Instrument, InstrumentInfo, Channel


class ThorlabsInstrument(Instrument):

    def __init__(self):
        self.device = None
        self.connected = False
        self.settings = {}

    def connect(self):
        if self.connected:
            return self.read_settings()

        self.device = PowerMeter()

        try:
            self.device.connect()
            self.connected = True
            return self.read_settings()
        except Exception:
            self.disconnect()
            raise

    def disconnect(self):
        try:
            if self.device is not None:
                self.device.close()
        finally:
            self.device = None
            self.connected = False
            self.settings = {}

    def identity(self):
        actual = self.settings.get('meter_identity', {})
        return InstrumentInfo(
            instrument_id="thorlabs",
            manufacturer="Thorlabs",
            model=actual.get('model', 'unverified until connected'),
            serial=actual.get('serial', ''),
            capabilities=[
                "continuous_read",
                "power",
                "current",
                "configuration"
            ]
        )

    def read_settings(self):
        if not self.connected:
            raise RuntimeError("Power meter not connected")

        result = self.device.configuration()
        try:
            result.update(self.device.identities())
        except Exception as exc:
            if uncertain_communication(exc):
                raise
            result['identity_unavailable'] = str(exc)

        extra = [
            ('current_autorange', 'TLPM_getCurrentAutorange', c.c_uint16),
            ("input_filter",
             "TLPM_getInputFilterState", c.c_uint16),
            ("dark_offset",
             "TLPM_getDarkOffset", c.c_double),
            ("current_range_A",
             "TLPM_getCurrentRange", c.c_double, c.c_int16(0))
        ]

        for name, function, dtype, *args in extra:
            try:
                result[name] = self.device.read(
                    function, dtype, *args
                )
            except Exception as exc:
                if uncertain_communication(exc):
                    raise
                result[name] = {"error": str(exc)}

        result["verified_at_unix"] = time.time()
        self.settings = result
        return result

    def apply_settings(self, settings):
        if not self.connected:
            raise RuntimeError("Power meter not connected")
        specs = self.settings_capabilities()['editable']
        order = ('autorange', 'current_autorange')
        values = {key: settings[key] for key in order if key in settings}
        values.update({key: value for key, value in settings.items() if key not in order})
        def coupled(merged, proposed):
            for key, auto in [('range_W', 'autorange'), ('current_range_A', 'current_autorange')]:
                if key in proposed and merged.get(auto):
                    raise ValueError('Disable the corresponding autorange explicitly before changing ' + key)
            if 'averaging_count' in proposed and 'averaging_time_s' in proposed:
                raise ValueError('Averaging count and time are coupled; apply one at a time')
        functions = self._setting_functions()
        def write(key, value):
            setter, _, dtype, _ = functions[key]
            return self.device.check(getattr(self.device.lib, setter)(self.device.handle, dtype(value)), setter)
        return apply_verified(values, specs, self.read_settings, write, coupled)

    @staticmethod
    def _setting_functions():
        # Signatures verified against manufacturer TLPM.h; attributes 0/1/2 = actual/min/max.
        return {
            'autorange': ('TLPM_setPowerAutoRange', 'TLPM_getPowerAutorange', c.c_uint16, 'bool'),
            'current_autorange': ('TLPM_setCurrentAutoRange', 'TLPM_getCurrentAutorange', c.c_uint16, 'bool'),
            'range_W': ('TLPM_setPowerRange', 'TLPM_getPowerRange', c.c_double, 'float'),
            'current_range_A': ('TLPM_setCurrentRange', 'TLPM_getCurrentRange', c.c_double, 'float'),
            'averaging_count': ('TLPM_setAvgCnt', 'TLPM_getAvgCnt', c.c_int16, 'int'),
            'averaging_time_s': ('TLPM_setAvgTime', 'TLPM_getAvgTime', c.c_double, 'float'),
            'wavelength_nm': ('TLPM_setWavelength', 'TLPM_getWavelength', c.c_double, 'float'),
            'input_filter': ('TLPM_setInputFilterState', 'TLPM_getInputFilterState', c.c_uint16, 'bool'),
        }

    def settings_capabilities(self):
        actual = self.read_settings()
        specs, unavailable = [], {}
        for key, (setter, getter, dtype, kind) in self._setting_functions().items():
            try:
                if not isinstance(actual.get(key), (float, int, bool)) or not math.isfinite(actual[key]):
                    raise ValueError('Actual value unavailable')
                if not hasattr(self.device.lib, setter):
                    raise ValueError('Setter absent from installed driver')
                if kind == 'float':
                    low, high = [self.device.read(getter, c.c_double, attr) for attr in (1, 2)]
                    if not all(math.isfinite(v) for v in (low, high)) or low > high:
                        raise ValueError('Device limits unavailable')
                else:
                    low, high = ((1, 32767) if kind == 'int' else (None, None))
                specs.append(SettingSpec(key, key.replace('_', ' '), kind,
                                         {'range_W': 'W', 'current_range_A': 'A', 'wavelength_nm': 'nm', 'averaging_time_s': 's'}.get(key, ''),
                                         low, high, 'Manufacturer TLPM.h and actual device readback/limits'))
            except Exception as exc:
                if uncertain_communication(exc):
                    raise
                unavailable[key] = str(exc)
        return dict(actual=actual, editable=specs, unavailable=unavailable,
                    hardware_validation='Physical write behavior pending supervised validation')

    def channels(self):
        return [
            Channel("power", "W", "Optical power"),
            Channel("current", "A", "Photodiode current")
        ]

    def read(self):
        if not self.connected:
            raise RuntimeError("Power meter not connected")

        power_time = time.time()
        power = self.device.power()
        power_status = getattr(self.device, 'last_driver_status', 0)
        power_finished = time.time()

        current_time = time.time()
        try:
            current = self.device.current()
            current_status = 'available'
        except Exception as exc:
            if uncertain_communication(exc):
                raise
            current, current_status = float('nan'), 'unavailable: ' + str(exc)
        # Read a condition register, never a clear-on-read event register.
        try:
            condition = self.device.read('TLPM_readRegister', c.c_int16, c.c_int16(9))
            quality = ('questionable power' if condition & 0x0008 else
                       'questionable current' if condition & 0x0002 else
                       'questionable calibration' if condition & 0x0100 else 'no questionable power/current/calibration flag')
        except Exception as exc:
            if uncertain_communication(exc):
                raise
            condition, quality = None, 'quality register unsupported'

        return {
            "power_W": power,
            "current_A": current,
            'current_status': current_status,
            'questionable_condition': condition,
            'measurement_quality': quality,
            'saturation': 'not established by available API',
            "power_timestamp": power_time,
            'power_read_finished_unix_s': power_finished,
            'power_driver_overflow_warning': power_status == 1073481985,
            "current_timestamp": current_time
        }
