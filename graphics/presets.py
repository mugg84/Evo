"""Portable numeric settings. Never writes the active config."""
import csv
from datetime import datetime
import json
from pathlib import Path
import tomllib

VERSION='17.0'
ROOT=Path(__file__).resolve().parent/'reports'


def save(config,path=None):
    if path is None:
        path=ROOT/datetime.now().strftime('Settings-%Y%m%d-%H%M%S-%f.toml')
    lines=[f'# Evolution {VERSION} | Simulation settings']
    for section,values in config.items():
        lines.extend(('',f'[{section}]'))
        for key,value in values.items():
            lines.append(f'{key} = {json.dumps(value,allow_nan=False)}')
    text='\n'.join(lines)+'\n'
    if tomllib.loads(text)!=config:
        raise ValueError('Settings could not be exported.')
    path.parent.mkdir(exist_ok=True)
    with path.open('x',encoding='utf-8') as f:
        f.write(text)
    return path


def files():
    paths=[p for p in ROOT.glob('*') if p.is_file() and p.suffix.lower() in ('.csv','.toml')]
    return sorted(paths,key=lambda p:p.stat().st_mtime_ns,reverse=True)


def load(path,base,fields):
    with path.open(encoding='utf-8-sig',newline='') as f:
        if path.suffix.lower()=='.csv':
            raw=json.loads(next(csv.DictReader(f))['settings_json'])
        else:
            raw=tomllib.loads(f.read())
    if not isinstance(raw,dict) or not all(isinstance(d,dict) for d in raw.values()):
        raise ValueError('Expected settings grouped by section.')
    # Older reports predate the optional recording settings.
    from simulation.species import DEFAULTS
    for k,v in DEFAULTS.items():
        raw['evolution'].setdefault(k,v)
    for section,key in [('world','width'),('world','height'),('display','max_fps')]:
        if raw[section][key]!=base[section][key]:
            raise ValueError('Preset has a different world size or frame limit. Match config.toml first.')
    from simulation.mating import DEFAULTS as MATING
    raw['evolution'].setdefault('minimum_mating_age_s',MATING['minimum_mating_age_s'])
    from simulation.senses import settings
    from simulation.respiration import DEFAULTS as BREATHING
    from simulation.genetics import LOCOMOTION, METABOLISM
    raw["terrain"] = {**BREATHING, **raw["terrain"]}
    raw["genetics"].setdefault("fin_saving_pct",LOCOMOTION["fin_saving_pct"])
    from simulation.genetics import TRADEOFFS
    for key in ("strike_range","heal_rate"):
        raw["genetics"].setdefault(key,TRADEOFFS[key])
    raw["genetics"] = {**METABOLISM, **raw["genetics"]}
    raw["brain"] = settings(raw["brain"])
    allowed={(s,k) for s,d in base.items() for k in d}
    if {(s,k) for s,d in raw.items() for k in d}!=allowed:
        raise ValueError('Settings keys differ from this build.')
    values=[]
    for s,k,label,kind,_ in fields:
        val=raw[s][k]
        if type(val) not in (int,float) or (kind is int and int(val)!=val):
            raise ValueError('Invalid numeric setting for '+label)
        values.append(str(kind(val)))
    return values
