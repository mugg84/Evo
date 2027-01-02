"""One living organism at one moment, as a self-contained HTML profile.

`capture` reads everything at once; `render` and `save` use only what it returned, so the
simulation may move on in between. Reading only: no random numbers and no decisions.
Only recorded measurements appear. Anything the world does not record is left out or said
to be unrecorded.
"""
from datetime import datetime
import math

from graphics.inspector import Inspector, adaptation, mating_status
from graphics.portrait import portrait, WIDTH as PICTURE_WIDTH
from reporting import store
from reporting.charts import esc
from reporting.data import TRAIT_LABELS, LIMB_TRAITS, clock
from reporting.html import STYLE, FOOD, table, section
from simulation import recent, report_metrics
from simulation.habitat_report import MIN_SECONDS
from simulation.predation import STRATEGIES, UNCLASSIFIED, MIN_FEEDS, Hunter, HERBIVORE_BELOW, CARNIVORE_ABOVE
from simulation.redesign import OXYGEN_GAIN
from simulation.respiration import basal_factor
from version import VERSION

GROUPS = (('Size, shape, muscle and agility', ('size', 'muscle', 'agility', 'aspect', 'metabolism')),
          ('Tail and fins', ('tail', 'fins')),
          ('Movement and respiration', ('swim_mean_pct', 'water_uptake_mean_pct')),
          ('Temperature', ('thermal_optimum_C', 'thermal_tolerance_C')),
          ('Jaws and armour', ('attack_mean_pct', 'armour_mean_pct')),
          ('Senses', ('senses', 'vision', 'night_gene_mean_pct', 'smell_gene_mean_pct')),
          ('Digestive efficiency', ('algae_digestion_pct', 'fruit_digestion_pct', 'fungi_digestion_pct',
                                    'meat_digestion_mean_pct')),
          ('Brain', ('neurons',)))
COMPARE_MIN = 10        # Fewer other creatures than this: no "higher than" statements in the description.
UNUSUAL = .9            # Share of the others a value must exceed, or fall below, to be marked.
NEWBORN_SECONDS = 30
SKY, HIGH, LOW = '#257de0', '#e0731d', '#6a4ce2'

EXTRA_STYLE = """
.portrait{display:block;width:100%;height:auto;border-radius:8px}
.facts{display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:0 22px}
.facts table{align-self:start}
.lead{font-size:16px;line-height:1.6;margin:0}
.warn{border-left:4px solid #f2a600;background:#fff8e6;padding:8px 12px;margin:10px 0 0}
.bars{display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:0 22px}
"""


# ----- capture -----

def _trait_active(world, name):
    genetics = world.genetics
    if name in LIMB_TRAITS:
        return bool(genetics and genetics.appendages)
    if name == 'metabolism':
        return bool(genetics and genetics.metabolic)
    if name == 'aspect':
        return bool(genetics and genetics.shape_enabled)
    return report_metrics.TRAITS[name][0](world)


def _traits(world, o):
    """Every active inherited trait with its place among the living."""
    result = {}
    for name, (label, unit, scale) in TRAIT_LABELS.items():
        if not _trait_active(world, name):
            continue
        value = report_metrics.TRAITS[name][1]
        own = float(value(world, o))*scale
        data = [float(value(world, x))*scale for x in world.organisms]
        others = [float(value(world, x))*scale for x in world.organisms if x is not o]
        n = len(data)
        mean = sum(data)/n
        tiny = 1e-9*max(1., abs(mean))
        result[name] = dict(
            label=label, unit=unit, value=own, mean=mean,
            sd=math.sqrt(sum((v-mean)**2 for v in data)/n), low=min(data), high=max(data),
            above=sum(v < own-tiny for v in others)/len(others) if others else None,
            below=sum(v > own+tiny for v in others)/len(others) if others else None,
            others=len(others))
    return result


def _relative(world, uid):
    """A short record of a parent, living or dead."""
    book = world.lineage
    life, hunter = book.inspect(uid, world.web)
    alive = uid in book.living
    end = world.history.tick if alive else life.death
    return dict(uid=uid, alive=alive, generation=life.generation, born=life.born/world.ticks_per_second,
                age=(end-life.born)/world.ticks_per_second, offspring=len(life.children),
                parents=[p for p in (life.parent, life.second_parent) if p])


