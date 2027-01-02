"""Window size and position inside the desktop area that the taskbar leaves free."""
import sys

import arcade

PREFERRED_MIN = (1200, 720)  # Layout reference size. Smaller screens get what fits.


def work_area():
    """(left, top, width, height) of the free desktop, in screen pixels."""
    if sys.platform == 'win32':
        import ctypes
        from ctypes import wintypes
        rect = wintypes.RECT()
        if ctypes.windll.user32.SystemParametersInfoW(0x0030, 0, ctypes.byref(rect), 0):  # SPI_GETWORKAREA
            return rect.left, rect.top, rect.right-rect.left, rect.bottom-rect.top
    width, height = arcade.get_display_size()
    return 0, 0, width, height-48


def units_per_pixel():
    """The scale for place(). pyglet's window units are physical pixels on Windows."""
    if sys.platform == 'win32':
        return 1.
    import pyglet
    return pyglet.display.get_display().get_default_screen().get_scale()


def frame_margins():
    """(left, top, right, bottom) that the title bar and borders add around the drawing area."""
    if sys.platform == 'win32':
        import ctypes
        from ctypes import wintypes
        rect = wintypes.RECT()
        # WS_OVERLAPPEDWINDOW, at the system's display scaling.
        user32 = ctypes.windll.user32
        if user32.AdjustWindowRectExForDpi(ctypes.byref(rect), 0x00CF0000, False, 0, user32.GetDpiForSystem()):
            return -rect.left, -rect.top, rect.right, rect.bottom
    return 8, 40, 8, 8


def place(want_width, want_height, area, margins, scale=1.):
    """Fit a wanted drawing size into the free area and centre the framed window.

    area and margins are in screen pixels; scale converts window units to pixels.
    Returns (width, height) in window units and the drawing area's (x, y) in pixels.
    """
    left, top, width, height = area
    frame_left, frame_top, frame_right, frame_bottom = margins
    w = min(max(PREFERRED_MIN[0], want_width), int((width-frame_left-frame_right)/scale))
    h = min(max(PREFERRED_MIN[1], want_height), int((height-frame_top-frame_bottom)/scale))
    x = left + frame_left + max(0, (width-frame_left-frame_right-round(w*scale))//2)
    y = top + frame_top + max(0, (height-frame_top-frame_bottom-round(h*scale))//2)
    return (w, h), (x, y)
