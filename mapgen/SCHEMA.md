# map.json 字段说明（format = `xiuxian-mapgen/3`）

> 第七轮起 format 为 `xiuxian-mapgen/3`，默认 `symmetry = fair`（公平但不对称）。第 0–10 节写于第一至六轮，
> 描述的是 rotational（旋转对称）做法下的字段；第 11 节起是 format 3 的新增与改动，两者冲突时以第 11 节为准。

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
| `rejected_attempts` | 之前失败的原因（fair 模式同一布局重放物件的记为 `尝试 N.k`） |
| `content_attempt` | 通过的那次是同一布局第几次放物件（0 = 第一次；fair 模式最多 `map.content_retries` 次重放，第八轮起） |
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

## 11. format 3（第七轮）：生成选项、自然地形、公平但不对称

### 11.1 调用与选项

```python
m = generate(42)                                        # 默认 fair
m = generate(42, options={"symmetry": "rotational"})    # 第一至六轮的旋转对称做法
```

- `generate(seed, size=None, lineages=None, config=None, config_path=None, options=None)`；`generate_batch` 同样多了 `options`。
- `options` 的键（未给出或为 `None` 取配置 `options` 段的默认值）：

| 键 | 取值 | 默认 | 说明 |
|---|---|---|---|
| `symmetry` | `fair` / `rotational` | `fair` | fair：整图独立生成，不复制四分之一；rotational：旧做法（只支持全陆地、单层） |
| `preset` | 配置 `presets` 里的名字 | 无 | 先套用预设，再被单独给出的键覆盖 |
| `water_ratio` | 0–0.6 | 0.15 | 水面（海、湖）占全图比例，见 11.6 |
| `continents` | 1 / 2 / 4 | 1 | 步行相连的大陆块数：1 = 四家同一块，2 = B0/B1 与 B2/B3 各一块，4 = 一家一块 |
| `islands` | 0–12 | 0 | 额外小岛数：每个中立区 `islands // 4` 个，余数放中央岛周围（中央区不是岛时舍去并记提示） |
| `center_island` | true / false | false | 中央区四周环海；`continents ≥ 2` 时强制为 true |
| `underground` | true / false | false | 生成地下层，见 11.7 |
| `caves` | 1–8 | 4 | 地下洞穴数 |
| `underground_share` | 0–0.6 | 0.25 | 每个中立区第二、三波一次性内容挪到地下的比例（按波次各自取整） |
| `underground_share_w1` | 0–0.6 | 0.10 | 第一波挪到地下的比例（第八轮起单列；配置里没有这个键时同 `underground_share`） |
| `underground_center` | 0–0.5 | 0 | 中央区一次性内容（中枢内室除外）挪到地下的比例，需洞穴 ≥ 5 个 |

- 未知键、非法取值抛 `ValueError`。实际生效的选项写在 `params.options`（含预设展开后的值）。
- 命令行：`--symmetry fair|rotational`、`--preset 大陆|内海|多岛|群岛|地下`、`--water-ratio`、`--continents`、`--islands`、`--center-island`、
  `--underground`、`--caves`、`--underground-share`、`--underground-share-w1`、`--underground-center`。`python3 -m mapgen` 与 `python3 -m mapgen.export_vmap`
  共用同一份参数定义和校验（`mapgen/cli_options.py`），见 11.9。给了 `--caves` 就自动开地下层（第九轮）。
  与“默认值 / 预设”不同的选项进输出目录名和导出文件名（第九轮起统一为 `-w30`、`-c2`、`-i6`、`-cv4` 这类后缀，见 11.9）；
  rotational 加 `-rot`，预设加 `-<预设名>`，如 `seed-42-rot/`。

### 11.2 新增、改动的字段

| 字段 | 说明 |
|---|---|
| `format` | `xiuxian-mapgen/3` |
| `params.options` | 生效的生成选项（见上） |
| `terrain` | 新增字符：`^` 山脉（fair 模式的分区边界，不可通行）、`~` 河道（分区边界，不可涉水、不能行船）、`%` 浅滩（河道上的关口，可通行，1 点）、`w` 水面（海、湖，第七轮阶段 B 起使用）。fair 模式不再出现 `#`（2 格山崖） |
| `ground` | 与 `terrain` 同形的地表层：`g` 草地、`d` 泥土、`l` 熔岩地、`s` 沙地、`n` 雪地、`m` 沼泽、`r` 荒地、`w` 水、`u` 地下、`k` 岩层。只决定外观和导出到 VCMI 的地形；mapgen 的移动费用仍只看 `terrain` |
| `legend.ground` | 地表字符 → `{name, ground}` |
| `rivers[]` | 每条河道：`between`（两侧分区）、`cells`（河道格与浅滩格坐标） |
| `connections[].kind` | `pass`（山口：山脉里挖出的通道）或 `ford`（浅滩：河道里可走的两格）；rotational 模式全为 `pass` |
| `zone_info[].element` / `ground` | 分区灵脉（出生区 = 开局灵脉，中立区从“不与两侧出生区相同”的五行里抽，中央区 null）与 `[平地类型, 困难地形类型]` |
| `fairness` | fair 模式的公平检查：`{tolerance, max_ratio, worst, rows[]}`，每行 `{name, values（B0–B3）, ratio, ok}`；rotational 为 null |
| `summary.wave3_near_limits` | 每个中立区各自的第三波近处上限（fair 模式各区不同）；`wave3_near_limit` 保留为四区最大值 |
| `movement.cost.ford` | 1 |
| `movement.boat` | 水上行军费用 `{board: 2, land: 2, sail: 1}`（阶段 B 起使用） |

