"""Periodic elevation and habitat-weighted placement on a wraparound world."""
import numpy as np

DEFAULTS = {"enabled": 1, "seed": 42, "water_pct": 45, "bias_pct": 90, "movement": 1, "respiration": 1, "temperature": 1}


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


class Landscape:
    def __init__(self, width, height, options):
        self.width, self.height = width, height
        self.key = (options["seed"], options["water_pct"])
        self.bias = options["bias_pct"] / 100
        water = options["water_pct"] / 100
        if not (0 <= self.bias <= 1 and 0 <= water <= 1):
            raise ValueError("Water and habitat percentages must be between 0 and 100.")
        rng = np.random.default_rng([options["seed"], 71])
        scale = min(.5, 1024 / max(width, height))
        rows, cols = max(32, round(height*scale)), max(32, round(width*scale))
        nx, ny = max(3, round(4*width/min(width,height))), max(3, round(4*height/min(width,height)))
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
        if self.bias:
            land = np.clip(.5 + self.elevation*3, 0, 1)
            self._distribution("algae", 1-land)
            self._distribution("fruit", land * np.exp(-.5*(self.elevation-.85)**2))
            self._distribution("fungi", land * np.exp(-8*(self.elevation-.18)**2))

    def sample_elevation(self, x, y):
        """Read the same cells as locomotion, wrapping even negative lookahead positions."""
        rows, cols = self.elevation.shape
        ix = np.floor(x * self.x_scale).astype(np.intp) % cols
        iy = np.floor(y * self.y_scale).astype(np.intp) % rows
        return self.elevation[iy, ix]

    def in_water(self, x, y):
        rows, cols = self.elevation.shape
        return self.elevation[int(y*self.y_scale) % rows, int(x*self.x_scale) % cols] < 0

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
        if u >= self.bias:
            item[0] = self.width * (u-self.bias) / (1-self.bias)
            return
        cdf = self.cdf[item.kind]
        u /= self.bias
        index = int(cdf.searchsorted(u, side="right"))
        start = cdf[index-1] if index else 0.
        fraction = (u-start)/(cdf[index]-start)
        rows, cols = self.elevation.shape
        row, col = divmod(index, cols)
        item[0] = float((col+fraction)*self.width/cols)
        item[1] = (row*self.height+item[1])/rows
