"""编译 tools/ai30/ai30_tool.cpp（链接 build-sdl3 的 libvcmi，不改引擎）。2026-11-24 · Claude

编译参数取自构建目录 build.ninja 里 battle_sim 的编译、链接命令（与 mapgen/vcmi_tool.py 相同做法），保证与 libvcmi 的 ABI 一致。
产物放 results/ai30/.tool/（results/ 不进 git）。

    python3 tools/ai30/build.py            # 需要时重编，打印可执行文件路径
    python3 tools/ai30/build.py --force    # 强制重编
"""
import os
import re
import shlex
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SOURCE = os.path.join(ROOT, "tools", "ai30", "ai30_tool.cpp")
BUILD = os.environ.get("AI30_VCMI_BUILD", os.path.join(ROOT, "build-sdl3"))
TOOL_DIR = os.path.join(ROOT, "results", "ai30", ".tool")


def _ninja_block(text, header):
    m = re.search(r"^" + re.escape(header) + r".*?\n((?:  .*\n)+)", text, re.M)
    if not m:
        raise SystemExit("在 build.ninja 里找不到 %s" % header)
    out = {}
    for line in m.group(1).splitlines():
        k, _, v = line.strip().partition(" = ")
        out[k] = v
    return out


def _cxx():
    cache = os.path.join(BUILD, "CMakeCache.txt")
    m = re.search(r"^CMAKE_CXX_COMPILER:\w+=(.+)$", open(cache, encoding="utf-8").read(), re.M)
    return m.group(1).strip() if m and os.path.exists(m.group(1).strip()) else "c++"


def ensure_tool(force=False):
    lib = os.path.join(BUILD, "bin", "libvcmi.dylib")
    ninja = os.path.join(BUILD, "build.ninja")
    exe = os.path.join(TOOL_DIR, "ai30_tool")
    if (not force and os.path.exists(exe)
            and all(os.path.getmtime(exe) > os.path.getmtime(f) for f in (SOURCE, lib, ninja))):
        return exe
    text = open(ninja, encoding="utf-8").read()
    comp = _ninja_block(text, "build simulator/CMakeFiles/battle_sim.dir/main.cpp.o:")
    link = _ninja_block(text, "build bin/battle_sim:")
    os.makedirs(TOOL_DIR, exist_ok=True)
    obj = os.path.join(TOOL_DIR, "ai30_tool.o")
    cxx = _cxx()
    cmd = ([cxx] + shlex.split(comp["DEFINES"]) + shlex.split(comp["INCLUDES"]) + shlex.split(comp["FLAGS"])
           + ["-Wno-unused-variable", "-c", SOURCE, "-o", obj])
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode:
        raise SystemExit("编译失败：\n" + r.stderr[-6000:])
    libs = link["LINK_LIBRARIES"].replace("bin/libvcmi.dylib", lib)
    libs = libs.replace("bin/libvcmiservercommon.a", os.path.join(BUILD, "bin", "libvcmiservercommon.a"))
    cmd = ([cxx] + shlex.split(link["FLAGS"]) + shlex.split(link["LINK_FLAGS"]) + [obj, "-o", exe]
           + shlex.split(link.get("LINK_PATH", "")) + shlex.split(libs) + ["-Wl,-rpath," + os.path.join(BUILD, "bin")])
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode:
        raise SystemExit("链接失败：\n" + r.stderr[-6000:])
    return exe


if __name__ == "__main__":
    print(ensure_tool("--force" in sys.argv))
