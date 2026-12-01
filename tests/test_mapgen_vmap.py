"""2026-11-21 · Claude：mapgen → VCMI .vmap 导出器的校验。

纯 Python 部分（映射表覆盖、导出规格）总是运行；建图和引擎读回需要已构建的 VCMI（build-sdl3），
没有时跳过。
"""
import json
import os
import re
import sys
import tempfile
import unittest
import zipfile
from collections import Counter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from mapgen import generate, load_config  # noqa: E402
from mapgen import vcmi_tool  # noqa: E402
from mapgen.export_vmap import Exporter, export, load_mapping  # noqa: E402

HAVE_ENGINE = os.path.exists(os.path.join(vcmi_tool.build_dir(), "bin", "libvcmi.dylib")) and \
    os.path.exists(os.path.join(os.path.expanduser("~"), "Library", "Application Support", "vcmi", "Data"))


def read_vmap(path):
    with zipfile.ZipFile(path) as z:
        names = set(z.namelist())
        load = lambda n: json.loads(re.sub(r"//[^\n]*", "", z.read(n).decode("utf-8")))
        return names, load("header.json"), load("objects.json"), load("surface_terrain.json")


# 全陆地（水面、渡口、地下的导出另有测试）
LAND = {"water_ratio": 0}


class VmapSpecTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mapping = load_mapping()
        cls.m = generate(42, options=LAND)
        cls.spec = Exporter(cls.m, cls.mapping).spec(42)

    def test_every_mapgen_type_has_a_mapping(self):
        types = set(load_config()["object_types"])
        self.assertEqual(types - set(self.mapping["objects"]), set())
        self.assertEqual(set(self.mapping["order"]), types)
        for t in types:
            self.assertTrue(self.mapping["objects"][t]["candidates"], t)

    def test_spec_covers_all_objects_and_terrain(self):
        w = self.m["width"]
        self.assertEqual(self.spec["size"], w)
        self.assertEqual(len(self.spec["terrain"]), w)
        self.assertTrue(all(len(r) == w for r in self.spec["terrain"]))
        # 第七轮：按地表层写五行地表（草地、泥土、熔岩、沙、雪、沼泽、荒地），河道为水，浅滩画河流
        used = {self.spec["terrainLegend"][ch] for row in self.spec["terrain"] for ch in row}
        self.assertTrue(used <= set(self.mapping["terrain"]["ground"].values()), used)
        self.assertGreaterEqual(len(used), 3)
        g2n = self.mapping["terrain"]["ground"]
        for y in (0, w // 2, w - 1):
            self.assertEqual([self.spec["terrainLegend"][ch] for ch in self.spec["terrain"][y]],
                             [g2n[ch] for ch in self.m["ground"][y]])
        rivers = {tuple(c) for c in self.spec["rivers"]}
        fords = {(x, y) for y in range(w) for x in range(w) if self.m["terrain"][y][x] == "%"}
        self.assertTrue(fords <= rivers)
        # 浅滩两侧加宽的格都是紧挨浅滩的河道格（VCMI 会把两格宽的陆桥改回水，导出时加宽）
        for x, y in rivers - fords:
            self.assertEqual(self.m["terrain"][y][x], "~")
            self.assertTrue(any(abs(x - fx) <= 1 and abs(y - fy) <= 1 for fx, fy in fords))
        mountains = {(x, y) for y in range(w) for x in range(w) if self.m["terrain"][y][x] == "^"}
        self.assertTrue(mountains <= {tuple(c) for c in self.spec["obstacleCells"]})
        self.assertEqual(len(self.spec["objects"]), len(self.m["objects"]))
        cells = {tuple(e["cell"]) for e in self.spec["objects"]}
        obst = {tuple(c) for c in self.spec["obstacleCells"]}
        self.assertFalse(cells & obst, "物件格不能在障碍格上")
        for e in self.spec["objects"]:
            x, y = e["cell"]
            self.assertTrue(0 <= x < w and 0 <= y < w)
            self.assertTrue(e["candidates"])
            for c in e["candidates"]:
                self.assertFalse(c["type"].startswith("@") or c["subtype"].startswith("@"), e)
        self.assertEqual(len(self.spec["players"]), 4)
        self.assertEqual(sorted(p["faction"] for p in self.spec["players"]),
                         sorted(["rampart", "castle", "tower", "necropolis"]))
        # 关隘（关口、禁制）两侧都要能进
        for e in self.spec["objects"]:
            if e["id"].split("-")[1] in ("gate_guard", "seal_jindan", "seal_yuanying"):
                self.assertEqual(len(e["needVisit"]), 2, e["id"])
        # 传送阵成对同一子类型
        mono = Counter(c["candidates"][0]["subtype"] for c in self.spec["objects"] if c["candidates"][0]["type"] == "monolithTwoWay")
        self.assertEqual(sorted(mono.values()), [2, 2, 2, 2])

    def test_guard_conversion(self):
        ex = Exporter(self.m, self.mapping)
        k = self.mapping["creatures"]["power_to_ai_value"]
        self.assertGreater(k, 0)
        for o in self.m["objects"]:
            if o.get("guard") and o["guard"].get("units"):
                g = ex.monster_for(o["guard"])
                self.assertGreaterEqual(g["power"], o["guard"]["power"])
                self.assertIn(g["creature"], sum(self.mapping["creatures"]["by_class"].values(), []))


@unittest.skipUnless(HAVE_ENGINE, "需要已构建的 VCMI（build-sdl3）和原版数据")
class VmapEngineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.result = export(42, out=os.path.join(cls.tmp.name, "t.vmap"), options=LAND)
        cls.m = generate(42, options=LAND)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_archive_is_complete_and_parses(self):
        names, header, objects, terrain = read_vmap(self.result["vmap"])
        self.assertEqual(names, {"header.json", "objects.json", "surface_terrain.json"})
        surf = header["mapLevels"]["surface"]
        self.assertEqual((surf["width"], surf["height"]), (97, 97))
        self.assertEqual(len(header["mapLevels"]), 1)
        self.assertEqual(len(terrain), 97)
        self.assertTrue(all(len(r) == 97 for r in terrain))
        self.assertEqual(sorted(header["players"]), sorted(["red", "blue", "tan", "green"]))
        for p in header["players"].values():
            self.assertEqual(p["canPlay"], "PlayerOrAI")
            self.assertTrue(p["mainTown"]["generateHero"])
        for o in objects:
            self.assertTrue(0 <= o["x"] < 97 and 0 <= o["y"] < 97, o.get("instanceName"))
        self.assertIn("mapgen", json.dumps(header["description"], ensure_ascii=False))

    def test_every_mapgen_object_is_placed_and_counts_match(self):
        s = self.result["summary"]
        self.assertEqual(s["failed"], [])
        self.assertEqual(s["placed"], len(self.m["objects"]))
        _, _, objects, _ = read_vmap(self.result["vmap"])
        got = Counter(o["type"] for o in objects)
        types = Counter(o["type"] for o in self.m["objects"])
        self.assertEqual(got["town"], types["town"] + types["city_site"])
        self.assertEqual(got["monolithTwoWay"], types["portal"])
        self.assertEqual(got["garrisonHorizontal"] + got["garrisonVertical"],
                         types["gate_guard"] + types["seal_jindan"] + types["seal_yuanying"] - s["gate_guard_as_monster"])
        self.assertEqual(got["mine"], sum(types[t] for t in ("mine_lingshi", "mine_wood", "mine_ore", "mine_element")))
        self.assertEqual(got["seerHut"], types["bounty"])
        # 野怪 = 游荡妖兽 + 首领双巢 + 邻格守军
        self.assertEqual(got["monster"], types["wandering"] + types["boss_lair"] + s["guards_placed"] + s["gate_guard_as_monster"])
        non_obstacle = sum(v for k, v in got.items() if not any(o["type"] == k and o["subtype"] == "object" for o in objects))
        self.assertEqual(non_obstacle, s["placed"] + s["guards_placed"])
        self.assertEqual(s["uncovered_rock_cells"], 0)

    def test_engine_loads_map_and_every_town_reaches_everything(self):
        c = self.result["check"]
        self.assertEqual((c["width"], c["height"], c["levels"]), (97, 97, 1))
        self.assertEqual(self.result["check_problems"], [])
        self.assertEqual(len(c["players"]), 4)
        for p in c["players"]:
            self.assertTrue(p["hasMainTown"] and p["generateHero"], p)
            self.assertEqual(p["reachable"], p["visitableObjects"], p)


@unittest.skipUnless(HAVE_ENGINE, "需要已构建的 VCMI（build-sdl3）和原版数据")
class VmapWaterUndergroundTests(unittest.TestCase):
    """第七轮：水面 + 渡口（船坞配船）+ 地下层（两层地图、地下通道成对）的导出与引擎读回。"""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.result = export(1, out=os.path.join(cls.tmp.name, "ug.vmap"), options={"preset": "地下"})
        cls.m = generate(1, options={"preset": "地下"})

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_two_levels_boats_and_gate_pairs(self):
        s, c = self.result["summary"], self.result["check"]
        self.assertEqual(s["failed"], [])
        self.assertEqual(s["placed"], len(self.m["objects"]))
        self.assertEqual(c["levels"], 2)
        self.assertEqual(self.result["check_problems"], [])
        ferries = sum(1 for o in self.m["objects"] if o["type"] == "ferry")
        self.assertEqual(s["shipyards"] + s["ferry_boat_only"], ferries)
        self.assertEqual(s["boats"], ferries)
        self.assertEqual(s["subterranean_gates"], 2 * len(self.m["underground"]["passages"]))
        self.assertGreaterEqual(s["underground_placed"], sum(1 for o in self.m["objects"] if o.get("level")))
        # 引擎开局时的通道配对（每个地表通道配最近的地下通道）与 mapgen 设计的配对一致
        self.assertEqual(len(c["gatePairs"]), len(self.m["underground"]["passages"]))
        self.assertEqual(self.result["gate_pair_mismatch"], [])
        # 第十轮：河道导出成陆地 + 障碍物，读回后不可走；mapgen 同片水域的渡口在引擎里也同片；每家港口都能靠岸
        sc = self.result["sea_check"]
        self.assertTrue(sc["ok"], sc)
        self.assertEqual(sc["river_open"], [])
        self.assertEqual(sc["vcmi_seas"], len(self.m["water"]["seas"]))
        self.assertTrue(sc["port_landing"] and all(sc["port_landing"].values()), sc["port_landing"])
        names, header, objects, terrain = read_vmap(self.result["vmap"])
        self.assertIn("underground_terrain.json", names)
        self.assertEqual(sum(1 for o in objects if o["type"] == "boat"), ferries)

    def test_everything_reachable_by_land_boat_and_tunnel(self):
        for p in self.result["check"]["players"]:
            self.assertTrue(p["hasMainTown"] and p["generateHero"], p)
            self.assertEqual(p["reachable"], p["visitableObjects"], p)


if __name__ == "__main__":
    unittest.main()
