"""Portable numeric settings: named presets and exports."""
import csv
from datetime import datetime
import json
from pathlib import Path
from tempfile import NamedTemporaryFile
import tomllib
from version import VERSION

HOME=Path(__file__).resolve().parent
ROOT=HOME/'reports'      # Generated reports; older CSV recordings can still be imported.
PRESETS=HOME/'presets'   # Named presets.
EXPORTS=HOME/'exports'   # Named configuration exports.
# Settings that no longer exist. Files written before their removal still load.
RETIRED=(('evolution','csv_auto'),('evolution','csv_interval'))


def drop_retired(data):
    for section,key in RETIRED:
        if isinstance(data.get(section),dict):
            data[section].pop(key,None)
    return data


def clean_name(value):
    """A file name without its .toml ending."""
    from simulation.checkpoint import clean_name as safe  # checkpoint imports this module's users.
    value=value.strip()
    if value.lower().endswith('.toml'):
        value=value[:-5]
    return safe(value)


def save(config,path=None,overwrite=False):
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
    if not overwrite:
        with path.open('x',encoding='utf-8') as f:
            f.write(text)
        return path
    with NamedTemporaryFile('w',dir=path.parent,delete=False,encoding='utf-8') as f:
        temp=Path(f.name)
    try:
        temp.write_text(text,encoding='utf-8')
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)
    return path


def listing(folder,suffixes=('.toml',)):
    return [p for p in folder.glob('*') if p.is_file() and p.suffix.lower() in suffixes]


def named():
    return sorted(listing(PRESETS),key=lambda p:p.name.lower())


def files():
    """Importable files outside the preset list, newest first."""
    paths=listing(EXPORTS)+listing(ROOT,('.csv','.toml'))
    return sorted(paths,key=lambda p:p.stat().st_mtime_ns,reverse=True)


def load(path,base,fields):
    with path.open(encoding='utf-8-sig',newline='') as f:
        if path.suffix.lower()=='.csv':
            raw=json.loads(next(csv.DictReader(f))['settings_json'])
        else:
            raw=tomllib.loads(f.read())
    if not isinstance(raw,dict) or not all(isinstance(d,dict) for d in raw.values()):
        raise ValueError('Expected settings grouped by section.')
    drop_retired(raw)
    allowed={(s,k) for s,d in base.items() for k in d}
    if {(s,k) for s,d in raw.items() for k in d}!=allowed:
        raise ValueError('Settings keys differ from this build.')
    if raw['display']['max_fps']!=base['display']['max_fps']:
        raise ValueError('File has a different frame limit (display.max_fps).')
    values=[]
    for s,k,label,kind,_ in fields:
        val=raw[s][k]
        if type(val) not in (int,float) or (kind is int and int(val)!=val):
            raise ValueError('Invalid numeric setting for '+label)
        values.append(str(kind(val)))
    return values
