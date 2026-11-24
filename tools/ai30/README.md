# 探路实验①：Nullkiller2 冒险地图 AI 跑 30 回合（2026-11-24 · Claude）

不改引擎。工具链接 `build-sdl3` 的 libvcmi，前提是 `build-sdl3` 已打开 `ENABLE_NULLKILLER2_AI` 并编译（`cmake -DENABLE_NULLKILLER2_AI=ON build-sdl3 && ninja -C build-sdl3`）。

| 文件 | 作用 |
|---|---|
| `ai30_tool.cpp` | `gen`：用引擎自带随机图生成器（CMapGenerator）按原版模板生成地上一层随机图存成 .vmap；`stats`：读存档，输出各家城镇、建筑、矿、英雄、资源；`list`：列出全部随机图模板 |
| `build.py` | 编译 `ai30_tool`（参数取自 `build-sdl3/build.ninja` 里 battle_sim 的编译、链接命令），产物在 `results/ai30/.tool/` |
| `run.py` | 用 `vcmiclient --testmap` 让地图上所有玩家都由 AI 控制，看日志跑到第 N+1 天就结束进程；`--spectate` 时打开旁观窗口（会尝试往控制台写 `save`，但在 macOS 上不生效，见下） |
| `analyze.py` | 从客户端日志统计每家每回合用时、建造指令（按城镇）、矿点归属（NK2 “走向 mine(x y z)” + 服务器 “visits mine (53)” 配对，取最后占领者）、出现过的英雄、末回合资源、ERROR 行 |

专用 HOME：`build/ai30-home`（不进 git）。只启用 `vcmi`、`core`（原版内容）；`Data`、`Mp3` 链接到 `~/Library/Application Support/vcmi`；`Maps/` 是真实目录，放生成的地图；`settings.json` 把冒险 AI 设成 Nullkiller2、日志降到 debug、冒险地图移动时间设 0。注意已有的 `build/sdl3-preview-home` 等预览 HOME 把冒险 AI 设成了 `EmptyAI`，试玩时要改成 `Nullkiller2`。

## 用法

```sh
cd /Users/jin/Projects/battle_hero3
python3 tools/ai30/build.py
# 生成地图（必须在 build-sdl3/bin 里运行，HOME 提供原版数据）
(cd build-sdl3/bin && HOME=$PWD/../../build/ai30-home ../../results/ai30/.tool/ai30_tool gen "vcmi:Ready or Not" 72 20261124 3 \
  "$PWD/../../build/ai30-home/Library/Application Support/vcmi/Maps/ai30-readyornot-72-s20261124.vmap" /tmp/gen.log)
# 无界面跑 30 天（服务器跑在客户端进程里，日志都在 VCMI_Client_log.txt）
python3 tools/ai30/run.py ai30-readyornot-72-s20261124 --days 30 --name headless
python3 tools/ai30/analyze.py results/2026-11-24-nk2/headless/VCMI_Client_log.txt
# 旁观模式（有窗口）跑
python3 tools/ai30/run.py ai30-readyornot-72-s20261124 --days 30 --spectate --name spectate
# 有存档时（例如手动开局后的自动存档）统计终局
(cd build-sdl3/bin && HOME=$PWD/../../build/ai30-home ../../results/ai30/.tool/ai30_tool stats "<存档路径>.vsgm1" /tmp/stats.log)
```

- 模板名要用标识符（如 `vcmi:Ready or Not`），`list` 的输出里有 `id`。
- 全 AI 对局拿不到存档：自动存档只在人类玩家回合开始时做；`--headless` 下控制台 `save` 要经玩家界面，用不了；`--spectate` 下控制台从 stdin 读命令靠 `std::cin.rdbuf()->in_avail()`，macOS（libc++）上恒为 0，管道写进去的命令读不到（2026-11-24 实测）。所以终局数据用 `analyze.py` 从日志推算；`ai30_tool stats` 留给手动开局的存档用（未实测）。
- 端口用 3141，避免和正在开的游戏（默认 3030）冲突。

## 2026-11-24 主会话补充

- `ai30_tool` 读环境变量 `AI30_MODS`（逗号分隔）额外启用模组，读带修仙模组的存档、或用 cultivation-core 的模板出图时要设，和开局时启用的模组一致，例如 `AI30_MODS="cultivation-core" ... ai30_tool gen "cultivation-core:修仙骨架 2-4 人" 72 20261124 3 OUT.vmap LOG`。
- `stats` 多输出：每名英雄的坐标、当前行动力、陆地满额行动力、所在地形和是否在路上（`heroList`）；所有矿点的坐标、产出资源、归属（`mineList`）；模组补丁后实际生效的各地形移动费用（`terrainMoveCost`）。探路实验②④就是用手动存档加 `stats` 核对的息壤余额和每步行动力消耗。
- `run.py` 读环境变量 `AI30_HOME`、`AI30_OUT` 换 HOME 和输出目录。启用 cultivation-core 的跑局：`AI30_HOME=$PWD/build/ai30-core-home AI30_OUT=$PWD/results/2026-11-24-core-ai python3 tools/ai30/run.py core-skeleton-72-s20261124 --days 30 --port 3151`。
