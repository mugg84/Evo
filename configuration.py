"""Factory defaults (factory.toml, shipped, never written) and personal defaults."""
from pathlib import Path
import tomllib

import presets

FACTORY = Path(__file__).with_name("factory.toml")
PERSONAL = FACTORY.with_name("personal_defaults.toml")  # Ignored by Git.


def load(path=None):
    """Personal defaults when saved, otherwise factory. Keys a file lacks come from factory."""
    if path is None:
        path = PERSONAL if PERSONAL.exists() else FACTORY
    data = presets.drop_retired(tomllib.loads(path.read_text(encoding="utf-8-sig")))
    if path != FACTORY:
        factory = tomllib.loads(FACTORY.read_text(encoding="utf-8"))
        for section, values in data.items():
            if not isinstance(values, dict) or not values.keys() <= factory.get(section, {}).keys():
                raise ValueError(f"Unknown settings in [{section}]")
            if any(type(v) not in (int, float) for v in values.values()):
                raise ValueError(f"Non-numeric setting in [{section}]")
        data = {section: {**values, **data.get(section, {})} for section, values in factory.items()}
    if data["brain"]["sleep"]:
        data["terrain"]["day_night"] = 1
    return data


def startup():
    """(configuration, warning). A broken personal file never stops the application."""
    try:
        return load(), ""
    except (OSError, ValueError, TypeError, KeyError) as exc:
        if not PERSONAL.exists():
            raise
        return load(FACTORY), f"Personal defaults ignored, factory defaults loaded: {str(exc).split(' (at ')[0][:90]}"


def save_personal(config):
    presets.save(config, PERSONAL, overwrite=True)
