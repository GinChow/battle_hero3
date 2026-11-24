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


class VmapSpecTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mapping = load_mapping()
        cls.m = generate(42)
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
        self.assertEqual(set(self.spec["terrainLegend"].values()), {"grass", "swamp"})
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
        cls.result = export(42, out=os.path.join(cls.tmp.name, "t.vmap"))
        cls.m = generate(42)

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
                         types["gate_guard"] + types["seal_jindan"] + types["seal_yuanying"])
        self.assertEqual(got["mine"], sum(types[t] for t in ("mine_lingshi", "mine_wood", "mine_ore", "mine_element")))
        self.assertEqual(got["seerHut"], types["bounty"])
        # 野怪 = 游荡妖兽 + 首领双巢 + 邻格守军
        self.assertEqual(got["monster"], types["wandering"] + types["boss_lair"] + s["guards_placed"])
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


if __name__ == "__main__":
    unittest.main()