### 11.3 地表与河道

- 地表按分区灵脉：木 = 草地 + 沼泽，火 = 熔岩地 + 沙地，水 = 草地 + 雪地，金 / 土 = 泥土 + 荒地，中央区 = 泥土或草地 + 荒地。
  前一种用于平地、主路、浅滩（以及乱石、山脉底下），后一种用于困难地形（`f` / `h`）。平地只用 VCMI 移动费用 100 的草地、泥土、熔岩；困难地形在 mapgen 里仍是 2 点。
- 分区交界 3 格内，平地按噪声渗入相邻分区的平地类型，过渡自然。
- **河道的取舍**：河道在 mapgen 里不可通行（不能涉水，也不能行船），只能走关口处的浅滩 `%`。理由：河道是分区边界，若可走就失去分隔作用；
  第十轮起：河道只设在碰得到海的分界上（如出生区与中立区之间），至少一端入海；分界碰不到海的两区（没有水时、中立区与中央区之间）只用山脉。
  地表层 `ground` 里河道、浅滩是陆地。导出到 VCMI 时河道格是陆地 + 河流贴图（`waterRiver`）+ 障碍物（不可走，船也开不进），
  浅滩是陆地 + 河流贴图、可走（11.8）。

### 11.4 fair 模式的生成与公平检查

生成顺序：高度场（分形噪声 + 域扭曲）→ 分区（加权 Voronoi，每区一张扭曲噪声扰动边界，种子按基准位置旋转后各自独立抖动，再按面积迭代调权重）
→ 灵脉 → 屏障（有关口的两区之间按 `river_share` 概率用河道，其余山脉；山脉按高度场加厚到 2–4 格）→ 中枢 → 主城 → 关口
（出生区–中立区的关口挑“离主城步数”接近四家共同目标的位置）→ 空城址 → 主路、支路 → 区内乱石与困难地形 → 金丹禁制密室、传送阵（其余三区按路程画像配 Z0）
→ 出生区面积拉平（大的从边缘补山）→ 路程微调 → 地表 → 布局级公平检查。

**物件落位**：每件内容的四份（或两份）守军、奖励相同，位置不同。先按原规则给第一家抽格，其余几家按“路程画像”挑最接近的格：
出生区比到本家主城的路程，中立区比到两侧主城的路程（B_k 看 Z_k 为顺时针侧、看 Z_k-1 为逆时针侧），中央区比到四家主城的路程（从本家起顺时针排）。
中立区放完后，同区内不同波次的一次性物件可互换位置（不换波次，阵图仍在第一波，换进第三波的格仍须满足近处上限），让各波中位路程四家接近。

**路程微调**（布局级，只抬高或把某家最短路上的困难地形改回平地）：在偏近一家的关口通道里把单格改成山地（+1 点），或把关口出口外第 r 圈整圈改成山地
（8 方向每步距离最多变 1，走出 r 格必经这一圈，所以经过此关口的路都 +1）；中枢路程还可以在“中立区 → 中央区”的关口和传送阵在中央区一侧的出口外加圈（影响共用该中立区的两家）。

**公平检查**（`fairness.rows`，每行四家，要求 最大值 ≤ 最小值 × `fairness.tolerance`（1.10），不过就换子种子重试）：

| 组 | 检查项 |
|---|---|
| 布局 | 主城 → 顺时针侧中立区最近格；主城 → 逆时针侧中立区最近格；主城 → 中央中枢（首领双巢）；出生区可通行面积（`birth_area_tolerance`） |
| 相邻中立区 | 主城 → 顺时针侧 / 逆时针侧中立区全部一次性物件的中位路程 |
| 出生区物件 | 出生区每类物件（主城除外）到本家主城的平均路程 |
| 中立区分波 | 第 1 / 2 / 3 波一次性物件到两侧主城的中位路程，按顺时针侧、逆时针侧分组 |

“每个中立区对两侧主城”按**侧**分组比较：B_k 看 Z_k 与 B_j 看 Z_j 比，B_k 看 Z_k-1 与 B_j 看 Z_j-1 比。这样每家都有一个“近侧”和一个“远侧”，四家之间公平；
rotational 模式下这两组天然完全相等。同一中立区对两侧主城的中位路程不要求接近（rotational 模式下也不相等）。

