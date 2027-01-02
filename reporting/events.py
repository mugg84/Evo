"""Notable moments in a run's history, found when a report is written.

Pure functions of recorded data. An event needs a change that is both large and lasting,
so ordinary fluctuation is not reported. Events say what was observed, never why.
Adjust THRESHOLDS to make detection more or less sensitive.
"""
from statistics import median
from typing import NamedTuple

from simulation.diet import KINDS
from simulation.predation import STRATEGIES, UNCLASSIFIED

THRESHOLDS = dict(
    smooth_s=30,            # Population is a running median over this far either side.
    min_drop=20,            # A collapse or recovery moves at least this many creatures...
    collapse=.5,            # ...and at least this share below the preceding peak.
    recovery_factor=2.,     # Recovery: at least this multiple of the low point...
    recovery_share=.75,     # ...and this share of the preceding peak.
    bottleneck=.25,         # A recovered collapse down to this share of the peak.
    peak_growth=1.2,        # The highest point is reported if this far above the start.
    near=10, near_share=.05,  # Near extinction: this few, or this share of the start.
    hold_samples=3,         # A new level must last this many samples...
    hold_s=120,             # ...spanning at least this many simulated seconds.
    min_living=20,          # Creatures needed for a share of the population.
    min_trait_living=30,    # Creatures needed for a trait mean.
    share_shift=.20,        # Habitat share of the population.
    meat_shift=.10,         # Meat share of the energy eaten in an interval.
    hunted_shift=.25,       # Own kills as a share of the meat eaten.
    min_energy=500.,        # Energy eaten in an interval for the meat share.
    min_meat=200.,          # Meat energy eaten for the own-kill share.
    majority=.5,            # A diet class is dominant above this share.
    trait_percent=10.,      # Smallest trait shift, in points, for traits in per cent...
    trait_gene=.10,         # ...for body multipliers...
    trait_degrees=2.,       # ...for temperature traits...
    trait_neurons=2.,       # ...and for hidden neurons. Also at least one starting SD.
    depleted=.25, restored=.6, min_food=20,  # Against the early level of that food.
    species_bucket_s=120,   # Species events this close together are one line.
    per_series=3,           # Most events reported for one measurement.
)


class Event(NamedTuple):
    t: float
    kind: str
    text: str
    weight: int     # 3 major, 2 notable, 1 minor.


def clock(seconds):
    s = int(seconds)
    return f'{s//3600}:{s//60%60:02}:{s%60:02}'


def share(fraction):
    """A fraction as a whole per cent; something that is not nothing never reads as 0%."""
    return '<1%' if 0 < fraction < .005 else f'{fraction:.0%}'


def smooth(series, reach):
    """[(t, value)] with each value replaced by the median within `reach` seconds."""
    result, low, high = [], 0, 0
    for t, _ in series:
        while series[low][0] < t-reach:
            low += 1
        while high < len(series) and series[high][0] <= t+reach:
            high += 1
        result.append((t, median(v for _, v in series[low:high])))
    return result


def population(series, cfg=THRESHOLDS):
    """Events from [(t, alive)].

    Smoothed values decide what counts as an event. Every number and time in the
    description is one that was recorded.
    """
    if len(series) < 2:
        return []
    events = []
    initial = series[0][1]
    # A zero is the end of the world, not something the median should soften.
    living = [p for p in series if p[1] > 0]
    line = smooth(living, cfg['smooth_s']) if living else []
    top = max(line, key=lambda p: p[1], default=None)
    if top and top[1] >= max(initial*cfg['peak_growth'], initial+cfg['min_drop']):
        when, high = max(series, key=lambda p: p[1])
        events.append(Event(when, 'peak', f'Population peaked at {high}', 2))

    peak, trough, crossed = line[0] if line else (0, 0), None, 0
    since = series[0][0]  # Start of the stretch in which the next fall is described.

    def nearby(t, reached):
        """The first recorded sample around a smoothed time that satisfies the condition."""
        return next((p for p in series if p[0] >= t-cfg['smooth_s'] and p[1] > 0 and reached(p[1])), (t, None))

    def fall(until):
        """The event and its recorded low. Dated when the threshold was passed, not at the low."""
        high = max((p for p in series if since <= p[0] <= crossed), key=lambda p: p[1])
        low = min((p for p in series if high[0] < p[0] <= until), key=lambda p: p[1])
        limit = high[1]-max(cfg['min_drop'], cfg['collapse']*high[1])
        when = next((p[0] for p in series if p[0] >= max(high[0], crossed-cfg['smooth_s']) and p[1] <= limit), crossed)
        return Event(when, 'collapse',
                     f'Population collapse: fell from {high[1]} (at {clock(high[0])}) to '
                     f'{low[1]} (at {clock(low[0])}, {low[1]/high[1]-1:+.0%})', 3), low[1]
    for t, value in line:
        if trough is None:
            if value > peak[1]:
                peak = t, value
            elif peak[1]-value >= max(cfg['min_drop'], cfg['collapse']*peak[1]):
                trough, crossed = (t, value), t
        elif value < trough[1]:
            trough = t, value
        elif (value >= max(trough[1]*cfg['recovery_factor'], trough[1]+cfg['min_drop'])
              and value >= cfg['recovery_share']*peak[1]):
            needed = max(trough[1]*cfg['recovery_factor'], trough[1]+cfg['min_drop'], cfg['recovery_share']*peak[1])
            when, reached = nearby(t, lambda v: v >= needed)
            collapse, low = fall(when)
            events.append(collapse)
            narrow = trough[1] <= cfg['bottleneck']*peak[1]
            events.append(Event(when, 'bottleneck' if narrow else 'recovery',
                                (f'Recovered to {reached}' if reached is not None else 'Recovered')
                                + f' from a low of {low}' + (' (population bottleneck)' if narrow else ''),
                                3 if narrow else 2))
            peak, trough, since = (t, value), None, when
    if trough:
        events.append(fall(series[-1][0])[0])

    limit = max(cfg['near'], cfg['near_share']*initial)
    armed = initial > limit
    for t, value in series:
        if armed and 0 < value <= limit:
            events.append(Event(t, 'near_extinction', f'Near extinction: {value} creatures alive', 3))
            armed = False
        elif value > 3*limit:
            armed = True
    ended = next((t for t, value in series if not value), None)
    if ended is not None:
        events.append(Event(ended, 'extinction', 'Complete extinction', 3))
    return events


