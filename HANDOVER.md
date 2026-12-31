# Handover Log

## Current Focus
- Audits A1-A6 complete (2026-12-31). Awaiting design decisions; no production code changed

## Investigated
- Night-time feeding (2026-12-31): sensing, memory, brain, mate steering, movement, feeding and food supply
- Paired-clone sensory competition (2026-12-31): night vision and smell, 3 world setups, 5 seeds
- Evolved steering and sensory memory on `17-54-19` (2026-12-31)
- Creature interactions: detection, hunting/avoidance, mating (2026-12-31), saves `17-54-19` and `13-32-45`
- Habitat specialisation (2026-12-31): respiration, swimming, habitat behaviour (six loadable saves; experiments on `17-54-19`)

- Sleep, fatigue and shelter (2026-12-31): six loadable saves; experiments mainly on `long test`

## Findings
Details and evidence: AUDIT.md, sections A1-A6 and the consolidated summary at its end.
- No bug found that lets creatures eat undetected food; with both senses removed, feeding almost stops
- Population food intake is limited by regeneration, so it barely responds to perception
- Night sight plus light-independent, 360-degree smell still exceed the mouth radius
- With food held constant, perception does matter in some populations (large variation)
- Mate-seeking instinct alters about 4% of awake ticks; not a main cause of night feeding
- A2: in evolved `17-54-19` (food-limited), night-gene-100% clones take 75.5% of plant meals at night; in daylight the gene is only a cost
- A2: with fresh genomes (food abundant) night vision roughly breaks even; smell's advantage is at or near the noise floor
- A3: evolved steering gives 2.0-4.2x the intake of straight or random movement (constant food 450-50)
- A3: brains depend on sensory memory (off: -23%); stored directions go stale, yet correcting them gives -5%, so do not change it in existing saves
- A4: brains use creature senses to steer away from neighbours; no pursuit found. Creature-blind halves collide more, and in `13-32-45` die to predation 71% more often
- A4: blind creatures also strike and kill more; attack target is hardcoded (nearest visible), only the urge is neural
- A4: avoidance does not depend on neighbour size or jaws; attack/armour/willingness are not brain inputs
- A4: mate approach is the hardcoded 90% scent steering (births per eligible minute fall 74-84% without it); it ignores willingness, and 49-55% of followed trails belong to creatures that cannot currently mate
- A4: no confirmed bugs. `17-54-19` has no active predation
- A5: no defect found; specialists are rare because a wrong-medium creature suffocates in 12-20 s, matching saves only a few percent of energy, and terrain patches are crossed within seconds
- A5: brains use oxygen to slow down, not to leave the medium; `aquatic` 0 or 1 clones almost all die, and slow swimmers linger in the medium where they are slow
- A6: "sleep" is mostly a one-tick flicker (median bout 0.03 s); evolved brains suppress it (0.4-7% against 41% for random weights)
- A6: disabling sleep in `long test` gave slightly more offspring and twice the suffocation deaths; most creatures die before fatigue matters
- A6: no shelter seeking and no consistent sleep timing; the 2x day/night difference did not recur; no confirmed bugs

## Consolidated Actions (need decisions; none implemented)
1. State the intended behaviour for darkness, specialisation and sleep
2. Sustained sleep (hysteresis or minimum bout) and deprivation that matters within a life
3. Brain inputs for mate scent, threat traits, directional cover, respiratory state
4. Make mate steering respect eligibility and danger
5. Revisit terrain/respiration trade-off only if specialists are wanted
6. Add statistics that expose perception quality, sleep bouts and predation exposure
- Keep changes opt-in; do not alter memory directions for existing saves

## Modified Files
- AUDIT.md (new), HANDOVER.md
- audit_scripts/ (new, read-only diagnostics). No simulation code changed
- A2: added audit_scripts/compete.py
- A3: added audit_scripts/steering.py
- A4: added audit_scripts/interact.py, audit_scripts/interact_brains.py
- A5: added audit_scripts/habitat.py, habitat_static.py, habitat_phys.py, habitat_validate.py, habitat_a3.py
- A6: added audit_scripts/sleep_static.py, sleep_probe.py, sleep_run.py, sleep_daynight.py, shelter_static.py, shelter_probe.py

## Test Results
- Night / day plant meals per awake minute in three long reports: 0.85-1.02
- 60 s paired runs, 5 worlds: night without food sight 0.92, without smell 1.04, without both 0.01, food supply x3 2.71 (all relative to night)
- A2: 180 runs of 240 s; clone assertions passed, population constant; A/A noise about 0.2 meals per awake minute
- A3: 55 runs of 240 s; frame-correction, no-energy-created and determinism checks passed
- A4: 34 of 35 budgeted runs (30 x 240 s, 4 x 5 s checks); instrumentation left the simulation state identical
- A5: 35 of 35 runs; identity check passed; oxygen formula reproduced exactly; spent/net energy in the trait arms is contaminated by deaths and not reported

- A6: 35 of 35 runs; identity check passed

## Open Issues
- Nighttime feeding efficiency unchanged despite reduced perception (cause analysed; awaiting review)
- Instinctive steering overriding neural behaviour
- Excessive predation and armour saturation
- Sleeping behaviour anomalies (cause analysed in A6; historical day/night difference still unexplained; awaiting a design decision)
- Lack of aquatic specialisation (cause analysed in A5; awaiting a design decision)

## Unresolved Questions
- Is the large night-vision advantage caused by food scarcity, evolved brains, or both? (one saved population only)
- Why does straight-line movement beat evolved steering in fresh founders? (not so in evolved `17-54-19`, A3)
- What drives the night-vision gene up (feeding, predation or other)?
- What do brains use stale memory traces for, and would corrected memory be better if evolved with it?
- Why does pursuit not evolve, and does mate steering raise predation risk (suggested, not controlled)?
- Would larger land and water regions let specialists and shore avoidance evolve, and what drives `swim` downwards?
- What causes the historical day/night sleep difference, and why does cover give no realised protection?

## Recommended Next Steps
- Review AUDIT.md A1 and decide the intent: should darkness reduce feeding?
- Run the A2 follow-ups: more evolved saves, lower regeneration for fresh worlds, intermediate night-gene levels, predation on
- A3 follow-ups: more evolved saves, separate memory strength from direction, mixed competition with memory on/off
- Implement no fixes until approved
- A4 decisions: should brains perceive mate scent and threat traits; should steering skip ineligible trail owners or yield to danger?
- A4 follow-ups (proposed, not run): see AUDIT.md A4
- A6 decision: should sleep be sustained? See AUDIT.md A6 recommendations
- "Excessive predation and armour saturation" has not been audited
- A5 decision: is generalism acceptable? If not, see AUDIT.md A5 design options and follow-ups (none implemented)
