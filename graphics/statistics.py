"""Live dashboard using the existing screen camera and Arcade text cache.

Eight tabs, some split into views. Everything here only reads the world.
"""
import math
from collections import defaultdict
import arcade
import numpy as np
from graphics.inspector import adaptation
from graphics.settings import hit
from simulation import recent, report_metrics, selection
from simulation.diagnostics import COSTS, GAINS
from simulation.habitat_report import BANDS, BINS, MIN_SECONDS
from simulation.mating import eligible
from simulation.predation import STRATEGIES, MIN_FEEDS, Hunter
from simulation.report_metrics import TRAITS
from simulation.rest import REASONS

WHITE = (231, 241, 250)
MUTED = (157, 182, 203)
GRID = (42, 61, 79)
CARD = (16, 28, 40)
STRIPE = (21, 36, 51)
MINT, BLUE, RED, GOLD, LILAC = ((84, 227, 179), (105, 190, 255), (255, 123, 128),
                               (255, 197, 97), (190, 161, 255))
ORANGE, LIME, PINK, CREAM = (255, 156, 77), (158, 230, 100), (240, 151, 226), (251, 239, 153)
GENES = ('Size', 'Muscle', 'Senses', 'Field of vision', 'Agility', 'Aspect', 'Tail', 'Fins', 'Metabolism')
DIET = ('Algae', 'Fruit', 'Fungi')
FOOD = DIET + ('Meat',)  # Digestion and meals, in history row order.
FOODS = (MINT, GOLD, LILAC)
ALL_FOODS = FOODS + (RED,)
# History row columns (simulation/history.py).
ALIVE, FOOD_COUNT, BIRTHS, DEATHS, MEALS, AGE_RECENT, AGE_ALL, TRAIT_BASE = 1, 2, 3, 4, 5, 9, 10, 11

# Tab, then its views.
TABS = (('Overview', ()),
        ('Traits', ('Body', 'Digestion & combat', 'Habitat & senses', 'Brain & generation')),
        ('Feeding & Conflict', ('Diet', 'Getting food', 'Conflict', 'Last 120 s')),
        ('Habitat', ('Inherited adaptation', 'Habitat use', 'Success')),
        ('Behaviour', ('Sleep', 'Day & night', 'Mating')),
        ('Selection', ('Parents & killed', 'Trait against behaviour')),
        ('Species', ()),
        ('Diagnostics', ()))
OVERVIEW, TRAIT_TAB, FEEDING, HABITAT, BEHAVIOUR, SELECTION, SPECIES, DIAGNOSTICS = range(len(TABS))
OVER_TIME_VIEWS = (0, 1, 2)  # Trait views with recorded trends.

# Trait views: (trait name, label, low, high, colour, unit). None bounds mean the gene limits.
TRAIT_GROUPS = (
    (('size', 'Size', None, None, BLUE, ''), ('muscle', 'Muscle', None, None, BLUE, ''),
     ('senses', 'Senses', None, None, BLUE, ''), ('vision', 'Field of vision', None, None, BLUE, ''),
     ('agility', 'Agility', None, None, BLUE, ''), ('aspect', 'Aspect', None, None, BLUE, ''),
     ('metabolism', 'Metabolism', None, None, CREAM, ''), ('tail', 'Tail', 0, 100, MINT, '%'),
     ('fins', 'Fins', 0, 100, MINT, '%')),
    (('algae_digestion_pct', 'Algae digestion', 0, 100, MINT, '%'),
     ('fruit_digestion_pct', 'Fruit digestion', 0, 100, GOLD, '%'),
     ('fungi_digestion_pct', 'Fungi digestion', 0, 100, LILAC, '%'),
     ('meat_digestion_mean_pct', 'Meat digestion', 0, 100, RED, '%'),
     ('attack_mean_pct', 'Attack', 0, 100, ORANGE, '%'), ('armour_mean_pct', 'Armour', 0, 100, BLUE, '%')),
    (('swim_mean_pct', 'Swimming', 0, 100, MINT, '%'),
     ('water_uptake_mean_pct', 'Water oxygen uptake', 0, 100, BLUE, '%'),
     ('thermal_optimum_C', 'Temperature optimum', -10, 40, ORANGE, ' °C'),
     ('thermal_tolerance_C', 'Temperature tolerance', 1, 15, GOLD, ' °C'),
     ('night_gene_mean_pct', 'Night vision', 0, 100, LILAC, '%'),
     ('smell_gene_mean_pct', 'Smell', 0, 100, PINK, '%')))
TRAIT_NAMES = {name: (label, unit) for group in TRAIT_GROUPS for name, label, _, _, _, unit in group}
TRAIT_NAMES['neurons'] = ('Hidden neurons', '')
# Names of the entries of report_metrics.CORRELATIONS.
LINKS = {'swim_time_wet': ('Swimming', 'Share of life in water'),
         'uptake_time_wet': ('Water oxygen uptake', 'Share of life in water'),
         'attack_strike_rate': ('Attack', 'Strikes per minute'),
         'meat_meat_share': ('Meat digestion', 'Meat share of energy'),
         'algae_digestion_meal_share': ('Algae digestion', 'Algae share of meals'),
         'fruit_digestion_meal_share': ('Fruit digestion', 'Fruit share of meals'),
         'fungi_digestion_meal_share': ('Fungi digestion', 'Fungi share of meals'),
         'night_gene_night_awake': ('Night vision', 'Nights spent awake'),
         'size_offspring_rate': ('Size', 'Offspring per minute'),
         'neurons_offspring_rate': ('Hidden neurons', 'Offspring per minute')}
fill = arcade.draw_lbwh_rectangle_filled


def clock(seconds):
    return f'{seconds//60}:{seconds%60:02}'


def share(n, total):
    return f'{n/total:.0%}' if total else '—'


class ChartCache:
    """One chart's geometry and peak indices for append-only history."""
    def __init__(self):
        self.source = None
        self.key = None
        self.count = 0
        self.complete = []
        self.end = 0
        self.plot = None

    def samples(self, rows, rect, columns, peaks_wanted):
        stride = max(1, int(np.ceil(len(rows)/max(1,rect[2]-80))))
        key = (rect, columns, stride)
        if rows is not self.source or self.key != key or len(rows) < self.count:
            self.source, self.key = rows, key
            self.count = self.end = 0
            self.complete.clear()
        if self.count == len(rows):
            return self.visible
        self.count = len(rows)
        self.plot = None
        if peaks_wanted and stride > 1:
            # Closed blocks never change until the pixel stride changes.
            indices = {0, len(rows)-1}
            for start in range(self.end, len(rows), stride):
                stop = min(start+stride,len(rows))
                peaks = set()
                for col in columns:
                    block = [k for k in range(start,stop) if rows[k][col] is not None]
                    if block:
                        peaks.add(min(block,key=lambda k:rows[k][col]))
                        peaks.add(max(block,key=lambda k:rows[k][col]))
                if stop-start == stride:
                    self.complete.extend(sorted(peaks))
                    self.end = stop
                else:
                    indices.update(peaks)
            indices.update(self.complete)
            visible = [rows[k] for k in sorted(indices)]
        else:
            visible = rows[::stride]
            if visible[-1] is not rows[-1]:
                visible.append(rows[-1])
        self.visible = visible
        return visible


