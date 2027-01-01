"""Session 5C benchmarks: CPU baseline, reporting overhead, analysis overhead.

    python session5c_bench.py OUT_DIR BASELINE_788b573

Reuses the session 4A tick scenarios. BASELINE_788b573 is an exported copy of the commit before
the session 5B metrics. Every run is a separate process with a timeout. The whole run stops for
good after 15 minutes or at the first failure; finished results are kept. Nothing is retried.
"""
import json
import statistics
import subprocess
import sys
import tempfile
from pathlib import Path
from time import perf_counter

import session4a_bench as bench

ROOT = Path(__file__).resolve().parents[1]
LIMIT = 15*60


def recording(tree, folder):
    """Natural 1x scenario with recording on: tick time, then the cost of one CSV snapshot."""
    bench.ROOT = Path(tree)
    _, block, warm, ticks = bench.SCENARIOS['natural']
    cfg, create_world = bench.setup(bench.SIZES[0])
    import presets
    from simulation import species
    species.ROOT = presets.ROOT = Path(folder)
    w = create_world(cfg)
    w.survey = species.Survey(w, cfg)
    w.survey.toggle(w)
    for _ in range(warm):
        w.step()
    start = perf_counter()
    for _ in range(ticks):
        w.step()
    ms = 1000*(perf_counter()-start)/ticks
    path = w.survey.path
    times = []
    for _ in range(30):
        before = path.stat().st_size
        start = perf_counter()
        w.survey.sample(w)
        w.survey.export(w)
        times.append(1000*(perf_counter()-start))
        size = path.stat().st_size-before
    return dict(ms=ms, alive=len(w.organisms), snapshot_ms=statistics.median(times), snapshot_bytes=size)


def concurrent(csv_path, folder):
    """Natural 1x ticks while the analyser runs back to back on a large CSV."""
    _, block, warm, ticks = bench.SCENARIOS['natural']
    cfg, create_world = bench.setup(bench.SIZES[0])
    from graphics.report_analysis import ReportAnalysis
    source = Path(folder)/'copy.csv'
    source.write_bytes(Path(csv_path).read_bytes())
    jobs = ReportAnalysis()
    w = create_world(cfg)
    for _ in range(warm):
        w.step()
    finished, polls, launches = 0, [], []
    start = perf_counter()
    for _ in range(ticks):
        w.step()
        began = perf_counter()
        results = jobs.poll()
        polls.append(perf_counter()-began)
        finished += len(results)
        assert not any(r.error for r in results)
        if not jobs.busy:
            began = perf_counter()
            jobs.request(source)
            launches.append(perf_counter()-began)
    ms = 1000*(perf_counter()-start)/ticks
    jobs.flush()
    return dict(ms=ms, analyses=finished, launch_ms=1000*statistics.median(launches),
                poll_us=1e6*statistics.median(polls), alive=len(w.organisms))


def main(out, baseline):
    out.mkdir(parents=True, exist_ok=True)
    results, began = [], perf_counter()

    def left():
        return LIMIT-(perf_counter()-began)

    def save():
        (out/'results.json').write_text(json.dumps(results, indent=1))

    def run(name, command, parse=True):
        if left() <= 0:
            raise TimeoutError(f'15-minute limit reached before {name}')
        start = perf_counter()
        done = subprocess.run(command, capture_output=True, text=True, timeout=left())
        seconds = perf_counter()-start
        if done.returncode:
            raise RuntimeError(f'{name}: exit {done.returncode}\n{done.stdout[-2000:]}\n{done.stderr[-4000:]}')
        return json.loads(done.stdout.strip().splitlines()[-1]) if parse else dict(seconds=seconds)

    def add(name, result, **extra):
        results.append(dict(name=name, **extra, result=result))
        save()
        print(name, extra, {k: round(v, 3) if isinstance(v, float) else v for k, v in result.items()},
              f'at {perf_counter()-began:.0f}s', flush=True)

    child = [sys.executable, '-B', '-X', 'faulthandler', __file__, '--child']
    try:
        with tempfile.TemporaryDirectory() as folder:
            for number in range(3):
                for name, tree in (('before 5B', baseline), ('now', str(ROOT))):
                    add('recording', run('recording', child+['recording', tree, f'{folder}/{name[0]}{number}']),
                        tree=name)
            for number in range(3):
                for size in range(3):
                    for scenario in ('natural', 'scent'):
                        add('ticks', run('ticks', child+['ticks', str(size), scenario]), size=size, scenario=scenario)
            reports = sorted((ROOT/'reports').glob('*.csv'), key=lambda p: p.stat().st_size)
            samples = {'small': reports[0], 'large': reports[-1]}
            script = str(ROOT/'tools'/'Evolution-CSV-Analyser'/'analyse_evolution.py')
            for label, source in samples.items():
                for number in range(3):
                    add('analysis', run('analysis', [sys.executable, '-B', script, '--auto', str(source),
                                                     f'{folder}/{label}.md', str(source.stat().st_size)], False),
                        size=label, csv_bytes=source.stat().st_size)
            for number in range(3):
                add('ticks', run('ticks', child+['ticks', '0', 'natural']), size=0, scenario='alone')
                add('concurrent', run('concurrent', child+['concurrent', str(samples['large']), folder]))
    except (subprocess.TimeoutExpired, TimeoutError, RuntimeError) as exc:
        (out/'failure.txt').write_text(str(exc))
        print('STOPPED:', exc, flush=True)
        return 1
    print(f'{len(results)} runs in {perf_counter()-began:.0f}s', flush=True)
    return 0


if __name__ == '__main__':
    if sys.argv[1] == '--child':
        kind, *args = sys.argv[2:]
        if kind == 'ticks':
            result = bench.run_ticks(bench.SIZES[int(args[0])], args[1])
        elif kind == 'recording':
            Path(args[1]).mkdir(parents=True)
            result = recording(*args)
        else:
            result = concurrent(*args)
        print(json.dumps(result))
    else:
        sys.exit(main(Path(sys.argv[1]), sys.argv[2]))
