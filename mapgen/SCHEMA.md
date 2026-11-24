# map.json 字段说明（format = `xiuxian-mapgen/2`）

`python3 -m mapgen` 写出的 `map.json`，与 `mapgen.generate()` 返回的 dict 完全相同。
同一组（seed、size、lineages、配置）的结果逐字节一致，跨进程也一样。

## 0. 调用方式

```python
from mapgen import generate, generate_batch, load_config

m = generate(42)                     # 默认 97×97
m = generate(42, size=73)            # 奇数边长，≥ 61（实测 61–121 都稳定）
m = generate(7, size=97, lineages=["剑修", "体修", "符修", "法修:木"])
cfg = load_config()                  # 改配置后传入：generate(1, config=cfg)
for seed, m, err in generate_batch(range(1, 301), size=97):
    ...                              # m 为 None 时 err 是失败原因（某个 seed 在重试上限内没生成成功）
```

- `generate(seed, size=None, lineages=None, config=None, config_path=None)`：`size` 是第二个参数，**流派必须用 `lineages=` 关键字传**；若把列表当第二个位置参数传入，会抛出 `TypeError`。
- 偶数边长或小于 61 会抛出 `ValueError`（更小的图放不下中央中枢，或重试次数太多），非整数抛出 `TypeError`。
- `generate()` 在 40 次尝试内都没生成合格地图时抛出 `RuntimeError`，抽样中从未发生。
- `generate_batch()` 会先检查尺寸、流派，参数有误时直接抛出异常，不会逐个 seed 报错。
- 命令行：
  - 单张：`python3 -m mapgen --seed 42 [--size 73]`；
  - 批量：`python3 -m mapgen --seeds 1-300 --size 97 --no-preview`；
  - 输出目录：`<out>/seed-<seed>/`，非默认尺寸加后缀，如 `seed-42-s73/`。
- 97×97 单张平均约 1 秒（含重试），73×73 约 0.5 秒。

## 1. 坐标、地形、区域

| 字段 | 说明 |
|---|---|
| `width`, `height` | 边长，相等且为奇数（默认 97） |
| `center` | 正中心格 `[m, m]`，`m = width // 2`。地图绕它旋转 90° 对称 |
| `terrain` | `height` 个字符串，每串 `width` 个字符；`terrain[y][x]` 为格 (x, y) 的地形，原点在左上 |
| `zones` | 同上，每格所属区域的字符 |
| `legend.terrain` | 地形字符 → `{name, terrain, cost}` |
| `legend.zones` | 区域字符 → 区域编号 |
| `legend.object_types` | 物件类型 → `{name, class, glyph, one_time?}` |
| `movement` | 行动力规则：`action_points` = 20，`cost` 为地形费用，`diagonal` = true，`diagonal_factor` = 1.0 |

地形编码：

| 字符 | terrain | 费用 | 说明 |
|---|---|---|---|
| `.` | plain | 1 | 平地 |
| `=` | road | 1 | 道路（主路和支路，费用同平地） |
| `f` | forest | 2 | 林地（困难） |
| `h` | hill | 2 | 山地（困难；关口奇偶调整的隘口也是 h） |
| `x` | rock | — | 乱石，不可通行（含中枢墙、密室墙） |
| `#` | cliff | — | 山崖，区域边界，不可通行 |

- **行军**：8 方向，进入格子付该格费用，斜走与直走同价。站在传送阵一端可以 0 费用到另一端。
- **物件格**：一律是可通行地形，物件本身可以穿行（经过即触发）。守军不占邻格。

区域字符：`0`–`3` = 出生区 B0–B3（左上、右上、右下、左下），`4`–`7` = 中立区 Z0–Z3（Zi 夹在 Bi 与 B(i+1) 之间：Z0 上、Z1 右、Z2 下、Z3 左），`8` = 中央区 C。

`zone_info[]`（9 项）：

| 字段 | 说明 |
|---|---|
| `id`, `char`, `kind` | 如 `Z0`、`"4"`、`neutral`；kind 取 birth / neutral / center |
| `area`, `passable` | 总格数、可通行格数 |
| `objects`, `passable_per_object` | 区内物件数、每个物件分到的可通行格 |
| `rock`, `rock_blob_max`, `rock_far_from_road` | 乱石格数（不含中枢）、最大乱石连通块、离道路超过 6 格的乱石格数 |
| `family`, `lineage` | 出生区所属家（0–3）与开局流派，其余区域为 null |

## 2. 参数与元信息