def _behaviour(world, o, life):
    """Feeding and combat counters, lifetime and over the recent window."""
    if not world.web:
        return None
    hz, tick = world.ticks_per_second, world.history.tick
    h = world.web.records[o.uid]
    counted_from = max(life.born, world.lineage.start, world.web.start)
    window, seconds = recent.since(world, world.web, o)
    return dict(seconds=(tick-counted_from)/hz, plants=h.nonmeat, scavenged=h.carrion,
                hunted=h.hunted, meals=h.feeds, strikes=h.strikes, kills=h.kills, diet=h.strategy(),
                recent=dict(seconds=seconds, plants=window.plants, scavenged=window.scavenged, hunted=window.hunted,
                            meals=window.meals, strikes=window.strikes, kills=window.kills,
                            diet=Hunter(nonmeat=window.plants, carrion=window.scavenged, hunted=window.hunted,
                                        feeds=window.meals).strategy()))


def capture(world, config, uid):
    o = world.lineage.living.get(uid)
    if o is None:
        raise ValueError('That creature is no longer alive.')
    book, tick, hz = world.lineage, world.history.tick, world.ticks_per_second
    life = book.records[uid]
    body = o.body
    capacity = body.capacity if body else world.max_energy
    threshold = body.threshold if body else world.reproduction_threshold
    observed = (tick-max(life.born, book.start))/hz
    experiment = getattr(world, 'experiment', None)
    run = store.ensure_run(world)
    image, magnify = portrait(world, o)
    species = None
    if world.survey:
        code, similarity = world.survey.identify(world, o)
        if code != 'Updating':
            species = dict(code=code, confirmed=code.startswith('S'), similarity=similarity)

    d = dict(
        uid=uid, tick=tick, seconds=tick/hz, time=clock(tick/hz), written=datetime.now().strftime('%Y-%m-%d %H:%M'),
        version=VERSION, seed=config['world']['random_seed'],
        run=run['id'], world_created=run['created'],
        experiment=dict(name=experiment['name'], id=experiment['id']) if experiment else None,
        daylight=world.daylight.label if world.daylight else None,
        population=len(world.organisms), species=species,
        age=(tick-o.born_tick)/hz, born=o.born_tick/hz, observed=observed,
        juvenile=world.mating.immature(o, tick), maturity=world.mating.maturity_ticks/hz,
        generation=life.generation, tracked_since=book.start/hz, root=life.root,
        parents=[_relative(world, p) for p in (life.parent, life.second_parent) if p],
        image=image, magnify=magnify, traits=_traits(world, o),
        features=dict(genetics=bool(world.genetics),
                      appendages=bool(world.genetics and world.genetics.appendages),
                      diet=bool(world.diet), predation=bool(world.web), terrain=bool(world.terrain),
                      swimming=bool(world.mobility), respiration=bool(world.respiration),
                      temperature=bool(world.climate), sleep=bool(world.rest), shelter=bool(world.shelter),
                      night=bool(world.night_enabled), smell=bool(world.perception.smell),
                      vision=bool(world.perception.vision)),
        swim=o.swim if world.mobility else None, aquatic=o.aquatic if world.respiration else None,
        adaptation=adaptation(life) if world.terrain and world.mobility and world.respiration else None,
    )

    # Physiology now.
    state = [('Energy', f'{o.energy:.1f} of {capacity:.1f} ({o.energy/capacity:.0%})'),
             ('Activity', 'Asleep' if o.sleeping else 'Awake')]
    if world.web:
        state.append(('Health', f'{world.web.records[uid].health:.1%}'))
    if world.respiration:
        state.append(('Oxygen reserve', f'{o.oxygen:.1%}'))
        state.append(('Oxygen change per second (shown up to ±5%)', f'{o.oxygen_trend/OXYGEN_GAIN:+.2%}'))
    if world.rest:
        rules = world.sleep_rules
        span = rules['exhaustion_full']-rules['exhaustion_onset']
        tired = min(1., max(0., (o.fatigue-rules['exhaustion_onset'])/span))**rules['exhaustion_exponent']
        state += [('Fatigue', f'{o.fatigue:.2f} of {rules["fatigue_limit"]:g}'), ('Exhaustion', f'{tired:.0%}')]
        if o.sleeping:
            state.append(('Current sleep bout', f'{(tick-o.sleep_tick+1)/hz:.1f} s'))
    if world.web:
        state += [('Recent damage', f'{o.hurt:.2f} health units'),
                  ('Pain', f'{o.pain:.1%}' if world.perception.pain else 'Off')]
    d['energy_pct'] = 100*o.energy/capacity
    d['state'] = state

    derived = [('Energy capacity', f'{capacity:.1f}'), ('Energy needed to reproduce', f'{threshold:.1f}'),
               ('Maximum speed on the body alone', f'{body.speed if body else world.speed:.2f} units/s'),
               ('Maximum turning rate', f'{math.degrees(body.turn if body else world.max_turn):.0f} °/s'),
               ('Mouth reach', f'{body.reach if body else world.feeding_radius:.2f} units'),
               ('Basal energy cost (body)', f'{body.basal if body else world.basal_rate:.3f} /s')]
    if world.web:
        h = world.web.records[uid]
        derived += [('Energy per strike', f'{world.mouth.strike_cost(h.attack):.3f}'),
                    ('Damage blocked by armour', f'{1-1/world.armour.divisor(h.armour):.1%}'),
                    ('Jaw, armour and meat-gut upkeep',
                     f'{world.mouth.jaw_upkeep*h.attack**2+world.armour.cost(h.armour)+world.mouth.meat_upkeep*h.meat**2:.4f} /s')]
    d['derived'] = derived

    # Food eaten and combat.
    d['items'] = {name: life.meals[i] for i, name in enumerate(('Algae', 'Fruit', 'Fungi'))}
    d['behaviour'] = _behaviour(world, o, life)
    d['recent_window'] = recent.WINDOW

    sleep = None
    if world.rest:
        sleep = dict(day=o.day_rest/o.days if o.days else None, night=o.night_rest/o.nights if o.nights else None,
                     day_seconds=o.days/hz, night_seconds=o.nights/hz)
    d['sleep'] = sleep

    # Habitat.
    habitat = None
    if world.terrain:
        wet = world.terrain.in_water(o.x, o.y)
        now = [('Position now', f'{"Water" if wet else "Land"} at x {o.x:.0f}, y {o.y:.0f}')]
        if world.respiration:
            uptake = o.aquatic if wet else 1-o.aquatic
            now.append(('Basal cost adjustment here', f'{basal_factor(uptake, world.respiratory_swing)-1:+.1%}'))
        if world.shelter:
            kind, level = world.shelter.describe(o)
            now.append(('Shelter', f'{kind} {level:.0%}'))
        if world.climate:
            local = Inspector.local_temperature(world, o)
            now += [('Local temperature', f'{local:.1f} °C'),
                    ('Temperature energy penalty here', f'+{o.thermal.penalty(local):.1%}')]
        habitat = dict(wet=life.wet/hz, land=max(0., observed-life.wet/hz),
                       share=life.wet/hz/observed if observed else None, enough=observed >= MIN_SECONDS, now=now)
    d['habitat'] = habitat

    # Reproduction and lineage.
    children = [(c, c in book.living) for c in life.children]
    d['children'] = children
    d['mating'] = [('Status', mating_status(world, o, tick)),
                   ('Willingness (brain output)', '–' if o.willingness is None else f'{o.willingness:.1%}'),
                   ('Willingness needed', f'{world.mating.willingness_pct:g}%'),
                   ('Cooldown left', f'{max(0, o.ready_tick-tick)/hz:.1f} s')]

    # Brain and senses.
    brain = o.brain
    weights = brain.hidden.size+brain.output.size+(0 if brain.feedback is None else brain.feedback.size)
    d['neurons'] = len(brain.ids)
    d['brain'] = [('Hidden neurons', str(len(brain.ids))), ('Inputs', str(world.inputs)),
                  ('Outputs', str(brain.output.shape[1])), ('Weights and biases', f'{weights:,}'),
                  ('Recurrent feedback', 'Off' if brain.feedback is None else 'On'),
                  ('Sensory memory', 'On' if world.memory else 'Off'),
                  ('Neuron upkeep', f'{len(brain.ids)*world.structure.cost:.4f} /s')]
    reach = body.range if body else world.sensory_range
    degrees = min(360., world.base_angle*(body.genes.vision if body else 1.))
    senses = [('Directional vision', 'On' if world.perception.vision else 'Off'),
              ('Field of view', f'{degrees:.1f}°'), ('Sight range in full light', f'{reach:.1f} units'),
              ('Sight range now', f'{reach*world.visibility(o.night_trait):.1f} units'),
              ('Night vision', f'{o.night_trait:.1%}' if world.night_enabled else 'Off'),
              ('Smell sensitivity', f'{o.smell_trait:.1%}' if world.perception.smell else 'Off'),
              ('Touch', 'On' if world.perception.touch and world.interactions else 'Off'),
              ('Vibration', 'On' if world.perception.vibration and world.interactions else 'Off'),
              ('Pain', 'On' if world.perception.pain and world.web else 'Off')]
    d['senses'] = senses
    d['description'], d['cautions'] = describe(d)
    return d


