"""Record of settings changed in a running world, saved with it. Independent of CSV recording."""
from graphics.setting_layout import CATEGORIES, cells

NAMES = {field[:2]: field[2] for _, groups in CATEGORIES for group in groups for *_, field in cells(group)}


def flatten(config):
    return {(s, k): v for s, values in config.items() for k, v in values.items()}


def record(w, before, after):
    """Append one entry per value that differs. before and after come from flatten()."""
    tick = w.history.tick
    w.settings_history.extend(
        dict(tick=tick, seconds=tick/w.history.hz, section=s, key=k, name=NAMES.get((s, k), f'{s}.{k}'),
             previous=before.get((s, k)), new=value)
        for (s, k), value in after.items() if before.get((s, k)) != value)