class Statistics:
    def __init__(self, window):
        self.win = window
        self.activity_days = 3
        self.page = 0
        self.views = [0]*len(TABS)  # Selected view per tab.
        self.over_time = False      # Trait views: trend instead of distribution.
        self.open = False
        self.offset = 0
        self.actions = []           # (rectangle, function), rebuilt by every draw.
        self.charts = {}
        self.linked = (None, None)  # Cached correlations: (key, rows).
        self.top = 0

    # ----- input and shared drawing -----

    def click(self, x, y):
        for rect, action in self.actions:
            if hit(rect, x, y):
                action()
                return

    def close(self):
        self.open = False

    def select(self, uid):
        if uid in self.win.world.lineage.living:
            self.win.inspector.select(uid)
            self.win.inspector.expanded.add('Overview')
            self.close()

    def text(self, key, value, x, y, color=WHITE, size=10, align='left', bold=False):
        self.win._label(('stats', self.page, self.views[self.page], self.over_time, key, size, align, bold),
                        value, x, y, size, color, bold, align)

    def button(self, key, label, rect, action, selected=False, colour=None, size=10):
        fill(*rect, GRID if selected else CARD)
        if selected:
            fill(rect[0], rect[1], rect[2], 2, MINT)
        self.text(key, label, rect[0]+rect[2]/2, rect[1]+rect[3]/2,
                  colour or (MINT if selected else MUTED), size, 'center', True)
        self.actions.append((rect, action))

    def note(self, value):
        """The one footnote line below the panels."""
        self.text('note', value, 18, 17, MUTED, 9)

    def message(self, value):
        self.text('message', value, 18, self.top-30, MUTED, 11)

    def cell(self, i, cols, levels):
        width = (self.win.width-24)/cols
        height = (self.top-32)/levels
        return (18+(i%cols)*width, self.top-(1+i//cols)*height, width-12, height-12)

    def draw(self):
        win = self.win
        w, h, world = win.width, win.height, win.world
        history = world.history
        self.actions = []
        self.text('title', 'STATISTICS', 18, h-28, WHITE, 16, bold=True)
        state = 'Paused' if win.paused else 'Running'
        self.text('state', f'{state}    /    {clock(history.tick//history.hz)}    /    {len(world.organisms):,} alive',
                  180, h-28, MINT)
        self.button('back', 'Back   [Tab]', (w-145, h-43, 127, 30), self.close, colour=WHITE)
        gap = min(170, (w-30)//len(TABS))
        for i, (name, _) in enumerate(TABS):
            self.button(('tab', i), name, (18+gap*i, h-88, gap-6, 32),
                        lambda i=i: setattr(self, 'page', i), i == self.page)
        views = TABS[self.page][1]
        self.top = h-94
        if views:
            self.top = h-130
            x = 18
            for j, name in enumerate(views):
                width = 24+7.5*len(name)
                self.button(('view', j), name, (x, h-124, width, 27),
                            lambda j=j: self.views.__setitem__(self.page, j), j == self.views[self.page])
                x += width+6
        (self.overview, self.traits_tab, self.feeding, self.habitat, self.behaviour,
         self.selection_tab, self.species, self.diagnostics)[self.page](world)

    def chart(self, key, rect, rows, title, columns, names, colors, fmt=',d', fit=None, cap=None,
              peaks=False, waiting='No data yet', floor=0):
        """columns index each row; column 0 of a row is its time in seconds.

        fit zooms the y axis to the data with at least that much margin.
        """
        x, y, w, h = rect
        fill(*rect, CARD)
        self.text((key,'heading'), title, x+14, y+h-19, WHITE, 11, bold=True)
        left, bottom, width, height = x+59, y+29, w-80, h-91
        cache = self.charts.setdefault((self.page, self.views[self.page], key), ChartCache())
        visible = cache.samples(rows, rect, columns, peaks)
        end = visible[-1][0]
        # Long legends wrap into a second line.
        per_line = max(1, min(len(names), int((w-20)//105)))
        for j, name in enumerate(names):
            value = visible[-1][columns[j]]
            txt = '—' if value is None else format(value, fmt)
            self.text((key,'key',j), f'{name}  {txt}', x+14+(j%per_line)*(w-20)/per_line,
                      y+h-40-15*(j//per_line), colors[j], 9)
        height -= 15*((len(names)-1)//per_line)
        if cache.plot is None:
            cache.plot = self._geometry(visible, columns, left, bottom, width, height, end, fit, cap, floor)
        if not cache.plot:
            self.text((key,'wait'), waiting, x+w/2, bottom+height/2, MUTED, 10, 'center')
            return
        lo, hi, lines = cache.plot
        for k in range(3):
            py = bottom + height*k/2
            arcade.draw_line(left, py, left+width, py, GRID)
            self.text((key,'y',k), f'{lo+(hi-lo)*k/2:.4g}', left-8, py, MUTED, 9, 'right')
            if end or k == 0:
                self.text((key,'x',k), clock(end*k//2), left+width*k/2, y+13, MUTED, 9, 'center')
        for j, points in enumerate(lines):
            if len(points) > 1:
                arcade.draw_line_strip(points, colors[j], 2)
            if points:
                arcade.draw_circle_filled(*points[-1], 3, colors[j])

    def _geometry(self, visible, columns, left, bottom, width, height, end, fit, cap, floor):
        values = [row[c] for row in visible for c in columns if row[c] is not None]
        if not values:
            return ()
        lo, hi = 0, max(1, max(values))
        if fit is not None:
            pad = max((max(values)-min(values))*.1, fit)
            lo, hi = max(floor, min(values)-pad), max(values)+pad
        if cap is not None:
            hi = min(cap, hi)
        lines = [[(left+width*r[0]/max(end,1), bottom+height*(r[c]-lo)/(hi-lo))
                  for r in visible if r[c] is not None] for c in columns]
        return lo, hi, lines

    def table(self, key, rect, title, heads, rows, picks=None):
        """rows are (cells, colour). The first column is left aligned, the rest right aligned."""
        x, y, w, h = rect
        fill(*rect, CARD)
        self.text((key,'title'), title, x+14, y+h-19, WHITE, 11, bold=True)
        columns = len(heads)
        step = w*.6/max(1, columns-1)
        dy = min(28, (h-52)/max(1, len(rows)))
        for k, (cells, colour) in enumerate([(heads, MUTED), *rows]):
            yy = y+h-40-dy*k
            if picks and k:
                box = (x+5, yy-dy/2, w-10, dy-1)
                if k % 2:
                    fill(*box, STRIPE)
                self.actions.append((box, lambda uid=picks[k-1]: self.select(uid)))
            for j, value in enumerate(cells):
                self.text((key,k,j), value, x+14 if not j else x+w-14-(columns-1-j)*step, yy,
                          colour, 10, 'right' if j else 'left')

    def histogram(self, key, rect, name, a, low, high, color, unit):
        x, y, w, h = rect
        fill(*rect, CARD)
        self.text((key,'name'), name, x+13, y+h-20, WHITE, 11, bold=True)
        if not len(a):
            self.text((key,'empty'), 'No living organisms', x+13, y+h-48, MUTED)
            return
        counts = np.histogram(a, bins=20, range=(low, high))[0]
        peak = int(max(counts))
        self.text((key,'mean'), f'Mean  {a.mean():.4g}{unit}', x+13, y+h-42, color, 10)
        self.text((key,'peak'), f'Peak  {peak}', x+w-13, y+h-42, MUTED, 9, 'right')
        step = (w-26)/len(counts)
        arcade.draw_line(x+13, y+31, x+w-13, y+31, GRID)
        for k, count in enumerate(counts):
            if count:
                fill(x+13+k*step, y+31, step-1, (h-90)*int(count)/peak, color)
        self.text((key,'low'), f'{low:g}{unit}', x+13, y+15, MUTED, 9)
        self.text((key,'high'), f'{high:g}{unit}', x+w-13, y+15, MUTED, 9, 'right')

    def counts(self, key, rect, title, values, low, high):
        """One bar per whole number from low to high."""
        x, y, w, h = rect
        fill(*rect, CARD)
        self.text((key,'title'), title, x+14, y+h-20, WHITE, 11, bold=True)
        if not values:
            self.text((key,'empty'), 'No living organisms', x+14, y+h-48, MUTED)
            return
        bins = np.bincount(values, minlength=high+1)[low:high+1]
        step = (w-28)/len(bins)
        peak = int(bins.max())
        interval = max(1, int(np.ceil(28/step)))
        self.text((key,'summary'), f'Mean {np.mean(values):.2f}     Range {min(values)}–{max(values)}     Peak {peak}',
                  x+14, y+h-40, MINT, 10)
        for j, count in enumerate(bins):
            cx = x+14+(j+.5)*step
            if count:
                fill(cx-max(1, step*.78)/2, y+30, max(1, step*.78), (h-88)*int(count)/peak, MINT)
            if j % interval == 0:
                self.text((key,'bin',j), str(low+j), cx, y+15, MUTED, 9, 'center')

    # ----- Overview -----

    def overview(self, world):
        history = world.history
        rows = history.rows
        if not world.organisms and rows[-1][ALIVE]:
            # Display the final partial interval without changing checkpoint history.
            if getattr(self,'final_history',None) is not history:
                self.final_history = history
                mean = history.life_ticks/(history.hz*history.deaths) if history.deaths else None
                self.final_rows = rows+[(history.tick//history.hz,0,len(world.food),*([None]*7),mean)]
            rows = self.final_rows
        self.chart('population', self.cell(0,2,2), rows, 'Population & food', (ALIVE, FOOD_COUNT),
                   ('Alive', 'Food items'), (MINT, BLUE))
        self.chart('events', self.cell(1,2,2), rows, 'Births & deaths per minute', (BIRTHS, DEATHS),
                   ('Births', 'Deaths'), (BLUE, RED), waiting='First rate at 1:00')
        diag = world.survey.diag
        total = diag.total
        seconds, recent = diag.recent(world)
        causes = (('Killed', 'killed'), ('Starved', 'energy_empty'), ('Suffocated', 'oxygen_empty'),
                  ('Starved and suffocated', 'both_empty'))
        deaths, ever = recent['diagnostic_deaths'], total['diagnostic_deaths']
        self.table('causes', self.cell(3,3,2), 'Causes of death', ('Cause', 'Recent', 'All', 'Share'),
                   [((label, f'{recent[k]:,}', f'{total[k]:,}', share(total[k], ever)), WHITE) for label, k in causes]
                   + [(('Total', f'{deaths:,}', f'{ever:,}', ''), MINT)])
        gained, all_gained = sum(recent[k] for k in GAINS), sum(total[k] for k in GAINS)
        self.table('energy', self.cell(4,3,2), 'Energy eaten by source', ('Source', 'Recent', 'Share', 'All share'),
                   [((label, f'{recent[k]:,.0f}', share(recent[k], gained), share(total[k], all_gained)), colour)
                    for label, k, colour in zip(FOOD, GAINS, ALL_FOODS)]
                   + [(('Total', f'{gained:,.0f}', '', ''), WHITE)])
        self.chart('age', self.cell(5,3,2), rows, 'Mean age at death (s)', (AGE_RECENT, AGE_ALL),
                   ('Last 60 s', 'Since start'), (GOLD, LILAC), fmt='.1f', waiting='Waiting for first death')
        self.note(f'Recent: last {seconds:.0f} simulated seconds. All: since tracking began at {clock(diag.start//history.hz)}. '
                  'Recent age at death needs 5 deaths.')

    # ----- Traits -----

    def traits_tab(self, world):
        view = self.views[TRAIT_TAB]
        if view == 3:
            self.brains(world)
            return
        if view in OVER_TIME_VIEWS:
            x = self.win.width-246
            for j, label in enumerate(('Distribution', 'Over time')):
                self.button(('time', j), label, (x+j*117, self.win.height-124, 111, 27),
                            lambda j=j: setattr(self, 'over_time', bool(j)), self.over_time == bool(j))
            if self.over_time:
                (self.body_trends, self.diet_trends, self.habitat_trends)[view](world)
                return
        specs = []
        for name, label, low, high, colour, unit in TRAIT_GROUPS[view]:
            active, value = TRAITS[name]
            if not active(world) or (name in ('tail', 'fins') and not world.genetics.appendages):
                continue
            if name == 'metabolism' and not world.genetics.metabolic:
                continue
            if low is None:
                low, high = world.genetics.low, world.genetics.high
            data = np.asarray([value(world, o) for o in world.organisms], float)
            if name in ('tail', 'fins'):
                data *= 100
            specs.append((name, label, data, low, high, colour, unit))
        if not specs:
            self.message('These traits are switched off in this world.')
            return
        cols = 5 if len(specs) > 6 else 3
        for i, (name, label, data, low, high, colour, unit) in enumerate(specs):
            self.histogram(name, self.cell(i, cols, 2), label, data, low, high, colour, unit)
        self.note('Inherited values of the living. Bar height = creature count; each chart has its own scale.')

    def body_trends(self, world):
        if not world.genetics:
            self.message('Body genetics is switched off in this world.')
            return
        rows = world.history.rows
        limbs = world.genetics.appendages
        multipliers = (0, 1, 2, 3, 4, 5, 8)
        self.chart('multipliers', self.cell(0,1,2 if limbs else 1), rows, 'Body multipliers (1 = base), population mean',
                   tuple(TRAIT_BASE+i for i in multipliers), tuple(GENES[i] for i in multipliers),
                   (MINT, BLUE, RED, GOLD, LILAC, ORANGE, CREAM), fmt='.3f', fit=.01)
        if limbs:
            self.chart('limbs', self.cell(1,1,2), rows, 'Tail and fins (0 to 1), population mean',
                       (TRAIT_BASE+6, TRAIT_BASE+7), ('Tail', 'Fins'), (MINT, BLUE), fmt='.3f', fit=.01, cap=1)
        self.note('Sampled every 5 simulated seconds. Time in min:sec.')

    def diet_trends(self, world):
        first = TRAIT_BASE + (len(GENES) if world.genetics else 0)
        names = (DIET if world.diet else ()) + (('Meat',) if world.web else ())
        if names:
            # Meat digestion follows the three plant columns, which exist only with diet on.
            self.chart('digestion', self.cell(0,1,2 if world.web else 1), world.history.rows,
                       'Digestion efficiency (%), population mean', tuple(range(first, first+len(names))), names,
                       ALL_FOODS[-len(names):] if not world.diet else ALL_FOODS[:len(names)],
                       fmt='.1f', fit=1, cap=100)
        else:
            self.message('Diet and predation are switched off in this world.')
        if world.web:
            self.chart('combat', self.cell(1,1,2), world.web.rows,
                       'Attack and armour (%), population mean   /   time since predation began', (6, 7),
                       ('Attack', 'Armour'), (ORANGE, BLUE), fmt='.1f', fit=1, cap=100)
        self.note('Sampled every 5 simulated seconds. Time in min:sec.')

    def habitat_trends(self, world):
        # Columns of history.trends: time, swim, uptake, optimum, tolerance, night, smell.
        off = 'Switched off in this world'
        for i, (key, title, columns, names, colours, fit, floor, cap) in enumerate((
                ('water', 'Swimming & water oxygen uptake (%), population mean', (1, 2),
                 ('Swimming', 'Oxygen uptake'), (MINT, BLUE), 1, 0, 100),
                ('senses', 'Night vision & smell (%), population mean', (5, 6),
                 ('Night vision', 'Smell'), (LILAC, PINK), 1, 0, 100),
                ('optimum', 'Temperature optimum (°C), population mean', (3,), ('Optimum',), (ORANGE,), .5, -10, 40),
                ('tolerance', 'Temperature tolerance (°C), population mean', (4,), ('Tolerance',), (GOLD,), .2, 0, 15))):
            self.chart(key, self.cell(i,2,2), world.history.trends, title, columns, names, colours,
                       fmt='.1f', fit=fit, cap=cap, floor=floor, waiting=off)
        self.note('Inherited values of the living, sampled every 5 simulated seconds. Time in min:sec.')

    def brains(self, world):
        rows = world.history.rows
        last = len(rows[0])
        self.chart('neurons', self.cell(0,2,2), rows, 'Hidden neurons over time', (last-3, last-2, last-1),
                   ('Minimum','Mean','Maximum'), (BLUE,MINT,GOLD), fmt='.1f')
        self.chart('generations', self.cell(1,2,2), world.history.trends, 'Generation of the living over time',
                   (7, 8), ('Mean','Highest'), (MINT,GOLD), fmt='.1f')
        records = world.lineage.records
        self.counts('sizes', self.cell(2,2,2), 'Hidden neurons now', [len(o.brain.ids) for o in world.organisms],
                    world.structure.low, world.structure.high)
        generations = [records[o.uid].generation for o in world.organisms]
        top = max(generations, default=0)
        self.counts('generation', self.cell(3,2,2), 'Generation of the living', generations,
                    min(generations, default=0), top)
        self.note(f'Upkeep per hidden neuron per second: {world.structure.cost:g}.   Generation 0 = founders.')

    # ----- Feeding & Conflict -----

    def feeding(self, world):
        (self.diet_view, self.food_view, self.conflict_view, self.recent_view)[self.views[FEEDING]](world)

    def diet_view(self, world):
        web = world.web
        if not web:
            self.message('Pause with Space and press P to enable predation and diet tracking.')
            return
        colours = (MINT,GOLD,RED,MUTED)
        self.chart('classes', self.cell(0,1,2), web.diet_rows, 'Living population by lifetime diet',
                   (1,2,3,4), STRATEGIES, colours)
        records = [web.records[o.uid] for o in world.organisms]
        energy = [sum(getattr(r,k) for r in records) for k in ('nonmeat','carrion','hunted')]
        self.table('shares', self.cell(2,2,2), 'Where the living got their energy, lifetime',
                   ('Source', 'Energy', 'Share'),
                   [((label, f'{n:,.0f}', share(n, sum(energy))), colour)
                    for label, n, colour in zip(('Plants & fungi','Scavenged','Own kills'), energy, (MINT,GOLD,RED))])
        self.table('lives', self.cell(3,2,2), 'Completed lives by lifetime diet', ('Diet','Lives','Offspring','Mean'),
                   [((STRATEGIES[k], f'{n:,}', f'{births:,}', f'{births/n:.2f}' if n else '—'), colours[k])
                    for k,(n,births) in enumerate(web.completed)])
        self.note(f'Meat share of feeding energy: herbivore under 10%, omnivore 10–90%, carnivore over 90%, unclassified '
                  f'under {MIN_FEEDS} meals.   Lives: born since tracking began.')

    def food_view(self, world):
        web = world.web
        names = FOOD if web else DIET
        self.chart('meals', self.cell(0,2 if web else 1,2), world.history.rows, 'Meals per minute',
                   tuple(range(MEALS, MEALS+len(names))), names, ALL_FOODS[:len(names)],
                   waiting='First rate at 1:00')
        if not web:
            self.note('A meal is one food item. Pause and press P to enable scavenging and hunting.')
            return
        self.chart('meat', self.cell(1,2,2), web.rows, 'Meat energy per minute', (4,5),
                   ('Own kills','Scavenged'), (RED,GOLD), fmt=',.0f', peaks=True,
                   waiting='First rate after 60 simulated seconds')
        live = [(o.uid, web.records[o.uid]) for o in world.organisms]
        records = [r for _,r in live]
        self.table('ways', self.cell(2,2,2), 'How the living have fed, lifetime', ('Has ever','Creatures','Share'),
                   [((label, f'{n:,}', share(n, len(records))), WHITE)
                    for label, n in (('Eaten plants or fungi', sum(r.nonmeat>0 for r in records)),
                                     ('Scavenged', sum(r.carrion>0 for r in records)),
                                     ('Eaten own kill', sum(r.hunted>0 for r in records)))])
        leaders = sorted(live, key=lambda p:(-p[1].hunted, -p[1].carrion, p[0]))[:5]
        self.table('leaders', self.cell(3,2,2), 'Own-kill energy leaders  /  click to inspect',
                   ('Creature','Plants','Scavenged','Own kills'),
                   [((f'#{uid}', f'{r.nonmeat:.0f}', f'{r.carrion:.0f}', f'{r.hunted:.0f}'), WHITE)
                    for uid,r in leaders], picks=[uid for uid,_ in leaders])
        self.note('A meal is one food item, or one carcass per eater.   Scavenged: any carcass the eater did not kill.   '
                  'These behaviours overlap.')

    def conflict_view(self, world):
        web = world.web
        if not web:
            self.message('Pause with Space and press P to enable predation.')
            return
        self.chart('strikes', self.cell(0,2,2), web.rows, 'Strikes per minute', (1,), ('Strikes',), (GOLD,),
                   peaks=True, waiting='First rate after 60 simulated seconds')
        self.chart('kills', self.cell(1,2,2), web.rows, 'Kills per minute', (3,), ('Kills',), (RED,),
                   peaks=True, waiting='First rate after 60 simulated seconds')
        records = [web.records[o.uid] for o in world.organisms]
        self.table('aggression', self.cell(2,2,2), 'Aggression of the living, lifetime', ('Has ever','Creatures','Share'),
                   [((label, f'{n:,}', share(n, len(records))), WHITE)
                    for label, n in (('Attacked', sum(r.strikes>0 for r in records)),
                                     ('Killed', sum(r.kills>0 for r in records)))])
        self.table('totals', self.cell(3,2,2), 'Since predation began', ('Measure','Count'),
                   [(('Strikes', f'{web.strikes:,}'), WHITE), (('Kills', f'{web.kills:,}'), WHITE),
                    (('Carcasses present now', f'{len(web.remains):,}'), WHITE)])
        self.note('Inherited attack and armour are on the Traits tab, under Digestion & combat.')

    def recent_view(self, world):
        web = world.web
        if not web:
            self.message('Pause with Space and press P to enable predation and diet tracking.')
            return
        covered, living = recent.living(world, web)
        records = [web.records[o.uid] for o, _, _ in living]
        totals = [recent.counts(h) for h in records]
        changes = [c for _, c, _ in living]
        watched = [c for _, c, seconds in living if seconds >= recent.OBSERVED]

        def of(n, total):
            return f'{n:,} of {total:,}  ({n/total:.0%})' if total else '—'

        def any_of(counts, test):
            return of(sum(map(test, counts)), len(counts))

        def mainly(counts, index):
            if index is None:
                return '—'
            fed = [c for c in counts if c.meals >= MIN_FEEDS and sum(c[:3]) > 0]
            return of(sum(c[index] >= recent.RELIES*sum(c[:3]) for c in fed), len(fed))
        behaviours = (('Ate anything', lambda c: c.meals > 0, None),
                      ('Ate plants or fungi', lambda c: c.plants > 0, 0),
                      ('Scavenged', lambda c: c.scavenged > 0, 1),
                      ('Ate own kill', lambda c: c.hunted > 0, 2),
                      ('Killed a creature', lambda c: c.kills > 0, None),
                      ('Attacked', lambda c: c.strikes > 0, None))
        title = 'Behaviour of the living'
        if not watched:
            title += f'  /  insufficient observations: nobody watched for {recent.OBSERVED} s'
        self.table('behaviour', self.cell(0,1,2), title,
                   ('Behaviour', f'Any, last {recent.WINDOW} s', f'Mainly, last {recent.WINDOW} s',
                    'Any, lifetime', 'Mainly, lifetime'),
                   [((label, any_of(watched, test), mainly(changes, index), any_of(totals, test),
                      mainly(totals, index)), WHITE) for label, test, index in behaviours])

        def classes(counts):
            found = [0]*len(STRATEGIES)
            for c in counts:
                found[Hunter(nonmeat=c.plants, carrion=c.scavenged, hunted=c.hunted, feeds=c.meals).strategy()] += 1
            return found
        labels = STRATEGIES[:-1]+('Too few meals to say',)
        self.table('diets', self.cell(2,2,2), 'Diet class (meat share of energy)',
                   ('Class', f'Last {recent.WINDOW} s', 'Lifetime'),
                   [((label, f'{a:,}', f'{b:,}'), colour) for label, a, b, colour in
                    zip(labels, classes(changes), classes(totals), (MINT,GOLD,RED,MUTED))])
        minutes = sum(seconds for _, _, seconds in living)/60
        hz = world.ticks_per_second
        lived = sum(world.history.tick-max(o.born_tick, web.diet_start) for o, _, _ in living)/hz/60

        def rate(counts, index, time):
            return f'{sum(c[index] for c in counts)/time:.2f}' if time else '—'

        def energy(counts, index):
            total = sum(sum(c[:3]) for c in counts)
            return share(sum(c[index] for c in counts), total)
        self.table('rates', self.cell(3,2,2), 'How much, whole population', ('Measure', f'Last {recent.WINDOW} s', 'Lifetime'),
                   [((label, rate(changes, index, minutes), rate(totals, index, lived)), WHITE)
                    for label, index in (('Meals per creature-minute', 3), ('Strikes per creature-minute', 4),
                                         ('Kills per creature-minute', 5))]
                   + [((label, energy(changes, index), energy(totals, index)), colour) for label, index, colour in
                      (('Energy from plants & fungi', 0, MINT), ('Energy scavenged', 1, GOLD),
                       ('Energy from own kills', 2, RED))])
        self.note(f'Window: {covered:.0f} s.   "Any, last {recent.WINDOW} s" leaves out {len(living)-len(watched):,} watched '
                  f'under {recent.OBSERVED} s.   Mainly: {recent.RELIES:.0%} or more of feeding energy, {MIN_FEEDS}+ meals.')

    # ----- Selection -----

    def selection_tab(self, world):
        (self.bred_view, self.linked_view)[self.views[SELECTION]](world)

    def bred_view(self, world):
        record = world.survey.selection
        rows = []
        for name in report_metrics.TRAITS:
            if name not in record.reference['killed'] and name not in record.sums['killed'] and name not in record.sums['parent']:
                continue
            if name in ('tail','fins') and not (world.genetics and world.genetics.appendages):
                continue
            if name == 'metabolism' and not (world.genetics and world.genetics.metabolic):
                continue
            label, unit = TRAIT_NAMES[name]
            cells = [label]
            colour = MUTED
            for kind in selection.KINDS:
                _, mean, verdict = record.compare(kind, name)
                if mean is not None and name in ('tail','fins'):
                    mean *= 100
                cells += ['—' if mean is None else f'{mean:+.3g}{unit}', verdict]
                if verdict in ('Higher','Lower'):
                    colour = WHITE
            rows.append((tuple(cells), colour))
        if not rows:
            self.message('No living creatures to compare with.')
            return
        x, y, w, h = self.cell(0,1,1)
        bred, killed = record.events['parent'], record.events['killed']
        self.table('bred', (x, y+15, w, h-15), f'Since tracking began:  {bred:,} parent links  /  {killed:,} killed',
                   ('Trait', 'Parents − adults', 'Result', 'Killed − living', 'Result'), rows)
        self.text('method', 'Inherited values against those alive at the time. Parents count once per child; killed means died from strikes.',
                  18, 33, MUTED, 9)
        self.note(f'Too few: under {selection.MIN_EVENTS}. No clear difference: small against the trait spread or sampling noise. '
                  'A difference is not proof of cause.')

    def links(self, world):
        """Trait against behaviour rows, recomputed every 5 simulated seconds."""
        key = (world, world.history.tick//(5*world.ticks_per_second))
        if self.linked[0] != key:
            traits = {name: {o.uid: value(world, o) for o in world.organisms}
                      for name, (active, value) in report_metrics.TRAITS.items() if active(world)}
            seen = {o.uid: report_metrics.observe(world, o) for o in world.organisms}
            found = report_metrics.correlations(seen, traits)
            rows = []
            for name, trait, behaviour, rule in report_metrics.CORRELATIONS:
                if trait not in traits:
                    continue
                n = len(report_metrics.paired(seen, traits[trait], behaviour, rule))
                if not n and behaviour == 'night_awake':
                    continue
                r = found.get('corr_'+name)
                if r is None:
                    verdict = 'Too few' if n < report_metrics.MIN_SAMPLE else 'No variation'
                elif abs(r) < 2/math.sqrt(n):
                    verdict = 'No clear link'
                else:
                    verdict = ('Weak ' if abs(r) < .2 else '')+('positive' if r > 0 else 'negative')
                    verdict = verdict[0].upper()+verdict[1:]
                rows.append(((*LINKS[name], '—' if r is None else f'{r:+.2f}', f'{n:,}', verdict),
                             MUTED if verdict in ('Too few','No variation','No clear link') else WHITE))
            self.linked = (key, rows)
        return self.linked[1]

    def linked_view(self, world):
        rows = self.links(world)
        if not rows:
            self.message('No traits with an observed behaviour are switched on in this world.')
            return
        self.table('links', self.cell(0,1,1), 'Inherited trait against observed behaviour, the living now',
                   ('Inherited trait', 'Observed behaviour', 'r', 'Creatures', 'Result'), rows)
        self.note(f'Needs {report_metrics.MIN_SAMPLE} creatures (60 s old, or adults for offspring). Survivors only; '
                  'relatives are not independent. Updated every 5 s.')

    # ----- Habitat -----

    def habitat(self, world):
        if not world.terrain:
            self.message('Choose a terrain map to see habitat statistics.')
            return
        report = world.survey.habitat.report(world)
        view = self.views[HABITAT]
        if view == 0:
            self.banded('swim', self.cell(0,3,1), 'Swimming allocation', report, MINT)
            self.banded('water_uptake', self.cell(1,3,1), 'Water oxygen uptake', report, BLUE)
            kinds = defaultdict(int)
            for o in world.organisms:
                kinds[adaptation(world.lineage.records[o.uid])] += 1
            names = ('Land specialist','Land-leaning','Amphibious','Water-leaning','Water specialist',
                     'Opposing traits','Incomplete traits')
            self.table('kinds', self.cell(2,3,1), 'Inherited type of the living', ('Type','Creatures','Share'),
                       [((name, f'{kinds[name]:,}', share(kinds[name], len(world.organisms))), WHITE)
                        for name in names if name != 'Incomplete traits' or kinds[name]])
            self.note('Genes only: what each creature is built for, not where it goes. Types match the inspector.')
        elif view == 1:
            self.banded('time_wet', self.cell(0,2,1), f'Share of life spent in water  ({MIN_SECONDS} s+)', report, GOLD)
            swim = [[], []]
            for o in world.organisms:
                swim[int(world.terrain.in_water(o.x, o.y))].append(100*o.swim)
            def mean(values):
                return f'{np.mean(values):.0f}%' if values and world.mobility else '—'
            self.table('use', self.cell(1,2,1), 'Where the living are', ('Measure','Value'),
                       [((label, str(value)), WHITE) for label, value in (
                           ('On land now', f"{report['dry_now']:,}"), ('In water now', f"{report['wet_now']:,}"),
                           ('Mean swimming trait of those on land', mean(swim[0])),
                           ('Mean swimming trait of those in water', mean(swim[1])),
                           (f'Only ever on land ({MIN_SECONDS} s+)', f"{report['living_only_land']:,}"),
                           (f'Only ever in water ({MIN_SECONDS} s+)', f"{report['living_only_water']:,}"),
                           ('Observed too briefly to count', f"{report['newborn_unobserved']:,}"))])
            self.note('Observed behaviour. Land: up to 20% of life in water. Water: 80% or more. Mixed: between.')
        else:
            rows = []
            for k in BANDS:
                n = report[k+'_lives']
                rows.append(((k.title(), f'{n:,}', f"{report[k+'_offspring']/n:.2f}" if n else '—'), WHITE))
            self.table('success', self.cell(0,3,1), 'Reproduction by swimming trait',
                       ('Trait','Lives ended','Offspring/life'), rows)
            self.table('parents', self.cell(1,3,1), 'Parent combinations, births', ('Parents','Births'),
                       [((a.title()+' + '+b, f"{report['pair_'+a+'_'+b]:,}"), WHITE)
                        for j,a in enumerate(BANDS) for b in BANDS[j:]])
            self.table('oxygen', self.cell(2,3,1), 'Oxygen deaths', ('Where','Deaths'),
                       [(('On land', f"{report['oxygen_land']:,}"), WHITE),
                        (('In water', f"{report['oxygen_water']:,}"), WHITE)])
            self.note('Trait bands: land up to 20%, water 80% or more. Offspring is the mean per completed life.')

    def banded(self, key, rect, name, report, colour):
        """Ten 10% bins from the habitat report."""
        x, y, w, h = rect
        fill(*rect, CARD)
        self.text((key,'title'), name, x+14, y+h-21, WHITE, 11, bold=True)
        data = [report[key+'_'+b] for b in BINS]
        peak = max(data)
        if not peak:
            self.text((key,'empty'), 'No observations', x+14, y+h-48, MUTED)
            return
        self.text((key,'bands'), '   /   '.join(f"{b.title()} {report[key+'_'+b]}" for b in BANDS),
                  x+14, y+h-44, colour, 10)
        step = (w-28)/10
        for j, n in enumerate(data):
            if n:
                size = (h-110)*n/peak
                fill(x+14+j*step, y+34, step-3, size, colour)
                self.text((key,'bin',j), str(n), x+13+(j+.5)*step, y+45+size, WHITE, 9, 'center')
        for n in (0,50,100):
            self.text((key,'axis',n), f'{n}%', x+14+(w-28)*n/100, y+16, MUTED, 10,
                      'left' if not n else 'right' if n == 100 else 'center')

    # ----- Behaviour -----

    def behaviour(self, world):
        (self.sleep_view, self.day_night, self.mating_view)[self.views[BEHAVIOUR]](world)

    def sleep_view(self, world):
        rest = world.rest
        if not rest:
            self.message('Sleep tracking is off. Pause with Space and press Z to enable it.')
            return
        self.sleep_plot(world, rest, *self.cell(0,1,2))
        x, y, w, h = self.cell(1,1,2)
        fill(x,y,w,h,CARD)
        self.text('hours','Awake by hour of day',x+16,y+h-22,WHITE,12,bold=True)
        total = sum(v[1] for v in rest.hours)
        covered = sum(v[2] for v in rest.hours)
        self.text('shelter',f'Sleep under cover   {covered/total:.1%}' if total else 'Sleep under cover   —',
                  x+w-16,y+h-22,MINT,10,'right')
        step = (w-28)/24
        for i,(ticks,sleep,_) in enumerate(rest.hours):
            left = x+14+step*i
            ratio = 1.-sleep/ticks if ticks else 0
            fill(left,y+38,step-3,h-111,GRID)
            if ratio:
                fill(left,y+38,step-3,(h-111)*ratio,BLUE)
            self.text(('hour',i),f'{i:02}',left+step/2,y+20,MUTED,9,'center')
            self.text(('rate',i),f'{ratio:.0%}' if ticks else '—',left+step/2,y+h-55,WHITE,9,'center')
        self.note('Awake by hour covers all tracked time.')

    def sleep_plot(self,world,rest,x,y,w,h):
        fill(x,y,w,h,CARD)
        self.text('trend','Population asleep',x+16,y+h-23,WHITE,12,bold=True)
        for i,days in enumerate((1,3,7)):
            self.button(('days',i), f'{days} day'+('s' if days>1 else ''), (x+w-290+i*93,y+h-38,87,29),
                        lambda days=days: setattr(self, 'activity_days', days), self.activity_days==days)
        rows=rest.rows
        if not rows:
            return
        span=self.activity_days*world.daylight.period//world.ticks_per_second
        # History is sampled every 5 s. Limit both work and points on screen.
        start=max(0,len(rows)-1-span//5)
        stride=max(1,int(np.ceil((len(rows)-start)/(w-100))))
        data=rows[start::stride]
        if data[-1] is not rows[-1]:
            data.append(rows[-1])
        a,b=data[0][0],data[-1][0]
        left,bottom,width,height=x+62,y+39,w-89,h-99
        latest=data[-1]
        share_now=f'{latest[1]/latest[2]:.1%}' if latest[2] else '—'
        self.text('latest',share_now,x+198,y+h-23,LILAC,12,bold=True)
        self.text('legend','Gold shading shows daylight    /    Elapsed min:sec',x+284,y+h-23,GOLD,10)
        ended=sum(rest.reasons)
        if ended:
            causes='    '.join(f'{name} {n/ended:.0%}' for name,n in zip(REASONS,rest.reasons) if n)
            self.text('bouts',f'Sleep bouts {ended}    Mean {rest.bout_seconds/ended:.1f} s    Ended by: {causes}',
                      x+16,y+h-46,MUTED,9)
        def X(t):
            return left+width*(t-a)/max(1,b-a)
        if b>a:
            # Merge neighbouring shaded bands with the same brightness.
            edge=left
            shade=None
            for j,(t,n,total,light) in enumerate(data):
                level=round(light/10)
                if level!=shade:
                    mid=X((t+data[j-1][0])*.5) if j else left
                    if shade:
                        fill(edge,bottom,mid-edge,height,(*GOLD,5*shade))
                    shade,edge=level,mid
            if shade:
                fill(edge,bottom,left+width-edge,height,(*GOLD,5*shade))
        for pct in (0,25,50,75,100):
            yy=bottom+height*pct/100
            fill(left,yy,width,1,GRID)
            self.text(('pct',pct),f'{pct}%',left-10,yy,MUTED,9,'right')
        for i in range(5 if b>a else 1):
            t=round(a+(b-a)*i/4)
            self.text(('time',i),clock(t),X(t),y+17,MUTED,9,'center')
        points=[]
        for t,n,total,_ in data:
            if total:
                points.append((X(t),bottom+height*n/total))
            elif points:
                if len(points)>1:
                    arcade.draw_line_strip(points,LILAC,2)
                points=[]
        if len(points)>1:
            arcade.draw_line_strip(points,LILAC,2)
        if points:
            arcade.draw_circle_filled(*points[-1],3,LILAC)
        if span<10:
            self.text('short','Day too short for 5 s samples',left+12,bottom+height/2,WHITE)

    def day_night(self, world):
        counts = world.survey.diag.total
        minute = 60*world.ticks_per_second
        columns = []
        for phase in ('day','night'):
            def value(key):
                return counts[phase+'_'+key]
            ticks = value('animal_ticks')
            awake = ticks-value('sleep_ticks')
            def rate(key, base, enabled=True):
                return f'{value(key)*minute/base:.2f}' if base and enabled else '—'
            sight = world.perception.vision
            columns.append((
                share(value('sleep_ticks'), ticks) if world.rest else '—',
                share(value('food_seen_awake_ticks'), awake) if sight else '—',
                share(value('creature_seen_awake_ticks'), awake) if sight and world.interactions else '—',
                rate('food_items', awake), rate('meat_meals', awake, bool(world.web)),
                rate('kills', ticks, bool(world.web)), rate('deaths', ticks),
                f'{ticks/minute:,.0f}'))
        labels = ('Share asleep', 'Food or carrion in sight (awake)', 'Another creature in sight (awake)',
                  'Plant and fungus meals per awake creature-minute', 'Meat meals per awake creature-minute',
                  'Killed per creature-minute', 'Deaths per creature-minute', 'Creature-minutes observed')
        x, y, w, h = self.cell(0,1,1)
        self.table('phases', (x, y, min(w, 820), h), 'Day and night, all tracked time', ('Measure','Day','Night'),
                   [((label, day, night), WHITE) for label, day, night in zip(labels, *columns)])
        self.note('Day means at least 50% light. Kills are counted by the time of the victim\'s death.')

    def mating_view(self, world):
        diag = world.survey.diag
        now = diag.report(world)
        seconds, recent = diag.recent(world)
        hz = world.history.hz
        ready = [o for o in world.organisms if eligible(world,o)]
        willing = sum(world.mating.willing(o) for o in ready)
        undecided = sum(o.willingness is None for o in ready)
        asleep = sum(o.sleeping and not world.mating.immature(o,world.history.tick) for o in world.organisms)
        self.table('ready', self.cell(0,2,1), 'Readiness now', ('State','Creatures'),
                   [((label, f'{n:,}'), colour) for label, n, colour in (
                       ('Juveniles', now['juveniles'], WHITE), ('Sleeping adults', asleep, WHITE),
                       ('Adults below the energy threshold', now['low_energy'], WHITE),
                       ('Adults on cooldown', now['cooldown'], WHITE), ('Eligible', len(ready), MINT),
                       ('    Willing', willing, WHITE), ('    Declining', len(ready)-willing-undecided, WHITE),
                       ('    Undecided', undecided, WHITE))])
        multiple, far, blocked = (recent[k] for k in
                                  ('multiple_willing_ticks','no_encounter_ticks','all_blocked_ticks'))
        self.table('pairing', self.cell(1,2,1), f'Pairing, last {seconds:.0f} s', ('Situation','Seconds'),
                   [((label, f'{n/hz:,.1f}'), WHITE) for label, n in (
                       ('Nobody willing', recent['no_willing_ticks']), ('One willing', recent['one_willing_ticks']),
                       ('Two or more willing', multiple), ('    no pair in range', far),
                       ('    all pairs too different', blocked), ('    at least one pair', multiple-far-blocked))])
        self.note(f'Paired births since the world began: {world.mating.births:,}.')

    # ----- Species -----

    def species(self,world):
        s=world.survey
        w,h=self.win.width,self.win.height
        def button(tag,label,x,y,width,action,colour=WHITE):
            self.button(tag,label,(x,y-16,width,32),action,colour=colour,size=11)

        if world.organisms:
            button('csv','Stop CSV' if s.path else 'Record CSV',w-167,h-119,149,
                   lambda: s.toggle(world),GOLD if s.path else MINT)
        status=s.error or ('Recording   ' if s.path else 'Saved   ')+'reports/'+s.filename if hasattr(s,'filename') else f'CSV every {s.delay//world.history.hz} simulated seconds'
        self.text('file',status,20,h-119,RED if s.error else MINT if s.path else MUTED,11)
        gap='—' if s.divergence is None else f'{s.divergence:.2f}%'
        cards=[('Species',s.total,MINT),('Candidates',len(s.rows)-s.total,BLUE),
               ('Mean gap (sample)' if len(s.rows)>128 else 'Mean group gap',gap,WHITE),('Mixed births',s.cross,GOLD),('Extinctions',s.extinctions,RED)]
        width=(w-30)/5
        for j,(label,value,col) in enumerate(cards):
            x=18+j*width
            fill(x,h-219,width-7,72,CARD)
            self.text(('k',j),label,x+13,h-165,MUTED,11)
            self.text(('v',j),str(value),x+13,h-196,col,17,bold=True)

        limit=max(1,min(9,(h-490)//32))
        self.offset=min(self.offset,max(0,(len(s.rows)-1)//limit)*limit)
        bottom=h-269-limit*32
        fill(18,bottom,w-36,h-229-bottom,CARD)
        headings=['Group','Alive','Births','Deaths','Mixed','Depth','Size','Muscle','Agility','Plant/Scav/Kill %']
        keys=['group','alive','births','deaths','mixed_births','generations','size','muscle','agility','energy']
        if w<1050:
            headings,keys=headings[:6]+headings[-1:],keys[:6]+keys[-1:]
        step=(w-72)/len(keys)
        for j,name in enumerate(headings):
            self.text(('head',j),name,32+j*step,h-249,MUTED,11,bold=True)
        shown=s.rows[self.offset:self.offset+limit]
        # Lifetime feeding energy of each group's living members, by source.
        energy=defaultdict(lambda:[0.,0.,0.])
        if world.web:
            for o in world.organisms:
                record=world.web.records[o.uid]
                sums=energy[s.members[o.uid][0]]
                for j,k in enumerate(('nonmeat','carrion','hunted')):
                    sums[j]+=getattr(record,k)
        for k,r in enumerate(shown):
            y=h-283-k*32
            rect=(20,y-15,w-40,30)
            if k%2==0:
                fill(*rect,(22,38,53))
            self.actions.append((rect,lambda uid=s.picks[r['group']]: self.select(uid)))
            confirmed=r['stage']=='Species'
            total=sum(energy[r['group']])
            for j,key in enumerate(keys):
                val=r.get(key,'—')
                if key=='energy':
                    val=' / '.join(f'{100*n/total:.0f}' for n in energy[r['group']]) if total else '—'
                if j==0:
                    val=('S' if confirmed else 'C')+str(val)
                self.text(('row',k,j),f'{val:.2f}' if isinstance(val,float) else str(val),
                          32+j*step,y,WHITE if j else MINT if confirmed else BLUE,11,bold=j==0)
        if not s.rows:
            self.text('empty','No living groups',32,h-283,MUTED,12)
        button('prev','Previous',w-218,bottom-24,98,lambda: setattr(self,'offset',max(0,self.offset-limit)))
        button('next','Next',w-115,bottom-24,97,lambda: setattr(self,'offset',self.offset+limit))
        self.text('page',f'Page {1+self.offset//limit} of {max(1,(len(s.rows)+limit-1)//limit)}     Click a group to inspect a living member',20,bottom-24,MUTED,10)
        if bottom<165:
            return
        split=int(w*.60)
        fill(18,40,split-24,bottom-89,CARD)
        fill(split+4,40,w-split-22,bottom-89,CARD)
        points=list(s.history)
        first,last=points[0][0],points[-1][0]
        self.text('trend',f'Population    {clock(int(first))} – {clock(int(last))}     •     peak {max(p[1] for p in points)}',32,bottom-69,WHITE,11,bold=True)
        self.text('event','Recent events',split+18,bottom-69,WHITE,11,bold=True)
        for k,(t,i,event) in enumerate(reversed(s.events)):
            if bottom-96-21*k<50:
                break
            self.text(('event',k),f'{clock(int(t))}      S{i}   {event}',split+18,bottom-96-21*k,MINT if event=='confirmed' else RED,10)
        if not s.events:
            self.text('none','No confirmations or extinctions yet',split+18,bottom-96,MUTED,10)
        peak=max(1,max(p[1] for p in points))
        line=[(32+(split-56)*(p[0]-first)/max(1,last-first),51+(bottom-139)*p[1]/peak) for p in points]
        if len(line)>1:
            arcade.draw_line_strip(line,MINT,2)
        else:
            fill(line[0][0],line[0][1],4,4,MINT)
        if bottom>245 and w>=1160 and len(s.rows)>1:
            self.text('all','All',split-290,bottom-69,MINT,10)
            for k,row in enumerate(s.rows[:3]):
                uid=str(row['group'])
                colour=(BLUE,GOLD,LILAC)[k]
                self.text(('series',k),'#'+uid,split-230+70*k,bottom-69,colour,10)
                # Omit unsampled cohorts instead of drawing a false zero.
                segment=[]
                for pt,xy in zip(points,line):
                    if uid in pt[4]:
                        segment.append((xy[0],51+(bottom-139)*pt[4][uid]/peak))
                    else:
                        if len(segment)>1:
                            arcade.draw_line_strip(segment,colour,1)
                        segment=[]
                if len(segment)>1:
                    arcade.draw_line_strip(segment,colour,1)
        self.note(f'C = candidate    S = estimated species after {s.required} within-group generations    Mixed = parents from different groups.    '
                  'Energy: lifetime, living members.')

    # ----- Diagnostics -----

    def diagnostics(self,world):
        d=world.survey.diag
        total=d.total
        seconds,recent=d.recent(world)
        now=d.report(world)
        def amount(key):
            return f'{recent[key]:,.0f}', f'{total[key]:,.0f}'
        names=('Maintenance & turns','Temperature','Brain','Movement','Digestion','Pheromones',
               'Tissue, healing & upkeep','Strikes')
        paid=[sum(c[k] for k in COSTS)-c['unpaid_cost'] for c in (recent,total)]
        self.table('costs', self.cell(0,2,2), 'Energy costs', ('Cost','Recent','All'),
                   [((label, *amount(key)), WHITE) for label, key in zip(names, COSTS)]
                   + [(('Total paid', f'{paid[0]:,.0f}', f'{paid[1]:,.0f}'), MINT)])
        reserve=now['mean_reserve_pct']
        self.table('budget', self.cell(1,2,2), 'Energy budget', ('Measure','Recent','All'),
                   [(('Gained from food', *(f'{sum(c[k] for k in GAINS):,.0f}' for c in (recent,total))), WHITE),
                    (('Lost in reserves at death', *amount('reserve_at_death')), WHITE),
                    (('Passed to offspring', *amount('offspring_transfer')), WHITE),
                    (('Mean reserve now', f'{reserve:.1f}%' if reserve is not None else '—', ''), WHITE)])
        ready=[o for o in world.organisms if eligible(world,o)]
        sources={o.uid for o in ready if world.mating.willing(o)}
        weights=[world.mating.instinct_pct/100*math.prod(world.mating.override_factors(world,o))
                 for o in ready if o.uid in sources and o.mate_scent[0] and o.mate_scent[3] in sources]
        def remembered(phase):
            return share(total[phase+'_remembered_meals'], total[phase+'_food_items']+total[phase+'_meat_meals'])
        self.table('signals', self.cell(2,2,2), 'Mate scent and memory', ('Measure','Value'),
                   [((label, value), WHITE) for label, value in (
                       ('Eligible creatures detecting scent', f"{now['scent_now']:,}"),
                       ('Steered toward a mate now', f'{len(weights):,}'),
                       ('Mean steering weight', f'{sum(weights)/len(weights):.1%}' if weights else '—'),
                       ('Day meals from memory', remembered('day')),
                       ('Night meals from memory', remembered('night')))])
        hits=[f'{c["strike_hits"]:,}' for c in (recent,total)]
        self.table('strikes', self.cell(3,2,2), 'Strike outcomes', ('Measure','Recent','All'),
                   [(('Hits', *hits), WHITE), (('Strikes on sleepers', *amount('strikes_on_sleepers')), WHITE)])
        self.note(f'Recent: last {seconds:.0f} simulated seconds. All: since tracking began at {clock(d.start//world.history.hz)}. '
                  f'Totals freeze at extinction.   {"CSV on" if world.survey.path else "CSV controls on the Species tab"}.')
