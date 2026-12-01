"""自然地形布局（--symmetry fair，默认）：整张图一次生成，不复制四分之一。

做法：
  - 高度场：分形噪声（多层值噪声叠加）+ 域扭曲，等高线弯曲自然；
  - 分区：加权 Voronoi，每个分区各有一张扭曲噪声扰动边界；种子按 B0 / Z0 的基准位置旋转后各自独立抖动，
    再按面积迭代调权重，让四个出生区、四个中立区的面积接近；
  - 分区之间用山脉（mountain，宽 2–4 格）或河道（river，宽 2 格，不可涉水）隔开，不再是 2 格山崖；
    关口开在山口（pass，山脉里挖出的通道）或浅滩（ford，河道里可走的两格）；
  - 地表按灵脉五行着色（见 config natural.ground），分区交界处平地类型互相渗一点，过渡自然；
  - 公平：四家出生区内容的类型、数量、守军、奖励完全相同，位置不同；位置用“路程画像”配对
    （content.Placer.pick_fair），布局层的公平检查（主城到相邻中立区最近格、到中枢、出生区可通行面积）
    在本模块末尾做，不过就抛 GenError 换子种子重试。
"""
import math

from .grid import CENTER, FractalNoise, ValueNoise, bfs, components, path_between, rot_point, zone_id, zone_kind, zone_name
from .layout import (BARRIERS, ROADS, GenError, MapState, _clear_ok, _expand, _pocket_cells, build_hub,
                     pocket_candidates, seal_unreachable)

DEFAULT_GROUND = {"elements": {}, "center": [["grass", "swamp"]], "plain_types": ["grass", "dirt", "lava"],
                  "blend_width": 3, "blend_cell": 3}


_DEBUG = False


def ratio(vals):
    """max / min；全为 0 时为 1，最小值为 0 而最大值不为 0 时为无穷大。"""
    lo, hi = min(vals), max(vals)
    if hi <= 0:
        return 1.0
    if lo <= 0:
        return float("inf")
    return hi / lo


# ---------------------------------------------------------------- 高度场

def build_height(st, rng):
    hc = st.cfg["natural"]["height"]
    sc = st.scale
    fn = FractalNoise(rng, st.w, st.w, hc["cell"] * sc, hc["octaves"], hc["persistence"], hc["warp"] * sc,
                      hc.get("warp_cell", hc["cell"]) * sc)
    g = st.grid
    raw = [fn(*g.xy(i)) for i in g.surface()]
    lo, hi = min(raw), max(raw)
    st.height = [(v - lo) / (hi - lo or 1) for v in raw]


# ---------------------------------------------------------------- 分区

def build_zones(st, rng):
    cfg, nz = st.cfg["zones"], st.cfg["natural"]["zones"]
    g, w, m, sc = st.grid, st.w, st.m, st.scale
    seeds = []

    def pos(spec, jit, k):
        (u, v), (ju, jv) = spec["pos"], jit
        u, v = u + rng.uniform(-ju, ju), v + rng.uniform(-jv, jv)
        return rot_point(w, m + u * m, m + v * m, k)

    for k in range(4):
        seeds.append([k, pos(cfg["seeds"]["birth"], nz["jitter_birth"], k), cfg["seeds"]["birth"]["weight"]])
    for k in range(4):
        seeds.append([4 + k, pos(cfg["seeds"]["neutral"], nz["jitter_neutral"], k), cfg["seeds"]["neutral"]["weight"]])
    seeds.append([CENTER, (float(m), float(m)), cfg["seeds"]["center"]["weight"]])
    # 几张公共扭曲噪声，每个分区取随机组合 → 各分区边界扰动互不相同，且不旋转平均
    nf = nz.get("noise_fields", 4)
    fields = [FractalNoise(rng, w, w, nz["noise_cell"] * sc, 3, 0.5, nz["noise_warp"] * sc) for _ in range(nf)]
    cells = list(g.surface())
    fv = [[f(*g.xy(i)) - 0.5 for i in cells] for f in fields]
    amp = nz["noise_amp"] * sc
    pert, dist = [], []
    for zid, (sx, sy), _ in seeds:
        coef = [rng.gauss(0, 1) for _ in range(nf)]
        norm = math.sqrt(sum(c * c for c in coef)) or 1.0
        coef = [c / norm * amp * 2 for c in coef]
        pert.append([sum(c * fv[a][i] for a, c in enumerate(coef)) for i in cells])
        dist.append([math.hypot(g.xy(i)[0] - sx, g.xy(i)[1] - sy) for i in cells])
    wts = [s[2] for s in seeds]
    groups = [list(range(0, 4)), list(range(4, 8))]
    lim = cfg["area_limits"]
    c_target = (lim["center"][0] + lim["center"][1]) / 2 * sc * sc * nz.get("center_area_share", 0.75)
    keep = st.cfg["center_hub"]["radius"] + 3          # 中枢一圈外再留 2 格，强制归中央区

    def assign():
        out = [0] * len(cells)
        for i in cells:
            x, y = g.xy(i)
            if max(abs(x - m), abs(y - m)) <= keep:
                out[i] = CENTER
                continue
            best, bz = None, 0
            for z in range(9):
                d = dist[z][i] / wts[z] + pert[z][i]
                if best is None or d < best:
                    best, bz = d, z
            out[i] = seeds[bz][0]
        return out

    zone = assign()
    for _ in range(nz.get("balance_iterations", 8)):
        area = [0] * 9
        for i in cells:
            area[zone[i]] += 1
        done = True
        rate = nz.get("balance_rate", 0.5)
        clamp = lambda v, kind: min(max(v, lim[kind][0] * sc * sc * 1.08), lim[kind][1] * sc * sc * 0.92)
        targets = [(grp, clamp(sum(area[z] for z in grp) / len(grp), zone_kind(grp[0]))) for grp in groups]
        targets.append(([CENTER], c_target))
        for grp, tgt in targets:
            for z in grp:
                if abs(area[z] - tgt) > nz.get("balance_tolerance", 0.02) * tgt:
                    done = False
                wts[z] *= (tgt / max(area[z], 1)) ** rate
        if done:
            break
        zone = assign()
    for i in cells:
        st.zone[i] = zone[i]
    st.zone[g.center] = CENTER
    for _ in range(6):
        changed = False
        for zid in range(9):
            comps = components(g, [i for i in cells if st.zone[i] == zid])
            for comp in comps[1:]:
                for i in comp:
                    cnt = {}
                    for j in g.neighbors4[i]:
                        if st.zone[j] != zid:
                            cnt[st.zone[j]] = cnt.get(st.zone[j], 0) + 1
                    if cnt:
                        st.zone[i] = max(sorted(cnt), key=lambda k: cnt[k])
                        changed = True
        if not changed:
            break
    for zid in range(9):
        zc = [i for i in cells if st.zone[i] == zid]
        if len(components(g, zc)) != 1:
            raise GenError("分区 %s 不连通" % zone_name(zid))
        kind = zone_kind(zid)
        lo, hi = lim[kind][0] * sc * sc, lim[kind][1] * sc * sc
        if not lo <= len(zc) <= hi:
            raise GenError("分区 %s 面积 %d 不在 [%d, %d]" % (zone_name(zid), len(zc), int(lo), int(hi)))
    st.zone_seeds = {s[0]: s[1] for s in seeds}


