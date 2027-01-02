"""In-window editor. A draft can never change a running world.

Two modes. Live: an existing world; only fields in live_fields can be edited.
Setup: a new world; every field can be edited except switches forced by another
switch. Every edit goes through locked()/set_value().
"""
from collections import namedtuple
from copy import deepcopy
import math
from pathlib import Path
import re
import arcade
import configuration
import presets
from simulation.structure import validate as validate_structure
from simulation.diet import validate_diet
from simulation.food import validate_food
from simulation.genetics import validate as validate_genetics
from simulation.rest import sleep_rules
from simulation.mating import Mating

from graphics.visuals import THEME
from graphics.tooltips import TEXTS
from graphics.setting_rules import LOWS, POSITIVE, NEEDS, HOTKEYS, BELOW_FATIGUE_LIMIT, lock_reason

# Section, key, label, numeric type, upper bound.
PAGES = [
    ("Simulation", [
        [
            ("Simulation", [
                ("world", "random_seed", "Random seed", int, 999999999),
                ("world", "ticks_per_second", "Ticks / second", int, 1000),
                ("display", "simulation_speed", "Starting speed (×)", float, 40),
            ]),
            ("Reports", [
                ("evolution", "csv_auto", "Start CSV automatically", int, 1),
                ("evolution", "csv_interval", "CSV interval (simulated s)", int, 86400),
                ("evolution", "confirmation_generations", "Generations to confirm", int, 1000),
            ]),
            ("Population & energy", [
                ("organisms", "initial_population", "Initial population", int, 5000),
                ("organisms", "initial_energy", "Initial energy at size 1", float, 1000000.0),
                ("organisms", "max_energy", "Base energy cap", float, 1000000.0),
            ]),
        ],
        [
            ("Movement & feeding", [
                ("organisms", "max_speed", "Base speed limit", float, 100000.0),
                ("organisms", "max_turn_degrees_per_second", "Max turn (deg/s)", float, 100000.0),
                ("organisms", "feeding_radius", "Feeding radius", float, 100000.0),
            ]),
            ("Energy costs", [
                ("organisms", "basal_energy_per_second", "Basal cost / s", float, 1000000.0),
                ("organisms", "extra_energy_per_second_at_max_speed", "Extra at max speed / s", float, 1000000.0),
                ("genetics", "sense_share_pct", "Sensory share (%)", float, 100),
                ("genetics", "turn_cost", "Turning cost / s", float, 1000000.0),
            ]),
        ],
    ]),
    ("Body", [
        [
            ("Body genetics", [
                ("genetics", "enabled", "Body genes", int, 1),
                ("genetics", "variation_pct", "Initial spread (%)", float, 100),
                ("genetics", "mutation_pct", "Gene mutation (%)", float, 100),
                ("genetics", "strength_pct", "Gene change (SD, %)", float, 100),
                ("genetics", "minimum", "Minimum gene value", float, 1),
                ("genetics", "maximum", "Maximum gene value", float, 3),
                ("genetics", "shape_enabled", "Body shape", int, 1),
                ("genetics", "shape_exponent", "Speed and turn exponent", float, 1),
            ]),
        ],
        [
            ("Metabolism", [
                ("genetics", "metabolism_enabled", "Heritable metabolism", int, 1),
                ("genetics", "metabolic_speed_exponent", "Speed and effort exponent", float, 1),
                ("genetics", "recovery_exponent", "Recovery exponent", float, 1),
            ]),
            ("Locomotion", [
                ("genetics", "appendages", "Tails & fins", int, 1),
                ("genetics", "tail_boost_pct", "Max tail boost (%)", float, 100),
                ("genetics", "tail_cost_pct", "Tail effort cost (%)", float, 100),
                ("genetics", "fin_turn_pct", "Water turn gain (%)", float, 100),
                ("genetics", "fin_saving_pct", "Fin swim cost saving (%)", float, 75),
                ("genetics", "fin_drag_pct", "Fin drag (%)", float, 100),
                ("genetics", "fin_upkeep", "Fin upkeep / s", float, 1000000.0),
            ]),
        ],
    ]),
    ("Brain", [
        [
            ("Senses & brain", [
                ("brain", "sensory_range", "Sensory range", float, 100000.0),
                ("brain", "field_of_vision_degrees", "Field of view (deg)", float, 360),
                ("brain", "interactions", "Interactions", int, 1),
            ]),
            ("Memory", [
                ("brain", "sensory_memory", "Sensory memory", int, 1),
                ("brain", "recurrence", "Recurrent memory", int, 1),
            ]),
        ],
        [
            ("Brain structure", [
                ("brain", "hidden_neurons", "Starting neurons", int, 512),
                ("brain", "min_neurons", "Minimum neurons", int, 512),
                ("brain", "max_neurons", "Maximum neurons", int, 512),
                ("brain", "add_neuron_pct", "Add / birth (%)", float, 100),
                ("brain", "remove_neuron_pct", "Remove / birth (%)", float, 100),
                ("brain", "neuron_cost", "Cost / neuron / s", float, 1000000.0),
            ]),
            ("Neural inheritance", [
                ("evolution", "unique_neuron_pct", "Inherit unique neuron (%)", float, 100),
                ("evolution", "mutation_probability_per_weight", "Mutation probability per weight (0–1)", float, 1),
                ("evolution", "mutation_strength", "Weight change (SD)", float, 100),
            ]),
        ],
    ]),
    ("Mating", [
        [
            ("Reproduction", [
                ("evolution", "reproduction_energy_threshold", "Birth energy threshold at size 1", float, 1000000.0),
                ("evolution", "offspring_energy_fraction", "Offspring share of mean energy (0–1)", float, 1),
                ("evolution", "willingness_pct", "Minimum willingness (%)", float, 100),
                ("evolution", "mate_distance", "Mating distance", float, 100000),
                ("evolution", "minimum_mating_age_s", "Minimum mating age (s)", float, 100000),
                ("evolution", "cooldown_seconds", "Parent cooldown (s)", float, 100000),
            ]),
            ("Genetic compatibility", [
                ("evolution", "max_genetic_gap_pct", "Maximum genetic difference (%)", float, 100),
                ("evolution", "scent_compatibility", "Hide incompatible mate scent", int, 1),
            ]),
            ("Pheromones", [
                ("evolution", "scent_rate", "Scent units per second", float, 10000),
                ("evolution", "scent_cost", "Energy per scent unit", float, 10000),
                ("evolution", "scent_diffusion", "Diffusion (units²/s)", float, 1000000),
                ("evolution", "scent_half_life", "Half-life (s)", float, 10),
                ("evolution", "scent_range", "Detection range", float, 100000),
                ("evolution", "scent_sensitivity", "Detection sensitivity", float, 100000),
                ("evolution", "scent_lifetime_s", "Pulse lifetime (s)", float, 60),
            ]),
        ],
        [
            ("Mating instinct", [
                ("evolution", "instinct_pct", "Automatic mate steering (%)", float, 100),
                ("evolution", "instinct_energy_low_pct", "Energy: off below (% capacity)", float, 100),
                ("evolution", "instinct_energy_full_pct", "Energy: full above (% capacity)", float, 100),
                ("evolution", "instinct_oxygen_low_pct", "Oxygen: off below (%)", float, 100),
                ("evolution", "instinct_oxygen_full_pct", "Oxygen: full above (%)", float, 100),
                ("evolution", "instinct_fatigue_start", "Fatigue: fading above", float, 10),
                ("evolution", "instinct_fatigue_stop", "Fatigue: off at", float, 10),
                ("evolution", "instinct_injury_stop", "Injury: off at recent damage", float, 100),
                ("evolution", "injury_half_life_s", "Injury memory half-life (s)", float, 3600),
            ]),
        ],
    ]),
    ("Food", [
        [
            ("Food supply", [
                ("food", "initial_count", "Initial food", int, 10000),
                ("food", "max_count", "Regeneration limit", int, 10000),
                ("food", "algae_max", "Algae limit (0 = none)", int, 10000),
                ("food", "fruit_max", "Fruit limit (0 = none)", int, 10000),
                ("food", "fungi_max", "Fungi limit (0 = none)", int, 10000),
                ("food", "regeneration_per_second", "New food per second", float, 1000000.0),
                ("food", "fruit_percent", "Fruit spawn (%)", float, 100),
                ("food", "fungi_percent", "Fungi spawn (%)", float, 100),
            ]),
            ("Energy per item", [
                ("food","meat_energy","Meat energy per unit",float,1000000.),
                ("food", "energy_per_item", "Algae energy", float, 1000000.0),
                ("food", "fruit_energy", "Fruit energy", float, 1000000.0),
                ("food", "fungi_energy", "Fungi energy", float, 1000000.0),
            ]),
        ],
        [
            ("Digestion & starting values", [
                ("diet", "enabled", "Digestion", int, 1),
                ("diet", "algae_pct", "Algae efficiency (%)", float, 100),
                ("diet", "fruit_pct", "Fruit efficiency (%)", float, 100),
                ("diet", "fungi_pct", "Fungi efficiency (%)", float, 100),
                ("diet", "upkeep", "Cost / type at 100% / s", float, 1000000.0),
            ]),
            ("Meat digestion", [
                ("genetics","initial_meat_pct","Initial efficiency (%)",float,100),
                ("genetics","meat_upkeep","Max upkeep / s",float,1000000.),
                ("food","meat_processing_pct","Processing loss (%)",float,100),
            ]),
            ("Digestion genetics", [
                ("diet", "spread_pct", "Initial spread (percentage points)", float, 100),
                ("diet", "mutation_pct", "Diet mutation (%)", float, 100),
                ("diet", "strength_pct", "Mutation strength (percentage points)", float, 100),
            ]),
        ],
    ]),
    ("Predation", [
        [
            ("Armour · predation", [
                ("brain", "predation", "Predation", int, 1),
                ("genetics", "initial_armour_pct", "Initial armour (%)", float, 100),
                ("genetics", "armour_strength", "Protection strength", float, 100),
                ("genetics", "armour_upkeep", "Max upkeep / s", float, 1000000.0),
            ]),
            ("Tissue & carcasses", [
                ("food", "tissue_limit", "Maximum tissue at size 1", float, 1000000.0),
                ("food", "mass_scaling", "Scale cap by size²", int, 1),
                ("food", "tissue_growth", "Max growth / s", float, 1000000.0),
                ("food", "recovery_pct", "Carcass recovery (%)", float, 100),
                ("food", "decay_base", "Base decay / s", float, 1000000.0),
                ("food", "decay_pct", "Extra decay (% / s)", float, 100),
            ]),
        ],
        [
            ("Jaws & feeding", [
                ("genetics", "initial_attack_pct", "Initial attack (%)", float, 100),
                ("genetics", "jaw_damage", "Damage multiplier", float, 1000000.0),
                ("genetics", "strike_base", "Base strike cost", float, 1000000.0),
                ("genetics", "strike_extra", "Max extra / strike", float, 1000000.0),
                ("genetics", "jaw_upkeep", "Max jaw cost / s", float, 1000000.0),
                ("genetics","evasion_pct","Evasion weight (%)",float,200),
                ("genetics","strike_delay","Strike cooldown (s)",float,60),
                ("genetics","strike_range","Strike range (×)",float,10),
                ("genetics","heal_rate","Healing (health / s)",float,1),
            ]),
        ],
    ]),
    ("Habitat", [
        [
            ("World & terrain", [
                ("world", "width", "World width", int, 6000),
                ("world", "height", "World height", int, 6000),
                ("terrain", "enabled", "Terrain", int, 1),
                ("terrain", "seed", "Map seed", int, 999999999),
                ("terrain", "water_pct", "Water cover (%)", float, 100),
                ("terrain", "feature_size", "Terrain feature size", float, 6000),
            ]),
        ],
        [
            ("Food habitat", [
                ("terrain", "algae_bias_pct", "Algae in water (%)", float, 100),
                ("terrain", "fruit_bias_pct", "Fruit on land (%)", float, 100),
                ("terrain", "fungi_bias_pct", "Fungi on damp land (%)", float, 100),
                ("terrain", "fungi_moisture_range", "Moisture range (0 = off)", float, 200),
            ]),
            ("Environmental effects", [
                ("terrain", "movement", "Terrain movement", int, 1),
                ("terrain", "respiration", "Respiration", int, 1),
                ("terrain", "respiratory_swing_pct", "Respiratory basal swing (±%)", float, 50),
                ("terrain", "temperature", "Temperature", int, 1),
            ]),

        ],
    ]),
    ("Sleep", [
        [
            ("Sleep", [
                ("brain","sleep","Sleep",int,1),
                ("brain","sleep_entry","Fall asleep above (0–1)",float,1),
                ("brain","sleep_wake","Wake below (0–1)",float,1),
                ("brain","sleep_fatigue_bias","Fatigue lowers entry by",float,1),
                ("brain","min_sleep_seconds","Minimum sleep (s)",float,600),
                ("brain","sleep_basal_pct","Sleeping basal rate (%)",float,100),
            ]),
            ("Shelter", [
                ("brain","shelter","Shelter",int,1),
                ("brain","shelter_recovery_pct","Faster recovery (+%)",float,500),
                ("brain","shelter_energy_pct","Lower sleeping cost (%)",float,100),
                ("brain","sleep_concealment_pct","Extra concealment (%)",float,100),
            ]),
        ],
        [
            ("Waking", [
                ("brain","wake_damage","Wake on damage",int,1),
                ("brain","wake_contact","Wake on new contact",int,1),
                ("brain","wake_vibration","Wake vibration (1 = off)",float,1),
                ("brain","sleep_vibration_pct","Sleeping vibration sense (%)",float,100),
                ("brain","wake_oxygen_pct","Wake below oxygen (%)",float,100),
                ("brain","resume_oxygen_pct","Sleep again above oxygen (%)",float,100),
                ("brain","resleep_seconds","Resleep cooldown (s)",float,600),
                ("brain","sleeping_damage_pct","Damage while asleep (%)",float,500),
            ]),
        ],
    ]),
    ("Fatigue", [
        [
            ("Fatigue", [
                ("brain","fatigue_seconds","Seconds to full fatigue",float,100000),
                ("brain","recovery_seconds","Seconds to recover",float,100000),
                ("brain","rest_fatigue_rate","Standing still rate (×)",float,10),
                ("brain","normal_effort","Normal effort (1×)",float,0.99),
                ("brain","max_fatigue_rate","Maximum effort rate (×)",float,10),
                ("brain","turn_exertion","Turning effort share",float,1),
                ("brain","strike_fatigue_seconds","Fatigue per strike (s)",float,100),
                ("brain","fatigue_limit","Fatigue limit",float,10),
            ]),
        ],
        [
            ("Exhaustion", [
                ("brain","exhaustion_onset","Starts at fatigue",float,10),
                ("brain","exhaustion_full","Full at fatigue",float,10),
                ("brain","exhaustion_exponent","Curve exponent",float,10),
                ("brain","exhaustion_speed_pct","Max speed loss (%)",float,95),
                ("brain","exhaustion_turn_pct","Max turning loss (%)",float,95),
                ("brain","exhaustion_basal_pct","Max extra basal cost (+%)",float,500),
                ("brain","exhaustion_oxygen_pct","Max extra oxygen demand (+%)",float,500),
                ("brain","exhaustion_move_pct","Max extra movement cost (+%)",float,500),
            ]),
        ],
    ]),
    ("Trade-offs", [
        [
            ("Turning", [
                ("genetics","agility_power","Agility exponent",float,1),
                ("genetics","size_turn_power","Size penalty exponent",float,3),
                ("genetics","muscle_turn_power","Muscle boost exponent",float,1),
                ("genetics","water_shape_extra","Extra water shape exponent",float,1),
            ]),
        ],
        [
            ("Energy costs", [
                ("genetics","agility_upkeep","Agility upkeep at 1 / s",float,1000000.),
                ("genetics","size_basal_power","Size basal exponent",float,3),
                ("genetics","muscle_effort_power","Muscle effort exponent",float,4),
            ]),
        ],
    ]),
    ("Climate", [
        [
            ("Day & night", [
                ("terrain", "day_night", "Day / night", int, 1),
                ("terrain", "day_seconds", "Day length (s)", int, 1000000),
                ("terrain", "night_vision_pct", "Night sight range (%)", float, 100),
                ("terrain", "land_swing", "Daily land (±°C)", float, 30),
                ("terrain", "water_swing", "Daily water (±°C)", float, 30),
            ]),
        ],
        [
            ("Seasons", [
                ("terrain", "seasons", "Seasons", int, 1),
                ("terrain", "season_days", "Days per season", int, 10000),
                ("terrain", "daylight_swing", "Daylight shift (±h)", float, 4),
                ("terrain", "annual_land", "Seasonal land (±°C)", float, 30),
                ("terrain", "annual_water", "Seasonal water (±°C)", float, 30),
                ("terrain", "seasonal_food_pct", "Food supply (±%)", float, 100),
            ]),
        ],
    ]),
    ("Perception", [
        [
            ("Vibration", [
                ("brain","vibration","Detect movement",int,1),
                ("brain","vibration_land","Land range",float,1000),
                ("brain","vibration_water","Water range",float,1000),
            ]),
            ("Directional vision", [
                ("brain","sector_vision","Seven visual sectors",int,1),
                ("brain","small_food_pct","Algae sight range (%)",float,100),
                ("brain","food_cover_pct","Food range loss in full cover (%)",float,100),
                ("brain","motion_pct","Still creature range loss (%)",float,100),
            ]),
        ],
        [
            ("Advanced senses", [
                ("brain","pain_input","Pain from attacks",int,1),
                ("brain","touch_input","Creature touch",int,1),
                ("brain","night_gene","Heritable night vision",int,1),
                ("brain","initial_night_pct","Initial night vision (%)",float,100),
                ("brain","night_upkeep","Max night vision cost / s",float,1000000.),
            ]),
            ("Smell", [
                ("brain","smell","Food and carrion scent",int,1),
                ("brain","smell_land","Max land range",float,1000),
                ("brain","smell_water","Max water range",float,1000),
                ("brain","smell_initial_pct","Initial sensitivity (%)",float,100),
                ("brain","smell_cost","Max smell cost / s",float,1000000.),
            ]),
            ("Food recognition", [
                ("brain","recognition_seconds","Remember detected food (s, 0–5)",float,5),
            ]),
        ],
    ]),
]
FIELDS = [item for _,cols in PAGES for col in cols for _,group in col for item in group]
SWITCHES = {i for i,(_,_,_,kind,limit) in enumerate(FIELDS) if kind is int and limit == 1}
INDEX = {(s,k):i for i,(s,k,*_) in enumerate(FIELDS)}
NAMES = {(s,k):label for s,k,label,*_ in FIELDS}


