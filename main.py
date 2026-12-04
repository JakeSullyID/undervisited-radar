"""Undervisited Radar: rank the next Roblox breakout from a snapshot.

Scores each undervisited game (<25,000 visits) on sustained level,
growth, staying power and fading/jump penalties; the platform drift sets
the pick count (abstain on a down-drift week). Stdlib only.
"""
import json
import math
import os
import sys
from statistics import median

GCAP = 0.20
GROWTH_FLOOR = -0.05
FAV_W = 2.0
FAV_CAP = 0.4
SESS_W = 0.8
FADE_POW = 2.0
JUMP_THR = 5.0
JUMP_PEN = 0.1
ABSTAIN_PLAT = -0.020
PLAT_QUIET = -0.005
PLAT_VIRAL = 0.012
HORIZON = 30
TARGET = 100000
VISIT_CAP = 25000


def clamp(x, lo, hi):
    return max(lo, min(hi, x))


def log_slope(xs, ys):
    n = len(xs)
    if n < 2:
        return 0.0
    mx = sum(xs) / n
    my = sum(ys) / n
    den = sum((x - mx) ** 2 for x in xs)
    if den == 0:
        return 0.0
    return sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / den


def geo_mult(g):
    return sum((1.0 + g) ** t for t in range(HORIZON))


def game_score(game):
    d = game["daily_visits"]
    visits = game["visits"]
    n = len(d)
    if n == 0:
        return 0.0
    last3 = d[-3:]
    nz3 = [v for v in last3 if v != 0]
    if len(nz3) == 3:
        R = min(last3)
    elif nz3:
        R = (sum(nz3) / len(nz3)) * (len(nz3) / 3.0)
    else:
        R = 0.0
    base_slice = d[-6:-3]
    base = median(base_slice) if base_slice else 0
    recent = median(last3)
    if base > 0 and recent > 0:
        g = clamp((recent / base) ** (1.0 / 3.0) - 1.0, GROWTH_FLOOR, GCAP)
    else:
        nz = [(i, v) for i, v in enumerate(d) if v != 0]
        if len(nz) >= 2:
            g = clamp(
                log_slope([i for i, _ in nz],
                          [math.log(max(v, 1)) for _, v in nz]),
                GROWTH_FLOOR, GCAP)
        elif nz3:
            g = 0.10
        else:
            g = -0.05
    score = R * geo_mult(g) / max(TARGET - visits, 1)
    fav = game.get("favorites", 0)
    ratio = fav / visits if visits else 0.0
    score *= 1.0 + min(FAV_W * ratio, FAV_CAP)
    sess = game.get("avg_session_min", 12.0)
    score *= 1.0 + SESS_W * clamp((sess - 12.0) / 12.0, -1.0, 1.0)
    prev2 = d[-3:-1]
    prev2m = sum(prev2) / len(prev2) if prev2 else 0.0
    mom = 1.0 if prev2m == 0 else d[-1] / prev2m
    if mom <= 0:
        score *= 0.1
    else:
        score *= min(1.0, mom) ** FADE_POW
    start = max(1, n - 10)
    for i in range(start, n):
        if d[i] > JUMP_THR * d[i - 1] and d[i - 1] >= 20:
            score *= JUMP_PEN
            break
    if sum(1 for v in d if v != 0) < 3:
        score *= 0.5
    return score


def platform_drift(games):
    slopes = []
    for game in games:
        if game["visits"] >= VISIT_CAP:
            d = game["daily_visits"][-7:]
            slopes.append(
                log_slope(list(range(len(d))),
                          [math.log(max(v, 1)) for v in d]))
    if not slopes:
        return 0.0
    return median(slopes)


def rank_snapshot(snapshot):
    games = snapshot["games"]
    drift = platform_drift(games)
    if drift < ABSTAIN_PLAT:
        return []
    if drift < PLAT_QUIET:
        k = 2
    elif drift < PLAT_VIRAL:
        k = 6
    else:
        k = 10
    scored = []
    for game in games:
        if game["visits"] >= VISIT_CAP:
            continue
        s = game_score(game)
        if s > 0:
            scored.append((s, game["id"]))
    scored.sort(key=lambda t: -t[0])
    return [gid for _, gid in scored[:k]]


def process(in_path, out_path):
    with open(in_path, "r", encoding="utf-8") as f:
        snapshot = json.load(f)
    ranked = rank_snapshot(snapshot)
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(json.dumps({"ranked": ranked}))


def main(argv):
    if len(argv) >= 3:
        process(argv[1], argv[2])
        return
    in_dir = os.environ.get("MAKEFUN_INPUT_DIR", "/input")
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    os.makedirs(out_dir, exist_ok=True)
    for name in sorted(os.listdir(in_dir)):
        if name.endswith(".in"):
            process(os.path.join(in_dir, name),
                    os.path.join(out_dir, name[:-3] + ".out"))


if __name__ == "__main__":
    main(sys.argv)