# ---------------------------------------------------------------- 灵脉五行与地表

def assign_elements(st, rng, lineages):
    """出生区 = 开局灵脉；中立区从“不与两侧出生区相同”的五行里抽；中央区无五行。"""
    els = st.cfg["elements"]
    for k in range(4):
        st.zone_element[k] = lineages[k]["element"]
    for k in range(4):
        excl = {lineages[k]["element"], lineages[(k + 1) % 4]["element"]}
        al = [e for e in els if e not in excl] or list(els)
        st.zone_element[4 + k] = rng.choice(al)
    st.zone_element[CENTER] = None


def paint_ground(st, rng, blend=True):
    """按分区五行写地表类型：平地（含主路、乱石、山脉底下）用 VCMI 移动费用 100 的类型，困难地形用第二种。
    blend：分区交界 blend_width 格内，平地按噪声渗入相邻分区的平地类型。"""
    gc = st.cfg.get("natural", {}).get("ground") or DEFAULT_GROUND     # 旧配置没有 natural 段：全图草地 + 沼泽
    g = st.grid
    pal = {}
    for z in range(9):
        el = st.zone_element.get(z)
        pal[z] = (tuple(rng.choice(gc["center"])) if z == CENTER or el not in gc["elements"]
                  else tuple(gc["elements"][el]))
    st.zone_ground = pal
    plain_ok = set(gc["plain_types"])
    for z, (p, _) in pal.items():
        if p not in plain_ok:
            raise ValueError("配置错误：%s 的平地类型 %s 不是移动费用 100 的地表（%s）" % (zone_name(z), p, sorted(plain_ok)))
    foreign, fd = {}, {}
    if blend:
        bw = gc.get("blend_width", 3)
        noise = ValueNoise(rng, st.w, st.w, max(2, gc.get("blend_cell", 3)))
        front = []
        for i in g.surface():
            for j in g.neighbors4[i]:
                if st.zone[j] != st.zone[i] and st.zone[j] is not None:
                    foreign[i], fd[i] = st.zone[j], 1
                    front.append(i)
                    break
        while front:
            nxt = []
            for i in front:
                if fd[i] >= bw:
                    continue
                for j in g.neighbors4[i]:
                    if j not in fd and st.zone[j] == st.zone[i]:
                        fd[j], foreign[j] = fd[i] + 1, foreign[i]
                        nxt.append(j)
            front = nxt
    for i in range(g.n):
        if g.level(i) > 0:
            continue
        t = st.terrain[i]
        if st.water[i]:
            st.ground[i] = "water"
            continue
        if t == "river":                 # 河道（第十轮）：地表是陆地（导出时画河流贴图、铺障碍物），不再是水面
            st.ground[i] = pal[st.zone[i]][0]
            continue
        p, d = pal[st.zone[i]]
        if t in ("forest", "hill", "slope"):
            st.ground[i] = d
            continue
        st.ground[i] = p
        if i in foreign:
            bw = gc.get("blend_width", 3)
            share = 0.5 * (1 - (fd[i] - 1) / bw)
            x, y = g.xy(i)
            if noise(x, y) < share:
                st.ground[i] = pal[foreign[i]][0]


# ---------------------------------------------------------------- 屏障：山脉、河道

def _gated_pairs(st):
    out = set()
    for spec in st.cfg["connections"]["list"]:
        for k in range(4):
            out.add(frozenset((zone_id(_expand(spec["a"], k)), zone_id(_expand(spec["b"], k)))))
    return out


def build_barriers(st, rng):
    bc = st.cfg["natural"]["barriers"]
    g = st.grid
    gated = _gated_pairs(st)
    kinds = {}
    for pair in sorted(gated, key=sorted):
        kinds[pair] = "river" if rng.random() < bc["river_share"] else "mountain"
    pairs_of = {}
    for i in g.surface():
        if st.water[i]:
            continue
        others = {st.zone[j] for j in g.neighbors8[i] if st.zone[j] != st.zone[i] and not st.water[j]}
        if others:
            pairs_of[i] = {frozenset((st.zone[i], o)) for o in others}
    # 河道要入海（第十轮）：分界带碰不到海的两区（如没有水时、中立区与中央区之间）只能是山脉
    wet = set()
    for i, ps in pairs_of.items():
        if len(ps) == 1 and any(st.water[j] for j in g.neighbors8[i]):   # 三区交界的格不算（那里多半是山）
            wet |= ps
    for pair in kinds:
        if kinds[pair] == "river" and pair not in wet:
            kinds[pair] = "mountain"
    st.barrier_kinds = {tuple(sorted(p)): k for p, k in kinds.items()}
    band = {}
    for i, ps in pairs_of.items():
        ks = {kinds.get(p, "mountain") for p in ps}
        band[i] = "mountain" if "mountain" in ks else "river"
    for i, k in band.items():
        st.terrain[i] = k
    # 山脉加厚：离山脉带 1–2 格、高度场偏高的格也变成山
    mtn = [i for i, k in band.items() if k == "mountain"]
    d = bfs(g, mtn, lambda j: j not in band and g.level(j) == 0 and not st.water[j])
    th = bc["mountain_extra"]
    keep = st.cfg["center_hub"]["radius"] + 1
    thick = {}
    for i in g.surface():
        x, y = g.xy(i)
        if 1 <= d[i] <= len(th) and st.height[i] > th[d[i] - 1] and max(abs(x - st.m), abs(y - st.m)) > keep:
            st.terrain[i] = "mountain"
            thick.setdefault(st.zone[i], []).append(i)
    # 加厚不能把分区内部切成两块：切开了就撤销该区的加厚（只剩几格的小碎块直接并进山里）
    for z, added in thick.items():
        before = len(components(g, [i for i in g.surface() if st.zone[i] == z and not st.water[i]
                                    and (st.terrain[i] not in BARRIERS or i in added)], diag=True))
        comps = components(g, [i for i in g.surface() if st.zone[i] == z and st.terrain[i] not in BARRIERS
                               and not st.water[i]], diag=True)
        if len(comps) > before and len(comps[before]) > 6:
            for i in added:
                st.terrain[i] = "plain"
        else:
            for comp in comps[before:]:
                for i in comp:
                    st.terrain[i] = "mountain"
    rivers = {}
    for i, k in band.items():
        if k != "river":
            continue
        for j in g.neighbors8[i]:
            if st.zone[j] != st.zone[i] and band.get(j) == "river":
                rivers.setdefault(tuple(sorted((st.zone[i], st.zone[j]))), set()).update((i, j))
    st.rivers = [{"between": [zone_name(a), zone_name(b)], "cells": sorted(c)} for (a, b), c in sorted(rivers.items())]