检查项（`checks`）在 fair 模式下：“地形与分区 90° 旋转对称”“出生区物件对称”“主城到相邻中立区/中央区路程一致”“各类物件到四家路程一致”四项
换成“出生区内容同类同量”“公平：布局”“公平：物件路程”三项；其余各项（数量预算、波次、阵图、连通、关口、中央守军等）两种模式相同。

### 11.5 与 format 2 的对照

| 项目 | format 2（第一至六轮） | format 3 fair（默认） | format 3 rotational |
|---|---|---|---|
| 地形生成 | 基本域生成后旋转复制 | 整图独立生成 | 同 format 2 |
| 分区边界 | 2 格山崖 `#` | 山脉 `^`（2–4 格）或河道 `~`（2 格） | `#` |
| 关口 | 山崖缺口 | 山口 `pass` / 浅滩 `ford` | `pass` |
| 地表 | 无（导出时草地 + 沼泽） | `ground` 层按灵脉 | `ground` 层按灵脉（不做交界渗入） |
| 四家公平 | 逐格、逐物件旋转一致 | 内容同类同量、位置不同，±10% 检查 | 同 format 2 |
| 物件总数、预算 30 项、分波 32/11/10、阵图第一波、中枢、中央守军 | — | 不变 | 不变 |
| 空城址灵脉 | 随机 | = 所在中立区地表灵脉 | = 所在中立区地表灵脉 |

### 11.6 水域、渡口、海路（阶段 B，仅 fair 模式）

**预设**（配置 `presets`）：

| 预设 | water_ratio | continents | islands | 中央岛 | 默认边长（第七轮 → 第八轮） | 地下 |
|---|---|---|---|---|---|---|
| 大陆 | 0.15 | 1 | 0 | 否 | 97 | — |
| 内海 | 0.25 | 1 | 4 | 是 | 105 → 99 | — |
| 多岛 | 0.35 | 2 | 8 | 是（强制） | 111 → 107 | — |
| 群岛 | 0.5 | 4 | 12 | 是（强制） | 127 → 121 | — |
| 地下 | 0.15 | 1 | 0 | 否 | 97 | 4 洞；第一波 0.10，第二、三波 0.25 |

- 没有指定 `size` 时，水面比例超过 `water.auto_size_base_ratio`（0.15）的地图自动放大为
  `size × √(land_area_factor × (1 − 0.15) / (1 − ratio))`（取奇数，不小于 `size`），陆地面积 ≈ `water.land_area_factor`（0.9）× 97×97、0.15 水面时的陆地面积。
  第七轮系数是 1（陆地面积不变）；第八轮按拿取节奏重测（群岛 127 格时第一波 R20 拿取率只勉强达标）改成 0.9，放大更保守；
  水面达到 0.15 时区内乱石减半（水面顶替了一部分不可通行格）。总数、预算一项不变。
- 水面怎么铺：出生区离地图边缘 `birth_coast` 格以外（按噪声起伏）必为陆地，地图四角必为海（保证每个出生区靠海）；
  中立区紧挨出生区 `neutral_shore` 格以内必为陆地（出生区与相邻中立区陆路相接）；中枢周围必为陆地；
  `continents = 2` 时 Z1、Z3，`= 4` 时四个中立区沿“到两侧出生区距离相等”的线开海峡；中央岛时中央区外缘与相邻中立区边缘环海；
  第十轮起地图外圈 `water.outer_ring`（3）格必为海；其余水面从已有的海往里按“低处、靠边、噪声”的势逐格长出来，
  太小的陆块沉掉、出生区只留一块陆地，最后不连强制海（外圈、海峡、中央环海）的水面（死水）填成陆地。见 11.10。
- **小岛**：每个中立区 `islands // 4` 个，离原有陆地至少隔 1 格水，只放在会有渡口的海里；岸边除一处登岸滩外都是礁岸，登岸滩站一支海路守军。
- **海峡小岛**：被海峡切开的中立区在海峡里“坐船到两侧主城路程最接近”处堆一个 3–7 格的小岛，本区的传送阵放在岛上（两侧都要坐船去）。
- **岸线**：出生区岸边除港口（渡口周围两圈，5×5）外都是礁岸 `x`，船只能在港口靠岸；中央岛岸边除登岸滩外是礁岸；中立区岸边不设礁岸。
  登岸滩约 3 格宽（滩头加两侧各一格）。关口离海至少 `gate_clearance` 格；海峡小岛上只有传送阵。
  这几条都是为了导出到 VCMI 后不走样：引擎的地形校正会把贴着海的一两格宽陆地改成水。
  渡口、登岸滩到本块陆地腹地的通道保留（出生区例外：第十轮起出生区港口外的岸边一律礁岸，路、通道也不例外，别家的船只能在港口上岸）。
  河道入海，河口不再改成山（第十轮）。

