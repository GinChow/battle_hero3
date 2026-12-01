"""地下层（第七轮阶段 C，只在 fair 模式下）。

选项（cfg["options"]）：
  underground         是否生成地下层（默认否）；
  caves               洞穴数 1–8：每个中立区 caves // 4 个（至少 1 个；少于 4 个时相邻中立区合用一个洞）；
                      underground_center > 0 时另给中央区一个洞（洞数 ≥ 5 时占用其中一个）；余下凑不成四区一致的不放并记提示；
  underground_share   每个中立区第二、三波一次性内容挪到地下的比例（默认 0.25），按波次分别取整，四区相同；
  underground_share_w1  第一波的比例（默认 = underground_share；“地下”预设 0.10，见第八轮：第一波在地下拿得慢）；
  underground_center  中央区一次性内容（中枢内室除外）挪到地下的比例（默认 0）。

做法：
  - 地下层与地表同大，全是岩层（不可通行），洞穴按所属分区的地表范围、用噪声挖出来，不同洞之间至少隔 wall 格岩壁；
  - 每个洞（合用的洞每个所属分区一处）一对地下通道：地表一端在所属分区靠边的地方，地下一端在洞里正下方附近；
    四个中立区的地表入口按“到两侧主城的路程画像”配对，公平检查“主城→最近地下入口”±10%；
  - 挪到地下的内容：总数不变，按波次比例从各中立区挑，守军强度跟原分区；阵图仍在第一波，可以在地下。
"""
import math

from .grid import CENTER, FractalNoise, bfs, components, path_between, zone_name
from .layout import BARRIERS, GenError


def ug_opts(cfg):
    o = cfg.get("options", {})
    return (bool(o.get("underground", False)), int(o.get("caves", 4) or 4), float(o.get("underground_share", 0.25)),
            float(o.get("underground_center", 0) or 0))


def ug_wave_shares(cfg):
    """{波次: 挪到地下的比例}：第一波按 underground_share_w1，第二、三波按 underground_share。"""
    o = cfg.get("options", {})
    share = float(o.get("underground_share", 0.25))
    w1 = o.get("underground_share_w1")
    return {1: share if w1 is None else float(w1), 2: share, 3: share}


def cave_owners(st):
    """[[所属分区, ...], ...]：每个洞属于哪些分区。"""
    on, n, share, cshare = ug_opts(st.cfg)
    zs = [4, 5, 6, 7]
    caves = []
    if n >= 4:
        per = n // 4
        if cshare > 0 and n % 4 == 0 and n >= 5:
            per = (n - 1) // 4            # 8 个洞且要中央洞：中立区各 1 个（多的放不下四区一致）
        for r in range(per):
            caves += [[z] for z in zs]
        left = n - 4 * per
        if cshare > 0 and left >= 1:
            caves.append([CENTER])
            left -= 1
        if left:
            st.warnings.append("洞穴 %d 个：每个中立区 %d 个%s，余下 %d 个凑不成四区一致，没有放"
                               % (n, per, "、中央区 1 个" if cshare > 0 else "", left))
    else:
        groups = {1: [[4, 5, 6, 7]], 2: [[4, 5], [6, 7]], 3: [[4], [5], [6, 7]]}[n]
        caves = [list(g) for g in groups]
        if n == 3:
            st.warnings.append("洞穴 3 个：Z0、Z1 各一个，Z2、Z3 合用一个（中立区之间在地下相通的程度不一）")
    if cshare > 0 and not any(CENTER in c for c in caves):
        st.warnings.append("underground_center > 0 但洞穴少于 5 个，中央区内容不挪到地下")
    return caves