# ---------------------------------------------------------------- 关口：山口、浅滩

def _gate_candidates(st, za, zb):
    g = st.grid
    clear = st.cfg["connections"]["gate_clearance"]
    hubr = st.cfg["center_hub"]["radius"] + 3
    cands = []
    for a in g.surface():
        if st.zone[a] != za or st.water[a]:
            continue
        ax, ay = g.xy(a)
        if max(abs(ax - st.m), abs(ay - st.m)) <= hubr:
            continue
        for b in g.neighbors4[a]:
            if st.zone[b] != zb or st.water[b]:
                continue
            ok = True
            for c in (a, b):
                cx, cy = g.xy(c)
                if not (clear <= cx < g.w - clear and clear <= cy < g.h - clear):
                    ok = False
                    break
                for dy in range(-clear, clear + 1):
                    for dx in range(-clear, clear + 1):
                        j = g.idx(cx + dx, cy + dy)
                        # 关口离海至少 clear 格：VCMI 的地形校正会把贴着海的一两格陆地改成水，关口就断了
                        if st.zone[j] not in (za, zb) or st.water[j]:
                            ok = False
            if ok:
                # 屏障薄的地方优先（两侧紧挨着分区内部）
                thin = all(any(st.zone[j] == st.zone[c] and st.terrain[j] not in BARRIERS for j in g.neighbors8[c])
                           for c in (a, b))
                cands.append((a, b, thin))
    if not cands:
        raise GenError("%s–%s 没有合适的关口位置" % (zone_name(za), zone_name(zb)))
    if any(t for _, _, t in cands):
        cands = [c for c in cands if c[2]]
    mx = sum(g.xy(a)[0] + g.xy(b)[0] for a, b, _ in cands) / (2 * len(cands))
    my = sum(g.xy(a)[1] + g.xy(b)[1] for a, b, _ in cands) / (2 * len(cands))
    mid = lambda ab: math.hypot((g.xy(ab[0])[0] + g.xy(ab[1])[0]) / 2 - mx, (g.xy(ab[0])[1] + g.xy(ab[1])[1]) / 2 - my)
    cands.sort(key=lambda ab: (mid(ab), ab[0], ab[1]))
    return [(a, b, mid((a, b))) for a, b, _ in cands]


