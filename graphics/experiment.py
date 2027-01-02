"""Experiment lifecycle around the existing Arcade window and music controls."""
from pathlib import Path
import sys
from time import perf_counter
import traceback
import arcade
from graphics.renderer import EvolutionWindow, MODIFIERS, ARROWS, phenotype_colour
from graphics.field_report import duration, sheet
from graphics.report_analysis import ReportAnalysis
from graphics.visuals import THEME
from simulation import settings_log, species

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
        self.analysis=ReportAnalysis()
        self._recording=None  # (survey, CSV path, world, its first tick) seen on the last frame.

    def _place_controls(self):
        super()._place_controls()
        panel=self.width-self.PANEL
        self.report_button=(panel+18,46,94,28)
        self.sound_button=(panel+118,46,94,28)

    def footer_buttons(self):
        on=self.alert
        return [('report',self.report_button,'Report   F3',THEME['button_bg'],THEME['text_primary']),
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

    def _watch_recording(self):
        """Summarise a recording that ended: stopped, restarted, loaded over or failed."""
        w=self.world
        survey=w.survey
        first=w.history.tick
        if self._recording:
            old,path,world,began=self._recording
            if survey is old and survey.path==path:
                return
            # A replaced world that never ran (the one behind the start-up Settings) is not a report.
            if path and (survey is old or world.history.tick!=began):
                self.analysis.request(path,quiet=True)
        self._recording=survey,survey.path,w,first

    def _collect_analysis(self):
        for result in self.analysis.poll():
            if result.error:
                error=result.error if len(result.error)<=48 else result.error[:12]+' ... '+result.error[-31:]
                message='Summary failed, CSV kept - '+error
            else:
                message=f'CSV and summary saved: reports/{result.source.stem} (.csv, .md)'
                if result.summary.stem!=result.source.stem:
                    message=f'CSV and summary saved: reports/{result.summary.name}'
            message+=result.note
            if self.ended and result.source==self.world.survey.last_csv:
                self.report_status=message
            elif self.paused:
                message+='   /   Space resumes'
            self.notify(message)
            if result.error:
                self.notice_until+=6

    def close(self):
        # The simulation is over here, so waiting for the summaries costs nothing.
        analysis,self.analysis=getattr(self,'analysis',None),None
        if analysis:
            path=self.world.survey.path
            seen=self._recording
            if path and not (seen and seen[1]==path and self.world.history.tick==seen[3]):
                analysis.request(path,quiet=True)
            analysis.flush()
        super().close()

    def report(self):
        if self.ended:
            if 'failed' in self.report_status.lower():
                self.world.survey.error=''
                self.report_status=self._report(True)
            self.notify(self.report_status)
        else:
            self.paused=True
            self._refresh_title()
            self.notify(self._report(False)+'   /   Space resumes')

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
        note=''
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
            message='CSV and PNG saved in reports'
        except Exception as exc:
            traceback.print_exc()
            message=('CSV saved. PNG failed' if source else 'Report failed')+' - '+str(exc)[:38]
            note='   (PNG failed)'
        if source and self.analysis:
            self.analysis.request(source,note)
        return message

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
        if self.analysis:
            self._watch_recording()
            self._collect_analysis()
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
            settings_log.record(world,before,settings_log.flatten(self.run_config))

    def _handle_key(self,symbol,modifiers):
        held=modifiers & MODIFIERS
        # Music, help and the open guide behave the same in every state.
        passthrough=symbol in (arcade.key.F1,arcade.key.F2,arcade.key.F10,arcade.key.F11,arcade.key.F12) or self.help_open
        if not passthrough and not self.editor and not self.browser:
            if symbol in (arcade.key.F3,arcade.key.F4):
                if not held:
                    self.report() if symbol==arcade.key.F3 else self.toggle_sound()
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
            elapsed=duration(self.world.history.tick/self.world.history.hz)
            for i,(offset,msg,size,key) in enumerate((
                (65,'POPULATION EXTINCT',18,'accent_coral'),
                (24,'Time survived   '+elapsed,15,'text_primary'),
                (-17,self.report_status,11,'accent_mint'),
                (-64,'Tab  Statistics      R  Restart      F9  Load      F1  Controls',11,'text_secondary'))):
                self._label(('extinct',i),msg,x,y+offset,size,THEME[key],i<2,'center')