def build_underground(st, rng):
    """挖洞、放地下通道。st.grid 须是两层。"""
    on, n, share, cshare = ug_opts(st.cfg)
    if not on:
        st.caves, st.passages = [], []
        return
    uc = st.cfg["underground"]
    g, sc, m = st.grid, st.scale, st.m
    P = g.plane
    for u in range(P, g.n):            # 地下先全是岩层，分区沿用正上方地表的
        st.terrain[u] = "rock"
        st.zone[u] = st.zone[u - P]
    owners = cave_owners(st)
    noise = FractalNoise(rng, st.w, st.w, uc["noise_cell"] * sc, 3, 0.5, uc["noise_warp"] * sc)
    # 每个洞的地表范围（所属分区的格），离别的洞的范围至少 wall 格
    foot = []
    for own in owners:
        foot.append({i for i in g.surface() if st.zone[i] in own})
    # 同一个中立区有好几个洞（caves ≥ 8）：把该区按到各洞“种子”的远近分开
    by_zone = {}
    for ci, own in enumerate(owners):
        if len(own) == 1:
            by_zone.setdefault(own[0], []).append(ci)
    for z, cis in by_zone.items():
        if len(cis) < 2:
            continue
        cells = sorted(foot[cis[0]])
        seeds = [cells[int(len(cells) * (r + 0.5) / len(cis))] for r in range(len(cis))]
        for ci in cis:
            foot[ci] = set()
        for i in cells:
            best = min(range(len(cis)), key=lambda r: (g.cheb(i, seeds[r]), r))
            foot[cis[best]].add(i)
    wall = uc["wall"]
    edge_d = []
    for ci, fp in enumerate(foot):
        outside = [i for i in g.surface() if i not in fp]
        edge_d.append(bfs(g, outside, lambda j, fp=fp: j in fp))
    st.caves = []
    for ci, fp in enumerate(foot):
        inner = [i for i in fp if edge_d[ci][i] > wall and 2 <= _edge(g, i)]
        if not inner:
            raise GenError("洞穴 %d 的范围太小" % ci)
        target = int(len(fp) * uc["area_share"])
        score = {i: noise(*g.xy(i)) + uc["center_bias"] * min(1.0, edge_d[ci][i] / (8 * sc)) for i in inner}
        chosen = sorted(inner, key=lambda i: (-score[i], i))[:target]
        cave = set()
        own = owners[ci]
        per_zone = max(1, sum(1 for c in owners if c == own)) if len(own) == 1 else 1   # 同一中立区有几个洞
        for z in own:
            part = [i for i in chosen if st.zone[i] == z]
            comps = components(g, part, diag=False)
            if not comps or len(comps[0]) < uc["min_part"] * sc * sc / per_zone:
                raise GenError("%s 地下洞穴太小" % zone_name(z))
            cave.update(comps[0])
        # 合用一个洞的几个分区之间挖通：隧道可以从别的分区底下穿过，但离别的洞的范围至少 wall + 1 格
        parts = [[i for i in cave if st.zone[i] == z] for z in own]
        if len(parts) > 1:
            others = [i for cj, f2 in enumerate(foot) if cj != ci for i in f2]
            d_other = bfs(g, others, lambda j: g.level(j) == 0) if others else [99] * g.plane
        for a, b in zip(parts, parts[1:]):
            ca = min(a, key=lambda i: (min(g.cheb(i, j) for j in b[::7]), i))
            okj = lambda j: (d_other[j] < 0 or d_other[j] > wall + 1) and _edge(g, j) >= 2
            p = path_between(g, ca, set(b), lambda j: 1 if okj(j) else None)
            if p is None:
                raise GenError("合用的洞穴挖不通")
            for c in p:                          # 约 3 格宽（同上）
                cave.update(j for j in [c] + g.neighbors4[c] if okj(j))
        cells = sorted(P + i for i in cave)
        part_cells = {z: [i for i in cave if st.zone[i] == z] for z in own}
        for u in cells:
            st.terrain[u] = "plain"
            sx = u - P
            if st.zone[sx] in own:
                st.zone[u] = st.zone[sx]
            else:      # 隧道穿过别的分区底下：归最近的所属分区
                st.zone[u] = min(own, key=lambda z: (min(g.cheb(sx, j) for j in part_cells[z][::5]), z))
        st.caves.append({"index": ci, "owners": own, "cells": cells})
    _cave_terrain(st, rng)
    _build_passages(st, rng)


def _edge(g, i):
    x, y = g.xy(i)
    return min(x, y, g.w - 1 - x, g.h - 1 - y)


def _cave_terrain(st, rng):
    """洞里放一些石柱（不可通行），不切断洞穴。"""
    uc = st.cfg["underground"]
    g = st.grid
    noise = FractalNoise(rng, st.w, st.w, 4 * st.scale, 2, 0.5, 0)
    for cave in st.caves:
        cells = cave["cells"]
        n = int(len(cells) * uc["pillars"])
        cand = sorted(cells, key=lambda u: (-(1 - abs(2 * noise(*g.xy(u)) - 1)), u))[:n]
        for u in cand:
            st.terrain[u] = "rock"
        for z in cave["owners"]:
            live = [u for u in cells if st.terrain[u] == "plain" and st.zone[u] == z]
            comps = components(g, live, diag=True)
            for comp in comps[1:]:
                for u in comp:
                    st.terrain[u] = "rock"
        # 合用的洞：各部分之间仍要连通，否则撤掉石柱和刚才封掉的碎块（挖洞时整个洞是连通的）
        live = [u for u in cells if st.terrain[u] == "plain"]
        if len(components(g, live, diag=True)) > 1:
            for u in cells:
                st.terrain[u] = "plain"


