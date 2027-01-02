"""Individual inspection and family navigation in the existing sidebar."""
import arcade
from graphics.settings import hit
from graphics.visuals import THEME

MINT = THEME["accent_mint"]
WHITE = THEME["text_primary"]
DIM = THEME["text_secondary"]


def duration(ticks, hz):
    seconds = ticks // hz
    return f"{seconds//60}:{seconds%60:02}"


def mating_status(world, o, tick):
    left = max(0,o.ready_tick-tick)/world.ticks_per_second
    threshold = o.body.threshold if o.body else world.reproduction_threshold
    return ('Juvenile' if world.mating.immature(o,tick) else f'{left:.1f}s cooldown' if left else
            'Sleeping' if o.sleeping else 'Low energy' if o.energy<threshold else
            'Pending' if o.willingness is None else
            'Willing' if world.mating.willing(o) else 'Declining')


def adaptation(life):
    swim,uptake=life.swim,life.aquatic
    if swim is None or uptake is None:
        return 'Incomplete traits'
    if max(swim,uptake)<=.2: return 'Land specialist'
    if min(swim,uptake)>=.8: return 'Water specialist'
    if min(swim,uptake)<.4 and max(swim,uptake)>.6: return 'Opposing traits'
    if (swim+uptake)/2<.4: return 'Land-leaning'
    if (swim+uptake)/2>.6: return 'Water-leaning'
    return 'Amphibious'


