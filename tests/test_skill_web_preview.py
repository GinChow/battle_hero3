"""2026-11-04 · Codex：验证网页预演完整覆盖现有技能并保留裁剪帧坐标。"""
import json
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
PREVIEW = ROOT / 'art_assets/skill-preview'
CONTENT = ROOT / 'engine/Mods/cultivation/Content'


class SkillWebPreviewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = json.loads((PREVIEW / 'manifest.json').read_text())

    def test_rich_effects_preserve_source_order_and_resolve_every_frame(self):
        from PIL import Image
        effects = json.loads((PREVIEW / 'rich-effects.json').read_text())['effects']
        self.assertEqual(len(effects), 24)
        for key, effect in effects.items():
            with self.subTest(effect=key):
                source = effect['source']
                first, last = source['retainedRange']
                self.assertEqual(len(effect['frames']), last - first + 1)
                self.assertGreater(len(effect['frames']), 20)
                self.assertLess(last, source['sourceFrameCount'])
                self.assertTrue(Path(source['directory']).is_dir())
                self.assertEqual(len(source['sha256']), 64)
                for index, path in enumerate(effect['frames']):
                    self.assertEqual(Path(path).stem, f'{index:03d}')
                    with Image.open(PREVIEW / path) as frame:
                        self.assertEqual(list(frame.size), effect['size'])
                        self.assertIn(frame.mode, ('RGB', 'RGBA'))

    def test_all_four_heroes_and_active_skills_have_complete_assets(self):
        self.assertEqual({x['id'] for x in self.data['heroes']}, {'sword', 'body', 'demon', 'talisman'})
        spells = json.loads((CONTENT / 'config/spells.json').read_text())
        active = set(spells) - {'formationTrigger'}
        self.assertEqual(set(self.data['skills']), active)
        self.assertEqual({skill for hero in self.data['heroes'] for skill in hero['skills']}, active)
        for actor in self.data['actors'].values():
            for frames in actor['groups'].values():
                for frame in frames:
                    asset = actor['frames'][frame]
                    self.assertTrue((PREVIEW / asset['url']).is_file(), asset['url'])
        for effect in self.data['effects'].values():
            self.assertGreater(len(effect['frames']), 1)
            for url in effect['frames']:
                self.assertTrue((PREVIEW / url).is_file(), url)

    def test_original_cast_frames_and_logical_offsets_are_preserved(self):
        for hero in self.data['heroes']:
            name = hero['actor']
            actor = self.data['actors'][name]
            original = json.loads((CONTENT / f'Sprites/cultivation/wuxia/{name}.json').read_text())
            cast = next(x['frames'] for x in original['sequences'] if x['group'] == 31)
            self.assertEqual(actor['groups']['cast'], cast)
            origins = {x['file']: x['margins'] for x in original['images']}
            for frame in cast:
                asset = actor['frames'][frame]
                self.assertEqual((asset['x'], asset['y']), (origins[frame]['left'], origins[frame]['top']))
                source = CONTENT / 'Sprites2x' / original['basepath'] / frame
                self.assertEqual(source.read_bytes(), (PREVIEW / asset['url']).read_bytes())


if __name__ == '__main__':
    unittest.main()
