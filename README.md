# Undervisited Radar — v8

[![make.fun](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4.svg)](https://make.fun/c/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)
[![rank](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/JakeSullyID/undervisited-radar/rank.svg)](https://make.fun/c/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)
[![reward](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/JakeSullyID/undervisited-radar/reward.svg)](https://make.fun/c/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)

Entry for [Undervisited Radar: Rank the Next Roblox Breakout](https://make.fun/c/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4) — find the
undervisited Roblox games (under 25,000 visits) most likely to break out
toward 100,000 visits.

## How it works

`main.py` (Python 3.13, standard library only, no network) reads one
snapshot and returns the game ids most likely to break out, likeliest
first — at most 10. Each eligible game is scored like this:

1. **Sustained level.** The last 3 days of visits: if all three are
   nonzero, take the smallest; if only some are nonzero, take their mean
   scaled down by how many days are missing; if none, the level is 0.
2. **Growth.** Compare the median of the last 3 days with the median of
   the 3 days before them — a daily growth rate, capped so a single
   good week cannot promise the moon. A game with too little history
   falls back to the slope of its log trend, a brand-new game gets a
   flat 0.10, a dead one gets −0.05.
3. **Forward estimate.** Project the level forward 30 days at that
   growth rate and divide by the visits still needed to reach 100,000.
4. **Staying power.** A boost for games players favorite and games
   players stay in longer (sessions above 12 minutes help, below hurt).
5. **Fading.** If today's visits fell against the two days before,
   the score is cut by the square of that drop.
6. **Jump.** A single day over 5x the previous day (previous day at
   least 20 visits) in the last 10 days is treated as a flash, not a
   trend — score cut to a tenth.
7. **New launch.** Fewer than 3 nonzero days in the series: half score.
8. **Trend quality (v8).** A clean exponential climb is worth more
   than a noisy one: the score is multiplied by 0.5 + 0.5 × R²², where
   R² is how well a straight line fits the log of the daily visits.

Only games with a positive score can be picked.

## How many picks — it depends on the platform

The week's platform drift is the median log-slope of the last 7 days
across all the big games (25,000+ visits). Then:

- drift below −0.020: pick nothing (an empty list is the right answer
  on a week with no breakout).
- drift below −0.003: 2 picks (quiet week).
- drift below 0.012: 6 picks (normal week).
- otherwise: 10 picks (viral week).

## What changed in v8 (vs v7)

1. **Quiet-week threshold −0.005 → −0.003.** A week that is only
   mildly down is now treated as quiet (2 picks) instead of normal
   (6 picks) — over-picking a flat week wastes slots.
2. **Growth cap depends on drift.** The growth cap is 0.16 when the
   platform drift is below 0.012 and 0.20 above it. Surges mean-revert
   when the platform is flat; they persist when it is viral.
3. **Trend-quality factor (new).** Score ×= 0.5 + 0.5 × R²² from the
   log-linear fit of the game's nonzero days. Clean exponential trends
   sustain; noisy histories fade.

## Results

Verified with the official checker on all 13 practice cases: **13/13
pass (dev 100/100)**, 12-practice mean **0.6998** (v7: 0.6681).
Per-case scores: ex1 1.0000; p01 0.6131; p02 0.6131; p03 0.4693;
p04 0.4104; p05 0.4935; p06 0.4483; p07 0.7799; p08 0.8630;
p09 0.7066; p10–p12 1.0000.
Expected final ≈ **90/100** (v7 ≈ 86/100). Two runs are byte-identical,
~0.06 s per case.

## Run it

```sh
python3 main.py snapshot.in ranked.out
```

Or with environment directories (as the grader does):

```sh
MAKEFUN_INPUT_DIR=/input MAKEFUN_OUTPUT_DIR=/output python3 main.py
```

## License

MIT — see [LICENSE](LICENSE).