| 字段 | 说明 |
|---|---|
| `format` | `xiuxian-mapgen/2` |
| `template`, `title` | 模板名 |
| `seed` | 种子 |
| `attempt` | 通过的那次尝试的编号，从 0 计（命令行和预览页显示为「第 attempt + 1 次尝试通过」） |
| `rejected_attempts` | 之前失败的原因 |
| `params.size` | 边长 |
| `params.lineages` | `[{lineage, element}] × 4`，按 B0..B3 顺序 |
| `params.config` | 配置路径；调用方直接传入配置 dict 时为「（调用方传入的配置）」 |
| `params.config_sha1` | 实际所用配置（含 size 覆盖）的 SHA-1，可用来判断两张图是否同一套配置 |
| `warnings` | 非致命提示，如同流派过多时阵图名额不足 |
| `checks[]` | 13 项自动检查 `{name, ok, detail}`，返回的地图全部 ok |
| `unused_yao_wang` | 本局没出场的妖王 |

## 3. 物件 `objects[]`

所有物件都有以下字段：

| 字段 | 说明 |
|---|---|
| `id` | `"<区域>-<type>-<序号>"`，如 `Z0-vault-03` |
| `type` | 物件类型（见下表） |
| `name` | 中文名 |
| `class` | A / B / C / D / E / F / 城镇 / 野怪 / 关口 / 灵瑞（设定文档第四节分类） |
| `x`, `y` | 坐标 |
| `zone`, `zone_kind` | 如 `B2`、`birth` |
| `wave` | 一次性物件的开放波次：1 = 开局，2 = 第二波，3 = 第三波（只有中立区有）；不分波的为 null |
| `wave_round` | 波次对应的出现回合，仅 wave 非空时有：wave 1 → 1；中立区 wave 2 → 36、wave 3 → 50；**中央区 wave 2 → 37**。请直接读这个字段，不要按 wave 自己换算 |
| `guard` | 守军，无守军为 null（见第 4 节） |
| `reward` | 奖励，没有为 null（见第 5 节） |
| `realm_gate` | 主英雄需达到的境界才能拿：`"金丹"` / `"元婴"` / null。禁制格本身、禁制后面的物件、秘境入口有此字段 |

可选字段：

| 字段 | 出现于 |
|---|---|
| `lineage` | town、rogue_camp、dao_platform、tomb |
| `element` | town、city_site、mine_element；五行灵物的五行在 `reward.element` |
| `resource` | mine_element（对应五行稀有资源） |
| `adventure_id`, `adventure_name` | adventure（奇遇编号 1–17，见设定 10.2） |
| `formation`, `formation_lineage` | 阵图奇遇（#1、#5–#10）；#15 只有 `formation` = "特殊阵图（待设计）" |
| `slot` | 中立区奇遇的槽位编号（0–6；0–2 为阵图槽，3 为等距槽） |
| `mid` | true = 放在到两侧主城路程相等的格上。用于中立区第 3 号奇遇槽，以及 Z0/Z2 多出的那份流派类物件（rogue_camp、dao_platform、tomb、post_station） |
| `in_seal` | true = 在金丹禁制密室里 |
| `species`, `realm` | beast_nest（巢穴物种与境界）、auspicious_beast（灵瑞名） |
| `name_detail` | tomb（剑冢、兽冢等） |
| `bounty` | `{kind, need, reward, target?}`，`target` 为讨伐目标的物件 id |
| `gate` | gate_guard：`{between: [区域, 区域]}` |
| `portal_to`, `pair_id` | portal：另一端坐标、配对标识 |
| `open_round` | secret_realm：开放回合 |
| `lairs`, `lair_count` | boss_lair（见下） |
| `info` | 说明文字 |

物件类型（每局数量固定，除标注外与设定第十二节一致）：