def shifts(series, threshold, cfg=THRESHOLDS):
    """Lasting level changes in [(t, value)]: (time first seen, old level, new level).

    The level is the median of the first samples. A change is reported once it has held,
    and then becomes the level that the next change is measured from.
    """
    hold = cfg['hold_samples']
    if len(series) <= hold:
        return []
    level = median(v for _, v in series[:hold])
    found, run, side = [], [], 0
    for t, value in series[1:]:
        direction = 1 if value-level >= threshold-1e-9 else -1 if level-value >= threshold-1e-9 else 0
        if direction != side:
            run, side = [], direction
        if not direction:
            continue
        run.append((t, value))
        if len(run) >= hold and t-run[0][0] >= cfg['hold_s']:
            new = median(v for _, v in run)
            found.append((run[0][0], level, new))
            level, run, side = new, [], 0
            if len(found) >= cfg['per_series']:
                break
    return found


def _moved(old, new):
    return 'rose' if new > old else 'fell'


def habitat(samples, cfg=THRESHOLDS):
    events = []
    for index, where in ((2, 'in water'), (0, 'on land')):
        series = [(s['t'], s['time_wet'][index]/sum(s['time_wet'])) for s in samples
                  if s.get('time_wet') and sum(s['time_wet']) >= cfg['min_living']]
        events += [Event(t, 'habitat', f'Share of creatures living mainly {where} {_moved(a, b)} from {share(a)} to {share(b)} (medians of samples)', 2)
                   for t, a, b in shifts(series, cfg['share_shift'], cfg)]
    return events


def diet(samples, cfg=THRESHOLDS):
    events = []
    # Which class holds a majority of the classified living, if any does, and for how long.
    current = candidate = None
    since = count = 0
    for s in samples:
        counts = s.get('diets')
        known = sum(counts[:UNCLASSIFIED]) if counts else 0
        if known < cfg['min_living']:
            continue
        best = max(range(UNCLASSIFIED), key=counts.__getitem__)
        if counts[best] <= cfg['majority']*known:
            count = 0
            continue
        if current is None:
            current = best
        if best == current:
            count = 0
            continue
        if best != candidate or not count:
            candidate, since, count = best, s['t'], 0
        count += 1
        if count >= cfg['hold_samples'] and s['t']-since >= cfg['hold_s']:
            events.append(Event(since, 'diet', f'Most classified creatures changed from '
                                f'{STRATEGIES[current].lower()} to {STRATEGIES[best].lower()}', 2))
            current, count = best, 0

    # Intake between neighbouring samples, so that old meals do not hide a change.
    meat_share, hunted_share = [], []
    for a, b in zip(samples, samples[1:]):
        gains = [b[k]-a[k] for k in ('algae_gain', 'fruit_gain', 'fungi_gain', 'meat_gain')]
        if min(gains) >= 0 and sum(gains) >= cfg['min_energy']:
            meat_share.append((b['t'], gains[3]/sum(gains)))
        if 'own_energy' in a and 'own_energy' in b:
            own, other = b['own_energy']-a['own_energy'], b['scavenged_energy']-a['scavenged_energy']
            if own >= 0 and other >= 0 and own+other >= cfg['min_meat']:
                hunted_share.append((b['t'], own/(own+other)))
    events += [Event(t, 'meat', f'Meat share of energy eaten {_moved(a, b)} from {share(a)} to {share(b)} (medians of intervals)', 2)
               for t, a, b in shifts(meat_share, cfg['meat_shift'], cfg)]
    events += [Event(t, 'predation', f'Share of meat from own kills (the rest scavenged) {_moved(a, b)} '
                     f'from {share(a)} to {share(b)} (medians of intervals)', 2)
               for t, a, b in shifts(hunted_share, cfg['hunted_shift'], cfg)]
    return events


