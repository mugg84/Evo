"""Experiment lifecycle around the existing Arcade window and music controls."""
from pathlib import Path
import sys
import arcade
from graphics.renderer import EvolutionWindow, MODIFIERS, ARROWS
from graphics.reports_panel import ReportsPanel, load_choice
from graphics.visuals import THEME
from reporting import store
from reporting.data import clock
from simulation import settings_log

PREFERENCE=Path(__file__).resolve().parents[1]/'extinction-muted.flag'
SOUND=Path(__file__).with_name('extinction.wav')


def chime():
    if sys.platform=='win32':
        import winsound
        winsound.PlaySound(str(SOUND),winsound.SND_FILENAME|winsound.SND_ASYNC|winsound.SND_NODEFAULT)
    else:
        arcade.play_sound(arcade.load_sound(SOUND))


class ExperimentWindow(EvolutionWindow):
    ended=False
    alert=True
    pending_experiment=None  # Fields of an experiment that starts with the next new world.

    def __init__(self,*args,report_file=None,**kwargs):
        self.report_file=report_file  # Where the report selection is remembered; tests leave it unset.
        self.report_choice=load_choice(report_file)
        super().__init__(*args,**kwargs)
        self.alert=not PREFERENCE.exists()
        store.ensure_run(self.world)

    def _place_controls(self):
        super()._place_controls()
        panel=self.width-self.PANEL
        self.report_button=(panel+18,46,94,28)
        self.sound_button=(panel+118,46,94,28)

    def footer_buttons(self):
        on=self.alert
        return [('report',self.report_button,'Reports   F3',THEME['button_bg'],THEME['text_primary']),
                ('sound',self.sound_button,('Sound on' if on else 'Sound off')+'   F4',
                 THEME['accent_mint_dim' if on else 'accent_amber_dim'],
                 THEME['accent_mint' if on else 'accent_amber']),
                *super().footer_buttons()]

    def footer_click(self,name):
        if name=='sound':
            self.toggle_sound()
        elif name=='report':
            self.report()
        else:
            super().footer_click(name)

    def toggle_sound(self):
        self.alert=not self.alert
        message='Extinction sound '+('on' if self.alert else 'off')
        try:
            if self.alert: PREFERENCE.unlink(missing_ok=True)
            else: PREFERENCE.touch()
        except OSError:
            message+=' (this session only)'
        self.notify(message)

    def report(self):
        """The Reports & Experiments panel. The simulation waits while it is open."""
        self._panning=False
        self._arrows.clear()
        self.browser=ReportsPanel(self)

    def save_directory(self):
        return store.save_folder(self.world)

    def save_directories(self):
        return [*super().save_directories(),*store.save_folders()]

    def _start_pending(self):
        fields,self.pending_experiment=self.pending_experiment,None
        try:
            folder=store.start(self.world,self.run_config,**fields)
        except (OSError,ValueError) as exc:
            self.notify(f'Experiment not started. {str(exc)[:70]}')
        else:
            self.notify(f'Experiment started: experiments/{folder.name}')

    def _reset_world_state(self,world):
        replaced=getattr(self.world,'experiment',None)
        super()._reset_world_state(world)
        self.ended=False
        store.ensure_run(world)
        message=store.resume(world)
        if self.pending_experiment and not world.history.tick:
            self._start_pending()
        elif message:
            self.notify(message)
        elif replaced and getattr(world,'experiment',None) is None:
            self.notify(f'Experiment "{replaced["name"]}" belongs to the replaced world.')

    def load_selected(self):
        before=self.world
        super().load_selected()
        if self.world is not before:
            # A loaded world has its own experiment, if any.
            self.pending_experiment=None
            message=store.resume(self.world)
            if message:
                self.notify(message)

    def _record_changes(self):
        try:
            store.record_changes(self.world)
        except OSError as exc:
            self.notify(f'Experiment change log not written. {str(exc)[:60]}')

    def on_mouse_press(self,x,y,button,modifiers):
        previous=self.editor
        super().on_mouse_press(x,y,button,modifiers)
        if previous is None and self.editor and not self.ended and self.world.organisms:
            self.editor.allow_live(self.world)

    def _action(self,action):
        if action!='Apply live':
            super()._action(action)
            # Leaving New world setup without replacing an untouched world starts the experiment on it.
            if self.pending_experiment and action=='Cancel' and self.editor is None and not self.world.history.tick:
                self._start_pending()
            return
        from simulation.interventions import apply
        try:
            config=self.editor.read()
            count=apply(self.world,config)
        except (ValueError,ArithmeticError) as exc:
            self.editor.error=str(exc)
            return
        self.run_config=config
        super()._action('Cancel')
        self.notify(f'{count} live settings applied  /  recorded in the change history')
        self._record_changes()

    def _end(self):
        self.ended=True
        self.paused=True
        self.tick_credit=0.
        self.elapsed_ticks=self.world.history.tick
        self.notice_until=0
        self.fast_view=False
        self.inspector.select(0)
        self._refresh_title()
        self.actual_speed=0.
        if self.alert:
            try: chime()
            except Exception:
                self.notify('Alert sound unavailable.')
        if self.stats.open:
            self.notify('Extinct at '+clock(self.world.history.tick/self.world.history.hz)+'   /   F3 for reports')

    def on_update(self,delta_time):
        if self.ended: return
        if self.world.organisms:
            super().on_update(delta_time)
        if not self.world.organisms:
            self._end()

    def on_key_press(self,symbol,modifiers):
        # Feature hotkeys edit the running world's settings: record what they change.
        watch=not (self.editor or self.browser or self.help_open)
        world,before=self.world,settings_log.flatten(self.run_config) if watch else None
        self._handle_key(symbol,modifiers)
        if watch and self.world is world:
            count=len(world.settings_history)
            settings_log.record(world,before,settings_log.flatten(self.run_config))
            if len(world.settings_history)>count:
                self._record_changes()

    def _handle_key(self,symbol,modifiers):
        held=modifiers & MODIFIERS
        # F3 also works from Settings, so that an experiment can be set up before a simulation.
        if symbol==arcade.key.F3 and not (self.browser or self.help_open):
            if not held:
                self.report()
            return
        # Music, help and the open guide behave the same in every state.
        passthrough=symbol in (arcade.key.F1,arcade.key.F2,arcade.key.F10,arcade.key.F11,arcade.key.F12) or self.help_open
        if not passthrough and not self.editor and not self.browser:
            if symbol==arcade.key.F4:
                if not held:
                    self.toggle_sound()
                return
            # Arrows pan the finished world; Shift + arrows (speed) stay blocked.
            if self.ended and (held or symbol not in (arcade.key.TAB,arcade.key.ESCAPE,arcade.key.R,arcade.key.F9,
                                             arcade.key.C,*ARROWS)):
                return
            if self.ended and symbol==arcade.key.R and not held:
                self.paused=False
                self.stats.open=False
        super().on_key_press(symbol,modifiers)

    def on_draw(self):
        super().on_draw()
        if self.ended and not (self.help_open or self.browser or self.editor or self.stats.open):
            self.ui_camera.use()
            width=min(640,self.width-self.PANEL-16)
            x=(self.width-self.PANEL)/2
            y=self.height/2
            fill=arcade.draw_lbwh_rectangle_filled
            fill(x-width/2,y-102,width,204,THEME['panel_bg'])
            fill(x-width/2,y+99,width,3,THEME['accent_coral'])
            elapsed=clock(self.world.history.tick/self.world.history.hz)
            experiment=getattr(self.world,'experiment',None)
            for i,(offset,msg,size,key) in enumerate((
                (65,'POPULATION EXTINCT',18,'accent_coral'),
                (24,'Time survived   '+elapsed,15,'text_primary'),
                (-17,'F3  Reports'+(f'   /   {experiment["name"][:40]}' if experiment else ''),11,'accent_mint'),
                (-64,'Tab  Statistics      R  Restart      F9  Load      F1  Controls',11,'text_secondary'))):
                self._label(('extinct',i),msg,x,y+offset,size,THEME[key],i<2,'center')