| type | 名称 | 类 | 全图 | 分布 / 说明 |
|---|---|---|---|---|
| town | 主城 | 城镇 | 4 | 每家 1 |
| city_site | 空城址 | 城镇 | 4 | 每中立区 1 |
| mine_lingshi | 灵石矿 | A | 12 | 出生 1 + 中立 2 |
| mine_wood / mine_ore | 灵木场 / 灵矿脉 | A | 各 4 | 出生区 |
| mine_element | 五行矿 | A | 12 | 出生 1（本脉）+ 中立 2（非相邻两家灵脉） |
| rogue_camp | 散修聚落 | A | 6 | Z0/Z2 各 2，Z1/Z3 各 1，流派各 1 |
| beast_nest | 灵兽巢穴 | A | 8 | 中立 2 |
| observatory | 观星台 | A | 4 | 中立 1 |
| treasure | 宝物点 | B | 120 | 出生 10 / 中立 18 / 中央 8 |
| vault | 守护宝库 | B | 40 | 中立 10（2 在金丹禁制后） |
| storage_bag | 储物袋 | B | 60 | 4 / 9 / 8；中央的 8 个有元婴守军 |
| spirit_item | 五行灵物 | B | 28 | 中立 6 + 中央 4 |
| adventure | 仙洞/遗迹 | B | 40 | 出生 #1 ×4、中立 7×4、中央 #13 ×4 + #14 ×2 + #15 ×2 |
| seated_cave | 坐化洞府 | B | 4 | 中立 1，妖王坐镇 |
| enlightenment_stele | 悟道碑 | C | 8 | 出生 1 + 中立 1 |
| marrow_pool | 洗髓池 | C | 2 | 中枢东、西内室 |
| dao_platform | 问道台 | C | 6 | 同散修聚落；每区 1 座在金丹禁制后 |
| spring | 灵泉 | D | 8 | 出生 1 + 中立 1 |
| tomb | 流派古冢 | D | 6 | 同散修聚落 |
| wild_field | 野生灵田 | D | 8 | 中立 2 |
| post_station | 驿站 | D | 6 | 同散修聚落，放路边 |
| bounty | 悬赏 | E | 8 | 中立 2 |
| seal_jindan | 金丹禁制 | E | 4 | 中立区密室入口 |
| seal_yuanying | 元婴禁制 | E | **4** | 中枢 4 个内室入口（**文档写 2 处**，见第 7 节） |
| secret_realm | 秘境入口 | E | 8 | 中央区，每四分之一 2 个 |
| boss_lair | 首领巢 | E | **1 个物件 = 2 座巢** | 正中心双巢，见下 |
| portal | 传送阵 | F | 8 端（4 对） | 每中立区 1 端，另一端在中央区外缘 |
| auspicious_beast | 灵瑞 | 灵瑞 | 4 | 中立 1（初始位置） |
| wandering | 游荡妖兽 | 野怪 | 28 | 出生 3 + 中立 4；中央不放 |
| gate_guard | 关口守军 | 关口 | 12 | 每个关口 1 支，放在高一级区域那侧 |

- **首领双巢** `boss_lair`：
  - 全图只有 1 个物件，坐标就是 `center`；
  - `lair_count` = 2；`lairs` = `[{name: "凶墟" | "大荒", rotation: [{round, boss}] × 4}]`，rotation 对应 R20 / 40 / 60 / 75 的首领；
  - `reward.drop` 为每座巢每次刷新首领的掉落；
  - 统计「首领巢」数量时请按 `lair_count` 计（`summary.by_type` 已这样算）；
  - 首领巢不在禁制后面，`realm_gate` 为 null。
- **秘境** `secret_realm`：`open_round` 取 13 / 19 / 25 / 31 / 36 / 41 / 47 / 52；前 3 个 `realm_gate` 为金丹，其余为元婴。`reward.first_clear` 为首通奖励说明。
- **一次性物件**（`legend.object_types[*].one_time` = true）：treasure、vault、storage_bag、spirit_item、adventure、seated_cave、bounty。
  - 出生区全部 wave 1；中央区全部 wave 2（`wave_round` = 37），**且都有元婴档以上守军**（储物袋也有）；
  - 中立区每区 53 处，按 32 / 11 / 10 分到 1 / 2 / 3 波，阵图只在第 1 波；
  - 中立区第 3 波放在离两侧出生区近的一带：到两侧主城中较近一家的路程 ≤ `summary.wave3_near_limit`，检查会逐个核对。
    - 上限 = 本区全部可放格（不看占用）这一路程的 `summary.wave3_near_quantile` 分位，默认 0.25。
    - 第 1、2 波和其他物件按原规则先放，第 3 波最后只用剩下的近处格。不够时按 0.05 一步放宽，最多到 0.35，仍不够就换子种子重试。配置见 `waves.wave3_near_birth`。阵图、金丹禁制密室里的宝库和问道台、等距格奇遇位置另有规定，不会分到第 3 波；
  - 其余类型 `wave` = null（开局即在、不分波）。

## 4. 守军 `guard`

```json
{"tier": "neutral_light", "label": "中立区轻档", "realm": "筑基",
 "units": [{"name": "旋龟", "realm": "筑基", "count": 5}, {"name": "铁脊苍狼", "realm": "筑基", "count": 1}],
 "power": 17.0}
```