**水上行军**（`movement.boat`，《大地图行动与远征规则》第三节）：站在渡口格上可登船进相邻水格（2 点），水格之间每格 1 点，
从水格上岸到任何可走的陆地格 2 点（不看该格地形费用）；与陆地共用行动力。船上岸后留在岸边，任何人可再用（路程计算不考虑回程）。
导出到 VCMI 时按引擎原生规则：登船、上岸耗尽当回合剩余移动力，陆地与水上移动力分开计算——与 mapgen 的点数不同。

**渡口**（物件类型 `ferry`，类 `水路`，不计入预算）：

| `ferry_kind` | 数量 | 位置 |
|---|---|---|
| `birth` | 每个出生区 1 个 | 本区港口；B0 离主城 `ferry_steps` 步内随机，其余三家配步数，公平检查“主城→本家渡口” ±10% |
| `sea_gate` | 中央岛时每个中立区 1 个 | 中央岛海路关口的中立区一端（见下） |
| `half` | 被海峡切开的中立区各 1 个 | 与 B_k+1 相连的那一半，画像配本区 `sea_gate` 渡口 |
| `neutral` | 中央区不是岛时每个中立区 1 个（有中立区没有可放渡口的海岸就换子种子） | 按到两侧主城的步数画像配对 |

**海路关口**：中央区是岛时，“中立区–中央区”关口（`connections[].kind = "sea"`）由中立区的渡口 f 与中央岛上的登岸滩 b 组成，
`gate = [f, b]`，`passage = [b]`；原关口守军站在登岸滩 b 上，守军只用鳞、介两类妖兽（`water.sea_species`），档位不变（中央元婴档）。
四条航线按画像配对：(B_k 到 f 的步数, B_k+1 到 f 的步数, f 登船经水路上岸再走到中枢的步数)。

**海路守军**（物件类型 `sea_guard`，不计入预算）：小岛登岸滩上一支，鳞、介两类，档位按小岛所属分区（`water.sea_guard`：中立区 `neutral_light`、中央 `center_yuanying`）。

**map.json 新增**：

| 字段 | 说明 |
|---|---|
| `water` | 无水时为 null。`ratio`（实际水面比例）、`islands[]`（`zone`、`cells` 格数、`center`、`beach`）、`split_zones`（被海峡切开的中立区）、`ferries[]`（`id`、`zone`、`x`、`y`、`kind`）、`sea_guards[]`（`id`、`zone`、`x`、`y`、`power`、`tier`）、`sea_gate_guards`（站在登岸滩上的关口守军 id） |
| `terrain` 里的 `w` | 水面（海、湖），步行不可通行 |
| `objects[].ferry_kind` | 渡口种类（见上表） |
| `fairness.rows` | 有出生区渡口时多一行“主城→本家渡口”；第十轮起再多三行海上进攻（11.10） |

**检查**（`checks` 新增“水路规则”）：每个出生区有渡口；出生区物件不坐船都能到，要坐船才能到的一次性内容只在中立区、中央区；
只靠步行相连的大陆块数等于 `continents`；四家都能到中枢。“主城可达全部物件”按可坐船计算。第十轮新增检查“水域连通”，见 11.10。

### 11.7 地下层（阶段 C，仅 fair 模式）

预设 `地下` = 大陆（水面 0.15）+ `underground: true, caves: 4, underground_share: 0.25, underground_share_w1: 0.10`。

- 地下层与地表同大，默认全是岩层（`terrain` 为 `x`，`ground` 为 `k`，VCMI 的 rock 地形，本身不可通行，不铺障碍物）；
  洞穴里可走的格 `terrain` 为 `.`、`ground` 为 `u`（VCMI subterranean），洞里有一成左右的石柱 `x`。
- **洞穴**：每个中立区 `caves // 4` 个（少于 4 个时相邻中立区合用：1 个 = 四区合用，2 个 = Z0+Z1、Z2+Z3，3 个 = Z0、Z1、Z2+Z3）；
  `underground_center > 0` 且洞穴 ≥ 5 个时另给中央区一个；凑不成四区一致的余数不放并写进 `warnings`。
  洞穴挖在所属分区的地表范围底下（同一分区多个洞时再按远近分开），离范围边缘至少 `underground.wall` 格，所以不同洞之间至少隔 2×wall 格岩壁；
  合用的洞在几个所属分区之间挖通。地下格的分区（`underground.zones`）= 所属分区，岩层沿用正上方地表的分区。
- **地下通道**（物件类型 `underground_gate`，类 `地下`，不计入预算，`gate_end` = `surface` / `underground`，`tunnel_to` = `[x, y, 层]`）：
  每个洞（合用的洞每个所属分区一处）一对。地表一端在所属分区里、离分区边缘（山脉、河道、水面）不超过 `entrance_edge` 格的空地上，
  地下一端是洞里离正下方最近的格。四个中立区的入口按“到两侧主城的路程画像”配对；公平检查多一行“主城→最近地下入口”。
  路程计算里地下通道与传送阵一样 0 点瞬移（`movement` 的规则不变）。
