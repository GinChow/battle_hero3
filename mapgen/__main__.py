"""命令行：
    python3 -m mapgen --seed 42 [--size 97] [--lineages 剑修,体修,符修,丹修] [--out results/mapgen/]
    python3 -m mapgen --seed 42 --symmetry rotational              # 旧的 90° 旋转对称做法
    python3 -m mapgen --seeds 1-300 --size 73 --no-preview        # 批量
    python3 -m mapgen --seed 7 --water-ratio 0.3 --continents 2 --islands 6 --caves 4 --install
                                                                   # 一步：生成 + 导出 .vmap + 装进游戏
"""
import argparse
import hashlib
import os
import re
import sys
import time

from .cli_options import add_generation_args, option_tag, options_from_args
from .generator import generate_batch, load_config, parse_lineages, parse_seeds, resolve_options, validate_size, write_outputs


def _seed_dir(out, seed, size, default_size, tag=""):
    # 目录名只留安全字符；改动过的种子加短哈希，避免不同种子写进同一目录；非默认尺寸加后缀
    safe = re.sub(r"[^0-9A-Za-z_.-]", "_", str(seed)).strip(".") or "_"
    if safe != str(seed):
        safe += "-" + hashlib.sha1(str(seed).encode("utf-8")).hexdigest()[:8]
    suffix = "" if size == default_size else "-s%d" % size
    return os.path.join(out, "seed-%s%s%s" % (safe, suffix, tag))


def _print_single(result, jp, hp):
    print("seed %s · %d×%d（第 %d 次尝试通过）  %s" % (result["seed"], result["width"], result["height"], result["attempt"] + 1,
          " / ".join("%s %s" % (L["lineage"], L["element"]) for L in result["params"]["lineages"])))
    opts = result["params"]["options"]
    print("选项：%s" % "，".join("%s=%s" % kv for kv in sorted(opts.items())))
    fr = result.get("fairness")
    if fr:
        print("公平检查：%d 组，最大的“最大值 / 最小值”为 %.3f（%s，容差 ×%.2f）" % (len(fr["rows"]), fr["max_ratio"], fr["worst"],
                                                                fr["tolerance"]))
    print()
    print("%-10s %-6s %-14s %-14s %-4s %-5s %s" % ("物件", "类", "出生区B0-B3", "中立区Z0-Z3", "中央", "合计", "预算"))
    for r in result["summary"]["by_type"]:
        bud = "" if r["budget"] is None else ("%d" % r["budget"] + ("±%d" % r["tolerance"] if r["tolerance"] else ""))
        print("%-10s %-6s %-14s %-14s %-4d %-5d %s" % (r["name"], r["class"], "/".join(map(str, r["birth"])),
                                                     "/".join(map(str, r["neutral"])), r["center"], r["total"], bud))
    print()
    print("一次性内容分波：%s" % result["summary"]["one_time_by_wave"])
    print("阵图：%s" % result["summary"]["formations"])
    zs = {z["id"]: z for z in result["zone_info"]}
    print("可通行格 / 物件数 / 每物件格数：" + "，".join(
        "%s %d/%d/%.1f" % (k, zs[k]["passable"], zs[k]["objects"], zs[k]["passable_per_object"]) for k in ("B0", "Z0", "C")))
    print()
    for c in result["checks"]:
        print("[%s] %s：%s" % ("通过" if c["ok"] else "失败", c["name"], c["detail"]))
    for w in result["warnings"]:
        print("[提示] %s" % w)
    print()
    print("map.json:     %s" % os.path.abspath(jp))
    if hp:
        print("preview.html: %s" % os.path.abspath(hp))


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python3 -m mapgen", description="修仙宗门争霸 4 人局大地图随机生成器")
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--seed", help="随机种子（整数或字符串，同一 seed 结果完全一致）")
    g.add_argument("--seeds", help="批量种子，如 1-300 或 1,5,9 或 1-10,42（只支持整数）")
    ap.add_argument("--size", type=int, default=None, help="地图边长，奇数，默认取配置 map.size（97）")
    ap.add_argument("--lineages", default=None,
                    help="四家开局流派，逗号分隔，按 B0（左上）起顺时针；法修需写五行，如 法修:木。默认 剑修,体修,符修,丹修")
    ap.add_argument("--config", default=None, help="模板配置（默认 mapgen/config/xiuxian_4p.json）")
    ap.add_argument("--out", default=os.path.join("results", "mapgen"),
                    help="输出目录，结果写到 <out>/seed-<seed>[-s<size>]/（默认尺寸不加后缀）")
    ap.add_argument("--no-preview", action="store_true", help="不写 preview.html（批量时省时间和空间）")
    add_generation_args(ap)
    ex = ap.add_argument_group("导出到游戏（第九轮：一步到位）")
    ex.add_argument("--export", action="store_true",
                    help="生成后导出 VCMI .vmap（写在 map.json 旁边，文件名带参数，如 xiuxian-seed7-w30-c2-i6-cv4.vmap），并用引擎读回检查")
    ex.add_argument("--install", action="store_true",
                    help="导出并装进游戏（~/Library/Application Support/vcmi/Maps/XiuxianMapgen-seed7-w30-c2-i6-cv4.vmap）；隐含 --export")
    ex.add_argument("--no-check", action="store_true", help="导出时不用引擎读回检查")
    args = ap.parse_args(argv)
    lins = [s for s in args.lineages.replace("，", ",").split(",")] if args.lineages else None
    try:
        cfg = load_config(args.config)
        default_size = cfg["map"]["size"]
        # 没给 --size 时传 None：水面多的地图会自动放大（见 water.auto_size_base_ratio）
        size = validate_size(args.size) if args.size is not None else None
        parse_lineages(cfg, lins)
        options = options_from_args(args)
        resolve_options(cfg, options)
        if args.seed is not None:
            try:
                seeds = [int(args.seed)]
            except ValueError:
                seeds = [args.seed]
        else:
            seeds = parse_seeds(args.seeds)
    except ValueError as e:
        print("参数错误：%s" % e, file=sys.stderr)
        return 1
    except (OSError, KeyError, TypeError) as e:
        print("参数或配置错误：%s: %s" % (type(e).__name__, e), file=sys.stderr)
        return 1
    if args.install:
        args.export = True

    batch = args.seeds is not None
    ok = fail = 0
    attempts, times = [], []
    t0 = time.perf_counter()
    try:
        for seed, result, err in generate_batch(seeds, size=size, lineages=lins, config=cfg, config_path=args.config,
                                                options=options):
            dt, t0 = time.perf_counter() - t0, time.perf_counter()
            if result is None:
                fail += 1
                print("seed %s 生成失败：%s" % (seed, err.splitlines()[0]), file=sys.stderr)
                if not batch:
                    return 1
                continue
            rc = _emit(args, result, seed, size, default_size, batch, dt, attempts, times)
            if rc:
                return rc
            ok += 1
    except (KeyError, TypeError, ValueError) as e:     # 配置内容有误
        print("配置错误：%s: %s" % (type(e).__name__, e), file=sys.stderr)
        return 1
    if batch:
        print()
        print("批量 %d 个：成功 %d，失败 %d；平均尝试 %.2f 次（最多 %d）；平均耗时 %.2fs" % (
            len(seeds), ok, fail, (sum(attempts) / len(attempts) + 1) if attempts else 0,
            (max(attempts) + 1) if attempts else 0, sum(times) / len(times) if times else 0))
    return 0 if fail == 0 else 2


