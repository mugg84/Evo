"""Flat shapes collected and drawn with one call, in the order they were added.

The triangles match arcade's own draw functions, which issue one GPU call per shape.
Lines must be horizontal or vertical.
"""
from array import array

import numpy as np
from arcade import get_window


def _rgba(color):
    return bytes(color) if len(color) == 4 else bytes((*color, 255))


def _rim(segments, radius):
    angle = np.arange(segments+1)*(2*np.pi/segments)
    return np.column_stack((np.sin(angle), np.cos(angle))).astype('f4')*np.float32(radius)


class Shapes:
    def __init__(self):
        self._xy = array('f')
        self._rgba = bytearray()
        self._buffers = None

    def rect(self, x, y, width, height, color):
        right, top = x+width, y+height
        self._xy.extend((x, y, right, y, right, top, x, y, right, top, x, top))
        self._rgba += _rgba(color)*6

    def outline(self, x, y, width, height, color, border=1):
        half = border/2
        self.rect(x-half, y+height-half, width+border, border, color)
        self.rect(x-half, y-half, width+border, border, color)
        self.rect(x-half, y+half, border, height-border, color)
        self.rect(x+width-half, y+half, border, height-border, color)

    def line(self, x0, y0, x1, y1, color, width=1):
        half = width/2
        if y0 == y1:
            self.rect(min(x0, x1), y0-half, abs(x1-x0), width, color)
        else:
            self.rect(x0-half, min(y0, y1), width, abs(y1-y0), color)

    def _add(self, points, colors):
        self._xy.frombytes(np.ascontiguousarray(points, 'f4').tobytes())
        self._rgba += colors

    def discs(self, centres, layers):
        """Filled circles. layers is ((radius, color), ...), drawn bottom first at each centre."""
        shape, colors = [], b''
        for radius, color in layers:
            # Arcade uses six sides for circles this small.
            rim = _rim(6, radius)
            fan = np.zeros((6, 3, 2), 'f4')
            fan[:, 1], fan[:, 2] = rim[1:], rim[:-1]
            shape.append(fan.reshape(-1, 2))
            colors += _rgba(color)*18
        self._stamp(centres, np.concatenate(shape), colors)

    def rings(self, centres, radius, color, border, segments):
        outer, inner = _rim(segments, radius), _rim(segments, radius-border)
        a, b, c, d = outer[:-1], inner[:-1], outer[1:], inner[1:]
        shape = np.stack((b, a, c, b, c, d), axis=1).reshape(-1, 2)
        self._stamp(centres, shape, _rgba(color)*len(shape))

    def _stamp(self, centres, shape, colors):
        """One copy of a triangle list around every centre."""
        if len(centres):
            centres = np.asarray(centres, 'f4')
            self._add(centres[:, None, :] + shape[None, :, :], colors*len(centres))

    def draw(self):
        """Draw what was collected with the active camera, then start again."""
        if not self._xy:
            return
        ctx = get_window().ctx
        if self._buffers is None:
            points = ctx.buffer(reserve=8)
            colors = ctx.buffer(reserve=4)
            from arcade.gl import BufferDescription
            geometry = ctx.geometry([BufferDescription(points, '2f', ['in_vert']),
                                     BufferDescription(colors, '4f1', ['in_color'])])
            self._buffers = points, colors, geometry
        points, colors, geometry = self._buffers
        count = len(self._xy)//2
        points.orphan(count*8)
        points.write(self._xy)
        colors.orphan(count*4)
        colors.write(self._rgba)
        ctx.enable(ctx.BLEND)
        geometry.render(ctx.line_vertex_shader, mode=ctx.TRIANGLES, vertices=count)
        ctx.disable(ctx.BLEND)
        del self._xy[:]
        self._rgba.clear()
