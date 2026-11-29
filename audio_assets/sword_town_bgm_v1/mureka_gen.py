# 调用 Mureka 纯音乐接口：与 mureka-mcp 的 generate_instrumental 相同的请求，key 读自 Claude Code 的 MCP 配置
import json, os, sys, time, urllib.request

cfg = json.load(open(os.path.expanduser('~/.claude.json')))
env = next(v['env'] for k, v in cfg['mcpServers'].items() if 'mureka' in k.lower())
KEY, API = env['MUREKA_API_KEY'], env.get('MUREKA_API_URL', 'https://api.mureka.ai')


def call(method, path, body=None):
    req = urllib.request.Request(API + path, method=method,
                                 data=json.dumps(body).encode() if body else None,
                                 headers={'Authorization': 'Bearer ' + KEY, 'Content-Type': 'application/json'})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


mode = sys.argv[1]
if mode == 'billing':
    print(json.dumps(call('GET', '/v1/account/billing'), ensure_ascii=False))
    sys.exit()

prompt_file, out_dir, name = sys.argv[2], sys.argv[3], sys.argv[4]
prompt = open(prompt_file, encoding='utf-8').read().strip()
os.makedirs(out_dir, exist_ok=True)
task = call('POST', '/v1/instrumental/generate', {'model': 'auto', 'prompt': prompt})
tid = task['id']
print('task', tid, flush=True)
t0 = time.time()
while True:
    r = call('GET', f'/v1/instrumental/query/{tid}')
    st = r.get('status')
    if st == 'succeeded':
        break
    if st in ('failed', 'cancelled', 'timeouted') or time.time() - t0 > 900:
        print('status', st, json.dumps(r, ensure_ascii=False)[:500])
        sys.exit(1)
    time.sleep(5)
json.dump(r, open(os.path.join(out_dir, f'{name}_task.json'), 'w'), ensure_ascii=False, indent=2)
for i, c in enumerate(r.get('choices', []), 1):
    url = c['url']
    ext = os.path.splitext(url.split('?')[0])[1] or '.mp3'
    path = os.path.join(out_dir, f'{name}_{i}{ext}')
    urllib.request.urlretrieve(url, path)
    print('saved', path, c.get('duration'), flush=True)
print('model', r.get('model'))
