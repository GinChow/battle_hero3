"""2026-11-04 · Codex：验证失败保留旧音效、生成发布、版本回退及HTTP编辑契约。"""
import array
import functools
import hashlib
from http.server import ThreadingHTTPServer
import json
import math
from pathlib import Path
import shutil
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen
import wave

import skill_preview_server as server

ROOT = Path(__file__).resolve().parents[1]


class SkillAudioEditorTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.out = self.root / 'audio_assets/skill-sfx'
        self.web = self.root / 'art_assets/skill-preview'
        self.mod = self.root / 'engine/Mods/cultivation'
        source = ROOT / 'audio_assets/skill-sfx'
        catalog = server.read_json(source / 'prompts.json')
        catalog['effects'] = [e for e in catalog['effects'] if e['id'] == 'swordStorm']
        manifest = server.read_json(source / 'manifest.json')
        manifest['effects'] = [e for e in manifest['effects'] if e['id'] == 'swordStorm']
        bank = server.read_json(ROOT / 'art_assets/skill-preview/sound-manifest.json')
        bank['effects'] = {'swordStorm': bank['effects']['swordStorm']}
        for path, data in [(self.out / 'prompts.json', catalog), (self.out / 'manifest.json', manifest),
                           (self.web / 'sound-manifest.json', bank)]:
            server.replace_bytes(path, server.json_bytes(data))
        for mode in ('raw', 'wav'):
            (self.out / mode).mkdir()
            shutil.copy2(source / mode / 'swordStorm.wav', self.out / mode / 'swordStorm.wav')
        self.store = server.AudioStore(self.root)
        self.original = self.store.state()['effects']['swordStorm']
        self.original_bytes = (self.out / 'wav/swordStorm.wav').read_bytes()

    def wait_job(self, job):
        until = time.monotonic() + 8
        while time.monotonic() < until:
            status = self.store.jobs[job['id']]['status']
            if status not in ('generating', 'processing'):
                return self.store.jobs[job['id']]
            time.sleep(.01)
        self.fail('本地测试任务未在8秒内完成')

    def fake_generate(self, prompt, directory):
        directory.mkdir(parents=True, exist_ok=True)
        raw = directory / 'raw.wav'
        samples = array.array('h')
        for i in range(24000):
            value = round(5000 * math.sin(i * 2 * math.pi * 440 / 48000))
            samples.extend([value, value])
        with wave.open(str(raw), 'wb') as wav:
            wav.setparams((2, 2, 48000, 0, 'NONE', 'not compressed'))
            wav.writeframes(samples.tobytes())
        return raw, 'test-generated-request'

    def test_failed_generation_preserves_current_audio_and_prompt(self):
        with patch.object(server, 'generate', side_effect=RuntimeError('测试接口失败')):
            job = self.store.start('swordStorm', '新提示词', self.original['current'])
            self.assertEqual(self.wait_job(job)['status'], 'failed')
        self.assertEqual(self.store.state()['effects']['swordStorm'], self.original)
        self.assertEqual((self.out / 'wav/swordStorm.wav').read_bytes(), self.original_bytes)

    def test_generation_updates_consumers_and_restore_recovers_exact_version(self):
        with patch.object(server, 'generate', self.fake_generate):
            job = self.store.start('swordStorm', '清晰短促的剑鸣，不要人声。', self.original['current'])
            self.assertEqual(self.wait_job(job)['status'], 'completed')
        current = self.store.state()['effects']['swordStorm']
        self.assertEqual(current['prompt'], '清晰短促的剑鸣，不要人声。')
        self.assertEqual(len(current['versions']), 2)
        audio = (self.out / 'wav/swordStorm.wav').read_bytes()
        self.assertNotEqual(audio, self.original_bytes)
        self.assertEqual(audio, (self.web / 'assets/audio/swordStorm.wav').read_bytes())
        self.assertEqual(audio, (self.mod / 'Content/Sounds/cultivation/skills/swordStorm.wav').read_bytes())
        url = server.read_json(self.web / 'sound-manifest.json')['effects']['swordStorm']['url']
        self.assertIn(hashlib.sha256(audio).hexdigest()[:16], url)
        self.store.restore('swordStorm', self.original['current'], current['current'])
        self.assertEqual((self.out / 'wav/swordStorm.wav').read_bytes(), self.original_bytes)
        self.assertEqual(self.store.state()['effects']['swordStorm']['prompt'], self.original['prompt'])
        self.assertEqual(len(self.store.state()['effects']['swordStorm']['versions']), 2)

    def test_publish_failure_rolls_back_all_current_files(self):
        original_replace = server.replace_bytes
        failed = False

        def fail_once(path, data):
            nonlocal failed
            if path == self.web / 'sound-manifest.json' and not failed:
                failed = True
                raise OSError('测试磁盘写入失败')
            return original_replace(path, data)

        with patch.object(server, 'generate', self.fake_generate), patch.object(server, 'replace_bytes', fail_once):
            job = self.store.start('swordStorm', '测试发布失败', self.original['current'])
            self.assertEqual(self.wait_job(job)['status'], 'failed')
        self.assertEqual(self.store.state()['effects']['swordStorm'], self.original)
        self.assertEqual((self.out / 'wav/swordStorm.wav').read_bytes(), self.original_bytes)

    def test_timed_generation_publishes_and_restores_playback_origin(self):
        original_record = server.read_json(self.out / 'manifest.json')['effects'][0]
        prompt = '[0.00s: 0.25s] 起势。\n[0.25s: 0.50s] 剑刃命中。'
        with patch.object(server, 'generate', self.fake_generate):
            job = self.store.start('swordStorm', prompt, self.original['current'])
            self.assertEqual(self.wait_job(job)['status'], 'completed')
        bank = server.read_json(self.web / 'sound-manifest.json')['effects']['swordStorm']
        record = server.read_json(self.out / 'manifest.json')['effects'][0]
        self.assertEqual((bank['audioOrigin'], bank['timingMode']), ('castStart', 'timestamped'))
        self.assertEqual((record['trimStart'], record['duration']), (0, .5))
        self.assertEqual(server.read_json(self.out / 'prompts.json')['effects'][0]['duration'], .5)
        current = self.store.state()['effects']['swordStorm']['current']
        self.store.restore('swordStorm', self.original['current'], current)
        bank = server.read_json(self.web / 'sound-manifest.json')['effects']['swordStorm']
        self.assertEqual(bank['audioOrigin'], original_record.get('audioOrigin', 'impact'))
        self.assertEqual(bank['timingMode'], original_record.get('timingMode', 'trimmed'))
        self.assertEqual((self.out / 'wav/swordStorm.wav').read_bytes(), self.original_bytes)

    def test_http_returns_complete_prompt_and_rejects_empty_or_stale_edits(self):
        http = ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(server.Handler, store=self.store))
        thread = threading.Thread(target=http.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(http.server_close)
        self.addCleanup(http.shutdown)
        url = f'http://127.0.0.1:{http.server_port}'
        with urlopen(url + '/api/audio') as response:
            data = json.load(response)
        self.assertEqual(data['effects']['swordStorm']['prompt'], self.original['prompt'])
        for prompt, base, code in [('', self.original['current'], 400), ('编辑内容', 'outdated', 409),
                                   ('[1.00s: 0.50s] 剑鸣', self.original['current'], 400)]:
            request = Request(url + '/api/audio/generate', data=json.dumps({'skill':'swordStorm', 'prompt':prompt, 'baseVersion':base}).encode(), headers={'Content-Type':'application/json'})
            with self.assertRaises(HTTPError) as error:
                urlopen(request)
            self.assertEqual(error.exception.code, code)
        self.assertEqual(self.store.state()['effects']['swordStorm']['current'], self.original['current'])

    def test_inflight_generation_keeps_audio_and_prevents_duplicate_submissions(self):
        entered, release = threading.Event(), threading.Event()

        def waiting_generate(prompt, directory):
            entered.set()
            release.wait(5)
            raise RuntimeError('测试任务结束')

        with patch.object(server, 'generate', waiting_generate):
            job = self.store.start('swordStorm', '第一项生成', self.original['current'])
            self.assertTrue(entered.wait(1))
            try:
                with self.assertRaises(RuntimeError):
                    self.store.start('swordStorm', '重复提交', self.original['current'])
                with self.assertRaises(RuntimeError):
                    self.store.restore('swordStorm', self.original['current'], self.original['current'])
                self.assertEqual((self.out / 'wav/swordStorm.wav').read_bytes(), self.original_bytes)
            finally:
                release.set()
            self.assertEqual(self.wait_job(job)['status'], 'failed')


if __name__ == '__main__':
    unittest.main()