- **挪到地下的内容**：中立区按波次各挑 `round(该波比例 × 该波一次性件数)` 个模板（四区同一批，禁制密室里的、等距格上的不挪），
  第一波比例 `underground_share_w1`（默认 0.10），第二、三波 `underground_share`（默认 0.25）。第一波单列是第八轮的调整：
  拿取节奏重测里第一波放在地下的内容 R20 只拿到 50–60%，“地下”预设一弱对局的第一波 R20 拿取率 71.95%，差一点不到 72%；
  地下位置按画像配对；第三波另算近处上限 `underground.wave3_limits`（本区地下可放格到两侧较近主城路程的 `max_quantile` 分位）。
  守军档位跟原分区，阵图仍在第一波（可以在地下）。总数、预算、分波 32/11/10 都不变
  （第七轮全按 0.25 时每区 53 件里 13 件在地下，按波 8/3/2；第八轮默认 3/3/2，共 8 件）。
- `objects[].level`：地下物件为 1（地表物件没有这个字段）；坐标 `x`、`y` 为本层坐标。
- 换位再平衡（11.4）只在同一层里换，地表、地下各波数量不变。

**map.json 新增** `underground`（无地下层时为 null）：

| 字段 | 说明 |
|---|---|
| `terrain` / `ground` / `zones` | 地下层，与地表同形 |
| `caves[]` | `index`、`owners`（所属分区）、`cells`（洞穴范围格数）、`open`（可走格数） |
| `passages[]` | `zone`、`cave`、`surface`（地表一端）、`underground`（地下一端） |
| `wave_share` | 各波比例 `{"1": 0.1, "2": 0.25, "3": 0.25}` |
| `moved` | 挪到地下的模板数：`neutral_wave1/2/3`（每区）、`center` |
| `wave3_limits` | 地下第三波近处上限（每个中立区） |

**检查**（`checks` 新增“地下规则”）：四个中立区挪到地下的一次性内容逐波相同，并等于按各波比例算出的数（`moved`）；
不同洞穴之间没有相邻的可走格；每个洞都有地下通道；阵图都在第一波。“主城可达全部物件”经地下通道计算；“分区只经关口相通”只查地表。

### 11.8 导出 VCMI（阶段 D，`mapgen/export_vmap.py`）

（参数、一步导出、文件名与地图名见 11.9。）

```
python3 -m mapgen.export_vmap --seed 1 --preset 群岛 --install     # → ~/Library/Application Support/vcmi/Maps/XiuxianMapgen-seed1-群岛.vmap
python3 -m mapgen.export_vmap --map-json results/mapgen/round7/phaseC/seed-1-地下/map.json --out x.vmap
```

- 文件名带预设名和与默认不同的参数（11.9）：`results/mapgen/seed-N[-s边长]-<后缀>/xiuxian-seedN-<后缀>.vmap`，
  `--install` 装成 `XiuxianMapgen-seedN-<后缀>.vmap`；不带参数时与以前相同（`XiuxianMapgen-seedN.vmap`、`XiuxianMapgen-seedN-群岛.vmap`）。
- **地形**：按 `ground` 写 VCMI 地形（草地、泥土、熔岩、沙、雪、沼泽、荒地、水），山脉 `^`、乱石 `x` 铺障碍物，山道 `:` 画路；
  第十轮起河道 `~` 是陆地 + `waterRiver` 河流贴图 + 障碍物（`obstacle_chars` 含 `~`；地图编辑器的障碍物填充，盖不住的格改成岩石兜底），
  只留浅滩 `%`（陆地 + 河流贴图）可过；河道是陆地，不会被地形校正改成水去连海，船开不进河。旧 map.json 里河道地表是水的，导出时按相邻陆地改成陆地。
  （第九轮及以前河道导出成水面、浅滩周围加宽一圈；现已不需要。）
- **地下层**：有 `underground` 时地图为两层，地下层按 `underground.ground` 写（`u` → subterra，`k` → rock，rock 本身不可通行）；
  地下物件放在第 2 层。地下通道两端是原版 `subterraneanGate`；引擎开局时按“地表通道配最近的地下通道”自动配对，
  mapgen 生成时按同样规则核对（配错就换子种子），导出后 `gate_pair_mismatch` 再核对一次（应为空）。
- **渡口**：原版船坞 `shipyard/object`，按引擎 `CGShipyard::getOutOffsets` 的顺序取第一个空水面作为出船格，船坞放下后在出船格上放一条船（`boat/boatCastle`）。
  放置时要求出船格存在，放不下就在 shift 半径内平移。
- **海路守军**：小岛登岸滩上的野怪；中央岛海路关口的守军也导出成野怪（关隘要求两侧都能进，滩头一侧是水），允许平移 2 格
  （登岸滩常被 VCMI 的地形校正改成水）。
