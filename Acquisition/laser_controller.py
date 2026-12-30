import time
from photonlab.local_config import require_setting
from photonlab.acquisition.worker import uncertain_communication
from toptica.lasersdk.client import Client, NetworkConnection
from toptica.lasersdk.utils.dlcpro import extract_float_arrays


class LaserController:

    def __init__(self, address=None):
        address = address or require_setting("toptica_address")
        self.address = address
        self.client = Client(NetworkConnection(address))
        self.prefix = "laser1:"
        self.batch_size = 1024

    def __enter__(self):
        self.client.open()
        return self

    def __exit__(self, *args):
        self.client.close()

    def get(self, parameter):
        return self.client.get(self.prefix + parameter)

    def wavelength(self):
        return {
            "set_nm": self.get("ctl:wavelength-set"),
            "actual_nm": self.get("ctl:wavelength-act")
        }

    def configuration(self):
        parameters = [
            "wide-scan:state-txt",
            "wide-scan:scan-begin",
            "wide-scan:scan-end",
            "wide-scan:speed",
            "wide-scan:duration",
            "wide-scan:recorder-stepsize",
            "wide-scan:continuous-mode",
            "recorder:state-txt",
            "recorder:inputs:channel1:signal",
            "recorder:inputs:channel2:signal",
            "recorder:inputs:channelx:signal",
            "recorder:data:recorded-sample-count",
            "recorder:data:recorded-sampling-interval",
            "scope:timescale",
            "scope:update-rate"
        ]

        result = {
            "firmware": self.client.get("fw-ver"),
            "controller": self.client.get("system-type")
        }
        parameters += ['ctl:wavelength-act', 'ctl:wavelength-set', 'ctl:wavelength-min', 'ctl:wavelength-max',
                       'wide-scan:speed-min', 'wide-scan:speed-max', 'wide-scan:recorder-stepsize-set',
                       'wide-scan:recorder-sample-count', 'wide-scan:memory-size', 'wide-scan:value-unit',
                       'scope:channel1:signal', 'scope:channel2:signal', 'scope:channelx:xy-signal']

        for parameter in parameters:
            try:
                result[parameter] = self.get(parameter)
            except Exception as e:
                if uncertain_communication(e):
                    raise
                result[parameter] = {"error": str(e)}

        return result

    def channels(self, prefix):
        return {
            key: {
                "name": self.get(f"{prefix}:{channel}:name"),
                "unit": self.get(f"{prefix}:{channel}:unit")
            }
            for key, channel in [
                ("x", "channelx"),
                ("y", "channel1"),
                ("Y", "channel2")
            ]
        }

    def read_wide_scan(self):
        prefix = "recorder:data"
        total = self.get(prefix + ":recorded-sample-count")
        if total <= 0:
            raise RuntimeError("No recorded samples available")

        channels = self.channels(prefix)
        arrays = {key: [] for key in "xyY"}
        start = time.perf_counter()

        for offset in range(0, total, self.batch_size):
            count = min(self.batch_size, total - offset)

            raw = self.client.exec(
                self.prefix + prefix + ":get-data",
                offset, count,
                return_type=bytes
            )

            decoded = extract_float_arrays("xyY", raw)

            for key in arrays:
                if len(decoded[key]) != count:
                    raise RuntimeError(
                        f"Incomplete batch at {offset}: {key}"
                    )
                arrays[key].extend(decoded[key])

            done = offset + count
            pct = done / total
            elapsed = time.perf_counter() - start
            eta = elapsed / pct - elapsed

            print(
                f"\r[{'#' * int(30*pct):30s}] "
                f"{pct:6.1%} | ETA: {eta:.1f}s",
                end="", flush=True
            )

        if self.get(prefix + ":recorded-sample-count") != total:
            raise RuntimeError("Recorder sample count changed")

        print()
        return {"channels": channels, "data": arrays}

    def read_signal_display(self):
        channels = self.channels("scope")
        raw = self.client.get(
            self.prefix + "scope:data", bytes
        )
        decoded = extract_float_arrays("xyY", raw)
        arrays = {key: list(decoded[key]) for key in "xyY"}

        if len(set(map(len, arrays.values()))) != 1:
            raise RuntimeError("Unequal channel lengths")

        return {"channels": channels, "data": arrays}


if __name__ == "__main__":
    import json

    with LaserController() as laser:
        print("\n=== CONFIGURATION ===")
        print(json.dumps(laser.configuration(), indent=4))

        print("\n=== WAVELENGTH ===")
        print(laser.wavelength())

        print("\n=== WIDE SCAN ===")
        scan = laser.read_wide_scan()

        for key, values in scan["data"].items():
            print(scan["channels"][key], len(values), "samples")

        print("\n=== SIGNAL DISPLAY ===")
        signal = laser.read_signal_display()

        for key, values in signal["data"].items():
            print(signal["channels"][key], len(values), "samples")
