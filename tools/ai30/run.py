"""探路实验①：3 家 Nullkiller2 AI 在原版随机图上无界面自动玩，跑到第 N 天结束为止。2026-11-24 · Claude

    python3 tools/ai30/run.py MAPNAME [--days 30] [--limit 7200] [--port 3141] [--spectate]

- MAPNAME：ai30-home 的 Maps/ 下的地图名（不带 .vmap），由 ai30_tool gen 生成。
- 默认 --headless：没有任何界面，AI 回合用时最干净，但没有存档（自动存档只在有人类/旁观界面时才做）。
- --spectate：打开旁观窗口（GUI），第 N+1 天开始时往客户端控制台写 `save ai30-dayN`。注意 macOS 上客户端控制台读不到管道输入（in_avail 恒为 0），2026-11-24 实测没有存出档。
- 看客户端日志里 NK2 的 “Player X (color) starting turn, day D”，出现第 N+1 天就结束进程；超过 --limit 秒也结束。
- 日志复制到 results/2026-11-24-nk2/<run>/。
"""
import argparse
import os
import re
import shutil
import signal
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
HOME = os.environ.get("AI30_HOME", os.path.join(ROOT, "build", "ai30-home"))  # 2026-11-24：可用 AI30_HOME 换 HOME（如启用 cultivation-core 的 ai30-core-home）
LOGDIR = os.path.join(HOME, "Library", "Logs", "vcmi")
CLIENT = os.path.join(ROOT, "build-sdl3", "bin", "vcmiclient")
OUT = os.environ.get("AI30_OUT", os.path.join(ROOT, "results", "2026-11-24-nk2"))

DAY_RE = re.compile(r"Player \d+ \((\w+)\) starting turn, day (\d+)")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("map")
    ap.add_argument("--days", type=int, default=30)
    ap.add_argument("--limit", type=int, default=7200)
    ap.add_argument("--port", type=int, default=3141)
    ap.add_argument("--spectate", action="store_true")
    ap.add_argument("--name", default=None)
    a = ap.parse_args()

    run = a.name or ("spectate" if a.spectate else "headless")
    out = os.path.join(OUT, run)
    os.makedirs(out, exist_ok=True)
    for f in ("VCMI_Client_log.txt", "VCMI_Server_log.txt"):
        p = os.path.join(LOGDIR, f)
        if os.path.exists(p):
            os.remove(p)

    args = [CLIENT, "--testmap", "Maps/" + a.map, "--nointro", "--disable-video", "--serverport", str(a.port)]
    if a.spectate:
        args += ["--spectate", "--spectate-skip-battle", "--spectate-skip-battle-result", "--spectate-ignore-hero",
                 "--spectate-hero-speed", "1"]
    else:
        args += ["--headless"]
    env = dict(os.environ, HOME=HOME)
    start = time.time()
    proc = subprocess.Popen(args, env=env, stdin=subprocess.PIPE, stdout=open(os.path.join(out, "stdout.txt"), "w"),
                            stderr=subprocess.STDOUT, text=True)
    print("pid", proc.pid, "args", " ".join(args), flush=True)

    client_log = os.path.join(LOGDIR, "VCMI_Client_log.txt")
    pos = 0
    max_day = 0
    reason = None
    saved = False
    while True:
        rc = proc.poll()
        if rc is not None:
            reason = "process exited with code %d" % rc
            break
        if time.time() - start > a.limit:
            reason = "time limit %ds reached" % a.limit
            break
        if os.path.exists(client_log):
            with open(client_log, encoding="utf-8", errors="replace") as f:
                f.seek(pos)
                chunk = f.read()
                pos = f.tell()
            for m in DAY_RE.finditer(chunk):
                d = int(m.group(2))
                if d > max_day:
                    max_day = d
                    print("%7.1fs day %d (%s)" % (time.time() - start, d, m.group(1)), flush=True)
        if max_day > a.days:
            if a.spectate and not saved:
                proc.stdin.write("save ai30-day%d\n" % a.days)
                proc.stdin.flush()
                saved = True
                save_at = time.time()
            if not a.spectate or (saved and time.time() - save_at > 20):
                reason = "reached day %d" % max_day
                break
        time.sleep(0.2)

    elapsed = time.time() - start
    if proc.poll() is None:
        proc.send_signal(signal.SIGTERM)
        try:
            proc.wait(15)
        except subprocess.TimeoutExpired:
            proc.kill()
    for f in ("VCMI_Client_log.txt", "VCMI_Server_log.txt"):
        p = os.path.join(LOGDIR, f)
        if os.path.exists(p):
            shutil.copy(p, os.path.join(out, f))
    with open(os.path.join(out, "run.txt"), "w") as f:
        f.write("args: %s\nreason: %s\nmax_day: %d\nelapsed_s: %.1f\n" % (" ".join(args), reason, max_day, elapsed))
    print("done:", reason, "max_day", max_day, "elapsed %.1fs" % elapsed, flush=True)


if __name__ == "__main__":
    main()
