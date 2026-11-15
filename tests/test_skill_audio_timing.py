"""2026-11-05 · Codex：验证分段提示词与音频时间轴保持同步。"""
import array
import math
from pathlib import Path
import shutil
import tempfile
import unittest
import wave

import skill_audio


class PromptTimingTests(unittest.TestCase):
    def test_plain_prompt_has_no_timing(self):
        for prompt in ('', '连续三次剑鸣，随后爆发。', '[金属质感] 连续 3 次命中，持续约 2 秒。'):
            with self.subTest(prompt=prompt):
                self.assertIsNone(skill_audio.prompt_timing(prompt))

    def test_timestamps_accept_spaces_case_and_unsorted_layers(self):
        prompt = ('[ 1.20 S :\n 2.00 s ] 最后一轮飞剑。\n'
                  '[0.00s: 0.30s] 蓄力；[ 0.30s : 1.20S ] 连续命中。')
        self.assertEqual(skill_audio.prompt_timing(prompt), {
            'origin': 'castStart',
            'requestedDuration': 2.0,
            'segments': [
                {'start': 1.2, 'end': 2.0},
                {'start': 0.0, 'end': 0.3},
                {'start': 0.3, 'end': 1.2},
            ],
        })

    def test_overlapping_and_same_start_layers_are_valid(self):
        timing = skill_audio.prompt_timing(
            '[0s: 2s] 风声。[0s: 1s] 剑鸣。[0.5s: 1.5s] 金属碰撞。[29s: 30s] 尾音。')
        self.assertEqual(timing['requestedDuration'], 30.0)
        self.assertEqual(len(timing['segments']), 4)
        self.assertEqual(timing['segments'][1], {'start': 0.0, 'end': 1.0})

    def test_invalid_time_ranges_are_rejected(self):
        for prompt in ('[1s: 1s]', '[2s: 1s]', '[-0.1s: 1s]', '[0s: 30.01s]'):
            with self.subTest(prompt=prompt), self.assertRaises(ValueError):
                skill_audio.prompt_timing(prompt)

    def test_malformed_numeric_time_markers_are_rejected(self):
        for prompt in ('[0.1s - 0.4s]', '[0.1: 0.4]', '[0.1s: x]',
                       '[0s: 1s] 剑鸣。[1.2s, 2s] 命中。'):
            with self.subTest(prompt=prompt), self.assertRaises(ValueError):
                skill_audio.prompt_timing(prompt)