# ----- the description: fixed rules over the captured values -----

def duration(seconds):
    s = int(seconds)
    if s < 60:
        return f'{s} s'
    if s < 3600:
        return f'{s//60} min {s%60:02} s'
    return f'{s//3600} h {s//60%60:02} min'


def plural(n, word, many=None):
    return f'{n:,} {word if n == 1 else many or word+"s"}'


def _listing(parts):
    return parts[0] if len(parts) == 1 else ', '.join(parts[:-1])+' and '+parts[-1]


def _standing(d):
    """The traits furthest from most of the living, as words."""
    names = dict(size='size', muscle='muscle', agility='agility', senses='senses', vision='field of vision',
                 tail='tail', fins='fins', swim_mean_pct='swimming', water_uptake_mean_pct='water oxygen uptake',
                 attack_mean_pct='jaw attack', armour_mean_pct='armour', meat_digestion_mean_pct='meat digestion',
                 algae_digestion_pct='algae digestion', fruit_digestion_pct='fruit digestion',
                 fungi_digestion_pct='fungi digestion', night_gene_mean_pct='night vision',
                 smell_gene_mean_pct='smell', neurons='hidden neuron count')
    high, low = [], []
    for key, name in names.items():
        t = d['traits'].get(key)
        if not t or t['others'] < COMPARE_MIN:
            continue
        if t['above'] >= .8:
            high.append((t['above'], name))
        elif t['below'] >= .8:
            low.append((t['below'], name))
    return [[name for _, name in sorted(side, key=lambda x: -x[0])[:3]] for side in (high, low)]


