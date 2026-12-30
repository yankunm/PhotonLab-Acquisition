import os
from photonlab.local_config import require_setting
import ctypes as c
from pathlib import Path
from photonlab.local_config import get_config
from photonlab.acquisition.worker import uncertain_communication

DRIVER_PATH = r"C:\Program Files\IVI Foundation\VISA\Win64\Bin"
RESOURCE = None


def find_driver(configured=None):
    candidates = [configured, DRIVER_PATH]
    candidates += os.environ.get('PATH', '').split(os.pathsep)
    for candidate in candidates:
        if candidate and (Path(candidate) / 'TLPM_64.dll').is_file():
            return str(Path(candidate).resolve())
    raise RuntimeError('TLPM_64.dll not found. Install the 64-bit Thorlabs Optical Power Monitor driver '
                       'and select its folder in Configuration. TLPMX is a different API and is not substituted.')


class PowerMeter:

    def __init__(self, resource=RESOURCE):
        driver_path = find_driver(get_config().get('thorlabs_driver_path'))
        self.dll_dir = os.add_dll_directory(driver_path)
        try:
            self.lib = c.WinDLL(os.path.join(driver_path, "TLPM_64.dll"))
            self.handle = c.c_uint32()
            self.connected = False
            resource = resource or get_config().get('thorlabs_resource')
            if not resource:
                resources = self.discover()
                if len(resources) != 1:
                    raise RuntimeError(f'Found {len(resources)} power meters. Set thorlabs_resource explicitly in Configuration. '
                                       'Check USB, vendor driver and whether another application owns the meter.')
                resource = resources[0]
            self.resource = resource.encode('ascii') if isinstance(resource, str) else resource
        except Exception:
            self.dll_dir.close()
            self.dll_dir = None
            raise

    def discover(self):
        """TLPM.h resource-manager signatures; no instrument settings written."""
        count = c.c_uint32()
        self.check(self.lib.TLPM_findRsrc(self.handle, c.byref(count)), 'Discover resources')
        resources = []
        for index in range(count.value):
            name = c.create_string_buffer(256)
            self.check(self.lib.TLPM_getRsrcName(self.handle, c.c_uint32(index), name), 'Resource name')
            resources.append(name.value.decode('ascii'))
        return resources

    def identities(self):
        """Read actual identities using documented TLPM.h 256-byte buffers."""
        instrument = [c.create_string_buffer(256) for _ in range(4)]
        sensor = [c.create_string_buffer(256) for _ in range(3)]
        sensor_type, subtype, flags = c.c_int16(), c.c_int16(), c.c_int16()
        self.check(self.lib.TLPM_identificationQuery(self.handle, *instrument), 'Meter identity')
        self.check(self.lib.TLPM_getSensorInfo(self.handle, *sensor, c.byref(sensor_type),
                                             c.byref(subtype), c.byref(flags)), 'Sensor identity')
        text = lambda value: value.value.decode('utf-8', errors='replace')
        return {'meter_identity': dict(zip(('manufacturer', 'model', 'serial', 'firmware'), map(text, instrument))),
                'sensor_identity': dict(name=text(sensor[0]), serial=text(sensor[1]), message=text(sensor[2]),
                                        type=sensor_type.value, subtype=subtype.value, flags=flags.value)}

    def check(self, status, operation):
        self.last_driver_status = status
        # NI-VISA documented VI_ERROR_TMO (0xBFFF0015), before any further query.
        if status == -1073807339:
            raise TimeoutError(operation + ': VISA timeout; instrument execution state is uncertain')
        if status < 0:
            message = ''
            try:
                buffer = c.create_string_buffer(512)
                self.lib.TLPM_errorMessage(self.handle, c.c_int32(status), buffer)
                message = buffer.value.decode('utf-8', errors='replace')
            except Exception:
                pass
            raise RuntimeError(f'{operation} failed ({status}): {message or "Check the device, driver and whether another application owns the instrument"}')
        return status

    def connect(self):
        self.check(
            self.lib.TLPM_init(
                self.resource, 1, 0, c.byref(self.handle)
            ),
            "Connect"
        )
        self.connected = True
        return self

    def close(self):
        if self.connected:
            self.lib.TLPM_close(self.handle)
            self.connected = False
        directory = getattr(self, 'dll_dir', None)
        if directory is not None:
            directory.close()
            self.dll_dir = None

    def __enter__(self):
        return self.connect()

    def __exit__(self, *args):
        self.close()

    def read(self, function, dtype, *args):
        value = dtype()
        status = getattr(self.lib, function)(
            self.handle, *args, c.byref(value)
        )
        self.check(status, function)
        return value.value

    def power(self):
        return self.read("TLPM_measPower", c.c_double)

    def current(self):
        return self.read("TLPM_measCurrent", c.c_double)

    def configuration(self):
        fields = [
            ("autorange", "TLPM_getPowerAutorange", c.c_uint16, ()),
            ("range_W", "TLPM_getPowerRange", c.c_double, (0,)),
            ("averaging_count", "TLPM_getAvgCnt", c.c_int16, ()),
            ("averaging_time_s", "TLPM_getAvgTime", c.c_double, (0,)),
            ("wavelength_nm", "TLPM_getWavelength", c.c_double, (0,)),
            ("responsivity_A_W", "TLPM_getPhotodiodeResponsivity", c.c_double, (0,)),
            ("attenuation", "TLPM_getAttenuation", c.c_double, (0,)),
            ("analog_slope", "TLPM_getAnalogOutputSlope", c.c_double, (0,))
        ]

        result = {}
        for name, function, dtype, args in fields:
            try:
                result[name] = self.read(function, dtype, *args)
            except RuntimeError as e:
                result[name] = {"error": str(e)}
        try:
            buffer = c.create_string_buffer(256)
            self.check(self.lib.TLPM_getCalibrationMsg(self.handle, buffer), 'Calibration message')
            result['calibration_message'] = buffer.value.decode('utf-8', errors='replace')
        except Exception as exc:
            if uncertain_communication(exc):
                raise
            result['calibration_message'] = {'error': str(exc)}
        return result



    def set_autorange(self, enabled):
        self.check(
            self.lib.TLPM_setPowerAutoRange(
                self.handle, c.c_uint16(bool(enabled))
            ),
            "Set autorange"
        )

    def set_manual_range(self, watts):
        if watts <= 0:
            raise ValueError("Range must be positive")
        self.set_autorange(False)
        self.check(
            self.lib.TLPM_setPowerRange(
                self.handle, c.c_double(watts)
            ),
            "Set manual range"
        )
        return self.configuration()

    def set_averaging_count(self, count):
        if not 1 <= count <= 32767:
            raise ValueError("Invalid averaging count")
        self.check(
            self.lib.TLPM_setAvgCnt(
                self.handle, c.c_int16(count)
            ),
            "Set averaging count"
        )
        return self.configuration()


if __name__ == "__main__":
    import json

    with PowerMeter() as meter:
        print(json.dumps(meter.configuration(), indent=4))
        print("Power (W):", meter.power())
        print("Current (A):", meter.current())
