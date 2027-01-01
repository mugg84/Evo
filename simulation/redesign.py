"""Brain inputs added in redesign session 1.

They form one fixed block at the end of the input vector, after oxygen, so every
earlier input keeps its index. All creature state used here is a fixed number of
floats per creature. An input reads 0 when nothing is detected or its feature is off.
"""
import math

NAMES = ('mate_scent_strength', 'mate_scent_forward', 'mate_scent_left',
         'neighbour_jaw', 'neighbour_armour', 'cover_left', 'cover_right',
         'oxygen_trend', 'own_aquatic', 'own_swim')
WIDTH = len(NAMES)
(SCENT, SCENT_FORWARD, SCENT_LEFT, JAW, ARMOUR, COVER_LEFT, COVER_RIGHT,
 TREND, AQUATIC, SWIM) = range(WIDTH)

# Full scale is a change of 1/20 of the oxygen reserve per simulated second.
OXYGEN_GAIN = 20.
# Side cover is sampled 45 degrees either side of the heading.
DIAGONAL = math.sqrt(.5)
# Weakest plume the mating system treats as detectable.
SCENT_FLOOR = .001
