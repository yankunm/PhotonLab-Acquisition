import os
from photonlab.local_config import require_setting
import ctypes as c

DRIVER_PATH = r"C:\Program Files\IVI Foundation\VISA\Win64\Bin"
RESOURCE = None


class PowerMeter:

    def __init__(self, resource=RESOURCE):
        driver_path = require_setting("thorlabs_driver_path")
        resource = resource or require_setting("thorlabs_resource")
        self.dll_dir = os.add_dll_directory(driver_path)
        self.lib = c.WinDLL(os.path.join(driver_path, "TLPM_64.dll"))
        self.resource = resource.encode("ascii") if isinstance(resource, str) else resource
        self.handle = c.c_uint32()
        self.connected = False

    def check(self, status, operation):
        if status < 0:
            raise RuntimeError(f"{operation} failed: {status}")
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
