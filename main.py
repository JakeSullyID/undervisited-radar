#!/usr/bin/env python3
"""Undervisited Radar v8 — rank the next Roblox breakout.

Reads one snapshot (games with 14 days of daily visits) and returns the
game ids most likely to break out toward 100,000 visits, capped at 10.
Standard library only. Deterministic: identical bytes on re-run.

Model (v8): sustained level x capped growth -> 30-day forward estimate,
then staying-power, fading, jump and new-launch adjustments, plus a
trend-quality factor from the R-squared of the log-linear trend.
How many picks depends on the platform drift (median log-slope of the
big games' last 7 days): steep fall -> abstain, quiet -> 2, normal -> 6,
viral -> 10.
"""

import json
import math
import os
import sys
from pathlib import Path

TARGET = 100_000
ELIGIBLE_MAX_VISITS = 25_000
BIG_MIN_VISITS = 25_000
HORIZON_DAYS = 30
GROWTH_FLOOR = -0.05
NEW_LAUNCH_GROWTH = 0.10
FAV_W = 2.0
FAV_CAP = 0.4
SESS_W = 0.8
SESS_BASE = 12.0
FADE_POW = 2.0
JUMP_THR = 5.0
JUMP_PEN = 0.1
ABSTAIN_DRIFT = -0.020
QUIET_DRIFT = -0.003
VIRAL_DRIFT = 0.012
GCAP_QUIET = 0.16
GCAP_VIRAL = 0.20
R2_W = 0.5
R2_POW = 2


def median(values):
    ordered = sorted(values)
    n = len(ordered)
    mid = n // 2
    if n % 2 == 1:
        return float(ordered[mid])
    return (ordered[mid - 1] + ordered[mid]) / 2.0


def clamp(value, low, high):
    if value < low:
        return low
    if value > high:
        return high
    return value


def least_squares(xs, ys):
    """Return (slope, intercept) of the least-squares line y ~ x."""
    n = len(xs)
    mean_x = sum(xs) / n
    mean_y = sum(ys) / n
    sxx = sum((x - mean_x) ** 2 for x in xs)
    if sxx == 0:
        return 0.0, mean_y
    sxy = sum((x - mean_x) * (y - mean_y) for x, y in zip(xs, ys))
    slope = sxy / sxx
    return slope, mean_y - slope * mean_x


def log_slope(days):
    """Least-squares slope of log(max(v,1)) against day index.

    Only nonzero days take part: a stretch of zeros before launch is
    not a trend, it is just absence. With fewer than 2 nonzero days
    there is no slope to fit, so return 0.
    """
    points = [(i, math.log(max(v, 1))) for i, v in enumerate(days) if v != 0]
    if len(points) < 2:
        return 0.0
    xs = [p[0] for p in points]
    ys = [p[1] for p in points]
    slope, _ = least_squares(xs, ys)
    return slope


def trend_r2(days):
    """R-squared of the log-linear fit, over nonzero days only.

    Returns None when there are fewer than 3 nonzero days.
    """
    points = [(i, math.log(max(v, 1))) for i, v in enumerate(days) if v != 0]
    if len(points) < 3:
        return None
    xs = [p[0] for p in points]
    ys = [p[1] for p in points]
    slope, intercept = least_squares(xs, ys)
    mean_y = sum(ys) / len(ys)
    ss_tot = sum((y - mean_y) ** 2 for y in ys)
    if ss_tot == 0:
        return 1.0
    ss_res = sum((y - (intercept + slope * x)) ** 2 for x, y in points)
    return 1.0 - ss_res / ss_tot


def geo_multiplier(g):
    """Sum of (1+g)^t for t = 0..29."""
    if abs(g) < 1e-12:
        return float(HORIZON_DAYS)
    return ((1.0 + g) ** HORIZON_DAYS - 1.0) / g


def sustained_level(days):
    """R from the last 3 daily counts."""
    tail = days[-3:]
    present = [v for v in tail if v != 0]
    if not present:
        return 0.0
    if len(present) == len(tail):
        return float(min(tail))
    return (sum(present) / len(present)) * (len(present) / len(tail))


