import time

from laser_controller import LaserController
import math
from .settings import SettingSpec, apply_verified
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
            model=self.settings.get('controller', 'unverified until connected'),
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
        if not self.connected:
            raise RuntimeError('Laser not connected')
        state = self.scan_status()
        if state['state-txt'].strip().lower() != 'disabled':
            raise RuntimeError('Stop the instrument scan before changing settings')
        specs = self.settings_capabilities()['editable']
        def coupled(merged, proposed):
            if not any(key.startswith('wide-scan:') for key in proposed):
                return
            if not all(isinstance(merged.get(key), (int, float)) and math.isfinite(merged[key]) for key in ('wide-scan:scan-begin', 'wide-scan:scan-end')):
                raise ValueError('Actual coupled scan range is unavailable')
            if 'wide-scan:speed' in proposed and 'wide-scan:duration' in proposed:
                raise ValueError('Change speed or duration separately; these are coupled')
            if merged['wide-scan:scan-begin'] == merged['wide-scan:scan-end']:
                raise ValueError('Scan beginning and ending wavelengths must differ')
            span = abs(merged['wide-scan:scan-end'] - merged['wide-scan:scan-begin'])
            if 'wide-scan:duration' in proposed:
                low, high = merged.get('wide-scan:speed-min'), merged.get('wide-scan:speed-max')
                if isinstance(low, (float, int)) and isinstance(high, (float, int)) and low > 0 and not span / high <= proposed['wide-scan:duration'] <= span / low:
                    raise ValueError('Duration incompatible with proposed range and supported speed limits')
            step = merged.get('wide-scan:recorder-stepsize-set')
            if isinstance(step, (float, int)) and step > span:
                raise ValueError('Recorder step exceeds proposed scan span')
        return apply_verified(settings, specs, self.read_settings,
                              lambda key, value: self.device.client.set(self.device.prefix + key, value), coupled)

    def settings_capabilities(self):
        actual = self.read_settings()
        specs, unavailable = [], {}
        def limits(low_key, high_key):
            low, high = actual.get(low_key), actual.get(high_key)
            if all(isinstance(v, (float, int)) and math.isfinite(v) for v in (low, high)) and low < high:
                return float(low), float(high)
            return None
        wavelength = limits('ctl:wavelength-min', 'ctl:wavelength-max')
        speed = limits('wide-scan:speed-min', 'wide-scan:speed-max')
        for key, label, unit, bounds in [
            ('ctl:wavelength-set', 'Set wavelength', 'nm', wavelength),
            ('wide-scan:scan-begin', 'Scan beginning', 'nm', wavelength),
            ('wide-scan:scan-end', 'Scan ending', 'nm', wavelength),
            ('wide-scan:speed', 'Scan speed', 'nm/s', speed),
        ]:
            if bounds and isinstance(actual.get(key), (int, float)) and actual.get('wide-scan:value-unit', 'nm') == 'nm':
                specs.append(SettingSpec(key, label, unit=unit, minimum=bounds[0], maximum=bounds[1], source='TOPTICA SDK CtlT/WideScan; device-reported bounds'))
            else:
                unavailable[key] = 'Actual value or device limits unavailable; read-only'
        if speed:
            begin, end = actual.get('wide-scan:scan-begin'), actual.get('wide-scan:scan-end')
            span = abs(end - begin) if isinstance(begin, (float, int)) and isinstance(end, (float, int)) else 0
            if span > 0 and speed[0] > 0 and isinstance(actual.get('wide-scan:duration'), (float, int)):
                specs.append(SettingSpec('wide-scan:duration', 'Scan duration (coupled to speed)', unit='s',
                                         minimum=span / speed[1], maximum=span / speed[0], source='SDK WideScan mutable duration; span/speed bounds'))
        for key, label, unit in [('wide-scan:recorder-stepsize-set', 'Requested recorder step', 'nm'),
                                 ('scope:timescale', 'Signal Display timescale', 'native units')]:
            if 'stepsize' in key and actual.get('wide-scan:value-unit') != 'nm':
                unavailable[key] = 'Recorder step unit is not verified as nm; read-only'
                continue
            if isinstance(actual.get(key), (float, int)) and math.isfinite(actual[key]):
                begin, end = actual.get('wide-scan:scan-begin'), actual.get('wide-scan:scan-end')
                maximum = abs(end - begin) if 'stepsize' in key and isinstance(begin, (float, int)) and isinstance(end, (float, int)) else None
                specs.append(SettingSpec(key, label, unit=unit, minimum=math.nextafter(0., 1.), maximum=maximum,
                                         source='SDK mutable property; positive finite input; device enforces additional limits'))
        for key in ('recorder:inputs:channel1:signal', 'recorder:inputs:channel2:signal',
                    'recorder:inputs:channelx:signal', 'scope:channel1:signal', 'scope:channel2:signal', 'scope:channelx:xy-signal'):
            unavailable[key] = 'Mutable API exists, but authoritative signal-ID choices are unavailable; read-only rather than guessing IDs'
        return dict(actual=actual, editable=specs, unavailable=unavailable,
                    hardware_validation='All physical writes pending supervised validation')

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
        parameters.append('value-act')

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