def describe(d):
    """(sentences, cautions). Statements come only from the captured measurements."""
    sentences, cautions = [], []
    b, habitat = d['behaviour'], d['habitat']
    stage = 'juvenile' if d['juvenile'] else 'adult'
    where = ''
    if habitat and habitat['enough']:
        share = habitat['share']
        where = ('predominantly aquatic ' if share >= .8 else 'predominantly terrestrial ' if share <= .2
                 else 'land-and-water ')
    diet = {0: 'herbivore', 1: 'omnivore', 2: 'carnivore'}.get(b['diet']) if b else None
    noun = f'{where}{diet}' if diet else f'{where}{stage}'.strip()
    article = 'An' if noun[0] in 'aeiou' else 'A'
    tail = f', {stage}' if diet else ''
    sentences.append(f'{article} {noun}{tail}, {duration(d["age"])} old, generation {d["generation"]}.')

    if d['age'] < NEWBORN_SECONDS:
        cautions.append(f'Newborn: only {duration(d["observed"])} of life observed. Behaviour, diet and habitat '
                        'use cannot yet be described.')
    elif d['observed'] < recent.OBSERVED:
        cautions.append(f'Young record: {duration(d["observed"])} observed. Habits seen so far may not be typical.')

    high, low = _standing(d)
    if high or low:
        parts = []
        if high:
            parts.append(f'above most of the living in {_listing(high)}')
        if low:
            parts.append(f'below most of them in {_listing(low)}')
        sentences.append(f'Its inherited {"traits are " if len(high)+len(low) > 1 else "trait is "}'
                         f'{", and ".join(parts)}.')

    if habitat:
        if habitat['enough']:
            sentences.append(f'It has spent {habitat["share"]:.0%} of its observed life in water.')
        elif d['age'] >= NEWBORN_SECONDS:
            cautions.append(f'Habitat use is based on under {MIN_SECONDS} s and is not classified.')
    if d['swim'] is not None and d['aquatic'] is not None:
        sentences.append(f'Inherited swimming is {d["swim"]:.0%} and oxygen uptake is {d["aquatic"]:.0%} in water '
                         f'against {1-d["aquatic"]:.0%} in air.')

    if b:
        meat = b['scavenged']+b['hunted']
        eaten = b['plants']+meat
        if not eaten:
            sentences.append('No feeding has been recorded.')
        else:
            if b['diet'] == UNCLASSIFIED:
                sentences.append(f'It has {plural(b["meals"], "feeding event")}, too few to classify its diet '
                                 f'({MIN_FEEDS} needed).')
            if not meat:
                sentences.append('All of its recorded feeding energy came from plants and fungi.')
            else:
                how = ('all of it scavenged' if not b['hunted'] else 'all of it from its own kills'
                       if not b['scavenged'] else 'mostly from scavenging' if b['scavenged'] > b['hunted']
                       else 'mostly from its own kills')
                sentences.append(f'Meat supplied {_share(meat, eaten)} of its feeding energy, {how}.')
        digest = d['traits'].get('meat_digestion_mean_pct')
        if digest and digest['others'] >= COMPARE_MIN and digest['above'] >= .8 and eaten and meat < HERBIVORE_BELOW*eaten:
            sentences.append('Its meat digestion is comparatively efficient, but it has depended very little on meat.')
        if b['strikes']:
            sentences.append(f'It has struck {plural(b["strikes"], "time")} and made {plural(b["kills"], "kill")}.')
        elif d['age'] >= NEWBORN_SECONDS:
            sentences.append(f'No strikes on other creatures were recorded in {duration(b["seconds"])}.')
    elif sum(d['items'].values()):
        sentences.append(f'It has eaten {plural(sum(d["items"].values()), "food item")}; predation is switched off.')

    young = len(d['children'])
    if young:
        sentences.append(f'It has produced {plural(young, "offspring", "offspring")}.')
    elif d['juvenile']:
        sentences.append(f'It is not yet mature ({duration(d["maturity"])} needed) and has no offspring.')
    else:
        sentences.append('It has no offspring so far.')
    return sentences, cautions