@unittest.skipUnless(shutil.which('ffmpeg'), '音频处理测试需要本地 ffmpeg')
class PreparedAudioTimingTests(unittest.TestCase):
    rate = 48000

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.raw = self.root / 'raw.wav'
        self.target = self.root / 'prepared.wav'

    def write_audio(self, duration, bursts):
        """生成已知起止点和频率的 PCM，避免依赖远程音效生成接口。"""
        samples = array.array('h', [0]) * (round(duration * self.rate) * 2)
        for start, end, frequency in bursts:
            for frame in range(round(start * self.rate), round(end * self.rate)):
                value = round(5000 * math.sin(2 * math.pi * frequency * frame / self.rate))
                samples[frame * 2] = value
                samples[frame * 2 + 1] = value
        with wave.open(str(self.raw), 'wb') as audio:
            audio.setparams((2, 2, self.rate, 0, 'NONE', 'not compressed'))
            audio.writeframes(samples.tobytes())
        return samples[::2]

    def read_output(self, expected_duration):
        with wave.open(str(self.target), 'rb') as audio:
            self.assertEqual(audio.getnchannels(), 2)
            self.assertEqual(audio.getsampwidth(), 2)
            self.assertEqual(audio.getframerate(), self.rate)
            self.assertEqual(audio.getnframes(), round(expected_duration * self.rate))
            stereo = array.array('h', audio.readframes(audio.getnframes()))
        self.assertEqual(stereo[::2], stereo[1::2])
        return stereo[::2]

    def assert_silent(self, samples, start, end):
        self.assertTrue(all(value == 0 for value in samples[
            round(start * self.rate):round(end * self.rate)]))

    def test_timestamped_audio_preserves_onsets_internal_gap_and_waveform(self):
        source = self.write_audio(2.0, [(0.35, 0.60, 440), (1.25, 1.55, 880)])
        result = skill_audio.prepare(
            self.raw, self.target, 'swordStorm',
            '[0.00s: 0.35s] 安静蓄力。[0.35s: 0.60s] 剑鸣。'
            '[1.25s: 1.55s] 再次命中。[1.55s: 2.00s] 余韵。')
        self.assertEqual(result['audioOrigin'], 'castStart')
        self.assertEqual(result['timingMode'], 'timestamped')
        self.assertEqual(result['trimStart'], 0)
        self.assertEqual(result['requestedDuration'], 2.0)
        self.assertEqual(result['duration'], 2.0)
        output = self.read_output(2.0)
        self.assert_silent(output, 0, 0.35)
        self.assert_silent(output, 0.60, 1.25)
        self.assert_silent(output, 1.55, 2.0)
        for start, end in ((0.35, 0.60), (1.25, 1.55)):
            first = next(i for i in range(round(start * self.rate), round(end * self.rate))
                         if abs(output[i]) > 100)
            self.assertLessEqual(first - round(start * self.rate), 2)
        # 每个采样点只允许音量缩放；移位、重采样或压缩时间都会破坏此断言。
        scale = 10 ** (round(result['gainDb'], 3) / 20)
        for start, end in ((0.37, 0.58), (1.27, 1.53)):
            errors = [abs(output[i] - source[i] * scale)
                      for i in range(round(start * self.rate), round(end * self.rate))]
            self.assertLessEqual(max(errors), 1.1)

    def test_timestamped_audio_pads_up_to_point_two_seconds_without_stretching(self):
        for duration in (1.90, 1.80):
            with self.subTest(raw_duration=duration):
                source = self.write_audio(duration, [(0.40, 0.65, 440), (1.5, 1.7, 880)])
                result = skill_audio.prepare(self.raw, self.target, 'swordStorm', '[0s: 2s] 两次剑鸣。')
                self.assertEqual(result['rawDuration'], duration)
                self.assertEqual(result['trimStart'], 0)
                output = self.read_output(2.0)
                self.assert_silent(output, 0.65, 1.5)
                self.assert_silent(output, 1.7, 2.0)
                scale = 10 ** (round(result['gainDb'], 3) / 20)
                frame = round(1.6003 * self.rate)
                self.assertAlmostEqual(output[frame], source[frame] * scale, delta=1.1)

    def test_timestamped_audio_rejects_large_shortfall_before_writing(self):
        self.write_audio(1.79, [(0.35, 0.60, 440)])
        with self.assertRaises(ValueError):
            skill_audio.prepare(self.raw, self.target, 'swordStorm', '[0s: 2s] 连续剑鸣。')
        self.assertFalse(self.target.exists())

    def test_timestamped_audio_ends_at_requested_time(self):
        self.write_audio(2.30, [(0.35, 0.60, 440), (2.10, 2.20, 880)])
        result = skill_audio.prepare(self.raw, self.target, 'swordStorm', '[0s: 2s] 剑鸣与余韵。')
        self.assertEqual(result['rawDuration'], 2.3)
        self.assertEqual(result['requestedDuration'], 2.0)
        output = self.read_output(2.0)
        self.assert_silent(output, 0.6, 2.0)

    def test_timestamped_audio_rejects_signal_entirely_outside_requested_time(self):
        self.write_audio(3.0, [(2.2, 2.5, 440)])
        with self.assertRaises(ValueError):
            skill_audio.prepare(self.raw, self.target, 'swordStorm', '[0s: 2s] 剑鸣。')

    def test_untimed_audio_still_trims_leading_and_trailing_silence(self):
        self.write_audio(2.0, [(0.35, 0.60, 440), (1.25, 1.55, 880)])
        result = skill_audio.prepare(self.raw, self.target, 'swordStorm', '先响剑鸣，随后命中。')
        self.assertEqual(result['audioOrigin'], 'impact')
        self.assertEqual(result['timingMode'], 'trimmed')
        self.assertAlmostEqual(result['trimStart'], 0.34, places=3)
        self.assertLess(result['duration'], 1.4)
        self.assertGreater(result['duration'], 1.2)
        output = self.read_output(result['duration'])
        first = next(i for i, value in enumerate(output) if abs(value) > 100)
        self.assertLess(first / self.rate, 0.02)

    def test_invalid_prompt_preserves_existing_target(self):
        self.write_audio(2.0, [(0.35, 0.60, 440)])
        self.target.write_bytes(b'existing approved audio')
        with self.assertRaises(ValueError):
            skill_audio.prepare(self.raw, self.target, 'swordStorm', '[1s: 0s] 剑鸣。')
        self.assertEqual(self.target.read_bytes(), b'existing approved audio')


if __name__ == '__main__':
    unittest.main()
