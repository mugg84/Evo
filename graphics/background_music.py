from pathlib import Path

class BackgroundMusic:
    def __init__(self):
        self.volume = .3
        self.player = None
        self.error = None
        try:
            import pyglet
            self.source = pyglet.media.load(str(Path(__file__).with_name('background.ogg')), streaming=False)
            self.player = pyglet.media.Player()
            self.player.loop = True
            self.player.volume = self.volume
            self.player.queue(self.source)
            self.player.play()
        except Exception as exc:
            self.error = str(exc)
            self.player = None
            print('Music unavailable:', exc)

    def control(self, action):
        if self.player is None:
            return 'Music unavailable'
        try:
            if action == 0:
                if self.player.playing:
                    self.player.pause()
                else:
                    self.player.play()
            else:
                self.volume = max(0., min(1., round(self.volume + action * .1, 2)))
                self.player.volume = self.volume
            return f'Music {"on" if self.player.playing else "off"} / {self.volume:.0%}'
        except Exception as exc:
            return f'Music error: {exc}'