def trait_floor(name, cfg=THRESHOLDS):
    if name.endswith('_pct'):
        return cfg['trait_percent']
    if name.endswith('_C'):
        return cfg['trait_degrees']
    if name == 'neurons':
        return cfg['trait_neurons']
    return cfg['trait_gene']


def traits(samples, labels, cfg=THRESHOLDS):
    """labels: {trait name: (label, unit, scale)}."""
    events = []
    names = {name for s in samples for name in s.get('traits', {})}
    for name in sorted(names):
        rows = [(s['t'], *s['traits'][name]) for s in samples
                if name in s.get('traits', {}) and s['alive'] >= cfg['min_trait_living']]
        if not rows:
            continue
        label, unit, scale = labels.get(name, (name, '', 1))
        threshold = max(trait_floor(name, cfg), rows[0][2]*scale)
        series = [(t, mean*scale) for t, mean, _ in rows]
        events += [Event(t, 'trait', f'Mean {label.lower()} (inherited) {_moved(a, b)} from {a:.3g}{unit} to {b:.3g}{unit} (medians of samples)', 1)
                   for t, a, b in shifts(series, threshold, cfg)]
    return events


def resources(samples, cfg=THRESHOLDS):
    events = []
    for kind in KINDS:
        series = [(s['t'], s['food_'+kind]) for s in samples]
        base = median(v for _, v in series[:5]) if series else 0
        if base < cfg['min_food']:
            continue
        low, run, found = False, [], 0
        for t, value in series:
            crossed = value >= cfg['restored']*base if low else value <= cfg['depleted']*base
            run = [*run, (t, value)] if crossed else []
            if run and len(run) >= cfg['hold_samples'] and t-run[0][0] >= cfg['hold_s']:
                low, found = not low, found+1
                text = (f'{kind.title()} on the ground stayed below {cfg["depleted"]:.0%} of its early level '
                        f'({run[-1][1]:.0f} against an early median of {base:.0f})' if low else
                        f'{kind.title()} on the ground returned to {run[-1][1]:.0f} (early median {base:.0f})')
                events.append(Event(run[0][0], 'resource', text, 2))
                run = []
                if found >= cfg['per_series']:
                    break
    return events


def species(entries, cfg=THRESHOLDS):
    """entries: (seconds, group, 'confirmed' or 'extinct')."""
    events = []
    for kind, verb in (('confirmed', 'confirmed'), ('extinct', 'disappeared')):
        bucket = []
        for entry in [*sorted(e for e in entries if e[2] == kind), None]:
            if bucket and (entry is None or entry[0]-bucket[0][0] > cfg['species_bucket_s']):
                names = ', '.join(f'S{g}' for _, g, _ in bucket[:6]) + (', …' if len(bucket) > 6 else '')
                noun = 'species' if len(bucket) > 1 else 'Species'
                text = f'{len(bucket)} {noun} {verb} ({names})' if len(bucket) > 1 else f'{noun} {names} {verb}'
                events.append(Event(bucket[0][0], 'species', text, 1))
                bucket = []
            if entry:
                bucket.append(entry)
    return events


def settings(changes, hz):
    ticks = {}
    for c in changes:
        ticks.setdefault(c['tick'], []).append(c)
    events = []
    for tick, group in ticks.items():
        parts = [f'{c["name"]} {c["previous"]} → {c["new"]}' for c in group[:4]]
        more = f' and {len(group)-4} more' if len(group) > 4 else ''
        events.append(Event(tick/hz, 'settings', 'Settings changed: ' + '; '.join(parts) + more, 3))
    return events


def detect(alive, samples, species_entries, changes, hz, labels, cfg=THRESHOLDS):
    """Every event, oldest first. alive is [(t, count)] at the finest recorded resolution."""
    found = (population(alive, cfg) + habitat(samples, cfg) + diet(samples, cfg) + traits(samples, labels, cfg)
             + resources(samples, cfg) + species(species_entries, cfg) + settings(changes, hz))
    return sorted(found, key=lambda e: (e.t, -e.weight, e.text))
