"""Live dashboard using the existing screen camera and Arcade text cache."""
import math
import arcade
import numpy as np
from graphics.settings import hit
from simulation.history import traits
from simulation.mating import eligible
from simulation.predation import STRATEGIES, MIN_FEEDS
from simulation.habitat_report import MIN_SECONDS

WHITE = (231, 241, 250)
MUTED = (157, 182, 203)
GRID = (42, 61, 79)
CARD = (16, 28, 40)
MINT, BLUE, RED, GOLD, LILAC = ((84, 227, 179), (105, 190, 255), (255, 123, 128),
                               (255, 197, 97), (190, 161, 255))
GENES = ('Size', 'Muscle', 'Senses', 'Field of vision', 'Agility', 'Aspect', 'Tail', 'Fins', 'Metabolism')
DIET = ('Algae', 'Fruit', 'Fungi')
FOOD = DIET + ('Meat',)  # Digestion and meals, in history row order.
COLORS = (MINT, BLUE, RED, GOLD, LILAC)
FOODS = (MINT, GOLD, LILAC)
ALL_FOODS = FOODS + (RED,)
fill = arcade.draw_lbwh_rectangle_filled


def clock(seconds):
    return f'{seconds//60}:{seconds%60:02}'


class ChartCache:
    """One chart's geometry and peak indices for append-only history."""
    def __init__(self):
        self.source = None
        self.key = None
        self.count = 0
        self.complete = []
        self.end = 0
        self.plot = None

    def samples(self, rows, rect, page, first, columns):
        stride = max(1, int(np.ceil(len(rows)/max(1,rect[2]-80))))
        key = (rect, page, first, columns, stride)
        if rows is not self.source or self.key != key or len(rows) < self.count:
            self.source, self.key = rows, key
            self.count = self.end = 0
            self.complete.clear()
        if self.count == len(rows):
            return self.visible
        self.count = len(rows)
        self.plot = None
        if page in (4,5) and stride > 1:
            # Closed blocks never change until the pixel stride changes.
            indices = {0, len(rows)-1}
            for start in range(self.end, len(rows), stride):
                stop = min(start+stride,len(rows))
                peaks = set()
                for col in range(first,first+columns):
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
        if page == 6:
            visible = [(t,100*n/total if total else None,light)
                       for t,n,total,light in visible]
        self.visible = visible
        return visible


