"""Periodic elevation and habitat-weighted placement on a wraparound world."""
import numpy as np

from simulation.diet import KINDS

DEFAULTS = {"enabled": 1, "seed": 42, "water_pct": 45, "feature_size": 250,
            "algae_bias_pct": 90, "fruit_bias_pct": 90, "fungi_bias_pct": 90,
            "fungi_moisture_range": 0, "movement": 1, "respiration": 1, "temperature": 1}
# World units per terrain cell, whatever the world size.
CELL = 2


def noise(rng, rows, cols, ny, nx):
    def axis(length, cells):
        coord = (np.arange(length) + .5) * cells / length
        index = coord.astype(int)
        t = coord - index
        return index, (index + 1) % cells, t*t*(3 - 2*t)

    x, x1, u = axis(cols, nx)
    y, y1, v = axis(rows, ny)
    lattice = rng.standard_normal((ny, nx))
    along_x = lattice[:, x]*(1-u) + lattice[:, x1]*u
    return along_x[y]*(1-v[:, None]) + along_x[y1]*v[:, None]


def water_distance(water, reach):
    """Cells from each cell to the nearest water on the wraparound map, capped at reach.

    Exact Euclidean distance: one sweep along the columns, then along the rows.
    """
    rows, cols = water.shape
    column = np.full(water.shape, reach, np.float32)
    for order in (range(rows), range(rows-1, -1, -1)):
        run = np.full(cols, reach, np.float32)
        for _ in range(2):  # The second lap carries distances across the seam.
            for i in order:
                run += 1
                np.minimum(run, reach, out=run)
                run[water[i]] = 0
                np.minimum(column[i], run, out=column[i])
    column *= column
    best = column.copy()
    for k in range(1, min(int(reach), cols//2)+1):
        if k*k >= best.max():
            break
        for shift in (k, -k):
            np.minimum(best, np.roll(column, shift, 1) + k*k, out=best)
    return np.sqrt(np.minimum(best, reach*reach, out=best), out=best)


class Landscape:
    def __init__(self, width, height, options):
        self.width, self.height = width, height
        feature = options["feature_size"]
        moisture = options["fungi_moisture_range"]
        self.key = (options["seed"], options["water_pct"], feature, width, height)
        self.bias = {kind: options[kind+"_bias_pct"] / 100 for kind in KINDS}
        water = options["water_pct"] / 100
        if not all(0 <= v <= 1 for v in (water, *self.bias.values())):
            raise ValueError("Water and habitat percentages must be between 0 and 100.")
        if not (feature > 0 and moisture >= 0):
            raise ValueError("Terrain feature size must be positive and moisture range nonnegative.")
        rng = np.random.default_rng([options["seed"], 71])
        rows, cols = max(32, round(height/CELL)), max(32, round(width/CELL))
        nx, ny = max(2, round(width/feature)), max(2, round(height/feature))
        nx, ny = min(nx, cols), min(ny, rows)
        field = np.zeros((rows, cols))
        for octave in range(7):
            freq = 2**octave
            field += .57**octave * noise(rng, rows, cols, ny*freq, nx*freq)
            if freq*max(nx, ny) >= max(rows, cols):
                break
        level = np.quantile(field, water)
        if water == 1:
            level = np.nextafter(field.max(), np.inf)
        self.elevation = (field-level) / field.std()
        self.x_scale, self.y_scale = cols/width, rows/height
        self.depth = np.maximum(-self.elevation, 0)
        self.cdf = {}
        if any(self.bias.values()):
            land = np.clip(.5 + self.elevation*3, 0, 1)
            if self.bias["algae"]:
                self._distribution("algae", 1-land)
            if self.bias["fruit"]:
                self._distribution("fruit", land * np.exp(-.5*(self.elevation-.85)**2))
            if self.bias["fungi"]:
                self._distribution("fungi", land * (self._damp(moisture) if moisture else
                                                    np.exp(-8*(self.elevation-.18)**2)))

    def sample_elevation(self, x, y):
        """Read the same cells as locomotion, wrapping even negative lookahead positions."""
        rows, cols = self.elevation.shape
        ix = np.floor(x * self.x_scale).astype(np.intp) % cols
        iy = np.floor(y * self.y_scale).astype(np.intp) % rows
        return self.elevation[iy, ix]

    def in_water(self, x, y):
        rows, cols = self.elevation.shape
        return self.elevation[int(y*self.y_scale) % rows, int(x*self.x_scale) % cols] < 0

    def _damp(self, moisture):
        """Static moisture from the distance to water, used only while generating."""
        cell = self.width / self.elevation.shape[1]
        # Beyond four ranges the preference stays at its small floor value.
        distance = water_distance(self.elevation < 0, round(4*moisture/cell) or 1)
        return np.exp(-distance * (cell/moisture))

    def _distribution(self, kind, weights):
        if weights.sum() < 1e-10:
            return
        cumulative = np.cumsum(weights)
        self.cdf[kind] = cumulative / cumulative[-1]

    def place(self, item):
        # Reuse the two uniform coordinates. The residual within a selected
        # probability interval is uniform and gives the sub-cell x coordinate.
        if item.kind not in self.cdf:
            return
        u = item[0] / self.width
        bias = self.bias[item.kind]
        if u >= bias:
            item[0] = self.width * (u-bias) / (1-bias)
            return
        cdf = self.cdf[item.kind]
        u /= bias
        index = int(cdf.searchsorted(u, side="right"))
        start = cdf[index-1] if index else 0.
        fraction = (u-start)/(cdf[index]-start)
        rows, cols = self.elevation.shape
        row, col = divmod(index, cols)
        item[0] = float((col+fraction)*self.width/cols)
        item[1] = (row*self.height+item[1])/rows
