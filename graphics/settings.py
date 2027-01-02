"""In-window editor. A draft can never change a running world.

Two modes. Live: an existing world; only fields in live_fields can be edited.
Setup: a new world; every field can be edited except switches forced by another
switch. Every edit goes through locked()/set_value().

values holds what the screen shows (fractions in SCALED as %); read() and take()
convert to and from configuration units. Layout and drawing: setting_view.py.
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

from graphics.setting_layout import CATEGORIES, SCALED
from graphics.setting_rules import LOWS, POSITIVE, NEEDS, HOTKEYS, BELOW_FATIGUE_LIMIT, FUTURE, lock_reason
from graphics.setting_view import (SettingsView, FIELDS, INDEX, SWITCHES, INDICES, PAGE_OF, hit)

PAGES = CATEGORIES
NAMES = {(s,k):label for s,k,label,*_ in FIELDS}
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
                                  respiration=True, diet=True, web=True, mobility=True, shelter=True,
                                  memory=True, interactions=True, night_enabled=True,
                                  genetics=SimpleNamespace(shape_enabled=True, metabolic=True, appendages=True),
                                  perception=SimpleNamespace(vibration=True, smell=True, vision=True)))


class Settings(SettingsView):
    def __init__(self, config, width, height):
        self.live = False
        self.live_fields = set()
        self.live_capable = set()  # Marked in the editor: could change in the current world.
        self.mouse = (0, 0)
        self.hover_field = None
        self.base = config
        self.has_world = False  # An existing world would be replaced by a new one.
        self.confirm = None     # Confirm waiting for a click.
        self.prompt = None      # Prompt waiting for a name.
        self.panel = None       # 'presets' or 'import' while self.chooser lists files.
        self.source = None      # (name, values) of the last load.
        self.skipped = {}       # Locked fields a load left alone: index -> offered value.
        self.stash = None       # Live draft kept while in new world setup.
        self.focus = None
        self.replace = False
        self.notice = ""
        self.error = ""
        self.hover_box = None
        self.hover_button = None
        self.chooser = None
        self.file_actions = {}
        self.wheel = 0.
        self.indices, self.pages = INDICES, PAGE_OF
        self.base_values = [self.display(i,config[s][k]) for i,(s,k,*_) in enumerate(FIELDS)]
        self.values = list(self.base_values)
        self.init_view(width,height)
        self.refresh_defaults()
        self.arrange()
        self.layout()

    def display(self,i,stored):
        """A configuration value as the screen shows it."""
        value = float(stored)
        return f"{value*100 if FIELDS[i][:2] in SCALED else value:.12g}"

    def refresh_defaults(self):
        """The factory and personal values the draft is compared with."""
        def values(path):
            try:
                data = configuration.load(path)
                return [self.display(i,data[s][k]) for i,(s,k,*_) in enumerate(FIELDS)]
            except (OSError,ValueError,KeyError,TypeError):
                return None
        self.factory = values(configuration.FACTORY)
        mine = values(configuration.PERSONAL) if configuration.PERSONAL.exists() else None
        # Values startup would reject are not offered for comparison either.
        self.personal = mine if mine and self.usable(mine) else None

    def usable(self,values):
        before,live = self.values,self.live
        self.values,self.live = values,False
        try:
            self.read(show=False)
            return True
        except ValueError:
            return False
        finally:
            self.values,self.live = before,live

    # Comparison.
    def comparisons(self):
        return ['factory']+(['personal'] if self.personal else [])+(['world'] if self.has_world else [])

    @property
    def compare(self):
        """The current world when editing it; for a new world personal, else factory, defaults."""
        if self.chosen in self.comparisons():
            return self.chosen
        if self.live:
            return 'world'
        return 'personal' if self.personal else 'factory'

    def reference(self):
        return {'factory':self.factory,'personal':self.personal,'world':self.base_values}[self.compare]

    def modified(self,i):
        ref = self.reference()
        return ref is not None and not same([self.effective(i)],[ref[i]])

    def cycle_compare(self):
        choices = self.comparisons()
        self.chosen = choices[(choices.index(self.compare)+1)%len(choices)]
        self.filter_changed()

    def reference_note(self,i):
        def show(value):
            return ('On' if value=='1' else 'Off') if i in SWITCHES else value
        parts = [f'{name}: {show(values[i])}' for name,values in
                 (('Factory',self.factory),('Personal',self.personal),
                  ('World',self.base_values if self.has_world else None)) if values]
        return '    '.join(parts)

    def reset(self,i):
        """Return one field to the compared value. Locked fields stay as they are."""
        ref = self.reference()
        if ref and self.set_value(i,ref[i]):
            self.focus = None
            self.error = ''
            self.notice = f'{FIELDS[i][2]} reset to the {self.compare} value.'
        self.layout()

    def describe(self):
        """What the draft is: never confuse factory, personal and current world values."""
        if self.has_world:
            changed = sum(not same([a],[b]) for a,b in zip(self.values,self.base_values))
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
            parts.append('Personal defaults file is unusable' if configuration.PERSONAL.exists()
                         else 'No personal defaults saved')
        return '    |    '.join(parts)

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
        self.offset=0
        self.searching=False
        self.arrange()
        self.select(None)
        self.confirm=self.hover_box=self.hover_button=None
        self.skipped={}
        self.source=self.prompt=None
        self.cache.clear()
        self.layout()

    def open_setup(self):
        self.stash=list(self.values)
        self.set_mode(False)

    def back_to_live(self):
        self.values=self.stash
        self.set_mode(True)
        self.notice='Back to the current world. New world setup edits were discarded.'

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
        note = f'Locked, new world required: {lock_reason(key)}.'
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
            self.searching = False
            self.reveal(index)
        self.focus = None if index is None or self.locked(index) else index
        self.replace = True
        self.hover_field = None
        self.notice = self.error = ""
        self.layout()

    def resize(self,width,height):
        """Same draft, selection and dialogs in a window of another size."""
        self.place_view(width,height)
        self.arrange()
        self.cache.clear()
        self.hover_field=self.hover_box=self.hover_button=None
        self.file_actions={}
        self.layout()

    def hover(self,x,y):
        self.mouse = (x,y)
        self.hover_field = self.hover_box = self.hover_button = None
        if self.overlay():
            self.hover_button = next((k for k,r in self.dialog_buttons.items() if hit(r,x,y)),None)
            return
        if self.chooser is not None:
            return
        self.layout()
        self.hover_field = next((i for i,r in self.rows.items() if hit(r,x,y)),None)
        self.hover_box = next((i for i,r in self.boxes.items() if not self.locked(i) and hit(r,x,y)),None)
        self.hover_button = next((k for k,r in self.buttons.items() if hit(r,x,y)),None)

    def scroll(self,amount):
        """Mouse wheel: positive is up."""
        if self.overlay():
            return
        if self.chooser is not None:
            if amount:
                self.file_action('Previous' if amount>0 else 'Next')
            return
        self.wheel += amount*2
        lines = int(self.wheel)
        self.wheel -= lines
        if lines:
            self.scroll_by(-lines)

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
        self.layout()
        self.searching = False
        for action,rect in self.tools.items():
            if hit(rect,x,y):
                if action=='Back to live':
                    self.back_to_live()
                else:
                    self.file_action(action)
                return
        for name,rect in self.controls.items():
            if hit(rect,x,y):
                self.control(name)
                return
        for page,rect in enumerate(self.categories):
            if hit(rect,x,y):
                self.show_category(page)
                return
        for name,rect in self.headers.items():
            if hit(rect,x,y):
                self.select(None)
                self.toggle_group(name)
                return
        for i,rect in list(self.resets.items()):
            if hit(rect,x,y):
                self.select(None)
                self.reset(i)
                return
        for i,rect in list(self.boxes.items()):
            if hit(rect,x,y):
                if self.locked(i):
                    self.select(None)
                    self.notice=f'{FIELDS[i][2]}. {self.lock_note(i)}'
                    return
                self.select(i)
                if i in SWITCHES:
                    self.toggle(i)
                    self.layout()
                return
        bar = self.scrollbar()
        if bar and hit(bar[0],x,y):
            above = y>bar[1][1]+bar[1][3]
            self.scroll_by(-self.page_lines() if above else self.page_lines())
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

    def control(self,name):
        self.select(None)
        if name=='search':
            self.searching = True
        elif name=='modified':
            self.modified_only = not self.modified_only
            self.filter_changed()
        elif name=='live':
            self.live_only = not self.live_only
            self.filter_changed()
        elif name=='compare':
            self.cycle_compare()
        else:
            self.expand_all(name=='expand')

    def show_category(self,page):
        """Open a category, or while filtering scroll to its results."""
        self.select(None)
        if self.filtering():
            self.offset = next((k for k,line in enumerate(self.lines)
                                if line.kind=='title' and line.data==page),self.offset)
        else:
            self.page,self.offset = page,0
        self.layout()

    def tab(self,delta):
        self.layout()
        order = self.visible_order()[::delta]
        rest = order[order.index(self.focus)+1:] if self.focus in order else order
        target = next((i for i in rest if not self.locked(i)),None)
        if target is None and not self.filtering():
            # Past the end of a category: go on to the next one with something to edit.
            for n in range(1,len(PAGES)+1):
                self.page,self.offset,self.focus = (self.page+delta*n)%len(PAGES),0,None
                self.layout()
                target = next((i for i in self.visible_order()[::delta] if not self.locked(i)),None)
                if target is not None:
                    break
                self.page = (self.page-delta*n)%len(PAGES)
        elif target is None:
            target = next((i for i in order if not self.locked(i)),None)
        self.select(target)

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

    def take(self,values,source):
        """Load a whole set of values. Locked fields are skipped in live mode.
        The draft is unchanged if the merged result is invalid."""
        values = [self.display(i,v) for i,v in enumerate(values)]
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
        if self.confirm or self.chooser is not None:
            return
        if self.searching:
            self.query = (self.query+''.join(c for c in char if c.isprintable()))[:40]
            self.filter_changed()
            return
        if char == '/':
            self.select(None)
            self.searching = True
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
            self.layout()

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
        if self.searching:
            if symbol == arcade.key.ESCAPE:
                self.query,self.searching = '',False
                self.filter_changed()
            elif symbol == arcade.key.BACKSPACE:
                self.query = self.query[:-1]
                self.filter_changed()
            elif symbol in (arcade.key.ENTER, arcade.key.NUM_ENTER, arcade.key.TAB):
                self.searching = False  # Enter in the search box never applies or starts.
            if symbol != arcade.key.TAB:
                return
        if symbol == arcade.key.ESCAPE:
            if self.query:
                self.query = ''
                self.filter_changed()
                return
            return "Cancel"
        if symbol == arcade.key.TAB:
            self.tab(-1 if modifiers & arcade.key.MOD_SHIFT else 1)
        elif symbol == arcade.key.SPACE and self.focus in SWITCHES:
            self.toggle(self.focus)
            self.layout()
        elif symbol in (arcade.key.LEFT,arcade.key.RIGHT) and not self.filtering():
            self.show_category((self.page+(1 if symbol==arcade.key.RIGHT else -1))%len(PAGES))
        elif symbol in (arcade.key.PAGEUP,arcade.key.PAGEDOWN):
            self.layout()
            self.scroll_by(self.page_lines()*(1 if symbol==arcade.key.PAGEDOWN else -1))
        elif symbol == arcade.key.DELETE and self.focus is not None:
            self.reset(self.focus)
        elif symbol == arcade.key.BACKSPACE and self.focus is not None and self.focus not in SWITCHES:
            if self.set_value(self.focus, "" if self.replace else self.values[self.focus][:-1]):
                self.replace = False
                self.layout()
        elif symbol in (arcade.key.ENTER, arcade.key.NUM_ENTER):
            return "Apply live" if self.live else self.request("Start simulation")

    def read(self,show=True):
        result = deepcopy(self.base)
        for i, (section, key, label, numeric, upper) in enumerate(FIELDS):
            if self.live and i not in self.live_fields:
                continue  # The existing world keeps its own value.
            low = LOWS.get((section, key), 0)
            positive = (section, key) in POSITIVE
            factor = 100 if (section, key) in SCALED else 1
            try:
                text = self.effective(i)
                value = numeric(text)
                if factor != 1:
                    value = round(value/factor, 12)
                if not math.isfinite(value) or not low <= value <= upper or (positive and not value):
                    raise ValueError
            except ValueError:
                if show:
                    self.select(i)
                kind = "whole number" if numeric is int else "number"
                span = (f"above 0, at most {upper*factor:.12g}" if positive else
                        f"between {low*factor:.12g} and {upper*factor:.12g}")
                raise ValueError(f"{label} needs a {kind} {span}.") from None
            # An untouched field keeps the exact value it came with.
            result[section][key] = self.base[section][key] if text == self.base_values[i] else value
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
            raise ValueError("Offspring share must be above 0% and below 100%.")
        if org["initial_population"] * max(food["max_count"],food["initial_count"]) > 4000000:
            raise ValueError("Initial population × larger food count must be at most 4,000,000.")
        return result

    def status(self,i):
        """When an edit to this field can take effect, for its tooltip."""
        section,key=FIELDS[i][:2]
        if self.locked(i):
            return self.lock_note(i)
        if key=='simulation_speed':
            return 'Applies to new runs. Use Shift+↑ / Shift+↓ during a run.'
        if i in self.live_capable:
            if (section,key) in FUTURE:
                return 'Future offspring: can change during a run. Applies to later births only.'
            return 'Live: can change during a run. Affects existing creatures or conditions.'
        if (section,key) in every_live_key():
            return 'Live only when its feature is on. In this world it needs a new run.'
        return 'New world required (Start simulation).'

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