def _share(part, whole):
    value = part/whole
    return '<1%' if 0 < value < .01 else '>99%' if .99 < value < 1 else f'{value:.0%}'


# ----- drawing the values -----

def _number(value, unit):
    return f'{value:.1f}{unit}' if unit else f'{value:.3f}' if abs(value) < 10 else f'{value:.1f}'


def _extreme(t):
    if t['above'] is None:
        return None
    return 'high' if t['above'] >= UNUSUAL else 'low' if t['below'] >= UNUSUAL else None


def _comparison_chart(names, traits):
    """One row per trait: the living range, mean ± SD, and this creature."""
    left, right = 190, 560
    rows = [traits[n] for n in names]
    height = 26*len(rows)+4
    out = []
    for i, t in enumerate(rows):
        y = 15+26*i
        span = t['high']-t['low']

        def x(v, t=t, span=span):
            return left+(right-left)*((v-t['low'])/span if span > 1e-9 else .5)

        mark = _extreme(t)
        colour = HIGH if mark == 'high' else LOW if mark == 'low' else SKY
        band = x(max(t['low'], t['mean']-t['sd'])), x(min(t['high'], t['mean']+t['sd']))
        tied = None if t['above'] is None else 1-t['above']-t['below']
        note = ('only one alive' if tied is None else f'same as {tied:.0%}' if tied >= .5
                else f'higher than {t["above"]:.0%}')
        out.append(
            f'<text x="0" y="{y+4}" font-size="13" fill="#1f2a37">{esc(t["label"])}</text>'
            f'<line x1="{left}" x2="{right}" y1="{y}" y2="{y}" stroke="#cfd6de" stroke-width="2"/>'
            f'<rect x="{band[0]:.1f}" y="{y-5}" width="{max(1, band[1]-band[0]):.1f}" height="10" fill="#dfe5ec"/>'
            f'<line x1="{x(t["mean"]):.1f}" x2="{x(t["mean"]):.1f}" y1="{y-8}" y2="{y+8}" stroke="#5b6875" stroke-width="2"/>'
            f'<circle cx="{x(t["value"]):.1f}" cy="{y}" r="6.5" fill="{colour}" stroke="#fff" stroke-width="1.5"/>'
            f'<text x="{right+16}" y="{y+4}" font-size="13" font-weight="700" fill="{colour if mark else "#1f2a37"}">'
            f'{esc(_number(t["value"], t["unit"]))}</text>'
            f'<text x="760" y="{y+4}" font-size="11" fill="#6b7785" text-anchor="end">{esc(note)}</text>')
    return f'<svg viewBox="0 0 760 {height}" role="img" aria-label="Trait comparison">{"".join(out)}</svg>'


def _bars(title, rows, note=''):
    """rows are (label, share 0..1, text, colour)."""
    out = []
    for i, (label, value, text, colour) in enumerate(rows):
        y = 14+24*i
        out.append(f'<text x="0" y="{y+4}" font-size="12" fill="#1f2a37">{esc(label)}</text>'
                   f'<rect x="120" y="{y-7}" width="180" height="14" fill="#eef1f4"/>'
                   f'<rect x="120" y="{y-7}" width="{180*max(0, min(1, value)):.1f}" height="14" fill="{colour}"/>'
                   f'<text x="308" y="{y+4}" font-size="12" fill="#1f2a37">{esc(text)}</text>')
    svg = (f'<svg viewBox="0 0 420 {24*len(rows)+4}" role="img" aria-label="{esc(title)}">{"".join(out)}</svg>'
           if rows else '')
    return (f'<figure><figcaption>{esc(title)}</figcaption>{svg}'
            f'{f"<p class=note>{esc(note)}</p>" if note else ""}</figure>')


