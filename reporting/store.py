"""Where reports and experiments live on disk. Only files this app created are rewritten.

experiments/NAME/           experiment.json, initial_settings.toml, changes.json,
                            summary.md, detailed.md, visual_report.html, snapshots/, saves/
reports/Run ... seed N id/  the same three reports for a world without an experiment
"""
import copy
from datetime import datetime
import json
from pathlib import Path
from tempfile import NamedTemporaryFile
import uuid

import presets
from reporting import html, markdown
from reporting.data import Facts, clock
from simulation.timeline import measure
from version import VERSION

HOME = Path(__file__).resolve().parents[1]
ROOT = HOME/'reports'
EXPERIMENTS = HOME/'experiments'

# Selection key, caption, file name, renderer.
KINDS = (('quick', 'Quick Markdown summary', 'summary.md', markdown.quick),
         ('detailed', 'Detailed Markdown report', 'detailed.md', markdown.detailed),
         ('html', 'Visual HTML report', 'visual_report.html', html.report))
LIMITS = dict(name=64, description=400, hypothesis=400)


def write_text(path, text):
    """Publish only a complete file."""
    with NamedTemporaryFile('w', dir=path.parent, delete=False, encoding='utf-8', suffix='.tmp') as f:
        temp = Path(f.name)
    try:
        temp.write_text(text, encoding='utf-8')
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)


def write_json(path, value):
    write_text(path, json.dumps(value, indent=1, ensure_ascii=False, allow_nan=False)+'\n')


def read_json(path):
    try:
        value = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None
    return value if isinstance(value, dict) else None


def allocate(base, name):
    """A new directory, 'name' or 'name (2)' and so on. An existing one is never reused."""
    base.mkdir(parents=True, exist_ok=True)
    number, path = 1, base/name
    while True:
        try:
            path.mkdir()
            return path
        except FileExistsError:
            number += 1
            path = base/f'{name} ({number})'


def ensure_run(world):
    """Identity of one world, kept in its saves. Not drawn from any simulation stream."""
    if getattr(world, 'run', None) is None:
        world.run = dict(id=uuid.uuid4().hex[:8], created=datetime.now().isoformat(timespec='seconds'))
    return world.run


def suggested_name(world, config):
    return f'Experiment {datetime.now():%Y-%m-%d} seed {config["world"]["random_seed"]}'


def clean_name(value):
    from simulation.checkpoint import clean_name as safe
    return safe(value)


def _metadata(world):
    exp = world.experiment
    return dict(id=exp['id'], name=exp['name'], description=exp['description'], hypothesis=exp['hypothesis'],
                created=exp['created'], app_version=VERSION, world_created=ensure_run(world)['created'],
                starting_point=exp['starting_point'], start_tick=exp['start']['tick'],
                start=exp['start'], ended=None)


def _experiment_files(world, folder):
    exp = world.experiment
    write_json(folder/'experiment.json', _metadata(world))
    presets.save(exp['start_config'], folder/'initial_settings.toml', overwrite=True)
    record_changes(world, folder)
    (folder/'saves').mkdir(exist_ok=True)


def start(world, config, name, description='', hypothesis=''):
    """Begin an experiment at the world's present tick."""
    if getattr(world, 'experiment', None):
        raise ValueError('End the current experiment first.')
    name = clean_name(name)
    folder = allocate(EXPERIMENTS, name)
    hz = world.ticks_per_second
    tick = world.history.tick
    ensure_run(world)
    world.experiment = dict(
        id=uuid.uuid4().hex[:12], name=name, folder=folder.name,
        description=description.strip()[:LIMITS['description']],
        hypothesis=hypothesis.strip()[:LIMITS['hypothesis']],
        created=datetime.now().isoformat(timespec='seconds'),
        starting_point=('Start of a new world' if not tick else
                        f'During an existing simulation, at {clock(tick/hz)} simulated time'),
        start=measure(world, world.survey), start_config=copy.deepcopy(config),
        history_index=len(world.settings_history))
    _experiment_files(world, folder)
    return folder


def experiment_folder(world):
    """The experiment's directory, recreated if it was moved or deleted."""
    exp = world.experiment
    folder = EXPERIMENTS/exp['folder']
    info = read_json(folder/'experiment.json')
    if info and info.get('id') == exp['id']:
        return folder
    # Never write into a directory belonging to something else.
    if folder.exists():
        folder = allocate(EXPERIMENTS, exp['name'])
        exp['folder'] = folder.name
    else:
        folder.mkdir(parents=True)
    _experiment_files(world, folder)
    return folder


def run_folder(world, config):
    run = ensure_run(world)
    stamp = run['created'][:16].replace('T', ' ').replace(':', '')
    return ROOT/f'Run {stamp} seed {config["world"]["random_seed"]} {run["id"][:4]}'


def folder_for(world, config):
    """Where reports for this world go. May not exist yet."""
    return experiment_folder(world) if getattr(world, 'experiment', None) else run_folder(world, config)


def record_changes(world, folder=None):
    """changes.json: every setting changed since the experiment started."""
    if getattr(world, 'experiment', None):
        folder = folder or experiment_folder(world)
        write_json(folder/'changes.json', world.settings_history[world.experiment['history_index']:])


def write(world, config, kinds, state='paused', copy_name=None):
    """Write the selected reports, replacing this world's or experiment's earlier ones.

    copy_name keeps a separate, never overwritten set under snapshots/.
    """
    if not kinds:
        raise ValueError('Select at least one report.')
    if copy_name is not None:
        copy_name = clean_name(copy_name)
    ensure_run(world)
    folder = folder_for(world, config)
    folder.mkdir(parents=True, exist_ok=True)
    record_changes(world, folder)
    target = allocate(folder/'snapshots', copy_name) if copy_name else folder
    facts = Facts(world, config, state)
    paths = []
    for key, _, filename, render in KINDS:
        if key in kinds:
            write_text(target/filename, render(facts))
            paths.append(target/filename)
    return paths


def end(world, config, kinds=(), state='paused'):
    """Close the experiment, writing any selected reports first. The simulation goes on."""
    folder = experiment_folder(world)
    paths = write(world, config, kinds, state) if kinds else []
    record_changes(world, folder)
    info = _metadata(world)
    info['ended'] = dict(at=datetime.now().isoformat(timespec='seconds'),
                         tick=world.history.tick, final=measure(world, world.survey))
    write_json(folder/'experiment.json', info)
    world.experiment = None
    return folder, paths


def resume(world):
    """After a load: drop an experiment that was ended after this save was made. Returns a message."""
    exp = getattr(world, 'experiment', None)
    if not exp:
        return ''
    info = read_json(EXPERIMENTS/exp['folder']/'experiment.json')
    if info and info.get('id') == exp['id'] and info.get('ended'):
        world.experiment = None
        return f'Experiment "{exp["name"]}" was ended after this save; its files are left as they are.'
    return ''


def save_folder(world):
    return experiment_folder(world)/'saves' if getattr(world, 'experiment', None) else None


def save_folders():
    return [p for p in EXPERIMENTS.glob('*/saves') if p.is_dir()]
