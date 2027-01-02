"""Keyboard and mouse selection of saved worlds."""
import arcade
from datetime import datetime
from graphics.settings import hit
from graphics.visuals import THEME
from simulation import checkpoint


class SaveBrowser:
    def __init__(self, win):
        self.win = win
        self.times = {}
        for folder in win.save_directories():
            for file in folder.glob("*.evo"):
                try:
                    if file.is_file():
                        self.times[file] = file.stat().st_mtime_ns
                except OSError:
                    continue
        self.files = sorted(self.times,key=lambda p:(self.times[p],p.name),reverse=True)
        self.index = 0
        self.error = ""
        self.layout()

    def layout(self):
        win = self.win
        self.count = max(1, (win.height - 180) // 44)
        self.width = min(win.width - 32, 1060)
        self.left = (win.width - self.width) / 2

    def choose(self, delta):
        self.index = max(0, min(len(self.files)-1, self.index + delta))
        self.error = ""

    def rows(self):
        start = self.index // self.count * self.count
        for i in range(start, min(start+self.count, len(self.files))):
            yield i, (self.left, self.win.height-130-44*(i-start), self.width, 40)

    def click(self, x, y):
        for i, rect in self.rows():
            if hit(rect, x, y):
                self.index = i
                self.win.load_selected()
                return

    def key(self, symbol):
        if symbol in (arcade.key.ESCAPE, arcade.key.F9):
            self.win.browser = None
        elif symbol in (arcade.key.ENTER, arcade.key.NUM_ENTER):
            self.win.load_selected()
        elif symbol in (getattr(arcade.key,"PAGEUP",None), getattr(arcade.key,"PAGEDOWN",None)):
            self.choose(self.count if symbol == arcade.key.PAGEDOWN else -self.count)
        elif symbol in (arcade.key.UP, arcade.key.DOWN):
            self.choose(1 if symbol == arcade.key.DOWN else -1)

    def draw(self):
        label = self.win._label
        h = self.win.height
        label("save_title", "LOAD SIMULATION     /     NEWEST FIRST", self.left, h-32, 16, THEME["text_primary"], True)
        label("save_tip", "Click to load paused   /   Arrows to select   /   Enter to load   /   Esc to return",
              self.left, h-64, 10, THEME["text_secondary"])
        for i, rect in self.rows():
            selected = i == self.index
            arcade.draw_lbwh_rectangle_filled(*rect, THEME["card_border" if selected else "card_bg"])
            path = self.files[i]
            stamp = datetime.fromtimestamp(self.times[path]/1e9).strftime('%Y-%m-%d   %H:%M:%S')
            label(("date",i%self.count),stamp,self.left+14,rect[1]+20,10,THEME["text_secondary"])
            limit = max(10,int((self.width-210)/9))
            title = path.stem if path.parent == checkpoint.DIRECTORY else f'{path.parent.parent.name}  /  {path.stem}'
            title = title if len(title)<=limit else title[:limit-1]+'…'
            label(("file", i % self.count), title, self.left+192, rect[1]+20,
                  11, THEME["accent_mint" if selected else "text_primary"])
        footer = (f"{self.index+1} / {len(self.files)}" if self.files
                  else "No saves yet. Press F5 during a run to save.")
        label("save_footer", self.error or footer, self.left, 34, 11, THEME["accent_mint"])


class SaveName:
    def __init__(self, win):
        self.win = win
        self.value = self.error = ''

    def click(self, x, y):
        pass

    def choose(self, delta):
        pass

    def text(self, value):
        self.value = (self.value+''.join(c for c in value if c.isprintable()))[:68]
        self.error = ''

    def key(self, symbol):
        if symbol == arcade.key.ESCAPE:
            self.win.browser = None
        elif symbol == arcade.key.BACKSPACE:
            self.value = self.value[:-1]
            self.error = ''
        elif symbol in (arcade.key.ENTER,arcade.key.NUM_ENTER):
            w = self.win
            try:
                path = w.save_world(title=self.value)
            except (OSError,ValueError,TypeError) as exc:
                self.error = str(exc)[:75]
                return
            w.browser = None
            w.notify('Saved   /   '+path.name)

    def draw(self):
        w = self.win
        width = min(w.width-40,860)
        x,y = (w.width-width)/2,w.height/2
        fill = arcade.draw_lbwh_rectangle_filled
        fill(x,y-108,width,216,THEME['card_bg'])
        fill(x+22,y-20,width-44,48,THEME['panel_bg'])
        label = w._label
        label('save_as','NAME THIS SAVE',x+22,y+70,16,THEME['text_primary'],True)
        label('save_input',self.value+'|',x+34,y+4,13,THEME['accent_mint'])
        label('save_info','Enter to save    /    Esc to cancel    /    Repeated names get a number',
              x+22,y-48,10,THEME['text_secondary'])
        label('save_error',self.error,x+22,y-79,10,THEME['accent_coral'])


class Hourly:
    """One real-time schedule per run. Missed intervals never create duplicate copies."""
    def __init__(self):
        self.due = None
        self.retry = 0.
        self.failed = False
        self.count = 0

    def toggle(self, now):
        self.due = now+3600 if self.due is None else None
        self.retry = 0.
        self.failed = False
        self.count = 0

    def label(self, now):
        if self.failed:
            return 'Autosave failed   /   Retrying'
        seconds = max(0,int(self.due-now+.999))
        return f'Auto  {self.count} saved    /    Next {seconds//60:02}:{seconds%60:02}'

    def poll(self, win, now):
        if self.due is None or now<self.due or now<self.retry:
            return
        try:
            path = win.save_world(automatic=True)
        except (OSError,TypeError,ValueError,OverflowError,MemoryError) as exc:
            self.failed = True
            self.retry = now+60
            win.notify('Autosave failed. Retrying in 1 minute. '+str(exc)[:45])
            return
        self.failed = False
        self.count += 1
        self.due += (1+int((now-self.due)//3600))*3600
        win.notify('Saved   /   '+path.name)