- `power`：等效战力 = Σ 只数 × 境界单位战力 × 五虫系数。
  - 境界单位战力：炼气 0.952、筑基 2.595、金丹 7.4、元婴 18.5、化神 47.95；
  - 五虫系数：毛 1.10、羽 1.09、鳞 1.05、介 1.09、倮 1.10，修士 1.0；
  - 数值按守军战力表的样板阵容反推，与《野外妖兽与首领》第四节的「等效战力（含英雄）」同一口径。
- `tier` 档位：

  | tier | 战力区间 | 境界 |
  |---|---|---|
  | birth_mine | 4.5–5.5 | 炼气 |
  | birth_weak | 9.5–11.5 | 炼气 |
  | birth_strong | 15.5–18.5 | 筑基 |
  | neutral_light | 16.5–19.5 | 筑基 |
  | neutral_heavy | 55–65 | 金丹 |
  | center_yuanying | 54–64 | 元婴 |
  | center_huashen | 290–340 | 化神 |
  | yao_wang | 妖王坐镇（坐化洞府） | 金丹 |

- `head`（可选）：头目。
  - 坐化洞府：`{name: 妖王, class, realm: "金丹"}`；
  - #14 / #15：`{name: 凶兽, realm: "元婴" | "化神", escort}`。
  - **头目本体战力未标定，`power` 只计护卫**，见 `power_note`。
- `units[].name` 可能是妖兽物种，也可能是修士身份（剑修、符修、守园傀儡），后者五虫系数按 1.0。

## 5. 奖励 `reward`

| type | 结构 |
|---|---|
| treasure | `{grade: "凡器" \| "灵器", slot}`，slot 为 11 个法器部位之一（戒、杂佩各 2 位） |
| vault | `{grade: "灵器" \| "宝器", slot: "可选空位", artifact?: "蓝" \| "紫" \| "橙" \| "红"}`；有 `artifact` 表示另得 1 件该色法宝 |
| storage_bag | `{choose_one: [{"灵石": n}, {"基础资源": n, "可选": ["灵木", "灵矿"]}]}`，玩家二选一 |
| spirit_item | `{amount: 1 \| 2, element, resource}` |
| seated_cave | `{hero: "玄品" \| "黄品", realm: "筑基", lineage}` |
| secret_realm | `{first_clear: 说明}` |
| boss_lair | `{drop: 说明, per: "每座巢每次刷新的首领"}` |

- 奇遇奖励按设定 10.2 的选项结算，`adventure_id` 已足够查表，`reward` 为 null。
- 悬赏奖励在 `bounty.reward` 里。
- 四家出生区，以及中立区、中央区按旋转复制的物件，奖励和守军都是同一份掷骰结果。

## 6. 关口、传送阵、密室、中枢

- `connections[]`（12 条）：`{between: [A, B], gate: [[x, y] A 侧, [x, y] B 侧], passage: 关口通道格, guard_id, guard_power}`。
  - 分区之间只有这些地方相通，出生区之间不直连；
  - 连接为 Bi–Zi、Bi–Z(i−1)、Zi–C。
- `portals[]`（4 对）：`{ends: [[x, y] 中立区端, [x, y] 中央区端], zones}`。双向，传送不扣点。
- `pockets[]`：禁制密室，`{kind, zone, entrance: 禁制格, inner: 内部格, orbit_index}`。
  - `seal_jindan` ×4：每中立区一间 3×3 密室，内有 2 座宝库和 1 座问道台；
  - `seal_yuanying` ×4：中枢内室，`orbit_index` 0 / 1 / 2 / 3 = 北 / 东 / 南 / 西；北、南内室各放 #15，东、西内室各放 #14 和洗髓池；
  - 内室只能经禁制格进出。
- `hub`：中央中枢。
  - `center`；`radius` = 6；`bounds` = `[x0, y0, x1, y1]`（13×13）；
  - `arm_entrances`：四条对角走廊的外端，分别朝向 B0、B1、B2、B3；`approach_cells`：走廊外端再往外一格，接中央区道路；
  - `seal_gates`：4 个元婴禁制格；
  - `family_distances`：四家主城到首领双巢、4 个禁制格、内室各类物件的最短路程（忽略守军、禁制按可通行）；
  - 结构：正中心格是首领双巢，四条对角走廊在中心汇合，禁制格位于 `(0, ±2)`、`(±2, 0)`，紧挨两条走廊的内端，其余为墙。
- `town_distances[]`：每家主城到右邻中立区、左邻中立区、中央区的最短路程（到区内最近一格）。

## 7. 与 format 1（第一版）的差异

