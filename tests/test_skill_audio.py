"""2026-11-04 · Codex：验证生成音效、网页与原生配置使用同一批完整PCM资源。"""
import array
import hashlib
import json
from pathlib import Path
import unittest
from urllib.parse import urlsplit
import wave

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'audio_assets/skill-sfx'
WEB = ROOT / 'art_assets/skill-preview'
MOD = ROOT / 'engine/Mods/cultivation'


class SkillAudioTests(unittest.TestCase):
    def setUp(self):
        self.manifest = json.loads((OUT / 'manifest.json').read_text())
        self.spells = json.loads((MOD / 'Content/config/spells.json').read_text())
        self.bank = json.loads((WEB / 'sound-manifest.json').read_text())

    def test_complete_generated_audio_and_exact_consumer_copies(self):
        self.assertEqual({e['id'] for e in self.manifest['effects']}, set(self.spells))
        self.assertEqual(set(self.bank['effects']), set(self.spells))
        self.assertEqual(self.manifest['model'], 'seed-audio-1.0')
        self.assertEqual(len({e['requestId'] for e in self.manifest['effects']}), 12)
        for entry in self.manifest['effects']:
            with self.subTest(skill=entry['id']):
                data = (OUT / 'wav' / (entry['id'] + '.wav')).read_bytes()
                self.assertEqual(hashlib.sha256(data).hexdigest(), entry['sha256'])
                self.assertEqual(data, (WEB / urlsplit(self.bank['effects'][entry['id']]['url']).path).read_bytes())
                self.assertEqual(data, (MOD / 'Content/Sounds' / entry['nativeResource']).read_bytes())
                self.assertEqual(self.spells[entry['id']]['sounds']['cast'], entry['nativeResource'])
                self.assertTrue((OUT / 'raw' / (entry['id'] + '.wav')).exists())

    def test_wav_levels_duration_and_no_clipping(self):
        for entry in self.manifest['effects']:
            with self.subTest(skill=entry['id']):
                with wave.open(str(OUT / 'wav' / (entry['id'] + '.wav')), 'rb') as audio:
                    self.assertEqual((audio.getnchannels(), audio.getsampwidth(), audio.getframerate()), (2, 2, 48000))
                    duration = audio.getnframes() / audio.getframerate()
                    self.assertGreater(duration, .15)
                    self.assertLessEqual(duration, 30)
                    self.assertAlmostEqual(duration, entry['duration'], places=4)
                    samples = array.array('h', audio.readframes(audio.getnframes()))
                peak = max(abs(s) for s in samples) / 32768
                self.assertGreater(peak, .001)
                self.assertLessEqual(peak, .71)
                self.assertGreater(len(set(samples)), 1000)
                self.assertEqual(entry['clippedSamples'], 0)

    def test_sound_install_does_not_change_spell_rules_or_visuals(self):
        before = json.loads((ROOT / '.codex/skill-audio/spells-before-audio.json').read_text())
        for document in (before, self.spells):
            for spell in document.values():
                spell.pop('sounds', None)
        self.assertEqual(before, self.spells)


if __name__ == '__main__':
    unittest.main()
