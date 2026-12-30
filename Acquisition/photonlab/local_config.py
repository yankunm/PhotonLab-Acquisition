import json
from pathlib import Path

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
            config.update(json.load(f))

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
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    config = get_config()
    config.update(changes)
    temporary = CONFIG_PATH.with_suffix('.json.tmp')
    temporary.write_text(json.dumps(config, indent=2), encoding='utf-8')
    temporary.replace(CONFIG_PATH)
