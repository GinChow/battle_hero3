"""物件、守军、奖励与波次。

每件内容先生成一个“模板”（类型、掷好的守军和奖励），再落到四家（或两家）各一份：
  - rotational：模板放在基本域 F（B0、Z0、中央左上四分之一），其余几份是旋转像；
  - fair：每家在自己的分区里各找一格，位置不同；用“路程画像”配对——出生区比到本家主城的路程，
    中立区比到两侧主城（本区顺时针、逆时针两家）的路程，中央区比到四家主城的路程（按本家起顺时针排）。
与所在分区绑定的属性（开局流派、五行、阵图、妖王、灵瑞等）在落位后逐个分配。
"""
import copy
import math
from collections import Counter

from .grid import CENTER, rot_zone, zone_kind, zone_name
from .layout import GenError, gate_cell


# ---------------------------------------------------------------- 守军

class GuardRoller:
    def __init__(self, cfg):
        self.cfg = cfg
        m = cfg["monsters"]
        self.unit = m["realm_unit_power"]
        self.factor = m["class_factor"]
        self.species = m["species"]

    def unit_power(self, name, realm):
        cls = self.species.get(name, "修士")
        return self.unit[realm] * self.factor[cls]

    def power(self, units):
        return sum(u["count"] * self.unit_power(u["name"], u["realm"]) for u in units)

    def roll(self, tier_name, rng, identity=None, identity_species=None, pool=None):
        """pool：指定物种池（如海路守军只用鳞、介两类），此时不取样板阵容。"""
        tier = self.cfg["guard_tiers"][tier_name]
        realm = tier["realm"]
        lo, hi = tier["power"]
        target = rng.uniform(lo, hi)
        if identity or identity_species:
            name = identity or identity_species
            u = self.unit_power(name, realm)
            ns = range(max(1, int(lo // u)), int(hi // u) + 2)
            inside = [n for n in ns if lo <= n * u <= hi]
            n = min(inside or ns, key=lambda n: (abs(n * u - target), n))
            units = [{"name": name, "realm": realm, "count": n}]
        elif pool is None and tier["samples"] and rng.random() < tier["sample_chance"]:
            sample = rng.choice(tier["samples"])
            units = [{"name": s, "realm": realm, "count": c} for s, c in sample]
        else:
            pool = pool or self.cfg["monsters"][tier["species"]]
            kmin, kmax = tier.get("species_count", [1, 2])
            units = None
            for _ in range(30):
                k = rng.randint(kmin, kmax)
                names = rng.sample(pool, k)
                trial = [{"name": nm, "realm": realm, "count": 1} for nm in names]
                main = trial[0]
                if k == 1:
                    main["count"] = max(1, int(round(target / self.unit_power(main["name"], realm))))
                else:
                    for t in trial[1:]:
                        t["count"] = rng.randint(1, 2)
                    rest = target - self.power(trial[1:])
                    main["count"] = max(1, int(round(rest / self.unit_power(main["name"], realm))))
                p = self.power(trial)
                if not lo <= p <= hi:
                    # 四舍五入后落在区间外（单兵战力粗、目标贴着区间边）：主力数量 ±1、±2 调回区间里
                    base = main["count"]
                    for d in (1, -1, 2, -2):
                        if base + d >= 1:
                            main["count"] = base + d
                            if lo <= self.power(trial) <= hi:
                                break
                    else:
                        main["count"] = base
                    p = self.power(trial)
                if lo <= p <= hi:
                    units = trial
                    break
                if units is None or abs(p - target) < abs(self.power(units) - target):
                    units = trial
        return {"tier": tier_name, "label": tier["label"], "realm": realm, "units": units,
                "power": round(self.power(units), 1)}


# ---------------------------------------------------------------- 奖励

def weighted(rng, table):
    keys = list(table)
    return rng.choices(keys, weights=[table[k] for k in keys])[0]


def roll_reward(cfg, rng, otype, in_seal=False):
    rw = cfg["rewards"]
    if otype == "treasure":
        return {"grade": weighted(rng, rw["treasure_grade"]), "slot": rng.choice(rw["slots"])}
    if otype == "vault":
        grade = weighted(rng, rw["vault_in_seal_grade"] if in_seal else rw["vault_grade"])
        r = {"grade": grade, "slot": "可选空位"}
        if rng.random() < rw["vault_artifact_chance"]:
            r["artifact"] = weighted(rng, rw["artifact_rarity"])
        return r
    if otype == "storage_bag":
        sb = rw["storage_bag"]
        step = sb["lingshi_step"]
        ls = rng.randint(sb["lingshi"][0] // step, sb["lingshi"][1] // step) * step
        return {"choose_one": [{"灵石": ls}, {"基础资源": rng.randint(*sb["basic"]), "可选": sb["basic_kinds"]}]}
    if otype == "spirit_item":
        return {"amount": rng.randint(*rw["spirit_item_amount"])}
    return None


# ---------------------------------------------------------------- 放置

class Placer:
    def __init__(self, st, td):
        self.st = st
        self.g = st.grid
        self.occ = {}
        self.td = td
        self.dist0 = td[0]
        self._zone_cells = {}

    def zone_cells(self, z, level=0):
        """分区 z 在第 level 层的格（默认地表）。"""
        key = (z, level)
        if key not in self._zone_cells:
            g = self.g
            self._zone_cells[key] = [i for i in range(level * g.plane, (level + 1) * g.plane) if self.st.zone[i] == z]
        return self._zone_cells[key]

    def placeable(self, i):
        """不看是否已被占用时，这一格能不能放普通物件。"""
        occ, self.occ = self.occ, {}
        try:
            return self.free(i)
        finally:
            self.occ = occ

    def free(self, i, pocket=None, allow_road=False):
        st = self.st
        t = st.terrain[i]
        if not (t in ("plain", "forest", "hill") or (allow_road and t == "road")):
            return False
        if i in self.occ or i in st.reserved or i in st.town_clear:
            return False
        if math.isinf(self.dist0[i]):
            return False
        if st.fair:          # 最外一圈不放物件：VCMI 在图边给不出访问格（rotational 的图边本来是山崖）
            x, y = self.g.xy(i)
            if x in (0, self.g.w - 1) or y in (0, self.g.h - 1):
                return False
        pk = st.pocket_cells.get(i)
        return pk == pocket

    def spaced(self, i):
        return not any(j in self.occ for j in self.g.neighbors8[i])

    def pick(self, rng, cells, ks, pred=None, weight=None, spacing=True, allow_road=False):
        g = self.g
        cands = []
        for i in cells:
            if pred and not pred(i):
                continue
            imgs = [g.rot(i, k) for k in ks]
            if len(set(imgs)) != len(imgs) or not all(self.free(j, allow_road=allow_road) for j in imgs):
                continue
            if any(g.cheb(a, b) < 2 for a in imgs for b in imgs if a < b):
                continue
            cands.append(i)
        if spacing:
            sp = [i for i in cands if all(self.spaced(g.rot(i, k)) for k in ks)]
            if sp:
                cands = sp
        if not cands:
            return None
        if weight:
            return rng.choices(cands, weights=[weight(i) for i in cands])[0]
        return rng.choice(cands)

    def pick_fair(self, rng, ks, zone_of, pred, weight, roles, spacing=True, allow_road=False, strict=False, loose=False,
                  level=0):
        """fair 模式：每家 k 在 zone_of(k) 里各找一格，返回 {k: 格}。
        先按原规则（pred、weight）给第一家抽一格，记下它的路程画像（到 roles 指定的几家主城的路程），
        其余几家挑画像最接近的格；试 match_tries 个首选格，取最大偏差最小的一组。"""
        g, td = self.g, self.td
        fz = self.st.cfg["fairness"]
        prof = lambda k, i: [td[(k + r) % 4][i] for r in roles]
        cand, extra = {}, {}
        for k in ks:
            cs = [i for i in self.zone_cells(zone_of(k), level) if self.free(i, allow_road=allow_road)
                  and (pred is None or pred(k, i))]
            extra[k] = cs
            if spacing:
                sp = [i for i in cs if self.spaced(i)]
                if sp:
                    cs = sp
            if not cs:
                return None
            cand[k] = cs
        k0 = ks[0]
        first = list(cand[k0])
        best = None
        for _ in range(fz["match_tries"]):
            if not first:
                break
            c0 = rng.choices(first, weights=[weight(k0, i) for i in first])[0] if weight else rng.choice(first)
            first.remove(c0)
            tgt = prof(k0, c0)
            chosen, worst = {k0: c0}, 0.0
            near = set(g.neighbors8[c0]) | {c0}          # 同一分区里的几份之间至少隔 1 格
            for k in ks[1:]:
                opts = [i for i in cand[k] if i not in near]
                if not opts:
                    worst = None
                    break
                devs = [(max(abs(a - b) for a, b in zip(prof(k, i), tgt)), i) for i in opts]
                mn = min(d for d, _ in devs)
                if mn > 0 and extra[k] is not cand[k]:
                    # 隔开一格的候选里配不准时，也看紧挨着别的物件的格（路程配准优先于留空隙）
                    more = [(max(abs(a - b) for a, b in zip(prof(k, i), tgt)), i) for i in extra[k] if i not in near]
                    if more and min(d for d, _ in more) < mn:
                        devs = more
                        mn = min(d for d, _ in devs)
                best_i = [i for d, i in devs if d <= mn]
                pick = rng.choices(best_i, weights=[weight(k, i) for i in best_i])[0] if weight else rng.choice(best_i)
                chosen[k] = pick
                near.update(g.neighbors8[pick])
                near.add(pick)
                worst = max(worst, mn)
            if worst is None:
                continue
            if best is None or worst < best[0]:
                best = (worst, chosen)
            if worst <= fz["match_good"]:
                break
        if best is None:
            return None
        # 配不上（偏差超过 match_max_abs 点且超过目标路程的 match_max_rel）就当放不下，由调用方放宽或换子种子；
        # strict（第三波）用 strict_max_abs / strict_max_rel
        tgt = prof(k0, best[1][k0])
        pre = "strict_max_" if strict else "match_max_"
        if not loose and best[0] > max(fz[pre + "abs"], fz[pre + "rel"] * max(tgt)):
            return None
        return best[1]

    def occupy(self, cells, tag):
        for c in cells:
            if c in self.occ:
                raise GenError("物件重叠 %s" % c)
            self.occ[c] = tag


# ---------------------------------------------------------------- 主流程

def build_content(st, cfg, rngs, lineages):
    g = st.grid
    gr = GuardRoller(cfg)
    types = cfg["object_types"]
    zc = cfg["zone_content"]
    td = [st.dist_from([t]) for t in st.towns]     # 四家主城到各格的路程
    pl = Placer(st, td)
    fair = st.fair
    templates = []   # {"type", "cells": {k: 格}, "ks", ...}

    def tmpl(otype, cells, **kw):
        t = {"type": otype, "cells": dict(cells), "ks": list(cells)}
        t.update(kw)
        templates.append(t)
        pl.occupy(list(cells.values()), otype)
        return t

    def rot(cell, ks=(0, 1, 2, 3)):
        return {k: g.rot(cell, k) for k in ks}

    def d_b(k, i):     # B_k 主城到 i 的路程
        return td[k][i]

    near_road = lambda k, i: 3.0 if 1 <= st.road_dist[i] <= 3 else 1.0
    f_cells = {}

    def place(rng, kind, ks=(0, 1, 2, 3), pred=None, weight=None, spacing=True, allow_road=False, strict=False,
              loose=False):
        """kind = birth / neutral / center；pred(k, i)、weight(k, i) 按第 k 家写。返回 {k: 格} 或 None。"""
        if not fair:
            if kind not in f_cells:
                zid = {"birth": 0, "neutral": 4, "center": CENTER}[kind]
                f_cells[kind] = [i for i in range(g.n) if st.zone[i] == zid and (zid != CENTER or g.in_tl(i))]
            c = pl.pick(rng, f_cells[kind], ks, pred=(lambda i: pred(0, i)) if pred else None,
                        weight=(lambda i: weight(0, i)) if weight else None, spacing=spacing, allow_road=allow_road)
            return None if c is None else rot(c, ks)
        zone_of = {"birth": lambda k: k, "neutral": lambda k: 4 + k, "center": lambda k: CENTER}[kind]
        roles = {"birth": (0,), "neutral": (0, 1), "center": (0, 1, 2, 3)}[kind]
        return pl.pick_fair(rng, list(ks), zone_of, pred, weight, roles, spacing, allow_road, strict, loose)

    # ---- 固定位置
    tmpl("town", {k: st.towns[k] for k in range(4)})
    tmpl("city_site", {k: st.city_sites[k] for k in range(4)}, guard_tier=zc["neutral"]["city_site"]["guard"])
    orbits = {}
    for gt in st.gates:
        orbits.setdefault(gt["orbit"], []).append(gt)
    for orb, gts in orbits.items():
        sea = gts[0].get("kind") == "sea"          # 中央岛的海路关口：守军站在登岸滩上，用鳞、介两类
        tmpl("gate_guard", {gt["k"]: gt["cells"][1] for gt in gts}, guard_tier=gts[0]["guard"],
             gate_zones=(gts[0]["a"], gts[0]["b"]), sea_pool=sea or None)
    # 渡口（不计入预算，单独列出）；小岛登岸滩的海路守军（同上）
    for grp in getattr(st, "ferry_groups", []):
        tmpl("ferry", dict(grp["cells"]), ferry_kind=grp["kind"])
    # 地下通道两端（不计入预算）：中立区的按“第几个洞”分组，四区一组；中央区的单独一组
    ranks = {}
    seen_zone = Counter()
    for p in getattr(st, "passages", []):
        r = seen_zone[p["zone"]]
        seen_zone[p["zone"]] += 1
        ranks.setdefault((p["zone"] == CENTER, r), {})[p["zone"] - 4 if p["zone"] != CENTER else 0] = p
    for (is_c, r), per in sorted(ranks.items()):
        tmpl("underground_gate", {k: p["surface"] for k, p in per.items()}, gate_end="surface")
        tmpl("underground_gate", {k: p["underground"] for k, p in per.items()}, gate_end="underground")
    isl_by_zone = {}
    for isl in getattr(st, "islands", []):
        isl_by_zone.setdefault(isl["zone"], []).append(isl)
    sg = cfg["water"]["sea_guard"] if "water" in cfg else {}
    for n in range(min((len(isl_by_zone.get(4 + k, [])) for k in range(4)), default=0)):
        tmpl("sea_guard", {k: isl_by_zone[4 + k][n]["beach"] for k in range(4)}, guard_tier=sg["neutral"], sea_pool=True)
    for n, isl in enumerate(isl_by_zone.get(CENTER, [])):
        tmpl("sea_guard", {n: isl["beach"]}, guard_tier=sg["center"], sea_pool=True)
    seal_pks = {p["orbit_index"]: p for p in st.pockets if p["kind"] == "seal_jindan"}
    tmpl("seal_jindan", {k: p["entrance"] for k, p in seal_pks.items()}, realm_gate="金丹")
    nz = zc["neutral"]
    seal_items = ["vault"] * nz["vault"].get("in_seal", 0) + ["dao_platform"] * nz["dao_platform"].get("in_seal", 0)
    if len(seal_items) > 3:
        raise GenError("金丹禁制密室最多放 3 件")
    rows = {k: _far_row(st, p) for k, p in seal_pks.items()}
    for n, otype in enumerate(seal_items):
        slot = (0, 2, 1)[n]
        cells = {k: rows[k][slot] for k in rows} if fair else rot(rows[0][slot])
        t = tmpl(otype, cells, realm_gate="金丹", in_seal=True)
        if otype == "dao_platform":
            t["guard_tier"] = nz["dao_platform"]["guard"]
    tmpl("portal", {k: st.portal_pairs[k][0] for k in range(4)}, pair_end=0)
    tmpl("portal", {k: st.portal_pairs[k][1] for k in range(4)}, pair_end=1)

    # ---- 中央中枢：正中心首领双巢；4 个禁制格；北/南、东/西内室按 180° 成对放内容
    hub = cfg["center_hub"]
    rooms = {p["orbit_index"]: p for p in st.pockets if p["kind"] == "seal_yuanying"}
    tmpl("boss_lair", {0: st.hub})
    tmpl("seal_yuanying", {k: rooms[k]["entrance"] for k in range(4)}, realm_gate="元婴")
    north = sorted(rooms[0]["inner"], key=lambda i: (g.xy(i)[1], abs(g.xy(i)[0] - st.m), g.xy(i)[0]))  # 最深处在前
    for key, k in (("chambers_ns", 0), ("chambers_ew", 1)):
        if len(hub[key]) > len(north):
            raise GenError("中枢内室放不下 %s" % key)
        for spec, cell in zip(hub[key], north):
            kw = {"realm_gate": "元婴"}
            if spec["type"] == "adventure":
                kw.update(adventure_id=spec["adventure_id"], guard_tier=spec["guard"], head=spec["head"])
            tmpl(spec["type"], rot(g.rot(cell, k), (0, 2)), **kw)

    # ---- 出生区
    bz = zc["birth"]
    for otype in ("mine_lingshi", "mine_wood", "mine_ore", "mine_element", "spring"):
        spec = bz[otype]
        lo, hi = spec.get("near_town", [0, 999])
        lo, hi = lo * st.scale, hi * st.scale          # 出生区随地图放大，矿点离城距离同比放大
        for _ in range(spec["count"]):
            c = place(rngs("place_b"), "birth", pred=lambda k, i: lo <= td[k][i] <= hi)
            if c is None:
                raise GenError("出生区放不下 %s" % otype)
            tmpl(otype, c, guard_tier=spec.get("guard"))
    for otype in ("adventure", "enlightenment_stele", "treasure", "storage_bag", "wandering"):
        spec = bz[otype]
        for n in range(spec["count"]):
            if spec.get("road_side"):
                c = place(rngs("place_b"), "birth", pred=lambda k, i: st.road_dist[i] == 1)
            else:
                c = place(rngs("place_b"), "birth", weight=near_road)
            if c is None:
                raise GenError("出生区放不下 %s" % otype)
            kw = {"guard_tier": spec.get("guard")}
            if otype == "adventure":
                kw["adventure_id"] = spec["adventure_ids"][n % len(spec["adventure_ids"])]
            tmpl(otype, c, **kw)

    # ---- 中立区：只放 Z0/Z2、到两侧主城路程相等（fair 模式为相差不超过 mid_tolerance）的额外一份
    z0 = [i for i in range(g.n) if st.zone[i] == 4]
    rz = rngs("place_z")
    mid_tol = cfg["fairness"]["mid_tolerance"] if fair else 0
    mid_tols = {k: mid_tol for k in range(4)}
    # 小岛上不放等距物件（坐船才到得了；群岛的小岛只有二三十格，会把几件等距物件挤在一起，导出时互相挤掉）
    isl_cells = {i for isl in getattr(st, "islands", []) for i in isl["cells"]}
    if fair:
        # 被海峡切开的中立区可能没有严格等距的格：放宽到本区可放格里“两侧路程差”的最小值
        for k in range(4):
            diffs = sorted(abs(d_b(k, i) - d_b((k + 1) % 4, i)) for i in pl.zone_cells(4 + k)
                           if pl.placeable(i) and i not in isl_cells)
            if diffs:      # 至少留出十几格候选（等距物件有好几件）
                mid_tols[k] = max(mid_tol, diffs[min(len(diffs) - 1, 15)])
    mid = lambda k, i: abs(d_b(k, i) - d_b((k + 1) % 4, i)) <= mid_tols[k] and i not in isl_cells
    mid_jobs = []
    for otype, spec in nz.items():
        if isinstance(spec, dict) and spec.get("mid_extra"):
            if types[otype].get("one_time"):
                raise ValueError("配置错误：一次性物件 %s 不能用 mid_extra（只放 Z0/Z2 会让四个中立区的分波数量不等）" % otype)
            mid_jobs += [(otype, spec)] * spec["mid_extra"]
    mid_jobs.sort(key=lambda js: (not js[1].get("road_side"), js[0]))
    def roomy(i, r=2):
        """r 格以内没有别的物件：等距物件（散修聚落、问道台、流派古冢、驿站）在 VCMI 里占 2–4 格宽，
        挤在一起导出时会互相挤掉（第八轮群岛 121 格时海峡切开的中立区等距格少，古冢和驿站贴着放）。"""
        x, y = g.xy(i)
        return not any(g.idx(xx, yy) in pl.occ for yy in range(max(0, y - r), min(g.h, y + r + 1))
                       for xx in range(max(0, x - r), min(g.w, x + r + 1)))
    for otype, spec in mid_jobs:
        pred = (lambda k, i: mid(k, i) and st.road_dist[i] == 1) if spec.get("road_side") else mid
        c = ((fair and (place(rz, "neutral", (0, 2), pred=lambda k, i: pred(k, i) and roomy(i))
                        or place(rz, "neutral", (0, 2), pred=lambda k, i: mid(k, i) and roomy(i))))
             or place(rz, "neutral", (0, 2), pred=pred) or place(rz, "neutral", (0, 2), pred=mid)
             or place(rz, "neutral", (0, 2), pred=mid, allow_road=True)
             or place(rz, "neutral", (0, 2), pred=mid, allow_road=True, loose=True))   # 等距格本身已保证两侧公平
        if c is None:
            raise GenError("中立区找不到到两侧路程相等的格（%s）" % otype)
        tmpl(otype, c, guard_tier=spec.get("guard"), mid=True)
    # 阵图奇遇：第 0–2 号四区都放，第 3 号放在等距格（Z0/Z2 为阵图，Z1/Z3 为普通奇遇）
    adv = nz["adventure"]
    nform = adv["formation_slots"] + adv["formation_mid_slot"]
    for s in range(nform):
        is_mid = s >= adv["formation_slots"]
        c = place(rz, "neutral", pred=mid if is_mid else None, weight=None if is_mid else near_road)
        if c is None and is_mid:
            c = (place(rz, "neutral", pred=mid, allow_road=True)
                 or place(rz, "neutral", pred=mid, allow_road=True, loose=True))
        if c is None:
            raise GenError("中立区放不下奇遇")
        tmpl("adventure", c, slot=s, mid=is_mid or None)
    # 其余中立区物件先列成任务；一次性任务里预先抽出第三波，放到离两侧出生区近的一带。
    # order = "last"（默认）：其余物件按第二轮的顺序和规则先放，第一、二波的位置分布与第二轮相同；
    #   第三波最后放，只用剩下的近处格。order = "first"：第三轮做法，第三波先放（只留作对照）。
    jobs = [("adventure", adv, {"slot": s}) for s in range(nform, adv["count"])]
    for otype in ("mine_lingshi", "mine_element", "rogue_camp", "beast_nest", "observatory", "seated_cave",
                  "bounty", "tomb", "wild_field", "post_station", "auspicious_beast", "vault", "spirit_item",
                  "storage_bag", "treasure", "enlightenment_stele", "spring", "wandering"):
        spec = nz[otype]
        cnt = spec["count"] - spec.get("in_seal", 0)   # count 为每区总数，含金丹禁制密室里的
        jobs += [(otype, spec, {"guard_tier": spec.get("guard")})] * cnt
    near_cfg = cfg["waves"].get("wave3_near_birth", {})
    wave3 = set()
    if near_cfg.get("enabled"):
        n_one = sum(nz[t]["count"] for t in nz if isinstance(nz[t], dict) and types[t].get("one_time"))
        _, _, n3 = wave_split(n_one, cfg["waves"]["neutral_split"])
        elig = [j for j, (otype, _, _) in enumerate(jobs) if types[otype].get("one_time")]
        if not 0 <= n3 <= len(elig):
            raise ValueError("配置错误：中立区第三波 %d 处，可放的一次性物件只有 %d 个" % (n3, len(elig)))
        wave3 = set(rngs("waves").sample(elig, n3))
        near_d = lambda k, i: min(d_b(k, i), d_b((k + 1) % 4, i))    # 到两侧（B_k、B_k+1）主城中较近的一家
        # 近处上限按本区地形固定算：本区所有可放格（不看是否已占用；rotational 要求四个旋转像都可放）的 quantile 分位；
        # fair 模式每个中立区各算各的上限。剩下的近处格不够时按 quantile_step 放宽，最多到 max_quantile，仍不够就换子种子重试
        if fair:
            pools = {k: sorted(near_d(k, i) for i in pl.zone_cells(4 + k) if pl.placeable(i)) for k in range(4)}
        else:
            p0 = sorted(near_d(0, i) for i in z0 if all(pl.placeable(g.rot(i, k)) for k in range(4)))
            pools = {k: p0 for k in range(4)}
        if not all(pools.values()):
            raise GenError("中立区没有可放第三波的格")
        q_at = lambda q: {k: p[min(len(p) - 1, int(len(p) * q))] for k, p in pools.items()}
        if near_cfg.get("quantile_step", 0.05) <= 0:
            raise ValueError("配置错误：wave3_near_birth.quantile_step 必须为正数")
        st.wave3_quantile = near_cfg["quantile"]
        st.wave3_limits = q_at(st.wave3_quantile)
    last = near_cfg.get("order", "last") == "last"
    order = sorted(range(len(jobs)), key=lambda j: ((j in wave3) if last else (j not in wave3), j))
    for j in order:
        otype, spec, kw = jobs[j]
        kw = dict(kw)
        if j in wave3:
            kw["wave"] = 3
            n_w3 = sum(1 for x in order[:order.index(j)] if x in wave3)
            side = n_w3 % 2 if fair else None          # fair：第三波轮流靠顺时针侧、逆时针侧主城，两侧各半
            while True:
                lim = st.wave3_limits
                if side is None:
                    pred3 = lambda k, i: near_d(k, i) <= lim[k]
                else:
                    pred3 = lambda k, i: (d_b((k + side) % 4, i) <= lim[k]
                                          and d_b((k + side) % 4, i) <= d_b((k + 1 - side) % 4, i))
                c = place(rz, "neutral", pred=pred3, weight=near_road, strict=True)
                if c is not None:
                    break
                q = round(st.wave3_quantile + near_cfg.get("quantile_step", 0.05), 4)
                if q > near_cfg.get("max_quantile", near_cfg["quantile"]) + 1e-9:
                    raise GenError("第三波 %s 在近出生区一带放不下（已放宽到 %s 分位）" % (otype, st.wave3_quantile))
                st.wave3_quantile, st.wave3_limits = q, q_at(q)
        elif spec.get("road_side"):
            c = place(rz, "neutral", pred=lambda k, i: st.road_dist[i] == 1)
        else:
            c = place(rz, "neutral", weight=near_road)
        if c is None:
            raise GenError("中立区放不下 %s" % otype)
        tmpl(otype, c, **kw)

    # ---- 中央区四分之一（fair 模式：每份按到四家主城的路程画像配对，不分象限）
    rc = rngs("place_c")
    for otype, spec in zc["center_quarter"].items():
        if otype == "portal":
            continue
        for n in range(spec["count"]):
            c = place(rc, "center", weight=near_road)
            if c is None:
                raise GenError("中央区放不下 %s" % otype)
            kw = {"guard_tier": spec.get("guard")}
            if otype == "adventure":
                kw["adventure_id"] = spec["adventure_ids"][n % len(spec["adventure_ids"])]
            tmpl(otype, c, **kw)

    # ---- 模板级掷骰（复制后四份相同）
    rr = rngs("rolls")
    _assign_template_adventures(cfg, rr, templates)
    for t in templates:
        _roll_template(cfg, gr, rr, t, types)
    _assign_waves(cfg, rngs("waves"), templates, st)
    if fair and st.levels > 1:
        _move_underground(cfg, st, templates, pl, td, rngs("underground_content"))

    # ---- 展开
    objects = []
    for t in templates:
        for k in t["ks"]:
            cell = t["cells"][k]
            o = {k2: v for k2, v in t.items() if k2 not in ("cells", "ks")}
            o["cell"] = cell
            o["k"] = k
            o["zone"] = st.zone[cell]
            if "gate_zones" in o:
                a, b = o.pop("gate_zones")
                o["gate"] = {"between": [zone_name(rot_zone(a, k)), zone_name(rot_zone(b, k))]}
            objects.append(o)

    # 中立区、中央区默认复制同一份掷骰；copy_rewards=false 时逐个重掷奖励
    if not cfg.get("copy_rewards", True):
        rw = rngs("rewards_free")
        by_grade = cfg["zone_content"]["neutral"]["vault"]["guard_by_grade"]
        for o in objects:
            if o["zone"] >= 4 and o.get("reward") is not None and o["type"] in ("treasure", "vault", "storage_bag", "spirit_item"):
                o["reward"] = roll_reward(cfg, rw, o["type"], in_seal=o.get("in_seal", False))
                if o["type"] == "vault":   # 守军跟着品级走
                    tier = "neutral_heavy" if o.get("in_seal") else by_grade[o["reward"]["grade"]]
                    if tier != o.get("guard_tier"):
                        o["guard_tier"], o["guard"] = tier, gr.roll(tier, rw)

    if fair:
        _rebalance_waves(cfg, st, objects, td, rngs("rebalance"))
        _rebalance_birth(cfg, st, objects, td, rngs("rebalance"))
    _assign_zone_attrs(cfg, gr, rngs("attrs"), st, objects, lineages)
    # 岛上奖励独立掷骰，不改变大陆内容、波次或分区属性的随机序列。
    if getattr(st, "islands", []):
        ir = rngs("island_content")
        ic = cfg["water"]["island_content"]
        groups = [{k: isl_by_zone[4 + k][n] for k in range(4)}
                  for n in range(min(len(isl_by_zone.get(4 + k, [])) for k in range(4)))]
        groups += [{0: isl} for isl in isl_by_zone.get(CENTER, [])]
        for group in groups:
            spec = ic["center" if next(iter(group.values()))["zone"] == CENTER else "neutral"]
            kinds = [ir.choice(ic["main"])] + [ir.choice(ic["small"]) for _ in range(ir.randint(*ic["small_count"]))]
            slots = {}
            for k, isl in group.items():
                # 以登岸滩为根保留通路；物件各有一格相邻空地，建筑留足横向空间。
                available = [c for c in isl["cells"] if pl.free(c) and c != isl["center"]]
                chosen = []
                for kind in kinds:
                    candidates = [c for c in available if all(g.cheb(c, a) >= ic["spacing"] for a in chosen)
                                  and g.cheb(c, isl["beach"]) >= 2]
                    if not candidates:
                        raise GenError("小岛内容放不下")
                    c = max(candidates, key=lambda c: (min((g.cheb(c, a) for a in chosen), default=0), -g.cheb(c, isl["center"]), -c))
                    chosen.append(c)
                slots[k] = chosen
            for n, kind in enumerate(kinds):
                t = tmpl(kind, {k: cs[n] for k, cs in slots.items()}, island=True, wave=None)
                if kind == "adventure":
                    t["adventure_id"] = int(weighted(ir, ic["adventures"]))
                    t["guard_tier"] = spec.get("adventure_guard")
                _roll_template(cfg, gr, ir, t, types)
                if kind in ("vault", "treasure"):
                    t["reward"]["grade"] = weighted(ir, spec["grade"])
                    if kind == "vault":
                        tier = cfg["zone_content"]["neutral"]["vault"]["guard_by_grade"][t["reward"]["grade"]]
                        t["guard_tier"], t["guard"] = tier, gr.roll(tier, ir)
                if kind == "spirit_item":
                    element = ir.choice(list(cfg["element_resource"]))
                    t["reward"].update(element=element, resource=cfg["element_resource"][element])
                if kind == "seated_cave":
                    # 复用已有洞府的完整妖王与英雄奖励样板，组内复制同一份。
                    sample = ir.choice([o for o in objects if o["type"] == kind and not o.get("island")])
                    t.update({key: copy.deepcopy(sample[key]) for key in ("guard", "reward")})
                    t["reward"]["realm"] = spec["seated_realm"]
                for k, c in t["cells"].items():
                    o = {key: copy.deepcopy(v) for key, v in t.items() if key not in ("cells", "ks")}
                    o.update(cell=c, k=k, zone=st.zone[c])
                    objects.append(o)
    return _finalize(cfg, st, objects, types)


def wave_groups(objects, td, types, key_zone=lambda o: o["zone"], cell=lambda o: o["cell"]):
    """中立区各波一次性物件到两侧主城的中位路程：{(波, 侧): [四家]}。侧 0 = 顺时针侧（B_k 看 Z_k），1 = 逆时针侧（B_k 看 Z_k-1）。"""
    import statistics
    lists = {}
    for o in objects:
        z = key_zone(o)
        if not 4 <= z < 8 or not o.get("wave") or not types[o["type"]].get("one_time"):
            continue
        j = z - 4
        lists.setdefault((o["wave"], 0, j), []).append(td[j][cell(o)])
        lists.setdefault((o["wave"], 1, (j + 1) % 4), []).append(td[(j + 1) % 4][cell(o)])
    out = {}
    for (w, side, k), ds in lists.items():
        out.setdefault((w, side), [0, 0, 0, 0])[k] = statistics.median(ds)
    return out


def _rebalance_waves(cfg, st, objects, td, rng):
    """fair 模式：同一中立区里、不同波次的两件一次性物件互换位置，让“各波到两侧主城的中位路程”四家接近。
    只换位置不换波次（阵图仍在第一波）；换进第三波的格要满足近出生区上限；禁制密室里的不动。总数、分波数量都不变。"""
    from .natural import swap_score
    types = cfg["object_types"]
    aim = cfg["fairness"]["tolerance"] - cfg["fairness"].get("rebalance_margin", 0.03)
    lim = getattr(st, "wave3_limits", None)
    score = lambda: swap_score(wave_groups(objects, td, types), aim)

    pools = {}
    for o in objects:
        # 禁制密室里的、等距格上的（mid）不动
        if (4 <= o["zone"] < 8 and o.get("wave") and types[o["type"]].get("one_time") and not o.get("in_seal")
                and not o.get("mid")):
            pools.setdefault((o["zone"], st.grid.level(o["cell"])), []).append(o)   # 地表、地下各换各的
    keys = sorted(k for k, v in pools.items() if len({o["wave"] for o in v}) > 1)
    if not keys:
        return
    cur = score()
    near = lambda j, c: min(td[j][c], td[(j + 1) % 4][c])
    for _ in range(cfg["fairness"].get("rebalance_trials", 1500)):
        if cur <= 0:
            break
        z, t = rng.choice(keys)
        a, b = rng.sample(pools[(z, t)], 2)
        if a["wave"] == b["wave"]:
            continue
        j = z - 4
        lv = lim if st.grid.level(a["cell"]) == 0 else getattr(st, "wave3_limits_under", lim)
        if lv is not None and ((a["wave"] == 3 and near(j, b["cell"]) > lv[j]) or
                               (b["wave"] == 3 and near(j, a["cell"]) > lv[j])):
            continue
        a["cell"], b["cell"] = b["cell"], a["cell"]
        new = score()
        if new < cur - 1e-9:
            cur = new
        else:
            a["cell"], b["cell"] = b["cell"], a["cell"]
    st.rebalance_score = round(cur, 3)


def _move_underground(cfg, st, templates, pl, td, rng):
    """把中立区（按波次比例 ug_wave_shares：第一波 underground_share_w1，第二、三波 underground_share）
    和中央区（按 underground_center）的一部分一次性内容挪到地下。
    中立区按波次各挑 round(share × 该波件数) 个模板，四区同一批模板，地下位置按 (B_k, B_k+1) 路程画像配对；
    禁制密室里的、等距格上的不挪。地下第三波另算近处上限（本区地下可放格的 max_quantile 分位）。"""
    from .underground import ug_cells, ug_opts, ug_wave_shares
    on, n, share, cshare = ug_opts(cfg)
    wave_share = ug_wave_shares(cfg)
    types = cfg["object_types"]
    one = lambda t: types[t["type"]].get("one_time")
    tz = lambda t: st.zone[t["cells"][t["ks"][0]]]
    near_cfg = cfg["waves"].get("wave3_near_birth", {})
    near_d = lambda k, i: min(td[k][i], td[(k + 1) % 4][i])
    pools = {k: sorted(near_d(k, i) for i in ug_cells(st, 4 + k) if pl.placeable(i)) for k in range(4)}
    if not all(pools.values()):
        raise GenError("有中立区没有地下洞穴")
    q = near_cfg.get("max_quantile", near_cfg.get("quantile", 0.35))
    st.wave3_limits_under = {k: p[min(len(p) - 1, int(len(p) * q))] for k, p in pools.items()}
    st.ug_moved = {}

    def move(t, kind, pred=None):
        for c in t["cells"].values():
            pl.occ.pop(c, None)
        zone_of = (lambda k: 4 + k) if kind == "neutral" else (lambda k: CENTER)
        roles = (0, 1) if kind == "neutral" else (0, 1, 2, 3)
        cells = pl.pick_fair(rng, list(t["ks"]), zone_of, pred, None, roles, level=1, loose=True)
        if cells is None:
            raise GenError("地下放不下 %s" % t["type"])
        t["cells"] = dict(cells)
        pl.occupy(list(cells.values()), t["type"])

    for w in (1, 2, 3):
        allw = [t for t in templates if one(t) and 4 <= tz(t) < 8 and t.get("wave") == w]
        cand = [t for t in allw if not t.get("in_seal") and not t.get("mid")]
        k_move = min(len(cand), int(round(wave_share[w] * len(allw))))
        chosen = rng.sample(cand, k_move)
        pred = (lambda k, i: near_d(k, i) <= st.wave3_limits_under[k]) if w == 3 and near_cfg.get("enabled") else None
        for t in chosen:
            move(t, "neutral", pred)
        st.ug_moved["neutral_wave%d" % w] = k_move
    if cshare > 0 and ug_cells(st, CENTER):
        allc = [t for t in templates if one(t) and tz(t) == CENTER and not any(c in st.pocket_cells for c in t["cells"].values())]
        k_move = min(len(allc), int(round(cshare * len(allc))))
        for t in rng.sample(allc, k_move):
            move(t, "center")
        st.ug_moved["center"] = k_move


def _rebalance_birth(cfg, st, objects, td, rng):
    """fair 模式：同一出生区里两件不同类型的物件互换位置，让“每类物件到本家主城的平均路程”四家接近
    （只有 1 件的类型离城 3 格对 4 格就差 33%，靠配对不一定配得准）。矿点、灵泉换过去仍要在 near_town 范围内；游荡妖兽不动。"""
    from .natural import swap_score
    bz = cfg["zone_content"]["birth"]
    aim = cfg["fairness"]["tolerance"] - cfg["fairness"].get("rebalance_margin", 0.03)
    movable = [o for o in objects if o["zone"] < 4 and o["type"] not in ("town", "wandering", "ferry")]
    types = sorted({o["type"] for o in movable})

    def groups():
        out = {}
        for t in types:
            vals = []
            for k in range(4):
                ds = [td[k][o["cell"]] for o in movable if o["zone"] == k and o["type"] == t]
                vals.append(sum(ds) / len(ds) if ds else 0)
            out[t] = vals
        return out

    def ok(o, c):
        lo, hi = bz.get(o["type"], {}).get("near_town", [0, 999])
        return lo * st.scale <= td[o["zone"]][c] <= hi * st.scale

    by_zone = {k: [o for o in movable if o["zone"] == k] for k in range(4)}
    cur = swap_score(groups(), aim)
    for _ in range(cfg["fairness"].get("rebalance_trials", 1500)):
        if cur <= 0:
            break
        k = rng.randrange(4)
        a, b = rng.sample(by_zone[k], 2)
        if a["type"] == b["type"] or not ok(a, b["cell"]) or not ok(b, a["cell"]):
            continue
        a["cell"], b["cell"] = b["cell"], a["cell"]
        new = swap_score(groups(), aim)
        if new < cur - 1e-9:
            cur = new
        else:
            a["cell"], b["cell"] = b["cell"], a["cell"]


def _far_row(st, pk):
    """密室里离入口最远的一排 3 格。"""
    g = st.grid
    ex, ey = g.xy(pk["entrance"])
    cx, cy = g.xy(pk["center"])
    dx, dy = (cx - ex) // 2, (cy - ey) // 2   # 从入口指向中心
    fx, fy = cx + dx, cy + dy
    px, py = dy, dx                         # 垂直方向
    return [g.idx(fx - px, fy - py), g.idx(fx, fy), g.idx(fx + px, fy + py)]


def _assign_template_adventures(cfg, rng, templates):
    pool = dict(cfg["neutral_adventure_pool"])
    slots = sorted((t for t in templates if t["type"] == "adventure" and "slot" in t), key=lambda t: t["slot"])
    adv = cfg["zone_content"]["neutral"]["adventure"]
    nform = adv["formation_slots"] + adv["formation_mid_slot"]
    plain_slots = [t for t in slots if t["slot"] >= nform]
    ids = list(pool)
    if len(ids) < len(plain_slots) + adv["formation_mid_slot"]:
        raise GenError("普通奇遇池太小")
    picked = []
    weights = dict(pool)
    for _ in range(len(plain_slots) + adv["formation_mid_slot"]):
        keys = [k for k in ids if k not in picked]
        picked.append(rng.choices(keys, weights=[weights[k] for k in keys])[0])
    for t, aid in zip(plain_slots, picked):
        t["adventure_id"] = int(aid)
    for t in slots:
        if t["slot"] < nform:
            t["formation_slot"] = True
            if t.get("mid"):
                t["odd_zone_adventure_id"] = int(picked[-1])


def _roll_template(cfg, gr, rng, t, types):
    otype = t["type"]
    if otype in ("treasure", "vault", "storage_bag", "spirit_item"):
        t["reward"] = roll_reward(cfg, rng, otype, in_seal=t.get("in_seal", False))
    if otype == "vault":
        spec = cfg["zone_content"]["neutral"]["vault"]["guard_by_grade"]
        t["guard_tier"] = "neutral_heavy" if t.get("in_seal") else spec[t["reward"]["grade"]]
    gt = t.get("guard_tier")
    if isinstance(gt, dict):          # 概率表，如宝物点“无守军 / 弱守军”
        gt = weighted(rng, gt)
        t["guard_tier"] = None if gt == "none" else gt
    if otype == "adventure":
        if "adventure_id" in t:       # 阵图槽位的奇遇编号复制后才定，守军届时再掷
            a = cfg["adventures"][str(t["adventure_id"])]
            t["guard_tier"] = t.get("guard_tier") or a.get("guard")
            t["guard"] = (gr.roll(t["guard_tier"], rng, a.get("identity"), a.get("identity_species"))
                          if t["guard_tier"] else None)
    elif t.get("guard_tier"):
        pool = cfg["water"]["sea_species"] if t.pop("sea_pool", None) else None
        t["guard"] = gr.roll(t["guard_tier"], rng, pool=pool)
    if otype == "bounty":
        kinds = cfg["rewards"]["bounty_kinds"]
        kind = weighted(rng, {k: v["weight"] for k, v in kinds.items()})
        t["bounty"] = {"kind": kind, "reward": kinds[kind]["reward"]}
        if kind == "交付资源":
            t["bounty"]["need"] = "交付 3 份%s" % rng.choice(list(cfg["element_resource"].values()))
        elif kind == "带兵到场":
            t["bounty"]["need"] = "带 10 名筑基%s到场（不消耗）" % rng.choice(list(cfg["lineages"]))
        elif kind == "讨伐":
            t["bounty"]["need"] = "击败本区标出的一支游荡妖兽"
        else:
            t["bounty"]["need"] = "主英雄达到金丹"


def wave_split(n, split):
    """中立区一次性内容的分波数量 (n1, n2, n3)，放置流程和分波流程共用。"""
    n1 = int(round(n * split[0]))
    n2 = int(round(n * split[1]))
    n3 = n - n1 - n2
    if n3 < 0:
        raise ValueError("配置错误：neutral_split 之和超过 1")
    return n1, n2, n3


def _assign_waves(cfg, rng, templates, st):
    wv = cfg["waves"]
    types = cfg["object_types"]
    one_time = lambda t: types[t["type"]].get("one_time", False)
    tz = lambda t: st.zone[t["cells"][t["ks"][0]]]
    neutral = [t for t in templates if one_time(t) and 4 <= tz(t) < 8]
    n = len(neutral)
    n1, n2, n3 = wave_split(n, wv["neutral_split"])
    pre3 = [t for t in neutral if t.get("wave") == 3]       # 放置时已定为第三波（靠近出生区）
    forced = [t for t in neutral if t.get("formation_slot")]
    rest = [t for t in neutral if not t.get("formation_slot") and t.get("wave") != 3]
    rng.shuffle(rest)
    if len(forced) > n1:
        raise GenError("阵图数超过第一波容量")
    if pre3 and len(pre3) != n3:
        raise ValueError("配置不一致：预定的第三波 %d 处，按分波比例应为 %d 处" % (len(pre3), n3))
    first = forced + rest[:n1 - len(forced)]
    for t in first:
        t["wave"] = 1
    for t in rest[n1 - len(forced):n1 - len(forced) + n2]:
        t["wave"] = 2
    for t in rest[n1 - len(forced) + n2:]:
        t["wave"] = 3
    for t in templates:
        if "wave" in t:
            continue
        if not one_time(t):
            t["wave"] = None
        elif tz(t) < 4:
            t["wave"] = wv["birth_wave"]
        else:
            t["wave"] = wv["center_wave"]


def _formation_plan(cfg, rng, lineages):
    """中立区阵图：每种流派阵图全图 3 份，出生区按开局流派各保底 1 份，其余放中立区；
    Z0/Z2 各 4 份、Z1/Z3 各 3 份，同一中立区不重复。"""
    per = cfg["formation_copies_per_lineage"]
    need = {}
    for ln in cfg["lineages"]:
        need[ln] = max(0, per - sum(1 for x in lineages if x["lineage"] == ln))
    adv = cfg["zone_content"]["neutral"]["adventure"]
    cap = [adv["formation_slots"] + (adv["formation_mid_slot"] if z % 2 == 0 else 0) for z in range(4)]
    total = sum(need.values())
    cut = []
    if total > sum(cap):
        # 同一流派开局超过 3 家时中立区名额不够，从份数最多的流派里扣
        while total > sum(cap):
            ln = max(sorted(need), key=lambda k: need[k])
            need[ln] -= 1
            total -= 1
            cut.append(ln)
    for _ in range(200):
        left = list(cap)
        plan = [[] for _ in range(4)]
        ok = True
        items = sorted(need.items(), key=lambda kv: (-kv[1], rng.random()))
        for ln, cnt in items:
            zones = sorted(range(4), key=lambda z: (-left[z], rng.random()))
            chosen = [z for z in zones if left[z] > 0][:cnt]
            if len(chosen) < cnt:
                ok = False
                break
            for z in chosen:
                plan[z].append(ln)
                left[z] -= 1
        if ok:
            return plan, need, cut
    raise GenError("阵图分配失败")


def _assign_zone_attrs(cfg, gr, rng, st, objects, lineages):
    els = cfg["elements"]
    lin_cfg = cfg["lineages"]
    m = cfg["monsters"]
    by = lambda otype: sorted((o for o in objects if o["type"] == otype), key=lambda o: (o["zone"], o["cell"]))

    def fam(o):
        return o["zone"] if o["zone"] < 4 else None

    for o in by("town"):
        L = lineages[o["zone"]]
        o["lineage"] = L["lineage"]
        o["element"] = L["element"]
        o["info"] = "开局流派 %s，灵脉 %s（灵物库产 %s）" % (L["lineage"], L["element"], cfg["element_resource"][L["element"]])
    for o in by("mine_element"):
        if o["zone"] < 4:
            o["element"] = lineages[o["zone"]]["element"]
    for o in by("adventure"):
        if o["zone"] < 4 and o.get("adventure_id") == 1:
            L = lineages[o["zone"]]
            o["formation"] = lin_cfg[L["lineage"]]["formation"]
            o["formation_lineage"] = L["lineage"]

    def neutral_allowed(z):
        k = z - 4
        excl = {lineages[k]["element"], lineages[(k + 1) % 4]["element"]}
        al = [e for e in els if e not in excl]
        return al or list(els)

    all_mines, all_sites = by("mine_element"), by("city_site")
    for z in range(4, 8):
        al = neutral_allowed(z)
        mines = [o for o in all_mines if o["zone"] == z]
        picks = rng.sample(al, min(len(al), len(mines)))
        while len(picks) < len(mines):
            picks.append(rng.choice(al))
        for o, e in zip(mines, picks):
            o["element"] = e
        for o in all_sites:
            if o["zone"] == z:
                e = rng.choice(al)
                o["element"] = st.zone_element.get(z) or e     # 与本区地表的灵脉一致
                o["info"] = "第二座可建城的城址，灵脉 %s" % o["element"]

    # 全图 6 份、流派各 1 的物件
    for otype in ("rogue_camp", "dao_platform", "tomb"):
        objs = by(otype)
        names = list(lin_cfg)
        rng.shuffle(names)
        for o, ln in zip(objs, names * 2):
            o["lineage"] = ln
            if otype == "tomb":
                o["name_detail"] = lin_cfg[ln]["tomb"]
        if len(objs) != len(names):
            st.warnings.append("%s 数量 %d 与流派数 %d 不一致" % (otype, len(objs), len(names)))

    # 灵兽巢穴：筑基物种 5 座、炼气物种 3 座
    nests = by("beast_nest")
    ns = m["nest_species"]
    species = [(s, "筑基") for s in ns["筑基"]] + [(s, "炼气") for s in rng.sample(ns["炼气"], ns["炼气_count"])]
    rng.shuffle(species)
    for o, (s, r) in zip(nests, species):
        o["species"], o["realm"] = s, r

    # 中立区阵图
    plan, need, cut = _formation_plan(cfg, rng, lineages)
    st.formation_need = dict(need)
    if cut:
        st.warnings.append("中立区阵图名额只有 %d 个，%s 各少放 1 份" % (sum(need.values()), "、".join(cut)))
    for z in range(4, 8):
        slots = sorted((o for o in objects if o["type"] == "adventure" and o["zone"] == z and o.get("formation_slot")),
                       key=lambda o: o["slot"])
        lns = list(plan[z - 4])
        rng.shuffle(lns)
        # 等距格的第 3 号只在 Z0/Z2 放阵图
        fixed = [o for o in slots if not o.get("mid")]
        mids = [o for o in slots if o.get("mid")]
        if (z - 4) % 2 == 0:
            targets = fixed + mids
        else:
            targets = fixed
            for o in mids:
                o.pop("formation_slot", None)
                o["adventure_id"] = o.pop("odd_zone_adventure_id")
        for o in slots:
            o.pop("odd_zone_adventure_id", None)
        for o, ln in zip(targets, lns):
            o["adventure_id"] = lin_cfg[ln]["formation_adventure"]
            o["formation"] = lin_cfg[ln]["formation"]
            o["formation_lineage"] = ln
        leftover = targets[len(lns):]
        if leftover:   # 同一流派开局家数超过 3 时阵图名额不足，空出的槽位按普通奇遇池补，避开本区已有编号
            pool = cfg["neutral_adventure_pool"]
            used = {str(o.get("adventure_id")) for o in objects if o["type"] == "adventure" and o["zone"] == z}
            for o in leftover:
                keys = [k for k in pool if k not in used] or list(pool)
                aid = rng.choices(keys, weights=[pool[k] for k in keys])[0]
                used.add(aid)
                o.pop("formation_slot", None)
                o["adventure_id"] = int(aid)
    # 复制后才定编号的奇遇（阵图槽位、Z1/Z3 等距格）：同一编号共用一份守军，保持各区一致
    guard_cache = {o["adventure_id"]: (o.get("guard_tier"), o["guard"]) for o in objects
                   if o["type"] == "adventure" and 4 <= o["zone"] < 8 and "guard" in o}
    for o in sorted(objects, key=lambda o: (o["zone"], o["cell"])):
        if o["type"] == "adventure" and o.get("adventure_id") is not None and "guard" not in o:
            key = o["adventure_id"]
            if key not in guard_cache:
                a = cfg["adventures"][str(o["adventure_id"])]
                tier = a.get("guard")
                guard_cache[key] = (tier, gr.roll(tier, rng, a.get("identity"), a.get("identity_species")) if tier else None)
            o["guard_tier"], o["guard"] = guard_cache[key]
        if o["type"] == "adventure" and o.get("adventure_id") == 15:
            o["formation"] = "特殊阵图（待设计）"

    # 坐化洞府：6 只妖王抽 4 只坐镇
    caves = by("seated_cave")
    yw = list(m["yao_wang"])
    rng.shuffle(yw)
    for o, name in zip(caves, yw):
        spec = m["yao_wang"][name]
        n_esc, per = spec["escort"]
        esc = [{"name": rng.choice(m["jindan_species"]), "realm": "金丹", "count": per} for _ in range(n_esc)]
        o["guard"] = {"tier": "yao_wang", "label": "妖王坐镇（金丹单体 + 护卫）", "realm": "金丹",
                      "head": {"name": name, "class": spec["class"], "realm": "金丹"}, "units": esc,
                      "power": round(gr.power(esc), 1), "power_note": "只计护卫，妖王本体战力未标定"}
        o["reward"] = {"hero": weighted(rng, cfg["rewards"]["seated_cave_hero_grade"]), "realm": "筑基",
                       "lineage": rng.choice(list(lin_cfg))}
    unused = yw[len(caves):]
    st.unused_yao_wang = unused

    # 灵瑞：6 只抽 4 只
    beasts = by("auspicious_beast")
    names = rng.sample(m["auspicious"], len(beasts))
    for o, nm in zip(beasts, names):
        o["species"] = nm

    # 五行灵物：全图五行尽量均分
    items = by("spirit_item")
    pool = [els[i % len(els)] for i in range(len(items))]
    rng.shuffle(pool)
    for o, e in zip(items, pool):
        o["reward"] = dict(o["reward"], element=e, resource=cfg["element_resource"][e])

    # 中央禁制后的守军头目：5 只凶兽抽 4 只
    heads = [o for o in objects if o.get("head") in ("凶兽元婴", "凶兽化神")]
    heads.sort(key=lambda o: (o["cell"]))
    xs = rng.sample(m["xiong_shou"], len(heads))
    for o, nm in zip(heads, xs):
        version = "化神" if o["head"] == "凶兽化神" else "元婴"
        esc_n, esc_per = m["xiong_shou_escort"]
        o["guard"] = dict(o["guard"])
        o["guard"]["head"] = {"name": nm, "realm": version, "escort": "%d 支 × %d 只" % (esc_n, esc_per)}
        o["guard"]["power_note"] = "只计护卫守军，凶兽头目战力未标定"
        o.pop("head")

    # 首领双巢：一个物件含两座巢，各自 4 轮不重复轮换
    for o in by("boss_lair"):
        o["lairs"] = []
        for nm in cfg["center_hub"]["lairs"]:
            order = list(m["bosses"][nm])
            rng.shuffle(order)
            o["lairs"].append({"name": nm, "rotation": [{"round": r, "boss": b} for r, b in zip(m["boss_rounds"], order)]})
        o["lair_count"] = len(o["lairs"])
        o["reward"] = {"drop": cfg["rewards"]["boss_drop"], "per": "每座巢每次刷新的首领"}
        o["info"] = "首领双巢（%s），位于地图正中心；R20 首波为元婴“初醒”形态（候选）；首领不能预先驻守" % " + ".join(
            l["name"] for l in o["lairs"])

    # 秘境：两条 90° 轨道各 4 个，每个四分之一的两个开放回合搭配成先后均衡
    realms = sorted(by("secret_realm"), key=lambda o: (o["k"], o["cell"]))
    sr = cfg["rewards"]["secret_realm"]
    rounds = sorted(sr["open_rounds"])
    pairs = [(rounds[i], rounds[-1 - i]) for i in range(len(rounds) // 2)]
    rng.shuffle(pairs)
    for k in range(4):
        q = [o for o in realms if o["k"] == k]
        a, b = pairs[k % len(pairs)]
        for o, r in zip(q, (a, b) if rng.random() < 0.5 else (b, a)):
            o["open_round"] = r
            o["realm_gate"] = "金丹" if r in rounds[:sr["jindan_first"]] else "元婴"
            o["reward"] = {"first_clear": sr["first_clear"]}

    # 讨伐悬赏：指向同区一支游荡妖兽
    used = set()
    for o in by("bounty"):
        if o["bounty"]["kind"] == "讨伐":
            tg = sorted((w for w in objects if w["type"] == "wandering" and w["zone"] == o["zone"]
                         and w["cell"] not in used), key=lambda w: w["cell"])
            if tg:
                used.add(tg[0]["cell"])
                o["bounty"] = dict(o["bounty"], target_cell=tg[0]["cell"])


def _finalize(cfg, st, objects, types):
    g = st.grid
    objects.sort(key=lambda o: (o["zone"], o["type"], o["cell"]))
    counters = {}
    out = []
    for o in objects:
        zn = zone_name(o["zone"])
        key = (zn, o["type"])
        counters[key] = counters.get(key, 0) + 1
        x, y = g.xy(o["cell"])
        lv = g.level(o["cell"])
        rec = {
            "id": "%s-%s-%02d" % (zn, o["type"], counters[key]),
            "type": o["type"],
            "name": types[o["type"]]["name"],
            "class": types[o["type"]]["class"],
            "x": x, "y": y,
            "zone": zn,
            "zone_kind": zone_kind(o["zone"]),
            "wave": o.get("wave"),
            "guard": o.get("guard"),
            "reward": o.get("reward"),
            "realm_gate": o.get("realm_gate"),
        }
        if lv:
            rec["level"] = lv
        if rec["wave"]:
            w = str(rec["wave"])
            special = cfg["waves"].get("center_rounds", {}) if rec["zone_kind"] == "center" else {}
            rec["wave_round"] = special.get(w, cfg["waves"]["rounds"].get(w))
        for extra in ("lineage", "element", "formation", "formation_lineage", "adventure_id", "species", "realm",
                      "lairs", "lair_count", "open_round", "bounty", "gate", "info", "name_detail", "mid", "slot",
                      "in_seal", "ferry_kind", "gate_end", "island"):
            if o.get(extra) is not None:
                rec[extra] = o[extra]
        if o["type"] == "adventure":
            rec["adventure_name"] = cfg["adventures"][str(o["adventure_id"])]["name"]
        if o["type"] == "mine_element" and o.get("element"):
            rec["resource"] = cfg["element_resource"][o["element"]]
        out.append(rec)
    # 传送阵、地下通道配对，悬赏目标改成 id / 坐标
    by_cell = {(r["x"], r["y"], r.get("level", 0)): r for r in out}
    key = lambda i: g.xy(i) + (g.level(i),)
    for a, b in st.portal_pairs:
        ra, rb = by_cell[key(a)], by_cell[key(b)]
        ra["portal_to"] = [rb["x"], rb["y"]]
        rb["portal_to"] = [ra["x"], ra["y"]]
        ra["pair_id"] = rb["pair_id"] = "%s~%s" % (ra["id"], rb["id"])
    for p in getattr(st, "passages", []):
        ra, rb = by_cell[key(p["surface"])], by_cell[key(p["underground"])]
        ra["tunnel_to"] = [rb["x"], rb["y"], 1]
        rb["tunnel_to"] = [ra["x"], ra["y"], 0]
        ra["pair_id"] = rb["pair_id"] = "%s~%s" % (ra["id"], rb["id"])
    for r in out:
        if r.get("bounty", {}).get("target_cell") is not None:
            r["bounty"] = dict(r["bounty"], target=by_cell[key(r["bounty"]["target_cell"])]["id"])
            r["bounty"].pop("target_cell")
    return out