def build_gates(st, rng):
    """关口：中立区–中央区的取边界中段；出生区–中立区的先定主城，再在边界中段附近挑“离主城步数”
    最接近四家共同目标的一处（目标 = 四家各自中段候选步数的中位数），减少布局级公平重试。"""
    from .water import sea_gates, water_opts
    g = st.grid
    cisl = water_opts(st.cfg)[3]
    st.sea_gate_ferries = {}
    for spec in st.cfg["connections"]["list"]:
        picks = {}
        za0 = zone_id(_expand(spec["a"], 0))
        if cisl and CENTER in (za0, zone_id(_expand(spec["b"], 0))):
            # 中央区是岛：中立区–中央区的关口改成海路（渡口 → 登岸滩），原关口守军站在登岸滩上
            lanes = sea_gates(st, rng)
            for k in range(4):
                za, zb = zone_id(_expand(spec["a"], k)), zone_id(_expand(spec["b"], k))
                zz = za if za != CENTER else zb
                f, b = lanes[zz - 4]
                st.sea_gate_ferries[k] = f
                cells = [f, b] if za == zz else [b, f]
                st.gates.append({"a": za, "b": zb, "k": k, "kind": "sea", "cells": cells, "passage": [b],
                                 "guard": spec["guard"], "orbit": spec["a"] + "–" + spec["b"]})
            continue
        if za0 < 4 and st.towns[0] is not None:
            rows = {}
            for k in range(4):
                za, zb = zone_id(_expand(spec["a"], k)), zone_id(_expand(spec["b"], k))
                inner = lambda j, za=za: st.zone[j] == za and st.terrain[j] not in BARRIERS and not st.water[j]
                d0 = bfs(g, [st.towns[k]], inner)
                comp = {j for j in g.surface() if d0[j] >= 0}
                st._town_comp = getattr(st, "_town_comp", {})
                st._town_comp[za] = comp
                # 可以穿过屏障带（关口通道会挖开），但不能借道主城走不到的本区其他小块
                d = bfs(g, [st.towns[k]], lambda j, za=za, comp=comp: st.zone[j] == za and not st.water[j]
                        and (j in comp or st.terrain[j] in BARRIERS))
                cs = [(a, b, md, d[a]) for a, b, md in _gate_candidates(st, za, zb) if d[a] > 0]
                if not cs:
                    raise GenError("%s 主城到不了通往 %s 的边界" % (zone_name(za), zone_name(zb)))
                rows[k] = cs
            mids = sorted(sorted(c[3] for c in cs[:max(1, len(cs) // 3)])[len(cs[:max(1, len(cs) // 3)]) // 2]
                          for cs in rows.values())
            tgt = (mids[1] + mids[2]) / 2
            for k, cs in rows.items():
                best = min(abs(c[3] - tgt) for c in cs)
                pool = [c for c in cs if abs(c[3] - tgt) <= best + 0.5]
                pool.sort(key=lambda c: (c[2], c[0], c[1]))
                a, b = rng.choice(pool[:3])[:2]
                picks[k] = (a, b)
        else:
            for k in range(4):
                za, zb = zone_id(_expand(spec["a"], k)), zone_id(_expand(spec["b"], k))
                cs = _gate_candidates(st, za, zb)
                a, b, _ = rng.choice(cs[:max(1, len(cs) // 3)])
                picks[k] = (a, b)
        for k in range(4):
            za, zb = zone_id(_expand(spec["a"], k)), zone_id(_expand(spec["b"], k))
            a, b = picks[k]
            passage = [a, b]
            for c, zz in ((a, za), (b, zb)):
                comp = getattr(st, "_town_comp", {}).get(zz)
                ok_in = lambda j, zz=zz, comp=comp: (st.zone[j] == zz and st.terrain[j] not in BARRIERS and not st.water[j]
                                                     and (comp is None or j in comp))
                if not any(ok_in(j) for j in g.neighbors8[c]):
                    d = bfs(g, [c], lambda j, zz=zz: st.zone[j] == zz and not st.water[j])
                    inner = [j for j in g.surface() if ok_in(j) and d[j] > 0]
                    if not inner:
                        raise GenError("关口接不到分区内部")
                    tgt = min(inner, key=lambda j: (d[j], j))
                    p = path_between(g, c, [tgt], lambda j, zz=zz: 1 if st.zone[j] == zz and not st.water[j] else None)
                    if p is None:
                        raise GenError("关口接不到分区内部")
                    passage.extend(p[1:-1])
            kind = "pass"
            for c in passage:
                if st.terrain[c] == "river":
                    st.terrain[c] = "ford"
                    kind = "ford"
                elif st.terrain[c] in BARRIERS:
                    st.terrain[c] = "plain"
                st.reserved.add(c)
            st.gates.append({"a": za, "b": zb, "k": k, "kind": kind, "cells": passage[:2], "passage": passage,
                             "guard": spec["guard"], "orbit": spec["a"] + "–" + spec["b"]})


def gate_cell(st, za, zb):
    for gt in st.gates:
        if gt["a"] == za and gt["b"] == zb:
            return gt["cells"][0]
        if gt["a"] == zb and gt["b"] == za:
            return gt["cells"][1]
    raise KeyError((za, zb))


# ---------------------------------------------------------------- 主城与空城址

def _centroid(st, zid):
    g = st.grid
    cells = [i for i in g.surface() if st.zone[i] == zid]
    return sum(g.xy(i)[0] for i in cells) / len(cells), sum(g.xy(i)[1] for i in cells) / len(cells)


def _steps(st, src, zid):
    """分区内（不过屏障）的步数。"""
    return bfs(st.grid, [src], lambda j: st.zone[j] == zid and st.terrain[j] not in BARRIERS and not st.water[j])


def place_towns(st, rng):
    """主城放在出生区重心附近（离屏障至少 3 格，四周 5×5 都是本区内部）。"""
    g = st.grid
    for k in range(4):
        cx, cy = _centroid(st, k)
        cands = [i for i in g.surface() if st.zone[i] == k and _clear_ok(st, i, k, 2)]
        if not cands:
            raise GenError("出生区 %s 放不下主城" % zone_name(k))
        cands.sort(key=lambda i: (math.hypot(g.xy(i)[0] - cx, g.xy(i)[1] - cy), i))
        st.towns[k] = rng.choice(cands[:6])
        _clear_around(st, st.towns[k])


def place_sites(st, rng):
    """空城址放在中立区重心附近；中立区被海峡切开时放在与顺时针侧主城（B_k）相连的那一半。"""
    from .water import _half_of
    g = st.grid
    for k in range(4):
        zid = 4 + k
        half = _half_of(st, zid, k)
        cx, cy = _centroid(st, zid)
        cands = [i for i in g.surface() if st.zone[i] == zid and _clear_ok(st, i, zid, 1) and (half is None or i in half)]
        if not cands:
            raise GenError("中立区 %s 放不下空城址" % zone_name(zid))
        cands.sort(key=lambda i: (math.hypot(g.xy(i)[0] - cx, g.xy(i)[1] - cy), i))
        st.city_sites[k] = rng.choice(cands[:6])
        _clear_around(st, st.city_sites[k])


def _clear_around(st, c):
    g = st.grid
    x, y = g.xy(c)
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            st.town_clear.add(g.idx(x + dx, y + dy))


# ---------------------------------------------------------------- 主路

def build_roads(st, rng):
    g = st.grid
    noise = ValueNoise(rng, st.w, st.w, 6)
    blocked = lambda j: st.terrain[j] in BARRIERS or st.terrain[j] == "rock" or st.water[j] or j in st.hub_cells

    def cost_in(region):
        def f(j):
            if j not in region or blocked(j):
                return None
            if st.terrain[j] in ("road", "slope", "ford"):
                return 0.35
            x, y = g.xy(j)
            return 1.0 + 1.6 * noise(x, y)
        return f

    def lay(start, goal, region):
        p = path_between(g, start, [goal], cost_in(region))
        if p is None:
            raise GenError("主路不通")
        for c in p:
            if st.terrain[c] == "plain":
                st.terrain[c] = "road"
        return p

    region = {z: {i for i in g.surface() if st.zone[i] == z} for z in range(9)}
    ferries = [c for grp in getattr(st, "ferry_groups", []) for c in grp["cells"].values()]
    for k in range(4):
        lay(st.towns[k], gate_cell(st, k, 4 + k), region[k])
        lay(st.towns[k], gate_cell(st, k, 4 + (k - 1) % 4), region[k])
        for f in ferries:
            if st.zone[f] == k:
                lay(st.towns[k], f, region[k])
    # 中立区：每块陆地（被海峡切开时有两块）从空城址（不在这块上就用渡口或关口）连到这块上的关口和渡口
    for k in range(4):
        z = 4 + k
        targets = [gate_cell(st, z, o) for o in (k, (k + 1) % 4, CENTER)] + [f for f in ferries if st.zone[f] == z]
        land = [i for i in region[z] if not blocked(i) or i in targets or i == st.city_sites[k]]
        for comp in components(g, land, diag=True):
            cs = set(comp)
            here = [t for t in targets if t in cs]
            anchor = st.city_sites[k] if st.city_sites[k] in cs else (here[0] if here else None)
            for t in here:
                if t != anchor:
                    lay(anchor, t, cs)
    apps = [g.rot(st.hub_approach, k) for k in range(4)]
    for k in range(4):
        c = gate_cell(st, CENTER, 4 + k)
        cx, cy = g.xy(c)
        tgt = min(apps, key=lambda a: (math.hypot(g.xy(a)[0] - cx, g.xy(a)[1] - cy), a))
        lay(c, tgt, region[CENTER])
    bc = st.cfg["terrain"]
    for z in range(9):
        reg = region[z]
        for _ in range(bc.get("branch_max", 0)):
            roads = [i for i in reg if st.terrain[i] == "road"]
            d = bfs(g, roads, lambda j, reg=reg: j in reg and not blocked(j))
            far = [i for i in reg if d[i] > bc["branch_gap"]]
            if not far:
                break
            top = max(d[i] for i in far)
            start = rng.choice(sorted(i for i in far if d[i] >= top - 1))
            p = path_between(g, start, roads, cost_in(reg))
            if p is None:
                break
            for c in p:
                if st.terrain[c] == "plain":
                    st.terrain[c] = "road"


# ---------------------------------------------------------------- 区内地形

def build_terrain(st, rng):
    g, tc, nt = st.grid, st.cfg["terrain"], st.cfg["natural"]["terrain"]
    cell = max(2, int(round(tc["noise_cell"] * st.scale)))
    n1 = ValueNoise(rng, st.w, st.w, cell)
    n2 = FractalNoise(rng, st.w, st.w, (cell + 3), 3, 0.5, 3 * st.scale)
    n3 = ValueNoise(rng, st.w, st.w, cell + 4)
    shape = (lambda v: 1 - abs(2 * v - 1)) if tc.get("obstacle_style") == "ridge" else (lambda v: v)
    hw = nt.get("height_weight", 0.5)
    roads = [i for i in g.surface() if st.terrain[i] == "road"]
    dr = bfs(g, roads, lambda j: st.terrain[j] not in BARRIERS and not st.water[j])
    st.road_dist = dr
    margin = tc["road_margin"]
    cap = tc.get("road_distance_cap", 8)
    # 有水时水面顶替一部分乱石：水面比例达到 water.obstacle_full 时乱石减到 (1 − water.obstacle_cut)
    from .water import water_opts
    wr = water_opts(st.cfg)[0]
    cut = 1.0
    if wr > 0:
        wcf = st.cfg["water"]
        cut = 1 - wcf["obstacle_cut"] * min(1.0, wr / wcf["obstacle_full"])
    for z in range(9):
        kind = zone_kind(z)
        spec = dict(tc[kind], obstacle=tc[kind]["obstacle"] * cut)
        cells = [i for i in g.surface() if st.zone[i] == z and st.terrain[i] == "plain" and i not in st.reserved
                 and i not in st.pocket_cells]
        total = len(cells)
        x = lambda i: g.xy(i)
        elig = [i for i in cells if dr[i] > margin and i not in st.town_clear]
        elig.sort(key=lambda i: (-(shape(n1(*x(i))) + hw * st.height[i] + tc["road_distance_weight"] * min(dr[i], cap)), i))
        n_obs = min(len(elig), int(round(spec["obstacle"] * total)))
        for i in elig[:n_obs]:
            st.terrain[i] = "rock"
        rest = [i for i in cells if st.terrain[i] == "plain" and dr[i] >= 1 and i not in st.town_clear]
        rest.sort(key=lambda i: (-n2(*x(i)), i))
        n_diff = min(len(rest), int(round(spec["difficult"] * total)))
        for i in rest[:n_diff]:
            st.terrain[i] = "forest" if n3(*x(i)) < spec["forest_share"] else "hill"


# ---------------------------------------------------------------- 禁制密室

def _carve_pocket(st, c, side, kind, k):
    g = st.grid
    zid = st.zone[c]
    region = {i for i in g.surface() if st.zone[i] == zid}
    inner, ring, ent, out = _pocket_cells(st, c, side)
    for j in inner:
        st.terrain[j] = "plain"
    for j in ring:
        st.terrain[j] = "rock"
    st.terrain[ent] = "plain"
    if st.terrain[out] == "rock":
        st.terrain[out] = "plain"
    blocked = set(inner) | set(ring)
    road = {i for i in region if st.terrain[i] == "road"}
    p = path_between(g, out, road, lambda j: (None if (j not in region or j in blocked or st.terrain[j] in BARRIERS)
                                               else (3 if st.terrain[j] == "rock" else 1)))
    if p is None:
        raise GenError("密室接不到主路")
    for j in p:
        if st.terrain[j] == "rock":
            st.terrain[j] = "plain"
    pk = {"kind": kind, "zone": zid, "center": c, "entrance": ent, "outside": out,
          "inner": list(inner), "ring": list(ring), "orbit_index": k}
    idx = len(st.pockets)
    st.pockets.append(pk)
    for j in inner:
        st.pocket_cells[j] = idx
    st.reserved.update(ring)
    st.reserved.add(ent)
    return pk


def _soft_dist(st, src):
    """把乱石按 3 点算的路程（挑密室位置时用：密室中心格挖开前可能是乱石）。"""
    ct = dict(st.cost_table, rock=3)
    from .grid import travel
    return travel(st.grid, [src], [ct.get(t) for t in st.terrain], st.links())


def _profile(td, k, i, roles):
    return [td[(k + r) % 4][i] for r in roles]


def _dev(a, b):
    return max(abs(x - y) for x, y in zip(a, b))


def build_seal_pockets(st, rng):
    """每个中立区一个金丹禁制密室：Z0 的放在离关口和空城址最远的一带，其余三区按到两侧主城的路程配对。"""
    g = st.grid
    td = [_soft_dist(st, t) for t in st.towns]
    chosen = {}
    target = None
    for k in range(4):
        zid = 4 + k
        srcs = [gate_cell(st, zid, o) for o in (k, (k + 1) % 4, CENTER)] + [st.city_sites[k]]
        d = bfs(g, srcs, lambda j: st.zone[j] == zid and st.terrain[j] not in BARRIERS)
        cands = [cs for cs in pocket_candidates(st, zid, False) if not math.isinf(td[k][cs[0]])]
        if not cands:
            raise GenError("中立区 %s 放不下金丹禁制密室" % zone_name(zid))
        centers = sorted({c for c, _ in cands}, key=lambda c: (-d[c], c))
        top = centers[:max(4, len(centers) // 4)]
        if target is None:
            c = rng.choice(top)
            target = _profile(td, k, c, (0, 1))
        else:
            pool = centers[:max(8, len(centers) // 2)]
            best = min(_dev(_profile(td, k, c, (0, 1)), target) for c in pool)
            c = rng.choice(sorted(c for c in pool if _dev(_profile(td, k, c, (0, 1)), target) <= best + 0.5))
        sides = [s for cc, s in cands if cc == c]
        side = min(sides, key=lambda s: (st.road_dist[_pocket_cells(st, c, s)[3]], s))
        chosen[k] = (c, side)
    for k in range(4):
        c, side = chosen[k]
        _carve_pocket(st, c, side, "seal_jindan", k)


# ---------------------------------------------------------------- 传送阵

def build_portals(st, rng):
    """每个中立区一对传送阵：一端在区内主路旁、离通往中央的关口远，另一端在中央区外缘、本区所在的一侧。"""
    g = st.grid
    td = [st.dist_from([t]) for t in st.towns]
    dr = bfs(g, [i for i in g.surface() if st.terrain[i] == "road"], lambda j: st.terrain[j] not in BARRIERS)
    free = lambda i: (st.terrain[i] in ("plain", "forest", "hill") and i not in st.reserved
                      and i not in st.town_clear and i not in st.pocket_cells and not st.water[i])
    wall = [i for i in g.surface() if st.terrain[i] in BARRIERS or st.water[i]]
    dc = bfs(g, wall, lambda j: g.level(j) == 0)
    dcg = bfs(g, [gate_cell(st, CENTER, 4 + k) for k in range(4)],
              lambda j: st.zone[j] == CENTER and st.passable(j))
    ends = {}
    tgt_a = tgt_b = None
    for k in range(4):
        zid = 4 + k
        dz = bfs(g, [gate_cell(st, zid, CENTER)], lambda j, zid=zid: st.zone[j] == zid and st.passable(j))
        if zid in getattr(st, "split_zones", []):    # 被海峡切开的中立区：传送阵放在海峡小岛上
            from .water import build_islet
            islet = build_islet(st, zid, td)
            za = [i for i in islet if free(i)]
            pool_a = za
            st.islet_cells = getattr(st, "islet_cells", set()) | set(islet)
        else:
            za = [i for i in g.surface() if st.zone[i] == zid and free(i) and 1 <= dr[i] <= 2 and dz[i] > 0]
            if not za:
                raise GenError("中立区 %s 没有传送阵位置" % zone_name(zid))
            # 传送阵是通往中央的捷径，不能偏向某一家：先取到两侧主城路程最接近的一批，再在其中挑离通往中央的关口远的
            bal = lambda i: abs(td[k][i] - td[(k + 1) % 4][i])
            lo = min(bal(i) for i in za)
            even = [i for i in za if bal(i) <= lo + 2]
            even.sort(key=lambda i: (-dz[i], i))
            pool_a = even[:max(3, len(even) // 3)]
        if not za:
            raise GenError("中立区 %s 没有传送阵位置" % zone_name(zid))
        # 中央区一侧：外缘 2–3 格、方位在本中立区方向 ±50° 以内
        zx, zy = st.zone_seeds[zid]
        ang = math.atan2(zy - st.m, zx - st.m)
        cb = []
        for i in g.surface():
            if st.zone[i] != CENTER or not free(i) or not 2 <= dc[i] <= 3:
                continue
            x, y = g.xy(i)
            da = abs((math.atan2(y - st.m, x - st.m) - ang + math.pi) % (2 * math.pi) - math.pi)
            if da <= math.radians(50) and all(g.cheb(i, e) >= 3 for pr in ends.values() for e in pr):
                cb.append(i)
        if not cb:
            raise GenError("中央区外缘没有 %s 方向的传送阵位置" % zone_name(zid))
        cb.sort(key=lambda i: (-max(dcg[i], 0), i))
        pool_b = cb[:max(3, len(cb) // 3)]
        if tgt_a is None:
            a, b = rng.choice(pool_a), rng.choice(pool_b)
            tgt_a, tgt_b = _profile(td, k, a, (0, 1)), _profile(td, k, b, (0, 1, 2, 3))
        else:
            pa = min(_dev(_profile(td, k, i, (0, 1)), tgt_a) for i in pool_a + za)
            a = rng.choice(sorted(i for i in set(pool_a + za) if _dev(_profile(td, k, i, (0, 1)), tgt_a) <= pa + 0.5))
            pb = min(_dev(_profile(td, k, i, (0, 1, 2, 3)), tgt_b) for i in cb)
            b = rng.choice(sorted(i for i in cb if _dev(_profile(td, k, i, (0, 1, 2, 3)), tgt_b) <= pb + 0.5))
        ends[k] = (a, b)
    for k in range(4):
        a, b = ends[k]
        st.portals[a] = b
        st.portals[b] = a
        st.portal_pairs.append((a, b))
        st.reserved.update((a, b))
    st.reserved.update(getattr(st, "islet_cells", ()))     # 海峡小岛上只有传送阵


# ---------------------------------------------------------------- 面积与路程微调

def trim_birth_area(st):
    """出生区可通行面积拉平：比最小的一家多出 trim_slack 以上的，从挨着屏障的边缘格（按高度从高到低）补成山脉。"""
    g = st.grid
    slack = st.cfg["natural"].get("trim_slack", 0.04)
    passable = lambda z: g_surface_passable(st, z)
    sizes = [len(passable(k)) for k in range(4)]
    target = int(min(sizes) * (1 + slack))
    changed = False
    for k in range(4):
        for _ in range(12):
            cells = passable(k)
            extra = len(cells) - target
            if extra <= 0:
                break
            # 只从挨着山脉、河道的边缘补山；岸边和渡口一圈不动（不能堵住港口）
            edge = [i for i in cells if st.terrain[i] not in ROADS and i not in st.reserved and i not in st.town_clear
                    and i not in st.pocket_cells and not any(st.water[j] or j in st.boats for j in g.neighbors8[i])
                    and any(st.terrain[j] in BARRIERS for j in g.neighbors8[i])]
            if not edge:
                break
            edge.sort(key=lambda i: (-st.height[i], i))
            for i in edge[:extra]:
                st.terrain[i] = "mountain"
                changed = True
    return changed


def _metrics(st):
    td = [st.dist_from([t]) for t in st.towns]
    st._last_td = td           # 只有被采纳的调整才写进 st._tune_td（见 tune_fairness）
    zc = st._tune_zc         # 微调只在可通行格之间改地形，各区可通行格不变
    right = [min(td[k][i] for i in zc[4 + k]) for k in range(4)]
    left = [min(td[k][i] for i in zc[4 + (k - 1) % 4]) for k in range(4)]
    hub = [td[k][st.hub] for k in range(4)]
    out = {"right": right, "left": left, "hub": hub}
    birth = [grp for grp in getattr(st, "ferry_groups", []) if grp["kind"] == "birth"]
    if birth:
        out["ferry"] = [td[k][birth[0]["cells"][k]] for k in range(4)]
    return out


def g_surface_passable(st, z):
    return [i for i in st.grid.surface() if st.zone[i] == z and st.passable(i)]


def shortfall(groups, aim):
    """离目标比值的差额：每组 Σ max(0, 最大值/aim − v) + Σ max(0, v − 最小值×aim)。
    前一半奖励抬高偏近的一家，后一半奖励降低偏远的一家（并列时也能一家一家地挪）；0 表示各组都在目标以内。
    groups 为 {名字: [四家数值]}（布局微调和 content 的分波再平衡共用）。"""
    out = 0.0
    for v in groups.values():
        top, bot = max(v) / aim, min(v) * aim
        out += sum(max(0.0, top - x) for x in v) + sum(max(0.0, x - bot) for x in v)
    return out



def swap_score(groups, aim):
    """物件换位用的评分：每组超出 aim 的比值部分（×1000），超出时再加 min(并列最小的家数, 并列最大的家数)。
    后一项让“四家里两家偏近”这种情况可以一家一家地挪（挪一家时比值不变，但并列的家数变少）。"""
    out = 0.0
    for v in groups.values():
        r = ratio(v)
        if r > aim:
            lo, hi = min(v), max(v)
            out += (r - aim) * 1000 + min(sum(1 for x in v if x <= lo + 1e-9), sum(1 for x in v if x >= hi - 1e-9))
    return out


def _gate(st, za, zb):
    return next(gt for gt in st.gates if {gt["a"], gt["b"]} == {za, zb})


def _gate_end(st, gt, zid):
    """关口通道在分区 zid 一侧最靠里的格。"""
    g = st.grid
    own = [c for c in gt["passage"] if st.zone[c] == zid]
    return max(own, key=lambda c: (min(g.cheb(c, x) for x in gt["cells"]), c))


def _ring(st, center, zid, r):
    """分区 zid 内、与 center 切比雪夫距离恰为 r 的可通行格（浅滩除外）。8 方向每步距离最多变 1，
    所以从 center 走出 r 格以外必经这一圈；整圈改成山地，经过的路都多 1 点。"""
    g = st.grid
    cx, cy = g.xy(center)
    out = []
    for y in range(max(0, cy - r), min(g.h, cy + r + 1)):
        for x in range(max(0, cx - r), min(g.w, cx + r + 1)):
            if max(abs(x - cx), abs(y - cy)) != r:
                continue
            i = g.idx(x, y, g.level(center))
            if st.zone[i] == zid and st.passable(i) and st.terrain[i] != "ford":
                out.append(i)
    return out


def _moves(st, key, vals, aim):
    """候选调整，每个是要改成山地的格子列表（标签, 格子）。
    right / left：该家对应关口通道里的单格（通道是单格宽的咽喉，每格 +1 点）、出生区一侧出口外 1–2 圈；
    hub：① 该家两个关口在中立区一侧出口外第 r 圈（只影响这一家）；
         ② 某中立区通往中央的关口、传送阵在中央区一侧出口外第 r 圈（影响共用该中立区的两家）。"""
    moves = []
    top = max(vals) / aim
    low = [k for k in sorted(range(4), key=lambda k: (vals[k], k)) if vals[k] < top]
    for k in low:
        gr, gl = _gate(st, k, 4 + k), _gate(st, k, 4 + (k - 1) % 4)
        bf = [grp["cells"][k] for grp in getattr(st, "ferry_groups", []) if grp["kind"] == "birth"]
        if bf and key != "ferry":
            # 有水时最近路可能是坐船：本家渡口外加圈（只抬坐船的路）
            for r in (1, 2):
                moves.append((("bferry", k, r), _ring(st, bf[0], k, r)))
        # 主城外第 r 圈（r ≥ 3，避开城周 3×3）：这一家所有路程都 +1
        for r in (3, 4, 5):
            moves.append((("town", k, r), _ring(st, st.towns[k], k, r)))
        if key == "ferry":
            f = next(grp for grp in st.ferry_groups if grp["kind"] == "birth")["cells"][k]
            for r in (1, 2, 3):
                moves.append((("ferry", k, r), _ring(st, f, k, r)))
            continue
        if key in ("right", "left"):
            gt = gr if key == "right" else gl
            for c in gt["passage"]:
                if st.terrain[c] in ("plain", "road"):
                    moves.append((("cell", c), [c]))
            for r in (1, 2):
                moves.append((("ring", id(gt), k, r), _ring(st, _gate_end(st, gt, k), k, r)))
        else:
            for zz in (4 + k, 4 + (k - 1) % 4):
                pair = (k, (k + 1) % 4) if zz == 4 + k else ((k - 1) % 4, k)
                if all(vals[f] < top for f in pair):          # 两家都偏近时优先抬共用的一侧
                    gc = _gate(st, zz, CENTER)
                    pa, pb = st.portal_pairs[zz - 4]
                    pc = pb if st.zone[pb] == CENTER else pa
                    for r in (1, 2, 3, 4):
                        moves.insert(0, (("c", zz, r), _ring(st, _gate_end(st, gc, CENTER), CENTER, r)
                                         + _ring(st, pc, CENTER, r)))
            for r in (1, 2, 3, 4, 5):
                moves.append((("own", k, r), _ring(st, _gate_end(st, gr, 4 + k), 4 + k, r)
                              + _ring(st, _gate_end(st, gl, 4 + (k - 1) % 4), 4 + (k - 1) % 4, r)))
            for zz in (4 + k, 4 + (k - 1) % 4):
                gc = _gate(st, zz, CENTER)
                pa, pb = st.portal_pairs[zz - 4]
                pc = pb if st.zone[pb] == CENTER else pa
                for r in (1, 2, 3, 4):
                    moves.append((("c", zz, r), _ring(st, _gate_end(st, gc, CENTER), CENTER, r) + _ring(st, pc, CENTER, r)))
    return moves


def _path_back(st, d, goal):
    """沿最短路从 goal 倒推回起点（d 为起点出发的路程），返回途经格（不含传送）。"""
    g = st.grid
    cost = st.cost_table
    out, cur = [], goal
    for _ in range(g.n):
        if d[cur] == 0:
            break
        nxt = None
        c_here = cost.get(st.terrain[cur])
        for j in g.neighbors8[cur]:
            if c_here is not None and abs(d[j] + c_here - d[cur]) < 1e-9:
                nxt = j
                break
        if nxt is None:
            for a, b in st.links().items():
                if b == cur and abs(d[a] - d[cur]) < 1e-9:
                    nxt = a
                    break
        if nxt is None:
            break
        out.append(cur)
        cur = nxt
    return out


def _lower_moves(st, key, vals, aim):
    """偏远一家：把它最短路上的林地/山地（不含微调铺的）逐格改回平地，每格 −1 点。"""
    td = st._tune_td
    k = max(range(4), key=lambda k: (vals[k], -k))
    if key == "hub":
        goal = st.hub
    elif key == "ferry":
        goal = next(grp for grp in st.ferry_groups if grp["kind"] == "birth")["cells"][k]
    else:
        z = 4 + k if key == "right" else 4 + (k - 1) % 4
        goal = min((i for i in g_surface_passable(st, z)), key=lambda i: (td[k][i], i))
    tuned = set(st.tuned_cells)
    return [(("low", c), [c]) for c in _path_back(st, td[k], goal)
            if st.terrain[c] in ("forest", "hill") and c not in tuned and c not in st.reserved]


def tune_fairness(st):
    """布局级路程微调（只抬高、不降低）：在偏近一家的关口通道、出口外一圈铺山地（每处 +1 点），
    直到主城到顺/逆时针侧中立区最近格、到中枢三组都 ≤ tolerance − tune_margin，或用完 tune_steps 步。
    每步试候选调整，取第一个让“离门槛的差额之和”变小的。"""
    nc = st.cfg["natural"]
    aim = st.cfg["fairness"]["tolerance"] - nc.get("tune_margin", 0.02)
    st._tune_zc = {z: g_surface_passable(st, z) for z in range(4, 8)}
    mt = _metrics(st)
    st._tune_td = st._last_td
    used = set()
    st.tuned_cells = []
    for _ in range(nc.get("tune_steps", 40)):
        sf = shortfall(mt, aim)
        if sf <= 0:
            break
        moves = []
        for key in sorted(mt, key=lambda k: -ratio(mt[k])):
            if ratio(mt[key]) > aim:
                moves += _moves(st, key, mt[key], aim) + _lower_moves(st, key, mt[key], aim)
        done = False
        for tag, cells in moves:
            if tag in used:
                continue
            cells = list(dict.fromkeys(cells))
            if not cells:
                used.add(tag)
                continue
            lower = tag[0] == "low"
            cells = [c for c in cells if lower or st.terrain[c] in ("plain", "road")]
            old = [st.terrain[c] for c in cells]
            for c in cells:     # 主路上的格改成山道（仍是路，但 2 点），不让主路断开
                st.terrain[c] = "plain" if lower else ("slope" if st.terrain[c] == "road" else "hill")
            nm = _metrics(st)
            if _DEBUG:
                print("  try", tag, len(cells), nm)
            if shortfall(nm, aim) < sf - 1e-9:
                mt = nm
                st._tune_td = st._last_td
                used.add(tag)
                if not lower:
                    st.tuned_cells += cells
                done = True
                break
            for c, t in zip(cells, old):
                st.terrain[c] = t
            used.add(tag)
        if not done and nc.get("tune_pairs", 8):
            # 单步都不改善：前几个候选两两组合再试一次（一处抬高牵连另一组时，常要两处一起动）
            cand = [(tag, cells) for tag, cells in moves[:nc.get("tune_pairs", 8)]]
            for x in range(len(cand)):
                for y in range(x + 1, len(cand)):
                    (ta, ca), (tb, cb) = cand[x], cand[y]
                    cells = list(dict.fromkeys(ca + cb))
                    low_a, low_b = ta[0] == "low", tb[0] == "low"
                    if low_a != low_b or not cells:
                        continue
                    old = [st.terrain[c] for c in cells]
                    for c in cells:
                        if low_a:
                            st.terrain[c] = "plain"
                        elif st.terrain[c] in ("plain", "road"):
                            st.terrain[c] = "slope" if st.terrain[c] == "road" else "hill"
                    nm = _metrics(st)
                    if shortfall(nm, aim) < sf - 1e-9:
                        mt = nm
                        st._tune_td = st._last_td
                        if not low_a:
                            st.tuned_cells += [c for c, t in zip(cells, old) if t in ("plain", "road")]
                        done = True
                        break
                    for c, t in zip(cells, old):
                        st.terrain[c] = t
                if done:
                    break
        if not done:
            break
    st.road_dist = bfs(st.grid, [i for i in st.grid.surface() if st.terrain[i] in ROADS],
                       lambda j: st.terrain[j] not in BARRIERS and not st.water[j])


# ---------------------------------------------------------------- 布局级公平检查

def layout_fairness(st, td=None):
    """返回 [{"name", "values", "ratio", "ok"}]：主城到相邻中立区最近格（顺时针侧 / 逆时针侧）、到中枢、出生区可通行面积。
    td：已算好的四家路程（不给就现算）。"""
    g = st.grid
    tol = st.cfg["fairness"]["tolerance"]
    td = td or [st.dist_from([t]) for t in st.towns]
    st.town_dist = td
    zc = {z: [i for i in g.surface() if st.zone[i] == z and st.passable(i)] for z in range(9)}
    rows = []

    def add(name, vals, limit=tol, kind=None):
        r = ratio(vals)
        rows.append({"name": name, "values": [round(v, 2) for v in vals], "ratio": round(r, 4), "ok": r <= limit + 1e-9,
                     "tolerance": limit})
        if kind:
            rows[-1]["kind"] = kind

    add("主城→顺时针侧中立区最近格", [min(td[k][i] for i in zc[4 + k]) for k in range(4)])
    add("主城→逆时针侧中立区最近格", [min(td[k][i] for i in zc[4 + (k - 1) % 4]) for k in range(4)])
    add("主城→中央中枢", [td[k][st.hub] for k in range(4)])
    add("出生区可通行面积", [len(zc[k]) for k in range(4)], st.cfg["fairness"].get("birth_area_tolerance", tol))
    birth = [grp for grp in getattr(st, "ferry_groups", []) if grp["kind"] == "birth"]
    if birth:
        ports = birth[0]["cells"]
        walk = [td[k][ports[k]] for k in range(4)]
        add("主城→本家渡口", walk)
        # 海上进攻（第十轮）：从本家港口坐船到别家港口上岸（登船 2、每格 1、下船 2）
        from .water import port_cost, sea_attack_rows, sea_steps
        steps = {k: sea_steps(st, ports[k]) for k in range(4)}
        cost = [[0 if j == k else port_cost(st, steps[k], ports[j]) for j in range(4)] for k in range(4)]
        sea_tol = st.cfg["fairness"].get("sea_tolerance", tol)      # 海上进攻三行单独的容差（1.20）
        for name, vals in sea_attack_rows(walk, cost):
            add(name, vals, sea_tol, kind="sea")
    ents = [p["surface"] for p in getattr(st, "passages", [])]
    if ents:
        add("主城→最近地下入口", [min(td[k][s] for s in ents) for k in range(4)])
    return rows


# ---------------------------------------------------------------- 入口

def build_natural_layout(cfg, rngs, lineages):
    from .underground import build_underground, paint_underground, ug_opts
    from .water import (build_shores, build_water, init_ferry_groups, place_birth_ferries, place_neutral_ferries,
                        road_to_ferries)
    st = MapState(cfg, "fair", levels=2 if ug_opts(cfg)[0] else 1)
    for u in range(st.grid.plane, st.grid.n):
        st.terrain[u] = "rock"
    build_height(st, rngs("height"))
    build_zones(st, rngs("zones"))
    build_water(st, rngs("water"))
    assign_elements(st, rngs("elements"), lineages)
    build_barriers(st, rngs("barriers"))
    build_hub(st)
    place_towns(st, rngs("towns"))
    build_gates(st, rngs("gates"))
    init_ferry_groups(st)
    place_neutral_ferries(st, rngs("ferries"))
    place_sites(st, rngs("towns"))
    build_roads(st, rngs("roads"))
    build_terrain(st, rngs("terrain"))
    place_birth_ferries(st, rngs("ferries"))
    build_shores(st, rngs("shores"))
    road_to_ferries(st)
    build_seal_pockets(st, rngs("pockets"))
    build_portals(st, rngs("portals"))
    if getattr(st, "islands", None):
        d0 = st.dist_from(list(st.towns))       # 任一家坐船到得了即可（四块大陆时外角的海只有本家渡口）
        lost = [zone_name(isl["zone"]) for isl in st.islands if math.isinf(d0[isl["beach"]])]
        if lost:
            raise GenError("小岛所在的海没有渡口，坐船到不了（%s）" % "、".join(lost))
    seal_unreachable(st)
    if trim_birth_area(st):
        seal_unreachable(st)
    tune_fairness(st)
    if st.levels > 1:
        build_underground(st, rngs("underground"))
        seal_unreachable(st)
        paint_underground(st)
    paint_ground(st, rngs("ground"))
    st.layout_fairness = layout_fairness(st)
    bad = [r for r in st.layout_fairness if not r["ok"]]
    if bad:
        raise GenError("公平检查未过（布局）：" + "；".join("%s %s（比值 %.3f）" % (r["name"], r["values"], r["ratio"]) for r in bad))
    return st
