"""编译与调用 mapgen/vcmi/vmap_tool.cpp（链接已构建的 libvcmi，不改引擎）。

编译参数直接取自 VCMI 构建目录 build.ninja 里 battle_sim 的编译、链接命令，保证与 libvcmi 的 ABI 一致。
工具放在 results/mapgen/.vmap_tool/（已在 .gitignore 里），源文件或 libvcmi 更新后自动重编。
运行时工作目录必须是构建目录的 bin/（里面有 config、Mods 链接），原版数据从 HOME 下的 vcmi 目录读取。
"""
import json
import os
import re
import shlex
import subprocess

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SOURCE = os.path.join(ROOT, "mapgen", "vcmi", "vmap_tool.cpp")
DEFAULT_BUILD = os.path.join(ROOT, "build-sdl3")
TOOL_DIR = os.path.join(ROOT, "results", "mapgen", ".vmap_tool")


class ToolError(RuntimeError):
    pass


def build_dir():
    return os.environ.get("MAPGEN_VCMI_BUILD", DEFAULT_BUILD)


def _ninja_block(text, header):
    m = re.search(r"^" + re.escape(header) + r".*?\n((?:  .*\n)+)", text, re.M)
    if not m:
        raise ToolError("在 build.ninja 里找不到 %s" % header)
    out = {}
    for line in m.group(1).splitlines():
        k, _, v = line.strip().partition(" = ")
        out[k] = v
    return out


def _cmake_cxx(bdir):
    """与构建目录相同的 C++ 编译器（CMakeCache 里的 CMAKE_CXX_COMPILER），取不到时用 c++。"""
    cache = os.path.join(bdir, "CMakeCache.txt")
    if os.path.exists(cache):
        m = re.search(r"^CMAKE_CXX_COMPILER:\w+=(.+)$", open(cache, encoding="utf-8").read(), re.M)
        if m and os.path.exists(m.group(1).strip()):
            return m.group(1).strip()
    return "c++"


def tool_path():
    return os.path.join(TOOL_DIR, "vmap_tool")


def ensure_tool(force=False):
    """需要时编译工具，返回可执行文件路径。"""
    bdir = build_dir()
    lib = os.path.join(bdir, "bin", "libvcmi.dylib")
    ninja = os.path.join(bdir, "build.ninja")
    if not (os.path.exists(lib) and os.path.exists(ninja)):
        raise ToolError("没有找到已构建的 VCMI（%s）。请先构建 build-sdl3，或用 MAPGEN_VCMI_BUILD 指定构建目录" % bdir)
    exe = tool_path()
    # 源文件、libvcmi、build.ninja 任一更新都重编（引擎头文件变了而 dylib 没重编时，请先重编引擎）
    if (not force and os.path.exists(exe)
            and all(os.path.getmtime(exe) > os.path.getmtime(f) for f in (SOURCE, lib, ninja))):
        return exe
    text = open(ninja, encoding="utf-8").read()
    comp = _ninja_block(text, "build simulator/CMakeFiles/battle_sim.dir/main.cpp.o:")
    link = _ninja_block(text, "build bin/battle_sim:")
    os.makedirs(TOOL_DIR, exist_ok=True)
    obj = os.path.join(TOOL_DIR, "vmap_tool.o")
    cxx = _cmake_cxx(bdir)
    cmd = ([cxx] + shlex.split(comp["DEFINES"]) + shlex.split(comp["INCLUDES"]) + shlex.split(comp["FLAGS"])
           + ["-Wno-unused-variable", "-c", SOURCE, "-o", obj])
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode:
        raise ToolError("编译 vmap_tool 失败：\n" + r.stderr[-4000:])
    libs = link["LINK_LIBRARIES"].replace("bin/libvcmi.dylib", os.path.join(bdir, "bin", "libvcmi.dylib"))
    libs = libs.replace("bin/libvcmiservercommon.a", os.path.join(bdir, "bin", "libvcmiservercommon.a"))
    cmd = ([cxx] + shlex.split(link["FLAGS"]) + shlex.split(link["LINK_FLAGS"]) + [obj, "-o", exe]
           + shlex.split(link.get("LINK_PATH", "")) + shlex.split(libs)
           + ["-Wl,-rpath," + os.path.join(bdir, "bin")])
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode:
        raise ToolError("链接 vmap_tool 失败：\n" + r.stderr[-4000:])
    return exe


def _run(args, log):
    exe = ensure_tool()
    log = os.path.abspath(log)
    os.makedirs(os.path.dirname(log), exist_ok=True)
    if os.path.exists(log + ".report.json"):
        os.remove(log + ".report.json")
    r = subprocess.run([exe] + args, cwd=os.path.join(build_dir(), "bin"), capture_output=True, text=True)
    if r.returncode:
        raise ToolError("vmap_tool %s 失败（日志 %s）：\n%s" % (args[0], log, (r.stderr or r.stdout)[-3000:]))
    report = log + ".report.json"
    if not os.path.exists(report):
        raise ToolError("vmap_tool 没有写出报告：\n" + r.stdout[-2000:])
    with open(report, encoding="utf-8") as f:
        return json.load(f)


def build_vmap(spec, out_path, log_path):
    """按规格建图并保存为 .vmap，返回工具报告。"""
    spec_path = os.path.splitext(os.path.abspath(out_path))[0] + ".spec.json"
    with open(spec_path, "w", encoding="utf-8") as f:
        json.dump(spec, f, ensure_ascii=False)
    return _run(["build", spec_path, os.path.abspath(out_path), os.path.abspath(log_path)], log_path)


def check_vmap(path, log_path, mods=(), probes=None):
    """用引擎读回地图，返回摘要（对象数、玩家、无视守军时主城能到达的物件、按船走法划分的水域 seaSizes / boatSeas）。
    probes：[[x, y(, 层)], ...] 要读回状态的格（是否水面、挡路、可走、地形、河流贴图、相邻的水域编号），结果在 report["probes"]。"""
    extra = []
    if probes:
        pp = os.path.splitext(os.path.abspath(log_path))[0] + ".probes.json"
        with open(pp, "w", encoding="utf-8") as f:
            json.dump(probes, f)
        extra = ["--probes=" + pp]
    return _run(["check", os.path.abspath(path), os.path.abspath(log_path)] + list(mods) + extra, log_path)


def log_problems(log_path):
    """日志里的 ERROR / WARN 行（去掉重复）。"""
    if not os.path.exists(log_path):
        return []
    out = []
    with open(log_path, encoding="utf-8", errors="replace") as f:
        for line in f:
            if " ERROR " in line or " WARN " in line or "[ERROR]" in line or "[WARN]" in line:
                msg = line.strip()
                if msg not in out:
                    out.append(msg)
    return out
