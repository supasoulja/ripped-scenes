"""User preferences for Ripped Scenes."""

import json
import os
import platform
from dataclasses import dataclass, field, asdict

if platform.system() == "Windows":
    CONFIG_DIR = os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), "RippedScenes")
    _DEFAULT_OUTPUT = os.path.join(os.path.expanduser("~"), "Videos", "Ripped Scenes")
else:
    CONFIG_DIR = os.path.expanduser("~/.config/ripped-scenes")
    _DEFAULT_OUTPUT = os.path.expanduser("~/Movies/Ripped Scenes")

CONFIG_FILE = os.path.join(CONFIG_DIR, "settings.json")


@dataclass
class AppConfig:
    output_dir: str = _DEFAULT_OUTPUT
    default_format: str = "mp4"  # "mp4", "mkv", "iso"
    quality_preset: str = "Fast 1080p30"
    include_all_audio: bool = True
    include_subtitles: bool = True
    auto_eject: bool = False
    window_x: int = 100
    window_y: int = 100
    window_width: int = 900
    window_height: int = 650

    def save(self):
        os.makedirs(CONFIG_DIR, exist_ok=True)
        with open(CONFIG_FILE, "w") as f:
            json.dump(asdict(self), f, indent=2)

    @classmethod
    def load(cls) -> "AppConfig":
        if not os.path.exists(CONFIG_FILE):
            return cls()
        try:
            with open(CONFIG_FILE) as f:
                data = json.load(f)
            return cls(**{k: v for k, v in data.items() if k in cls.__dataclass_fields__})
        except (json.JSONDecodeError, TypeError):
            return cls()