def _surface_entrances(st, z, avoid, de):
    """分区 z 地表上可做地下入口的格：可走、空闲、离分区边缘（山脉、河道、水面）不超过 entrance_edge 格（de 为到边缘的步数）。"""
    uc = st.cfg["underground"]
    g = st.grid
    near_pocket = _near_pockets(st)
    return [i for i in g.surface() if st.zone[i] == z and st.terrain[i] in ("plain", "forest", "hill")
            and i not in st.reserved and i not in st.town_clear and i not in near_pocket and i not in st.hub_cells
            and 1 <= de[i] <= uc["entrance_edge"] and i not in avoid]


def _near_pockets(st, r=3):
    """禁制密室（含墙）外 r 格以内：地下入口不放这里。VCMI 的地下通道占 3 格宽，放在密室墙外的窄条上放不下时
    会被导出平移进密室，堵住禁制守军的访问格（第七、八轮地下 seed 2 的 Z1 金丹禁制）。"""
    g = st.grid
    out = set()
    for i in st.pocket_cells:
        x, y = g.xy(i)
        for yy in range(max(0, y - r), min(g.h, y + r + 1)):
            for xx in range(max(0, x - r), min(g.w, x + r + 1)):
                out.add(g.idx(xx, yy))
    return out


def _build_passages(st, rng):
    """每个洞（合用的洞每个所属分区一处）一对地下通道。中立区的按画像配对：(B_k 路程, B_k+1 路程)。"""
    g = st.grid
    P = g.plane
    td = [st.dist_from([t]) for t in st.towns]
    wall = [i for i in g.surface() if st.terrain[i] in BARRIERS or st.water[i]]
    de = bfs(g, wall, lambda j: g.level(j) == 0)
    st.passages = []
    used = set()
    jobs = {}                 # (第几个洞的序号, ) -> {k: (洞, 分区)}
    for cave in st.caves:
        for z in cave["owners"]:
            if 4 <= z < 8:
                rank = sum(1 for c in st.caves[:cave["index"]] if z in c["owners"])
                jobs.setdefault(rank, {})[z - 4] = cave
    for rank, per_k in sorted(jobs.items()):
        tgt = None
        for k in sorted(per_k):
            cave = per_k[k]
            z = 4 + k
            reach = _reach(st, cave, z)
            cs = [i for i in _surface_entrances(st, z, used, de) if i in reach and not math.isinf(td[k][i])
                  and not math.isinf(td[(k + 1) % 4][i])]
            if not cs:
                raise GenError("%s 没有地下入口的位置" % zone_name(z))
            prof = lambda i, k=k: (td[k][i], td[(k + 1) % 4][i])
            if tgt is None:
                # 第一处：两侧主城路程接近的一批里随机挑
                bal = lambda i: abs(prof(i)[0] - prof(i)[1])
                lo = min(bal(i) for i in cs)
                s = rng.choice(sorted(i for i in cs if bal(i) <= lo + 3))
                tgt = prof(s)
            else:
                dev = lambda i: max(abs(a - b) for a, b in zip(prof(i), tgt))
                best = min(dev(i) for i in cs)
                s = rng.choice(sorted(i for i in cs if dev(i) <= best + 0.5))
            _connect(st, s, cave, z)
            used.update(g.neighbors8[s])
    for cave in st.caves:
        if CENTER in cave["owners"]:
            reach = _reach(st, cave, CENTER)
            cs = [i for i in _surface_entrances(st, CENTER, used, de) if i in reach and not math.isinf(td[0][i])]
            if not cs:
                raise GenError("中央区没有地下入口的位置")
            # 四家路程最接近的
            s = min(cs, key=lambda i: (max(td[k][i] for k in range(4)) - min(td[k][i] for k in range(4)), i))
            _connect(st, s, cave, CENTER)
    _check_engine_pairing(st)