- **兜底**（都计入导出报告）：
  - 船坞只能从下方进入，朝南的海岸（海在下方）放不下时，渡口只在旁边水面停一条船（`ferry_boat_only`，不能再买船）；
  - 关口一侧被 VCMI 地形校正改成水、驻军两侧进不去时，关口守军改成同战力的野怪站在关口上（`gate_guard_as_monster`）。
- 放置顺序：主城 → 渡口 → 地下通道 → 海路守军 → 关口守军 → 其他（渡口要海岸，先占）。
- 平移：放不下时访问格在 `shift` 半径内平移，再不行放宽 `retry_extra` 格（第八轮从 3 改 5：带水预设边长缩小后窄陆地上物件更密，
  原版物件占 2–4 格宽；seed 1–4 × 4 预设的抽样里放不下物件的图从 4 张降到 1 张）。
- 生成侧为导出让路（第八轮）：地下入口离禁制密室（含墙）至少 4 格（窄条上的入口会被平移进密室，堵住禁制守军）；
  等距物件不放在小岛上，并优先挑 2 格以内没有别的物件的格。
- 放置规则：陆地物件的访问格、英雄站的格必须是陆地；物件的墙格可以压在水上。船坞要有“既能访问船坞又紧挨出船格”的陆地
  （放不下再退到“出船格旁有走得到的陆地”）。各家主城都是连通检查的起点（多块大陆时彼此走不到）。
  地下通道两端平移不超过 1 格；地下入口隧道尽头挖 3×3 小洞厅（原版地下入口占 2–3 格宽）。
- **读回检查**（`vmap_tool check`）：从每家主城出发，步行 + 坐船（船所在格、船坞出船格可登船；水上随意走；上岸到可走陆地）
  + 地下通道（按引擎配对规则）计算能到达的物件，无视守军。`check.gatePairs` 为配对结果。
- **与 mapgen 规则的差别**：VCMI 原生船规则下登船、上岸耗尽当回合剩余移动力，陆地与水上移动力分开；mapgen 按登船 2 点、水上 1 点、上岸 2 点、共用行动力计算。
  困难地形按灵脉导出成不同地表，原版移动费用不同（荒地 125、沙/雪 150、沼泽 175），mapgen 一律按 2 点。道路在原版里会降低移动费用，mapgen 按平地 1 点。
- **已知差异：困难地形费用（2026-11-26 用户决定先接受）**：设定和 mapgen 仍以困难地形 = 2 点为准，导出时继续按灵脉写不同地表，
  不改模组、不改引擎。各灵脉的困难地形在 VCMI 里实际费用不同（荒地 125、沙/雪 150、沼泽 175，平地 100），
  加上上面的船规则差别，**mapgen 的公平检查（≤ 10%）在 VCMI 里只是近似**：困难地形多、且灵脉不同的两家，游戏里的实际路程可能差得更多。
  - 2026-12-01 补：以上是原版费用。开着 cultivation-core 时它的 `config/terrains.json`（源文件 `tools/core_gen/static/`）把平地（草地、泥土、熔岩、地下）
    定为 100，沼泽、荒地、雪、沙都定为 200（沙地是 12-01 从 100 改过来的，火灵脉的困难地形导出成沙地），和 mapgen 的“困难 = 2 点”一致；剩下的差别只有船规则。

### 11.9 命令行参数与一步导出（第九轮）

两个命令共用同一份生成参数（`mapgen/cli_options.py`：定义、数值解析；取值范围和组合由 `generator.resolve_options` 统一校验），
单独给出的参数覆盖 `--preset`。不带这些参数时与第八轮完全相同（fair、水面 0.15、1 块大陆、0 个小岛、不开地下；
开地下时 4 个洞、第一波 0.10、第二三波 0.25；不给 `--size` 时按水面比例自动定边长）。

```
# 一步到位：生成 + 写 map.json / preview.html + 导出 .vmap + 引擎读回 + 装进游戏
python3 -m mapgen --seed 7 --water-ratio 0.3 --continents 2 --islands 6 --caves 4 --install
# 只导出（不写 map.json、preview.html），参数相同
python3 -m mapgen.export_vmap --seed 7 --water-ratio 0.3 --continents 2 --islands 6 --caves 4 --install
```

| 参数 | 取值 | 默认 | 说明 |
|---|---|---|---|
| `--water-ratio R` | 0–0.6 | 0.15 | 水面比例；不给 `--size` 时边长按它自动定（11.6） |
| `--continents N` | 1 / 2 / 4 | 1 | ≥ 2 时中央区自动为岛；需要水面 |
| `--islands N` | 0–12 | 0 | 每个中立区 N // 4 个，余数放在中央岛周围；需要水面 |
| `--center-island` | 开关 | 关 | 中央区四周环海；需要水面 |
| `--caves N` | 1–8 | 4 | 给了就自动开地下层（不用再写 `--underground`） |
| `--underground` | 开关 | 关 | 开地下层（4 个洞） |
| `--underground-share R` / `--underground-share-w1 R` / `--underground-center R` | 0–0.6 / 0–0.6 / 0–0.5 | 0.25 / 0.10 / 0 | 见 11.7 |

