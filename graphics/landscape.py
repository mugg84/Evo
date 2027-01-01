"""Shade the simulation's height field once, with north at the top."""
import numpy as np
from PIL import Image


def terrain_image(terrain):
    z = terrain.elevation
    stops = [-3, -1.4, -.45, -.12, -.001, 0, .07, .20, .65, 1.15, 1.6, 2.1, 2.8]
    palette = [(5,15,36),(7,31,57),(10,58,79),(16,81,96),(43,109,114),
               (139,125,88),(101,97,64),(53,81,59),(32,66,52),(47,70,50),
               (79,79,63),(93,90,85),(160,169,169)]
    rgb = np.stack([np.interp(z, stops, channel) for channel in zip(*palette)], axis=2)
    dx = np.roll(z,-1,1) - np.roll(z,1,1)
    dy = np.roll(z,-1,0) - np.roll(z,1,0)
    light = np.tanh(3*(dx-dy))
    shade = 1 + light*np.where(z < 0, .09, .34)
    shade += np.random.default_rng(19).normal(0, .022, z.shape)
    pixels = np.clip(rgb*shade[:,:,None]*.77,0,255).astype(np.uint8)
    image = Image.fromarray(pixels[::-1])
    factor = 2 if max(image.size) <= 1024 else 1  # Keep large maps within texture memory.
    return image.resize((factor*image.width, factor*image.height), Image.Resampling.BICUBIC).convert("RGBA")


TEMPERATURES = (-10, 0, 10, 20, 30, 40)
HEAT_COLORS = ((62, 55, 125), (36, 77, 148), (26, 125, 156),
               (36, 119, 91), (177, 111, 38), (173, 48, 38))


def heat_image(climate, terrain):
    rgb = np.stack([np.interp(climate.temperature, TEMPERATURES, channel)
                    for channel in zip(*HEAT_COLORS)], axis=2)
    water = terrain.elevation < 0
    shore = (water != np.roll(water, 1, 0)) | (water != np.roll(water, 1, 1))
    rgb[shore] = (165, 193, 192)
    return Image.fromarray(rgb[::-1].astype(np.uint8)).convert("RGBA")


def shelter_image(terrain, shelter):
    image = terrain_image(terrain)
    level = shelter.strength
    y,x = np.indices(level.shape)
    # Speckled leaf clusters, lighter rock facets and striped kelp.
    kind = shelter.kind
    grain = np.random.default_rng(44).random(level.shape)
    blades = np.cos(x*1.7+np.sin(.5*y))
    texture = np.where(kind==2,.7+.3*blades,.55+.45*grain)
    colour = np.array([(88,152,69),(176,162,140),(33,151,154)])[kind]
    rgba = np.dstack((colour*texture[:,:,None],level*155)).astype('uint8')
    layer = Image.fromarray(rgba[::-1]).resize(image.size,Image.Resampling.BILINEAR)
    return Image.alpha_composite(image,layer)