def _check_engine_pairing(st):
    """VCMI 开局时按位置排序、每个地表通道配“离它最近、还没配上的地下通道”（CGSubterraneanGate::postInit）。
    按同样规则模拟一遍，配出来必须与设计的成对关系一致，否则换子种子。地下一端在入口正下方时这条总成立（不变量检查）；
    导出时物件可能平移，真正的核对在 export_vmap 的 gate_pair_mismatch。"""
    g = st.grid
    gates = sorted([p["surface"] for p in st.passages] + [p["underground"] for p in st.passages],
                   key=lambda i: (g.level(i), g.xy(i)[1], g.xy(i)[0]))
    want = {p["surface"]: p["underground"] for p in st.passages}
    used = set()
    for a in gates:
        if a in used or g.level(a) != 0:
            continue
        ax, ay = g.xy(a)
        best = min((b for b in gates if g.level(b) > 0 and b not in used),
                   key=lambda b: ((g.xy(b)[0] - ax) ** 2 + (g.xy(b)[1] - ay) ** 2, g.xy(b)[1], g.xy(b)[0]), default=None)
        used.update((a, best))
        if best != want[a]:
            raise GenError("地下通道按引擎的就近规则会配错（%s）" % (g.xy(a),))


def _tunnel_ok(st, cave, z):
    """挖入口隧道时允许走的地表坐标：在分区 z 底下、离别的洞至少 wall + 1 格。"""
    g = st.grid
    P = g.plane
    wall = st.cfg["underground"]["wall"]
    others = [u - P for c in st.caves if c is not cave for u in c["cells"]]
    d_other = bfs(g, others, lambda j: g.level(j) == 0) if others else None
    return lambda j: (st.zone[j] == z and (d_other is None or d_other[j] < 0 or d_other[j] > wall + 1)
                      and _edge(g, j) >= 1)


def _reach(st, cave, z):
    """从洞里（属于 z 的部分）按 _tunnel_ok 能挖到的地表坐标。"""
    g = st.grid
    P = g.plane
    ok = _tunnel_ok(st, cave, z)
    part = [u - P for u in cave["cells"] if st.zone[u] == z and st.terrain[u] == "plain"]
    d = bfs(g, part, ok)
    return {i for i in g.surface() if d[i] >= 0}


def _connect(st, s, cave, z):
    """地表入口 s 与洞相连：从洞里挖一条隧道到 s 正下方（只在分区 z 底下，离别的洞至少 wall + 1 格），
    地下一端就在正下方——引擎开局按“最近的地下通道”配对时不会配到别的洞。"""
    g = st.grid
    P = g.plane
    wall = st.cfg["underground"]["wall"]
    part = [u for u in cave["cells"] if st.zone[u] == z and st.terrain[u] == "plain" and u not in st.reserved]
    if not part:
        raise GenError("%s 的地下洞穴没有放通道的空格" % zone_name(z))
    below = P + s
    if st.terrain[below] != "plain" or below in st.reserved or st.zone[below] != z:
        ok = _tunnel_ok(st, cave, z)
        p = path_between(g, s, {u - P for u in part}, lambda j: 1 if ok(j) else None)
        if p is None:
            raise GenError("%s 的地下入口挖不到洞里" % zone_name(z))
        for c in p:
            for j in [c] + g.neighbors4[c]:     # 隧道约 3 格宽：一格宽的会被 VCMI 的地形校正改回岩层
                u = P + j
                if ok(j) and st.terrain[u] != "plain":
                    st.terrain[u] = "plain"
                    st.zone[u] = z
                    cave["cells"].append(u)
        # 隧道尽头挖一个 3×3 小洞厅：原版地下入口物件占 2–3 格宽，一格宽的隧道放不下
        x0, y0 = g.xy(s)
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                if g.inside(x0 + dx, y0 + dy):
                    j = g.idx(x0 + dx, y0 + dy)
                    u = P + j
                    if ok(j) and st.terrain[u] != "plain":
                        st.terrain[u] = "plain"
                        st.zone[u] = z
                        cave["cells"].append(u)
    u = below
    st.tunnels[s] = u
    st.tunnels[u] = s
    st.reserved.update((s, u))
    st.passages.append({"surface": s, "underground": u, "zone": z, "cave": cave["index"]})


def paint_underground(st):
    """地下层地表：洞里可走的格为 subterranean，其余（岩壁、石柱）为 rock。"""
    g = st.grid
    for u in range(g.plane, g.n):
        st.ground[u] = "subterranean" if st.passable(u) else "rock"


def ug_cells(st, z):
    """分区 z 在地下的可放物件格（洞里、可走）。"""
    g = st.grid
    return [u for u in range(g.plane, g.n) if st.zone[u] == z and st.terrain[u] == "plain"]
