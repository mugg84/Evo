"""Read settings and update only editable numeric values, preserving TOML comments."""
from pathlib import Path
import re
from tempfile import NamedTemporaryFile
import tomllib
from simulation.landscape import DEFAULTS
from simulation.respiration import DEFAULTS as BREATHING
from simulation.daylight import DEFAULTS as SOLAR
from simulation.predation import CARCASS, ARMOUR, MOUTH
from simulation.genetics import SHAPE_DEFAULTS, LOCOMOTION, METABOLISM
from simulation.species import DEFAULTS as REPORT
from simulation.mating import DEFAULTS as MATING
from simulation.rest import DEFAULTS as REST
from simulation.food import MEAT, LIMITS
from simulation.structure import DEFAULTS as STRUCTURE

CONFIG = Path(__file__).with_name("config.toml")
FACTORY = CONFIG.with_name("factory.toml")


FOOD_KEYS = ("fruit_percent", "fungi_percent", "fruit_energy", "fungi_energy", *LIMITS)


def load(path=CONFIG):
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    data["evolution"] = {**REPORT,**MATING,**data["evolution"]}
    from simulation.senses import settings
    brain = data["brain"] = settings({**REST, **data["brain"]})
    for key in ("predation","shelter","sleep","sensory_memory","recurrence"):
        brain.setdefault(key,1)
    if brain["sleep"]:
        data.setdefault("terrain",{})["day_night"]=1
    start = brain["hidden_neurons"]
    brain.setdefault("min_neurons", min(start, STRUCTURE["min_neurons"]))
    brain.setdefault("max_neurons", max(start, STRUCTURE["max_neurons"]))
    for key, value in STRUCTURE.items():
        brain.setdefault(key, value)
    data["brain"].setdefault("interactions", 1)
    data["terrain"] = {**DEFAULTS, **BREATHING, **SOLAR, **data.get("terrain", {})}
    data['food'] = {**MEAT, **CARCASS, **data['food']}
    if path == FACTORY:
        data["genetics"] = {**SHAPE_DEFAULTS, **LOCOMOTION, **METABOLISM, **ARMOUR, **MOUTH, **data["genetics"]}
    if path != FACTORY:
        factory = load(FACTORY)
        data["genetics"] = {**factory["genetics"], **data.get("genetics", {})}
        data["diet"] = {**factory["diet"], **data.get("diet", {})}
        defaults = factory["food"]
        for key in FOOD_KEYS:
            data["food"].setdefault(key, defaults[key])
    return data


def save_defaults(values):
    original = CONFIG.read_bytes()
    source = original.decode("utf-8")
    expected = tomllib.loads(source)
    pending = dict(values)
    lines = source.splitlines(keepends=True)
    section = None
    for i, line in enumerate(lines):
        heading = re.match(r"^\s*\[(\w+)\]", line)
        if heading:
            section = heading[1]
            if section == "food":
                newline = "\r\n" if line.endswith("\r\n") else "\n"
                for key in (*FOOD_KEYS, *CARCASS, *MEAT):
                    if key not in expected["food"] and ("food", key) in pending:
                        value = pending.pop(("food", key))
                        expected["food"][key] = value
                        lines[i] += f"{key} = {value}{newline}"
            continue
        match = re.match(r"^(\s*(\w+)\s*=\s*)([^\s#]+)", line)
        if match and (section, match[2]) in pending:
            value = pending.pop((section, match[2]))
            if expected[section][match[2]] == value:
                continue
            expected[section][match[2]] = value
            lines[i] = match[1] + str(value) + line[match.end():]
    for section in ("genetics", "diet", "terrain", "brain", "evolution"):
        missing = [key for group, key in pending if group == section]
        if missing:
            newline = "\r\n" if "\r\n" in source else "\n"
            extra = []
            for key in missing:
                value = pending.pop((section, key))
                expected.setdefault(section, {})[key] = value
                extra.append(f"{key} = {value}")
            index = next((i for i, line in enumerate(lines) if line.strip().startswith(f"[{section}]")), None)
            if index is None:
                lines.append(newline + f"[{section}]" + newline)
                index = len(lines) - 1
            lines.insert(index + 1, newline.join(extra) + newline)
    result = "".join(lines)
    if pending or tomllib.loads(result) != expected:
        raise ValueError("Check config.toml. Some settings are missing or unsupported.")
    with NamedTemporaryFile(dir=CONFIG.parent, delete=False) as file:
        temp = Path(file.name)
    try:
        temp.write_bytes(result.encode("utf-8"))
        if CONFIG.read_bytes() != original:
            raise ValueError("Settings changed on disk. Reload defaults and try again.")
        temp.replace(CONFIG)
    finally:
        temp.unlink(missing_ok=True)
