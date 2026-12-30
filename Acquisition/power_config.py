import ctypes as c
import json
import math
from pathlib import Path


def apply_power_settings(meter, config):

    mode = config["range_mode"]
    wavelength = float(config["wavelength_nm"])
    averaging = config["averaging_count"]

    if mode not in ("auto", "manual"):
        raise ValueError("Invalid range mode")

    if type(averaging) is not int or not 1 <= averaging <= 32767:
        raise ValueError("Invalid averaging count")

    def limits(function):
        return [
            meter.read(function, c.c_double, attr)
            for attr in (1, 2)
        ]

    minimum, maximum = limits("TLPM_getWavelength")

    if not minimum <= wavelength <= maximum:
        raise ValueError("Wavelength outside sensor limits")

    target = None
    if mode == 'manual':
        target = float(config['range_W'])
        minimum, maximum = limits('TLPM_getPowerRange')
        if not math.isfinite(target) or not minimum <= target <= maximum:
            raise ValueError('Power range outside supported limits')

    before = meter.configuration()

    if wavelength != before["wavelength_nm"]:
        meter.check(
            meter.lib.TLPM_setWavelength(
                meter.handle, c.c_double(wavelength)
            ),
            "Set wavelength"
        )

    if mode == "manual":
        meter.set_manual_range(target)
    else:
        meter.set_autorange(True)

    meter.set_averaging_count(averaging)

    actual = meter.configuration()

    print("\n=== REQUESTED SETTINGS ===")
    print(json.dumps(config, indent=4))

    print("\n=== ACTUAL SETTINGS ===")
    print(json.dumps(actual, indent=4))

    expected_auto = int(mode == "auto")

    if actual['autorange'] != expected_auto or actual['averaging_count'] != averaging:
        raise RuntimeError('Requested meter settings did not read back correctly')
    if not math.isclose(actual['wavelength_nm'], wavelength, abs_tol=.01):
        raise RuntimeError('Wavelength correction did not read back correctly')

    if mode == "manual":
        if not math.isclose(actual['range_W'], target, rel_tol=1e-5):
            raise RuntimeError('Requested and actual ranges differ')

    return actual


if __name__ == "__main__":
    path = Path(__file__).parent / "config.json"
    if not path.exists():
        path = path.with_name('config.example.json')
    config = json.loads(path.read_text(encoding="utf-8-sig"))

    print("Configuration loaded successfully.")
    print(json.dumps(config["power_meter"], indent=4))
    print("\nDRY RUN: No instrument settings changed.")
