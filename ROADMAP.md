# Roadmap

Current build: **Evolution 1.0-dev**. Not frozen. The final release needs the user's explicit approval.

## Completed

| Stage | Content |
|---|---|
| Audits A1-A6 | Night feeding, sensing, interactions, habitat and sleep behaviour of the old code |
| Sessions 1, 2 | 116 brain inputs; sustained sleep, fatigue and shelter |
| Sessions 3A-3C | Mating and combat audit; new mating rules; configurable strike range and healing |
| Sessions 4A, 4B | Larger landscapes, food habitats, camera; documentation and validation |
| Sessions 5A, 5B | Interface and usability; reporting metrics and analyser |
| Session 5C | Shelter boundary fix, automatic report summaries, version identifier, validation, CPU baseline |

Session 5C closes the current improvement backlog, not Evolution 1.0.

## Remaining

1. Extended manual playtesting across different worlds, settings and evolutionary conditions.
2. Collection of further observations, bugs, usability issues and improvement ideas.
3. Further refinement sessions as necessary.
4. Final Evolution 1.0 validation, performance benchmarks, documentation and freeze, only on explicit user approval.
5. Evolution 2.0: a GPU-first redesign based on the validated 1.0 architecture and mechanics
   (see `docs/GPU_REFERENCE.md`).

## Deferred

- **After manual playtesting:** replace the hiding of lower sidebar information on smaller windows with a scrollable
  sidebar or another suitable solution.
- **To Evolution 2.0:** manual terrain delineation and additional terrain generation controls.

## Outstanding issues and limitations

Recorded at the end of Session 5C. None is scheduled; each needs a decision. Details are in HANDOVER.md.

**Unresolved**
- Two silent benchmark child crashes (Sessions 3B and 4A run 29), cause unknown.
- The seed 42 population decline under the Session 3B mating rules, not investigated.
- Long-term stability is unproven: fatigue often reaches its cap, and some seeds end with small populations.

**Reports and files**
- With `csv_auto` on, each launch leaves a one-row CSV and preset for the world behind the start-up Settings.
- A CSV snapshot takes about 11 ms on the simulation thread, every 30 simulated seconds.
- A crash or a killed process leaves a CSV without a summary; analyse it manually.
- A long file path in a failure notice is shortened; the full error is on the console.
- Summary token counts are estimates; no tokenizer was available.
- Settings presets from before Session 4A do not import. Backward compatibility is not required.

**Testing gaps**
- F3 in the real window was sent as a window event, not pressed on a keyboard.
- Display scaling above 100% has not been checked on a real scaled screen.
- The identity checks in the `session3b/3c/4a` scripts now differ from old commits because of the shelter fix.

**Code left in place**
- `graphics/presets.py` (says version 17.0) and `graphics/simulation/` are unused copies.
- Unreachable migration code for old save versions remains in `checkpoint._restore`.
