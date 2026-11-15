"""2026-11-04 · Codex：本地技能预演服务，提供SeedAudio重生成与版本回退。"""
import argparse
from datetime import datetime, timezone
import hashlib
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import shutil
import threading
from urllib.parse import urlsplit
import uuid
from zipfile import ZipFile, ZIP_DEFLATED

from skill_audio import generate, prepare, prompt_timing

ROOT = Path(__file__).resolve().parent


def read_json(path):
    return json.loads(path.read_text())


def json_bytes(value):
    return (json.dumps(value, ensure_ascii=False, indent=2) + '\n').encode()


def replace_bytes(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + '.tmp')
    temporary.write_bytes(data)
    temporary.replace(path)


class AudioStore:
    def __init__(self, root):
        self.root = root
        self.out = root / 'audio_assets/skill-sfx'
        self.web = root / 'art_assets/skill-preview'
        self.mod = root / 'engine/Mods/cultivation'
        self.history_path = self.out / 'versions.json'
        self.lock = threading.RLock()
        self.job = None
        self.jobs = {}
        if not self.history_path.exists():
            catalog = read_json(self.out / 'prompts.json')
            records = {e['id']: e for e in read_json(self.out / 'manifest.json')['effects']}
            history = {}
            for entry in catalog['effects']:
                key = entry['id']
                prompt = entry.get('fullPrompt', catalog['commonPrompt'] + '\n' + entry['prompt'])
                version = self.archive(key, self.out / 'raw' / f'{key}.wav', self.out / 'wav' / f'{key}.wav',
                                       records[key], prompt, '初始版本')
                history[key] = {'current': version['id'], 'versions': [version]}
            replace_bytes(self.history_path, json_bytes(history))

    def archive(self, key, raw, wav, record, prompt, label):
        version_id = 'v-' + uuid.uuid4().hex[:16]
        folder = self.out / 'versions' / key / version_id
        folder.mkdir(parents=True)
        shutil.copy2(raw, folder / 'raw.wav')
        shutil.copy2(wav, folder / 'audio.wav')
        version = {'id': version_id, 'label': label, 'createdAt': datetime.now(timezone.utc).isoformat(),
                   'prompt': prompt, 'record': record, 'duration': record['duration']}
        replace_bytes(folder / 'version.json', json_bytes(version))
        return version

    def state(self):
        with self.lock:
            history = read_json(self.history_path)
            names = {e['id']: e['name'] for e in read_json(self.out / 'prompts.json')['effects']}
            effects = {}
            for key, entry in history.items():
                current = next(v for v in entry['versions'] if v['id'] == entry['current'])
                effects[key] = {'name': names[key], 'current': current['id'], 'prompt': current['prompt'],
                                'versions': [{'id': v['id'], 'label': v['label'], 'createdAt': v['createdAt'],
                                              'duration': v['duration']} for v in entry['versions']]}
            return {'effects': effects, 'job': dict(self.job) if self.job else None}

    def install(self, key, version, history):
        folder = self.out / 'versions' / key / version['id']
        record = version['record']
        catalog = read_json(self.out / 'prompts.json')
        for entry in catalog['effects']:
            if entry['id'] == key:
                entry['fullPrompt'] = version['prompt']
                entry['duration'] = record.get('requestedDuration') or record['duration']
                entry['audioOrigin'] = record.get('audioOrigin', 'impact')
                common = catalog['commonPrompt'] + '\n'
                entry['prompt'] = version['prompt'][len(common):] if version['prompt'].startswith(common) else version['prompt']
        manifest = read_json(self.out / 'manifest.json')
        manifest['effects'] = [record if e['id'] == key else e for e in manifest['effects']]
        bank = read_json(self.web / 'sound-manifest.json')
        bank['effects'][key] = {'url': f'assets/audio/{key}.wav?v={record["sha256"][:16]}',
                                'duration': record['duration'], 'name': record['name'],
                                'audioOrigin': record.get('audioOrigin', 'impact'),
                                'timingMode': record.get('timingMode', 'trimmed')}
        history[key]['current'] = version['id']
        wav = (folder / 'audio.wav').read_bytes()
        updates = {
            self.out / 'wav' / f'{key}.wav': wav,
            self.out / 'raw' / f'{key}.wav': (folder / 'raw.wav').read_bytes(),
            self.out / 'raw' / f'{key}.json': json_bytes({'id': key, 'model': 'seed-audio-1.0', 'requestId': record['requestId'], 'version': version['id'], 'prompt': version['prompt']}),
            self.web / 'assets/audio' / f'{key}.wav': wav,
            self.mod / 'Content/Sounds' / record['nativeResource']: wav,
            self.out / 'prompts.json': json_bytes(catalog),
            self.out / 'manifest.json': json_bytes(manifest),
            self.web / 'sound-manifest.json': json_bytes(bank),
            self.mod / 'skill-audio-art.json': json_bytes(manifest),
            self.history_path: json_bytes(history),
        }
        # 发布前保留当前文件，生成/处理失败不会影响当前版本。
        previous = {path: path.read_bytes() if path.exists() else None for path in updates}
        try:
            for path, content in updates.items():
                replace_bytes(path, content)
        except Exception:
            for path, content in previous.items():
                if content is None:
                    path.unlink(missing_ok=True)
                else:
                    replace_bytes(path, content)
            raise
        archive_path = self.out / 'skill-sfx-seedaudio.zip'
        try:
            temporary = archive_path.with_suffix('.zip.tmp')
            with ZipFile(temporary, 'w', ZIP_DEFLATED) as archive:
                for path in [self.out / 'README.md', self.out / 'prompts.json', self.out / 'manifest.json', *sorted((self.out / 'wav').glob('*.wav'))]:
                    if path.exists():
                        archive.write(path, path.relative_to(self.out))
            temporary.replace(archive_path)
        except OSError:
            # 音效发布不依赖可选下载包；下次发布会重建。
            pass

    def start(self, key, prompt, base):
        with self.lock:
            history = read_json(self.history_path)
            if key not in history:
                raise ValueError('未知音效。')
            if not isinstance(prompt, str) or not prompt.strip() or len(prompt) > 12000:
                raise ValueError('请填写1至12000字的提示词。')
            prompt_timing(prompt)
            if self.job and self.job['status'] in ('generating', 'processing'):
                raise RuntimeError('已有音效正在生成，请等待完成。')
            if history[key]['current'] != base:
                raise RuntimeError('当前音效版本已更新，请刷新提示词后再生成。')
            job = {'id': uuid.uuid4().hex, 'skill': key, 'status': 'generating', 'message': '正在调用 SeedAudio，通常需要几十秒…'}
            self.job = job
            self.jobs[job['id']] = job
            threading.Thread(target=self.run, args=(job, prompt.strip()), daemon=True).start()
            return dict(job)

    def run(self, job, prompt):
        try:
            directory = self.root / '.codex/skill-audio/jobs' / job['id']
            raw, request_id = generate(prompt, directory)
            with self.lock:
                job.update(status='processing', message='生成成功，正在整理音量与尾音…')
            wav = directory / 'audio.wav'
            metrics = prepare(raw, wav, job['skill'], prompt)
            with self.lock:
                key = job['skill']
                history = read_json(self.history_path)
                current = next(v for v in history[key]['versions'] if v['id'] == history[key]['current'])
                record = {**current['record'], **metrics, 'requestId': request_id, 'sha256': hashlib.sha256(wav.read_bytes()).hexdigest()}
                version = self.archive(key, raw, wav, record, prompt, f'生成版本 {len(history[key]["versions"]) + 1}')
                history[key]['versions'].append(version)
                self.install(key, version, history)
                job.update(status='completed', version=version['id'], message='新音效已替换，可直接试听；旧版本已保留。')
        except Exception as exc:
            message = str(exc) if isinstance(exc, (RuntimeError, ValueError)) else '生成或保存失败，原音效已保留，请稍后重试。'
            with self.lock:
                job.update(status='failed', message=message)

    def restore(self, key, version_id, base):
        with self.lock:
            if self.job and self.job['status'] in ('generating', 'processing'):
                raise RuntimeError('请等待正在生成的音效完成后再切换版本。')
            history = read_json(self.history_path)
            if key not in history:
                raise ValueError('未知音效。')
            if history[key]['current'] != base:
                raise RuntimeError('版本已更新，请刷新后再切换。')
            version = next((v for v in history[key]['versions'] if v['id'] == version_id), None)
            if not version:
                raise ValueError('所选版本不存在。')
            self.install(key, version, history)
            return self.state()


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, store, **kwargs):
        self.store = store
        super().__init__(*args, directory=str(store.web), **kwargs)

    def end_headers(self):
        if urlsplit(self.path).path.endswith(('.json', '.mjs', '.html')) or self.path.startswith('/api/'):
            self.send_header('Cache-Control', 'no-store')
        super().end_headers()

    def respond(self, code, body):
        encoded = json_bytes(body)
        self.send_response(code)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(encoded)))
        self.end_headers()
        self.wfile.write(encoded)

    def do_GET(self):
        path = urlsplit(self.path).path
        if path == '/api/audio':
            return self.respond(200, self.store.state())
        if path.startswith('/api/audio/jobs/'):
            with self.store.lock:
                job = self.store.jobs.get(path.rsplit('/', 1)[-1])
                return self.respond(200 if job else 404, dict(job) if job else {'error': '任务不存在，请刷新查看当前音效。'})
        if path.startswith('/api/'):
            return self.respond(404, {'error': '接口不存在。'})
        return super().do_GET()

    def do_POST(self):
        try:
            size = int(self.headers.get('Content-Length', '0'))
            if not 0 < size <= 100000:
                raise ValueError('请求内容为空或过长。')
            body = json.loads(self.rfile.read(size))
            if not isinstance(body, dict):
                raise ValueError('请求格式不正确。')
            path = urlsplit(self.path).path
            if path == '/api/audio/generate':
                return self.respond(202, self.store.start(body.get('skill'), body.get('prompt'), body.get('baseVersion')))
            if path == '/api/audio/restore':
                return self.respond(200, self.store.restore(body.get('skill'), body.get('version'), body.get('baseVersion')))
            return self.respond(404, {'error': '接口不存在。'})
        except (ValueError, TypeError) as exc:
            return self.respond(400, {'error': str(exc)})
        except RuntimeError as exc:
            return self.respond(409, {'error': str(exc)})
        except Exception:
            return self.respond(500, {'error': '本地服务未完成操作，请稍后重试。'})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', type=int, default=4180)
    args = parser.parse_args()
    store = AudioStore(ROOT)
    server = ThreadingHTTPServer(('127.0.0.1', args.port), lambda *a, **kw: Handler(*a, store=store, **kw))
    print(f'技能预演与音效编辑：http://127.0.0.1:{args.port}/', flush=True)
    server.serve_forever()


if __name__ == '__main__':
    main()
