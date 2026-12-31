# Handover Log

## Current Focus
- Initial codebase audit

## Investigated
- Night-time feeding (2026-12-31): sensing, memory, brain, mate steering, movement, feeding and food supply

## Findings
Details and evidence: AUDIT.md, section A1.
- No bug found that lets creatures eat undetected food; with both senses removed, feeding almost stops
- Population food intake is limited by regeneration, so it barely responds to perception
- Night sight plus light-independent, 360-degree smell still exceed the mouth radius
- With food held constant, perception does matter in some populations (large variation)
- Mate-seeking instinct alters about 4% of awake ticks; not a main cause of night feeding

## Modified Files
- AUDIT.md (new), HANDOVER.md
- audit_scripts/ (new, read-only diagnostics). No simulation code changed

## Test Results
- Night / day plant meals per awake minute in three long reports: 0.85-1.02
- 60 s paired runs, 5 worlds: night without food sight 0.92, without smell 1.04, without both 0.01, food supply x3 2.71 (all relative to night)

## Open Issues
- Nighttime feeding efficiency unchanged despite reduced perception (cause analysed; awaiting review)
- Instinctive steering overriding neural behaviour
- Excessive predation and armour saturation
- Sleeping behaviour anomalies
- Lack of aquatic specialisation

## Unresolved Questions
- Does perception change which creatures get food, even when total intake is fixed?
- Why does straight-line movement beat evolved steering in some populations?
- What drives the night-vision gene up (feeding, predation or other)?
- How much do brains use the sensory-memory inputs?

## Recommended Next Steps
- Review AUDIT.md A1 and decide the intent: should darkness reduce feeding?
- Before changing balance, run the fixed-population and regeneration-sweep experiments (AUDIT.md A1)
- Implement no fixes until approved
