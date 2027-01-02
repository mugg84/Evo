"""One global solar clock, driven solely by fixed simulation ticks."""
import math

DEFAULTS = dict(day_night=0, day_seconds=600, night_vision_pct=55.,
                land_swing=4., water_swing=1.5, seasons=0, season_days=10,
                daylight_swing=3., annual_land=8., annual_water=3., seasonal_food_pct=30.)


class Daylight:
    def __init__(self, settings, hz, start):
        cfg = {**DEFAULTS, **(settings or {})}
        seconds = cfg['day_seconds']
        if (type(seconds) is not int or not 1 <= seconds <= 1000000
                or not 1 <= cfg['night_vision_pct'] <= 100
                or not all(0 <= cfg[key] <= 30 for key in ('land_swing','water_swing'))):
            raise ValueError('Check day length, night vision and temperature amplitudes.')
        self.start = start
        self.period = seconds*hz
        self.floor = cfg['night_vision_pct']/100.
        self.land = cfg['land_swing']
        self.water = cfg['water_swing']
        self.season_start = None
        self.rise, self.set_hour = 6.,18.
        self.update(start)

    def enable_seasons(self, settings, tick):
        cfg = {**DEFAULTS, **settings}
        days = cfg['season_days']
        if (type(days) is not int or not 1<=days<=10000
                or not 0<=cfg['daylight_swing']<=4
                or not 0<=cfg['seasonal_food_pct']<=100
                or not all(0<=cfg[k]<=30 for k in ('annual_land','annual_water'))):
            raise ValueError('Check season length, seasonal light, food and temperature settings.')
        self.season_start = self.ramp_start = tick
        self.days = days
        self.swing = cfg['daylight_swing']
        self.annual_land = cfg['annual_land']
        self.annual_water = cfg['annual_water']
        self.food_swing = cfg['seasonal_food_pct']/100
        self.update(tick)

    def annual_cycle(self,tick):
        elapsed = tick-self.season_start
        span = self.period*self.days
        year,within = divmod(elapsed,4*span)
        season,part = divmod(within,span)
        self.year = year+1
        self.season = ('Spring','Summer','Autumn','Winter')[season]
        self.season_day = 1+part//self.period
        # Ramp in from the pre-existing ecosystem on the first day.
        f = min(1.,(tick-self.ramp_start)/self.period)
        ramp = f*f*(3.-2.*f)
        angle = math.tau*(within/(4*span)-.125)
        warmth = ramp*math.sin(angle)
        bloom = ramp*math.cos(angle)
        length = 12.+self.swing*warmth
        self.rise,self.set_hour = 12.-length/2,12.+length/2
        # Expected production relative to each food's configured baseline.
        self.food_factors = (1.+self.food_swing*bloom,1.+self.food_swing*warmth,
                             1.-self.food_swing*bloom)
        self.land_delta += warmth*self.annual_land
        self.water_delta += warmth*self.annual_water

    def keep_phase(self, old, tick):
        """Take over a running clock whose day or season length differs.

        The anchors move so that the day count, time of day, year, place within
        the season and first-day ramp at this tick stay as they were. Rounding is
        upwards, by less than one tick, so the clock never steps back.
        """
        def moved(anchor, new, before):
            return tick - -(-(tick-anchor)*new//before)
        self.start = moved(old.start, self.period, old.period)
        if old.season_start is not None:
            self.season_start = moved(old.season_start, self.period*self.days, old.period*old.days)
            self.ramp_start = moved(old.ramp_start, self.period, old.period)
        self.update(tick)

    def update(self, tick):
        # Start at 09:00, with full visibility and no temperature offset.
        elapsed = tick-self.start
        phase = (elapsed % self.period)/self.period
        self.day = 1+(elapsed*24 + 9*self.period)//(24*self.period)
        self.minutes = (540 + elapsed*1440//self.period)%1440
        sun = math.sin(math.tau*(phase+.125))
        t = min(1.,max(0.,.5+sun))
        self.light = t*t*(3.-2.*t)
        self.visibility = self.floor+(1.-self.floor)*self.light
        # Thermal maximum at 15:00, minimum at 03:00.
        wave = math.sin(math.tau*phase)
        self.land_delta = self.land*wave
        self.water_delta = self.water*wave
        if self.season_start is not None:
            self.annual_cycle(tick)
            hour = (9.+24*phase)%24
            # A four-hour twilight centred on each seasonal sunrise/sunset.
            distance = min(hour-self.rise,self.set_hour-hour)
            t = min(1.,max(0.,.5+math.sin(math.pi*max(-2.,min(2.,distance))/12)))
            self.light = t*t*(3.-2.*t)
            self.visibility = self.floor+(1.-self.floor)*self.light

    @property
    def label(self):
        m = self.minutes
        hour = m/60
        stage = ('Dawn' if self.rise-2<=hour<self.rise+2 else
                 'Day' if self.rise+2<=hour<self.set_hour-2 else
                 'Dusk' if self.set_hour-2<=hour<self.set_hour+2 else 'Night')
        return f'Day {self.day}    {m//60:02}:{m%60:02}    {stage}'
