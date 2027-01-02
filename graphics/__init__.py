"""Display code. Runs before any graphics module imports arcade."""
import os

import pyglet

# pyglet's error check after every OpenGL call costs more than half of each frame.
# Set EVOLUTION_GL_DEBUG=1 to turn it on again when chasing a drawing fault.
pyglet.options['debug_gl'] = os.getenv('EVOLUTION_GL_DEBUG') == '1'