- `python3 -m mapgen` 新增 `--export`（生成后导出 .vmap，写在 map.json 旁边并用引擎读回检查）、`--install`（导出并装进游戏，隐含 `--export`）、
  `--no-check`（不读回）。导出直接用刚写出的 map.json，不重新生成；`--seeds` 批量时每个 seed 各导出一张。
- `export_vmap --map-json` 读取已有地图时不能再给生成参数（参数以 map.json 为准）。
- **文件名后缀**（`cli_options.option_tag`，ASCII，预设名除外）：`-<预设名>`、`-rot`，再加与“默认值 / 所选预设”不同的项：
  `w30`（水面 30%）、`c2`（大陆数）、`i6`（小岛数）、`ci` / `noci`（中央岛，只在 1 块大陆时写）、`cv4`（开了地下层，4 个洞）/ `noug`（预设“地下”关掉地下层）、
  `us30`（第二三波地下比例 %）、`us1_20`（第一波 %）、`uc10`（中央区地下 %）。不同参数的图不会互相覆盖；参数与默认相同时没有后缀，与以前同名。
  例：`XiuxianMapgen-seed7-w30-c2-i6-cv4.vmap`、`XiuxianMapgen-seed1-群岛-i8.vmap`。
- **游戏里的地图名**（`cli_options.option_title`）：`修仙宗门争霸 · seed 7 · [预设 ·] 水30% · 2陆 · 6岛 [· 中央岛] [· 4洞] [· 地下 10/25%]`；
  rotational 为 `修仙宗门争霸 · seed 5 · 旋转对称`。第九轮之前是 `修仙宗门争霸 · mapgen seed N`（只有地图名变了，地形、物件与以前逐字节相同）。
- **报错**（中文，写明参数名和合法范围）：如 `--continents（大陆数）只能是 1、2、4…，收到 3`；
  `--symmetry rotational（旋转对称）只支持全陆地、单层，不能和 --water-ratio 0.3 一起用…`；
  `--islands 4 需要水面：--water-ratio 为 0 时没有海…`；`--water-ratio 应为数字，收到 'abc'`。
  生成失败（40 次布局都没通过）时第一行写明所用参数、最常见的三种失败原因和次数，建议换 seed 或调整哪些参数。
- **导出连通检查加严**：渡口之后放的物件，除了“从所有主城一起出发走得到”，还要求每座主城单独出发（主城格周围 8 格为起点）时，
  放之前走得到的本出生区访问格放之后仍走得到、本出生区的新物件也走得到。以前某家主城出口被平移过来的物件堵死时查不出来
  （第九轮 seed 7、水 30%、2 块大陆：green 只到得了 2/676）。引擎读回里有玩家走不到全部物件时，导出退出码为 2。
- 余数小岛（小岛数不是 4 的倍数）放在中央区周围：它们的登岸滩、岸边不再被当成中央岛的岸（第九轮之前这类组合必定生成失败）。

### 11.10 水域连通、海上进攻、河道入海（第十轮）

**全图一片海**
- 地图外圈 `water.outer_ring`（3）格必为海（外海）。四家出生区的海、各中立区的海岸都连在外海上；
  被海峡切开的中立区（`continents` 2 / 4）的海峡、中央岛的环海经海峡接到外海。
- 其余水面从已有的海往里逐格长（每次挑挨着海、势最高的一格），不会长出湖。
  平滑、补陆桥后还连不上强制海（外圈、海峡、中央环海）的水面是死水，填成陆地（地表按所在分区）。水面比例仍按 `water_ratio`：外圈的海也计入。
- **内海特例**（`continents` 1 + 中央岛）：中央环海要接外海，就得在某个中立区里开一条水道，把这个中立区切成两半
  （一半到另一半只能绕整圈），破坏“中立区陆地只有一块”。所以中央海单独一片，由 Z0–Z3 四个海路渡口连着（满足“至少 2 个不同分区的渡口”），
  四家出生区、中立区的渡口都在外海上。
- **死水**：每片水域都要连着至少 2 个不同分区的渡口。按上面的铺法只会剩外海（和内海预设的中央海）。

**海上进攻**
- 任何一家的船都能在别家出生区的港口上岸。出生区岸边只有港口（渡口周围 5×5）能靠岸：港口外的岸边一律礁岸，路、通道也不例外。
  中立区岸边随处可靠，小岛、中央岛只在登岸滩上岸。