def _pairs(rows, head=('Measure', 'Value')):
    return table(head, rows, (1,))


def _note(text):
    return f'<p class=note>{esc(text)}</p>'


# ----- sections -----

def _identity(d, name):
    species = d['species']
    group = (f'{species["code"]} ({"species" if species["confirmed"] else "candidate group"}), '
             f'{species["similarity"]:.1f}% similar to its reference' if species else 'Not available')
    rows = [('Organism identifier', f'#{d["uid"]}'), ('Species or candidate group', group),
            ('Generation' if not d['tracked_since'] else 'Tracked generation', str(d['generation'])),
            ('Age', f'{duration(d["age"])} ({d["age"]:.1f} s), {"juvenile" if d["juvenile"] else "adult"}'),
            ('Born at simulated time', clock(d['born'])),
            ('Snapshot at simulated time', f'{d["time"]} ({d["seconds"]:.1f} s, tick {d["tick"]:,})')]
    if name:
        rows.insert(0, ('Name', name))
    if d['daylight']:
        rows.append(('World clock', d['daylight']))
    parents = ', '.join(f'#{p["uid"]}' for p in d['parents']) or 'No parents recorded (founder)'
    rows += [('Parents', parents), ('Earliest ancestor, first-parent line', f'#{d["root"]}'),
             ('World', f'seed {d["seed"]}, id {d["run"]}, created {d["world_created"].replace("T", " ")}'),
             ('Experiment', f'{d["experiment"]["name"]} ({d["experiment"]["id"]})' if d['experiment'] else 'Not part of an experiment'),
             ('Living population at snapshot', f'{d["population"]:,}')]
    picture = (f'<img class="portrait" width="{PICTURE_WIDTH}" src="{d["image"]}" alt="Creature #{d["uid"]}">'
               + _note('Drawn from the simulator\'s own artwork, facing right. Proportions, tail, fins, jaws, armour '
                       'and sensory stalks follow its traits (art rounds them to steps); colour shows swimming and '
                       f'oxygen traits, brightness current energy. Scale bar: 10 world units; {d["magnify"]:.1f} '
                       'pixels per unit before the page is resized.'))
    return section('Specimen', picture, _pairs(rows, ('Identity', '')))


def _description(d):
    cautions = ''.join(f'<p class=warn>{esc(c)}</p>' for c in d['cautions'])
    return section('Description', f'<p class=lead>{esc(" ".join(d["description"]))}</p>', cautions,
                   _note('Composed by fixed rules from the measurements below. "Most of the living" means at least '
                         '80% of the other creatures alive at this moment.'))


def _condition(d):
    return section('Current physiological condition',
                   f'<div class=facts>{_pairs(d["state"], ("Now", ""))}{_pairs(d["derived"], ("From its traits", ""))}</div>')


def _traits_section(d):
    traits = d['traits']
    parts = [_note(f'Dot: this creature. Tick and grey band: living mean ± one standard deviation. Line: lowest to '
                   f'highest living value, on its own scale per row. Orange: higher than {UNUSUAL:.0%} of the '
                   f'others; violet: lower than {UNUSUAL:.0%}. A difference from the average is not better or worse.')]
    for title, names in GROUPS:
        names = [n for n in names if n in traits]
        if names:
            parts.append(f'<h3>{esc(title)}</h3>'+_comparison_chart(names, traits))
    rows = [(t['label'], _number(t['value'], t['unit']), _number(t['mean'], t['unit']), _number(t['sd'], t['unit']),
             _number(t['low'], t['unit']), _number(t['high'], t['unit']),
             '–' if t['above'] is None else f'{t["above"]:.0%}', '–' if t['below'] is None else f'{t["below"]:.0%}')
            for _, names in GROUPS for t in (traits[n] for n in names if n in traits)]
    parts.append('<h3>All values</h3>'+table(('Trait', 'This', 'Mean', 'SD', 'Lowest', 'Highest', 'Above', 'Below'), rows))
    parts.append(_note('Above / Below: share of the other living creatures with a lower / higher value. The mean '
                       'and SD include this creature.'))
    features = d['features']
    off = [label for key, label in (('genetics', 'body genetics'), ('appendages', 'tails and fins'),
                                    ('diet', 'plant digestion traits'), ('predation', 'predation, jaws and armour'),
                                    ('swimming', 'swimming traits'), ('respiration', 'respiration'),
                                    ('temperature', 'temperature'), ('night', 'night vision'), ('smell', 'smell'))
           if not features[key]]
    if off:
        parts.append(_note(f'Switched off in this world, so not shown: {", ".join(off)}.'))
    return section('Inherited traits against the living population', *parts)


