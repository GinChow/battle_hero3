"""生成选项的命令行参数（第九轮）：`python3 -m mapgen` 与 `python3 -m mapgen.export_vmap` 共用同一份定义和校验。

- add_generation_args(ap)：加上 --symmetry、--preset、--water-ratio、--continents、--islands、--center-island、
  --underground、--caves、--underground-share、--underground-share-w1、--underground-center；
- options_from_args(args)：把命令行转成 generate(options=...) 的字典（数值的格式错误抛中文 ValueError）；
  取值范围、组合是否合法由 generator.resolve_options 统一校验；
- option_tag(cfg, opts)：文件名 / 目录名后缀（ASCII，预设名除外），与默认值、预设都相同时为空；
- option_title(cfg, opts, seed)：游戏里显示的地图名，如「修仙宗门争霸 · seed 7 · 水30% · 2陆 · 6岛 · 4洞」。
"""
import re

from .generator import SYMMETRIES, resolve_options

# 选项键 → 命令行参数名（报错时用）
OPTION_FLAGS = {
    "symmetry": "--symmetry", "preset": "--preset", "water_ratio": "--water-ratio", "continents": "--continents",
    "islands": "--islands", "center_island": "--center-island", "underground": "--underground", "caves": "--caves",
    "underground_share": "--underground-share", "underground_share_w1": "--underground-share-w1",
    "underground_center": "--underground-center",
}


def add_generation_args(ap):
    g = ap.add_argument_group("生成选项（两个命令通用；单独给出的参数覆盖 --preset）")
    g.add_argument("--symmetry", choices=SYMMETRIES, default=None,
                   help="fair（默认）= 公平但不对称：整图独立生成，四家内容同类同量、位置不同，按 ±10%% 检查路程；"
                        "rotational = 90° 旋转对称（只支持全陆地、单层）")
    g.add_argument("--preset", default=None, help="预设：大陆 / 内海 / 多岛 / 群岛 / 地下（见配置 presets）")
    g.add_argument("--water-ratio", default=None, metavar="R", help="水面比例 0–0.6（默认 0.15）；不给 --size 时按它自动定边长")
    g.add_argument("--continents", default=None, metavar="N",
                   help="大陆数 1 / 2 / 4：1 = 四家同一块大陆；2 = 两家一块；4 = 一家一块（≥ 2 时中央区为岛，需要水面）")
    g.add_argument("--islands", default=None, metavar="N", help="额外小岛数 0–12（每个中立区 n//4 个，余数放中央区周围；需要水面）")
    g.add_argument("--center-island", action="store_true", default=None, help="中央区四周环海（内海；需要水面）")
    g.add_argument("--underground", action="store_true", default=None, help="生成地下层（与地表同大，默认 4 个洞）")
    g.add_argument("--caves", default=None, metavar="N", help="地下洞穴数 1–8（给了就自动开地下层；默认 4：每个中立区一个）")
    g.add_argument("--underground-share", default=None, metavar="R",
                   help="每个中立区第二、三波一次性内容挪到地下的比例 0–0.6（默认 0.25）")
    g.add_argument("--underground-share-w1", default=None, metavar="R", help="第一波挪到地下的比例 0–0.6（默认 0.10）")
    g.add_argument("--underground-center", default=None, metavar="R",
                   help="中央区一次性内容挪到地下的比例 0–0.5（默认 0；需要洞穴 ≥ 5 个）")
    return g


def _num(args, attr, kind):
    v = getattr(args, attr)
    if v is None:
        return None
    flag = "--" + attr.replace("_", "-")
    try:
        return kind(str(v).strip())
    except ValueError:
        raise ValueError("%s 应为%s，收到 %r" % (flag, "整数" if kind is int else "数字", v)) from None


def options_from_args(args):
    """命令行 → options 字典（None 表示没给）。"""
    return {"symmetry": args.symmetry, "preset": args.preset,
            "water_ratio": _num(args, "water_ratio", float), "continents": _num(args, "continents", int),
            "islands": _num(args, "islands", int), "center_island": args.center_island,
            "underground": args.underground, "caves": _num(args, "caves", int),
            "underground_share": _num(args, "underground_share", float),
            "underground_share_w1": _num(args, "underground_share_w1", float),
            "underground_center": _num(args, "underground_center", float)}


def _pct(x):
    return "%g" % round(x * 100, 1)


def _base(cfg, opts):
    """同一预设、同一对称方式下什么都不改时的选项（比较用）。"""
    return resolve_options(cfg, {"preset": opts.get("preset"), "symmetry": opts.get("symmetry")})


def option_tag(cfg, opts):
    """文件名后缀：-<预设名>、-rot，再加与“默认值 / 预设”不同的项：w30（水面 30%）、c2（大陆数）、i6（小岛数）、ci / noci（中央岛）、
    cv4（地下层 4 个洞）/ noug、us30（第二三波地下比例 %）、us1_20（第一波 %）、uc10（中央区地下 %）。默认参数时为空（文件名与以前相同）。"""
    base = _base(cfg, opts)
    toks = []
    if opts.get("preset"):
        toks.append(re.sub(r"[^0-9A-Za-z_一-鿿-]", "_", opts["preset"]))
    if opts.get("symmetry") == "rotational":
        toks.append("rot")
    if opts["water_ratio"] != base["water_ratio"]:
        toks.append("w" + _pct(opts["water_ratio"]))
    if opts["continents"] != base["continents"]:
        toks.append("c%d" % opts["continents"])
    if opts["islands"] != base["islands"]:
        toks.append("i%d" % opts["islands"])
    if opts["center_island"] != base["center_island"] and opts["continents"] == 1:
        toks.append("ci" if opts["center_island"] else "noci")
    if opts["underground"]:
        if not base["underground"] or opts["caves"] != base["caves"]:
            toks.append("cv%d" % opts["caves"])
        if opts["underground_share"] != base["underground_share"]:
            toks.append("us" + _pct(opts["underground_share"]))
        if opts["underground_share_w1"] != base["underground_share_w1"]:
            toks.append("us1_" + _pct(opts["underground_share_w1"]))
        if opts["underground_center"] != base["underground_center"]:
            toks.append("uc" + _pct(opts["underground_center"]))
    elif base["underground"]:
        toks.append("noug")
    return "".join("-" + t for t in toks)


def option_title(cfg, opts, seed):
    """游戏里显示的地图名：修仙宗门争霸 · seed 7 · [预设 ·] 水30% · 2陆 · 6岛 [· 中央岛] [· 4洞]。"""
    parts = ["修仙宗门争霸", "seed %s" % seed]
    if opts.get("preset"):
        parts.append(opts["preset"])
    if opts.get("symmetry") == "rotational":
        parts.append("旋转对称")
        return " · ".join(parts)
    parts += ["水" + _pct(opts["water_ratio"]) + "%", "%d陆" % opts["continents"], "%d岛" % opts["islands"]]
    if opts["center_island"] and opts["continents"] == 1:
        parts.append("中央岛")
    if opts["underground"]:
        parts.append("%d洞" % opts["caves"])
        d = resolve_options(cfg, {"symmetry": "fair"})
        if (opts["underground_share_w1"], opts["underground_share"]) != (d["underground_share_w1"], d["underground_share"]):
            parts.append("地下 %s/%s%%" % (_pct(opts["underground_share_w1"]), _pct(opts["underground_share"])))
        if opts["underground_center"]:
            parts.append("中央地下 %s%%" % _pct(opts["underground_center"]))
    return " · ".join(parts)