- 新增三行布局级公平，容差单独用 `fairness.sea_tolerance` = **1.20**（`max ≤ min × 1.20`；其余所有公平行仍按 `tolerance` = 1.10，所有预设统一）。
  都从本家港口坐船（登船 2、每格 1、在目标港口上岸 2），加上主城走到本家港口的路程：
  - 主城→顺时针相邻家港口（坐船）、主城→逆时针相邻家港口（坐船）、主城→最近别家港口（坐船）；
  - 加上原有的“主城→本家渡口”，港口离本家主城的路程四家也接近。
- 出生区港口的位置一并配对：每家取步行路程离共同目标不超过 `water.port_window`（4）的岸边格，按相对主城的方位均匀抽
  `water.port_candidates`（14）个，四家组合穷举：先满足“主城→本家渡口 ≤ 1.10、海上三行 ≤ 1.20”，满足的组合里再挑四行最大比值最小的一组
  （多数图实际比 1.20 均衡得多）；同样均衡时离关口远的优先。
- 为什么是 1.20：港口之间坐船约 90–150 点，±10% 只容 10 格左右，各家海岸线和航道长短本来不同，穷举港口组合后群岛仍常超过 1.10
  （第十轮 1.10 时群岛 40 个种子里 1 个生成失败，多岛、群岛重试约为第八轮的 1.5 倍），第十轮补充统一放宽到 1.20。
- `fairness` 段：`rows[].tolerance` 写明每行的容差，海上三行另有 `rows[].kind = "sea"`；`max_ratio` / `worst` 只统计非海上的行；
  海上三行另给 `sea_tolerance`（1.20）、`sea_max_ratio`、`sea_worst`。预览页公平检查表每行显示自己的容差。

**河道入海**：见 11.3。新检查要求每条河道至少一端挨着海，且不挨着死水。

**检查“水域连通”**：外海是一片；没有渡口少于 2 个（来自不同分区）的水域；每条河道至少一端入海、不接湖；
每个渡口坐船到得了同片水域的其他渡口。

**map.json `water` 新增**

| 字段 | 说明 |
|---|---|
| `seas[]` | 每片水域：`id`、`cells`（格数）、`outer`（是否碰到地图边，即外海）、`ferries`（渡口 id）、`zones`（渡口所在分区） |
| `ferries[].sea` | 渡口所在水域的 `id` |
| `ferries[].boat_exit` | 渡口的船出口格：渡口格 8 邻的水格，按 下、左下、右下、左、右、左上、右上、上 的顺序取第一个（mapgen 口径；VCMI 里船坞的出船格按引擎规则另算，见导出报告的 `boats`） |
| `ferries[].board_cells` | 渡口格 8 邻的全部水格（都可登船） |
| `landing` | 可登陆的岸格（挨着海、可走的陆地格），按分区：`{"B0": {"port": "B0-ferry-01", "cells": [[x, y], ...]}, "Z0": {"port": null, ...}, ...}`。出生区的就是本家港口的岸格（属于 `port` 那个港口），中立区是整条可走的海岸，中央岛、小岛是登岸滩 |

**导出核对**（`export_vmap` 的 `sea_check`，用引擎读回）：
- 读回时按船能走的水面（可行船、没被物件挡住）8 邻划片（`check.seaSizes`、`check.boatSeas`），
  mapgen 同一片水域里的渡口，导出后船（船坞出船格、只停船的船）也要在引擎的同一片水域里（地形校正没把海峡改断）；
- 河道格读回后都不可走（`river_open` 应为空）；被地形校正改成水的河道格单独计数（`river_water`，多在河口，船能开进一两格，过不了河）；
  浅滩格可走（`ford_closed` 应为空，守军站的格算可走）；
- 每家港口至少有一格可走的岸边挨着这片水域（`port_landing`），任何一家的船都能在别家港口上岸。
- 有不符时导出退出码为 2。


### 小岛内容（2026-12-04 · Codex）

额外小岛（不含海峡传送阵 islet）由 `water.island_content` 配置：`main` 抽取一件主建筑，`small` 配合 `small_count` 抽取小物件，`spacing` 控制锚点距离；`adventures` 指定奇遇编号权重。`neutral.grade` / `center.grade` 分别控制宝库与宝物点的品级权重，中央档默认必出宝器，`seated_realm` 将中央洞府英雄提升至金丹，`adventure_guard` 为中央奇遇指定元婴守军。四个中立区按第 n 个岛共用模板级掷骰。岛上物件带 `island: true`，不计预算、不分波，不纳入大陆物件的路程公平统计；仍检查重叠、可通行与主城可达。水域摘要每岛 `content` 列出物件 ID，预算表 `summary.by_type` 排除岛奖励，`summary.island_content` 单列其数量。

岛内清为平地并保留登岸滩到腹地通路，不增大小岛半径；小岛岸线保留陆地以容纳 VCMI 建筑和访问格。等距物件仍不落小岛。rotational 既有规则仅支持全陆地单层，水域参数组合仍返回明确参数错误。
