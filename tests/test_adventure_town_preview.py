"""2026-11-12 · Codex：检查像素解码、升级互斥与生成的本地资源引用。"""
import json
from pathlib import Path
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch
import zlib

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "art_assets/adventure-town/tools"))
import build_preview
import h3decode
from h3lod import LodIndex


def synthetic_def(fmt):
    """构造 4 像素行，覆盖所有四种 DEF 压缩与帧边距。"""
    palette = bytearray(768)
    palette[24:27] = bytes([211, 31, 19])
    palette[27:30] = bytes([12, 101, 233])
    if fmt == 0:
        pixels = bytes([8, 9, 8, 9])
    elif fmt == 1:
        pixels = struct.pack("<I", 4) + bytes([255, 3, 8, 9, 8, 9])
    elif fmt == 2:
        pixels = struct.pack("<H", 2) + bytes([227, 8, 9, 8, 9])
    else:
        # 格式3每32像素块一个偏移；这里完整块便于对照源码。
        pixels = struct.pack("<H", 2) + bytes([255]) + bytes([8, 9] * 16)
    width = 32 if fmt == 3 else 4
    offset = 16 + 768 + 16 + 13 + 4
    header = struct.pack("<4I", 0x47, width + 2, 3, 1)
    group = struct.pack("<4I", 0, 1, 0, 0) + b"frame.pcx\0\0\0\0" + struct.pack("<I", offset)
    frame = struct.pack("<8I", len(pixels) + 32, fmt, width + 2, 3, width, 1, 1, 1)
    return header + palette + group + frame + pixels


class DecoderTests(unittest.TestCase):
    def test_pcx_bgr_and_palette_color_key(self):
        raw = struct.pack("<III", 6, 2, 1) + bytes([10, 20, 30, 40, 50, 60])
        frame = h3decode.decode_frame(h3decode.parse(raw, "sample.pcx"))
        self.assertEqual(frame["rgba"], bytes([30, 20, 10, 255, 60, 50, 40, 255]))
        palette = bytearray(768)
        palette[:6] = bytes([190, 20, 10, 0, 255, 255])
        raw = struct.pack("<III", 2, 2, 1) + bytes([0, 1]) + palette
        frame = h3decode.decode_frame(h3decode.parse(raw, "sample.pcx"))
        self.assertEqual(frame["rgba"], bytes([190, 20, 10, 255, 0, 0, 0, 0]))

    def test_all_def_compression_formats_preserve_canvas_margins(self):
        for fmt in range(4):
            with self.subTest(fmt=fmt):
                resource = h3decode.parse(synthetic_def(fmt), "test.def")
                frame = h3decode.decode_frame(resource, 0, 0)
                width, height, rgba = h3decode.canvas_rgba(frame)
                self.assertEqual((width, height), (34 if fmt == 3 else 6, 3))
                self.assertEqual(rgba[:width * 4], bytes(width * 4))
                self.assertEqual(rgba[(width + 1) * 4:(width + 3) * 4],
                                 bytes([211, 31, 19, 255, 12, 101, 233, 255]))

    def test_png_roundtrip_scanlines(self):
        pixels = bytes([255, 0, 0, 255, 0, 0, 0, 0])
        png = h3decode.png_bytes(2, 1, pixels)
        self.assertEqual(png[:8], b"\x89PNG\r\n\x1a\n")
        cursor, compressed = 8, bytearray()
        while cursor < len(png):
            size = struct.unpack_from(">I", png, cursor)[0]
            kind, payload = png[cursor + 4:cursor + 8], png[cursor + 8:cursor + 8 + size]
            crc = struct.unpack_from(">I", png, cursor + 8 + size)[0]
            self.assertEqual(crc, zlib.crc32(kind + payload) & 0xffffffff)
            if kind == b"IDAT":
                compressed.extend(payload)
            cursor += size + 12
        self.assertEqual(zlib.decompress(compressed), b"\0" + pixels)


class PreviewTests(unittest.TestCase):
    def test_frame_ref_exports_requested_frame_for_thumbnail_only_resource(self):
        source = synthetic_def(0)
        original_offset = 817
        first = source[original_offset:]
        second = first[:-4] + bytes([9, 8, 9, 8])
        new_offset = 834
        group = (struct.pack("<4I", 0, 2, 0, 0) + b"frame.pcx\0\0\0\0" * 2
                 + struct.pack("<2I", new_offset, new_offset + len(first)))
        raw = source[:784] + group + first + second

        class Index:
            def read(self, _entry):
                return raw

        exporter = build_preview.Exporter(Index())
        with tempfile.TemporaryDirectory() as temporary, patch.object(build_preview, "OUT", Path(temporary)):
            exporter.export_one("SELECT.DEF", {"entry": None, "full": False, "refs": {(0, 1)}})
            asset = exporter.assets["SELECT.DEF"]
            self.assertEqual(asset["exportedFrames"], 2)
            self.assertEqual(set(asset["framePaths"]), {"0:0", "0:1"})
            self.assertNotEqual(asset["framePaths"]["0:0"], asset["framePaths"]["0:1"])
            self.assertTrue(all((Path(temporary) / path).is_file() for path in asset["framePaths"].values()))

    def test_highest_stage_uses_candidate_set_and_keeps_decorations(self):
        definitions = {"first": {}, "second": {"upgrades": "first"},
                       "third": {"upgrades": "second"}, "extra": {"requires": ["third"]}}
        self.assertEqual(build_preview.highest_stages(["first", "second", "extra"], definitions),
                         {"second", "extra"})

    def test_alpha_runs_ignore_shadow_and_preserve_exact_hit_edges(self):
        rgba = bytes([0, 0, 0, 0, 0, 0, 0, 64, 1, 1, 1, 255, 1, 1, 1, 255])
        self.assertEqual(build_preview.alpha_runs(4, 1, rgba), [[2, 4]])

    def test_built_manifest_matches_rows_and_all_frame_files_exist(self):
        preview = ROOT / "art_assets/adventure-town/preview"
        text = (preview / "data.js").read_text()
        data = json.loads(text.removeprefix("window.PREVIEW_DATA = ").strip().removesuffix(";"))
        original = json.loads((preview.parent / "replacement-table.json").read_text())["rows"]
        self.assertEqual([r["id"] for r in data["rows"]], [r["id"] for r in original])
        self.assertFalse(data["summary"]["decodeFailures"])
        for asset in data["assets"].values():
            for group in asset["groups"]:
                for frame in group["frames"]:
                    self.assertTrue((preview / frame["path"]).is_file(), frame["path"])
        for town in data["towns"]:
            self.assertEqual(town["name"], build_preview.TOWN_NAMES[town["id"]])
            self.assertEqual(town["retainedCount"], sum(s["kept"] for s in town["structures"]))
            visible = [s for s in town["structures"] if s["visibleKept"]]
            self.assertTrue(visible)
            self.assertTrue(all(s["kept"] and s["image"] and s["hitRows"] and s["designNames"] for s in visible))
            self.assertTrue((preview / town["background"]).is_file())


class DesignCatalogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = json.loads((ROOT / "art_assets/adventure-town/design-catalog.json").read_text())["items"]
        cls.index = LodIndex()

    def test_all_design_entries_have_stable_ids_sources_and_required_fields(self):
        fields = {"id", "section", "group", "name", "level", "designRef", "summary", "count", "zone", "batch", "refs", "status", "note"}
        self.assertEqual(len(self.catalog), len({item["id"] for item in self.catalog}))
        for item in self.catalog:
            with self.subTest(id=item["id"]):
                self.assertFalse(fields - item.keys())
                self.assertTrue(item["designRef"].strip())
                self.assertIn(item["status"], {"改绘原版", "需新做"})
                self.assertIn(item["batch"], {"首期", "二期", "三期", "不做"})

    def test_v03_has_exactly_37_building_states_and_9_resources(self):
        buildings = [item for item in self.catalog if item["section"] == "城镇建筑"]
        resources = [item for item in self.catalog if item["section"] == "资源"]
        self.assertEqual(len(buildings), 37)
        self.assertEqual({item["name"] for item in resources}, {"灵石", "灵木", "灵矿", "庚金", "灵乳", "玄冥汞", "赤炎晶", "息壤", "陨铁"})
        self.assertTrue(all("傀儡工坊" not in item["name"] for item in buildings))
        self.assertTrue(all(item.get("prerequisite") is not None and item["summary"] for item in buildings))
        self.assertTrue(all(item["batch"] == "首期" for item in buildings + resources))
        self.assertEqual(sum(item["status"] == "需新做" for item in buildings), 19)

    def test_every_reference_resolves_and_optional_frame_is_real(self):
        metadata = {}
        for item in self.catalog:
            for ref in item["refs"]:
                with self.subTest(id=item["id"], resource=ref["resource"]):
                    entry = self.index.find(ref["resource"])
                    if entry is None:
                        self.assertTrue(ref.get("unavailableReason"), "缺失资源必须注明原因")
                        continue
                    if ref.get("frameRef"):
                        name = entry[1]
                        if name not in metadata:
                            metadata[name] = h3decode.parse(self.index.read(entry), name)
                        group_id, frame_index = map(int, ref["frameRef"].split(":"))
                        group = next(g for g in metadata[name]["groups"] if g["id"] == group_id)
                        self.assertLess(frame_index, len(group["frames"]))
                        self.assertGreaterEqual(frame_index, 0)

    def test_resource_frame_order_matches_original_resource_ids(self):
        expected = {"灵木": 0, "玄冥汞": 1, "灵矿": 2, "赤炎晶": 3, "庚金": 4, "灵乳": 5, "灵石": 6}
        for item in self.catalog:
            if item["section"] != "资源":
                continue
            if item["name"] not in expected:
                self.assertEqual(item["refs"], [])
                self.assertEqual(item["status"], "需新做")
                continue
            for ref in item["refs"]:
                if ref["resource"] in {"SMALRES.DEF", "RESOURCE.DEF", "RESOUR82.DEF"}:
                    self.assertEqual(ref["frameRef"], "0:" + str(expected[item["name"]]))

    def test_generated_catalog_exports_every_reference_and_thumbnail(self):
        preview = ROOT / "art_assets/adventure-town/preview"
        raw = (preview / "data.js").read_text().removeprefix("window.PREVIEW_DATA = ").strip().removesuffix(";")
        data = json.loads(raw)
        self.assertEqual([item["id"] for item in data["catalog"]], [item["id"] for item in self.catalog])
        for item in data["catalog"]:
            for ref in item["refs"]:
                if ref.get("error"):
                    self.assertIsNone(ref["thumb"])
                else:
                    self.assertTrue((preview / ref["thumb"]).is_file())
                    asset = data["assets"][ref["asset"]]
                    if item["section"] != "不做":
                        self.assertEqual(asset["exportedFrames"], asset["totalFrames"])


if __name__ == "__main__":
    unittest.main()