TOOLTIP_WIDTH = 340
# A change that only a click can approve. run() may return an action for the window.
Confirm = namedtuple('Confirm', 'action title body yes no run')
FILE_ERRORS = (ValueError,KeyError,TypeError,OSError,OverflowError,StopIteration,AttributeError,
               RecursionError,presets.csv.Error)


class Prompt:
    """A file name being typed. accept(name) raises to keep the prompt open."""
    def __init__(self,title,accept,value=''):
        self.title,self.accept,self.value,self.error = title,accept,value,''


def same(a,b):
    try:
        return len(a)==len(b) and all(float(x)==float(y) for x,y in zip(a,b))
    except ValueError:
        return False


def every_live_key():
    """Keys that are live once their feature is active."""
    from types import SimpleNamespace
    from simulation.interventions import fields
    return fields(SimpleNamespace(rest=True, daylight=SimpleNamespace(season_start=0), climate=True,
                                  respiration=True, genetics=True, diet=True, web=True))


def hit(rect, x, y):
    left, bottom, width, height = rect
    return left <= x < left + width and bottom <= y < bottom + height


class Settings:
    def __init__(self, config, width, height):
        self.live = False
        self.live_fields = set()
        self.live_capable = set()  # Marked in the editor: could change in the current world.
        self.mouse = (0, 0)
        self.hover_field = None
        self.rows = {}
        self.base = config
        self.has_world = False  # An existing world would be replaced by a new one.
        self.confirm = None     # Confirm waiting for a click.
        self.prompt = None      # Prompt waiting for a name.
        self.panel = None       # 'presets' or 'import' while self.chooser lists files.
        self.source = None      # (name, values) of the last load.
        self.skipped = {}       # Locked fields a load left alone: index -> offered value.
        self.stash = None       # Live draft kept while in new world setup.
        self.width, self.height = width, height
        self.cache = {}
        self.focus = None
        self.replace = False
        self.notice = ""
        self.error = ""
        self.hover_box = None
        self.hover_button = None
        self.values = [str(config[s][k]) for s, k, *_ in FIELDS]

        self.page = 0
        self.left = max(16,(width-1520)//2)
        content = width-2*self.left
        self.font = 15 if width >= 1480 and height >= 860 else 13 if width >= 1200 else 11
        self.chooser=None
        self.file_actions={}
        bar=height-(34 if height>=720 else 21)
        self.tools={name:(width-self.left-394+idx*134,bar-16,126,32)
                    for idx,name in enumerate(('Presets','Import','Export'))}
        self.top = 132 if height >= 720 else 92
        self.bottom = 112 if height >= 720 else 84
        self.heading = 43 if height >= 850 else 33 if height >= 660 else 22
        self.gap = 16 if height >= 720 else 6
        step = (content+6)/len(PAGES)
        self.tabs = [(self.left+i*step,height-self.top+16,step-6,42 if height>=720 else 32)
                     for i in range(len(PAGES))]
        self.boxes = {}
        self.cards = []
        self.indices = []
        self.pages = []
        index = 0
        cw = (content-self.gap)/2
        for page,(_,cols) in enumerate(PAGES):
            self.indices.append([])
            self.cards.append([])
            row = min(66,min((height-self.top-self.bottom-len(col)*(self.heading+6)
                             -(len(col)-1)*self.gap)/sum(len(group) for _,group in col) for col in cols))
            for col,sections in enumerate(cols):
                x = self.left+col*(cw+self.gap)
                top = height-self.top
                bw = min(196,cw*.30)
                for title,group in sections:
                    ch = self.heading+row*len(group)+6
                    self.cards[page].append((title,(x,top-ch,cw,ch)))
                    top -= self.heading
                    for _ in group:
                        pad = min(6,row*.1)
                        self.boxes[index]=(x+cw-bw-16,top-row+pad,bw,row-2*pad)
                        self.rows[index]=(x+8,top-row,cw-16,row)
                        self.indices[page].append(index)
                        self.pages.append(page)
                        index += 1
                        top -= row
                    top -= 6+self.gap
        step=(content+8)/6
        self.slots = [(self.left+i*step,14 if height>=720 else 6,step-8,46 if height>=720 else 34)
                      for i in range(6)]
        w,h = min(560,width-40),190
        x,y = (width-w)/2,(height-h)/2
        self.dialog = (x,y,w,h)
        self.dialog_buttons = {'yes':(x+24,y+24,(w-64)/2,44),
                               'no':(x+40+(w-64)/2,y+24,(w-64)/2,44)}
        self.refresh_defaults()
        self.arrange()

    def refresh_defaults(self):
        """The factory and personal values the draft is compared with."""
        def values(path):
            try:
                data = configuration.load(path)
                return [str(data[s][k]) for s, k, *_ in FIELDS]
            except (OSError,ValueError,KeyError,TypeError):
                return None
        self.factory = values(configuration.FACTORY)
        self.personal = values(configuration.PERSONAL) if configuration.PERSONAL.exists() else None

    def arrange(self):
        """Buttons for the current mode."""
        first = ("Apply live","New world setup") if self.live else ("Start simulation","Restart")
        names = (*first,"Save as default","Restore defaults","Restore factory settings","Cancel")
        self.buttons = dict(zip(names,self.slots))
        x,y,w,h = self.tools['Presets']
        self.tools.pop('Back to live',None)
        if self.has_world and not self.live:
            self.tools['Back to live'] = (x-134,y,w,h)

    def mark_live(self,world):
        from simulation.interventions import fields
        allowed=fields(world)
        self.live_capable={i for i,(section,key,*_) in enumerate(FIELDS) if (section,key) in allowed}

    def allow_live(self,world):
        """Edit an existing world: locked fields are disabled from the start."""
        self.mark_live(world)
        self.live_fields=set(self.live_capable)
        self.has_world=True
        self.set_mode(True)

    def set_mode(self,live):
        self.live=live
        self.arrange()
        self.select(None)
        self.confirm=self.hover_box=self.hover_button=None
        self.skipped={}
        self.source=self.prompt=None
        self.cache.clear()

    def open_setup(self):
        self.stash=list(self.values)
        self.set_mode(False)

    def back_to_live(self):
        self.values=self.stash
        self.set_mode(True)
        self.notice='Back to the current world. New world setup edits were discarded.'

    # Field state.
    def effective(self,i):
        """Value that applies: some switches are decided by other switches."""
        cause = self.forced(i)
        return cause[0] if cause else self.values[i]

    def is_on(self,key):
        return self.effective(INDEX[key])=='1'

    def forced(self,i):
        """(value, reason) when another switch decides this one, otherwise None."""
        key = FIELDS[i][:2]
        if key==('brain','shelter') and not self.is_on(('terrain','enabled')):
            return '0','Terrain is off'
        causes = {('brain','interactions'):(('brain','predation'),('brain','shelter')),
                  ('terrain','day_night'):(('terrain','seasons'),('brain','sleep'))}.get(key,())
        on = [NAMES[c] for c in causes if self.is_on(c)]
        return ('1',' and '.join(on)+(' are on' if len(on)>1 else ' is on')) if on else None

    def locked(self,i):
        return self.forced(i) is not None or (self.live and i not in self.live_fields)

    def set_value(self,i,value):
        if self.locked(i) or self.overlay():
            return False
        self.values[i]=value
        self.skipped.pop(i,None)
        return True

    def lock_note(self,i):
        cause = self.forced(i)
        if cause:
            return f"Locked {'On' if cause[0]=='1' else 'Off'} because {cause[1]}."
        key = FIELDS[i][:2]
        if key==('display','simulation_speed'):
            return 'Locked: starting speed of a new world. Use Shift+↑ / Shift+↓ during a run.'
        if key==('evolution','csv_auto'):
            return 'Locked: applies when a world starts. Use Record CSV in Statistics.'
        if key in every_live_key():
            return 'Locked: its feature is not active in this world.'
        note = f'Locked: {lock_reason(key)}.'
        if (key in HOTKEYS and self.values[i]=='0'
                and all(self.is_on(k) for k in NEEDS.get(key,()))):
            note += f' Pause and press {HOTKEYS[key]} to switch it on.'
        return note

    def inactive_note(self,i):
        """Why an edit here would have no effect, or None."""
        key = FIELDS[i][:2]
        off = [NAMES[k] for k in NEEDS.get(key,()) if not self.is_on(k)]
        if off:
            return 'No effect while off: '+', '.join(dict.fromkeys(off))+'.'
        if key in BELOW_FATIGUE_LIMIT:
            limit = self.values[INDEX['brain','fatigue_limit']]
            try:
                if float(self.values[i])>float(limit):
                    return f'Never reached: above the fatigue limit ({limit}).'
            except ValueError:
                pass
        return None

    def select(self,index):
        if index is not None:
            self.page = self.pages[index]
        self.focus = None if index is None or self.locked(index) else index
        self.replace = True
        self.hover_field = None
        self.notice = self.error = ""

    def hover(self,x,y):
        self.mouse = (x,y)
        if self.overlay():
            self.hover_field = self.hover_box = None
            self.hover_button = next((k for k,r in self.dialog_buttons.items() if hit(r,x,y)),None)
            return
        self.hover_field = next((i for i in self.indices[self.page] if hit(self.rows[i],x,y)),None)
        self.hover_box = next((i for i in self.indices[self.page] if not self.locked(i) and hit(self.boxes[i],x,y)),None)
        self.hover_button = next((k for k,r in self.buttons.items() if hit(r,x,y)),None)

    def toggle(self,i):
        if self.set_value(i,'0' if self.values[i]=='1' else '1'):
            self.replace = True

    def request(self,action):
        """Replacing an existing world needs a separate click to confirm."""
        if not self.has_world:
            return action
        if action=='Start simulation':
            try:
                self.read()
            except ValueError as exc:
                self.error=str(exc)
                return None
        self.ask(action,'Replace the current world?','Anything not saved is lost. Press Esc to keep it.',
                 'Replace world',lambda: action,'Keep current world')

    def ask(self,action,title,body,yes,run,no='Cancel'):
        self.select(None)
        self.confirm=Confirm(action,title,body,yes,no,run)
        self.hover_button=None

    def overlay(self):
        return self.confirm is not None or self.prompt is not None

    def agree(self):
        confirm,self.confirm = self.confirm,None
        try:
            return confirm.run()
        except FILE_ERRORS as exc:
            self.fail(exc)

    def fail(self,exc):
        self.error = 'Settings file error. '+(str(exc)[:85] or 'Empty file.')

    def click(self,x,y):
        if self.confirm:
            if hit(self.dialog_buttons['yes'],x,y):
                return self.agree()
            if hit(self.dialog_buttons['no'],x,y):
                self.confirm=None
            return
        if self.prompt:
            if hit(self.dialog_buttons['yes'],x,y):
                self.submit()
            elif hit(self.dialog_buttons['no'],x,y):
                self.prompt=None
            return
        if self.chooser is not None:
            for action,rect in self.file_actions.items():
                if hit(rect,x,y):
                    self.file_action(action)
                    break
            return
        for action,rect in self.tools.items():
            if hit(rect,x,y):
                if action=='Back to live':
                    self.back_to_live()
                else:
                    self.file_action(action)
                return
        for i,rect in enumerate(self.tabs):
            if hit(rect,x,y):
                self.page = i
                self.select(None)
                self.hover_box = None
                return
        for i in self.indices[self.page]:
            if hit(self.boxes[i],x,y):
                if self.locked(i):
                    self.select(None)
                    self.notice=f'{FIELDS[i][2]}. {self.lock_note(i)}'
                    return
                self.select(i)
                if i in SWITCHES:
                    self.toggle(i)
                return
        for action,rect in self.buttons.items():
            if hit(rect,x,y):
                if action in ("Save as default","Restore defaults","Restore factory settings"):
                    self.defaults_action(action)
                    return
                if action=="New world setup":
                    self.open_setup()
                    return
                if action in ("Start simulation","Restart"):
                    return self.request(action)
                return action

    def defaults_action(self, action):
        self.select(None)
        try:
            if action == "Save as default":
                draft = self.read()
                def save():
                    configuration.save_personal(draft)
                    self.refresh_defaults()
                    self.notice = "Personal defaults saved. They are used at the next launch."
                if configuration.PERSONAL.exists():
                    self.ask('personal','Overwrite your personal defaults?','Factory defaults are not affected.',
                             'Overwrite',save)
                else:
                    save()
                return
            personal = action == "Restore defaults" and configuration.PERSONAL.exists()
            data = configuration.load(configuration.PERSONAL if personal else configuration.FACTORY)
            self.take([str(data[s][k]) for s, k, *_ in FIELDS],
                      "Personal defaults" if personal else "Factory defaults")
            if action == "Restore defaults" and not personal:
                self.notice = "No personal defaults saved. "+self.notice
        except (ValueError, KeyError, TypeError, OSError) as exc:
            self.error = str(exc) if isinstance(exc, ValueError) else "Cannot read or write settings. Check the TOML files and folder permissions."

    def describe(self):
        """What the draft is: never confuse factory, personal and current world values."""
        if self.has_world:
            current = [str(self.base[s][k]) for s, k, *_ in FIELDS]
            changed = sum(not same([a],[b]) for a,b in zip(self.values,current))
            head = 'Current world' if self.live else 'New world draft'
            parts = [head+(f': {changed} change(s) from its settings' if changed else ': same as its settings')]
        else:
            parts = ['New world draft']
        if self.source:
            name,values = self.source
            parts.append('Loaded: '+name+('' if same(values,self.values) else ' (edited since)'))
        matches = [name for name,values in (('factory',self.factory),('personal',self.personal))
                   if values and same(values,self.values)]
        if matches:
            parts.append('Equals '+' and '.join(matches)+' defaults')
        if self.personal is None:
            parts.append('No personal defaults saved')
        return '    |    '.join(parts)

    def take(self,values,source):
        """Load a whole set of values. Locked fields are skipped in live mode.
        The draft is unchanged if the merged result is invalid."""
        before,skipped = self.values,{}
        if self.live:
            merged = list(before)
            for i,value in enumerate(values):
                if i in self.live_fields:
                    merged[i] = value
                elif float(value)!=float(before[i]):
                    skipped[i] = value
        else:
            merged = list(values)
        self.values = merged
        try:
            self.read()
        except ValueError:
            self.values = before
            self.select(None)
            raise
        self.skipped = skipped
        self.source = source, list(merged)
        if not self.live:
            self.notice = source+' loaded. Nothing changes until you start the new world.'
            return
        changed = sum(float(a)!=float(b) for a,b in zip(before,merged))
        self.notice = f'{source}: {changed} live value(s) changed in the draft, {len(skipped)} locked skipped'
        if skipped:
            names = [FIELDS[i][2] for i in skipped]
            more = f' +{len(names)-3} more' if len(names)>3 else ''
            self.notice += f" ({', '.join(names[:3])}{more}; hover to see)"
        self.notice += '.'

    def text(self, char):
        if self.prompt:
            typed = ''.join(c for c in char if c.isprintable())
            self.prompt.value = (self.prompt.value+typed)[:64]
            self.prompt.error = ''
            return
        if self.focus is None or self.locked(self.focus) or char not in "0123456789.,":
            return
        if self.focus in SWITCHES:
            if char in ('0','1'):
                self.set_value(self.focus,char)
            return
        old = "" if self.replace else self.values[self.focus]
        if len(old) < 10 and self.set_value(self.focus, old + char.replace(",", ".")):
            self.replace = False
            self.error = ""

    def key(self, symbol, modifiers):
        if self.confirm:
            # Only a click confirms: Enter can never replace, overwrite or delete.
            if symbol == arcade.key.ESCAPE:
                self.confirm=None
            return
        if self.prompt:
            if symbol == arcade.key.ESCAPE:
                self.prompt=None
            elif symbol == arcade.key.BACKSPACE:
                self.prompt.value=self.prompt.value[:-1]
            elif symbol in (arcade.key.ENTER, arcade.key.NUM_ENTER):
                self.submit()
            return
        if self.chooser is not None:
            action={arcade.key.ESCAPE:"Back",arcade.key.LEFT:"Previous",arcade.key.RIGHT:"Next"}.get(symbol)
            if action:
                self.file_action(action)
            return
        if symbol == arcade.key.ESCAPE:
            return "Cancel"
        if symbol == arcade.key.TAB:
            delta = -1 if modifiers & arcade.key.MOD_SHIFT else 1
            visible = self.indices[self.page]
            start = self.focus if self.focus is not None else (visible[0]-1 if delta>0 else visible[-1]+1)
            self.select(next((j for n in range(1,len(FIELDS)+1)
                              if not self.locked(j:=(start+delta*n)%len(FIELDS))),None))
        elif symbol == arcade.key.SPACE and self.focus in SWITCHES:
            self.toggle(self.focus)
        elif symbol in (arcade.key.LEFT,arcade.key.RIGHT):
            self.page=(self.page+(1 if symbol==arcade.key.RIGHT else -1))%len(PAGES)
            self.select(None)
        elif symbol == arcade.key.BACKSPACE and self.focus is not None and self.focus not in SWITCHES:
            if self.set_value(self.focus, "" if self.replace else self.values[self.focus][:-1]):
                self.replace = False
        elif symbol in (arcade.key.ENTER, arcade.key.NUM_ENTER):
            return "Apply live" if self.live else self.request("Start simulation")

    def read(self):
        result = deepcopy(self.base)
        for i, (section, key, label, numeric, upper) in enumerate(FIELDS):
            if self.live and i not in self.live_fields:
                continue  # The existing world keeps its own value.
            low = LOWS.get((section, key), 0)
            positive = (section, key) in POSITIVE
            try:
                value = numeric(self.effective(i))
                if not math.isfinite(value) or not low <= value <= upper or (positive and not value):
                    raise ValueError
            except ValueError:
                self.select(i)
                kind = "whole number" if numeric is int else "number"
                span = (f"above 0, at most {upper:.12g}" if positive else
                        f"between {low:.12g} and {upper:.12g}")
                raise ValueError(f"{label} needs a {kind} {span}.") from None
            result[section][key] = value
        org, food, evo = result["organisms"], result["food"], result["evolution"]
        try:
            Mating(evo, result["world"]["ticks_per_second"])  # Lifetime and override limits.
            validate_structure(result["brain"])
            validate_food(food)
            validate_diet(result["diet"])
            sleep_rules(result["brain"])
            validate_genetics(result["genetics"])
        except ValueError as exc:
            message = str(exc)
            for (_, key), label in NAMES.items():
                if '_' in key:
                    message = re.sub(rf"\b{key}\b", f"'{label}'", message)
            raise ValueError(message) from None
        if not 0 < org["initial_energy"] <= org["max_energy"]:
            raise ValueError("Initial energy must be positive and within maximum energy.")
        if not 0 < evo["reproduction_energy_threshold"] <= org["max_energy"]:
            raise ValueError("Birth threshold must be positive and within maximum energy.")
        if not 0 < evo["offspring_energy_fraction"] < 1:
            raise ValueError("Offspring share must be greater than 0 and less than 1.")
        if org["initial_population"] * max(food["max_count"],food["initial_count"]) > 4000000:
            raise ValueError("Initial population × larger food count must be at most 4,000,000.")
        return result

    def label(self, tag, text, x, y, size, color, center=False, bold=False):
        if tag not in self.cache:
            self.cache[tag] = arcade.Text(
                text, round(x), round(y), color, size,
                anchor_y="center",
                anchor_x="center" if center else "left",
                font_name="Arial",
                bold=bold,
            )
        obj = self.cache[tag]
        if obj.text != text:
            obj.text = text
        if obj.color != color:
            obj.color = color
        obj.draw()

    def draw(self):
        fill = arcade.draw_lbwh_rectangle_filled
        outline = arcade.draw_lbwh_rectangle_outline
        fill(0, 0, self.width, self.height, THEME["panel_bg"])

        left, h = self.left, self.height
        content_w = self.width - 2 * left
        small = self.font
        bar = h-(34 if h>=720 else 21)
        title = "Live settings" if self.live else "New world setup" if self.has_world else "Simulation settings"
        self.label("title",title,left,bar,20 if h>=720 else 15,THEME["text_primary"],bold=True)
        if self.chooser is not None:
            self.draw_files()
            self.draw_overlay()
            return
        if h>=720:
            self.label("source",self.describe(),left,bar-27,11,THEME["text_secondary"])
        for action,rect in self.tools.items():
            x,y,width,height=rect
            fill(*rect,THEME["button_bg"])
            self.label(action,action,x+width/2,bar,12,THEME["accent_mint"],True,True)
        x=left+(250 if h>=720 else 210)
        legend=(("live","Changes during this run" if self.live else "Can change during a run"),
                ("locked" if self.live else "fixed","Locked until a new world" if self.live else "Needs a new world"),
                ("inactive","No effect: feature off"))
        colours={"live":"live_setting","locked":"locked_border","fixed":"text_primary","inactive":"accent_amber"}
        limit=min(r[0] for r in self.tools.values())
        for tag,text in legend:
            if x+170>limit:
                break
            fill(x,bar-6,4,12,THEME[colours[tag]])
            self.label(("legend",tag),text,x+11,bar,11,THEME["text_secondary"])
            x+=185
        for i,(x,y,w,th) in enumerate(self.tabs):
            active = self.page==i
            fill(x,y,w,th,THEME["button_bg"] if active else THEME["card_bg"])
            if active:
                fill(x,y,w,3,THEME["accent_mint"])
            self.label(("tab",i),PAGES[i][0],x+w/2,y+th/2,min(small,max(9,int(w/8))),
                       THEME["accent_mint"] if active else THEME["text_primary"],True,True)
        for k,(title,rect) in enumerate(self.cards[self.page]):
            x,y,w,ch=rect
            fill(*rect,THEME["card_bg"])
            outline(*rect,THEME["card_border"],1)
            self.label(("card",self.page,k),title,x+16,y+ch-self.heading/2,small,THEME["accent_mint"],bold=True)
            fill(x+16,y+ch-self.heading,w-32,1,THEME["card_border"])
        for i in self.indices[self.page]:
            x,y,w,bh=self.boxes[i]
            active = i==self.focus
            hover = i==self.hover_box
            field = FIELDS[i][2]
            left_edge = x+w+32-(content_w-self.gap)/2
            locked=self.locked(i)
            live=not locked and i in (self.live_fields if self.live else self.live_capable)
            ink="text_muted" if locked else "live_setting" if live else "text_primary"
            self.label(("field",i),field,left_edge,y+bh/2,small,THEME[ink])
            switch=i in SWITCHES
            enabled=switch and self.effective(i)=='1'
            value=('On' if enabled else 'Off') if switch else self.values[i]
            bg = THEME["accent_mint_dim"] if enabled else THEME["input_active_bg" if active else "input_hover_bg" if hover else "input_bg"]
            fill(x,y,w,bh,THEME["locked_bg"] if locked else bg)
            border=THEME["locked_border" if locked else
                         "accent_mint" if active else "input_hover_border" if hover else "input_border"]
            outline(x,y,w,bh,border,2 if active else 1)
            if live:
                fill(x,y,4,bh,THEME["live_setting"])
            self.label(("value",i),value,x+w/2,y+bh/2,small,THEME["text_muted" if locked else "accent_mint" if enabled else "text_primary"],True,True)
            if locked:
                self.draw_padlock(x+w-16,y+bh/2)
            if i in self.skipped or self.inactive_note(i):
                arcade.draw_circle_filled(x-9,y+bh/2,3.5,THEME["accent_amber"])
        hints = {
            "Perception":"Awake creatures eat recognised food on contact. Recall requires sensory memory. Zero uses current sight or smell only.",
            "Mating":"Minimum age applies to founders and offspring. Set it to 0 for immediate maturity. Parent cooldown is separate.",
            "Climate":"Sleep and seasons require the day and night cycle.",
            "Sleep":"Sleep levels use the 0–1 output. Wake must be at most fall-asleep minus fatigue effect. Shelter needs terrain.",
            "Fatigue":"Rates use simulated seconds. Effort is thrust plus a share of turning. Exhaustion maxima apply from 'Full at'.",
            "Trade-offs":"Agility upkeep scales with agility squared. A lower agility exponent reduces turning gains.",
            "Food":"Initial food can exceed the regeneration limit. Meat energy is per carcass unit before digestion.",
            "Predation":"Predation enables interactions between creatures.",
        }
        default=("Nothing changes until you start the new world and confirm. Restart repeats the current settings."
                 if self.has_world else
                 "Start simulation uses your edits in a new world. Restart uses the previous settings.")
        note=self.error or self.notice or hints.get(PAGES[self.page][0],default)
        if self.live:
            note=self.error or self.notice or "Blue fields affect this run. Grey fields are locked. Enter applies edits. Esc discards them."
        self.label("message",note,left,self.bottom-26 if h>=720 else 61,12 if self.width>=1080 else 10,
                   THEME["accent_coral" if self.error else "text_secondary"])
        # Action buttons
        for name, (bx, by, bw, bh) in self.buttons.items():
            is_primary = name in ("Start simulation","Apply live")
            hovered = name == self.hover_button and not self.overlay()
            if is_primary:
                bg = THEME["button_primary_hover_bg"] if hovered else THEME["button_primary_bg"]
                fg = THEME["text_dark"]
            else:
                bg = THEME["button_hover_bg"] if hovered else THEME["button_bg"]
                fg = THEME["text_primary"]
            fill(bx, by, bw, bh, bg)
            if not is_primary:
                outline(bx, by, bw, bh, THEME["input_hover_border"] if hovered else THEME["card_border"], 1)
            caption = {"Restore factory settings":"Factory defaults",
                       "Restore defaults":"Personal defaults",
                       "Save as default":"Save personal default",
                       "Start simulation":"Start new world" if self.has_world else name}.get(name,name)
            self.label(name,caption,bx+bw/2,by+bh/2,min(13, max(9,int(bw/15))),fg,center=True,bold=True)
        if self.hover_field in self.indices[self.page]:
            self.draw_tooltip(self.hover_field)
        self.draw_overlay()

    def draw_padlock(self,x,y):
        colour=THEME["text_muted"]
        arcade.draw_arc_outline(x,y+1,7,10,colour,0,180,2)
        arcade.draw_lbwh_rectangle_filled(x-5,y-6,10,7,colour)

    def draw_overlay(self):
        if self.confirm:
            c = self.confirm
            self.draw_dialog(c.title,c.body,c.yes,c.no,THEME["accent_coral"])
        elif self.prompt:
            p = self.prompt
            self.draw_dialog(p.title,p.value+'|',"Save",'Cancel',THEME["accent_mint"],p.error)

    def draw_dialog(self,title,body,yes,no,accent,error=''):
        x,y,w,h=self.dialog
        arcade.draw_lbwh_rectangle_filled(0,0,self.width,self.height,(0,0,0,160))
        arcade.draw_lbwh_rectangle_filled(x,y,w,h,THEME["card_bg"])
        arcade.draw_lbwh_rectangle_outline(x,y,w,h,accent,2)
        self.label("dialog_title",title,x+w/2,y+h-36,16,THEME["text_primary"],True,True)
        self.label("dialog_body",body,x+w/2,y+h-76,12,THEME["text_secondary"],True)
        self.label("dialog_error",error,x+w/2,y+h-101,11,THEME["accent_coral"],True)
        for (name,rect),caption in zip(self.dialog_buttons.items(),(yes,no)):
            bx,by,bw,bh=rect
            hovered=name==self.hover_button
            arcade.draw_lbwh_rectangle_filled(*rect,THEME["button_hover_bg" if hovered else "button_bg"])
            arcade.draw_lbwh_rectangle_outline(*rect,accent if name=='yes' else THEME["card_border"],1)
            self.label(("dialog",name),caption,bx+bw/2,by+bh/2,13,THEME["text_primary"],True,True)

    def status(self,i):
        """When an edit to this field can take effect, for its tooltip."""
        section,key=FIELDS[i][:2]
        if self.locked(i):
            return self.lock_note(i)
        if key=='simulation_speed':
            return 'Applies to new runs. Use Shift+↑ / Shift+↓ during a run.'
        if i in self.live_capable:
            return 'Can change during a run.'
        if (section,key) in every_live_key():
            return 'Live only when its feature is on. In this world it needs a new run.'
        return 'Takes effect in a new world (Start simulation).'

    def tooltip_layout(self,i):
        section,key,title=FIELDS[i][:3]
        live=not self.locked(i) and i in (self.live_fields if self.live else self.live_capable)
        parts=((('tip_title',i),title,THEME["text_primary"],True),
               (('tip_body',i),TEXTS[section,key],THEME["text_secondary"],False),
               (('tip_status',i,live),self.status(i),THEME["live_setting" if live else "text_muted"],False))
        notes=[self.inactive_note(i),
               f'Skipped on load: {self.skipped[i]}' if i in self.skipped else None]
        parts+=tuple((('tip_note',i,n),note,THEME["accent_amber"],False)
                     for n,note in enumerate(notes) if note)
        width=min(TOOLTIP_WIDTH,self.width-24)
        texts=[]
        for tag,text,color,bold in parts:
            if tag not in self.cache:
                self.cache[tag]=arcade.Text(text,0,0,color,11,width=width-24,multiline=True,
                                            anchor_y="top",font_name="Arial",bold=bold)
            obj=self.cache[tag]
            if obj.text!=text:
                obj.text=text
            texts.append(obj)
        height=sum(t.content_height for t in texts)+12*2+6*(len(texts)-1)
        row_y,row_height=self.rows[i][1],self.rows[i][3]
        x=max(8,min(self.mouse[0]+14,self.width-width-8))
        # Below the hovered row, or above it when there is no room, so the value stays visible.
        y=row_y-4-height
        if y<8:
            y=min(row_y+row_height+4,self.height-height-8)
        return (x,y,width,height),texts

    def draw_tooltip(self,i):
        rect,texts=self.tooltip_layout(i)
        x,y,width,height=rect
        arcade.draw_lbwh_rectangle_filled(*rect,THEME["tooltip_bg"])
        arcade.draw_lbwh_rectangle_outline(*rect,THEME["input_hover_border"],1)
        top=y+height-12
        for obj in texts:
            obj.position=(round(x+12),round(top))
            obj.draw()
            top-=obj.content_height+6

    def file_action(self,action):
        self.select(None)
        try:
            if action=='Export':
                draft=self.read()
                self.prompt=Prompt('Export configuration as',
                                   lambda name: self.write(presets.EXPORTS,name,draft,'export'))
            elif action=='Save preset':
                draft=self.read()
                self.prompt=Prompt('Save as preset',
                                   lambda name: self.write(presets.PRESETS,name,draft,'preset'))
            elif action in ('Presets','Import'):
                self.panel=action.lower()
                self.file_page=0
                self.list_files()
            elif action=='Back':
                self.close_panel()
            elif action in ('Previous','Next'):
                self.file_page=max(0,min(max(0,len(self.chooser)-1)//self.per_page,
                                         self.file_page+(1 if action=='Next' else -1)))
                self.file_actions={}
            elif action=='Browse':
                path=self.browse()
                if path:
                    self.load_file(Path(path),"File '"+Path(path).name+"'")
            elif isinstance(action,tuple):
                verb,path = action[0],self.chooser[action[1]]
                if verb=='load':
                    self.load_file(path,"Preset '"+path.stem+"'")
                elif verb=='rename':
                    self.prompt=Prompt('Rename preset',lambda name: self.rename(path,name),path.stem)
                else:
                    def delete():
                        path.unlink()
                        self.list_files()
                        self.notice=f"Preset '{path.stem}' deleted."
                    self.ask('delete',f"Delete preset '{path.stem[:32]}'?",'This cannot be undone.','Delete',delete)
            else:
                path=self.chooser[action]
                self.load_file(path,"File '"+path.name+"'")
        except FILE_ERRORS as exc:
            self.fail(exc)

    def load_file(self,path,source):
        self.take(presets.load(path,self.base,FIELDS),source)
        self.close_panel()

    def close_panel(self):
        self.chooser=self.panel=None
        self.file_actions={}

    def list_files(self):
        if self.panel is None:
            return
        self.chooser = presets.named() if self.panel=='presets' else presets.files()
        self.file_actions={}
        self.file_page = min(self.file_page,max(0,len(self.chooser)-1)//getattr(self,'per_page',1))

    def browse(self):
        """The system's open-file window. Returns a path or an empty string."""
        try:
            import tkinter
            from tkinter import filedialog
            root=tkinter.Tk()
            try:
                root.withdraw()
                root.attributes('-topmost',True)
                return filedialog.askopenfilename(parent=root,title='Import settings',
                                                  filetypes=[('Settings','*.toml *.csv')]) or ''
            finally:
                root.destroy()
        except Exception as exc:  # No Tk or no desktop: the list still works.
            raise OSError('The file window is unavailable. Copy the file into exports/.') from exc

    def submit(self):
        prompt=self.prompt
        try:
            name=presets.clean_name(prompt.value)
            self.prompt=None
            prompt.accept(name)
        except FILE_ERRORS as exc:
            prompt.error=str(exc)[:75]
            if self.confirm is None:
                self.prompt=prompt

    def write(self,folder,name,draft,kind):
        path=folder/(name+'.toml')
        def save():
            presets.save(draft,path,overwrite=True)
            self.list_files()
            self.notice = (f"Preset '{name}' saved." if kind=='preset' else
                           f'Exported to {folder.name}/{path.name}')
        if path.exists():
            self.ask('overwrite',f"Overwrite '{name[:32]}'?",'The existing file will be replaced.','Overwrite',save)
        else:
            save()

    def rename(self,path,name):
        target=path.with_name(name+'.toml')
        def move():
            path.replace(target)
            self.list_files()
            self.notice=f"Preset renamed to '{name}'."
        if target.name==path.name:
            return
        if target.exists() and not target.samefile(path):  # samefile: only the letter case changes.
            self.ask('overwrite',f"Overwrite '{name[:32]}'?",'Another preset has this name.','Overwrite',move)
        else:
            move()

    def draw_files(self):
        fill=arcade.draw_lbwh_rectangle_filled
        left=self.left
        width=self.width-2*left
        saved=self.panel=='presets'
        self.file_actions={}
        self.per_page=max(1,(self.height-220)//46)
        self.label('import_hint','Presets in presets/' if saved else
                   'Import from exports/ or reports/    •    A CSV gives its starting settings',
                   left,self.height-83,13,THEME['text_secondary'])

        def button(action,rect,caption,tag):
            self.file_actions[action]=rect
            x,y,w,h=rect
            fill(*rect,THEME['button_bg'])
            self.label(tag,caption,x+w/2,y+h/2,12,THEME['text_primary'],True,True)

        start=self.file_page*self.per_page
        for j,path in enumerate(self.chooser[start:start+self.per_page]):
            y=self.height-132-j*46
            rect=(left,y-20,width,40)
            fill(*rect,THEME['card_bg'])
            name=path.stem if saved else path.parent.name+'/'+path.name
            self.label(('file',j),name[:65],left+18,y,13,THEME['text_primary'])
            if saved:
                for n,verb in enumerate(('load','rename','delete')):
                    button((verb,start+j),(left+width-330+n*108,y-16,100,32),verb.title(),('row',verb,j))
            else:
                self.file_actions[start+j]=rect
                self.label(('kind',j),path.suffix.upper()[1:],left+width-60,y,12,THEME['accent_mint'],True,True)
        if not self.chooser:
            self.label('empty','No presets yet.' if saved else 'No files yet. Use Browse to pick one.',
                       left,self.height-140,13,THEME['text_primary'])
        self.label('files_error',self.error or self.notice,left,86,11,
                   THEME['accent_coral' if self.error else 'text_secondary'])
        if saved:
            button('Save preset',(left,20,250,38),'Save current as preset',('file_button','save'))
        else:
            button('Browse',(left,20,250,38),'Browse for a file...',('file_button','browse'))
        self.label('file_page',f'Page {self.file_page+1} of {max(1,math.ceil(len(self.chooser)/self.per_page))}',
                   left+270,39,12,THEME['text_primary'])
        for j,name in enumerate(('Previous','Next','Back')):
            button(name,(left+width-420+j*142,20,136,38),name,('file_button',name))
