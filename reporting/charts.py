"""Small static SVG charts. No scripts, no external resources.

Series are [(label, colour, [(time in seconds, value)])]. Markers are [(time, number)] and
draw a numbered dashed line: the numbers refer to the report's list of settings changes.
"""
import html
import math

WIDTH = 760
LEFT, RIGHT, TOP, BOTTOM = 52, 12, 18, 24


def esc(value):
    return html.escape(str(value), quote=True)


def clock(seconds):
    s = int(seconds)
    return f'{s//3600}:{s//60%60:02}:{s%60:02}' if s >= 3600 else f'{s//60}:{s%60:02}'


def short(value):
    """Axis and value text without needless decimals."""
    if value is None:
        return '–'
    if abs(value) >= 10000:
        return f'{value/1000:,.0f}k'
    if abs(value) >= 100 or value == int(value):
        return f'{value:,.0f}'
    return f'{value:.3g}'


def nice_ceiling(value):
    if value <= 0:
        return 1
    step = 10**math.floor(math.log10(value))
    return next(m*step for m in (1, 2, 2.5, 5, 10) if m*step >= value)


def scale(low, high, whole=False):
    """(bottom, top) covering low..high in four equal, round steps."""
    step = nice_ceiling((high-low)/4)
    while True:
        if whole:
            step = max(1, math.ceil(step))
        bottom = math.floor(low/step)*step
        if bottom+4*step >= high-1e-9:
            return bottom, bottom+4*step
        step = nice_ceiling(step*1.01)