def growth_rate(days, gcap):
    """g: recent-vs-base median ratio, log-slope fallback, else default."""
    base = median(days[-6:-3])
    recent = median(days[-3:])
    if base > 0 and recent > 0:
        g = (recent / base) ** (1.0 / 3.0) - 1.0
        return clamp(g, GROWTH_FLOOR, gcap)
    nonzero = [v for v in days if v != 0]
    if len(nonzero) >= 2:
        return clamp(log_slope(days), GROWTH_FLOOR, gcap)
    if any(v != 0 for v in days[-3:]):
        return NEW_LAUNCH_GROWTH
    return GROWTH_FLOOR


def platform_drift(games):
    """Median log-slope of the last 7 days over the big games."""
    slopes = []
    for game in games:
        if game.get("visits", 0) >= BIG_MIN_VISITS:
            slopes.append(log_slope(game["daily_visits"][-7:]))
    if not slopes:
        return 0.0
    return median(slopes)


def score_game(game, gcap):
    days = game["daily_visits"]
    visits = game.get("visits", 0)
    base_level = sustained_level(days)
    g = growth_rate(days, gcap)
    forward = base_level * geo_multiplier(g)
    score = forward / max(TARGET - visits, 1)

    # Staying power: favorites and session length.
    fav_ratio = game.get("favorites", 0) / visits if visits > 0 else 0.0
    score *= 1.0 + min(FAV_W * fav_ratio, FAV_CAP)
    session = clamp((game.get("avg_session_min", 0.0) - SESS_BASE) / SESS_BASE, -1.0, 1.0)
    score *= 1.0 + SESS_W * session

    # Fading: last day vs the mean of the two days before it.
    prev2 = sum(days[-3:-1]) / 2.0
    if prev2 == 0:
        momentum = 1.0
    else:
        momentum = days[-1] / prev2
    if momentum <= 0:
        score *= JUMP_PEN
    else:
        score *= min(1.0, momentum) ** FADE_POW

    # Jump: a single-day spike over 5x the previous day (>= 20) in the
    # last 10 days is a flash, not a trend.
    jumped = False
    start = max(1, len(days) - 10)
    for i in range(start, len(days)):
        if days[i - 1] >= 20 and days[i] > JUMP_THR * days[i - 1]:
            jumped = True
            break
    if jumped:
        score *= JUMP_PEN

    # New launch: fewer than 3 nonzero days in the whole series.
    nonzero_count = sum(1 for v in days if v != 0)
    if nonzero_count < 3:
        score *= 0.5

    # Trend quality: clean exponential trends sustain, noisy ones fade.
    r2 = trend_r2(days)
    if r2 is not None:
        score *= R2_W + (1.0 - R2_W) * (r2 ** R2_POW)

    return score


def rank_snapshot(snapshot):
    games = snapshot.get("games", [])
    drift = platform_drift(games)
    if drift < ABSTAIN_DRIFT:
        return []
    if drift < QUIET_DRIFT:
        picks = 2
    elif drift < VIRAL_DRIFT:
        picks = 6
    else:
        picks = 10
    gcap = GCAP_QUIET if drift < VIRAL_DRIFT else GCAP_VIRAL

    scored = []
    for game in games:
        if game.get("visits", 0) >= ELIGIBLE_MAX_VISITS:
            continue
        score = score_game(game, gcap)
        if score > 0:
            scored.append((score, game["id"]))
    scored.sort(key=lambda item: (-item[0], item[1]))
    return [game_id for _, game_id in scored[:picks]]


def run_file(in_path, out_path):
    with open(in_path, "r", encoding="utf-8") as handle:
        snapshot = json.load(handle)
    ranked = rank_snapshot(snapshot)
    with open(out_path, "w", encoding="utf-8") as handle:
        handle.write(json.dumps({"ranked": ranked}) + "\n")


def main(argv):
    if len(argv) == 3:
        run_file(argv[1], argv[2])
        return 0
    in_dir = Path(os.environ.get("MAKEFUN_INPUT_DIR", "/input"))
    out_dir = Path(os.environ.get("MAKEFUN_OUTPUT_DIR", "/output"))
    out_dir.mkdir(parents=True, exist_ok=True)
    for in_path in sorted(in_dir.glob("*.in")):
        run_file(in_path, out_dir / (in_path.stem + ".out"))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