def _diet_section(d):
    traits, b = d['traits'], d['behaviour']
    inherited = [(label, traits[key]['value']/100, f'{traits[key]["value"]:.1f}%', FOOD[label])
                 for label, key in (('Algae', 'algae_digestion_pct'), ('Fruit', 'fruit_digestion_pct'),
                                    ('Fungi', 'fungi_digestion_pct'), ('Meat', 'meat_digestion_mean_pct'))
                 if key in traits]
    left = _bars('Inherited: what it can digest', inherited, '' if inherited else 'Digestion traits are switched off.')
    parts = []
    if b:
        eaten = b['plants']+b['scavenged']+b['hunted']
        actual = [(label, value/eaten if eaten else 0, f'{value:.1f} ({_share(value, eaten) if eaten else "–"})', colour)
                  for label, value, colour in (('Plants & fungi', b['plants'], FOOD['Algae']),
                                               ('Scavenged meat', b['scavenged'], '#ee7fac'),
                                               ('Own kills', b['hunted'], FOOD['Meat']))]
        right = _bars('Actual: where its energy came from', actual, 'Energy absorbed over its recorded life.')
    else:
        right = _bars('Actual: where its energy came from', [], 'Not recorded: predation is switched off.')
    parts.append(f'<div class=bars>{left}{right}</div>')
    parts.append(table(('Food items eaten', 'Algae', 'Fruit', 'Fungi'),
                       [('Lifetime count', *(f'{d["items"][k]:,}' for k in ('Algae', 'Fruit', 'Fungi')))]))
    if b:
        parts.append(_note('Energy is recorded for plants and fungi together, not for each of the three. A meal is '
                           'one plant or fungus item, or one carcass however many bites.'))
        parts.append(_note(f'Diet class: meat share of lifetime energy, herbivore under {HERBIVORE_BELOW:.0%}, '
                           f'carnivore over {CARNIVORE_ABOVE:.0%}, unclassified under {MIN_FEEDS} meals. It describes '
                           'what was eaten, not how the meat was obtained or how aggressive the creature is.'))
    return section('Digestive efficiency and actual nutrition', *parts)


def _combat_section(d):
    b = d['behaviour']
    parts = []
    if b:
        r = b['recent']

        def minute(count, seconds):
            return f'{count*60/seconds:.2f}' if seconds >= 1 else '–'

        def meat(x):
            total = x['plants']+x['scavenged']+x['hunted']
            return _share(x['scavenged']+x['hunted'], total) if total else '–'

        def diet(x):
            return STRATEGIES[x['diet']] if x['meals'] >= MIN_FEEDS else 'Too few meals'

        rows = [('Time covered', duration(b['seconds']), duration(r['seconds'])),
                ('Diet class', diet(b), diet(r)), ('Meat share of energy', meat(b), meat(r)),
                ('Plants & fungi energy', f'{b["plants"]:.1f}', f'{r["plants"]:.1f}'),
                ('Scavenged energy', f'{b["scavenged"]:.1f}', f'{r["scavenged"]:.1f}'),
                ('Own-kill energy', f'{b["hunted"]:.1f}', f'{r["hunted"]:.1f}'),
                ('Meals', f'{b["meals"]:,}', f'{r["meals"]:,}'),
                ('Meals per minute', minute(b['meals'], b['seconds']), minute(r['meals'], r['seconds'])),
                ('Strikes', f'{b["strikes"]:,}', f'{r["strikes"]:,}'),
                ('Strikes per minute', minute(b['strikes'], b['seconds']), minute(r['strikes'], r['seconds'])),
                ('Kills', f'{b["kills"]:,}', f'{r["kills"]:,}')]
        parts.append(table(('Feeding and combat', 'Lifetime', f'Last {d["recent_window"]} s or less'), rows))
        if b['seconds'] < recent.OBSERVED:
            parts.append(f'<p class=warn>Only {duration(b["seconds"])} observed: too little to describe habits.</p>')
        parts.append(_note('Strikes (attacks attempted), kills and scavenged meat are measured separately.'))
    else:
        parts.append(_note('Predation is switched off: no strikes, kills or meat are possible.'))
    s = d['sleep']
    if s:
        rows = [(label, '–' if share is None else f'{share:.0%}', duration(seconds))
                for label, share, seconds in (('Day', s['day'], s['day_seconds']),
                                              ('Night', s['night'], s['night_seconds']))]
        parts.append('<h3>Sleep</h3>'+table(('Period', 'Share asleep', 'Time observed'), rows))
    else:
        parts.append(_note('Sleep is switched off in this world.'))
    return section('Feeding, combat and sleep', *parts)


