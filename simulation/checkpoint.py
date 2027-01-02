"""Versioned snapshots taken between simulation ticks."""
from collections import deque
from datetime import datetime
import os
import gzip
from simulation.species import DEFAULTS as REPORT
from simulation.mating import DEFAULTS as MATING, add_decision
import zipfile
import json
from pathlib import Path
from tempfile import NamedTemporaryFile

import numpy as np

from simulation.landscape import DEFAULTS
from simulation.daylight import DEFAULTS as SOLAR
from simulation.lineage import Lineage
from simulation.brain import Brain
from simulation.predation import CARCASS, ARMOUR, MOUTH
from simulation.thermal import ThermalTraits
from simulation.diet import Digestion, KINDS
from simulation.food import Food
from simulation.genetics import Genes, SHAPE_DEFAULTS, LOCOMOTION
from simulation.organism import Organism
from version import VERSION

DIRECTORY = Path(__file__).resolve().parents[1] / "saves"


def generators(world):
    streams = {"smell": world.smell_rng, "night": world.night_rng, "positions": world.rng, "evolution": world.evolution_rng,
               "food": world.supply.rng}
    if world.genetics:
        streams["metabolism"] = world.genetics.metabolic_rng
        streams["genes"] = world.genetics.rng
        streams["appendages"] = world.genetics.limb_rng
        streams["shape"] = world.genetics.shape_rng
    if world.diet:
        streams["diet"] = world.diet.rng
    if world.mobility:
        streams["mobility"] = world.mobility.rng
    if world.respiration:
        streams["respiration"] = world.respiration.rng
    if world.climate:
        streams["climate"] = world.climate.rng
    if getattr(world,"web",None):
        streams["predation"] = world.web.rng
    if world.recurrent_rng is not None:
        streams["recurrence"] = world.recurrent_rng
    streams["structure"] = world.structure.rng
    return streams


def snapshot(world, config, speed, *, binary=False):
    history = world.history
    return {
        "day_start": world.daylight.start if getattr(world,'daylight',None) else None,
        "season_start": world.daylight.season_start if getattr(world,'daylight',None) else None,
        "season_ramp": getattr(world.daylight,'ramp_start',None) if getattr(world,'daylight',None) else None,
        "settings_history": world.settings_history,
        "shelter": bool(getattr(world,'shelter',None)),
        "rest": world.rest.snapshot(world.organisms) if getattr(world,'rest',None) else None,
        "memory": world.memory.snapshot() if getattr(world,'memory',None) else None,
        "recurrence": ([(o.uid, o.brain.feedback.tolist(), o.brain.state.tolist())
                        for o in world.organisms] if world.recurrent_rng is not None else None),
        "survey": world.survey.snapshot() if world.survey else getattr(world,'survey_state',None),
        "version": 42, "run": getattr(world,"run",None), "experiment": getattr(world,"experiment",None), "mating": world.mating.snapshot(world.organisms), "next_neuron_id": world.structure.next_id,
        "predation": world.web.snapshot() if getattr(world,"web",None) else None, "lineage": world.lineage.snapshot(world.organisms), "config": config, "speed": speed,
        "rng": {name: rng.bit_generator.state for name, rng in generators(world).items()},
        "recognition": world.recognition.snapshot(world),
        "food_credit": world._food_credit,
        "food": [(f[0], f[1], f.kind) for f in world.food],
        "organisms": [
            (o.x, o.y, o.heading, o.energy, o.born_tick,
             o.body.genes if o.body else None, o.digestion,
             None if binary else o.brain.hidden.tolist(),
             None if binary else o.brain.output.tolist(), o.swim, o.oxygen, o.aquatic, o.vx, o.vy, o.night_trait, o.pain, o.touched, o.vibration, o.smell_trait, o.odours, o.oxygen_trend, o.mate_scent, o.hurt, o.brain.ids)
            for o in world.organisms
        ],
        "history": dict(tick=history.tick, births=history.births, deaths=history.deaths,
                        life_ticks=history.life_ticks, eaten=history.eaten,
                        rows=history.rows, trends=history.trends, window=list(history.window)),
    }


def clean_name(value):
    value = value.strip()
    if value.lower().endswith('.evo'):
        value = value[:-4].strip()
    if not value or len(value)>64 or value.endswith('.'):
        raise ValueError('Enter 1 to 64 characters without a trailing dot.')
    if any(not c.isprintable() or c in '<>:"/\\|?*' for c in value):
        raise ValueError('Choose a filename without slashes or reserved characters.')
    base = value.split('.')[0].rstrip().upper()
    if base in {'CON','PRN','AUX','NUL','CONIN$','CONOUT$'} or (
            len(base)==4 and base[:3] in ('COM','LPT') and base[3] in '0123456789¹²³'):
        raise ValueError('This name is reserved by Windows.')
    return value


