import math
import time


def wait_until_stable(
    read_value,
    target,
    tolerance,
    stable_seconds=3.0,
    timeout=60.0,
    interval=0.2,
    cancelled=None,
    on_update=None
):
    if tolerance <= 0 or interval <= 0:
        raise ValueError("Invalid tolerance or interval")

    if stable_seconds < 0 or timeout <= 0:
        raise ValueError("Invalid timing parameters")

    started = time.monotonic()
    stable_since = None

    while True:
        if cancelled and cancelled():
            raise InterruptedError("Stabilization cancelled")

        if time.monotonic() - started >= timeout:
            raise TimeoutError("Stabilization timed out")

        value = float(read_value())
        now = time.monotonic()

        if now - started >= timeout:
            raise TimeoutError("Stabilization timed out")

        error = abs(value - target)

        if math.isfinite(value) and error <= tolerance:
            if stable_since is None:
                stable_since = now

            stable_time = now - stable_since
        else:
            stable_since = None
            stable_time = 0.0

        if on_update:
            on_update({
                "actual": value,
                "target": target,
                "error": error,
                "stable_seconds": stable_time,
                "elapsed_seconds": now - started
            })

        if stable_since is not None:
            if stable_time >= stable_seconds:
                return value

        time.sleep(interval)
