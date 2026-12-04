"""2026-11-19 · Claude：大地图随机生成器 mapgen 的可复现、对称、连通、数量预算、波次、阵图分配、中央中枢与地图尺寸校验。
2026-11-26 · Claude：第七轮起默认 fair（公平但不对称）；MapgenTests 里原有的对称类断言改为显式用 rotational，
FairMapTests 校验 fair 模式（不对称、出生区同类同量、±10% 公平检查用 map.json 重算、五行地表、河道与浅滩）。

连通与路程用 map.json 自己的数据重新算一遍，不依赖生成器内部实现。
"""
import heapq
import json
import math
import os
import subprocess
import sys
import tempfile
import unittest
from collections import Counter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from mapgen import generate, load_config  # noqa: E402

COST = {".": 1, "=": 1, "f": 2, "h": 2, "%": 1, ":": 2}
SEEDS = (3, 42)
FAIR_SEEDS = (2, 9)
_CACHE = {}


def gen(seed, lineages=None, size=None, symmetry="rotational"):
    key = (seed, tuple(lineages or ()), size, symmetry)
    if key not in _CACHE:
        _CACHE[key] = generate(seed, size=size, lineages=lineages, options={"symmetry": symmetry})
    return _CACHE[key]


def rot(w, x, y, k=1):
    for _ in range(k % 4):
        x, y = w - 1 - y, x
    return x, y


def dijkstra(m, start, boats=True):
    """8 方向最短路；传送阵 0 点；有水时从渡口登船进相邻水格 2 点、水格之间 1 点、上岸 2 点（boats=False 时不坐船）。"""
    w, h = m["width"], m["height"]
    portals = {}
    for p in m["portals"]:
        a, b = map(tuple, p["ends"])
        portals[a], portals[b] = b, a
    ferries = {(f["x"], f["y"]) for f in (m.get("water") or {}).get("ferries", [])} if boats else set()
    wet = lambda x, y: m["terrain"][y][x] == "w"
    dist = {start: 0}
    heap = [(0, start)]
    while heap:
        d, (x, y) = heapq.heappop(heap)
        if d > dist[(x, y)]:
            continue
        nxt = [((x + dx, y + dy), None) for dx in (-1, 0, 1) for dy in (-1, 0, 1) if dx or dy]
        if (x, y) in portals:
            nxt.append((portals[(x, y)], 0))
        on_water = wet(x, y)
        for (nx, ny), fixed in nxt:
            if not (0 <= nx < w and 0 <= ny < h):
                continue
            if fixed is not None:
                c = fixed
            elif wet(nx, ny):
                c = 1 if on_water else (2 if (x, y) in ferries else None)
            else:
                c = COST.get(m["terrain"][ny][nx])
                if c is not None and on_water:
                    c = 2
            if c is None:
                continue
            if d + c < dist.get((nx, ny), math.inf):
                dist[(nx, ny)] = d + c
                heapq.heappush(heap, (d + c, (nx, ny)))
    return dist


def towns(m):
    return sorted((o for o in m["objects"] if o["type"] == "town"), key=lambda o: o["zone"])


class MapgenTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cfg = load_config()

    def test_same_seed_is_reproducible_across_processes(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = subprocess.run([sys.executable, "-m", "mapgen", "--seed", "42", "--out", tmp],
                                 cwd=ROOT, capture_output=True, text=True, env=dict(os.environ, PYTHONHASHSEED="123"))
            self.assertEqual(out.returncode, 0, out.stderr + out.stdout)
            with open(os.path.join(tmp, "seed-42", "map.json"), encoding="utf-8") as f:
                cli = json.load(f)
            self.assertTrue(os.path.getsize(os.path.join(tmp, "seed-42", "preview.html")) > 10000)
        mine = json.loads(json.dumps(gen(42, symmetry="fair"), ensure_ascii=False))
        self.assertEqual(cli, mine)
        self.assertEqual(cli["format"], "xiuxian-mapgen/3")
        self.assertEqual(cli["params"]["options"]["symmetry"], "fair")
        self.assertEqual((cli["width"], cli["height"]), (97, 97))
        self.assertNotEqual(gen(3)["terrain"], gen(42)["terrain"])

    def test_terrain_zones_and_birth_objects_are_rotation_symmetric(self):
        for seed in SEEDS:
            m = gen(seed)
            w = m["width"]
            zrot = {str(z): str((z + 1) % 4 if z < 4 else (4 + (z - 3) % 4 if z < 8 else 8)) for z in range(9)}
            for y in range(w):
                for x in range(w):
                    rx, ry = rot(w, x, y)
                    self.assertEqual(m["terrain"][ry][rx], m["terrain"][y][x])
                    self.assertEqual(m["zones"][ry][rx], zrot[m["zones"][y][x]])
            at = {(o["x"], o["y"]): o for o in m["objects"]}
            for o in m["objects"]:
                if o["zone"] != "B0":
                    continue
                for k in (1, 2, 3):
                    other = at.get(rot(w, o["x"], o["y"], k))
                    self.assertIsNotNone(other, o["id"])
                    self.assertEqual(other["zone"], "B%d" % k)
                    for key in ("type", "guard", "reward", "wave", "adventure_id"):
                        self.assertEqual(other.get(key), o.get(key), (o["id"], key))
            per = [Counter(o["type"] for o in m["objects"] if o["zone"] == "B%d" % k) for k in range(4)]
            self.assertTrue(all(p == per[0] for p in per))

    def test_every_town_reaches_every_object_and_zone_distances_match(self):
        for seed in SEEDS:
            m = gen(seed)
            rows = []
            for k, t in enumerate(towns(m)):
                d = dijkstra(m, (t["x"], t["y"]))
                missing = [o["id"] for o in m["objects"] if (o["x"], o["y"]) not in d]
                self.assertEqual(missing, [], "B%d 到不了" % k)
                zone_min = {}
                for (x, y), v in d.items():
                    z = m["zones"][y][x]
                    zone_min[z] = min(zone_min.get(z, math.inf), v)
                rows.append((zone_min[str(4 + k)], zone_min[str(4 + (k - 1) % 4)], zone_min["8"]))
            self.assertEqual(len(set(rows)), 1, rows)

    def test_zones_only_connect_through_gates(self):
        m = gen(42)
        w = m["width"]
        allowed = {frozenset(c["between"]) for c in m["connections"]}
        names = m["legend"]["zones"]
        for y in range(w):
            for x in range(w):
                if m["terrain"][y][x] not in COST:
                    continue
                for dx in (-1, 0, 1):
                    for dy in (-1, 0, 1):
                        nx, ny = x + dx, y + dy
                        if (dx or dy) and 0 <= nx < w and 0 <= ny < w and m["terrain"][ny][nx] in COST:
                            a, b = names[m["zones"][y][x]], names[m["zones"][ny][nx]]
                            if a != b:
                                self.assertIn(frozenset((a, b)), allowed)
        pairs = {frozenset(c["between"]) for c in m["connections"]}
        for i in range(4):
            self.assertNotIn(frozenset(("B%d" % i, "B%d" % ((i + 1) % 4))), pairs)
            for need in (("B%d" % i, "Z%d" % i), ("B%d" % i, "Z%d" % ((i - 1) % 4)), ("Z%d" % i, "C")):
                self.assertIn(frozenset(need), pairs)

    def test_counts_match_budget_and_objects_do_not_overlap(self):
        for seed in SEEDS:
            m = gen(seed)
            have = Counter()
            for o in m["objects"]:
                have[o["type"]] += o.get("lair_count", 1)   # 首领双巢按巢数计
            for t, spec in self.cfg["budget"].items():
                if t.startswith("_") or t == "formation_adventures":
                    continue
                self.assertLessEqual(abs(have[t] - spec["total"]), spec.get("tolerance", 0), t)
            for t in ("treasure", "vault", "secret_realm", "boss_lair"):
                self.assertEqual(have[t], self.cfg["budget"][t]["total"])
            cells = Counter((o["x"], o["y"]) for o in m["objects"])
            self.assertEqual(max(cells.values()), 1)
            for o in m["objects"]:
                self.assertIn(m["terrain"][o["y"]][o["x"]], COST, o["id"])
            self.assertTrue(all(c["ok"] for c in m["checks"]), [c for c in m["checks"] if not c["ok"]])

    def test_wave_rules(self):
        types = self.cfg["object_types"]
        for seed in SEEDS:
            m = gen(seed)
            per_zone = {}
            for o in m["objects"]:
                one = types[o["type"]].get("one_time", False)
                if not one:
                    self.assertIsNone(o["wave"], o["id"])
                    continue
                if o["zone_kind"] == "birth":
                    self.assertEqual(o["wave"], 1, o["id"])
                elif o["zone_kind"] == "center":
                    self.assertEqual(o["wave"], 2, o["id"])
                else:
                    per_zone.setdefault(o["zone"], Counter())[o["wave"]] += 1
                if o.get("formation_lineage"):
                    self.assertEqual(o["wave"], 1, o["id"])
            splits = {z: (c[1], c[2], c[3]) for z, c in per_zone.items()}
            self.assertEqual(len(set(splits.values())), 1, splits)
            w1, w2, w3 = next(iter(splits.values()))
            n = w1 + w2 + w3
            self.assertAlmostEqual(w1 / n, 0.6, delta=0.03)
            self.assertAlmostEqual(w2 / n, 0.2, delta=0.03)
            self.assertAlmostEqual(w3 / n, 0.2, delta=0.03)

    def test_wave3_sits_near_birth_and_center_is_guarded(self):
        types = self.cfg["object_types"]
        for seed in SEEDS:
            m = gen(seed)
            limit = m["summary"]["wave3_near_limit"]
            self.assertIsNotNone(limit)
            nb = self.cfg["waves"]["wave3_near_birth"]
            self.assertTrue(nb["quantile"] <= m["summary"]["wave3_near_quantile"] <= nb["max_quantile"])
            for w, v in m["summary"]["neutral_wave_distances"].items():
                self.assertTrue(0 <= v["share_within_20"] <= v["share_within_25"] <= 1, (w, v))
            dists = [dijkstra(m, (t["x"], t["y"])) for t in towns(m)]
            near = {1: [], 2: [], 3: []}
            for o in m["objects"]:
                if o["zone_kind"] == "neutral" and o["wave"]:
                    k = int(o["zone"][1])
                    d = min(dists[k][(o["x"], o["y"])], dists[(k + 1) % 4][(o["x"], o["y"])])
                    near[o["wave"]].append(d)
                    if o["wave"] == 3:
                        self.assertLessEqual(d, limit, o["id"])
                        self.assertNotIn("formation_lineage", o)
            mean = {w: sum(v) / len(v) for w, v in near.items()}
            self.assertLess(mean[3], mean[1] - 2, mean)
            self.assertLess(mean[3], mean[2] - 2, mean)
            self.assertEqual({w: len(v) for w, v in near.items()}, {1: 128, 2: 44, 3: 40})
            for o in m["objects"]:
                if o["wave"]:
                    want = {("center", 2): 37, ("neutral", 2): 36, ("neutral", 3): 50}.get((o["zone_kind"], o["wave"]), 1)
                    self.assertEqual(o["wave_round"], want, o["id"])
                if o["zone_kind"] == "center" and types[o["type"]].get("one_time"):
                    self.assertIn(o["guard"]["tier"], ("center_yuanying", "center_huashen"), o["id"])
                    self.assertGreaterEqual(o["guard"]["power"], 54, o["id"])
            self.assertEqual(sum(1 for o in m["objects"] if o["zone_kind"] == "center" and o["type"] == "storage_bag"
                                 and o["guard"]), 8)

    def test_formation_scrolls_are_distributed_without_repeats(self):
        for seed, lineages in ((42, None), (3, ["剑修", "法修:木", "符修", "御兽"])):
            m = gen(seed, lineages)
            lins = [L["lineage"] for L in m["params"]["lineages"]]
            per = Counter()
            for z in range(4):
                fs = [o["formation_lineage"] for o in m["objects"] if o["zone"] == "Z%d" % z and o.get("formation_lineage")]
                self.assertEqual(len(fs), len(set(fs)), fs)
                self.assertEqual(len(fs), 4 if z % 2 == 0 else 3)
                per.update(fs)
            for k, ln in enumerate(lins):
                b = [o for o in m["objects"] if o["zone"] == "B%d" % k and o.get("formation_lineage")]
                self.assertEqual([o["formation_lineage"] for o in b], [ln])
                per[ln] += 1
            self.assertEqual(sum(per.values()), 18)
            self.assertTrue(all(v == 3 for v in per.values()), per)

    def test_lineage_parameters(self):
        m = gen(3, ["剑修", "法修:木", "符修", "御兽"])
        ts = towns(m)
        self.assertEqual([t["element"] for t in ts], ["金", "木", "水", "木"])
        mines = sorted((o for o in m["objects"] if o["type"] == "mine_element" and o["zone_kind"] == "birth"),
                       key=lambda o: o["zone"])
        self.assertEqual([o["element"] for o in mines], ["金", "木", "水", "木"])
        for o in m["objects"]:
            if o["type"] == "mine_element" and o["zone_kind"] == "neutral":
                k = int(o["zone"][1])
                self.assertNotIn(o["element"], (ts[k]["element"], ts[(k + 1) % 4]["element"]))
        with self.assertRaises(ValueError):
            generate(1, lineages=["剑修", "法修", "符修", "丹修"])
        with self.assertRaises(ValueError):
            generate(1, lineages=["剑修", "体修", "符修"])

    def test_sealed_rooms_hold_the_right_objects(self):
        hub = self.cfg["center_hub"]
        ns = sorted(c["type"] for c in hub["chambers_ns"])
        ew = sorted(c["type"] for c in hub["chambers_ew"])
        for seed in SEEDS:
            m = gen(seed)
            at = {(o["x"], o["y"]): o for o in m["objects"]}
            kinds = Counter(p["kind"] for p in m["pockets"])
            self.assertEqual(kinds, Counter({"seal_jindan": 4, "seal_yuanying": 4}))
            for p in m["pockets"]:
                inside = [at[tuple(c)] for c in p["inner"] if tuple(c) in at]
                ent = at[tuple(p["entrance"])]
                self.assertEqual(ent["type"], p["kind"])
                if p["kind"] == "seal_jindan":
                    self.assertEqual(sorted(o["type"] for o in inside), ["dao_platform", "vault", "vault"])
                    self.assertTrue(all(o["realm_gate"] == "金丹" for o in inside))
                else:
                    want = ns if p["orbit_index"] % 2 == 0 else ew
                    self.assertEqual(sorted(o["type"] for o in inside), want, (seed, p["orbit_index"]))
                    self.assertTrue(all(o["realm_gate"] == "元婴" for o in inside))
            ids = Counter(o.get("adventure_id") for o in m["objects"] if o["zone"] == "C" and o["type"] == "adventure")
            self.assertEqual((ids[14], ids[15]), (2, 2))
            self.assertEqual(sum(1 for o in m["objects"] if o["type"] == "marrow_pool"), 2)

    def test_center_hub_is_symmetric_and_fair(self):
        tol = self.cfg["center_hub"]["pair_tolerance"]
        for seed, size in ((42, None), (7, None), (42, 73)):
            m = gen(seed, size=size)
            w = m["width"]
            c = (w // 2, w // 2)
            self.assertEqual(tuple(m["center"]), c)
            self.assertEqual(m["zones"][c[1]][c[0]], "8")
            lair = [o for o in m["objects"] if o["type"] == "boss_lair"]
            self.assertEqual(len(lair), 1)
            self.assertEqual((lair[0]["x"], lair[0]["y"]), c)
            self.assertEqual(sorted(l["name"] for l in lair[0]["lairs"]), sorted(self.cfg["center_hub"]["lairs"]))
            self.assertIsNone(lair[0]["realm_gate"])
            for l in lair[0]["lairs"]:
                self.assertEqual(len({r["boss"] for r in l["rotation"]}), 4)
            # 用 map.json 自己的地形重算四家路程
            dists = [dijkstra(m, (t["x"], t["y"])) for t in towns(m)]
            self.assertEqual(len({d[c] for d in dists}), 1, "首领双巢路程不一致")
            groups = {}
            for o in m["objects"]:
                if o["type"] == "seal_yuanying":
                    groups.setdefault("seal", []).append((o["x"], o["y"]))
                if o["zone"] == "C" and o.get("realm_gate") == "元婴" and o["type"] in ("adventure", "marrow_pool"):
                    groups.setdefault((o["type"], o.get("adventure_id")), []).append((o["x"], o["y"]))
            self.assertEqual(len(groups["seal"]), 4)
            for key, cells in groups.items():
                lists = [sorted(d[p] for p in cells) for d in dists]
                gap = max(sum(abs(a - b) for a, b in zip(l, lists[0])) for l in lists)
                self.assertLessEqual(gap, 0 if key == "seal" else tol, (seed, size, key, lists))
            # 内室只能经禁制进出：不经禁制格从内室出发走不出去
            for p in (q for q in m["pockets"] if q["kind"] == "seal_yuanying"):
                inner = {tuple(x) for x in p["inner"]}
                gate = tuple(p["entrance"])
                stack, seen = [next(iter(inner))], set()
                while stack:
                    x, y = stack.pop()
                    if (x, y) in seen:
                        continue
                    seen.add((x, y))
                    for dx in (-1, 0, 1):
                        for dy in (-1, 0, 1):
                            q = (x + dx, y + dy)
                            if q != gate and q not in seen and m["terrain"][q[1]][q[0]] in COST:
                                stack.append(q)
                self.assertEqual(seen, inner)

    def test_map_size_option(self):
        m73 = gen(42, size=73)
        self.assertEqual((m73["width"], len(m73["terrain"]), len(m73["terrain"][0])), (73, 73, 73))
        self.assertTrue(all(c["ok"] for c in m73["checks"]))
        z97 = {z["id"]: z for z in gen(42)["zone_info"]}
        z73 = {z["id"]: z for z in m73["zone_info"]}
        for k in ("Z0", "Z1", "Z2", "Z3"):
            self.assertGreaterEqual(z97[k]["passable_per_object"], 8.0)
        self.assertGreater(z97["Z0"]["passable"], z73["Z0"]["passable"] * 1.4)
        for t in ("treasure", "vault", "adventure", "storage_bag"):
            self.assertEqual(sum(1 for o in m73["objects"] if o["type"] == t),
                             sum(1 for o in gen(42)["objects"] if o["type"] == t))
        with self.assertRaises(ValueError):
            generate(1, size=72)
        with self.assertRaises(ValueError):
            generate(1, size=51)
        with self.assertRaises(TypeError):
            generate(1, ["剑修", "体修", "符修", "丹修"])
        with tempfile.TemporaryDirectory() as tmp:
            out = subprocess.run([sys.executable, "-m", "mapgen", "--seeds", "42,3", "--size", "73", "--no-preview",
                                  "--symmetry", "rotational", "--out", tmp], cwd=ROOT, capture_output=True, text=True)
            self.assertEqual(out.returncode, 0, out.stderr + out.stdout)
            self.assertEqual(sorted(os.listdir(tmp)), ["seed-3-s73-rot", "seed-42-s73-rot"])
            self.assertFalse(os.path.exists(os.path.join(tmp, "seed-42-s73-rot", "preview.html")))
            with open(os.path.join(tmp, "seed-42-s73-rot", "map.json"), encoding="utf-8") as f:
                self.assertEqual(json.load(f), json.loads(json.dumps(m73, ensure_ascii=False)))

    def test_same_lineage_for_all_houses_and_free_rewards_still_generate(self):
        m = generate(5, lineages=["剑修"] * 4)          # 默认 fair
        self.assertTrue(all(c["ok"] for c in m["checks"]))
        per = Counter(o["formation_lineage"] for o in m["objects"] if o.get("formation_lineage"))
        self.assertEqual(per["剑修"], 4)
        self.assertEqual(sum(per.values()), 18)
        self.assertTrue(m["warnings"])
        cfg = load_config()
        cfg["copy_rewards"] = False
        m = generate(42, config=cfg, options={"symmetry": "rotational"})
        by_grade = cfg["zone_content"]["neutral"]["vault"]["guard_by_grade"]
        for o in m["objects"]:
            if o["type"] == "vault":
                want = "neutral_heavy" if o.get("in_seal") else by_grade[o["reward"]["grade"]]
                self.assertEqual(o["guard"]["tier"], want, o["id"])
        bad = load_config()
        bad["zone_content"]["neutral"]["treasure"]["mid_extra"] = 1
        with self.assertRaises(ValueError):
            generate(1, config=bad)

    def test_copies_of_one_adventure_share_the_same_guard(self):
        m = gen(42)
        seen = {}
        for o in m["objects"]:
            if o["type"] == "adventure" and o["zone_kind"] == "neutral":
                seen.setdefault(o["adventure_id"], set()).add(json.dumps(o["guard"], sort_keys=True))
        self.assertTrue(all(len(v) == 1 for v in seen.values()), {k: len(v) for k, v in seen.items()})

    def test_guards_follow_power_table(self):
        tiers = self.cfg["guard_tiers"]
        m = gen(42)
        seen = set()
        for o in m["objects"]:
            g = o.get("guard")
            if not g or g["tier"] not in tiers:
                continue
            lo, hi = tiers[g["tier"]]["power"]
            self.assertTrue(lo - 1 <= g["power"] <= hi + 1, (o["id"], g))
            seen.add(g["tier"])
        self.assertEqual(seen, set(tiers) - {"_note"})
        for o in m["objects"]:
            if o["type"] == "mine_lingshi" and o["zone_kind"] == "birth":
                self.assertEqual(o["guard"]["tier"], "birth_mine")
            if o["type"] == "seated_cave":
                self.assertIn(o["guard"]["head"]["name"], self.cfg["monsters"]["yao_wang"])
            if o.get("adventure_id") in (14, 15):
                self.assertIn(o["guard"]["head"]["name"], self.cfg["monsters"]["xiong_shou"])
                self.assertEqual(o["realm_gate"], "元婴")
            if o["type"] == "wandering" and o["zone_kind"] == "center":
                self.fail("中央区不放游荡妖兽")
        caves = [o["guard"]["head"]["name"] for o in m["objects"] if o["type"] == "seated_cave"]
        self.assertEqual(len(set(caves)), 4)


def median(v):
    v = sorted(v)
    n = len(v)
    return v[n // 2] if n % 2 else (v[n // 2 - 1] + v[n // 2]) / 2


def ratio(v):
    return max(v) / min(v) if min(v) > 0 else math.inf


def fair_groups(tc, m):
    """用 map.json 重算 fair 模式的公平检查各组（四家数值），顺带断言四家能到全部物件。"""
    types = load_config()["object_types"]
    d = [dijkstra(m, (t["x"], t["y"])) for t in towns(m)]
    for k in range(4):
        missing = [o["id"] for o in m["objects"] if (o["x"], o["y"]) not in d[k]]
        tc.assertEqual(missing, [], "B%d 到不了" % k)
    zone_cells = {}
    for (x, y) in d[0]:
        if m["terrain"][y][x] in COST:
            zone_cells.setdefault(m["legend"]["zones"][m["zones"][y][x]], []).append((x, y))
    groups = {}
    for side, zk in (("cw", lambda k: k), ("ccw", lambda k: (k - 1) % 4)):
        groups["nearest-" + side] = [min(d[k][c] for c in zone_cells["Z%d" % zk(k)]) for k in range(4)]
        for w in (1, 2, 3):
            groups["wave%d-%s" % (w, side)] = [median(d[k][(o["x"], o["y"])] for o in m["objects"]
                                                      if o["zone"] == "Z%d" % zk(k) and o["wave"] == w
                                                      and types[o["type"]].get("one_time")) for k in range(4)]
    c = tuple(m["center"])
    groups["hub"] = [d[k][c] for k in range(4)]
    for t in {o["type"] for o in m["objects"] if o["zone"] == "B0" and o["type"] not in ("town", "ferry")}:
        groups["birth-" + t] = [sum(d[k][(o["x"], o["y"])] for o in m["objects"] if o["zone"] == "B%d" % k
                                    and o["type"] == t) / sum(1 for o in m["objects"] if o["zone"] == "B%d" % k
                                                              and o["type"] == t) for k in range(4)]
    bf = {o["zone"]: (o["x"], o["y"]) for o in m["objects"] if o["type"] == "ferry" and o.get("ferry_kind") == "birth"}
    if bf:
        groups["ferry"] = [d[k][bf["B%d" % k]] for k in range(4)]
    return groups


class FairMapTests(unittest.TestCase):
    """fair 模式：整图不对称，四家出生区内容同类同量，路程按 ±10% 检查（全部用 map.json 重算）。"""

    @classmethod
    def setUpClass(cls):
        cls.cfg = load_config()
        cls.tol = cls.cfg["fairness"]["tolerance"]

    def test_not_rotation_copied_but_birth_content_matches(self):
        for seed in FAIR_SEEDS:
            m = gen(seed, symmetry="fair")
            self.assertEqual(m["params"]["options"]["symmetry"], "fair")
            w = m["width"]
            same = sum(1 for y in range(w) for x in range(w)
                       if m["terrain"][rot(w, x, y)[1]][rot(w, x, y)[0]] == m["terrain"][y][x])
            self.assertLess(same / (w * w), 0.8, "fair 模式的地形不应是旋转复制")
            key = lambda o: (o["type"], json.dumps(o.get("guard"), sort_keys=True), json.dumps(o.get("reward"), sort_keys=True),
                             o.get("wave"), o.get("adventure_id"))
            sets = [sorted(key(o) for o in m["objects"] if o["zone"] == "B%d" % k) for k in range(4)]
            self.assertTrue(all(s == sets[0] for s in sets))
            self.assertTrue(all(c["ok"] for c in m["checks"]), [c for c in m["checks"] if not c["ok"]])

    def test_fairness_recomputed_from_map_json(self):
        for seed in FAIR_SEEDS:
            m = gen(seed, symmetry="fair")
            for name, v in fair_groups(self, m).items():
                self.assertLessEqual(ratio(v), self.tol + 1e-9, (seed, name, v))
            self.assertLessEqual(m["fairness"]["max_ratio"], self.tol)
            passable = [sum(1 for y in range(m["width"]) for x in range(m["width"])
                            if m["zones"][y][x] == str(k) and m["terrain"][y][x] in COST) for k in range(4)]
            self.assertLessEqual(ratio(passable), self.cfg["fairness"]["birth_area_tolerance"] + 1e-9, passable)

    def test_terrain_by_element_rivers_and_gates(self):
        gc = self.cfg["natural"]["ground"]
        for seed in FAIR_SEEDS:
            m = gen(seed, symmetry="fair")
            w = m["width"]
            g2n = {c: v["ground"] for c, v in m["legend"]["ground"].items()}
            zinfo = {z["char"]: z for z in m["zone_info"]}
            for z in m["zone_info"]:
                if z["element"]:
                    self.assertEqual(z["ground"], gc["elements"][z["element"]], z["id"])
            for y in range(w):
                for x in range(w):
                    t, gd = m["terrain"][y][x], g2n[m["ground"][y][x]]
                    if t in ".=":
                        self.assertIn(gd, gc["plain_types"], (x, y))
                    if t in "fh:":
                        self.assertEqual(gd, zinfo[m["zones"][y][x]]["ground"][1], (x, y))
                    if t in "~%":       # 第十轮：河道、浅滩的地表是陆地（导出时画河流贴图，河道另铺障碍物）
                        self.assertNotEqual(gd, "water", (x, y))
                    self.assertNotEqual(t, "#", "fair 模式不用 2 格山崖")
            kinds = Counter(c["kind"] for c in m["connections"])
            self.assertEqual(sum(kinds.values()), 12)
            for c in m["connections"]:
                if c["kind"] == "ford":
                    self.assertTrue(any(m["terrain"][p[1]][p[0]] == "%" for p in c["passage"]))
            for r in m["rivers"]:
                self.assertTrue(all(m["terrain"][y][x] in "~%" for x, y in r["cells"]))
        self.assertTrue(any(gen(s, symmetry="fair")["rivers"] for s in FAIR_SEEDS))

    def test_bad_option_is_rejected(self):
        for bad in ({"water_ratio": 0.7}, {"continents": 3}, {"islands": 13}, {"center_island": "yes"},
                    {"symmetry": "rotational", "water_ratio": 0.2}, {"no_such_option": 1}):
            with self.assertRaises(ValueError, msg=bad):
                generate(1, options=bad)
        with self.assertRaises(ValueError):
            generate(1, options={"symmetry": "mirror"})
        with self.assertRaises(ValueError):
            generate(1, options={"preset": "不存在的预设"})


WATER_CASES = (("内海", 4), ("群岛", 4))


class WaterMapTests(unittest.TestCase):
    """阶段 B：水域、渡口、海路守军、大陆数、坐船可达（全部用 map.json 重算）。"""

    @classmethod
    def setUpClass(cls):
        cls.cfg = load_config()
        cls.maps = {p: generate(seed, options={"preset": p}) for p, seed in WATER_CASES}

    def test_presets_keep_totals_and_pass_checks(self):
        base = Counter(o["type"] for o in gen(42, symmetry="rotational")["objects"])
        for p, m in self.maps.items():
            spec = self.cfg["presets"][p]
            self.assertEqual(m["params"]["options"]["preset"], p)
            self.assertAlmostEqual(m["water"]["ratio"], spec["water_ratio"], delta=0.06)
            self.assertTrue(all(c["ok"] for c in m["checks"]), (p, [c for c in m["checks"] if not c["ok"]]))
            have = Counter(o["type"] for o in m["objects"] if not o.get("island"))
            for t, n in base.items():
                if t != "gate_guard":
                    self.assertEqual(have[t], n, (p, t))
            self.assertEqual(have["gate_guard"], 12)
            self.assertEqual(have["ferry"], len(m["water"]["ferries"]))
            self.assertEqual(have["sea_guard"], len(m["water"]["sea_guards"]))
        # 自动放大：陆地面积 ≈ water.land_area_factor（0.9）× 97 格、0.15 水面时的陆地面积（第八轮）
        self.assertEqual(self.maps["群岛"]["width"], 121)
        self.assertEqual(self.maps["内海"]["width"], 99)

    def test_fairness_and_ferries(self):
        tol = self.cfg["fairness"]["tolerance"]
        for p, m in self.maps.items():
            groups = fair_groups(self, m)
            self.assertIn("ferry", groups)
            for name, v in groups.items():
                self.assertLessEqual(ratio(v), tol + 1e-9, (p, name, v))
            for k in range(4):
                self.assertTrue(any(o["type"] == "ferry" and o["zone"] == "B%d" % k for o in m["objects"]), (p, k))

    def test_boats_continents_and_birth_land(self):
        types = self.cfg["object_types"]
        for p, m in self.maps.items():
            land = [dijkstra(m, (t["x"], t["y"]), boats=False) for t in towns(m)]
            for o in m["objects"]:
                cell = (o["x"], o["y"])
                if o["zone_kind"] == "birth":
                    k = int(o["zone"][1])
                    self.assertIn(cell, land[k], (p, o["id"]))
                if types[o["type"]].get("one_time") and all(cell not in land[k] for k in range(4)):
                    self.assertNotEqual(o["zone_kind"], "birth", (p, o["id"]))
            # 只靠步行（不坐船、不走传送阵）相连的大陆块数
            walk_m = dict(m, portals=[])
            ts = towns(m)
            groups = []
            for k, t in enumerate(ts):
                d = dijkstra(walk_m, (t["x"], t["y"]), boats=False)
                for grp in groups:
                    if (ts[grp[0]]["x"], ts[grp[0]]["y"]) in d:
                        grp.append(k)
                        break
                else:
                    groups.append([k])
            self.assertEqual(len(groups), self.cfg["presets"][p]["continents"], (p, groups))
            # 第十轮：每条河道至少一端入海
            w = m["width"]
            near_w = lambda x, y: any(0 <= x + dx < w and 0 <= y + dy < w and m["terrain"][y + dy][x + dx] == "w"
                                      for dx in (-1, 0, 1) for dy in (-1, 0, 1))
            for r in m["rivers"]:
                self.assertTrue(any(near_w(x, y) for x, y in r["cells"]), (p, r["between"]))

    def test_one_sea_no_dead_water(self):
        """第十轮：用 map.json 重算水域（8 邻）——外海一片；每片水域连着至少 2 个不同分区的渡口；
        内海预设的中央海单独一片（Z0–Z3 四个海路渡口）；可登陆岸格：出生区只有港口周围；海上进攻三行公平都在。"""
        for p, m in self.maps.items():
            w = m["width"]
            seen, comps = {}, []
            for y in range(w):
                for x in range(w):
                    if m["terrain"][y][x] != "w" or (x, y) in seen:
                        continue
                    comp, stack = [], [(x, y)]
                    seen[(x, y)] = len(comps)
                    while stack:
                        cx, cy = stack.pop()
                        comp.append((cx, cy))
                        for dx in (-1, 0, 1):
                            for dy in (-1, 0, 1):
                                n = (cx + dx, cy + dy)
                                if 0 <= n[0] < w and 0 <= n[1] < w and n not in seen and m["terrain"][n[1]][n[0]] == "w":
                                    seen[n] = len(comps)
                                    stack.append(n)
                    comps.append(comp)
            edge = [n for n, c in enumerate(comps) if any(min(x, y, w - 1 - x, w - 1 - y) == 0 for x, y in c)]
            self.assertEqual(len(edge), 1, p)
            zones = {n: set() for n in range(len(comps))}
            for f in m["water"]["ferries"]:
                for dx in (-1, 0, 1):
                    for dy in (-1, 0, 1):
                        n = seen.get((f["x"] + dx, f["y"] + dy))
                        if n is not None:
                            zones[n].add(f["zone"])
            for n, zs in zones.items():
                self.assertGreaterEqual(len(zs), 2, (p, n, len(comps[n]), zs))
            self.assertEqual(len(m["water"]["seas"]), len(comps), p)
            want = 2 if p == "内海" else 1
            self.assertEqual(len(comps), want, (p, [len(c) for c in comps]))
            if p == "内海":
                inner = [n for n in range(len(comps)) if n not in edge][0]
                self.assertEqual(zones[inner], {"Z0", "Z1", "Z2", "Z3"})
            ports = {f["zone"]: f for f in m["water"]["ferries"] if f["zone"].startswith("B")}
            for z, info in m["water"]["landing"].items():
                if z.startswith("B"):
                    self.assertEqual(info["port"], ports[z]["id"])
                    f = ports[z]
                    self.assertTrue(all(max(abs(x - f["x"]), abs(y - f["y"])) <= 2 for x, y in info["cells"]), (p, z))
            names = {r["name"] for r in m["fairness"]["rows"]}
            sea_rows = ("主城→顺时针相邻家港口（坐船）", "主城→逆时针相邻家港口（坐船）", "主城→最近别家港口（坐船）")
            for n in sea_rows:
                self.assertIn(n, names)
            # 第十轮补充：海上三行容差 1.20（fairness.sea_tolerance），其余行 1.10；max_ratio 只看 1.10 的行
            fr = m["fairness"]
            self.assertEqual(fr["sea_tolerance"], self.cfg["fairness"]["sea_tolerance"])
            for r in fr["rows"]:
                want = self.cfg["fairness"]["sea_tolerance"] if r["name"] in sea_rows else \
                    (self.cfg["fairness"]["birth_area_tolerance"] if r["name"] == "出生区可通行面积" else self.cfg["fairness"]["tolerance"])
                self.assertEqual(r["tolerance"], want, r["name"])
                self.assertEqual(r.get("kind") == "sea", r["name"] in sea_rows, r["name"])
                self.assertTrue(r["ok"] and r["ratio"] <= r["tolerance"] + 1e-9, (p, r))
            self.assertLessEqual(fr["max_ratio"], fr["tolerance"] + 1e-9)
            self.assertLessEqual(fr["sea_max_ratio"], fr["sea_tolerance"] + 1e-9)
            self.assertTrue(all(f["boat_exit"] for f in m["water"]["ferries"]))
            self.assertTrue(any(c["name"] == "水域连通" and c["ok"] for c in m["checks"]), p)

    def test_island_content_shared_rolls_and_no_waves(self):
        """2026-12-04 Codex：岛序号相同的四区共享完整奖励与守军。"""
        for preset, m in self.maps.items():
            by_id = {o["id"]: o for o in m["objects"]}
            groups = {}
            ranks = Counter()
            for island in m["water"]["islands"]:
                items = [by_id[i] for i in island["content"]]
                self.assertIn(len(items), (2, 3), preset)
                self.assertEqual(sum(o["type"] in ("vault", "adventure", "seated_cave") for o in items), 1)
                self.assertTrue(all(o.get("island") and o["wave"] is None for o in items))
                zone = island["zone"]
                signature = sorted((repr((o["type"], o.get("reward"), o.get("guard"), o.get("adventure_id"))) for o in items))
                rank = ranks[zone]
                ranks[zone] += 1
                if zone.startswith("Z"):
                    if rank in groups:
                        self.assertEqual(signature, groups[rank], (preset, zone, rank))
                    groups[rank] = signature

    def test_sea_guards_use_scale_and_shell_beasts(self):
        sea = set(self.cfg["water"]["sea_species"])
        for p, m in self.maps.items():
            per_zone = Counter(g["zone"] for g in m["water"]["sea_guards"])
            n = self.cfg["presets"][p]["islands"]
            self.assertEqual(sum(per_zone.values()), n, p)
            self.assertEqual(len({per_zone.get("Z%d" % k, 0) for k in range(4)}), 1, (p, per_zone))
            for o in m["objects"]:
                if o["type"] == "sea_guard" or (o["type"] == "gate_guard" and o["id"] in m["water"]["sea_gate_guards"]):
                    self.assertTrue({u["name"] for u in o["guard"]["units"]} <= sea, (p, o["id"], o["guard"]))
            self.assertEqual(len(m["water"]["sea_gate_guards"]), 4)
            self.assertTrue(all(c["kind"] == "sea" for c in m["connections"] if "C" in c["between"]))


def dijkstra3(m, start):
    """两层地图的最短路：格为 (x, y, 层)；地下通道两端 0 点互通，传送阵同 dijkstra()；有水时坐船规则同 dijkstra()。"""
    w = m["width"]
    layers = [m["terrain"], m["underground"]["terrain"]]
    links = {}
    for p in m["portals"]:
        a, b = (tuple(p["ends"][0]) + (0,)), (tuple(p["ends"][1]) + (0,))
        links[a], links[b] = b, a
    for o in m["objects"]:
        if o.get("tunnel_to"):
            links[(o["x"], o["y"], o.get("level", 0))] = tuple(o["tunnel_to"])
    ferries = {(f["x"], f["y"], 0) for f in (m.get("water") or {}).get("ferries", [])}
    wet = lambda x, y, l: layers[l][y][x] == "w"
    dist = {start: 0}
    heap = [(0, start)]
    while heap:
        d, (x, y, l) = heapq.heappop(heap)
        if d > dist[(x, y, l)]:
            continue
        nxt = [((x + dx, y + dy, l), None) for dx in (-1, 0, 1) for dy in (-1, 0, 1) if dx or dy]
        if (x, y, l) in links:
            nxt.append((links[(x, y, l)], 0))
        on_water = wet(x, y, l)
        for (nx, ny, nl), fixed in nxt:
            if not (0 <= nx < w and 0 <= ny < w):
                continue
            if fixed is not None:
                c = fixed
            elif wet(nx, ny, nl):
                c = 1 if on_water else (2 if (x, y, l) in ferries else None)
            else:
                c = COST.get(layers[nl][ny][nx])
                if c is not None and on_water:
                    c = 2
            if c is None:
                continue
            if d + c < dist.get((nx, ny, nl), math.inf):
                dist[(nx, ny, nl)] = d + c
                heapq.heappush(heap, (d + c, (nx, ny, nl)))
    return dist


UG_CASES = (("地下", 2, {"preset": "地下"}), ("八洞", 3, {"preset": "地下", "caves": 8, "underground_share": 0.3}),
            ("一波0.2", 4, {"preset": "地下", "underground_share_w1": 0.2}))


class Round9Tests(unittest.TestCase):
    """第九轮：两个命令共用生成参数、--caves 自动开地下层、文件名 / 地图名带参数、中文报错、默认结果不变。"""

    def _parse(self, prog, argv):
        import argparse
        from mapgen.cli_options import add_generation_args, options_from_args
        ap = argparse.ArgumentParser(prog=prog)
        add_generation_args(ap)
        return options_from_args(ap.parse_args(argv))

    def test_both_commands_share_options(self):
        import argparse
        from mapgen import __main__ as cli, export_vmap
        from mapgen.cli_options import options_from_args
        argv = ["--seed", "7", "--water-ratio", "0.3", "--continents", "2", "--islands", "6", "--caves", "4"]
        got = {}
        for name, mod in (("mapgen", cli), ("export", export_vmap)):
            seen = {}

            def fake_parse(self, args=None, namespace=None, _seen=seen):
                ns = _orig(self, args, namespace)
                _seen["ns"] = ns
                raise SystemExit(0)
            _orig = argparse.ArgumentParser.parse_args
            argparse.ArgumentParser.parse_args = fake_parse
            try:
                with self.assertRaises(SystemExit):
                    mod.main(argv)
            finally:
                argparse.ArgumentParser.parse_args = _orig
            got[name] = options_from_args(seen["ns"])
        self.assertEqual(got["mapgen"], got["export"])
        self.assertEqual((got["mapgen"]["water_ratio"], got["mapgen"]["continents"], got["mapgen"]["islands"],
                          got["mapgen"]["caves"]), (0.3, 2, 6, 4))

    def test_caves_turns_on_underground_and_defaults(self):
        from mapgen.generator import resolve_options
        cfg = load_config()
        o = resolve_options(cfg, self._parse("x", ["--caves", "2"]))
        self.assertTrue(o["underground"])
        self.assertEqual(o["caves"], 2)
        d = resolve_options(cfg, self._parse("x", []))         # 不带参数：第八轮默认
        self.assertEqual((d["symmetry"], d["water_ratio"], d["continents"], d["islands"], d["underground"], d["caves"],
                          d["underground_share_w1"], d["underground_share"]), ("fair", 0.15, 1, 0, False, 4, 0.1, 0.25))
        self.assertFalse(resolve_options(cfg, self._parse("x", ["--preset", "群岛"]))["underground"])

    def test_chinese_errors_name_the_option(self):
        from mapgen.generator import resolve_options
        cfg = load_config()
        for argv, words in ((["--continents", "3"], ("--continents", "1、2、4")),
                            (["--symmetry", "rotational", "--water-ratio", "0.3"], ("rotational", "--water-ratio 0.3")),
                            (["--symmetry", "rotational", "--caves", "4"], ("rotational", "--caves")),
                            (["--water-ratio", "0", "--islands", "4"], ("--islands 4", "需要水面")),
                            (["--caves", "9"], ("--caves", "1–8")),
                            (["--water-ratio", "0.7"], ("--water-ratio", "0–0.6")),
                            (["--underground-share-w1", "0.8"], ("--underground-share-w1", "0–0.6"))):
            with self.assertRaises(ValueError) as cm:
                resolve_options(cfg, self._parse("x", argv))
            for w in words:
                self.assertIn(w, str(cm.exception), argv)
        with self.assertRaises(ValueError) as cm:
            self._parse("x", ["--water-ratio", "abc"])
        self.assertIn("--water-ratio 应为数字", str(cm.exception))

    def test_tag_and_title(self):
        from mapgen.cli_options import option_tag, option_title
        from mapgen.generator import resolve_options
        cfg = load_config()
        cases = (({}, "", "修仙宗门争霸 · seed 7 · 水15% · 1陆 · 0岛"),
                 ({"preset": "群岛"}, "-群岛", "修仙宗门争霸 · seed 7 · 群岛 · 水50% · 4陆 · 12岛"),
                 ({"preset": "地下"}, "-地下", "修仙宗门争霸 · seed 7 · 地下 · 水15% · 1陆 · 0岛 · 4洞"),
                 ({"symmetry": "rotational"}, "-rot", "修仙宗门争霸 · seed 7 · 旋转对称"),
                 ({"water_ratio": 0.3, "continents": 2, "islands": 6, "caves": 4}, "-w30-c2-i6-cv4",
                  "修仙宗门争霸 · seed 7 · 水30% · 2陆 · 6岛 · 4洞"),
                 ({"preset": "群岛", "islands": 8}, "-群岛-i8", None),
                 ({"water_ratio": 0.15}, "", None))           # 显式给出默认值：与默认图同名（内容也相同）
        for o, tag, title in cases:
            r = resolve_options(cfg, dict(o))
            self.assertEqual(option_tag(cfg, r), tag, o)
            if title:
                self.assertEqual(option_title(cfg, r, 7), title, o)

    def test_cli_rejects_bad_options_before_generating(self):
        import contextlib
        import io
        from mapgen import __main__ as cli, export_vmap
        for mod, argv in ((cli, ["--seed", "7", "--continents", "3"]), (export_vmap, ["--seed", "7", "--continents", "3"]),
                          (export_vmap, ["--map-json", "x.json", "--water-ratio", "0.3"]),
                          (cli, ["--seed", "7", "--symmetry", "rotational", "--caves", "4", "--install"])):
            err = io.StringIO()
            with contextlib.redirect_stderr(err):
                self.assertEqual(mod.main(argv), 1, argv)
            self.assertIn("参数错误", err.getvalue(), argv)

    def test_remainder_islands_around_center(self):
        """小岛数不是 4 的倍数时余数放在中央区周围：它们不能被当成中央岛的岸（第九轮之前这类组合必失败）。"""
        m = generate(7, options={"water_ratio": 0.3, "continents": 2, "islands": 6, "caves": 4})
        self.assertTrue(all(c["ok"] for c in m["checks"]), [c for c in m["checks"] if not c["ok"]])
        self.assertEqual(len(m["water"]["islands"]), 6)
        self.assertEqual(sum(1 for i in m["water"]["islands"] if i["zone"] == "C"), 2)
        self.assertIsNotNone(m["underground"])


class Round8Tests(unittest.TestCase):
    """第八轮：守军战力落在档位区间内、地下分波比例的选项解析、带水预设的自动边长。"""

    def test_guard_roller_stays_in_tier_band(self):
        import random
        from mapgen.content import GuardRoller
        cfg = load_config()
        gr = GuardRoller(cfg)
        for name, tier in cfg["guard_tiers"].items():
            if name.startswith("_"):
                continue
            lo, hi = tier["power"]
            for s in range(3000):       # 改之前 birth_mine / birth_weak / neutral_light 每几千次有一次凑不进区间
                for pool in (None, cfg["water"]["sea_species"]):
                    g = gr.roll(name, random.Random(s), pool=pool)
                    self.assertTrue(lo <= g["power"] <= hi, (name, s, g))

    def test_underground_wave_share_options(self):
        from mapgen.generator import resolve_options
        cfg = load_config()
        o = resolve_options(cfg, {"preset": "地下"})
        self.assertEqual((o["underground_share"], o["underground_share_w1"]), (0.25, 0.1))
        o = resolve_options(cfg, {"preset": "地下", "underground_share": 0.4})
        self.assertEqual((o["underground_share"], o["underground_share_w1"]), (0.4, 0.1))   # 只作用于第二、三波
        o = resolve_options(cfg, {"preset": "地下", "underground_share_w1": 0})
        self.assertEqual(o["underground_share_w1"], 0.0)
        with self.assertRaises(ValueError):
            resolve_options(cfg, {"preset": "地下", "underground_share_w1": 0.9})

    def test_auto_size_land_area_factor(self):
        from mapgen.water import auto_size
        cfg = load_config()
        self.assertEqual([auto_size(cfg, r) for r in (0.15, 0.25, 0.35, 0.5)], [97, 99, 107, 121])
        cfg["water"]["land_area_factor"] = 1.0       # 第七轮的做法（陆地面积不变）
        self.assertEqual([auto_size(cfg, r) for r in (0.25, 0.35, 0.5)], [105, 111, 127])


class UndergroundMapTests(unittest.TestCase):
    """阶段 C：地下层、洞穴、地下通道、挪到地下的内容（用 map.json 重算）。"""

    @classmethod
    def setUpClass(cls):
        cls.cfg = load_config()
        cls.maps = {name: generate(seed, options=opts) for name, seed, opts in UG_CASES}

    def test_layer_caves_and_passages(self):
        for name, m in self.maps.items():
            ug = m["underground"]
            w = m["width"]
            self.assertEqual((len(ug["terrain"]), len(ug["terrain"][0])), (w, w))
            self.assertTrue(set("".join(ug["ground"])) <= {"u", "k"}, name)
            caves = m["params"]["options"]["caves"]
            self.assertEqual(len(ug["caves"]), caves if caves % 4 == 0 else len(ug["caves"]))
            gates = [o for o in m["objects"] if o["type"] == "underground_gate"]
            self.assertEqual(len(gates), 2 * len(ug["passages"]))
            self.assertTrue(all(c["ok"] for c in m["checks"]), (name, [c for c in m["checks"] if not c["ok"]]))
            # 洞与洞之间隔着岩壁：可走的地下格连通块数 = 洞数（每个洞恰有自己的通道）
            cells = {(x, y) for y in range(w) for x in range(w) if ug["terrain"][y][x] in COST}
            seen, comps = set(), 0
            for c in sorted(cells):
                if c in seen:
                    continue
                comps += 1
                stack = [c]
                while stack:
                    x, y = stack.pop()
                    if (x, y) in seen:
                        continue
                    seen.add((x, y))
                    stack += [(x + dx, y + dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1) if (x + dx, y + dy) in cells]
            self.assertEqual(comps, len(ug["caves"]), name)

    def test_moved_content_keeps_totals_and_wave_ratio(self):
        types = self.cfg["object_types"]
        base = Counter(o["type"] for o in gen(42, symmetry="rotational")["objects"])
        for name, m in self.maps.items():
            share = m["params"]["options"]["underground_share"]
            have = Counter(o["type"] for o in m["objects"] if not o.get("island"))
            for t, n in base.items():
                self.assertEqual(have[t], n, (name, t))
            per = {}
            for o in m["objects"]:
                if o["zone_kind"] == "neutral" and types[o["type"]].get("one_time"):
                    c = per.setdefault(o["zone"], Counter())
                    c[(o["wave"], bool(o.get("level")))] += 1
            rows = {z: tuple(c[(w, True)] for w in (1, 2, 3)) for z, c in per.items()}
            self.assertEqual(len(set(rows.values())), 1, (name, rows))
            for w, n_all in ((1, 32), (2, 11), (3, 10)):
                self.assertEqual(per["Z0"][(w, True)] + per["Z0"][(w, False)], n_all, (name, w))
            # 第一波按 underground_share_w1、第二三波按 underground_share，各自四舍五入（第八轮）
            ws = m["underground"]["wave_share"]
            self.assertEqual(ws["2"], share)
            self.assertEqual(ws["1"], m["params"]["options"]["underground_share_w1"])
            want = tuple(int(round(ws[str(w)] * n_all)) for w, n_all in ((1, 32), (2, 11), (3, 10)))
            self.assertEqual(rows["Z0"], want, name)
            for o in m["objects"]:
                if o.get("formation_lineage"):
                    self.assertEqual(o["wave"], 1)
                if o.get("level"):
                    self.assertEqual(m["underground"]["terrain"][o["y"]][o["x"]], ".", (name, o["id"]))

    def test_reachable_through_tunnels_and_fair_entrances(self):
        tol = self.cfg["fairness"]["tolerance"]
        for name, m in self.maps.items():
            ts = towns(m)
            d = [dijkstra3(m, (t["x"], t["y"], 0)) for t in ts]
            for k in range(4):
                miss = [o["id"] for o in m["objects"] if (o["x"], o["y"], o.get("level", 0)) not in d[k]]
                self.assertEqual(miss, [], (name, k))
            ents = [(p["surface"][0], p["surface"][1], 0) for p in m["underground"]["passages"]]
            near = [min(d[k][e] for e in ents) for k in range(4)]
            self.assertLessEqual(ratio(near), tol + 1e-9, (name, near))
            row = next(r for r in m["fairness"]["rows"] if r["name"] == "主城→最近地下入口")
            self.assertEqual(row["values"], [round(v, 2) for v in near])


if __name__ == "__main__":
    unittest.main()
