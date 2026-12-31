"""Audit A5: where did A3's zero-oxygen time occur? Replays A3 'neural, stock 150' for seeds 1-3."""
import numpy as np
import steering

original = steering.setup
acc = {}

def setup(seed, stock):
    w = original(seed, stock)
    advance = w._advance
    def advancing(dt):
        pop = list(w.organisms)
        wet = w.terrain.sample_elevation(np.array([o.x for o in pop]), np.array([o.y for o in pop])) < 0
        aq = np.array([o.aquatic for o in pop])
        result = advance(dt)
        empty = np.array([o.oxygen <= 1e-8 for o in pop])
        for name, mask in (('land', ~wet), ('water', wet)):
            acc[name] = acc.get(name, 0.) + mask.sum() * dt
            acc[name + '_zero'] = acc.get(name + '_zero', 0.) + (mask & empty).sum() * dt
        e = np.where(wet, aq, 1 - aq)
        acc['zero_low_extraction'] = acc.get('zero_low_extraction', 0.) + (empty & (e < .5)).sum() * dt
        return result
    w._advance = advancing
    return w

steering.setup = setup
if __name__ == '__main__':
    for seed in (1, 2, 3):
        acc.clear()
        r = steering.run(('neural', 150, seed, 240))
        zero = acc['land_zero'] + acc['water_zero']
        print(f"seed {seed}: zero-oxygen s per creature {r['oxygen_zero_s']:.2f} (A3 measure); "
              f"share of zero-oxygen time on land {acc['land_zero']/zero:.0%}; on land {acc['land_zero']/acc['land']:.2%} of land time, "
              f"in water {acc['water_zero']/acc['water']:.2%} of water time; in the medium where extraction <0.5: {acc['zero_low_extraction']/zero:.0%}")
