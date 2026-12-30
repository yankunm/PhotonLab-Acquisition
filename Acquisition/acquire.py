import csv
import json
import time
from datetime import datetime
from pathlib import Path

from thorlabs import PowerMeter
from laser_controller import LaserController


def timestamp():
    return datetime.now().astimezone().isoformat()


def save_trace(path, trace):
    keys = ["x", "y", "Y"]
    headers = [
        f"{trace['channels'][k]['name']} ({trace['channels'][k]['unit']})"
        for k in keys
    ]

    with path.open("x", newline="", encoding="utf-8") as f:
        writer = csv.writer(f, delimiter=";")
        writer.writerow(headers)
        writer.writerows(zip(*(trace["data"][k] for k in keys)))

    print(f"Saved: {path.name}")


def main():
    root = Path(__file__).parent / "Validation"
    run_id = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    folder = root / run_id
    folder.mkdir(parents=True, exist_ok=False)

    metadata = {
        "run_id": run_id,
        "purpose": "Instrument integration validation",
        "scientific_data": False,
        "start_time": timestamp(),
        "status": "incomplete",
        "wide_scan_source": "Previously recorded controller memory",
        "synchronization": "Not hardware synchronized"
    }

    try:
        with PowerMeter() as meter, LaserController() as laser:
            metadata["power_meter_before"] = meter.configuration()
            metadata["laser_before"] = laser.configuration()

            print("\n=== WIDE SCAN ===")
            metadata["wide_scan_retrieval_time"] = timestamp()
            save_trace(
                folder / "wide_scan_existing.csv",
                laser.read_wide_scan()
            )

            print("\n=== SIGNAL DISPLAY ===")
            metadata["signal_retrieval_time"] = timestamp()
            save_trace(
                folder / "signal_display.csv",
                laser.read_signal_display()
            )

            print("\n=== POWER METER ===")
            start = time.perf_counter()

            with (folder / "power_meter.csv").open(
                "x", newline="", encoding="utf-8"
            ) as f:
                writer = csv.writer(f)
                writer.writerow([
                    "Sample",
                    "Power timestamp",
                    "Power elapsed (s)",
                    "Power (W)",
                    "Current timestamp",
                    "Current elapsed (s)",
                    "Current (A)"
                ])

                for i in range(10):
                    tp = timestamp()
                    ep = time.perf_counter() - start
                    power = meter.power()

                    tc = timestamp()
                    ec = time.perf_counter() - start
                    current = meter.current()

                    writer.writerow([
                        i + 1, tp, ep, power, tc, ec, current
                    ])
                    f.flush()

                    print(
                        f"[{i+1}/10] "
                        f"Power: {power*1e6:.4f} uW"
                    )

                    time.sleep(0.5)

            metadata["power_meter_after"] = meter.configuration()
            metadata["laser_after"] = laser.configuration()

        metadata["status"] = "complete"

    except Exception as e:
        metadata["error"] = str(e)
        raise

    finally:
        metadata["end_time"] = timestamp()

        with (folder / "metadata.json").open(
            "x", encoding="utf-8"
        ) as f:
            json.dump(metadata, f, indent=4)

        print(f"\nOutput directory:\n{folder}")
        print("Status:", metadata["status"])


if __name__ == "__main__":
    main()
