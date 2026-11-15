"""2026-11-05 · Codex：复用test_api的SeedAudio CLI，保留多阶段音效时间轴。"""
import array
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import wave

CLI = Path(os.environ.get('SEEDAUDIO_CLI', '/Users/jin/Tools/test_api/src/huoshan-tts-audio.ts'))


def generate(prompt, directory):
    environment = os.environ.copy()
    values = {}
    env_file = CLI.parent.parent / '.env'
    if env_file.exists():
        for line in env_file.read_text().splitlines():
            name, separator, value = line.strip().partition('=')
            if separator and not name.startswith('#'):
                values[name.strip()] = value.strip().strip('"\'')
    key = next((environment.get(name) or values.get(name) for name in
                ('HUOSHAN_TTA_API_KEY', 'HUOSHAN_TTS_API_KEY', 'OPENSPEECH_API_KEY')
                if environment.get(name) or values.get(name)), None)
    if not key:
        raise RuntimeError('本地未配置音频接口凭据，请配置 HUOSHAN_TTA_API_KEY。')
    environment['HUOSHAN_TTS_API_KEY'] = key
    directory.mkdir(parents=True, exist_ok=True)
    try:
        result = subprocess.run(['node', '--experimental-strip-types', str(CLI), 'custom', prompt,
                                 '--format', 'wav', '--sample-rate', '48000'], cwd=CLI.parent.parent,
                                env=environment, capture_output=True, text=True, timeout=150)
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError('生成超时，原音效已保留，可稍后重试。') from exc
    output = (result.stdout + result.stderr).replace(key, '[REDACTED]')
    (directory / 'generation.log').write_text(re.sub(r'https?://[^\s"<>]+', '[URL omitted]', output))
    saved = re.search(r'\[保存\] -> (.+\.wav)', output)
    request = re.search(r'\[X-Api-Request-Id\] (.+)', output)
    if result.returncode or not saved or not request:
        status = re.search(r'\[响应\] HTTP (\d+)', output)
        if status and status.group(1) in ('401', '403'):
            raise RuntimeError('音频接口认证失败，原音效已保留，请检查本地凭据。')
        raise RuntimeError('SeedAudio 未返回可用音频，原音效已保留，可重试。')
    raw = directory / 'raw.wav'
    shutil.copy2(Path(saved.group(1).strip()), raw)
    return raw, request.group(1).strip()


def measure(path):
    with wave.open(str(path), 'rb') as audio:
        if audio.getsampwidth() != 2:
            raise ValueError('生成音频不是 PCM16 WAV。')
        channels, rate, frames = audio.getnchannels(), audio.getframerate(), audio.getnframes()
        samples = array.array('h', audio.readframes(frames))
    if not samples:
        raise ValueError('生成音频为空。')
    peak = max(abs(s) for s in samples) / 32768
    rms = math.sqrt(sum(s*s for s in samples) / len(samples)) / 32768
    hop = max(1, round(rate * .005) * channels)
    windows = []
    for i in range(0, len(samples), hop):
        chunk = samples[i:i+hop]
        windows.append(math.sqrt(sum(s*s for s in chunk) / len(chunk)) / 32768)
    return dict(channels=channels, rate=rate, duration=frames/rate,
                peak=20*math.log10(max(peak, 1e-12)), rms=20*math.log10(max(rms, 1e-12)),
                windows=windows, clipped=sum(abs(s) >= 32767 for s in samples))


def prompt_timing(prompt):
    """解析用户可编辑的时间段；重叠段用于多层声音，不改变原始音频时间比例。"""
    candidates = re.findall(r'\[[^\]]*\d[^\]]*\]', prompt)
    if not candidates:
        return None
    segments = []
    for item in candidates:
        match = re.fullmatch(r'\[\s*(\d+(?:\.\d+)?)\s*s\s*:\s*(\d+(?:\.\d+)?)\s*s\s*\]', item, re.I)
        if not match:
            raise ValueError('时间段请使用 [0.00s: 0.30s] 格式。')
        start, end = map(float, match.groups())
        if not 0 <= start < end <= 30:
            raise ValueError('时间段必须满足 0 ≤ 开始 < 结束 ≤ 30 秒。')
        segments.append({'start': start, 'end': end})
    return {'origin': 'castStart', 'requestedDuration': max(s['end'] for s in segments), 'segments': segments}


def prepare(raw, target, skill, prompt=''):
    timing = prompt_timing(prompt)
    info = measure(raw)
    if not .2 < info['duration'] <= 30 or info['peak'] <= -55:
        raise ValueError('生成音频时长或有效信号异常，原音效已保留。')
    threshold = max(-75, info['peak'] - 38)
    active = [i for i, rms in enumerate(info['windows']) if rms > 10**(threshold/20)]
    if not active:
        raise ValueError('生成音频没有有效声音。')
    start = max(0, active[0] * .005 - .01)
    end = min(info['duration'], (active[-1] + 1) * .005 + .07)
    if timing:
        start, end = 0, timing['requestedDuration']
        if info['duration'] < end - .2:
            raise ValueError('生成结果短于提示词时间轴，未替换原音效；请重新生成。')
    duration = end - start
    if duration < .15:
        raise ValueError('生成声音过短，原音效已保留，可调整提示词重试。')
    target_peak = {'swordClone': -6, 'evilWind': -5, 'purifyTalisman': -7,
                   'talismanFormation': -5, 'formationTrigger': -7}.get(skill, -3)
    gain = max(-12, min(32, target_peak - info['peak'], -20 - info['rms']))
    filters = (f'apad,atrim=start={start:.6f}:end={end:.6f},asetpts=PTS-STARTPTS,volume={gain:.3f}dB,'
               f'afade=t=in:d=0.003,afade=t=out:st={max(0, duration-.045):.6f}:d=0.045')
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', str(raw), '-af', filters,
                    '-ar', '48000', '-ac', '2', '-c:a', 'pcm_s16le', str(target)],
                   check=True, capture_output=True, timeout=60)
    final = measure(target)
    if final['peak'] <= -55:
        raise ValueError('指定时间范围内没有有效声音，原音效已保留；请调整提示词后重新生成。')
    if final['peak'] > -2.95 or final['clipped']:
        raise ValueError('生成音频电平异常，原音效已保留。')
    return dict(duration=final['duration'], rawDuration=info['duration'], trimStart=start, trimEnd=end,
                gainDb=gain, peakDbFS=final['peak'], rmsDbFS=final['rms'], sampleRate=final['rate'],
                channels=final['channels'], clippedSamples=final['clipped'],
                timingMode='timestamped' if timing else 'trimmed',
                audioOrigin=('trigger' if skill == 'formationTrigger' else 'castStart') if timing else 'impact',
                requestedDuration=timing['requestedDuration'] if timing else None,
                timingSegments=timing['segments'] if timing else [])