| 项目 | format 1 | format 2 |
|---|---|---|
| 默认尺寸 | 72×72（偶数，无中心格） | 97×97（奇数，`--size` 可改，≥ 61） |
| `generate()` 签名 | `generate(seed, lineages=None, ...)` | `generate(seed, size=None, lineages=None, ...)`，**流派改为关键字参数** |
| 首领巢 | 2 个 `boss_lair` 物件，各带 `lair`、`rotation` | 1 个双巢物件在正中心，`lairs[]`（每项 `name` + `rotation`）+ `lair_count` |
| 元婴禁制 | 2 个（石室入口） | 4 个（中枢 4 个内室入口） |
| `pockets` | 金丹 ×4 + 中央石室 ×4（含 kind=boss_lair） | 金丹 ×4 + 元婴内室 ×4；新增 `orbit_index` |
| 新增字段 | — | 顶层 `center`、`hub`；`params.size`、`params.config_sha1`；`zone_info[]` 的 `objects`、`passable_per_object`、`rock`、`rock_blob_max`、`rock_far_from_road`；`summary.by_type[]` 的 `objects`（`total` 对首领巢按巢数计） |
| 道路 | 只有主路 | 主路 + 支路，同为 `=` |
| 命令行输出目录 | `seed-<seed>/` | 默认尺寸不变；非默认尺寸为 `seed-<seed>-s<size>/` |

其余字段名、含义不变。

## 8. 第三轮补充（format 仍为 `xiuxian-mapgen/2`，只有新增字段和数值变化）

| 项目 | 变化 |
|---|---|
| 中央区第二波 `wave_round` | 36 → **37**（中立区第二波仍 36、第三波 50） |
| 中央区储物袋 | 原无守军，现为元婴档守军（`guard.tier` = `center_yuanying`，约 59） |
| 中立区第三波位置 | 改放在离两侧出生区近的一带，见第 3 节；金丹禁制密室里的 2 座宝库只会是第 1 或第 2 波（之前可能是第 3 波） |
| `summary.neutral_wave_distances` | 新增：`{"1" / "2" / "3": {count, to_nearest_town, to_zone_center}}`，中立区一次性物件按波次统计到两侧较近主城、到本区空城址（约在区中心）的平均路程 |
| `summary.wave3_near_limit` | 新增：第三波放置时的路程上限 |
| `checks[]` | 新增第 13 项「中央一次性物件守军不低于元婴档」；「各类物件到四家路程一致」同时按中立区各波整体比较 |

## 9. 第四轮补充（format 仍为 `xiuxian-mapgen/2`，只有新增字段）

| 项目 | 变化 |
|---|---|
| 放置顺序 | 中立区第 3 波改为最后放，不再挤占第 1 波的近处格位 |
| `summary.neutral_wave_distances[*]` | 新增 `share_within_20`、`share_within_25`：该波物件到两侧较近主城 ≤ 20 / ≤ 25 点的占比 |
| `summary.wave3_near_quantile` | 新增：第 3 波实际用的分位（0.25；放宽时为 0.30 或 0.35） |
| `summary.wave3_near_limit` | 含义改为「按地形固定算出的上限」，不再受放置时已占格的影响 |

## 10. 导出 VCMI 地图（第六轮，`mapgen/export_vmap.py`）

```sh
python3 -m mapgen.export_vmap --seed 20261120 [--size 97] [--factions castle,rampart,necropolis,tower] [--install]
python3 -m mapgen.export_vmap --map-json results/mapgen/seed-42/map.json
```

- 输出 `results/mapgen/seed-N/xiuxian-seedN.vmap`，同目录另有：
  - `.spec.json`：交给引擎工具的建图规格；
  - `.build.log`、`.check.log`：引擎日志；
  - `.export.json`：放置、回退、平移、守军、引擎读回结果。
- `--install` 额外复制到 `~/Library/Application Support/vcmi/Maps/XiuxianMapgen-seedN.vmap`，只写这一个文件名。
- 建图由 `mapgen/vcmi/vmap_tool.cpp` 完成。它链接 `build-sdl3` 已构建的 libvcmi，不改引擎；首次运行时自动编译到 `results/mapgen/.vmap_tool/`。
  - 地形视图和过渡边、道路图块、物件模板都交给引擎的编辑操作生成；
  - 地图头只依赖 `vcmi` 模组。开着 cultivation-map、cultivation-town 时显示水墨美术。
- 映射表在 `mapgen/config/vmap_mapping.json`：物件候选、五虫 × 境界兵种表、战力 → AI 价值换算、禁制守军、悬赏任务、平移半径。
- 没有已构建的 VCMI 时，导出会报错；`tests/test_mapgen_vmap.py` 的引擎部分会跳过。
- map.json 的格式不受导出器影响。
