"""探路实验①：从客户端日志统计 NK2 每回合用时、建造、到访矿点。2026-11-24 · Claude

    python3 tools/ai30/analyze.py results/2026-11-24-nk2/headless/VCMI_Client_log.txt [--days 30]

无界面模式下服务器跑在客户端进程里，服务器日志也写进 VCMI_Client_log.txt。
- 回合用时：NK2 的 “Player X (color) starting turn, day D” 到 “Player X (color) ends turn” 的时间戳差；另记 “NK2 makeTurn took N ms”。
- 建造：NK2 debug 日志 “Player X will build B in town of T”（AI 下达建造指令，第二天起才能看到服务器是否接受；有存档时以存档统计为准）。
- 矿点：服务器 debug 日志 “Hero H visits object.core.mine.name (53)”，按当时在走回合的玩家归属。
- 崩溃线索：ERROR 行、异常、断言。
"""
import argparse
import collections
import datetime
import json
import re
import statistics

TS = re.compile(r"^\[(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d\.\d{3})\] (\w+) \[([^\]]*)\] (\S+) - (.*)$")
START = re.compile(r"Player (\d+) \((\w+)\) starting turn, day (\d+)")
END = re.compile(r"Player (\d+) \((\w+)\) ends turn")
TOOK = re.compile(r"PERFORMANCE: NK2 makeTurn took (\d+) ms")
BUILD = re.compile(r"Player (\d+) will build (\S+) in town of (\S+)")
VISIT = re.compile(r"Hero (\S+) visits (\S+) \((\d+)\)")
CHAIN = re.compile(r"Executing hero chain towards (\w+)\((\d+ \d+ \d+)\)\. Path (\S+?)\[")
RES = re.compile(r"Resources at the end of turn: \[([^\]]*)\]")
MOVED = re.compile(r"Moving hero (\S+) to tile")


def ts(s):
    return datetime.datetime.strptime(s, "%Y-%m-%d %H:%M:%S.%f")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("log")
    ap.add_argument("--days", type=int, default=30)
    a = ap.parse_args()

    turns = []  # (color, day, seconds, makeTurnMs)
    current = None  # (color, day, start_ts, thread)
    builds = collections.defaultdict(collections.Counter)
    mine_visits = collections.defaultdict(int)
    visits_by_type = collections.defaultdict(collections.Counter)
    errors = collections.Counter()
    first_ts = last_ts = None
    last_day = 0
    pending_took = {}
    chain_target = {}  # hero -> (kind, pos)
    mine_owner = {}  # pos -> (color, day)
    mine_unknown = collections.Counter()
    build_towns = collections.defaultdict(collections.Counter)
    heroes = collections.defaultdict(set)
    resources = {}
    for line in open(a.log, encoding="utf-8", errors="replace"):
        m = TS.match(line.rstrip("\n"))
        if not m:
            continue
        t, level, thread, domain, msg = m.groups()
        t = ts(t)
        first_ts = first_ts or t
        last_ts = t
        if level == "ERROR":
            errors[msg[:160]] += 1
        s = START.search(msg)
        if s:
            day = int(s.group(3))
            last_day = max(last_day, day)
            current = (s.group(2), day, t)
            continue
        if day_ok(current, a.days):
            k = TOOK.search(msg)
            if k:
                pending_took[current[0]] = int(k.group(1))
            e = END.search(msg)
            if e and current and e.group(2) == current[0]:
                turns.append((current[0], current[1], (t - current[2]).total_seconds(), pending_took.pop(current[0], None)))
                continue
            b = BUILD.search(msg)
            if b and current:
                builds[current[0]][b.group(2)] += 1
                build_towns[current[0]][b.group(3)] += 1
            c = CHAIN.search(msg)
            if c and current:
                chain_target[c.group(3)] = (c.group(1), c.group(2))
            mv = MOVED.search(msg)
            if mv and current:
                heroes[current[0]].add(mv.group(1))
            r = RES.search(msg)
            if r and current:
                resources[current[0]] = (current[1], r.group(1))
            v = VISIT.search(msg)
            if v and current:
                visits_by_type[current[0]][v.group(3)] += 1
                heroes[current[0]].add(v.group(1))
                if v.group(3) in ("53", "220"):
                    mine_visits[current[0]] += 1
                    tgt = chain_target.get(v.group(1))
                    if tgt and tgt[0] == "mine":
                        mine_owner[tgt[1]] = (current[0], current[1])
                    else:
                        mine_unknown[current[0]] += 1

    out = {"daysCovered": min(last_day, a.days), "lastDaySeen": last_day,
           "wallClockSeconds": (last_ts - first_ts).total_seconds() if first_ts else 0, "players": {}}
    for color in sorted({c for c, *_ in turns}):
        secs = [x[2] for x in turns if x[0] == color]
        took = [x[3] for x in turns if x[0] == color and x[3] is not None]
        worst = max((x for x in turns if x[0] == color), key=lambda x: x[2])
        out["players"][color] = {
            "turns": len(secs),
            "turnSecondsMedian": round(statistics.median(secs), 3),
            "turnSecondsMax": round(max(secs), 3),
            "turnSecondsMaxDay": worst[1],
            "turnSecondsTotal": round(sum(secs), 1),
            "makeTurnMsMedian": statistics.median(took) if took else None,
            "makeTurnMsMax": max(took) if took else None,
            "buildOrders": sum(builds[color].values()),
            "buildOrderList": dict(builds[color]),
            "mineVisits": mine_visits[color],
            "townVisits": visits_by_type[color].get("98", 0),
            "minesOwnedAtEnd_fromLog": sum(1 for o in mine_owner.values() if o[0] == color),
            "minePositions": sorted(p for p, o in mine_owner.items() if o[0] == color),
            "mineVisitsWithoutKnownTarget": mine_unknown[color],
            "townsWithBuildOrders": dict(build_towns[color]),
            "heroesSeen": len(heroes[color]),
            "resourcesEndOfLastTurn": resources.get(color),
        }
    per_day = collections.defaultdict(float)
    for c, d, s, _ in turns:
        per_day[d] += s
    out["roundSecondsByDay"] = {d: round(v, 2) for d, v in sorted(per_day.items())}
    out["errors"] = dict(errors.most_common(20))
    print(json.dumps(out, ensure_ascii=False, indent=1))


def day_ok(current, days):
    return current is not None and current[1] <= days


if __name__ == "__main__":
    main()