class Statistics:
    def __init__(self, window):
        self.win = window
        self.activity_days = 3
        self.activity_buttons = []
        self.page = 0
        self.open = False
        self.offset=0
        self.actions=[]
        gap = min(142, (window.width-30)//11)
        self.buttons = [(18 + gap*i, window.height-88, gap-6, 32) for i in range(11)]
        self.picks = []
        self.charts = {}
        self.back = (window.width-145, window.height-43, 127, 30)

    def click(self, x, y):
        if self.page==6:
            for rect,days in self.activity_buttons:
                if hit(rect,x,y):
                    self.activity_days=days
                    return
        if self.page==8:
            for rect,action in self.actions:
                if hit(rect,x,y):
                    if action=='csv':
                        self.win.world.survey.toggle(self.win.world)
                    elif isinstance(action,tuple):
                        uid=action[0]
                        if uid in self.win.world.lineage.living:
                            self.win.inspector.select(uid)
                            self.win.inspector.expanded.add('Overview')
                            self.open=False
                    else:
                        self.offset=max(0,self.offset+action)
                    return
        if self.page == 5 and self.win.world.web:
            for rect,uid in self.picks:
                if hit(rect,x,y) and uid in self.win.world.web.records:
                    self.win.inspector.select(uid)
                    self.open = False
                    return
        if hit(self.back, x, y):
            self.open = False
        for i, rect in enumerate(self.buttons):
            if hit(rect, x, y):
                self.page = i

    def text(self, key, value, x, y, color=WHITE, size=10, align='left', bold=False):
        self.win._label(('stats', self.page, key, size, align, bold), value, x, y,
                        size, color, bold, align)

    def draw(self):
        win = self.win
        w, h, world = win.width, win.height, win.world
        history = world.history
        self.text('title', 'STATISTICS', 18, h-28, WHITE, 16, bold=True)
        state = 'Paused' if win.paused else 'Running'
        self.text('state', f'{state}    /    {clock(history.tick//history.hz)}    /    {len(world.organisms):,} alive',
                  180, h-28, MINT)
        fill(*self.back, GRID)
        self.text('back', 'Back   [Tab]', w-82, h-28, WHITE, 10, 'center', True)
        for i, (name, rect) in enumerate(zip(('Overview', 'Mean traits', 'Distributions', 'Movement', 'Predation', 'Specialisation', 'Activity', 'Brains', 'Species', 'Diagnostics', 'Habitat'), self.buttons)):
            fill(*rect, GRID if i == self.page else CARD)
            if i == self.page:
                fill(rect[0], rect[1], rect[2], 2, MINT)
            self.text(name, name, rect[0]+rect[2]/2, h-72, MINT if self.page == i else MUTED, min(10,max(7,int(rect[2]/9))), 'center', True)

        if self.page == 10:
            self.habitat(world)
            return
        if self.page == 9:
            self.diagnostics(world)
            return
        if self.page == 8:
            self.species(world)
            return
        if self.page == 7:
            self.brains(world)
            return
        if self.page == 6:
            self.activity(world)
            return
        if self.page == 5:
            self.specialisation(world)
            return
        if self.page == 4:
            self.predation(world)
            return
        if self.page == 3:
            self.movement(world)
            return
        if self.page == 2:
            self.distributions(world)
            return
        rows = history.rows
        if self.page == 0 and not world.organisms and rows[-1][1]:
            # Display the final partial interval without changing checkpoint history.
            if getattr(self,'final_history',None) is not history:
                self.final_history=history
                mean=history.life_ticks/(history.hz*history.deaths) if history.deaths else None
                self.final_rows=rows+[(history.tick//history.hz,0,len(world.food),*([None]*7),mean)]
            rows=self.final_rows
        if self.page == 0:
            charts = [
                ('Population & food', 1, ('Alive', 'Food'), COLORS),
                ('Events per minute', 3, ('Births', 'Deaths'), (BLUE, RED)),
                ('Meals per minute', 5, FOOD, ALL_FOODS),
                ('Mean age at death (s)   /   last 60 s needs 5 deaths', 9, ('Last 60 s', 'Since start'), (GOLD, LILAC))]
            ready = [o for o in world.organisms if eligible(world,o)]
            willing = sum(world.mating.willing(o) for o in ready)
            undecided = sum(o.willingness is None for o in ready)
            note = (f'Paired births {world.mating.births:,}    /    Eligible {len(ready)}: {willing} willing, {undecided} undecided'
                    f'    /    Blocked checks {world.mating.blocked:,}    /    Rates over 60 s. A meal is one item or carcass.')
        else:
            charts = []
            if world.genetics:
                charts.append(('Physical traits   /   tail and fins range from 0 to 1', 11, GENES, COLORS + ((255,156,77),(158,230,100),(240,151,226),(251,239,153))))
            first = 11 + len(GENES) if world.genetics else 11
            if world.diet:
                charts.append(('Inherited digestion   /   efficiency (%)', first,
                               FOOD if world.web else DIET, ALL_FOODS if world.web else FOODS))
            elif world.web:
                charts.append(('Inherited meat digestion   /   efficiency (%)', first, ('Meat',), (RED,)))
            note = 'Each point averages the living population.'
        if not charts:
            self.text('empty', 'Genetics and digestion are disabled.', 18, h-120)
            return
        if w >= 1100:
            self.text('sample', 'Sampled every 5 simulated seconds     /     Time in min:sec', w-165, h-28, MUTED, 10, 'right')
        self.text('note', note, 18, 17, MUTED, 9)
        for i, chart in enumerate(charts):
            self.chart(i, self.cell(i, 2 if self.page == 0 else 1, 2), rows, *chart)

    def brains(self, world):
        rows = world.history.rows
        self.chart(0, self.cell(0,1,2), rows, 'Hidden neurons over time   /   elapsed min:sec',
                   len(rows[0])-3, ('Minimum','Mean','Maximum'), (BLUE,MINT,GOLD))
        x,y,w,h = self.cell(1,1,2)
        fill(x,y,w,h,CARD)
        self.text('bars','Current population by hidden neuron count', x+14,y+h-20,WHITE,11,bold=True)
        sizes = [len(o.brain.ids) for o in world.organisms]
        if not sizes:
            self.text('empty','No living organisms',x+14,y+h-48,MUTED)
            return
        lo,hi = world.structure.low,world.structure.high
        counts = np.bincount(sizes,minlength=hi+1)[lo:hi+1]
        step = (w-28)/len(counts)
        peak = int(counts.max())
        interval = max(1,int(np.ceil(40/step)))
        for j,count in enumerate(counts):
            cx = x+14+(j+.5)*step
            if count:
                height = (h-94)*int(count)/peak
                width = max(1,step*.78)
                fill(cx-width/2,y+30,width,height,MINT)
                if step >= 40:
                    self.text(('count',j),str(count),cx,y+42+height,WHITE,9,'center')
            if j%interval==0:
                self.text(('size',j),str(lo+j),cx,y+15,MUTED,9,'center')
        self.text('summary',f'{len(sizes)} alive     Mean {np.mean(sizes):.2f}     Peak bin {peak}',
                  x+w-14,y+h-20,MINT,10,'right')
        self.text('note',f'Trend sampled every 5 simulated seconds.    Upkeep per hidden neuron per second   {world.structure.cost:g}',18,17,MUTED,9)

    def activity(self,world):
        rest = world.rest
        x,y,w,h = self.cell(0,1,2)
        fill(x,y,w,h,CARD)
        self.activity_buttons = []
        if rest:
            self.sleep_plot(world,rest,x,y,w,h)
        else:
            self.text('inactive','Sleep tracking is off. Pause with Space and press Z to enable it.',x+18,y+h-30)
        x,y,w,h = self.cell(1,1,2)
        split = int(w*.55)
        fill(x,y,split-6,h,CARD)
        fill(x+split+6,y,w-split-6,h,CARD)
        self.text('hours','Awake by hour',x+16,y+h-22,WHITE,12,bold=True)
        if rest:
            total = sum(v[1] for v in rest.hours)
            covered = sum(v[2] for v in rest.hours)
            share = f'{covered/total:.1%}' if total else '—'
            self.text('shelter',f'Sleep under cover   {share}',x+split-22,y+h-22,MINT,10,'right')
            step = (split-36)/24
            for i,(ticks,sleep,_) in enumerate(rest.hours):
                left = x+14+step*i
                ratio = 1.-sleep/ticks if ticks else 0
                fill(left,y+38,step-3,h-111,GRID)
                if ratio:
                    fill(left,y+38,step-3,(h-111)*ratio,BLUE)
                if step>=39 or i%2==0:
                    self.text(('hour',i),f'{i:02}',left+step/2,y+20,MUTED,9,'center')
                    self.text(('rate',i),f'{ratio:.0%}' if ticks else '—',left+step/2,y+h-55,WHITE,9,'center')
        else:
            self.text('no_hours','No sleep history',x+16,y+h-56,MUTED)
        self.phase_table(world,x+split+6,y,w-split-6,h)
        self.text('explain','Lower panels use all tracked time. Day means at least 50% light. Sightings are shares of awake time. Meals are per awake creature-minute, one per item or carcass.',18,17,MUTED,9)

    def sleep_plot(self,world,rest,x,y,w,h):
        self.text('trend','Population asleep',x+16,y+h-23,WHITE,12,bold=True)
        for i,days in enumerate((1,3,7)):
            rect=(x+w-290+i*93,y+h-38,87,29)
            self.activity_buttons.append((rect,days))
            fill(*rect,GRID if self.activity_days==days else (22,39,54))
            if self.activity_days==days:
                fill(rect[0],rect[1],87,2,MINT)
            self.text(('days',i),f'{days} day'+('s' if days>1 else ''),rect[0]+43,y+h-23,
                      MINT if days==self.activity_days else WHITE,10,'center',True)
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
        share=f'{latest[1]/latest[2]:.1%}' if latest[2] else '—'
        self.text('latest',share,x+198,y+h-23,LILAC,12,bold=True)
        self.text('legend','Gold shading shows daylight    /    Elapsed min:sec',x+284,y+h-23,GOLD,10)
        ended=sum(rest.reasons)
        if ended:
            from simulation.rest import REASONS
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

    def phase_table(self,world,x,y,w,h):
        self.text('comparison','Day and night',x+16,y+h-22,WHITE,12,bold=True)
        if not world.survey:
            return
        counts=world.survey.diag.total
        labels=('Asleep','Food or carrion seen','Creature seen','Meals from memory',
                'Plant & fungus meals / min','Meat meals / min','Awake minutes combined')
        step=(h-52)/len(labels)
        font=11 if h>300 else 10
        for i,label in enumerate(labels):
            top=y+h-42-step*i
            fill(x+14,top,w-28,1,GRID)
            self.text(('metric',i),label,x+16,top-step/2,MUTED,font)
        for phase,col,colour in [('day',x+w*.74,GOLD),('night',x+w-18,BLUE)]:
            self.text(('phase',phase),phase.title(),col,y+h-22,colour,11,'right',True)
            def value(key):
                return counts[phase+'_'+key]
            ticks=value('animal_ticks')
            awake=ticks-value('sleep_ticks')
            minutes=awake/(60*world.ticks_per_second)
            def fraction(key,enabled=True):
                return f'{value(key)/awake:.1%}' if awake and enabled else '—'
            cells=(f'{value("sleep_ticks")/ticks:.1%}' if ticks and world.rest else '—',
                   fraction('food_seen_awake_ticks',world.perception.vision),
                   fraction('creature_seen_awake_ticks',world.perception.vision and world.interactions),
                   (f'{value("remembered_meals")/(value("food_items")+value("meat_meals")):.1%}'
                    if value("food_items")+value("meat_meals") else '—'),
                   f'{value("food_items")/minutes:.2f}' if awake else '—',
                   f'{value("meat_meals")/minutes:.2f}' if awake and world.web else '—',
                   f'{minutes:,.1f}' if ticks else '—')
            for i,v in enumerate(cells):
                self.text(('phase_value',phase,i),v,col,y+h-42-step*(i+.5),colour,font,'right',True)

    def specialisation(self, world):
        self.picks.clear()
        web = world.web
        if not web:
            self.text('inactive','Pause with Space and press P to enable predation.',18,self.win.height-125)
            return
        palette = (MINT,GOLD,RED,MUTED)
        live = [(o.uid,web.records[o.uid]) for o in world.organisms]
        for j,(label,attr,col) in enumerate((('Inherited attack','attack',RED),('Inherited armour','armour',BLUE),
                                              ('Inherited meat digestion','meat',LILAC))):
            a = np.asarray([100*getattr(r,attr) for _,r in live])
            self.histogram(j,self.cell(j,3,3),label,a,0,100,col,'%')
        self.chart(6,self.cell(1,1,3),web.diet_rows,'Living population by lifetime diet    /    elapsed min:sec',
                   1,STRATEGIES,palette)
        def panel(side, title, heads, rows):
            rect = self.cell(6+side,3,3)
            x,y,w,h = rect
            fill(*rect,CARD)
            self.text(('title',side),title,x+13,y+h-17,WHITE,10,bold=True)
            dy = min(31,(h-51)/5)
            for k,(parts,col,uid) in enumerate([(heads,MUTED,None),*rows]):
                if uid is not None:
                    box = (x+5,y+h-41-(k+.5)*dy,w-10,dy-1)
                    if k%2:
                        fill(*box,(21,36,51))
                    self.picks.append((box,uid))
                for j,part in enumerate(parts):
                    pos = x+14 if j==0 else x+w*(1.-.23*(len(parts)-1-j))-12
                    self.text(('table',side,k,j),part,pos,y+h-41-k*dy,col,9,'left' if j==0 else 'right')

        panel(0,'Completed lives by lifetime diet',('Diet','Lives','Offspring','Mean'),
              [((STRATEGIES[k],str(n),str(births),f'{births/n:.2f}' if n else '—'),palette[k],None)
               for k,(n,births) in enumerate(web.completed)])
        records = [r for _,r in live]
        panel(1,'Behaviour of the living, lifetime',('Has ever','Creatures','Share'),
              [((label,str(n),f'{n/len(records):.0%}' if records else '—'),WHITE,None)
               for label,n in (('Eaten plants/fungi',sum(r.nonmeat>0 for r in records)),
                               ('Scavenged',sum(r.carrion>0 for r in records)),
                               ('Eaten own kill',sum(r.hunted>0 for r in records)),
                               ('Attacked',sum(r.strikes>0 for r in records)),
                               ('Killed',sum(r.kills>0 for r in records)))])
        leaders = sorted(live,key=lambda p:(-p[1].hunted,-p[1].carrion,p[0]))[:5]
        panel(2,'Own-kill energy leaders  /  click',('ID','Plants','Scav.','Kills'),
              [((f'#{uid}',f'{r.nonmeat:.0f}',f'{r.carrion:.0f}',f'{r.hunted:.0f}'),palette[r.strategy()],uid)
               for uid,r in leaders])
        self.text('rules',f'Diet by meat share of feeding energy: herbivore <10%, omnivore 10–90%, carnivore >90%. Unclassified: under {MIN_FEEDS} meals. Lives: born since tracking began.',18,17,MUTED,9)

    def predation(self, world):
        web = world.web
        if not web:
            self.text('inactive','Pause with Space and press P to enable predation.',18,self.win.height-125)
            return
        if self.win.width >= 1200:
            totals = f'Total strikes {web.strikes:,}     Kills {web.kills:,}     Meat meals {web.meals:,}     Carcasses now {len(web.remains):,}'
            self.text('totals',totals,self.win.width-165,self.win.height-28,MUTED,10,'right')
        charts = [
            ('Activity per minute',1,('Strikes','Meat meals'),(GOLD,LILAC)),
            ('Lethal attacks per minute',3,('Kills',),(RED,)),
            ('Meat energy gained per minute',4,('Own kills','Scavenged'),(RED,MINT)),
            ('Mean inherited traits (%)',6,('Attack','Armour','Meat digestion'),(RED,BLUE,LILAC))]
        for i,chart in enumerate(charts):
            self.chart(i,self.cell(i,2,2),web.rows,*chart)
        self.text('note','Time since tracking began (min:sec)    /    Samples every 5 s    /    Rates cover the last 60 s    /    Scavenged includes all meat from other sources.',
                  18,17,MUTED,9)

    def cell(self, i, cols, levels):
        width = (self.win.width-24)/cols
        height = (self.win.height-126)/levels
        return (18+(i%cols)*width, self.win.height-94-(1+i//cols)*height, width-12, height-12)

    def chart(self, i, rect, rows, title, first, names, colors):
        x, y, w, h = rect
        fill(*rect, CARD)
        self.text((i,'heading'), title, x+14, y+h-19, WHITE, 11, bold=True)
        left, bottom, width, height = x+59, y+29, w-80, h-91
        cache = self.charts.setdefault((self.page,i), ChartCache())
        visible = cache.samples(rows, rect, self.page, first, len(names))
        end = visible[-1][0]
        for j, name in enumerate(names):
            value = visible[-1][first+j]
            fmt = '.3f' if names == GENES else '.1f' if self.page or first == 9 else ',d'
            if self.page == 5 or (self.page == 4 and first in (1,3)):
                fmt = ',d'
            txt = '—' if value is None else format(value, fmt)
            self.text((i,'key',j), f'{name}  {txt}', x+14+j*(w-20)/len(names), y+h-42, colors[j], 9)
        if cache.plot is None:
            cache.plot = self._geometry(visible, first, names, left, bottom, width, height, end)
        if not cache.plot:
            msg = 'Waiting for first death' if first == 9 else 'First rate at 1:00' if not self.page else 'No living organisms'
            if self.page == 4 and first != 6:
                msg = 'First rate after 60 simulated seconds'
            self.text((i,'wait'), msg, x+w/2, bottom+height/2, MUTED, 10, 'center')
            return
        lo, hi, lines = cache.plot
        for k in range(3):
            py = bottom + height*k/2
            arcade.draw_line(left, py, left+width, py, GRID)
            val = lo+(hi-lo)*k/2
            self.text((i,'y',k), f'{val:.4g}', left-8, py, MUTED, 9, 'right')
            if end or k == 0:
                self.text((i,'x',k), clock(end*k//2), left+width*k/2, y+13, MUTED, 9, 'center')
        for j, points in enumerate(lines):
            if len(points) > 1:
                arcade.draw_line_strip(points, colors[j], 2)
            if points:
                arcade.draw_circle_filled(*points[-1], 3, colors[j])

    def _geometry(self, visible, first, names, left, bottom, width, height, end):
        values = [v for row in visible for v in row[first:first+len(names)] if v is not None]
        if not values:
            return ()
        lo, hi = 0, max(1, max(values))
        if self.page == 1 or (self.page == 4 and first == 6):
            pad = max((max(values)-min(values))*.1, .01 if names == GENES else 1)
            lo, hi = max(0, min(values)-pad), max(values)+pad
            if names in (DIET, FOOD, ('Meat',)) or self.page == 4:
                hi = min(100, hi)
        lines = []
        for j in range(len(names)):
            points = [(left+width*r[0]/max(end,1), bottom+height*(r[first+j]-lo)/(hi-lo))
                      for r in visible if r[first+j] is not None]
            lines.append(points)
        return lo, hi, lines

    def distributions(self, world):
        data = traits(world)
        if data is None:
            msg = 'No living organisms' if not world.organisms else 'Genetics and digestion are disabled.'
            self.text('empty', msg, 18, self.win.height-120)
            return
        specs = []
        if world.genetics:
            g = world.genetics
            specs.extend((name, g.low, g.high, BLUE, '') for name in GENES[:6])
            specs.extend((name, 0, 100, MINT, '%') for name in GENES[6:8])
            specs.append((GENES[8], g.low, g.high, (251,239,153), ""))
            data[:,6:8] *= 100
        if world.diet:
            specs.extend((name, 0, 100, color, '%') for name, color in zip(DIET, FOODS))
        if world.web:
            specs.append(('Meat', 0, 100, RED, '%'))
            meat = [100*world.web.records[o.uid].meat for o in world.organisms]
            data = np.column_stack((data, meat))
        self.text('note', 'Current population   /   Bar height = organism count. Each chart has its own vertical scale.', 18, 17, MUTED, 9)
        for i, (name, low, high, color, unit) in enumerate(specs):
            cols = 5 if len(specs)>12 else 4 if len(specs)>9 else 3
            self.histogram(i, self.cell(i, cols, 3), name, data[:, i], low, high, color, unit)

    def movement(self, world):
        if not world.mobility:
            tip = ('Pause with Space and press M to enable terrain motion.'
                   if world.terrain else 'Choose a terrain map to enable movement effects.')
            self.text('inactive', tip, 18, self.win.height-125)
            return
        groups = [[], []]
        for organism in world.organisms:
            water = world.mobility.water[world.mobility.cell(organism)]
            groups[int(water)].append(100 * organism.swim)
        for i, (name, color) in enumerate((('On land', MINT), ('In water', BLUE))):
            label = f'{name}   /   {len(groups[i])} alive'
            self.histogram(i, self.cell(i, 2, 1), label, np.asarray(groups[i]), 0, 100, color, '%')
        note = ('Swimming allocation by current location. 0% favours land, 50% is balanced, 100% favours water. Each chart scales independently.'
                if world.genetics else 'Physical genetics disabled. All organisms have balanced movement.')
        self.text('meaning', note, 18, 17, MUTED, 9)

    def histogram(self, i, rect, name, a, low, high, color, unit):
        x, y, w, h = rect
        fill(*rect, CARD)
        self.text((i,'name'), name, x+13, y+h-20, WHITE, 11, bold=True)
        if not len(a):
            self.text((i,'empty'), 'No organisms here', x+13, y+h-48, MUTED)
            return
        counts = np.histogram(a, bins=20, range=(low, high))[0]
        peak = int(max(counts))
        self.text((i,'peak'), f'Peak  {peak}', x+w-13, y+h-20, MUTED, 9, 'right')
        self.text((i,'mean'), f'Mean  {a.mean():.4g}{unit}', x+13, y+h-42, color, 10)
        step = (w-26)/len(counts)
        arcade.draw_line(x+13, y+31, x+w-13, y+31, GRID)
        for k, count in enumerate(counts):
            if count:
                fill(x+13+k*step, y+31, step-1, (h-90)*int(count)/peak, color)
        self.text((i,'low'), f'{low:g}{unit}', x+13, y+15, MUTED, 9)
        self.text((i,'high'), f'{high:g}{unit}', x+w-13, y+15, MUTED, 9, 'right')

    def species(self,world):
        s=world.survey
        w,h=self.win.width,self.win.height
        self.actions=[]
        def button(tag,label,x,y,width,action,colour=WHITE):
            rect=(x,y-16,width,32)
            fill(*rect,GRID)
            self.text(tag,label,x+width/2,y,colour,11,'center',True)
            self.actions.append((rect,action))

        if world.organisms:
            button('csv','Stop CSV' if s.path else 'Record CSV',w-167,h-119,149,'csv',GOLD if s.path else MINT)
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

        limit=max(1,min(9,(h-461)//32))
        self.offset=min(self.offset,max(0,(len(s.rows)-1)//limit)*limit)
        bottom=h-269-limit*32
        fill(18,bottom,w-36,h-229-bottom,CARD)
        headings=['Group','Alive','Births','Deaths','Mixed','Depth','Size','Muscle','Agility','Main diet']
        keys=['group','alive','births','deaths','mixed_births','generations','size','muscle','agility','diet']
        if w<1050:
            headings,keys=headings[:6]+headings[-1:],keys[:6]+keys[-1:]
        step=(w-72)/len(keys)
        for j,name in enumerate(headings):
            self.text(('head',j),name,32+j*step,h-249,MUTED,11,bold=True)
        for k,r in enumerate(s.rows[self.offset:self.offset+limit]):
            y=h-283-k*32
            rect=(20,y-15,w-40,30)
            if k%2==0:
                fill(*rect,(22,38,53))
            self.actions.append((rect,(s.picks[r['group']],)))
            confirmed=r['stage']=='Species'
            for j,key in enumerate(keys):
                val=r.get(key,'—')
                if j==0:
                    val=('S' if confirmed else 'C')+str(val)
                self.text(('row',k,j),f'{val:.2f}' if isinstance(val,float) else str(val),
                          32+j*step,y,WHITE if j else MINT if confirmed else BLUE,11,bold=j==0)
        if not s.rows:
            self.text('empty','No living groups',32,h-283,MUTED,12)
        button('prev','Previous',w-218,bottom-24,98,-limit)
        button('next','Next',w-115,bottom-24,97,limit)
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
        self.text('explain',f'C = candidate      S = estimated species after {s.required} within-group generations      Mixed = births to parents from different groups',18,19,MUTED,10)

    def diagnostics(self,world):
        from simulation.diagnostics import COSTS, GAINS
        from simulation.mating import eligible
        w,h=self.win.width,self.win.height
        d=world.survey.diag
        t=d.total
        secs,r=d.recent(world)
        current=d.report(world)
        hz=world.history.hz
        small=h<680 or w<1200
        size=10 if small else 12
        self.text('since',f'Tracking from {clock(d.start//hz)}     /     Recent window {secs:.0f} s',20,h-112,MUTED,size)
        self.text('output','CSV on' if world.survey.path else 'CSV controls on Species tab',w-20,h-112,MINT,size,'right')
        cw=(w-60)/3
        ch=(h-176)/2
        def panel(i,title,rows,accent):
            x=18+(i%3)*(cw+12)
            y=h-133-(i//3)*(ch+12)
            fill(x,y-ch,cw,ch,CARD)
            fill(x,y-3,cw,3,accent)
            step=min(41,(ch-8)/(len(rows)+1))
            self.text((i,'title'),title,x+14,y-step*.58,accent,size,bold=True)
            for k,(label,value) in enumerate(rows):
                pos=y-step*(1.55+k)
                self.text((i,k,'key'),label,x+14,pos,MUTED,size)
                self.text((i,k,'val'),str(value),x+cw-14,pos,WHITE,size,'right',True)
        def fmt(n):
            return f'{n:,.1f}'
        def pct(n,m):
            return f'{100*n/m:.1f}%' if m else '—'
        def pair(key):
            return f'{r[key]:,}   /   {t[key]:,}'
        panel(0,'Deaths  •  recent / total',[
            ('Predation',pair('killed')),('Energy depleted',pair('energy_empty')),
            ('Oxygen depleted',pair('oxygen_empty')),('Both depleted',pair('both_empty')),
            ('All deaths',pair('diagnostic_deaths')),('Births',pair('diagnostic_births')),
            ('Net change',f"{r['diagnostic_births']-r['diagnostic_deaths']:+,}   /   {t['diagnostic_births']-t['diagnostic_deaths']:+,}")],RED)
        reserve=current['mean_reserve_pct']
        panel(1,'Energy gained  •  recent',[
            ('Algae',fmt(r['algae_gain'])),('Fruit',fmt(r['fruit_gain'])),
            ('Fungi',fmt(r['fungi_gain'])),('Meat',fmt(r['meat_gain'])),
            ('Total gained',fmt(sum(r[k] for k in GAINS))),
            ('Reserves lost at death',fmt(r['reserve_at_death'])),
            ('Mean reserve now',f'{reserve:.1f}%' if reserve is not None else '—')],MINT)
        panel(2,'Energy costs  •  recent',[
            (label,fmt(r[key])) for key,label in zip(COSTS,('Maintenance & turns','Temperature','Brain','Movement','Digestion','Pheromones','Tissue, healing & upkeep','Strikes'))]+[
            ('Total paid',fmt(sum(r[k] for k in COSTS)-r['unpaid_cost']))],GOLD)
        ready=[o for o in world.organisms if eligible(world,o)]
        willing=sum(world.mating.willing(o) for o in ready)
        pending=sum(o.willingness is None for o in ready)
        sources={o.uid for o in ready if world.mating.willing(o)}
        weights=[world.mating.instinct_pct/100*math.prod(world.mating.override_factors(world,o))
                 for o in ready if o.uid in sources and o.mate_scent[0] and o.mate_scent[3] in sources]
        panel(3,'Mating readiness  •  now',[
            ('Juveniles',current['juveniles']),
            ('Sleeping adults',sum(o.sleeping and not world.mating.immature(o,world.history.tick) for o in world.organisms)),
            ('Below threshold',current['low_energy']),('On cooldown',current['cooldown']),
            ('Eligible',len(ready)),('Willing',willing),('Declining',len(ready)-willing-pending),
            ('Undecided',pending),('Eligible with scent',current['scent_now']),
            ('Auto-steered now',len(weights)),
            ('Mean steering weight',pct(sum(weights),len(weights)) if weights else '—')],BLUE)
        multiple=r['multiple_willing_ticks']
        far=r['no_encounter_ticks']
        blocked=r['all_blocked_ticks']
        panel(4,'Pairing  •  recent seconds',[
            ('None willing',fmt(r['no_willing_ticks']/hz)),('One willing',fmt(r['one_willing_ticks']/hz)),
            ('Two or more willing',fmt(multiple/hz)),('    No pair in range',fmt(far/hz)),
            ('    All pairs blocked',fmt(blocked/hz)),('    Successful pairing',fmt((multiple-far-blocked)/hz))],LILAC)
        rows=[]
        for phase in ('day','night'):
            n=r[phase+'_animal_ticks']
            rows.append((phase.title()+' asleep',pct(r[phase+'_sleep_ticks'],n)))
            for key,label in [('food_items','Plant/fungus'),('meat_meals','Meat meals'),('deaths','Deaths')]:
                rows.append(('    '+label,fmt(r[phase+'_'+key]*60*hz/n) if n else '—'))
        panel(5,'Activity  •  recent',rows,MINT)
        self.text('note','Activity rates per creature per minute. Pairing uses eligible creatures only. Recent totals freeze at extinction.',18,16,MUTED,10)

    def habitat(self,world):
        from simulation.habitat_report import BANDS,BINS
        report=world.survey.habitat.report(world)
        h=self.win.height
        font=12 if h>=800 and self.win.width>=1300 else 10
        for i,(name,key,colour) in enumerate(zip(
                ('Swimming allocation','Water oxygen uptake','Lifetime in water'),
                ('swim','water_uptake','time_wet'),(MINT,BLUE,GOLD))):
            if key=='time_wet':
                name+=f'  ({MIN_SECONDS} s+)'
            rect=self.cell(i,3,2)
            x,y,w,height=rect
            fill(*rect,CARD)
            self.text((i,'title'),name,x+14,y+height-21,WHITE,font,bold=True)
            data=[report[key+'_'+b] for b in BINS]
            peak=max(data)
            if not peak:
                self.text((i,'empty'),'No observations',x+14,y+height-50,MUTED,font)
                continue
            desc='   /   '.join(f"{b.title()} {report[key+'_'+b]}" for b in BANDS)
            self.text((i,'desc'),desc,x+14,y+height-48,colour,font)
            step=(w-28)/10
            for j,n in enumerate(data):
                if n:
                    size=(height-110)*n/peak
                    fill(x+14+j*step,y+34,step-3,size,colour)
                    self.text((i,'bin',j),str(n),x+13+(j+.5)*step,y+45+size,WHITE,9,'center')
            for n in (0,50,100):
                self.text((i,'axis',n),str(n)+'%',x+14+(w-28)*n/100,y+16,MUTED,10,
                          'left' if not n else 'right' if n==100 else 'center')
        def panel(i,name,rows):
            rect=self.cell(i,3,2)
            x,y,w,height=rect
            fill(*rect,CARD)
            self.text((i,'title'),name,x+14,y+height-22,MINT,font,bold=True)
            dy=min(46,(height-48)/len(rows))
            for j,(label,value) in enumerate(rows):
                yy=y+height-43-dy*(j+.5)
                self.text((i,j,'l'),label,x+14,yy,MUTED,font)
                self.text((i,j,'r'),str(value),x+w-14,yy,WHITE,font,'right',True)
        rows=[]
        for k in BANDS:
            n=report[k+'_lives']
            avg=f"{report[k+'_offspring']/n:.2f}" if n else '—'
            rows.extend([(k.title()+' lives ended',n),('    Offspring per life',avg)])
        panel(3,'Reproduction by swimming trait',rows)
        panel(4,'Parent combinations',[(a.title()+' + '+b,report['pair_'+a+'_'+b])
                for j,a in enumerate(BANDS) for b in BANDS[j:]])
        panel(5,'Habitat and respiration',[
            ('On land now',report['dry_now']),('In water now',report['wet_now']),
            (f'Only land ({MIN_SECONDS} s+)',report['living_only_land']),(f'Only water ({MIN_SECONDS} s+)',report['living_only_water']),
            ('Matched specialists',report['matched_traits']),('Opposing traits',report['opposed_traits']),
            ('Oxygen deaths on land',report['oxygen_land']),('Oxygen deaths in water',report['oxygen_water'])])
        self.text('habitat_note','Land ≤ 20%     Mixed 20–80%     Water ≥ 80%     •     Each chart scales independently. Lifetime in water needs 30 s of observation.',18,17,MUTED,10)