def _emit(args, result, seed, size, default_size, batch, dt, attempts, times):
    """写出一张图并打印；写盘失败返回 1。"""
    tag = option_tag(load_config(args.config), result["params"]["options"])
    out_dir = _seed_dir(args.out, seed, size if size is not None else default_size, default_size, tag)
    try:
        jp, hp = write_outputs(result, out_dir, preview=not args.no_preview)
    except OSError as e:
        print("写出失败：%s" % e, file=sys.stderr)
        return 1
    attempts.append(result["attempt"])
    times.append(dt)
    if batch:
        zs = {z["id"]: z for z in result["zone_info"]}
        print("seed %s  第 %d 次尝试  %.2fs  Z0 每物件 %.1f 格  %s" % (
            seed, result["attempt"] + 1, dt, zs["Z0"]["passable_per_object"], os.path.abspath(jp)))
    else:
        _print_single(result, jp, hp)
    if args.export:
        return _export(args, result, jp, out_dir, tag)
    return 0


def _export(args, result, jp, out_dir, tag):
    """--export / --install：把刚写出的 map.json 导出成 .vmap（不重新生成），可选装进游戏。"""
    from . import export_vmap
    from .vcmi_tool import ToolError
    out = os.path.join(out_dir, "xiuxian-seed%s%s.vmap" % (result["seed"], tag))
    print()
    try:
        r = export_vmap.export(map_json=jp, out=out, install=args.install, check=not args.no_check)
    except (ValueError, RuntimeError, OSError, ToolError) as e:
        print("导出失败：%s" % e, file=sys.stderr)
        return 1
    return export_vmap.print_result(r)


if __name__ == "__main__":
    sys.exit(main())
