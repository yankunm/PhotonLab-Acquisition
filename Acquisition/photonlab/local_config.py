import json
import os
import uuid
from threading import RLock
from pathlib import Path

_CONFIG_LOCK = RLock()

CONFIG_DIR = Path.home() / ".photonlab"
CONFIG_PATH = CONFIG_DIR / "acquisition.json"


def get_config():
    config = {
        "toptica_address": "",
        "thorlabs_resource": "",
        "thorlabs_driver_path": (
            r"C:\Program Files\IVI Foundation\VISA\Win64\Bin"
        ),
        "data_root": str(
            Path.home() / "Desktop" / "PhotonLab-Data"
        )
    }

    if CONFIG_PATH.exists():
        with CONFIG_PATH.open(encoding="utf-8-sig") as f:
            loaded = json.load(f)
            if not isinstance(loaded, dict):
                raise ValueError(f"Configuration must be a JSON object: {CONFIG_PATH}. Original file was not changed.")
            config.update(loaded)

    if not isinstance(config.get("data_root"), str) or not config["data_root"] or not Path(config["data_root"]).is_absolute():
        raise ValueError("Storage root must be an absolute path; the original configuration was not changed")
    for key in ("toptica_address", "thorlabs_resource", "thorlabs_driver_path"):
        if not isinstance(config.get(key), str):
            raise ValueError(f"Local configuration {key} must be text; the original file was not changed")
    return config


def require_setting(name):
    value = get_config().get(name)

    if not value:
        raise RuntimeError(
            f"Configure {name} in {CONFIG_PATH}"
        )

    return value


def save_preferences(changes):
    """Merge preferences without replacing existing machine settings."""
    with _CONFIG_LOCK:
        CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        config = get_config()
        config.update(changes)
        temporary = CONFIG_PATH.with_name(CONFIG_PATH.name + '.' + uuid.uuid4().hex + '.tmp')
        with temporary.open('x', encoding='utf-8') as stream:
            json.dump(config, stream, indent=2, allow_nan=False)
            stream.flush()
            os.fsync(stream.fileno())
        temporary.replace(CONFIG_PATH)