def thin(points, limit=380):
    """Fewer points, keeping the lowest and highest of each stretch."""
    if len(points) <= limit:
        return points
    size = math.ceil(len(points)/(limit//2))
    result = [points[0]]
    for i in range(0, len(points), size):
        block = points[i:i+size]
        pick = {min(block, key=lambda p: p[1]), max(block, key=lambda p: p[1])}
        result += sorted(pick)
    result.append(points[-1])
    return sorted(set(result))


def empty(message):
    return f'<p class="nodata">{esc(message)}</p>'


def legend(items):
    return '<div class="legend">'+''.join(
        f'<span><i style="background:{colour}"></i>{esc(label)}</span>' for label, colour in items)+'</div>'


class Frame:
    def __init__(self, start, end, low, high, height, width=WIDTH):
        self.start, self.end, self.low, self.high = start, max(end, start+1e-9), low, high
        self.width, self.height = width, height

    def x(self, t):
        return LEFT+(self.width-LEFT-RIGHT)*(t-self.start)/(self.end-self.start)

    def y(self, v):
        return self.height-BOTTOM-(self.height-TOP-BOTTOM)*(v-self.low)/(self.high-self.low)

    def axes(self, unit, ticks=4):
        out = []
        for k in range(ticks+1):
            value = self.low+(self.high-self.low)*k/ticks
            y = self.y(value)
            out.append(f'<line class="grid" x1="{LEFT}" x2="{self.width-RIGHT}" y1="{y:.1f}" y2="{y:.1f}"/>'
                       f'<text class="axis" x="{LEFT-6}" y="{y+3.5:.1f}" text-anchor="end">{esc(short(value)+unit)}</text>')
        count = 4 if self.width > 400 else 2
        for k in range(count+1):
            t = self.start+(self.end-self.start)*k/count
            anchor = 'start' if not k else 'end' if k == count else 'middle'
            out.append(f'<text class="axis" x="{self.x(t):.1f}" y="{self.height-7}" text-anchor="{anchor}">{clock(t)}</text>')
        return ''.join(out)

    def markers(self, markers):
        out, last, row = [], -100, 0
        for t, number in markers:
            if not self.start <= t <= self.end:
                continue
            x = self.x(t)
            row = (row+1) % 2 if x-last < 14 else 0
            last = x
            out.append(f'<line class="marker" x1="{x:.1f}" x2="{x:.1f}" y1="{TOP}" y2="{self.height-BOTTOM}"/>'
                       f'<text class="markertext" x="{x:.1f}" y="{TOP-5+row*11}" text-anchor="middle">{number}</text>')
        return ''.join(out)

    def svg(self, body, title):
        return (f'<svg viewBox="0 0 {self.width} {self.height}" role="img" aria-label="{esc(title)}">'
                f'<title>{esc(title)}</title>{body}</svg>')


def figure(title, body, items=(), note=''):
    return (f'<figure><figcaption>{esc(title)}</figcaption>{legend(items) if items else ""}{body}'
            f'{f"<p class=note>{esc(note)}</p>" if note else ""}</figure>')


def lines(title, series, markers=(), unit='', zero=True, floor_span=None, note='', height=220, width=WIDTH,
          high=None):
    """zero starts the axis at 0; otherwise it fits the data with at least floor_span of room."""
    series = [(label, colour, [(t, v) for t, v in points if v is not None]) for label, colour, points in series]
    values = [v for _, _, points in series for _, v in points]
    times = [t for _, _, points in series for t, _ in points]
    if not values or max(times) <= min(times):
        return figure(title, empty('Not enough history to draw yet.'))
    if zero:
        low, top = (0, high) if high else scale(0, max(values), all(v == int(v) for v in values))
    else:
        low, top = min(values), max(values)
        pad = max((floor_span or 0)-(top-low), (top-low)*.2, 1e-6)/2
        low, top = low-pad, top+pad
        low, top = scale(low, top)
    frame = Frame(min(times), max(times), low, top, height, width)
    body = [frame.axes(unit), frame.markers(markers)]
    for _, colour, points in series:
        path = ' '.join(f'{frame.x(t):.1f},{frame.y(v):.1f}' for t, v in thin(points))
        if len(points) > 1:
            body.append(f'<polyline fill="none" stroke="{colour}" stroke-width="2" stroke-linejoin="round" points="{path}"/>')
        if points:
            t, v = points[-1]
            body.append(f'<circle cx="{frame.x(t):.1f}" cy="{frame.y(v):.1f}" r="3.5" fill="{colour}"/>')
    items = [(label, colour) for label, colour, points in series if points]
    return figure(title, frame.svg(''.join(body), title), items if len(series) > 1 else (), note)


def areas(title, labels, colours, rows, markers=(), share=False, unit='', note='', height=220):
    """Stacked areas. rows are (time, [value per label])."""
    if share:
        rows = [(t, [v/sum(values)*100 for v in values]) for t, values in rows if sum(values) > 0]
        unit = '%'
    if len(rows) < 2:
        return figure(title, empty('Not enough history to draw yet.'))
    top = 100 if share else scale(0, max(sum(values) for _, values in rows), True)[1]
    frame = Frame(rows[0][0], rows[-1][0], 0, top, height)
    body = [frame.axes(unit)]
    base = [0]*len(rows)
    for i, colour in enumerate(colours):
        upper = [b+values[i] for b, (_, values) in zip(base, rows)]
        points = ([f'{frame.x(t):.1f},{frame.y(v):.1f}' for (t, _), v in zip(rows, upper)]
                  + [f'{frame.x(t):.1f},{frame.y(v):.1f}' for (t, _), v in zip(reversed(rows), reversed(base))])
        body.append(f'<polygon class="area" fill="{colour}" points="{" ".join(points)}"/>')
        base = upper
    body.append(frame.markers(markers))
    return figure(title, frame.svg(''.join(body), title), list(zip(labels, colours)), note)


def bars(title, labels, colours, rows, markers=(), unit='', note='', height=220):
    """Stacked columns over time. rows are (start, end, [value per label])."""
    if not rows or not any(sum(values) for _, _, values in rows):
        return figure(title, empty('Nothing recorded.'))
    top = scale(0, max(sum(values) for _, _, values in rows))[1]
    frame = Frame(rows[0][0], rows[-1][1], 0, top, height)
    body = [frame.axes(unit)]
    for start, end, values in rows:
        left, right = frame.x(start), frame.x(end)
        gap = min(2, (right-left)*.2)
        base = 0
        for value, colour in zip(values, colours):
            if value > 0:
                y = frame.y(base+value)
                body.append(f'<rect fill="{colour}" x="{left+gap/2:.1f}" y="{y:.1f}" width="{max(.5, right-left-gap):.1f}" '
                            f'height="{frame.y(base)-y:.1f}"/>')
                base += value
    body.append(frame.markers(markers))
    return figure(title, frame.svg(''.join(body), title), list(zip(labels, colours)), note)