def _habitat_section(d):
    h = d['habitat']
    if not h:
        return section('Habitat', _note('This world has no terrain.'))
    inherited = []
    if d['swim'] is not None:
        inherited.append(('Swimming', d['swim'], f'{d["swim"]:.1%}', '#00b894'))
    if d['aquatic'] is not None:
        inherited += [('Water oxygen', d['aquatic'], f'{d["aquatic"]:.1%}', '#257de0'),
                      ('Air oxygen', 1-d['aquatic'], f'{1-d["aquatic"]:.1%}', '#f2a600')]
    left = _bars('Inherited adaptation', inherited, f'Trait combination: {d["adaptation"]}.' if d['adaptation']
                 else 'Swimming or respiration is switched off.' if len(inherited) < 3 else '')
    used = ([('Time in water', h['share'], f'{h["share"]:.1%}', '#257de0'),
             ('Time on land', 1-h['share'], f'{1-h["share"]:.1%}', '#f2a600')] if h['share'] is not None else [])
    right = _bars('Actual use over its life', used,
                  f'{duration(h["wet"])} in water, {duration(h["land"])} on land.'
                  + ('' if h['enough'] else f' Under {MIN_SECONDS} s: not yet meaningful.'))
    return section('Habitat adaptation and usage', f'<div class=bars>{left}{right}</div>',
                   _pairs(h['now'], ('Now', '')),
                   _note('Inherited traits set what each medium costs; where the creature goes is measured separately.'))


def _lineage_section(d):
    alive = sum(1 for _, living in d['children'] if living)
    rows = [('Offspring produced', str(len(d['children']))), ('Offspring alive now', str(alive)), *d['mating']]
    parts = [_pairs(rows, ('Reproduction', ''))]
    if d['parents']:
        parts.append('<h3>Parents</h3>'+table(
            ('Parent', 'State', 'Generation', 'Born', 'Age or lifespan', 'Offspring', 'Its parents'),
            [(f'#{p["uid"]}', 'Alive' if p['alive'] else 'Died', p['generation'], clock(p['born']), duration(p['age']),
              p['offspring'], ', '.join(f'#{x}' for x in p['parents']) or 'founder') for p in d['parents']], (1, 6)))
    else:
        parts.append(_note('No parents recorded: a founder of this world\'s record.'))
    if d['children']:
        parts.append('<h3>Offspring</h3><p>'+esc(', '.join(f'#{c} ({"alive" if a else "died"})'
                                                         for c, a in d['children']))+'</p>')
    return section('Reproduction and lineage', *parts)


def _brain_section(d):
    return section('Brain and senses',
                   f'<div class=facts>{_pairs(d["brain"], ("Brain", ""))}{_pairs(d["senses"], ("Senses", ""))}</div>',
                   _note('Brain weights and raw input values are not included.'))


def render(d, name=''):
    title = name or f'Creature #{d["uid"]}'
    body = ''.join((_identity(d, name), _description(d), _condition(d), _traits_section(d), _diet_section(d),
                    _habitat_section(d), _combat_section(d), _lineage_section(d), _brain_section(d)))
    sub = f'Organism snapshot · #{d["uid"]} at {d["time"]} simulated · written {d["written"]} · version {d["version"]}'
    return ('<!DOCTYPE html>\n<html lang="en"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            f'<title>{esc(title)} – Evolution snapshot</title><style>{STYLE}{EXTRA_STYLE}</style></head><body>'
            f'<header><div><h1>{esc(title)}</h1><p>{esc(sub)}</p></div></header><main>{body}'
            '<p class=note>A record of one moment. Lifetime figures run from birth (or from when recording began) '
            'to the snapshot. Nothing here shows cause.</p></main></body></html>\n')


# ----- files -----

def default_filename(d):
    return f'organism-{d["uid"]}_t{d["time"].replace(":", "-")}'


def save(d, folder, filename='', name=''):
    """Write a new file in folder; an existing one is never replaced."""
    stem = filename.strip()
    if stem.lower().endswith('.html'):
        stem = stem[:-5]
    stem = store.clean_name(stem) if stem else default_filename(d)
    text = render(d, ' '.join(name.split()))
    folder.mkdir(parents=True, exist_ok=True)
    number, path = 1, folder/f'{stem}.html'
    while True:
        try:
            handle = path.open('x', encoding='utf-8', newline='\n')
            break
        except FileExistsError:
            number += 1
            path = folder/f'{stem} ({number}).html'
    try:
        with handle:
            handle.write(text)
    except OSError:
        path.unlink(missing_ok=True)
        raise
    return path
