import time

from laser_controller import LaserController
from .base import Instrument, InstrumentInfo, Channel


class TopticaInstrument(Instrument):

    def __init__(self):
        self.device = None
        self.connected = False
        self.settings = {}

    def connect(self):
        if self.connected:
            return self.read_settings()

        self.device = LaserController()

        try:
            self.device.__enter__()
            self.connected = True
            return self.read_settings()
        except Exception:
            self.disconnect()
            raise

    def disconnect(self):
        try:
            if self.device is not None:
                self.device.__exit__(None, None, None)
        finally:
            self.device = None
            self.connected = False
            self.settings = {}

    def identity(self):
        return InstrumentInfo(
            instrument_id="toptica",
            manufacturer="TOPTICA",
            model="DLC pro",
            capabilities=[
                "continuous_read",
                "wavelength",
                "wide_scan",
                "signal_display",
                "native_recorder",
                "configuration"
            ]
        )

    def read_settings(self):
        if not self.connected:
            raise RuntimeError("Laser not connected")

        self.settings = self.device.configuration()
        self.settings["verified_at_unix"] = time.time()

        return self.settings

    def apply_settings(self, settings):
        raise NotImplementedError(
            "Scan configuration writes require validation"
        )

    def channels(self):
        return [
            Channel("wavelength_set", "nm", "Set wavelength"),
            Channel("wavelength_actual", "nm", "Actual wavelength"),
            Channel("fine_in_1", "V", "External detector voltage"),
            Channel("ctl_power", "mW", "Internal laser power")
        ]

    def read(self):
        if not self.connected:
            raise RuntimeError("Laser not connected")

        return {
            "timestamp": time.time(),
            "wavelength_set_nm":
                self.device.get("ctl:wavelength-set"),
            "wavelength_actual_nm":
                self.device.get("ctl:wavelength-act")
        }

    def read_wide_scan(self):
        return self.device.read_wide_scan()

    def read_signal_display(self):
        return self.device.read_signal_display()

    def scan_status(self):
        parameters = [
            "state",
            "state-txt",
            "progress",
            "remaining-time",
            "scan-begin",
            "scan-end",
            "duration",
            "continuous-mode",
            "value-unit"
        ]

        result = {
            p: self.device.get("wide-scan:" + p)
            for p in parameters
        }

        result["recorder_state"] = self.device.get(
            "recorder:state-txt"
        )

        result["recorded_samples"] = self.device.get(
            "recorder:data:recorded-sample-count"
        )

        return result

    def start_scan(self, supervised=False):
        if not self.connected:
            raise RuntimeError("Laser not connected")

        if not supervised:
            raise RuntimeError(
                "Physical operator supervision required"
            )

        status = self.scan_status()

        if status["state-txt"].strip().lower() != "disabled":
            raise RuntimeError(
                "Unexpected initial scan state"
            )

        if status["continuous-mode"]:
            raise RuntimeError(
                "Continuous mode must be disabled"
            )

        if status["value-unit"] != "nm":
            raise RuntimeError(
                "Expected wavelength scan mode"
            )

        return self.device.client.exec(
            self.device.prefix + "wide-scan:start"
        )

    def stop_scan(self):
        if not self.connected:
            raise RuntimeError("Laser not connected")

        return self.device.client.exec(
            self.device.prefix + "wide-scan:stop"
        )
