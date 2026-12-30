import ctypes as c
import time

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
        return InstrumentInfo(
            instrument_id="thorlabs",
            manufacturer="Thorlabs",
            model="PM100D",
            serial=None,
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
            result['identity_unavailable'] = str(exc)

        extra = [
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
                result[name] = {"error": str(exc)}

        result["verified_at_unix"] = time.time()
        self.settings = result
        return result

    def apply_settings(self, settings):
        from power_config import apply_power_settings

        if not self.connected:
            raise RuntimeError("Power meter not connected")

        try:
            apply_power_settings(
                self.device, settings
            )
        finally:
            self.read_settings()

        return self.settings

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

        current_time = time.time()
        current = self.device.current()

        return {
            "power_W": power,
            "current_A": current,
            "power_timestamp": power_time,
            "current_timestamp": current_time
        }