class Inspector:
    def __init__(self):
        self.uid = 0
        self.follow = False
        self.offset = 0
        self.limit = 0
        self.controls = []
        self.expanded = set()

    def select(self, uid):
        self.uid = uid
        self.offset = 0
        self.controls.clear()
        if not uid:
            self.follow = False

    def pick(self, win, x, y):
        camera = win.camera_ctrl
        wx, wy = camera.screen_to_world(x, y)
        best = max(12 / camera.zoom, 9)**2
        choice = 0
        for o in win.world.organisms:
            distance = (wx-o.x)**2 + (wy-o.y)**2
            if distance <= best:
                best, choice = distance, o.uid
        self.select(choice)

    def centre(self, win):
        if self.follow:
            organism = win.world.lineage.living.get(self.uid)
            if organism is None:
                self.follow = False
                return
            camera = win.camera_ctrl
            camera.cam_x = organism.x + win.PANEL / (2*camera.zoom)
            camera.cam_y = organism.y
            camera._clamp()

    def mark(self, win):
        organism = win.world.lineage.living.get(self.uid)
        if organism:
            camera = win.camera_ctrl
            x, y = camera.world_to_screen(organism.x, organism.y)
            arcade.draw_circle_outline(x, y, max(14, 13*camera.zoom), MINT, 2)

    def click(self, x, y):
        for rect, action in self.controls:
            if hit(rect, x, y):
                if action == 'snapshot':
                    return action
                if isinstance(action, str) and action != 'follow':
                    self.expanded.symmetric_difference_update({action})
                    self.controls.clear()
                elif action == 'follow':
                    self.follow = not self.follow
                else:
                    self.select(action)
                return

    def sensors(self, world, organism):
        signals = world._sense(organism)[0]
        groups = []
        if world.perception.vision:
            from simulation.senses import WIDTH
            groups.append(('Sectors',slice(world.vision_start,world.vision_start+WIDTH)))
        if world.memory:
            start = world.memory_input
            end = start+world.memory.WIDTH
            groups.append(('Sensory',slice(start,end)))
        start = world.neighbour_start
        yield 'Neighbour sensing', ''
        if world.interactions:
            seen, ahead, left, size, vx, vy = signals[start:start+6]
            yield 'Neighbour', 'Visible' if seen else 'None'
            if seen:
                yield 'Forward', f'{ahead:+.3f}'
                yield 'Left', f'{left:+.3f}'
                yield 'Size contrast', f'{size:+.3f}'
                yield 'Relative fwd', f'{vx:+.3f}'
                yield 'Relative left', f'{vy:+.3f}'
            groups.append(('Neighbour', slice(start,start+6)))
        else:
            yield 'Interactions', 'Off [I]'
        if world.terrain or world.climate or world.daylight or world.shelter or world.web:
            yield 'Environment sensors', ''
        if world.terrain:
            here, change, ahead = signals[start-3:start]
            yield 'Depth here', f'{here:.3f}'
            yield 'Rise ahead', f'{change:+.3f}'
            yield 'Depth ahead', f'{ahead:.3f}'
            groups.append(('Terrain', slice(start-3, start)))
        if world.climate:
            yield 'Thermal signal', f'{signals[world.thermal_input]:+.3f}'
            groups.append(('Thermal', world.thermal_input))
        if world.daylight:
            yield 'Light signal', f'{signals[world.light_input]:.1%}'
            groups.append(('Light',world.light_input))
        if world.shelter:
            i = world.cover_input
            yield 'Cover ahead', f'{signals[i+1]:.0%}'
            groups.append(('Cover',slice(i,i+2)))
        if world.web:
            yield 'Carrion', 'Visible' if signals[start+6] else 'None'
            groups.append(('Carrion',slice(start+6,start+9)))
        from simulation import redesign
        base = world.extra_start
        extra = signals[base:base+redesign.WIDTH]
        yield 'Mates, threat & self', ''
        yield 'Mate scent', f'{extra[redesign.SCENT]:.1%}'
        if extra[redesign.SCENT]:
            yield 'Scent fwd / left', f'{extra[redesign.SCENT_FORWARD]:+.2f} / {extra[redesign.SCENT_LEFT]:+.2f}'
        yield 'Neighbour jaws', f'{extra[redesign.JAW]:.1%}' if world.web else 'Off [P]'
        yield 'Neighbour armour', f'{extra[redesign.ARMOUR]:.1%}' if world.web else 'Off [P]'
        if world.shelter:
            yield 'Cover left / right', f'{extra[redesign.COVER_LEFT]:.0%} / {extra[redesign.COVER_RIGHT]:.0%}'
        if world.respiration:
            yield 'Oxygen trend', f'{extra[redesign.TREND]:+.3f}'
            yield 'Own water uptake', f'{extra[redesign.AQUATIC]:.1%}'
        if world.mobility:
            yield 'Own swimming', f'{extra[redesign.SWIM]:.1%}'
        for label, first, last in (('Mate scent input', redesign.SCENT, redesign.JAW),
                                   ('Threat traits', redesign.JAW, redesign.COVER_LEFT),
                                   ('Side cover', redesign.COVER_LEFT, redesign.TREND),
                                   ('Oxygen trend', redesign.TREND, redesign.AQUATIC),
                                   ('Own traits', redesign.AQUATIC, redesign.WIDTH)):
            groups.append((label, slice(base+first, base+last)))
        turn, thrust, *attack = organism.brain.decide(signals)
        mate = int(bool(world.web))
        yield 'Brain outputs', ''
        yield 'Mate signal', f'{attack[mate]:+.3f}'
        yield 'Turn', f'{turn:+.3f}'
        yield 'Thrust', f'{thrust:.1%}' 
        if world.rest:
            yield 'Sleep signal', f'{attack[-1]:+.3f}'
            groups.append(('Fatigue',world.rest_input))
        if world.web:
            yield 'Attack signal', f'{attack[0]:+.3f}'
        # Hold current sensory inputs constant and remove hidden feedback only.
        if organism.brain.feedback is not None:
            groups.append(('Recurrent', None))
        if world.respiration:
            groups.append(('Oxygen', world.oxygen_input))
        for label, group in groups:
            yield label + ' effect', ''
            if label + ' effect' not in self.expanded:
                continue
            if group is None:
                comparison = organism.brain.decide(signals, use_state=False)
            else:
                masked = signals.copy()
                masked[group] = 0.
                comparison = organism.brain.decide(masked)
            other_turn, other_thrust, *other_attack = comparison
            yield 'Mate change', f'{attack[mate]-other_attack[mate]:+.4f}'
            yield 'Turn change', f'{turn-other_turn:+.4f}'
            yield 'Thrust change', f'{thrust-other_thrust:+.4f}'
            if world.rest:
                yield 'Sleep change', f'{attack[-1]-other_attack[-1]:+.4f}'
            if world.web:
                yield 'Attack change', f'{attack[0]-other_attack[0]:+.4f}'

    def visible_rows(self, world, cells=None):
        book = world.lineage
        life, h = book.inspect(self.uid, world.web)
        o = book.living.get(self.uid)
        tick = world.history.tick if o else life.death
        hz = world.ticks_per_second
        elapsed = tick - max(life.born, book.start)

        yield 'Overview', ''
        if 'Overview' in self.expanded:
            if world.terrain:
                yield 'Adaptation', adaptation(life)
            yield 'Age' if o else 'Lifespan', duration(tick-life.born, hz)
            if o:
                if world.survey:
                    name,score=world.survey.identify(world,o)
                    yield 'Species' if name.startswith('S') else 'Candidate',name
                    yield 'Ref. similarity',f'{score:.1f}%'
                capacity = o.body.capacity if o.body else world.max_energy
                yield 'Energy', f'{o.energy:.1f} / {capacity:.1f}'
                if h:
                    yield 'Health', f'{h.health:.1%}'
                yield 'State', 'Sleeping' if o.sleeping else 'Awake'
                if world.rest:
                    cfg = world.sleep_rules
                    span = cfg['exhaustion_full']-cfg['exhaustion_onset']
                    tired = min(1.,max(0.,(o.fatigue-cfg['exhaustion_onset'])/span))**cfg['exhaustion_exponent']
                    yield 'Fatigue', f'{o.fatigue:.2f} / {cfg["fatigue_limit"]:g}'
                    yield 'Exhaustion', f'{tired:.0%}'
                    if tired:
                        yield 'Speed lost', f'{tired*cfg["exhaustion_speed_pct"]:.1f}%'
                    if o.sleeping:
                        yield 'Asleep for', f'{(world.history.tick-o.sleep_tick+1)/world.ticks_per_second:.1f} s'
                    if o.wake_until > world.history.tick:
                        yield 'Sleep blocked', f'{(o.wake_until-world.history.tick)/world.ticks_per_second:.1f} s'
                    if o.oxygen_lock:
                        yield 'Sleep blocked', 'Low oxygen'
            elif life.hypoxia:
                yield 'Cause of death', 'Oxygen loss'
            if h and h.killer:
                yield 'Killed by', f'#{h.killer}'

        if o:
            yield 'Vision & feeding', ''
            if 'Vision & feeding' in self.expanded:
                p = world.perception
                yield 'Pain', f'{o.pain:.1%}' if p.pain and world.web else 'Off'
                yield 'Touch last tick', ('Yes' if o.touched else 'No') if p.touch and world.interactions else 'Off'
                if p.vibration and world.interactions:
                    power,forward,left = o.vibration
                    yield 'Vibration last tick', f'{power:.1%}'
                    yield 'Forward / left', f'{forward:+.2f} / {left:+.2f}'
                else:
                    yield 'Vibration', 'Off'
                if p.smell:
                    yield 'Smell sensitivity', f'{o.smell_trait:.1%}'
                    yield 'Smell upkeep / s', f'{p.smell_cost*o.smell_trait**2:.4f}'
                    for label,idx in (('Food scent',0),('Carrion scent',3)):
                        power,forward,left = o.odours[idx:idx+3]
                        yield label, f'{power:.1%}'
                        if power:
                            yield 'Forward / left', f'{forward:+.2f} / {left:+.2f}'
                else:
                    yield 'Smell', 'Off'
                yield 'Night vision gene', f'{o.night_trait:.1%}' if world.night_enabled else 'Off'
                yield 'Sight now (%)', f'{world.visibility(o.night_trait):.1%}'
                yield 'Night upkeep / s', f'{p.cost*o.night_trait**2 if world.daylight else 0.:.4f}'
                ticks=world.recognition.window(world)
                yield 'Feeding', 'Asleep' if o.sleeping else 'On recognition'
                yield 'Recall window', f'{ticks/world.ticks_per_second:.2f} s' if ticks else 'Current tick'
                if world.perception.vision:
                    from simulation.senses import CHANNELS, WIDTH
                    start = world.vision_start
                    if cells is None:
                        cells = world._sense(o)[0,start:start+WIDTH].reshape(7,7)
                    yield 'Sight now', 'Left to right'
                    for k,cell in enumerate(cells[::-1]):
                        names = [name[:2] for name,v in zip(CHANNELS[:5],cell) if v>0]
                        yield ('Centre' if k==3 else ('Left ' if k<3 else 'Right ')+str(abs(k-3))), ' '.join(names) or '—'
                    yield 'Al / Fr / Fu', 'Algae / Fruit / Fungi'
                    yield 'Ca / Cr', 'Carrion / Creature'

        if life.genes:
            yield 'Morphology', ''
            if 'Morphology' in self.expanded:
                for name, value in zip(('Size','Muscle','Senses','Field of vision','Agility','Aspect'), life.genes):
                    yield name, f'{value:.3f}'
                yield 'Metabolism', f'{life.genes[8]:.3f}x' if world.genetics.metabolic else 'Off'
                if o:
                    yield 'Basal cost / s', f'{o.body.basal:.3f}'
                    yield 'Recovery rate', f'{life.genes[8] ** world.genetics.recovery_power:.2f}x'
                if world.genetics.appendages:
                    yield 'Tail', f'{life.genes[6]:.1%}'
                    yield 'Lateral fins', f'{life.genes[7]:.1%}'
                else:
                    yield 'Tails & fins', 'Off [L]'

        if o:
            brain = o.brain
            yield 'Brain', ''
            if 'Brain' in self.expanded:
                yield 'Inputs', str(world.inputs)
                yield 'Hidden neurons', str(len(brain.ids))
                yield 'Upkeep / s', f'{len(brain.ids)*world.structure.cost:.4f}'
                yield 'Recurrent', 'On' if brain.feedback is not None else 'Off [N]'
                yield 'Sensory memory', 'On' if world.memory else 'Off [K]'

        yield 'Diet', ''
        if 'Diet' in self.expanded:
            if h and tick >= world.web.diet_start:
                from simulation.predation import STRATEGIES, MIN_FEEDS, Hunter
                from simulation import recent
                yield 'Diet (lifetime)', STRATEGIES[h.strategy()]
                yield 'Feeding events', str(h.feeds)
                if o:
                    window, seconds = recent.since(world, world.web, o)
                    yield f'Diet (last {recent.WINDOW} s)', (
                        STRATEGIES[Hunter(nonmeat=window.plants, carrion=window.scavenged,
                                          hunted=window.hunted, feeds=window.meals).strategy()]
                        if window.meals >= MIN_FEEDS else f'{window.meals} meals: too few')
                    yield 'Recent strikes / kills', f'{window.strikes} / {window.kills}  in {seconds:.0f} s'
                total = h.nonmeat+h.carrion+h.hunted
                yield 'Meat share', f'{(h.carrion+h.hunted)/total:.1%}' if total else '—'
                for name,val in [('Plants & fungi',h.nonmeat),('Scavenged',h.carrion),('Own kills',h.hunted)]:
                    yield name, f'{val:.1f}  ({val/total:.1%})' if total else '—'
            for i, name in enumerate(('Algae','Fruit','Fungi')):
                yield name+' eaten', str(life.meals[i])
                if life.digestion:
                    yield name+' digestion', f'{life.digestion[i]:.1%}'
            if h:
                yield 'Meat digestion', f'{h.meat:.1%}'

        if h or o:
            yield 'Predation', ''
            if 'Predation' in self.expanded:
                if h:
                    yield 'Jaw attack', f'{h.attack:.1%}'
                    yield 'Cost / strike', f'{world.mouth.strike_cost(h.attack):.3f}'
                    yield 'Armour', f'{h.armour:.1%}'
                    yield 'Damage blocked', f'{1 - 1/world.armour.divisor(h.armour):.1%}'
                    yield 'Armour cost / s', f'{world.armour.cost(h.armour):.4f}'
                    yield 'Strikes / kills', f'{h.strikes} / {h.kills}'
                    yield 'Own kill energy', f'{h.gained-h.scavenged:.1f}'
                    yield 'Scavenged energy', f'{h.scavenged:.1f}'
                else:
                    yield 'Predation', 'Off [P]'

        if world.terrain and (o or life.swim is not None or life.thermal or life.aquatic is not None):
            yield 'Habitat', ''
            if 'Habitat' in self.expanded:
                yield 'Adaptation', adaptation(life)
                if o:
                    wet = world.terrain.in_water(o.x, o.y)
                    yield 'Location', 'Water' if wet else 'Land'
                    if world.respiration:
                        from simulation.respiration import basal_factor
                        uptake = o.aquatic if wet else 1.-o.aquatic
                        yield 'Basal adjustment', f'{basal_factor(uptake, world.respiratory_swing)-1:+.1%}'
                    if world.mobility and world.genetics and world.genetics.appendages:
                        saving = o.body.genes.fins * world.genetics.fin_saving if wet else 0.
                        yield 'Fin effort saving', f'{saving:.1%}' 
                    if world.shelter:
                        name, level = world.shelter.describe(o)
                        yield 'Shelter', f'{name} {level:.0%}'
                if life.swim is not None:
                    yield 'Swimming', f'{life.swim:.1%}'
                if life.thermal is not None:
                    optimum, tolerance = life.thermal
                    if o:
                        local = self.local_temperature(world, o)
                        yield 'Local temperature', f'{local:.1f} °C'
                    yield 'Optimum', f'{optimum:.1f} °C'
                    yield 'Tolerance', f'±{tolerance:.1f} °C'
                elif o:
                    yield 'Temperature', 'Off [T]'
                if life.aquatic is not None:
                    if o:
                        yield 'Oxygen reserve', f'{o.oxygen:.1%}'
                    yield 'Water uptake', f'{life.aquatic:.1%}'
                    yield 'Air uptake', f'{1-life.aquatic:.1%}'
                elif o:
                    yield 'Respiration', 'Off [O]'

        yield 'Family', ''
        if 'Family' in self.expanded:
            if life.parent:
                yield 'Parent A', f'#{life.parent}', life.parent
            if life.second_parent:
                yield 'Parent B', f'#{life.second_parent}', life.second_parent
            if o:
                threshold = o.body.threshold if o.body else world.reproduction_threshold
                young = world.mating.immature(o,tick)
                yield 'Mating', mating_status(world, o, tick)
                if young:
                    remaining = world.mating.maturity_ticks - (tick-o.born_tick)
                    yield 'Mature in',f'{remaining/hz:.2f} s'
                yield 'Energy needed',f'{threshold:.1f}'
                yield 'Willingness', '—' if o.willingness is None else f'{o.willingness:.1%}'
                yield 'Minimum',f'{world.mating.willingness_pct:g}%'
                check = world.mating.last_check.get(o.uid)
                if check:
                    other,gap=check
                    yield 'Last check',f'#{other}',other
                    yield 'Genetic gap',f'{gap:.2f}%'
                    yield 'Match','Compatible' if gap<=world.mating.max_genetic_gap_pct else 'Blocked'
                else:
                    yield 'Last check','None'
                yield 'Gap limit',f'{world.mating.max_genetic_gap_pct:g}%'
                strength,_,_,source = o.mate_scent
                yield 'Scent detected',f'{strength:.0%} from #{source}' if strength and not o.sleeping else 'No'
                weight,factors,reason = world.mating.instinct(world,o)
                yield 'Auto steering',f'{weight:.0%}' if reason is None else f'Off: {reason}'
                for name,value in zip(('energy','oxygen','fatigue','injury'),factors):
                    yield f'  x {name}',f'{value:.0%}'
                yield 'Recent damage',f'{o.hurt:.2f}'
            yield 'Tracked gen.' if book.start else 'Generation', str(life.generation)
            yield 'Ancestor (A line)', f'#{life.root}'
            yield 'Offspring', str(len(life.children))
            for child in reversed(life.children):
                yield f'#{child}', 'Alive' if child in book.living else 'Died', child

        yield 'Lifetime', ''
        if 'Lifetime' in self.expanded:
            if book.start:
                yield 'Tracking began', duration(book.start, hz)
            yield 'Time tracked', duration(elapsed,hz)
            yield 'Plant/fungi meals', str(sum(life.meals))
            if world.terrain:
                yield 'Water time', f'{life.wet/elapsed:.1%}' if elapsed else '—'
                yield 'Land time', f'{(elapsed-life.wet)/elapsed:.1%}' if elapsed else '—'
            if o and world.rest:
                yield 'Awake by day', f'{1-o.day_rest/o.days:.1%}' if o.days else '—'
                yield 'Awake at night', f'{1-o.night_rest/o.nights:.1%}' if o.nights else '—'

        if o:
            yield 'Advanced', ''
            if 'Advanced' in self.expanded:
                opened = False
                for row in self.advanced(world, o):
                    if row[1] == '':
                        opened = row[0] in self.expanded
                        yield (*row, 'nested')
                    elif opened:
                        yield row

    @staticmethod
    def local_temperature(world, o):
        local = world.climate.local(o)
        if world.daylight:
            wet = world.terrain.in_water(o.x, o.y)
            local += world.daylight.water_delta if wet else world.daylight.land_delta
        return local

    def advanced(self, world, o):
        brain = o.brain
        if brain.feedback is not None:
            yield 'Neural memory', ''
            yield 'Feedback links', f'{(brain.feedback != 0).sum()} / {brain.feedback.size}'
            yield 'Mean |weight|', f'{abs(brain.feedback).mean():.4f}'
            yield 'Mean |state|', f'{abs(brain.state).mean():.4f}'
        if world.memory:
            yield 'Recent memory', ''
            if 'Recent memory' in self.expanded:
                values = world.memory.data[world.memory.ids.index(o.uid)]
                names = ('Algae','Fruit','Fungi') if world.diet else ('Food',)
                for i,name in enumerate(names):
                    yield name, f'{values[3*i]:.1%}'
                if world.web:
                    yield 'Carrion', f'{values[9]:.1%}'
                if world.interactions:
                    yield 'Neighbour', f'{values[12]:.1%}'
                if world.terrain:
                    yield 'Recent depth', f'{values[15]:.3f}'
                if world.climate:
                    yield 'Recent thermal', f'{values[16]:+.3f}'
                if world.shelter:
                    yield 'Recent cover', f'{values[17]:.1%}'
        yield 'Light & vision', ''
        reach = o.body.range if o.body else world.sensory_range
        degrees = min(360.,world.base_angle*(o.body.genes.vision if o.body else 1.))
        visibility = world.visibility(o.night_trait)
        if world.daylight:
            yield 'Light', f'{world.daylight.light:.0%}'
        yield 'Field of view', f'{degrees:.1f}°'
        yield 'Sight range', f'{reach*visibility:.1f} / {reach:.1f}'
        if o.body or world.climate:
            yield 'Physiology', ''
            if world.climate:
                yield 'Thermal penalty', f'+{o.thermal.penalty(self.local_temperature(world,o)):.1%}'
            if o.body:
                g = world.genetics
                factor = o.body.genes.aspect ** g.exponent
                yield 'Shape evolution', 'On' if g.shape_enabled else 'Off [G]'
                yield 'Shape speed', f'{factor:.3f}x'
                yield 'Shape turning', f'{1/factor:.3f}x'
                if g.appendages:
                    yield 'Max tail boost', f'{g.tail_boost*o.body.genes.tail:.1%}'
                    yield 'Max tail cost', f'{g.tail_cost*o.body.genes.tail:.1%}'
                    yield 'Fin drag', f'{g.fin_drag*o.body.genes.fins:.1%}'
                    yield 'Fin upkeep / s', f'{g.fin_upkeep*o.body.genes.fins:.4f}'
                    yield 'Max water turn gain', f'{g.fin_turn*o.body.genes.fins:.1%}' if world.mobility else 'Off'
        if world.web:
            h = world.web.records[o.uid]
            genes = o.body.genes if o.body else None
            force = world.mouth.damage*h.attack
            if genes:
                force *= genes.muscle*genes.size
            yield 'Jaws & feeding', ''
            yield 'Jaw attack', f'{h.attack:.1%}'
            yield 'Raw hit vs size 1', f'{force:.1%}'
            yield 'Jaw upkeep / s', f'{world.mouth.jaw_upkeep*h.attack**2:.4f}'
            yield 'Meat digestion', f'{h.meat:.1%}'
            yield 'Meat upkeep / s', f'{world.mouth.meat_upkeep*h.meat**2:.4f}'
            yield 'Feeding radius', f'{o.body.reach if o.body else world.feeding_radius:.2f}'
        yield from self.sensors(world,o)

    def draw(self, win):
        book = win.world.lineage
        life, _ = book.inspect(self.uid, win.world.web)
        alive = self.uid in book.living
        x, y = win.width-win.PANEL+14, win.height-110
        width = win.PANEL-28
        fill = win.shapes.rect
        self.controls.clear()

        def label(key, text, left, height, color=WHITE, bold=False, anchor='left'):
            win._label(('inspect', key, bold), text, left, height, 10, color, bold, anchor)

        label('id', f'#{self.uid}   {"Alive" if alive else "Died"}', x, y, MINT, True)
        label('close', 'Esc  ×', x+width, y, DIM, True, 'right')
        self.controls.append(((x+width-52, y-12, 52, 24), 0))
        parent = f'A #{life.parent}' if life.parent else ('Unknown' if book.start else 'Founder')
        for i, (text, action) in enumerate(((parent, life.parent),
                ('Unfollow' if self.follow else 'Follow [F]', 'follow' if alive else None))):
            rect = (x+i*104, y-46, 98, 30)
            fill(*rect, THEME['card_border'] if action else THEME['card_bg'])
            label(('btn',i), text, rect[0]+49, y-31, WHITE if action else DIM, False, 'center')
            if action:
                self.controls.append((rect, action))
        rect = (x, y-82, width, 28)
        fill(*rect, THEME['card_border'] if alive else THEME['card_bg'])
        label('snapshot', 'Save snapshot' if alive else 'Snapshot: living only', x+width/2, y-68,
              MINT if alive else DIM, alive, 'center')
        if alive:
            self.controls.append((rect, 'snapshot'))
        rows = list(self.visible_rows(win.world, getattr(win, "vision_cells", None)))
        # Rows and the scroll hint stay above the sidebar's buttons.
        slots = max(1, int((y-124-win.FOOTER_TOP+18)//23))
        self.limit = max(0, len(rows)-slots)
        self.offset = min(self.limit, self.offset)
        for i, row in enumerate(rows[self.offset:self.offset+slots]):
            name, value = row[:2]
            cy = y-98-i*23
            if value == '':
                indent = 12 if len(row) == 3 else 0
                rect = (x+indent, cy-11, width-indent, 22)
                fill(*rect, THEME['card_bg'])
                self.controls.append((rect, name))
                label(('heading', i), name, x+5+indent, cy, DIM if indent else MINT, True)
                label(('toggle', i), '−' if name in self.expanded else '+',
                      x+width-6, cy, MINT, True, 'right')
                continue
            if len(row) == 3:
                rect = (x, cy-10, width, 21)
                fill(*rect, THEME['card_border'])
                self.controls.append((rect, row[2]))
            label(('key', i), name, x+3, cy, DIM if value else MINT, not value)
            label(('val', i), value, x+width-3, cy, WHITE, False, 'right')
        if self.limit:
            label('scroll', 'Scroll here for more', x, win.FOOTER_TOP+12, DIM)