def save(world, config, speed, title=None, automatic=False, directory=None):
    directory = directory or DIRECTORY
    directory.mkdir(parents=True,exist_ok=True)
    seconds = world.history.tick // world.ticks_per_second
    stamp = datetime.now().strftime("%Y-%m-%d  %H-%M-%S-%f")
    name = f"{stamp}    {seconds//60}m {seconds%60:02}s    {len(world.organisms)} alive.evo"
    if title is not None:
        name = clean_name(title)+'.evo'
    elif automatic:
        name = 'Auto    '+name
    target = directory / name
    temp = NamedTemporaryFile(dir=directory, delete=False)
    path = Path(temp.name)
    try:
        with temp, zipfile.ZipFile(temp, "w") as file:
            # Full precision binary matrices avoid millions of Python floats,
            # decimal conversions and compression of high-entropy weights.
            with file.open('brains.f64','w',force_zip64=True) as stream:
                for o in world.organisms:
                    for weights in (o.brain.hidden,o.brain.output):
                        if not np.isfinite(weights).all():
                            raise ValueError('Non-finite brain weights')
                        stream.write(np.asarray(weights,dtype='<f8').tobytes())
            # Informational only; "version" above is the save format number.
            state = json.dumps(dict(snapshot(world, config, speed, binary=True), app_version=VERSION), allow_nan=False, separators=(",", ":"))
            file.writestr("state.json", state, compress_type=zipfile.ZIP_DEFLATED, compresslevel=2)
            world.lineage.archive.write(file)
        # Publish only a complete file. Never replace a previous run.
        number = 1
        while True:
            try:
                if os.name == 'nt':
                    path.rename(target)
                else:
                    os.link(path,target)
                break
            except FileExistsError:
                number += 1
                target = directory / f"{name[:-4]} ({number}).evo"
    finally:
        path.unlink(missing_ok=True)
    return target


def restore_organism(record, world, upgrade_rng=None):
    x, y, heading, energy, born, genes, diet, first, second, swim, oxygen, aquatic, vx, vy, night, pain, touched, vibration, smell, odours, trend, mate_scent, hurt, ids = record
    if not -1 <= trend <= 1:
        raise ValueError("Invalid oxygen trend")
    if (len(mate_scent)!=4 or not 0 <= mate_scent[0] <= 1
            or not all(-1.000001 <= v <= 1.000001 for v in mate_scent[:3])
            or type(mate_scent[3]) is not int or mate_scent[3] < 0):
        raise ValueError("Invalid mate scent state")
    if not 0 <= hurt < float('inf'):
        raise ValueError("Invalid injury memory")
    if not 0 <= smell <= 1 or len(odours)!=6 or not all(-1.000001 <= v <= 1.000001 for v in odours):
        raise ValueError("Invalid olfactory state")
    if len(vibration)!=3 or not 0 <= vibration[0] <= 1 or not all(-1.000001 <= v <= 1.000001 for v in vibration):
        raise ValueError("Invalid vibration state")
    if not (0 <= night <= 1 and 0 <= pain <= 1 and type(touched) is bool):
        raise ValueError("Invalid sensory state")
    hidden = len(ids)
    if (not world.structure.low <= hidden <= world.structure.high
            or any(type(i) is not int or not 0 <= i < world.structure.next_id for i in ids)
            or ids != sorted(set(ids))):
        raise ValueError("Invalid neuron identities or brain size")
    if not (np.isfinite(vx) and np.isfinite(vy)):
        raise ValueError("Invalid velocity")
    if not (0 < oxygen <= 1 and 0 <= aquatic <= 1):
        raise ValueError("Invalid oxygen state")
    if not 0 <= swim <= 1:
        raise ValueError("Invalid swimming allocation")
    brain = Brain.__new__(Brain)
    brain.ids = tuple(ids)
    brain.hidden = np.asarray(first, dtype=float)
    brain.output = np.asarray(second, dtype=float)
    if upgrade_rng is not None:
        add_decision(brain,upgrade_rng,2+int(bool(world.web)))
    if (brain.hidden.shape != (world.inputs + 1, hidden)
            or brain.output.shape != (hidden + 1, 3 + int(bool(getattr(world,"web",None))) + int(bool(getattr(world,"rest",None))))
            or not np.isfinite(brain.hidden).all() or not np.isfinite(brain.output).all()):
        raise ValueError("Invalid brain")
    body = world.genetics.express(Genes(*genes), world) if world.genetics else None
    digestion = Digestion(*diet) if world.diet else None
    return Organism(x, y, heading, energy, brain, body, digestion, born, swim,
                    oxygen=oxygen, aquatic=aquatic, vx=vx, vy=vy, night_trait=night, pain=pain, touched=touched, vibration=tuple(vibration), smell_trait=smell, odours=tuple(odours),
                    oxygen_trend=trend, mate_scent=tuple(mate_scent), hurt=hurt)


