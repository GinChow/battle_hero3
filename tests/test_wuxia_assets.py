"""2026-11-01 · Codex：检查武侠兵种的可部署资源及完整动作契约。"""
import json
from pathlib import Path
import struct
import unittest


ROOT = Path(__file__).resolve().parents[1]
CONTENT = ROOT / "engine/Mods/cultivation/Content"


class WuxiaAssetTests(unittest.TestCase):
    def test_hero_bodies_have_non_idle_cast_sequences_in_every_direction(self):
        creatures = json.loads((CONTENT / 'config/creatures.json').read_text())
        manifest = json.loads((CONTENT.parent / 'wuxia-art.json').read_text())
        for actor in manifest['characters']:
            if not actor.get('school'):
                continue
            graphics = creatures[actor['creature']]['graphics']
            animation = graphics['animation']
            config = json.loads((CONTENT / 'Sprites' / (animation + '.json')).read_text())
            groups = {sequence['group']: sequence['frames'] for sequence in config['sequences']}
            for group in (30, 31, 32):
                with self.subTest(actor=actor['id'], group=group):
                    frames = groups[group]
                    self.assertGreater(len(frames), 1)
                    self.assertNotEqual(frames, groups[1])
                    self.assertLessEqual(len(frames) / graphics['animationTime']['frameRate'], 4)
                    for density in ('Sprites', 'Sprites2x', 'Sprites3x'):
                        images = [(CONTENT / density / config['basepath'] / frame).read_bytes() for frame in frames]
                        self.assertGreater(len(set(images)), 1)

    def test_active_marker_sequence_is_complete_and_animated(self):
        manifest = json.loads((CONTENT.parent / "active-unit-art.json").read_text())
        data = json.loads((CONTENT / "Sprites/cultivation/active-unit.json").read_text())
        self.assertEqual(manifest["fps"], 15)
        self.assertEqual(len(data["sequences"]), 1)
        sequence = data["sequences"][0]
        self.assertEqual(sequence["group"], 0)
        self.assertEqual(len(sequence["frames"]), manifest["exportedFrames"])
        images = []
        for frame in sequence["frames"]:
            path = CONTENT / "Sprites" / data["basepath"] / frame
            self.assert_png_size(path, tuple(manifest["frameSize"]))
            images.append(path.read_bytes())
        self.assertGreater(len(set(images)), 1)

    def test_creatures_resolve_complete_animation_groups_and_portraits(self):
        creatures = json.loads((CONTENT / "config/creatures.json").read_text())
        manifest = json.loads((CONTENT.parent / "wuxia-art.json").read_text())
        for entry in manifest["characters"]:
            with self.subTest(creature=entry["creature"]):
                graphics = creatures[entry["creature"]]["graphics"]
                for creature in entry.get("creatures", [entry["creature"]]):
                    self.assertEqual(creatures[creature]["graphics"], graphics)
                animation = CONTENT / "Sprites" / (graphics["animation"] + ".json")
                data = json.loads(animation.read_text())
                groups = {seq["group"]: seq["frames"] for seq in data["sequences"]}
                rate = graphics["animationTime"]["frameRate"]
                self.assertEqual(rate, entry["framesPerSecond"])
                self.assertEqual(graphics["animationTime"]["idle"], rate)
                self.assertEqual(graphics["animationTime"]["walk"], 1.0)
                for group in (0, 1, 2, 3, 4, 5, 11, 12, 13, 18):
                    self.assertAlmostEqual(
                        len(groups[group]) / rate,
                        entry["referenceGroupFrames"][str(group)] / entry["referenceFrameRate"],
                        delta=0.5 / rate + 1e-9,
                    )
                for sequence in data["sequences"]:
                    self.assertFalse(sequence.get("generateShadow", 0))
                    self.assertFalse(sequence.get("generateOverlay", 0))
                self.assertTrue({0, 1, 2, 3, 4, 5, 7, 8, 11, 12, 13, 18, 22}.issubset(groups))
                for group in (0, 2, 3, 5, 12):
                    self.assertGreater(len(set(groups[group])), 1)
                self.assertEqual(groups[5][-1], groups[22][0])
                for frame in {f for sequence in groups.values() for f in sequence}:
                    file = CONTENT / "Sprites" / data["basepath"] / frame
                    size = self.assert_frame_geometry(data, frame, file)
                    for layer in ("SHADOW", "OVERLAY"):
                        self.assert_png_size(file.with_stem(file.stem + "-" + layer), size)
                for field, size in (("iconSmall", (32, 32)), ("iconLarge", (58, 64))):
                    self.assert_png_size(CONTENT / "Sprites" / graphics[field], size)

    def test_hero_portraits_and_battle_phases_cover_all_schools(self):
        heroes = json.loads((CONTENT / "config/heroes.json").read_text())
        for school in ("sword", "body", "demon", "talisman"):
            with self.subTest(school=school):
                hero = heroes[school + "Master"]
                self.assertEqual(hero["battleAnimationFrameRate"], 15)
                data = json.loads((CONTENT / "Sprites" / (hero["battleImage"] + ".json")).read_text())
                groups = {s["group"]: s["frames"] for s in data["sequences"]}
                self.assertEqual(set(groups), {0, 1, 2, 3, 4})
                self.assertEqual(len(groups[4]) / hero["battleAnimationFrameRate"], 0.8)
                for frame in {f for frames in groups.values() for f in frames}:
                    file = CONTENT / "Sprites" / data["basepath"] / frame
                    size = self.assert_frame_geometry(data, frame, file)
                    self.assert_png_size(file.with_stem(file.stem + "-SHADOW"), size)
                for kind, size in (("small", (48, 32)), ("large", (58, 64))):
                    self.assert_png_size(CONTENT / "Sprites" / hero["images"][kind], size)

    def assert_frame_geometry(self, data, frame, file):
        self.assertEqual((data['width'], data['height']), (450, 400))
        entries = [entry for entry in data['images'] if entry['file'] == frame]
        self.assertTrue(entries, frame)
        margin = entries[0]['margins']
        self.assertTrue(all(entry['margins'] == margin for entry in entries))
        size = struct.unpack('>II', file.read_bytes()[16:24])
        self.assertGreater(size[0], 0)
        self.assertGreater(size[1], 0)
        self.assertGreaterEqual(margin['left'], 0)
        self.assertGreaterEqual(margin['top'], 0)
        self.assertLessEqual(margin['left'] + size[0], 450)
        self.assertLessEqual(margin['top'] + size[1], 400)
        self.assertLess(size[0] * size[1], 450 * 400)
        self.assert_png_size(file, size)
        return size

    def test_compact_frames_keep_shared_layer_origins_and_two_density_sizes(self):
        for path in (CONTENT / 'Sprites/cultivation/wuxia').glob('*.json'):
            data = json.loads(path.read_text())
            medium = json.loads((CONTENT / 'Sprites2x/cultivation/wuxia' / path.name).read_text())
            self.assertEqual(data, medium)
            self.assertEqual(data['maxScale'], 2)
            entries = {(entry['group'], entry['frame']): entry for entry in data['images']}
            self.assertEqual(len(entries), sum(len(seq['frames']) for seq in data['sequences']))
            for seq in data['sequences']:
                for index, frame in enumerate(seq['frames']):
                    self.assertEqual(entries[seq['group'], index]['file'], frame)
            for frame in {entry['file'] for entry in entries.values()}:
                file = CONTENT / 'Sprites' / data['basepath'] / frame
                size = self.assert_frame_geometry(data, frame, file)
                for layer in ('', '-SHADOW', '-OVERLAY'):
                    relative = Path(frame).with_stem(Path(frame).stem + layer)
                    self.assert_png_size(CONTENT / 'Sprites' / data['basepath'] / relative, size)
                    self.assert_png_size(CONTENT / 'Sprites2x' / data['basepath'] / relative,
                                         (size[0] * 2, size[1] * 2))

    def assert_png_size(self, file, size):
        raw = file.read_bytes()
        self.assertEqual(raw[:8], b"\x89PNG\r\n\x1a\n", str(file))
        self.assertEqual(struct.unpack(">II", raw[16:24]), size, str(file))
        self.assertEqual(raw[25], 6, str(file))


if __name__ == "__main__":
    unittest.main()
