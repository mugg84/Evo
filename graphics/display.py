"""Remembered display mode and window size. Nothing here touches settings or the simulation."""
import json
import os
import sys

from graphics import screen

MODES = ('windowed', 'maximized', 'fullscreen')


def load(path):
    """(mode, windowed size or None, maximized). Anything unreadable gives the defaults."""
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
        mode = data['mode'] if data['mode'] in MODES else 'windowed'
        size = int(data['width']), int(data['height'])
        # Implausible numbers are ignored; place() fits the rest to the screen.
        size = size if all(0 < n <= 20000 for n in size) else None
        return mode, size, mode == 'maximized' or bool(data.get('maximized'))
    except (OSError, ValueError, TypeError, KeyError, ArithmeticError):
        return 'windowed', None, False


def save(path, mode, size, maximized):
    temp = path.with_name(path.name + '.tmp')
    try:
        temp.write_text(json.dumps({'mode': mode, 'width': size[0], 'height': size[1],
                                    'maximized': maximized}), encoding='utf-8')
        os.replace(temp, path)
    except OSError:
        pass  # Remembering the window is a convenience only.


def is_maximized(window):
    if sys.platform == 'win32':
        import ctypes
        from ctypes import wintypes
        return bool(ctypes.windll.user32.IsZoomed(wintypes.HWND(window._hwnd)))
    # Other systems: pyglet cannot be asked, so a window filling the free desktop counts.
    width, height = window.get_size()
    _, _, free_width, free_height = screen.work_area()
    return width >= free_width-16 and height >= free_height-64