def restore_history(rows, tick):
    keys = {'tick','seconds','section','key','name','previous','new'}
    if (not isinstance(rows,list) or any(not isinstance(r,dict) or set(r) != keys
            or type(r['tick']) is not int or not 0 <= r['tick'] <= tick for r in rows)):
        raise ValueError('Invalid settings change history')
    return rows


def load(path, create_world):
    if zipfile.is_zipfile(path):
        try:
            with zipfile.ZipFile(path) as file:
                data = json.loads(file.read("state.json"))
                if data["version"] != 42:
                    raise ValueError("Start a new world. This save is from an earlier version.")
                return _restore(data, create_world, file)
        except (zipfile.BadZipFile, RuntimeError) as exc:
            raise ValueError("Damaged save archive") from exc
    raise ValueError("Start a new world.")


def _restore(data, create_world, file):
    config, speed = data["config"], data["speed"]
    if not 0.25 <= speed <= 40:
        raise ValueError("Invalid speed")
    migrate_age = "minimum_mating_age_s" not in config["evolution"]
    config["evolution"] = {**REPORT,**MATING,**config["evolution"]}
    config.setdefault("terrain", {**DEFAULTS, "enabled": 0})
    for key,default in CARCASS.items():
        if key == 'mass_scaling' and data.get('predation') is not None:
            default = 0
        config['food'].setdefault(key,default)
    for key,default in SOLAR.items():
        config['terrain'].setdefault(key,default)
    config['terrain']['day_night'] = int(data.get('day_start') is not None)
    config['terrain']['seasons'] = int(data.get('season_start') is not None)
    if config['terrain']['seasons'] and not config['terrain']['day_night']:
        raise ValueError("Season clock requires a day clock")
    legacy = data["version"] == 14
    if legacy:
        # Keep phase 12.3 dynamics until the player opts in. Historical shape
        # was uniformly neutral, so insert it before digestion and brain stats.
        g = config["genetics"]
        g.update(SHAPE_DEFAULTS, shape_enabled=0)
        if g["enabled"]:
            for row in data["history"]["rows"]:
                row.insert(14, 1. if row[1] else None)
            for record in data["lineage"]["lives"]:
                if record[2] is not None:
                    record[2].append(1.)
    if data["version"] < 16:
        g = config["genetics"]
        g.update(LOCOMOTION, appendages=0)
        if g["enabled"]:
            for row in data["history"]["rows"]:
                row[15:15] = [0.,0.] if row[1] else [None,None]
            for record in data["lineage"]["lives"]:
                if record[2] is not None:
                    record[2].extend((0.,0.))
    config["genetics"] = {**ARMOUR, **MOUTH, **config["genetics"]}
    for key in ("strike_range","heal_rate"):
        config["genetics"].setdefault(key,SHAPE_DEFAULTS[key])
    # Restore the actual feature set, including upgrades made with hotkeys.
    config["brain"].update(predation=int(data.get("predation") is not None),
                           shelter=int(bool(data.get("shelter"))),
                           sleep=int(data.get("rest") is not None),
                           sensory_memory=int(data.get("memory") is not None),
                           recurrence=int(data.get("recurrence") is not None))
    world = create_world(config)
    if data.get("predation") is not None:
        world.enable_predation(config["world"]["random_seed"])
    if data.get('shelter'):
        world.enable_shelter(config['world']['random_seed'])
    if data.get('rest') is not None:
        world.enable_rest(config['terrain'])
    if data.get('memory') is not None:
        world.enable_memory()
    next_id = data["next_neuron_id"]
    if type(next_id) is not int or next_id < config["brain"]["hidden_neurons"]:
        raise ValueError("Invalid neuron counter")
    world.structure.next_id = next_id
    upgrade_rng = (np.random.default_rng([config['world']['random_seed'],1550])
                   if data["version"] < 21 else None)
    if data["version"] == 42:
        world.organisms = []
        outputs = 3 + int(bool(world.web)) + int(bool(world.rest))
        with file.open("brains.f64") as stream:
            for row in data["organisms"]:
                n = len(row[-1])
                if not world.structure.low <= n <= world.structure.high:
                    raise ValueError('Invalid brain width')
                for pos,shape in ((7,(world.inputs+1,n)),(8,(n+1,outputs))):
                    length = shape[0]*shape[1]*8
                    buf = stream.read(length)
                    if len(buf)!=length:
                        raise ValueError('Truncated brain weights')
                    row[pos] = np.frombuffer(buf,dtype='<f8').reshape(shape).copy()
                world.organisms.append(restore_organism(row,world))
            if stream.read(1):
                raise ValueError('Excess brain weights')
    else:
        world.organisms = [restore_organism(row,world,upgrade_rng) for row in data["organisms"]]
    world.food = [Food((x, y), kind) for x, y, kind in data["food"]]
    if any(item.kind not in KINDS for item in world.food):
        raise ValueError("Invalid food")
    world._food_credit = data["food_credit"]
    for name, rng in generators(world).items():
        if data["version"] < 16 and name == "appendages":
            continue
        if legacy and name == "shape":
            continue
        rng.bit_generator.state = data["rng"][name]
    history = world.history
    saved = data["history"]
    history.tick = saved["tick"]
    if data.get('day_start') is not None:
        # Negative after a longer day length: the anchor keeps the current day and hour.
        if type(data['day_start']) is not int or data['day_start'] > history.tick:
            raise ValueError('Invalid day clock')
        world.daylight.start = data['day_start']
        if data.get('season_start') is not None:
            start = data['season_start']
            ramp = data.get('season_ramp')
            if any(type(v) is not int or v > history.tick for v in (start,ramp)):
                raise ValueError('Invalid season clock')
            world.daylight.season_start, world.daylight.ramp_start = start, ramp
        world.daylight.update(history.tick)
    history.births = saved["births"]
    history.deaths = saved["deaths"]
    history.life_ticks = saved["life_ticks"]
    history.eaten = {kind: saved["eaten"][kind] for kind in KINDS}
    history.rows = list(map(tuple, saved["rows"]))
    history.window = deque(map(tuple, saved["window"]), maxlen=12)
    history.trends = list(map(tuple, saved["trends"]))
    if (len(history.rows) != 1 + history.tick // (5 * history.hz)
            or len(history.trends) != len(history.rows)
            or len(world.organisms) != config["organisms"]["initial_population"]
            + history.births - history.deaths):
        raise ValueError("Inconsistent history")
    world.lineage = (Lineage.from_archive(world, data["lineage"], file) if file is not None
                     else Lineage.restore(world, data["lineage"]))
    if world.climate:
        for o in world.organisms:
            o.thermal = ThermalTraits(*world.lineage.records[o.uid].thermal)
            if not (-10 <= o.thermal.optimum <= 40 and 1 <= o.thermal.tolerance <= 15):
                raise ValueError("Invalid thermal traits")
    if getattr(world,"web",None):
        world.web.restore(data["predation"],world)
    if data.get('rest') is not None:
        world.rest.restore(world,data['rest'])
    if data.get('memory') is not None:
        world.memory.restore(world,data['memory'])
    if data["recurrence"] is not None:
        rows = data.get("recurrence")
        if not isinstance(rows, list) or len(rows) != len(world.organisms):
            raise ValueError("Invalid recurrent population")
        world.enable_recurrence()
        world.recurrent_rng.bit_generator.state = data["rng"]["recurrence"]
        for o, (uid, feedback, state) in zip(world.organisms, rows):
            values = np.asarray([feedback, state], dtype=float)
            if (uid != o.uid or values.shape != (2, len(o.brain.ids))
                    or not np.isfinite(values).all() or np.any(np.abs(values[1]) > 1)):
                raise ValueError("Invalid neural memory")
            o.brain.enable_recurrence()
            o.brain.feedback[:], o.brain.state[:] = values
    if file is None:
        # Legacy records need intact parent links until all children are registered.
        for uid in range(1, len(world.lineage.records)):
            if world.lineage.records[uid].death is not None:
                world.lineage.retire(uid, world.web)
    if data["version"] >= 20:
        world.mating.restore(data["mating"],world.organisms)
    if migrate_age:
        # Cached old directions may point at juveniles. Recompute on next scent sample.
        young={o.uid for o in world.organisms if world.mating.immature(o,world.history.tick)}
        if young:
            world.mating.puffs=[p for p in world.mating.puffs if p[1] not in young]
    world.recognition.restore(world,data["recognition"])
    world.settings_history = restore_history(data["settings_history"], history.tick)
    world.survey_state=data.get("survey")
    world.run, world.experiment = data["run"], data["experiment"]
    return world, config, speed
