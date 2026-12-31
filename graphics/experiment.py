"""Experiment lifecycle around the existing Arcade window and music controls."""
from pathlib import Path
import sys
from time import perf_counter
import traceback
import arcade
from graphics.renderer import EvolutionWindow, phenotype_colour
from graphics.field_report import duration, sheet
from graphics.visuals import THEME
from simulation import species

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
    report_status=''

    def __init__(self,*args,**kwargs):
        super().__init__(*args,**kwargs)
        self.alert=not PREFERENCE.exists()

    def _reset_world_state(self,world):
        super()._reset_world_state(world)
        self.ended=False
        self.report_status=''

    def on_mouse_press(self,x,y,button,modifiers):
        previous=self.editor
        super().on_mouse_press(x,y,button,modifiers)
        if previous is None and self.editor and not self.ended and self.world.organisms:
            self.editor.allow_live(self.world)

    def _action(self,action):
        if action!='Apply live':
            return super()._action(action)
        from simulation.interventions import apply
        try:
            config=self.editor.read()
            count=apply(self.world,config)
        except (ValueError,ArithmeticError) as exc:
            self.editor.error=str(exc)
            return
        self.run_config=config
        super()._action('Cancel')
        survey=self.world.survey
        status='logged to CSV' if survey.path else 'CSV recording off'
        self.notify(f'{count} live settings applied  /  '+(survey.error or status))

    def _report(self,final):
        w=self.world
        survey=w.survey
        if not final:
            survey.sample(w)
            if survey.path:
                if survey.next_write-survey.delay!=w.history.tick:
                    survey.export(w)
            else:
                survey.finish_recording(w)
        elif not survey.last_csv and not survey.error:
            survey.finish_recording(w)
        source=survey.last_csv
        try:
            if source is None:
                raise OSError(survey.error or 'CSV unavailable')
            png=source.with_suffix('.png') if final else source.with_name(
                source.stem+f'-tick-{w.history.tick}.png')
            art=sheet(w,phenotype_colour)
            # Publish only a fully encoded image.
            temp=png.with_suffix('.png.tmp')
            art.save(temp,format='PNG')
            temp.replace(png)
            return 'CSV and PNG saved in reports'
        except Exception as exc:
            traceback.print_exc()
            return ('CSV saved. PNG failed' if source else 'Report failed')+' - '+str(exc)[:38]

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
        self.report_status=self._report(True)
        if self.stats.open:
            self.notify('Extinct at '+duration(self.world.history.tick/self.world.history.hz)+'   /   '+self.report_status)

    def on_update(self,delta_time):
        if self.ended: return
        if self.world.organisms:
            super().on_update(delta_time)
        if not self.world.organisms:
            self._end()

    def on_key_press(self,symbol,modifiers):
        if symbol in (arcade.key.F10,arcade.key.F11,arcade.key.F12):
            return super().on_key_press(symbol,modifiers)
        if not self.editor and not self.browser:
            if symbol==arcade.key.F4:
                self.alert=not self.alert
                message='Extinction sound '+('on' if self.alert else 'off')
                try:
                    if self.alert: PREFERENCE.unlink(missing_ok=True)
                    else: PREFERENCE.touch()
                except OSError:
                    message+=' (this session only)'
                self.notify(message)
                return
            if symbol==arcade.key.F3:
                if self.ended:
                    if 'failed' in self.report_status.lower():
                        self.world.survey.error=''
                        self.report_status=self._report(True)
                    self.notify(self.report_status)
                else:
                    self.paused=True
                    self._refresh_title()
                    self.notify(self._report(False)+'   /   Space resumes')
                return
            if self.ended and symbol not in (arcade.key.TAB,arcade.key.ESCAPE,arcade.key.R,arcade.key.F9):
                return
            if self.ended and symbol==arcade.key.R:
                self.paused=False
                self.stats.open=False
        super().on_key_press(symbol,modifiers)

    def on_draw(self):
        super().on_draw()
        if not (self.ended or self.browser or self.editor or self.stats.open or self.fast_view):
            self.ui_camera.use()
            x=self.width-self.PANEL-282
            if self.hourly.due is not None:
                x-=237
            if x>400 and self.notice_until<=perf_counter():
                arcade.draw_lbwh_rectangle_filled(x,12,270,30,THEME['card_bg'])
                self._label('experiment_keys','F3  Report     F4  Extinction sound '+('on' if self.alert else 'off'),
                            x+135,27,10,THEME['text_secondary'],False,'center')
        if self.ended and not (self.browser or self.editor or self.stats.open):
            self.ui_camera.use()
            width=min(640,self.width-self.PANEL-16)
            x=(self.width-self.PANEL)/2
            y=self.height/2
            fill=arcade.draw_lbwh_rectangle_filled
            fill(x-width/2,y-102,width,204,THEME['panel_bg'])
            fill(x-width/2,y+99,width,3,THEME['accent_coral'])
            elapsed=duration(self.world.history.tick/self.world.history.hz)
            for i,(offset,msg,size,key) in enumerate((
                (65,'POPULATION EXTINCT',18,'accent_coral'),
                (24,'Time survived   '+elapsed,15,'text_primary'),
                (-17,self.report_status,11,'accent_mint'),
                (-64,'Tab  Statistics      R  Restart      F9  Load      F4  Sound '+('on' if self.alert else 'off'),11,'text_secondary'))):
                self._label(('extinct',i),msg,x,y+offset,size,THEME[key],i<2,'center')
