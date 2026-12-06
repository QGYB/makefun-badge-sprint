# makefun-badge-sprint

[![make.fun · u-akun-cuan-first-note-badge-presentation-sprint-43a29b52](https://make.fun/badge/u-akun-cuan-first-note-badge-presentation-sprint-43a29b52.svg)](https://make.fun/bounty/u-akun-cuan-first-note-badge-presentation-sprint-43a29b52?utm_source=github&utm_medium=readme&utm_campaign=u-akun-cuan-first-note-badge-presentation-sprint-43a29b52)
[![rank](https://make.fun/badge/u-akun-cuan-first-note-badge-presentation-sprint-43a29b52/QGYB/makefun-badge-sprint/rank.svg)](https://make.fun/bounty/u-akun-cuan-first-note-badge-presentation-sprint-43a29b52/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-akun-cuan-first-note-badge-presentation-sprint-43a29b52)
[![reward](https://make.fun/badge/u-akun-cuan-first-note-badge-presentation-sprint-43a29b52/QGYB/makefun-badge-sprint/reward.svg)](https://make.fun/bounty/u-akun-cuan-first-note-badge-presentation-sprint-43a29b52?utm_source=github&utm_medium=readme&utm_campaign=u-akun-cuan-first-note-badge-presentation-sprint-43a29b52)

A code-rendered Detail Passport presentation of Sage Raven’s FIRST NOTE badge, Prelude Pass № 114984, and personal eight-note melody.

## Run it

```sh
python3 main.py
```

The renderer uses Python’s standard library and the bundled DejaVu Sans fonts. It writes a 1024 × 1024 PNG to `/output/entry.png`, with `./output/entry.png` as the local fallback.

## Why this line works

1. The header identifies the Detail Passport and SYMPHONY Prelude, and the curved Soundcheck lettering identifies the stamp within that presentation.
2. Sage Raven and № 114984 are readable at a glance. Each pitch label sits directly below its note, with octave numbers making the opening C4 and closing C5 distinct.
3. After the first render, the FIRST NOTE title moved inside the inner ring. That leaves the circle intact and lets the large eighth note and title read together as one badge.
4. The seal occupies the upper half, and a single panel gives the identity and the staff their own columns below it. Shallower beams keep the steep final interval compact.
5. Thin leaders end in a small gold dot above each detail. The melody leader extends close to the staff, and all three leaders leave the lettering and music clear.
