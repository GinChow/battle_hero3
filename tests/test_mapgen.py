"""2026-11-19 · Claude：大地图随机生成器 mapgen 的可复现、对称、连通、数量预算、波次、阵图分配、中央中枢与地图尺寸校验。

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

COST = {".": 1, "=": 1, "f": 2, "h": 2}
SEEDS = (3, 42)
_CACHE = {}


def gen(seed, lineages=None, size=None):
    key = (seed, tuple(lineages or ()), size)
    if key not in _CACHE:
        _CACHE[key] = generate(seed, size=size, lineages=lineages)
    return _CACHE[key]


def rot(w, x, y, k=1):
    for _ in range(k % 4):
        x, y = w - 1 - y, x
    return x, y


def dijkstra(m, start):
    w, h = m["width"], m["height"]
    portals = {}
    for p in m["portals"]:
        a, b = map(tuple, p["ends"])
        portals[a], portals[b] = b, a
    dist = {start: 0}
    heap = [(0, start)]
    while heap:
        d, (x, y) = heapq.heappop(heap)
        if d > dist[(x, y)]:
            continue
        nxt = [((x + dx, y + dy), None) for dx in (-1, 0, 1) for dy in (-1, 0, 1) if dx or dy]
        if (x, y) in portals:
            nxt.append((portals[(x, y)], 0))
        for (nx, ny), fixed in nxt:
            if not (0 <= nx < w and 0 <= ny < h):
                continue
            c = fixed if fixed is not None else COST.get(m["terrain"][ny][nx])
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
        mine = json.loads(json.dumps(gen(42), ensure_ascii=False))
        self.assertEqual(cli, mine)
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
                                  "--out", tmp], cwd=ROOT, capture_output=True, text=True)
            self.assertEqual(out.returncode, 0, out.stderr + out.stdout)
            self.assertEqual(sorted(os.listdir(tmp)), ["seed-3-s73", "seed-42-s73"])
            self.assertFalse(os.path.exists(os.path.join(tmp, "seed-42-s73", "preview.html")))
            with open(os.path.join(tmp, "seed-42-s73", "map.json"), encoding="utf-8") as f:
                self.assertEqual(json.load(f), json.loads(json.dumps(m73, ensure_ascii=False)))

    def test_same_lineage_for_all_houses_and_free_rewards_still_generate(self):
        m = generate(5, lineages=["剑修"] * 4)
        self.assertTrue(all(c["ok"] for c in m["checks"]))
        per = Counter(o["formation_lineage"] for o in m["objects"] if o.get("formation_lineage"))
        self.assertEqual(per["剑修"], 4)
        self.assertEqual(sum(per.values()), 18)
        self.assertTrue(m["warnings"])
        cfg = load_config()
        cfg["copy_rewards"] = False
        m = generate(42, config=cfg)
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


if __name__ == "__main__":
    unittest.main()
