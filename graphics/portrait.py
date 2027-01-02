"""An enlarged still of one creature, built from the same artwork the world view draws.

Layer order, colours, body proportions and trait quantisation follow the renderer; only the
resolution is higher. The creature faces right, in the first animation frame.
"""
import base64
import io
import math

from PIL import Image, ImageChops, ImageDraw

from graphics import visuals
from graphics.renderer import EvolutionWindow, TINTS

DETAIL = 6              # Artwork resolution, as a multiple of the 96 x 48 world textures.
WIDTH, HEIGHT = 760, 340
MAGNIFY = 14.           # Picture pixels per world unit, unless the creature would not fit.
BACKGROUND = (10, 21, 31, 255)


def _tint(image, colour):
    return ImageChops.multiply(image, Image.new('RGBA', image.size, colour))


def _layers(world, o):
    """The creature in body texture space (96 x 48 times DETAIL), before size and aspect."""
    genes = o.body.genes if o.body else None
    appendages = bool(world.genetics and world.genetics.appendages)
    limbs = {}
    if genes and appendages:
        tail, fins = visuals.limb_levels(genes.tail, genes.fins)
        limbs = dict(tail=tail/6, fins=fins/6)
    size = 96*DETAIL, 48*DETAIL
    body = visuals.generate_organism_frames('herbivore', frame_count=1, width=size[0], height=size[1], **limbs)[0]

    swimming, breathing = bool(world.mobility), bool(world.respiration)
    total = swimming+breathing
    score = (o.swim*swimming+o.aquatic*breathing)/total if total else .5
    capacity = o.body.capacity if o.body else world.max_energy
    energy = max(0., min(1., o.energy/capacity))
    body_colour, core_colour = TINTS[round(score*100)][round(energy*32)]
    picture = _tint(body, body_colour)

    if world.web:
        hunter = world.web.records[o.uid]
        picture.alpha_composite(visuals.armour_image(round(hunter.armour*10), DETAIL))
        picture.alpha_composite(visuals.mouth_image(*visuals.mouth_levels(hunter.attack, hunter.meat), DETAIL))
    if world.sensory_range > 0 and world.base_angle > 0:
        levels = visuals.sensor_levels(genes.senses if genes else 1., world.base_angle*(genes.vision if genes else 1.))
        picture.alpha_composite(visuals.sensor_image(*levels, DETAIL))

    # The energy core sits forward of the centre. Both scale with the body, so texture space is enough.
    ratio = EvolutionWindow.NUCLEUS_SPRITE_SCALE/EvolutionWindow.ORGANISM_SPRITE_SCALE
    diameter = round(32*ratio*(.76+.34*energy)*DETAIL)
    core = _tint(visuals.generate_nucleus_image().resize((diameter, diameter), Image.Resampling.BICUBIC), core_colour)
    offset = EvolutionWindow.NUCLEUS_FORWARD_OFFSET/EvolutionWindow.ORGANISM_SPRITE_SCALE*DETAIL
    picture.alpha_composite(core, (round(size[0]/2+offset-diameter/2), round(size[1]/2-diameter/2)))
    return picture


def portrait(world, o):
    """(PNG data URI, picture pixels per world unit)."""
    genes = o.body.genes if o.body else None
    scale = genes.size if genes else 1.
    stretch = math.sqrt(genes.aspect) if genes else 1.
    unit = EvolutionWindow.ORGANISM_SPRITE_SCALE*scale
    wide, high = 96*unit*stretch, 48*unit/stretch     # World units.
    magnify = min(MAGNIFY, WIDTH*.98/wide, HEIGHT*.94/high)
    creature = _layers(world, o).resize((max(1, round(wide*magnify)), max(1, round(high*magnify))),
                                        Image.Resampling.LANCZOS)
    canvas = Image.new('RGBA', (WIDTH, HEIGHT), BACKGROUND)
    canvas.alpha_composite(creature, ((WIDTH-creature.width)//2, (HEIGHT-creature.height)//2))
    draw = ImageDraw.Draw(canvas)
    bar = round(10*magnify)
    draw.line((16, HEIGHT-16, 16+bar, HEIGHT-16), fill=(184, 202, 218, 255), width=2)
    for x in (16, 16+bar):
        draw.line((x, HEIGHT-21, x, HEIGHT-11), fill=(184, 202, 218, 255), width=2)
    out = io.BytesIO()
    canvas.convert('RGB').save(out, 'PNG', optimize=True)
    return 'data:image/png;base64,'+base64.b64encode(out.getvalue()).decode(), magnify
