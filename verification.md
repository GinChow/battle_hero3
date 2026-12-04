# 验证记录

## 2026-12-01 · Claude · 第 2 周试玩前收拾

按第 2 周派活（`/Users/jin/Projects/h3_pm/dispatch/2026-12-01-第2周/引擎.md`），D11：本周唯一目标是用户亲自打完一局。

### 仓库收口

- mapgen：本地分支 `mapgen-v1`（f3942a1，第 6–9 轮，从 main 分出，未推送）与工作区核对：工作区 = mapgen-v1 全部代码 + 第 10 轮（11 个文件约 +400 行）+ verification 里第 7–10 轮的记录。用户选“分两个提交”：`e512129` 按文件检出 mapgen-v1 的内容（与 f3942a1 逐字节相同，不 merge），`418ea99` 是第 10 轮和验证记录。mapgen-v1 本地分支保留。`python3 -m unittest tests.test_mapgen` 36 项通过（116 秒）。
- 子模块指针 4a49fbcb5 → 138406693（`33dd8a2`，11 个引擎提交，engine 工作区干净、与远端一致）。

### 手写文件进 git、沙地行动力

- gen.py 不生成的 10 个文件挪进 `tools/core_gen/static/`（目录结构与模组相同，用户选“全部挪”）：`config/terrains.json`、`objects.json`、`resources.json`、`rmg/skeleton.json`、`translations/` 下 artifacts / creatures / maps / resources 四份译名、`NAMING.md`，以及 `towns-chinese.json` 的底稿（其他城镇建筑译名 600 条，去掉了 gen.py 会重写的 74 条城堡建筑键）。gen.py 新增 `copy_static()`，在 `update_translations` 之前拷进模组。
- 逐字节核对：改动前给 `mods/cultivation-core` 拍快照（771 个文件）。① 挪完重跑 gen.py，`diff -rq` 全部相同；② 删掉模组里这 10 个文件再跑，仍全部相同（新机器能从 git 复原）；③ 沙地 100 → 200 后再跑，只有 `terrains.json` 不同：注释两行、`core:sand` 一行。设定数值表 11-24 以后没改过。
- 译名测试 `tests/test_cultivation_core_translations.py`（Codex 11-27，原先未跟踪）：改动前 19 项里 18 项报错，都是测试落后于 11-30 的宗门数据。用户选“改到跟上现状再提交”：城堡按 sect/faction.json 补丁合并后核对（弟子院招凡人，去掉的建筑不要译名，gen.py 禁用的铁匠铺、special2、special3 不要求文案），原来核对 castle-building-text.json 的那项改成“faction.json 与 towns-chinese.json 的宗门建筑名称、说明一致”，资源 8 → 9 种并核对陨铁，内部用语正则放行“英雄候选”。改后 19 项全部通过。
- 沙地改 200 的原因：mapgen 火灵脉的平地是熔岩、困难地形是沙地，沙地 100 时火区困难地形实际是平地。现在开 cultivation-core 时沼泽、荒地、雪、沙都是 200，和 mapgen 的“困难 = 2 点”一致；`mapgen/SCHEMA.md` 11.8 补了一句。

### 正式试玩环境

- **资源栏**：cultivation-ui 的 `adventureMap.json` 由 `h3_art_design/map-ui-2026-11-18/tools/build_ui.py` 整体生成（今天 15:06 的那次导出写的全部文件）。在源头改：`RESOURCES` 加息壤（`resource-xirang-2026-11-24` 的 3 倍小图标）、陨铁（cultivation-core 的占位图），`RESBARS` 每格宽按 9 种重排（XL 130 写名字；W 90、N 68 只有图标和数字）。核对：先用原脚本导到临时目录，和现有模组比，JSON 全同，1329 张 PNG 只有笔触 / 拼图噪声级差别（脚本本身不是逐字节确定的，拼了对比图看不出区别）；改后再导，和改前导出相比只多了 `resBarXL/W/N.png`（三种倍率）和 `adventureMap.json`。装进 `engine/Mods/cultivation-ui`（旧版备份在会话临时目录）。美术目录 README 加了“资源栏”一节，写明以后由美术会话改 `build_ui.py` 再重导，不手改布局；外层 README 同步。
- **playtest.sh**：`PLAYTEST_MODS` = vcmi、core、中文翻译、cultivation-town、cultivation-audio、cultivation-map、cultivation-ui、cultivation-battle、cultivation-core（用户确认开 cultivation-battle；不开旧四宗 cultivation、hero-sprite-test、roe-demo）。每次启动都把 default 预设的模组列表写回（第 1 周建的 `build/playtest-home` 已被校正，日志里 9 个模组 `Parsing mod: OK`），缺模组目录时报错退出；去掉已删除子模组 lab-fork-upgrade 的旧设置。冒险 AI 默认就是 Nullkiller2（设置 schema 默认值，已有目录的 settings.json 没写 ai 段也一样）。随机图上次设置仍是“修仙骨架 2-4 人”72×72 单层 3 家。
- **开局英雄**：模板出生区只出宗门（城堡）；16 个城堡英雄里骑士 8 个（欧灵、威尔斯凯、艾得力克、斯尔维亚、罗德-哈特、索萨、克里斯丁、塔里斯）带 20 名剑修炼气，牧师 8 个（瑞恩、阿德拉、库斯伯特、艾德里得、因海姆、塞亚、罗尼斯、凯特琳）带 20 名体修炼气（`sect/heroes.json`）。阵营、职业、英雄名仍是原版中文名（英雄系统第 3 周）。开局界面没有实际点开看过。
- **自测**：`ai30_tool gen "cultivation-core:修仙骨架 2-4 人" 72 20261201 3` 出图 `playtest-selftest-72-s20261201.vmap`，用 `tools/playtest.sh --testmap … --spectate --spectate-skip-battle …` 让 3 家 Nullkiller2 跑到第 11 天开始（约 5 分钟），不崩；ERROR 只有 1276 条 `FIXME: battleGetFightingHero access check`（引擎原有提示，11-30 的 42 天跑局里有 5028 条）。`verify_run.py`：研究立项 3 次，不符 0 处（10 天内还没有培养阶段）。日志、截图在 `results/2026-12-01-playtest/`：`02-resource-bar-9.png` 资源栏 9 种（灵石 17000、灵木 150、灵矿 200、五种稀有与息壤各 80、陨铁 0），游戏窗口逻辑宽在 999–1365，用的是 W 档。客户端收 SIGTERM 不退出，用 kill -9 关掉了本次启动的那一个进程。
- **没验证 / 要试玩时看的**：旁观模式下资源栏数字和日期一直停在第 1 天、右栏一直是“察看世界”图例，不确定是旁观界面本身如此还是 cultivation-ui 的问题，正常开局要看；日期显示成“月: 1, 周: 1, 日: 1”；王国总览底栏烘焙的仍是 7 种资源（记进 BACKLOG-美术）。

### 野外妖兽替换随机图野怪（用户 17:4x 追加）

用户：“把测试地图中的野外生物换成目前已经制作好 sprite 的那批妖兽”；用户选“随机图只出妖兽”（不是做一张固定图）。

- **做法**：没有改原版兵种。原因：美术 11-29 让妖兽顶替的是豺狼人、穴居人等，而 Codex 11-27 已把这 11 个妖兽名挂在长相相近的另一批原版兵种上（地狱犬=铁脊苍狼、凤凰=毕方……），给宿主改名要连带改十几个升级形态、九个城镇的巢穴说明和地图事件文本。改为在 cultivation-core 新增 11 个兵种（gen.py `BEASTS`，`config/beasts/creatures.json`），归新阵营“妖兽”（`config/beasts/faction.json`，不建城），模板四个区 `allowedMonsters: ["beast"]`。数值照抄宿主兵种（CRTRAITS.TXT：如铁脊苍狼 = 豺狼人 生命 6、攻 3、防 5、伤害 2–3、AI 价值 56），能力、音效从引擎 JSON 拷，`upgrades` 置空。守军强度区间：模板守军约 2000～2 万，这 11 只覆盖 1540～76500，不会落到引擎的“青龙兜底”。
- **图**：给美术目录的 `beasts-2026-11-29/tools/export_beasts.py` 加 `--core`，导到 `Sprites*/cultivation-core/units/beast/`，大地图动画是每只自己的 `<键>-map.json`（兵种 `graphics.map` 指过去），不覆盖原版 AVW*。帧与测试模组逐像素一致。
- **核对**：先在会话临时副本上跑（当时用户的游戏开着，没碰正式模组）：gen.py 产出相对正式模组只多 `config/beasts/`、模板、mod.json 两行；译名测试 19 项通过（测试的阵营合并改为能接新阵营）。用户关游戏后正式导出、重跑 gen.py，正式模组与临时副本完全一致。
- **随机图**：用加载副本模组的独立运行目录出 3 张图（种子 20261201～03）：85 / 56 / 47 堆野怪全是妖兽，11 种都出现过，大地图模板都是新动画；宝库仍是原版（飞龙巢、美杜莎宝库等）。
- **战斗**：纯战斗模式开着宗门规则会一开局就判结束（美术会话 12-01 也遇到过），照它的做法用改名、去掉规则的临时模组 core-art-check（`Content` 链正式模组，放在临时 HOME 的 Mods），剑修炼气 20、凡人 30、体修炼气 20 对 7 只妖兽，cua-driver 后台按 A 两边托管打完：站位、镜像、行动顺序栏头像都对，近战攻击 12、受击 5、倒地 7、移动 20，和妖兽有关的报错 0 条。截图 `results/2026-12-01-playtest/05-battle-beasts-start.png`、`06-battle-beasts-fighting.png`。
- **旁观模式看战斗会崩**：`--spectate` 不加 `--spectate-skip-battle` 时，客户端在战斗行动顺序栏重画时崩（`BattleStacksController::getActiveStack` 空指针，日志刷 `Cannot find player red in battle!`）。用原版野怪的旧图对照也一样崩，和妖兽无关；正常对战（上面的纯战斗）不崩。只影响旁观自测，没修。
- **试玩目录**：我下午的 `--testmap` 自测把 `settings.json` 的 `general.lastMap` 写成了自测图（用户 17:25 那局进大厅时可能默认选中它），已清掉；删了自测时生成的两张图，留下全妖兽的 `Maps/playtest-beasts-72-s20261201.vmap`。用户 17:25–17:38 那局的日志备份在 `results/2026-12-01-playtest/user-session-1725/`（开了地图、两次作弊码、没打仗、无报错）。
- **待设定定**：原版那 11 个兵种上的妖兽名（及派生的巢穴、宝库、升级名）要不要改，记在 NAMING.md“野外妖兽兵种”一节；妖兽的设定技能、数值未接。

### 英雄：新形象、战场两侧不画英雄、英雄肉身上场（用户 19:40 试玩反馈）

用户截图报三处：① 测试地图的英雄没用已做好 sprite 的新英雄（克里斯丁原版头像、大地图走成陆长庚）；② 战斗时两侧的英雄形象应去掉；③ 按设定英雄要直接作为单位上场。设定依据：《战斗系统设定》§2“每名英雄是独立战场单位”，【骨架】第五节英雄数值，《英雄系统准备 v1》第二节具名英雄。原排在第 3 周（ROADMAP“英雄像个修士”），这次先做临时版。用户选：肉身阵亡后“回本宗城免费复原”；肉身形象“先请美术出战斗帧”（不借炼气兵、不用旧模组金冠肉身）；其余 10 个英雄位“我先起临时名”。

- **名字、头像**（gen.py）：`HERO_TEXTS` 给 16 个城堡英雄位起名（6 名具名 + 10 个临时名，男女按原版位置），写进 `translations/heroes-chinese.json`（`hero.core.<键>.name/biography`，本模组在中文翻译之后加载）；头像同流派共用宗主头像，`copy_hero_portraits` 从 cultivation-map 拷到本模组 `cultivation-core/heroes/<流派>/`（英雄 images 只能引用本模组和硬依赖里的图，JSON 校验会报“Image file not found”）；专长图标照原版 UN32/UN44 第 index 帧（写了 images 就要四项写全）。对照表在 NAMING.md“宗门英雄”。
- **开局给具名宗主**（引擎 `CGameState::pickUnusedHeroTypeRandomly`）：规则表 `heroes.startingHeroes`（沈砚秋、陆长庚）里的英雄，随机开局时优先给人类玩家，电脑玩家只在没有别的英雄可选时才抽到。
- **大地图行走**：美术 `hero-sprites-2026-11-22/tools/hero_export.py` 的映射还是旧模组口径（剑修挂游侠 AH02_、体修挂骑士 AH00_），而 cultivation-core 的剑修 = 骑士、体修 = 牧师，所以剑修英雄走成陆长庚。已请美术会话改成骑士 AH00_ = 沈砚秋、牧师 AH01_ = 陆长庚并重导 cultivation-map（美术做）。
- **两侧不画英雄**（引擎 `BattleHero::collectRenderableObjects`）：规则表 `heroes.hideBattleImage` 为真、或英雄有肉身时不画；施法动画的计时照旧。
- **肉身**（引擎 + gen.py）：沿用战斗模拟器时期的“肉身 = VCMI 指挥官”实现（施法只在肉身行动时、肉身死后不能施法、名牌血条、施法动作落在肉身上），这次接到冒险地图：
  - gen.py `HERO_BODIES`：`heroSword`（剑修英雄：攻 240、生命 1,920、防 14、移动 5）、`heroBody`（体修英雄：224 / 2,080 / 16 / 4），按【骨架】第五节炼气 Lv1 公式从数值表的炼气标准算；炼气境界、本流派、不受镇守、护盾回补；复原价为空。`config/sect/heroClasses.json` 把骑士、牧师职业的 commander 指过去，mod.json 开 `modules.commanders`。**这三样只在美术把 `Sprites/cultivation-core/units/hero/<流派>.json` 导进来之后才生成**；美术 20:14 导完沈砚秋、陆长庚的战斗帧（142 帧三层、有真施法动作），重跑 gen.py 后正式模组已开肉身。
  - 不走指挥官升级（`heroes.bodyLevels: false` → `CCommanderInstance::gainsLevel` 恒假、英雄初始化不自动升级）：不弹 WoG 选技能窗口、不加每级属性。
  - 复原（`CGTownInstance::onHeroVisit`、`CultivationProcessor::reviveHeroBodies`）：复原价为零时回本宗城镇直接复原、不弹询问；回合开始时在本宗城镇（来访或驻守）的英雄也复原。收费的指挥官仍走原版询问。
  - 名牌（`BattleStacksController`）：宗门玩法里写英雄名（同流派共用一个肉身兵种）；战斗日志里仍是兵种名“剑修英雄”。旧战斗模拟器不变。
- **顺手修的**：纯战斗模式（`--battle-scenario`）开着宗门规则一开局就结束——修仙规则第一回合发开局资源，`sendAndApply(SetResources)` 会做胜负检查，纯战斗地图一检查就判结束。`CultivationProcessor::onNewTurn` 在纯战斗地图上直接返回。以后纯战斗不用再造去掉规则的临时模组。
- **核对**：
  - gen.py 先在会话临时目录试跑（无肉身 / 用假素材有肉身两种），兵种文件与正式模组相同，肉身数值与【骨架】第五节一致；译名测试 19 项通过。
  - 纯战斗（正式模组、开规则）：剑修炼气、凡人、体修炼气对 7 种妖兽，两侧不画英雄，两边头像是沈砚秋；启动告警里没有英雄 images 无效（剩城堡、地下城阵营各一条旧告警）。
  - 纯战斗（临时副本：肉身用剑修炼气动画当假素材）：双方肉身上场，名牌“沈砚秋 1920/1920”“裴照雪 1920/1920”；自动战斗打完（攻击 22 次），肉身普攻 200～210（240 × 防御系数），一方肉身阵亡；没有新报错（`battleGetFightingHero access check` 在无肉身的旧测试里也有）。
  - 冒险地图（临时副本，肉身生命改成 1 让它常死）：`tools/ai30/run.py` 无界面 3 家电脑跑 30 天（15.5 秒）不崩：战斗 76 场、肉身阵亡 16 次、回本宗城复原 5 次（日志“free commander restored on visiting”）；英雄升级 59 次，**指挥官升级 0 次**（没有选技能窗口）。“回合开始时人在城里复原”这一路没被触发到（电脑英雄都是走进城复原的）。
  - 纯战斗（正式模组、美术正式帧）：沈砚秋（剑修炼气 20、凡人 30）对陆长庚（体修炼气 20、铁脊苍狼 20、青鳞蛇 15）：名牌“沈砚秋 1920/1920”“陆长庚 2080/2080”，自动战斗打完；陆长庚在肉身回合施法（护体石肤），肉身普攻 173～280，沈砚秋肉身阵亡；没有新报错。截图 `results/2026-12-01-playtest/07-hero-bodies.png`、`08-hero-bodies-fighting.png`（不进 git）。
  - 大地图：美术重导后 `AH00_` = 沈砚秋、`AH01_` = 陆长庚（背旗各 8 色），旁观自测里剑修英雄走的是沈砚秋。
- **没验证 / 留下的**：
  - 人类玩家开局界面、英雄窗口（头像、名字、小传、指挥官按钮）、酒馆都没实机点开看；“开局优先给沈砚秋 / 陆长庚”只在代码里，全电脑自测用不到。
  - 肉身数值固定为炼气 Lv1，不随英雄等级、四维成长；同流派英雄共用一个肉身（第 3 周英雄系统）。肉身没有自己的音效（借剑修 / 体修兵种的）。
  - 肉身的站位用的是原版指挥官位置：防守方肉身站在场地中间偏右，比本方部队靠前；单位挤在一起时名牌会和人数框叠在一起。
  - 英雄的四维仍是原版加法（攻防直接加到部队上），设定的“全军加成 0.25%/点”没接。

### 试玩里看到的其他问题

- **战斗里水塘障碍物带青色方底（已修，用户 20:3x 选“现在修”）**：美术会话看 08 截图时发现，下午英雄改动之前的 `05-battle-beasts-start.png` 里已经有。一开始以为是 `ObGrL01.pcx` 大障碍物，实测不是：按截图尺寸是普通障碍物 `OBGRS01.DEF`（草地池塘，20 帧动画）。从原版 LOD 取出看，它的调色板 0 号黑、1 号白、**2 号才是透明青色**，背景全是 2 号；`ScalableImageParameters::setShadowTransparency` 只无条件把 0 号设透明，2 号要等于标准影子色才改，于是整块青色画出来（关掉 xBRZ 也一样，不是放大的问题）。扫了 `config/obstacles.json` 引用的全部 91 个障碍物 DEF，同样情况的有 5 个：OBGRS01（草地）、OBDSM01（泥地）、OBSNS01、OBSNS09（雪地）、OBSWS11B（沼泽）。修法（engine 75cfad0b4）：特殊色区 1–4 号里的纯青色 (0,255,255) 一律透明（H3 只拿纯青色当透明色），SDL2、SDL3 同步。实机：池塘青色采样点 4914 → 62（剩下的是界面），截图 `09-pond-fixed.png`；雪地、沼泽那几个没单独开战场看。

## 2026-11-30 · Claude · 流派分支与城镇经营：全面实现与无界面验证

按《流派分支与城镇经营 引擎改造方案》（`documents/2026-11-30-流派分支与城镇经营-引擎改造方案.md`），用户 2026-11-30 选“现在全面开工”。全部在 `build-sdl3` 上编译（`vcmiclient`、`vcmiserver` 通过）；未打开 `ENABLE_TEST`，没写 googletest（原因见下）。

- **无界面跑局**：`build/sect-home`（vcmi、core、cultivation-town、cultivation-map、cultivation-core），`ai30_tool gen "cultivation-core:修仙骨架 2-4 人" 72 20261130 3` 出图，3 家 Nullkiller2 跑 42 天（13.5 秒）不崩。日志 `results/2026-11-30-sect/d42b/`。
- **结算核对**：`tools/core_gen/verify_run.py` 读日志逐条比对规则表：阶段扣费 25 次、阶段回合 22 次、研究立项 16 次，**不符 0 处**。例：30 名凡人练剑修炼气扣灵石 1,200、庚金 30（每人 40 + 1），2 回合后出关；22 名体修狂战筑基练金丹扣灵石 8,800、息壤 132、灵木灵矿各 66（每人 400 + 6 + 3 + 3）。
- **电脑托管**：开局三家各研究开局英雄流派炼气；研究按“英雄流派优先”推进，第 42 天红方练出体修·狂战元婴；托管按研究进度升修炼院。
- **坊市限购**：电脑超额买资源两次被服务器拒绝（“本周期坊市额度已用完”），限购生效。
- **战斗脚本**：42 天内多场战斗，分支兵种上场，日志无 Lua 报错；伤害数值没有单独核对。
- 修掉的问题：建筑前置写空数组会让引擎读越界崩溃（改成空的 `allOf`）；陨铁键名 `meteoricIron` 排在 `xirang` 前面把息壤挤成 8 号，随机图找不到息壤资源堆、出图卡死（改名 `yuntie`）；原版“随机资源”会抽到没有资源堆的模组资源（引擎只在有资源堆的资源里抽）；中立城初始守军按 2–4 级兵营抽兵越界（修仙城改按境界抽）；规则表建筑标识符要用 `building.core:castle`；无界面模式下客户端刷新窗口空指针。
- **没验证的**：界面没有实机看过。`--testmap` 会让所有玩家由电脑控制，没法手动打开修炼院、藏经阁窗口；按以往记录后台鼠标点击对 VCMI 窗口基本不生效。城镇画面上新建筑借用体修山门的兵营画面位，模组校验报“图片找不到”（跨模组引用的校验问题，运行时是否正常未看）。
- **没写 googletest 的原因**：测试环境固定加载 vcmi、vcmi-test、cultivation 三个模组，把 cultivation-core 加进全局测试会把原版城堡改成宗门，影响其他测试；改用跑局日志核对。

## 2026-11-24 · Claude · 骨架第 1 周：止血收尾与五个探路实验

按《骨架优先周计划》第 1 周派活（`/Users/jin/Projects/h3_pm/dispatch/2026-11-23-第1周/引擎.md`）。全部在 `build-sdl3`（SDL3）上做。截图、存档统计在 `results/2026-11-24-lab/`，AI 跑局日志在 `results/2026-11-24-nk2/`、`results/2026-11-24-core-ai/`（`results/` 不进 git，只在本机）。

### 止血

- engine 子模块：5 个改写历史时收起又放回的文件分两次提交，`a0648654f`（步行英雄专用行走音效，`client/HeroMovementController.*`）、`d405c69ba`（真彩色图的影子、旗帜、描边层不再拿到本体，`client/render/CAnimation.cpp`、两个后端的 `ScalableImage.cpp`）。SDL3 整体编译通过；SDL2 整体编译不过（见下），这 5 个文件在 SDL2 下单独编译通过。已推到 GitHub `battle-hero3/engine`（`58d3ed570..d405c69ba`）。
- 外层：`.gitmodules` 改指 `git@github.com:GinChow/vcmi_cultivation.git` 并 `git submodule sync`；子模块指针 `b544a535a` → `d405c69ba`；提交 verification、mapgen（21 项测试通过）、`audio_assets/menu_result_new`、美术替换总表 xlsx；`.gitignore` 加 `/build-sdl3/`；GOALS、RULES 顶部标注四宗作废。外层**未推送**（用户 2026-11-24 选“先不推”）。
- 克隆验证：用本地外层仓库 `git clone --recurse-submodules -b bgm-menu-result`，engine 按新地址从 GitHub 拉下来，检出 `d405c69ba`，44 秒；`engine/Mods` 不存在（见 README，原版 `Mods/vcmi` 自 2026-11-03 起不在 git 里，用户决定保持现状）。临时目录已删。外层推送后还要从 GitHub 再克隆一次才算完整验证。
- 顺带发现：`build/` 在当前 engine 上编译失败，`client/mapView/MapView.h:106` 用了只在 `clientsdl3/render/IScreenHandler.h:157` 定义的 `MapHighlight`（日志里 `AdventureMapWidget.cpp`、`AdventureMapInterface.cpp` 报 `use of undeclared identifier 'MapHighlight'`）。

### 探路实验结论

| 实验 | 结论 | 代价 | 证据 |
|---|---|---|---|
| ① Nullkiller2 冒险地图 AI | **能** | 打开 `ENABLE_NULLKILLER2_AI` 后 build-sdl3 全量重编 703 步，2 分 36 秒（10 核）；AI 每回合用时中位 0.06～0.13 秒，最长 0.47 秒；原版随机图 3 家 30 天共 12.2 秒 | `results/2026-11-24-nk2/SUMMARY.md`、`headless/analysis.json`；工具 `tools/ai30/` |
| ② 新增资源息壤 | **部分能** | cultivation-core 里 3 个 JSON + 占位图；原版模板不放息壤田，要自带随机图模板；**开着 cultivation-ui 资源栏看不到息壤**（它的布局没留位置），试玩先不开 cultivation-ui | 截图 `results/2026-11-24-lab/01`、`02`、`05`；存档统计 `day2-stats.log.report.json`；AI 跑局 `results/2026-11-24-core-ai/xirang-by-day.txt` |
| ③ 凡人多分支升级 | **能**（有偏差） | 用 VCMI 扩展的第 2 个升级兵营 `dwellingUp2Lvl1`（编号 44），1 级兵营的兵种列表填 [凡人, 剑修炼气, 体修炼气]；偏差：兵营建好后可以直接招升级兵，跳过“凡人→培养” | 截图 `03`、`04`、`09`；`mods/cultivation-core/Mods/lab-fork-upgrade/` |
| ④ 行动力 20 格 | **能** | 一行 `settings` + 8 条地形补丁，不改 engine 的 `gameConfig.json` | 存档 `lab-d2-a/b/c.log.report.json`：满额 2000（两家不同兵速都是 2000），石板路一步 −50，下路走草地一步 −100；生效的地形费用见 `terrainMoveCost` |
| ⑤ cultivation 战斗模组上冒险地图 | **部分能** | 和其他 cultivation-* 一起加载无冲突；修仙英雄能选作起始英雄；**英雄肉身不会出现**（肉身只由战斗模拟器的场景 JSON 生成）；境界压制只有间接证据 | 截图 `07`、`08`；`build/cultivation-lab-home` 的日志 |

#### ① Nullkiller2

- 分支会话写了 `tools/ai30/`：`ai30_tool gen` 用引擎自带随机图生成器出图，`run.py` 用 `--testmap ... --headless` 让所有玩家由 AI 控制、跑到第 N+1 天结束，`analyze.py` 从日志统计。
- 原版模板 `vcmi:Ready or Not`，72×72，种子 20261124，3 家：30 天无崩溃，红、蓝、褐分别下了 13、22、30 条建造指令，三家都建到议会大厅和多级兵营；推算第 30 天持有矿 3、9、10 座；蓝方夺了褐方 1 座城；英雄互打过。旁观模式同图跑到第 53 天（39.7 秒）也没崩。
- 再在骨架模板（启用 cultivation-core：息壤、2000 行动力、两档地形）上跑 3 家 30 天：10.6 秒，无崩溃，三家各 21～22 条建造指令，回合用时中位 0.07～0.09 秒；三家第 4 天都占了息壤田。
- 局限：全 AI 对局不做自动存档，占矿、建城数是从日志推算的。日志里 `FIXME: battleGetFightingHero access check` 是上游已有噪音；`Mod not found: 'cultivation'` 在没启用 cultivation 模组时每场战斗都会出现（引擎里有写死查这个模组的代码，没细查，不影响运行）。
- 注意：已有的 `build/sdl3-preview-home` 等预览 HOME 把冒险 AI 写死成 EmptyAI，用那些 HOME 开局，电脑什么都不做。

#### ② 息壤

- 定义：`mods/cultivation-core/Content/config/resources.json`（name、price 500、三尺寸图标，图标是占位图），加载后是第 8 种资源（编号 7）。矿点 `core:mine.xirangField`（息壤田，每天 1 份，借原版硫磺矿外观 AVMsulf0）；资源堆 `core:resource.xirang`（随机图在每座矿旁会再放 1～3 堆同种资源，没有这个对象生成地图时会找不到）。资源堆子类型编号必须等于资源编号，现在两者都是 7。
- 资源栏：**原版布局能显示**（`AdventureMapWidget.cpp` 的 `ResourceAdditional` 把第 8 种起的资源排在资源栏左边，试玩环境实测看到“壤 0”）；**cultivation-ui 开着时看不到**，它的 `Content/config/widgets/adventureMap.json` 三种宽度的布局都只有 `adventureResourceDateBar`，没有 `adventureResourceAdditional`（截图 05）。城镇界面、王国总览底部的资源条只显示原版 7 种。
- 王国总览：第 8 种起的矿在“产业”行的第 2 页（行右侧小滑条），而且矿点要配 `kingdomOverviewImage` 才显示；补了占位图后实测第 2 页显示“息壤田 0”。cultivation-ui 换皮的王国总览里这个滑条位置是写死的，没在换皮界面里确认。
- 建筑扣费：剑阁（升级兵营）造价写了息壤 3，大殿里显示“灵矿 5、灵石 1000、息壤 3”（截图 01，灵矿 5 是原版造价合并进来的），建成后存档读出息壤 20 → 17。
- 兵种扣费：剑修炼气单价“息壤 1 + 灵石 60”在招募窗口里显示正确，升级确认框显示“560 灵石 + 14 息壤”（截图 02、09）；**没有实际执行一次扣息壤的招募或升级**。
- 矿点产出：图形界面里没走到息壤田；改用 AI 跑局核对：三家第 4 天各占一座息壤田，之后息壤逐日 +1（如红方第 15～21 天 7→13），蓝方第 28 天抢走褐方的田后褐方息壤停在 4 不再涨（`xirang-by-day.txt`）。AI 还会把息壤花掉（推测是在市场卖，原版内容里没有别处用息壤）。
- 外观：息壤田与原版硫磺矿外观相同（cultivation-map 把硫磺矿画成了息壤田），息壤堆借了赤炎晶的外观，只能靠悬停名称区分。已记进 `BACKLOG-美术.md`。

#### ③ 凡人二选一

- 临时子模组 `cultivation-core.lab-fork-upgrade`：新兵种凡人（`upgrades: [swordQiLab, bodyQiLab]`）、剑修炼气、体修炼气，补丁把城堡 1 级兵营列表改成三者；剑阁 = `dwellingUpLvl1`（费用带息壤 3），淬体池 = `dwellingUp2Lvl1`（前置铁匠铺，费用木材 5、矿石 5），大殿第 3 行加淬体池格。
- 实测：只建剑阁时，凡人详情里只有一个升级按钮（剑修炼气）；淬体池在城镇建筑列表里列为“未解锁”（缺铁匠铺）；两个都建后出现两个升级按钮，选体修那条，确认框是“14 木材 + 560 灵石”，升级后部队变成体修炼气，木材 50→36（截图 03、04）。两个分支能挂不同的建筑前置和不同费用。
- 偏差：兵营的招募窗口同时列出凡人和已解锁的炼气（截图 09），玩家可以直接招炼气，不必“凡人→培养”。这是 VCMI 兵营的原生行为，骨架先接受，记进偏差列。
- 名称：cultivation-town 给城堡建筑起的名字会盖掉补丁里的名字（剑阁位显示“金刚院”）。第 2 周用新的宗门阵营就不会冲突。

#### ④ 行动力

- `mod.json` 的 `settings.heroes.movementPointsLand = [2000]`（引擎按最慢兵速取下标，超出取最后一个，所以单元素就是固定值）；地形补丁 `core:dirt/sand/grass/lava/subterra` 100，`core:swamp/rough/snow` 200。原版没有单独的林地、山地，mapgen 把林地、山地导成沼泽，所以困难 = 沼泽、崎岖地、雪原；沙地从 150 改成 100。
- 实测（存档读数）：第 1 天红、蓝两家英雄满额都是 2000；第 2 天红方 2400（城里建了灵驹厩/原版马厩，+400）；从城门走一步石板路 2400→2350（−50），再下路走一步草地 2350→2250（−100）。
- 会改动这个数字的机制（骨架先不处理）：
  1. 道路：两格都有路时按出发格的路算，泥路 75、碎石路 65、石板路 50（石板路上平地能走 40 格）。随机图模板默认铺石板路和泥路。
  2. 寻路术（`ROUGH_TERRAIN_DISCOUNT`）：困难地形费用减 25/50/75，不低于基础费用 100，所以 200 会变成 175/150/125。
  3. 原生地形（`NO_TERRAIN_PENALTY`）：全军都是该地形原生兵种时，困难地形只算 100；游牧兵这类兵种对沙地等也一样。
  4. 后勤术（`MOVEMENT` 加成 +10%/20%/30%）、行动类宝物（靴子等）、马厩（实测 +400）、英雄专长都会加满额行动力。
  5. 斜走 ×√2（平地 141、困难 282）；剩余点数够直走但不够斜走时允许斜走用光；剩余不够下一步时这一格把点数用光。
  6. 飞行、水上行走、顺风（海上）、`BASE_TILE_MOVEMENT_COST` 加成；海上行动力 `movementPointsSea` 仍是原版 1500。
  7. 费用按**出发格**的地形算，不是目标格。

#### ⑤ cultivation 战斗模组上冒险地图

- 加载：`build/cultivation-lab-home` 启用 vcmi、中文翻译、cultivation、cultivation-town、cultivation-audio、cultivation-map、cultivation-ui、cultivation-core，服务器日志各模组 `Loading mod: OK`，无报错。有 72 条 DEBUG 级“跳过翻译覆盖：已被别的模组改过”（全是城堡建筑名），不开 cultivation 模组时也一样，是 cultivation-town 与中文翻译之间的既有情况，不是新冲突。
- 修仙英雄：cultivation 的四个英雄能在开局高级选项里选（“剑修”在壁垒的英雄列表里），初始部队是炼气弟子（境界 1，`REALM` = 1）。
- 英雄肉身：**不生效**。炼气弟子只是带境界的普通兵，没有 `HERO_BODY`；肉身只由战斗模拟器按场景 JSON 生成，冒险地图上的英雄没有生成肉身的途径，要等第 4 周迁移时接进英雄或兵种配置。
- 境界压制：伤害脚本是全局的（`scripts.json` 里给 `core:damageCalculator` 追加 `damage/cultivationGuard`），只要启用 cultivation 模组就挂上。实测一场遭遇战：1 个炼气弟子（18 血）防御，挨了 7 队半兽人首领（共 15 只，远距离）各一轮射击，战斗记录显示每发 1 点，撤退时“进攻方 无伤亡”（截图 08）。按原版公式这 7 轮合计期望约 25 点，大概率会打死它；按境界压制（低境界攻击 ÷1.5）期望约 17 点。只是间接证据，没拿到干净的伤害预估对比（预估要贴身才显示，单兵走不到）。
- 另见：SDL3 战斗里武侠精灵画偏约两格（截图 07，鼠标放在立绘处状态栏显示“把炼气弟子移动到这里”，说明立绘所在格是空的），原因是 SDL3 没处理动画 JSON 的 `margins`，见 README“用哪套构建”。

#### ② 补记：换上息壤正式图标（2026-11-24 晚）

- 美术会话 art-xirang-icon 的 9 张图（三尺寸 × 1/2/3 倍）拷进 `mods/cultivation-core/Content/Sprites*/cultivation-core/`，`resources.json` 改指 `cultivation-core/xirang-*.png`，删掉三张占位图标；王国总览的息壤田小图这次没出，继续用占位图。
- 实测（试玩配置 + 实验③子模组，不开 cultivation-ui，SDL3，放大滤镜 xbrz3）：用 `--testmap ... --spectate` 打开骨架图，日志先后读取 `Sprites/cultivation-core/xirang-small.png` 和 `Sprites3x/cultivation-core/xirang-small.png`，说明 3 倍高清图被找到；后台截图看资源栏最左一格，图标清晰、上下居中，大小和右边原版图标相当（`results/2026-11-24-lab/xirang-icon/`）。
- 用户授权全屏后补看（同一配置正常开局，城堡，作弊给资源各 20），截图 `results/2026-11-24-lab/xirang-icon/05`～`13`：
  - 日志里三种尺寸都读的是 3 倍图（`Sprites3x/cultivation-core/xirang-{small,medium,large}.png`）。
  - 大地图资源栏：最左一格息壤 20，清晰居中。
  - 城镇建筑造价（剑阁位）：中图标，和灵矿、灵石并排居中，略小、颜色偏淡。
  - 交易所：“王国资源”“可以交换”两栏都有息壤，中图标清晰；选“息壤 → 灵石”提示“我可以用 50 个单位黄金交换 1 个单位息壤”（价格 500，与原版稀有资源同档）。
  - 招募窗口：剑修炼气单价“息壤 1 + 灵石 60”，中图标与金币大小相当。
  - 升级确认框：大图标清晰，“280 灵石 + 7 息壤”。**原版大图标自带深色方框底，息壤大图是透明底、没有框**，并排时看得出差别。
  - 王国总览：底部资源条是引擎写死的 7 格，看不到息壤；产业行第 2 页用的是息壤田占位小图，不是资源图标。
- **兵种扣息壤实际验证了**：招 7 个剑修炼气（各 1 息壤）、把 7 个凡人升成剑修炼气（各 1 息壤）后，资源栏息壤 20 → 6，灵石 39500 → 38660，都对得上。
- 2 倍图（xbrz2）没实测，规则和 3 倍相同。
- 另见：旁观模式右侧“察看世界”的资源图例只列原版 7 种，没有息壤。
- 顺带修正：试玩脚本预设的随机图实际生成的是地上 + 地下两层（日志 `RMG map: 72x72, core:surface/core:underground`），因为这个版本按 `levelMapLayers` 记层数，旧字段 `levels` 不起作用；预设改成 `"levelMapLayers": [0]`（单层），和客户端自己保存单层地图时的写法相同，已同步到 `build/playtest-home`，没再进游戏复查。

### 试玩准备

- `tools/playtest.sh`：建 `build/playtest-home` 并启动 SDL3 客户端，冒险 AI Nullkiller2，预选骨架模板（中号、3 家、无水、普通怪），不开 cultivation-ui 与 cultivation 战斗模组。实测开局，资源栏最左边显示“壤 0”，王国总览第 2 页显示息壤田。
- 没验证：试玩环境里没有跑满 30 回合；冒险地图大量图形改动开着时的 AI 回合观感、长时间帧率没测。

## 2026-11-03 · Codex · 首次攻击预加载

参战角色的预热范围扩展至32个有效动画组，包含各方向近战/远程/特殊/施法/群攻，以及受击、防御、死亡、尸体、复活等。复用原有帧与镜像缓存，高清画质和100%动画速度不变。

诊断构建验证14支部队共9,468次双向帧二次访问及离屏绘制，新增帧加载为0，累计2.607ms；首次预热累计约23.16秒，进程physical footprint约2.4G。以上预热时间包含此前的移动预热，内存为全进程占用。临时计数与验证循环已移除，最终客户端编译通过，55项Python测试与116项gtest通过。独立法术特效、弹道和音效未纳入角色预热。完整证据见`.codex/review-attack-preload.md`。

## 2026-11-03 · Codex · 战斗渲染性能优化

客户端跳过完全透明的角色/描边层；整屏上传改用现有流式纹理的Lock/ConvertPixels/Unlock路径；开战时复用动画缓存预热待机、移动、起停与转身的双向帧。3×高清资源、界面100%动画速度与战斗规则未改动。

本地验证：客户端Release构建通过；55项Python测试和116项gtest通过；768组透明混合像素不变检查及真实3×描边图检查通过；三种尺寸、带行填充的纹理在两种上传路径下连续三次GPU回读完全一致。3702×2253上传调用中位耗时由约4.96ms降至3.93ms（四轮中位数的中位数，约21%）；整轮呈现仍约8.4ms，不能据此声称整场FPS提高21%。测试源码与完整日志在`.codex/render-*`。

通过simulate.py启动独立验证窗口，画面正常，观察到120FPS。用户操作期间窗口状态持续变化，CUA点击被拒绝，因此尚未完成自动控制的相同路径移动帧时间对照。实时采样确认纹理更新已走流式路径，同时发现首次攻击仍有PNG加载。预热增加开场时间与缓存内存；本次未全部预载攻击、死亡与技能，也未迁移SDL3后端。详情见`.codex/review-render-optimization.md`。

## 2026-11-03 · Codex · 按钮文字上移

九个文字按钮统一上移4逻辑像素，沿用18号至尊和古宋正文；复用原生labelGroup，避免按钮状态切换重置文字位置。11项资源测试及多密度边界检查通过。保留用户当前对局，下次重新打开战斗加载新配置，无需编译。

## 2026-11-03 · Codex · 原字体与按钮字号确认

按用户要求恢复至尊书法体、古宋体；按钮字号由13改为18（约增加38%）。保留Retina、高清角色以及此前调整的正文尺寸与名牌空间。11项皮肤资源测试通过，九个中文按钮在1×/2×/3×下的文字边界检查通过。重新启动原生预览加载配置；本次无需编译。

## 2026-11-03 · Codex · 画面清晰度修复

12套角色的1,483张在用动作帧已从原Spine重新渲染为3×，补齐2×、头像和预生成图层。小字改用文泉驿微米黑并增大，人数框和名牌空间相应调整。macOS桌面SDL2分支补上HiDPI标志，同时窗口尺寸持久化改用窗口坐标，输入法矩形使用SDL原生逻辑坐标换算。实测输出由1728×1052提升至3456×2104，日志实际读取3×素材；最终原生截图 `.codex/hd-retina-final.png`。

客户端编译通过；49项Python/资源/原生模拟进程测试全部通过。当前游戏窗口已重新启动。CUA自动输入因应用状态变化被拒绝，本轮未完成鼠标移动/施法端到端操作验证。原始背景仍约1500像素，未宣称恢复其不存在的细节；新增2×/3×人物资源约287MiB。详见 `.codex/review-hd-2026-11-03.md`。

## 2026-10-27 · Codex · 图形手动战斗

`python3 simulate.py --play --scenario scenarios/body-shock.json` 已实际弹出原生战斗窗口，双方为手动热座。中文与头像显示正常，场景灵力60/0保持不变；D防御和C打开震地法术书通过。相关原生142项、Python32项通过；扩大原生测试1069/1082通过，13项失败，详情在 `.codex/review-gui.md`。CUA鼠标事件坐标固定，鼠标施法尚未完成端到端验证；部分原版障碍图存在青色透明底。美术仍复用原版，完整GOALS未全部完成。

2026-10-26 · Codex

当前阶段已推进至修仙境界与规则层，完整目标尚未完成。

## 体修三门功法（2026-10-27 · Codex）

震地诀、金刚诀、护法诀三门三级功法均已配置并计价。unit-body-arts.log 的140项原生测试全部通过；functional-body-arts-final.log 的32项Python/实际进程测试全部通过。覆盖震地自动授予、范围/消耗/冷却/失能恢复，金刚领域防御与反击预估和服务器实伤一致、普通攻击无加成、离域/幻象失效，以及护法诀只保护肉身、三功法共同原生对战和累计计价。

为表达反击差异，在临时BattleAttackInfo及Lua伤害载荷增加isCounter，原生服务器和BattleAI的反击预估、附带目标均填充；不改变持久化布局。Lua文档由vcmiserver导出，日志lua-export-diamond.log。初次测试构建误用只读栈指针导致编译失败，改用BattleInfo::getStack取得可变测试对象；该次旧程序运行0测试不计入通过证据，之后编译及实际3组金刚测试通过。

完整目标仍未完成，尤其缺其他流派功法、战后结算、克制兵种与平衡。此前1000场报告是旧规则基线，不代表本轮技能后的胜率。

## 首个专属神通（2026-10-26）

万剑归宗已接入原生法术系统：金丹剑修解锁，全场敌军伤害，16灵力，3回合冷却；使用原生Bonus保存冷却，AI及服务器共用校验。unit-technique-final.log 的130项原生测试通过，包含服务器拒绝冷却中/错误流派/低境界/无肉身/灵力不足的请求，以及失败请求不启动冷却。functional-technique-final.log 的28项Python测试通过，包含真实BattleAI重复施法、回合间隔、灵力扣除、伤害来源及预算解锁校验。

构建记录build-technique-final.log。计价目录新增神通500点，价格指纹也纳入神通配置；旧预算文件须重新生成，示例budget-5000.json已更新。三门三级功法、其余神通和完整流派仍未实现，不能据此标记M2/M3完成。

## 指标与预算（2026-10-26）

`simulate.py` 已完成一次1000场真实原生运行并输出五类指标。`.codex/metrics-1000/metrics.json`：1000场全部completed、种子1–1000无缺失，平均9.385回合，英雄伤害1981121/2329421=85.05%，体修1000胜，剑修0胜；肉身存活率分别100%/0%，斩首方1000/1000获胜。来源未知伤害为0。这是固定阵容技术基线，equal_budget_verified=false，明显不能通过平衡要求。

`pointbuy.py` 已支持精确同预算、不同境界挤占军队预算、随机兵种与已计价技能/法宝/法术。`.codex/budget-smoke/metrics.json` 的10场样本审计双方各5000点：英雄伤害50.23%，体修全胜，斩首方全胜；不是平衡通过证据。输入场景为 scenarios/budget-5000.json。

tests-budget-metrics-final.log 中25项测试通过，含CLI完整链路；随后新增不同境界预算测试，unit-pointbuy-final.log 的8项预算测试通过，总计26个测试用例均有通过证据。build-metrics-final.log 构建成功。现有技能计价不代表专属三门功法已实现；专属技能、克制兵种、AI及平衡仍缺。

- CMake 已成功构建 `battle_sim` 与 `vcmitest`，日志 `.codex/build-commanders-final.log`。
- 25 项 gtest 通过，覆盖场景生成、肉身配置与死亡禁法、原生施法及英雄等级/技能相关行为，日志 `.codex/unit-commanders.log`。
- 6 项真实可执行程序功能测试通过，日志 `.codex/functional.log`。
- 原生场景种子 42–44 重复运行，结果和行动记录一致；不代表跨机器验证，也不代表全部规则已实现。
- 英雄肉身场景种子 42–44 均完成，双方各一具肉身、英雄施法发生、灵力消耗正常；输出 `.codex/hero-body.jsonl`。
- 1000 场占位肉身基线全部正常结束，种子完整覆盖 1–1000：左方 879 胜、右方 121 胜，平均 6.227 回合，最长 18 回合。完整结果 `.codex/native-1000.jsonl`，进度 `.codex/native-1000.log`，摘要 `.codex/native-baseline.json`。该数据不作为修仙流派平衡达标证据。

新增验证：`build-domain-distance.log` 构建成功；`unit-domain-distance.log` 中 48 项原生测试全部通过，含境界公式、护法、领域死亡/抵消/压制、重生与士气先后、复活额度不可重复使用、24 组奇偶行六方向领域边界。`functional-cultivation.log` 中 7 项真实程序测试通过，包括修仙场景种子 42–44 重复运行。Lua API 文档已由 vcmiserver 自动导出，见 `lua-export-distance.log`；引擎 diff 格式检查通过，参考仓库工作区无修改。

复活口径补充验证：`build-resurrection-budget.log` 构建成功，`unit-resurrection-budget.log` 中 52 项原生测试通过。4、9、10 名战前士兵分别获得 0、1、2 人额度，三种战争机器实际在场且不增额度；召唤、幻象及重复初始化不增额度；零额度仍可治疗残血而不复活。`functional-resurrection-budget.log` 中 7 项真实程序测试通过。

伤害日志验证：`unit-damage-events-final.log` 中 124 项测试通过，覆盖修仙规则、原生伤害计算、火盾、毁灭和法术。`functional-damage-events-final.log` 中 8 项真实程序测试通过，新增逐事件来源、反击归因和总生命损失守恒；英雄神通来源通过原生伤害包显式传递。schema 2 输出实际扣血和击杀。`damage-smoke.jsonl` 保存 10 场修仙场景样本。Lua API 已自动重新导出。

扩大回归曾有 8 项原生伤害测试失败：修仙 mod 的 patches 数组替换了原生列表，丢失伤害上限、减攻等规则。改用 JsonUtils 支持的 appendItems 后，124 项全部通过。失败日志保留为 unit-damage-events.log，不能作为最终通过记录。

已有当前目录范围的预算一致性证据，但没有目标胜率达标证据；任意自定义状态改写的伤害审计、专属功法及其计价、完整流派、战后惩罚和尸傀边界尚未完成。未运行图形界面、联网、其他操作系统。完整验收必须继续按 GOALS.md 推进。1000场使用当前统计器重新聚合，与原报告的全部统计字段及结果哈希一致（metrics-1000-recheck）。

发现并修复：仅战斗 JSON 读取曾要求填满兵种/技能数组，短数组触发 `vector` 越界；共享地图生成回调需在使用前绑定新地图；复杂 JsonNode 的 `toCompactString()` 仍带换行，输出时已去除排版换行使其成为有效 JSONL。编译修复包括缺失 MapFormat 头文件、通过官方 AI 工厂访问非导出 BattleAI、通过公共接口读取单位槽位与兵种。


## 2026-10-27 · Codex：宗门技能、阵营替代与英雄视觉辨识

已完成本轮代码与本地验证，详见 `.codex/review-sects.md`。工具：functions/exec_command读取原生Lua/C++/JSON、rg检索；apply_patch添加功法脚本和原生gTest、修改预算与客户端Canvas；Python转换配置并生成两组场景；CMake构建；CUA核对原生窗口和法术书及金冠名牌。无sequential-thinking/shrimp/code-index可用，降级记录见sects-plan.md/context-sects.json。

184项相关原生测试、34项Python测试通过；两组共20场自动对战完成。英雄视觉追加修改后客户端构建通过，并在保留旧局的情况下另开窗口确认金色描边、红蓝金冠名牌与独立生命条。完整输出：sects-native-final.log、sects-python-final.log、hero-marker-python.log、build-hero-marker.log、sects-smoke-demon/、sects-smoke-sword/。早期失败及修复原因见review-sects.md，不把失败尝试当作通过。

当前适配：剑遁＝瞬移/下一击暴击免反击；邪风＝施放时周围三格友军加速两回合。完整隐身、持续邪风领域、平衡、战后规则仍未完成。旧的全量VCMI测试失败和青色障碍贴图问题未声称解决。


2026-10-27 · Codex：英雄施法窗口限制为己方真实肉身的行动回合。共享查询同时覆盖GUI、服务器与BattleAI；保留每轮一次施法及施法后肉身行动，被动效果不受限制。构建build-body-turn.log成功，198项相关原生测试body-turn-native.log及35项Python测试body-turn-python.log通过；新增AI真实对局逐条核对spells[].active_unit。完整方案与审查见body-turn-plan.md/review-body-turn.md。现有游戏进程保留，需退出重启加载新逻辑。工具调用为本地rg/exec_command/apply_patch/CMake/gtest/unittest，无远程操作。


## 2026-10-29 · Codex：五首战斗背景音乐替换

- 将 audio_assets 的五首 MP3 按 README 映射复制至修仙模组 Content/Music/COMBAT01.MP3～COMBAT05.MP3；覆盖四个原版资源标识，新增第五个。
- 复用 CMusicHandler 的随机选曲逻辑，不改引擎代码；随机允许连续重复。
- 验证：五首逐一 SHA-256 一致、ffmpeg 完整解码通过；实际图形战斗启动成功，运行日志恰好发现五个 MUSIC/COMBAT 资源，并实际加载模组 COMBAT03 播放。
- 已结束本次测试启动的客户端。原有 music/Dungeon 缺失警告仍存在，与本次战斗音乐替换无关。
- 证据：.codex/music-verification.json、.codex/music-runtime.log、.codex/music-client-smoke.log。


## 2026-10-30 · Codex：替换八首战斗开场音乐

将 audio_assets/battle_intro_new 中八首 MP3 转换为修仙模组 Content/Sounds/BATTLE00.wav～BATTLE07.wav。复用现有随机播放，不改引擎，保留完整时长。README 记录映射。

验证：八首均为 48 kHz 双声道 PCM 16-bit，转换前后解码采样完全一致；实际客户端随机加载模组 BATTLE03.wav，随后成功播放 COMBAT 战斗音乐。证据：.codex/intro-new-verification.json、.codex/intro-new-runtime.log。


## 2026-10-31 · Codex：战斗 BGM 同曲循环

修改 SDL2/SDL3 MusicEntry::play：battle 集合仅首次播放随机选曲，后续复用当前音乐；保留集合标识，其他集合播放策略不变。README 已更新。

验证：cmake --build build --target vcmiclient -j 8 成功；git diff --check 通过。实际图形战斗完整播放 COMBAT04（破阵令）后再次播放 COMBAT04，日志仅一次 Loading music、两次 Playing music，验证自然结束回调复用原曲而未重选。测试客户端已关闭。本机只编译/运行 SDL2；SDL3 修改经对照审查，未构建。链接有原有 macOS SDK 版本警告。

证据：.codex/build-bgm-loop.log、.codex/bgm-loop-runtime.log、.codex/bgm-loop-client.log、.codex/context-bgm-loop.json。

## 2026-11-01 · Codex：水墨武侠四兵种替换

从水墨武侠 Character 选用 C012、C013、C018、C005，分别接入剑修御剑弟子、体修筑基护法、魔修筑基护法、符修金丹护卫。包含 290 张透明动作帧、8 张头像和 4 个 VCMI 动画 JSON；只修改这四个兵种的 graphics 字段。D51 的 272 个 JSON 中没有同时包含 run 与 death 的角色，本批未选用。

- 本地 `python3 -m unittest discover -s tests -v`：36 项通过，含原生模拟器功能回归和新增资源引用/动作组/PNG 尺寸检查。
- 全部动作帧非空、透明 RGBA，内容未碰到画布边界；死亡组以倒地动作衔接静态 dead，尸体组引用相同末帧。
- 实际 SDL2 客户端加载四种角色，核对双方镜像、队列头像、选中描边、移动后站位与倒地尸体。日志没有新增角色资源缺失或空动画错误。
- 所有非 graphics 字段与变更前完全一致；根项目及 engine 的 `git diff --check` 通过。没有引擎代码变化，无需编译。

范围限制：横版素材共用上下攻击，防御复用受击，转身通过原生镜像；其他兵种、英雄和音效仍使用原资源。预览中还观察到障碍物的青色背景和既有 Dungeon 音乐缺失提示，不涉及本次四套人物资源，未在此任务内处理。

证据：`.codex/wuxia-inventory.json`、`.codex/wuxia-export.json`、`.codex/wuxia-actions.png`、`.codex/wuxia-tests.log`、`.codex/wuxia-client-bundle.log`；可复查的来源及哈希保存在 `engine/Mods/cultivation/wuxia-art.json`。

四兵种预览场景功能冒烟：`battle_sim ... 42 3 100` 的种子42、43、44全部 completed，见 `.codex/wuxia-battles.jsonl`。


## 2026-11-01 · Codex：武侠动画首次播放卡顿

根因：动画帧在首次绘制时懒加载，上一版每组开启 generateShadow=2 和 generateOverlay=1，导致绘制路径同步生成阴影、模糊和描边。缓存后不再计算，与首次卡顿现象一致。已用引擎原有 CSDL_Ext 函数离线生成290帧的580张配套图层，移除实时生成选项，沿用原生 -SHADOW/-OVERLAY 加载约定。人物原帧、动作映射和属性不变，无需编译。

本机微基准（原引擎函数，clang++ -O2，290帧）：原PNG加载+阴影/描边生成平均450.365ms，P95 533.647ms；读取预生成三层平均1.353ms，P95 1.501ms。仅测图层准备，不含完整游戏帧时间、缩放或磁盘冷缓存；不能当作整场战斗FPS提升倍数。日志：.codex/wuxia-layer-benchmark.log。

验证：580张图层全部可解码、非空且为450×400 RGBA；复用原函数保证阴影和描边语义一致，合成图片已目视检查；test_wuxia_assets.py通过，检查所有动画引用、头像、图层及关闭实时生成。git diff --check通过。未关闭用户正在操作的旧窗口，本轮未重新启动GUI测量帧率；需重启客户端加载新配置。


## 2026-11-01 · Codex：四兵种30 FPS重采样

完成：从原始Spine重新采样870张动作帧，替换原290张。动态动作帧数×3；新增graphics.animationTime.frameRate=30，idle=30；引擎默认frameRate=10，未配置的其他兵种保持原速度。移动距离计算不变，单帧转身仍用原10FPS×战斗倍率。stand/run按[0,duration)采样，移除重复终点。1740张阴影和描边继续离线生成。

验证：
- 新旧动作帧数/帧率比一致，待机与跑步首尾像素不同；所有人物帧非空且未触及450×400画布边界。
- 实际姿势数增加，例如C012攻击14→42、跑步8→27；不是重复旧帧。
- 全部1740配套图层可解码、非空、RGBA；头像8张保留。
- cmake --build build --target vcmiclient battle_sim vcmitest -j 8成功；有既有SDK/链接路径警告。
- 117项相关gtest通过，36项Python单元/功能测试通过，包含动作时长契约和原生战斗回归。
- 新构建SDL2客户端已进入预览场景，四个角色、双向镜像和图层正常可见；未测量实际显示FPS，不据截图声称整场性能指标。检测到用户操作后停止额外UI点击，保留预览窗口。
- 所有非graphics兵种字段与原始配置完全一致；git diff --check通过。

证据：.codex/context-wuxia-30fps.json、wuxia-30fps-characters.json、wuxia-30fps-build-final.log、wuxia-30fps-gtest.log、wuxia-30fps-python-tests.log、wuxia-30fps-client.log。上一版资源副本：.codex/wuxia-10fps-backup/。临时导出/安装脚本：render-wuxia-30fps.mjs、bake-wuxia-30fps.py、install-wuxia-30fps.py。来源和时长基线写入engine/Mods/cultivation/wuxia-art.json。


## 2026-11-01 · Codex：15FPS试用配置

按用户确认将四兵种从30FPS降为15FPS，同步降采样图片。循环隔帧取样；非循环均匀取样并保留末帧；动作时长与基准偏差不超过1/30秒，移动与转身速度不变。预生成阴影和描边全部保留。当前441人物帧、882配套图层、8头像、4JSON，总计8983206字节（约8.57MiB）。上一版完整备份在.codex/wuxia-30fps-backup。

验证：资源契约单元测试通过，全部PNG解码并检查非空，git diff --check通过。没有引擎变化，无需重编译；当前打开的客户端需重启以加载新资源，未操作用户窗口。执行脚本.codex/set-wuxia-15fps.py；记录包含动画时长量化容差检查。结论：通过。


## 2026-11-01 · Codex：新增四兵种外观与四宗英雄全显示替换

新增普通兵种：C021→swordDisciple，C011→goldGuard，C020→demonElder，C003→talismanElder。英雄：Z001→剑修、C026→体修、Z003→魔修、Z002→符修，覆盖各五境界肉身共20条配置，以及大小头像与战场两侧形象。所有新资源15FPS。当前总计8普通兵种外观、4宗英雄、1483张人物/侧边帧、总资源26818176字节（约25.58MiB）。未引用导出帧已从运行资源剔除；源素材未改动。

英雄使用原生battleImage，新增可选battleAnimationFrameRate（默认10，本次15）；旗帜仍10FPS。getFrame返回原10FPS法术释放时间线，因此释放时刻仍0.4秒，侧边施法12帧/15FPS=0.8秒。新增字段仅图形配置，不改变兵种/英雄战斗数据。C021/C011的skill01包含隐身空白，改用可见的skill02；实际格挡动作可用时采用block。

验证：
- 本批原始导出1170帧（含侧边）；经去除未引用帧后与已有资源合计1483帧。全部导出及图层解码、非空、边界验证通过。
- 构建vcmiclient、battle_sim、vcmitest成功；有既有SDK与链接路径警告。
- 118项相关gtest、37项Python测试通过，新增英雄五动作组、头像、20肉身关联、施法时长契约检查。
- 魔修/符修扩展预览种子42/43/44三场原生模拟全部completed。
- SDL2实际画面确认剑修/体修头像、两侧形象、金冠肉身及新增四兵种；金冠名牌、阴影与描边正常。魔修/符修图层离线合成及资源契约已检查，未声称实际GUI帧率测量。
- 所有非graphics兵种字段、非图形英雄字段与更换前逐项一致。两个仓库git diff --check通过。

证据：.codex/context-wuxia-expansion.json、wuxia-expansion-selection.png、wuxia-heroes-phases.png、wuxia-expansion-build-final.log、wuxia-expansion-gtest.log、wuxia-expansion-python-tests.log、wuxia-expansion-client-sword.log、wuxia-expanded-battles.jsonl。来源哈希与映射：engine/Mods/cultivation/wuxia-art.json。预览：scenarios/wuxia-art-preview.json及wuxia-heroes-preview.json。

已知非本任务问题：原障碍物青色背景、Dungeon音乐缺失提示仍存在。首次功能冒烟从项目根目录运行时路径失败，改为既有build/bin工作目录后通过。临时导出脚本插入位置在运行前检查发现并修正；透明技能动作经实际帧检查后替换，无空白帧进入交付。

2026-11-01 · Codex：移除角色金色描边并加入当前行动脚下青蓝光环。使用资源库既有20帧动画、15 FPS，增强版112×62画布、透明度3.2倍并上移12像素。CMake vcmiclient构建成功；全量38项Python测试通过，增强后3项资源测试再次通过；git diff --check通过。实机截图确认无金边、行动切换后光环改变角色，增强版光环明显可见。构建仍有原有库路径/macOS部署目标链接警告。移动跟随与死亡隐藏已按动画位置及alive状态实现；未单独测量帧耗时、未实机覆盖死亡。既有青色障碍物背景不属于本次修改。

2026-11-01 · Codex：开场卡顿调查。光环预载实测16ms，采样定位到SDLImageOptimizer::optimizeSurface逐像素SDL_GetRGBA。使用SDL alpha掩码替代不必要的完整颜色解码。8种像素格式524288组合与SDL参考一致，56张实际PNG裁切边界一致，独立扫描139.608→4.968ms。GUI后测光环预载9ms，角色≥10ms加载从384条降至1条（不同运行时长，只作辅助证据）。仅修改SDL2实际使用路径，SDL3后端未改动；图像美术无变化。临时CAnimation与marker计时日志已移除。工具：exec_command运行rg/sample/CMake/SDL测试；apply_patch修改优化器；日志见marker-*-client.log、marker-startup-sample.txt、alpha-mask-validation.log。

## 2026-11-01 · Codex：战斗场景验证

- 武侠资源测试：3项通过。
- 7种背景引用及PNG完整解码、800×556尺寸检查通过；所有现有场景地形覆盖。
- 实际客户端加载成功，新背景可见；障碍物青色矩形底异常另行记录，未归因于本次修改。
- 根仓库与engine的 git diff --check 通过。
- 原生战斗回归输出：
```text
............
----------------------------------------------------------------------
Ran 12 tests in 14.199s

OK

```

## 2026-11-01 · Codex：障碍物替换验证

- 沙地四种障碍完整覆盖；动画路径可解析，RGBA透明边缘验证通过。
- 仅覆盖animation字段，原占格参数未修改。
- 实机预览：原青色底块已消失，碎石透出地面。
- 武侠资源测试：3项通过；git diff --check通过。
- 原生回归：
```text
............
----------------------------------------------------------------------
Ran 12 tests in 13.691s

OK
```
- 范围：只替换沙地使用的四种障碍，其他原版障碍未作全面透明色验证。

## 2026-11-01 · Codex：四张生成地图

原图保存、基础/2倍纹理适配、九背景graphics引用检查通过。最终保持原地形池与随机过程，38项本地测试全部通过。先前扩大背景池导致冷却样本断言失败，已撤回该方案。2倍纹理需启用高清纹理并由引擎请求2倍资源；不声称已验证所有显示倍率。

```text
......................................
----------------------------------------------------------------------
Ran 38 tests in 16.746s

OK
```


## 2026-11-02 · Codex：移除战斗开场音效

删除 BattleInterface 开场音效播放与完成回调，直接解锁战斗并播放原有背景音乐。CMake vcmiclient 构建通过，38 项既有 Python 测试通过，engine git diff --check 通过。日志：`.codex/remove-battle-intro-build.log`、`.codex/remove-battle-intro-tests.log`。保留既有链接环境警告；未进行实际听音验证。

## 2026-11-02 · Codex：战斗 UI SVG 拆解与状态素材

交付目录：`art_assets/battle-ui-v1/`。包含总图、透明 HUD、40 个布局元素、37 项基础/状态素材、70 张 1×/2× 透明 PNG、3 份待安装的四帧资源描述，以及可交互拆解页。

本地验证：`build.py` 完成 SVG XML 与布局边界检查；`render.cjs` 验证全部 70 张 PNG 尺寸和透明通道；`verify.cjs` 使用本机 Chrome 检查素材链接、四态帧区别和透明切角、鼠标按下/悬停/选中、键盘取消、灵力不足/冷却禁用及恢复、HUD 切换，全部通过。截图见目录内 `preview.png`、`states-preview.png`、`interaction-preview.png`。

未修改引擎、Mod 或战斗规则，因此未执行与本次设计资产无关的 C++ 构建与模拟战斗测试。当前为可编辑设计素材，不是已安装的游戏 UI。接口依据和接入限制已放入拆解页：基础窗口比例、12 槽保留、肉身生命绑定、动态文案和重复防御入口等仍需实机实现。

## 2026-11-02 · Codex：战斗 UI 已接入客户端

- `cmake --build build --target vcmiclient -j 6` 通过，日志 `.codex/battle-ui-build.log`。链接器继续报告本机依赖搜索路径和 macOS 版本警告，未出现编译错误。
- `python3 -m unittest discover -s tests`：43 项通过，日志 `.codex/battle-ui-tests.log`。新增 5 项检查覆盖双倍分辨率资源、四态帧、实际底部点击区域互不重叠、六角格尺寸和中英文字键。最后文案调整后的专项测试见 `.codex/battle-ui-assets-final.log`。
- `git diff --check` 和 `git -C engine diff --check` 通过。
- 启动 `wuxia-art-preview.json` 与 `sword-storm.json`，通过原生窗口截图确认皮肤加载、12 槽横排、真实灵力、中文“结束行动”、队列阵营色及青玉格子。首轮发现底栏遮挡，改以 `fieldController->pos` 为锚点，第二轮截图确认两排分离。小箭头素材与跨回合重复高亮也已修正。
- 新主题资源与文字没有缺失加载日志；运行日志仍含 commander 资源与 fighting hero access 诊断，未在本次更改其机制。

限制：自动操作工具持续返回“客户端文件已变化，请重新获取状态”，重新绑定、刷新截图与重置会话后仍拒绝点击和按键，故不能声称实机按钮点击、快捷键施法已通过自动验证。服务端既有战斗回归测试通过，但不替代 GUI 点击测试。未对每一种窗口尺寸和弹窗作实机覆盖；布局按原生几何适配，弹窗没有重新换肤。

主题入口为 Mod 覆盖 `config/widgets/battleWindow2.json` 的 `jadeTheme`，原版未启用时保持原资源路径。安装脚本：`art_assets/battle-ui-v1/install.cjs`；资源清单：`engine/Mods/cultivation/battle-ui-art.json`。

## 2026-11-02 · Codex：修复新 UI 无法点击移动

根因：`BattleFieldController::isPixelInHex` 原先用 `CCELLSHD` 阴影图片做拾取；`SDLImageShared::isTransparent` 将 alpha < 128 视为透明。新半透明阴影的最大 alpha 实测为 82，可点击像素数为 0，因此鼠标无法命中普通六角格。这是换肤回归，先前仅验证尺寸的资源测试没有覆盖透明度契约。

修复：新增独立实心 `cultivation/ui/jade/hex-hit.png` 及 2× 版本，`cellHitMask` 专供点击判定；半透明 `cellShade` 仅供渲染。未启用主题时仍使用原生遮罩。新遮罩最大 alpha 255、可点击像素 1702，尺寸保持 44×56。素材导出器已同步，重新导出不会丢失修复。

本地验证：6 项 UI 资源测试通过，包括新增内部采样点可点击、外角不可点击、1×/2× 尺寸一致、显示层保留半透明的回归测试。客户端 CMake 编译通过；完整测试日志 `.codex/battle-ui-picking-tests.log`，构建日志 `.codex/battle-ui-picking-build.log`。当前运行的旧客户端仍持有旧图片与代码，必须退出并重开；未声称在旧进程完成实际移动验证。

## 2026-11-02 · Codex：提高行动网格对比度

行动范围使用深青色填充、深色外边和明亮青玉细边；鼠标所在格使用独立金色高亮图片与中心十字。同步调整移动范围预览颜色，保持六角格尺寸和独立实心拾取遮罩。导出器已生成 69 项原生素材及 2× 版本。

6 项资源测试通过（`.codex/battle-grid-contrast-tests.log`），客户端编译通过（`.codex/battle-grid-contrast-build.log`），两级仓库 diff 空白检查通过。沙地合成预览为 `art_assets/battle-ui-v1/grid-contrast-preview.png`，用于评估配色对比度，并非实机截图；未执行重启后的实机交互验证。完全退出并重开客户端生效。

## 2026-11-02 · Codex：水墨 HTML＋SVG 页面与组件

入口 `art_assets/battle-ui-v2/index.html`，组件画廊 `components.html`，完整矢量画面 `battle-ui.svg`。66 个组合元素、42 个基础组件状态、84 张 1×/2× 透明 PNG。独立场景底图无 UI，角色复用透明原素材。

本地浏览器验证通过移动、施法/取消、空槽、等待防御、弹层、对照与重置、1920/1280/768 宽度和下载路径。资源验证通过实际尺寸、透明外角、非空、五态差异；契约校验 0 warning；两份 ZIP CRC 通过。日志 `.codex/battle-ui-v2-tests.log`。修复透明头像嵌套 SVG 触发的超大 getBBox 响应区域，使用固定组件宽高并加回归断言。

这是 UI 原型与组件交付，尚未连接游戏引擎；没有运行或宣称完成游戏实机战斗验证。详细用法与复现见该目录 README.md。

2026-11-02 · Codex：用户确认 HTML 设计并要求正式拆组件。复核实际页面尺寸，修正有/空功法槽、双方英雄/当前单位状态条和反馈条的尺寸，增加独立实心六角拾取遮罩。交付 29 类、51 SVG 状态、102 PNG、66 组合映射；package.py 自动验证无烘焙文字、透明外角/非空、1×2×尺寸、五态差异、组合底板尺寸、遮罩中心 alpha255、ZIP CRC，通过。技能契约校验 0 warning。未重复运行浏览器 file:// 验证（此前工具协议策略拒绝），未改交互逻辑或游戏引擎。

2026-11-02 · Codex：古卷兵阵水墨 UI 原生接入完成。install.cjs 从批准 SVG 组件导出 91 项 1×/2×资源与四态按钮，12 个自定义法术图标；沙地换水墨背景。客户端调整纸面文字、队列、名牌与快捷槽颜色，保留原生布局、动作与独立拾取遮罩。撤退奔走人形、投降白旗独立绑定。右侧行动栏改为主题专属资源路径，避免旧核心资源覆盖。
验证：cmake --build build --target vcmiclient -j6 成功；python3 -m unittest discover -s tests -v 共 46 项通过（16.311s）；根目录与 engine 的 git diff --check 通过。原生窗口截图确认水墨背景、纸色面板、朱砂/青玉名牌与独立底栏图标。桌面输入工具持续拒绝按键（user changed app），未完成手动移动/等待自动输入验证；截图中战斗可正常推进，但不将观察到的推进归为工具输入成功。运行日志有既有 zvs 指挥官图片/翻译缺失；未发现新水墨路径加载失败。
工具记录：functions.exec/exec_command 读取源码、导出、编译、测试、启动专用场景；apply_patch 修改适配器、显示代码及文档；cua_repl 获取原生窗口截图，按键和 Raise 被状态校验拒绝。一次导出未带 NODE_PATH 导致 Sharp 模块未找到，使用既有 /tmp/battle-ui-authoring/node_modules 后成功；启动检查期间多实例日志交错，已终止重复实例并使用独立最终日志。

2026-11-02 · Codex：用户反馈按钮缺底纹。读取 install.cjs、组件技能与四项契约；使用既有 SVG 导出器增加暖纸底、干笔墨边、角纹、纸纹、叠层阴影以及四态配色。普通/圆形按钮、功法槽、行动栏、翻页控件同步导出 1×/2×；防御印保持不变。Sharp 渲染原生四态预览并通过 view_image 检查。8 项已有资源测试全部通过；未改 C++ 或点击几何，不需要重新编译。未中断用户运行中的战斗，重启加载新纹理。sequential-thinking、shrimp、code-index 工具未提供，使用直接分析、rg 和既有本地测试。

2026-11-02 · Codex：按用户四份提示词重新生成四张地面细节丰富的背景，替换过度空白版。原图与提示词位于 art_assets/battlefields，运行素材导出 800×556 / 1600×1112，哈希和源尺寸更新 battlefield-art.json；水墨 UI 导出器的沙地来源改读新版 golden-desert，避免下次导出回退旧城墙构图。BattleHero 仅在修仙英雄有 commander 时不提交场边英雄/旗帜渲染，保持 tick 和施法时序。wuxia-art-preview 原双方 spells=[]、mana=0，因此空槽不是层级问题；补充剑修三功法、体修震地和150灵力，不修改通用无功法英雄规则。
验证：C++ 编译通过（首次私有 commander 访问编译失败，改用现有 getCommander 接口后通过）；46 项本地测试通过；根目录和 engine diff --check 通过。仅使用 python3 simulate.py --play --scenario scenarios/wuxia-art-preview.json 启动战斗模拟器，未启动主游戏入口。CUA 读取实际画面确认新沙地、场边无重复英雄/旗帜、体修震地图标出现；未发送按键，未宣称功法释放经过实机操作验证。生成图直接可见，其他三种背景做生成图视觉检查及双分辨率导出，未分别启动三场战斗。

2026-11-02 · Codex：按实机反馈加粗古刻象形图标，SVG 主线由2.25增至3.6，剑/盾/卷轴/奔走/设置改连续曲线，原生常规图标27→29px。按钮改温润青玉哑光色差、连续圆角及浅浮雕边，去除锯齿纸边、角花、横纹；防御保留朱砂。同步 build.py、组件SVG、HTML、106 PNG、ZIP与原生91项资源；原生四态预览 native-mineral-buttons-preview.png 经视觉检查，8项已有资源测试通过（0.022s）。只更新素材，无C++改动，不需重新编译，未启动主游戏或中断正在进行的战斗。

2026-11-03 · Codex：从 assets_browser/roots.json 定位用户购买Y700和U0088，审阅成品HUD/组件及75张技能图标联系表。应用page-generator，继承已批准战斗策划，image_gen使用Y700两参考图、U0088联系表与当前游戏截图生成新探索稿，保存提示词/PNG/来源清单。未替换游戏。图为参考重绘，不是原始素材拼装；撤退仍是旗帜，雷电/御剑图需在制作时区分；示意人物数字不可作为引擎数据。无代码变更，无需编译测试。一次apply_patch未逐行加+导致失败，已修正后写入。

2026-11-03 · Codex：按用户拒绝生成式概念图的反馈，创建 art_assets/battle-ui-v3/index.html + battle-demo.svg，直接组装29份原始资源（Y700/U0088/已有背景角色），附独立来源素材库和离线交互。SHA256来源一致、XML及JS语法检查通过；CUA经localhost验证功法选择、弹层、素材页切换；页面状态曾变化导致关闭弹层定位超时，重新观察后继续；最后标签已关闭，未强行重开。无游戏改动。

2026-11-03 · Codex：demo字体改为用户提供的苍穹/古宋；构建器添加显式文字语义类，HTML菜单标题同步。临时venv安装fonttools/brotli/Pillow，WOFF2子集约672K/87K，内嵌HTML与SVG。重建成功，JS语法通过；CUA实际截图与computedStyle确认标题/菜单Cangqiong、反馈/说明Gusong。document.fonts在只读浏览器接口不可遍历，改用可见DOM样式与截图验证。未安装系统字体、未修改游戏。

2026-11-03 · Codex：按用户要求将苍穹标题/菜单字体替换为 No.39 上首至尊书法体，保留古宋正文；重建内嵌WOFF2的HTML/SVG与字体清单，验证旧字体引用已移除、两字体映射与SVG解析通过。

## 2026-11-03 · Codex：Y700 原生战斗界面接入
将已批准 HTML/SVG 的购买素材接入原生 UI：91 项双分辨率素材、12 个 U0088 技能图、至尊/古宋完整字体。复用原有按钮事件、动画资源入口和六边格点击蒙版；横排功法栏调整为60像素，增加功法名称。原生固定战场布局仍采用两侧信息栏，并非网页布局逐像素复刻。
工具：exec_command/rg 检索客户端与配置，读取 engine/AGENTS.md；apply_patch 创建 install.cjs，Python定点修改客户端显示代码；NODE_PATH=/tmp/battle-ui-authoring/node_modules node art_assets/battle-ui-v3/install.cjs 导出；CMake本地编译；unittest本地回归；CUA读取实机截图。sequential-thinking、shrimp-task-manager、code-index 本会话未提供，采用内置分析与rg。
验收：CMake vcmiclient编译成功；46项测试通过，最终尺寸调整后8项皮肤测试重跑通过；根仓库与engine的diff --check通过；字体SHA256与源文件一致。仅以 simulate.py --play --scenario scenarios/wuxia-art-preview.json 启动战斗模拟器，CUA确认笔刷按钮、彩绘图标、字体及完整功法名称。未执行手动施法/移动操作验证。既有SDK链接警告仍存在。


2026-11-03 · Codex：修复底栏按钮透明状态叠绘。EventDispatcher/CButton 的外部松开取消正常；ButtonBase 将文字偏移1px后仅重绘自身，半透明笔刷无法覆盖上一帧。BattleWindow 在 jadeTheme 下对直接子 CButton 启用既有 setRedrawParent(true)，恢复背景后重画状态。保留两种字体、18号字号、y=-4标签偏移及所有点击回调。
验证：cmake --build build --target vcmiclient -j 6 成功；现有 test_battle_ui_assets.py 11项通过（1.909s）；根目录/engine git diff --check通过。日志 .codex/button-redraw-build.log、button-redraw-tests.log。CUA读取当前旧版原生窗口确认叠字，未中断当前战斗；新代码需重启模拟器生效，尚未完成新版鼠标交互验收。
工具留痕：functions.exec/exec_command 使用rg/sed读取按钮、输入派发、父级重绘、配置及现有测试；apply_patch修改BattleWindow与上下文/审查记录；write_stdin确认构建/测试退出0；cua_repl rewriteDocumentation/getApp/getScreenshot只读检查现有窗口；Python/Pillow核对按钮半透明像素和app可执行路径。sequential-thinking/shrimp/code-index不可用，采用内置分析与rg；无网络搜索，无CI，无远程写入。


2026-11-03 · Codex：行动六边格接缝修复。rg/sed核对 BattleFieldController 的44列距/42行距/22错位以及 BattleStacksController 站位；旧贴图内缩1px且V41导致顶点不共边。apply_patch在现有v3安装器加入六种资源统一顶点，Sharp直接生成1×/2×/3×，保留原生略拉长的网格，不改变角色站位。新增现有unittest用例验证实际PNG平铺共边与三格交点，无透明裂缝/点击盲区；12项通过（1.853s）。exec_command运行安装器、测试，write_stdin确认退出0；Sharp合成对照并由view_image检查右侧接缝消失。更新README、上下文和审查报告。sequential-thinking/shrimp/code-index不可用，采用内置分析/rg。无C++变更、无CI、无远程写入。未重启当前战斗，贴图缓存需重启模拟器刷新，未将合成图称为实机验证。


# Y700 其余战斗窗口审查
2026-11-03 · Codex

任务：本地 GinChow/battle_hero3 战斗模拟器其余 UI 使用 Y700。保留任务开始前已有的未提交修改，不推送远程。

实现：扩展现有 Sharp 安装器，沿用 VCMI 原生 PNG/动画JSON/控件JSON；新增设置全页签、大小功法簿、单位详情、通用弹窗、结算资源。字体与战斗行为保留。额外 C++ 修改仅为水墨功法簿颜色/旧影片控制、结算图案和通用边框末段裁切。

证据：
- `.codex/context-scan-y700-windows.json`：调用入口、尺寸、优先级和风险。
- `specs/cultivation-battle-ui-v3/window-extension.md`：范围与验收契约。
- `.codex/y700-windows-export.log`：安装器成功导出，清单共264项，原始来源写入sourceFiles。
- `.codex/y700-windows-build.log`：vcmiclient构建成功；仅已有依赖搜索路径、重复链接与macOS部署版本警告。
- `.codex/y700-windows-python-tests.log`：55项通过，20.221秒，含真实本地原生战斗烟测与统计/预算功能测试。
- `.codex/y700-windows-resource-tests.log`：最终按钮尺寸修订后16项通过，2.133秒；新增页签选中区域检查后，最终完整套件包含17项UI测试且全部通过，检查1×/2×/3×、四态差异、勾选状态、按钮文案与回调、书内图标、原生尺寸。
- `node --check art_assets/battle-ui-v3/install.cjs` 与根目录/engine `git diff --check` 通过。
- `window-assets-preview.png`：直接从导出文件合成的底板/控件检查图；已检查图片内容，无生成式重绘。

实机：通过CUA在新客户端战场打开设置战斗页，确认旧棕色设置板、金色菜单按钮已替换；发现窄角片导致末段拼接越界后修复CMessage裁切并重编译。此后CUA报告界面变化并连续超时，重连/重启本次验证进程后仍无法恢复可靠输入；未把尝试写成验收通过。最终客户端已在全部资源修订后重新启动。

限制：常规/冒险设置、子窗口、大小功法簿、单位详情和结算已接入且资源/构建检查通过，但未完成各自的实际点击验收；边框修复后的截图复核也待完成。原有运行日志另有Dungeon音乐缺失；此前打开单位相关界面还记录了原有 commander 的zvs资源/本地化缺失，与本次Y700文件无关。

结论：代码与资源检查通过，实机验收部分完成。技术评分92，范围匹配90，综合88；保留明确验证限制，不宣称全页面实机通过。未接入CI，未生成PR或推送。


## 2026-11-03 · Codex：区分当前与悬停行动范围
当前范围保留青绿色实线，悬停范围改紫色填充/浅紫内侧虚线，复用 install.cjs 导出1×/2×/3×。不修改移动规则及点击遮罩。四种战场背景按引擎顺序合成并经 view_image 检查，重叠区域虚线仍清晰。
本地验证：55项既有测试通过（19.793s，含17项UI资源测试、原生烟测、功能测试）；node --check、根目录和engine diff --check通过。完整输出：.codex/movement-range-tests.log，导出：.codex/movement-range-export.log；审查：.codex/review-movement-range-colors.md。无需C++编译。未重启当前战斗，实机悬停效果待重启后加载，不将合成预览称为实机截图。
工具与阶段：functions.exec发现sequential-thinking/shrimp/code-index不可用，改用内置分析与rg；exec_command读取引擎绘制、安装器及测试，apply_patch更新安装器/上下文/README/审查；exec_command运行既有Sharp导出器、Pillow合成检查图及unittest；write_stdin确认进程，view_image检查合成图。一次读取不存在的tests/test_simulate.py返回错误，随后列出tests使用真实测试入口。上下文与规划记录于context-scan-movement-range-colors.json。全部验证在本地，无CI或远程写入。


## 2026-11-03 · Codex：行动范围从叠色改为区域轮廓
用户截图证明上一版紫色填充/逐格虚线在大范围重叠时仍不清晰。BattleFieldController现只在主题下为悬停角色绘制整片范围的外露边（含战场边缘、障碍空洞），内部透明，保留当前角色青绿色填充；悬停自己不重复描边。安装器生成六种边线的三种密度素材，并撤回上一版紫色逐格填充定义。
验证：CMake vcmiclient构建通过；55项既有测试通过（19.444秒）；18张PNG检查及165个格子内部像素不变检查通过；node --check与根目录/engine diff --check通过。构建仍有既有依赖路径和SDK版本警告。日志为movement-outline-{export,build,tests,visual-check}.log；合成图movement-outline-preview.jpg；审查review-movement-outline.md。未重启用户当前战斗，未将合成图称为新版实机验收。
工具留痕：functions.exec/exec_command通过rg/sed读取引擎、Canvas、邻接函数及安装器；一次读取engine/client/render/Canvas.h不存在，使用rg定位SDL后端头文件；apply_patch更新控制器、安装器、README、上下文和审查；exec_command运行既有Sharp安装器、CMake、unittest、临时Pillow像素验证；write_stdin收集退出0；view_image检查合成预览；cua_repl.getState只读获取应用清单确认模拟器仍运行。sequential-thinking、shrimp-task-manager、code-index仍未提供，使用内置分析/rg和本地计划。无CI，无远程写入。


## 2026-11-03 · Codex：按用户要求回退轮廓并改红色
精确撤回上一轮整片外轮廓和悬停自身例外，恢复逐格填充/内侧虚线，悬停改朱红#cc4b43（.38）、深红边框#923d36、浅红虚线#ffb5a7，当前青绿色不变。移除六种边线的18张PNG及清单条目；安装器重新导出264项，其他已有改动保留。
验证：CMake vcmiclient成功；55项既有本地测试通过（18.962秒，含资源/原生烟测/功能）；三种密度颜色、透明度、尺寸及旧轮廓清理检查通过；node --check和两个仓库diff --check通过。保留既有链接警告。view_image已检查三栏合成预览，未重启用户当前战斗，未宣称新版实机验证通过。详见review-movement-red.md及movement-red-{export,build,tests}.log。
工具留痕：exec_command用rg/sed复核待回退位置；apply_patch精确回退控制器、修改生成源和README/上下文/审查；Python仅清理上一轮生成的指定PNG和清单项；exec_command运行既有安装器、CMake、unittest及临时像素检查/合成；write_stdin收集退出0；view_image检查预览。sequential-thinking/shrimp-task-manager/code-index未提供，沿用内置分析、rg和本地计划。无网络、无CI、无远程写入。


## 2026-11-03 · Codex：当前范围加深并偏蓝
用户要求青绿色往蓝色调深；install.cjs的CCELLSHD从#648477/.34改为#286a9b/.46，边框改#23577d。朱红悬停范围保持不变，三种密度SHA256校验一致。复用既有安装器导出1×/2×/3×，更新README。
验证：17项既有资源测试通过（1.743秒），node --check与根目录/engine diff --check通过；view_image检查蓝/红/重叠合成预览movement-blue-preview.png。仅资源调色，无C++变更，无需编译或重复完整战斗逻辑测试。未重启当前战斗，重启后加载新贴图；合成预览不是实机截图。
留痕：exec_command读取安装器/README/测试、记录悬停哈希、导出、执行测试及哈希检查；apply_patch修改颜色与上下文；Pillow合成预览，view_image目视检查；write_stdin确认退出0。sequential-thinking/shrimp/code-index未提供，采用内置分析与本地工具。日志movement-blue-{export,tests}.log；上下文context-scan-movement-blue.json。无CI，无远程写入。


## 2026-11-03 · Codex：当前范围网格加粗并修复外围裁边
旧描边位于贴图边界，外围被裁去半边；新增48×60透明留边的逐格蓝色描边，线宽2.2逻辑像素。BattleFieldController在既有范围判断中收集格子，全部填色/基础网格完成后叠绘描边，保持44×56点击几何。蓝色填充及红色悬停六份PNG SHA256保持不变；stackRange关闭时不描边。
验证：CMake vcmiclient成功；55项既有本地测试通过（20.032秒）；node --check和两个仓库diff --check通过。三个密度外围有效线宽约2.2px，共边约2.34–2.38px，差异小于0.2逻辑像素。合成前后对比active-border-preview.png经view_image检查；未重启用户战斗，不宣称实机验证完成。日志active-border-{build,export,tests,pixels}.log，审查review-active-border.md。
工具：exec_command以rg/sed读取安装器、控制器、README及测试；apply_patch更新描边资源定义、C++加载/绘制、README和上下文/审查；exec_command运行既有Sharp导出、CMake、unittest、哈希校验及临时Pillow测量/合成；write_stdin确认退出0；view_image查看对比。sequential-thinking/shrimp/code-index未提供，采用内置分析、rg和本地计划。仅保留既有链接警告，无CI，无远程写入。


## 2026-11-03 · Codex：蓝色描边减细至1.5px
按用户反馈将hex-active-border从2.2改为1.5逻辑像素，保留2px透明留边及填充后叠绘，避免回到外围裁细问题。蓝色填充、朱红悬停及引擎逻辑不变，既有安装器同步三种密度。
验证：17项既有资源测试通过（2.012秒）；三种密度实际外围有效宽度1.498/1.502/1.501逻辑像素；尺寸与透明中心通过；node --check、两个仓库diff --check通过。资源变更无需重编译，重启模拟器加载；未执行新版实机验收。
工具留痕：exec_command以rg读取定义、执行既有Sharp导出器/资源测试/像素检查；apply_patch调整线宽、README及上下文；write_stdin确认退出0。sequential-thinking/shrimp/code-index未提供，使用内置分析和本地工具。日志active-border-light-{export,tests,pixels}.log。无CI，无远程写入。
## 2026-11-03 · Codex：2倍紧凑人物动画

人物素材离线裁剪、逻辑偏移恢复、SDL2人物缓存上限2倍、按需描边已完成；显示大小、脚底锚点、动作顺序和100%速度保持原配置。vcmiclient构建通过，56项Python、116项战斗专项及216组实际引擎像素对照通过。实机同场景角色预热约23.16s→1.76–2.01s，全进程sample footprint约2.4G→1.5G；TRACE无3倍人物帧，施法/受伤/死亡后无新增人物PNG读取。

扩展全量gtest为1114/1127通过，13项伤害/治疗规则测试失败；本轮未修改对应规则或重建该测试程序，详细失败与限制见`.codex/review-animation-compact.md`。未做严格相同动作帧时间录制，截图FPS不能作为稳定帧率结论。该紧凑资源需配套本项目更新后的SDL2客户端。无CI。

## 2026-11-03 · Codex：继续减少常驻内存

完成非常用动作当前+2帧缓存、TTF源字节共享、纯战斗跳过冒险地形预加载。vcmiclient构建通过；56项项目测试、116项战斗gtest、实际引擎帧释放/源布局回归和216组像素对照通过。完整日志`.codex/memory-residency-{build-final,tests,gtest,native-test}.log`。

同场景physical footprint此前1.5G，本轮一次vmmap为954.3MiB，复测120.15秒在951.67–1018.30MiB之间，末次973.60MiB；14支部队预热0.60–0.64秒。同一字体源由3次读取变1次。68次动作起始准备最慢9.985ms，后续窗口最慢7.933ms；仍有同步解码成本，不等于完整帧耗时，不保证120FPS。未改变100%动画速度或画面尺寸。采样含玩家等待，未宣称连续压力测试；普通冒险入口条件经过代码检查，未做冒险UI回归。详见`.codex/review-memory-residency.md`及`memory-residency-repeat-results.json`。无CI、无远程提交。


## 英雄技能特效（2026-11-04 · Codex）

从指定两个美术资源库选用素材，已接入11项主动技能与符阵灼烧，15段动画278逻辑帧，1×/2×/3×共834张透明PNG。现有原生动画与Lua回调承载，不需要重新编译。

- 全量测试：`/Users/jin/.pyenv/versions/3.12.12/bin/python3 -m unittest discover -s tests -v`；60项，21.634秒，OK。输出：[all-tests.log](.codex/skill-vfx/all-tests.log)。
- Lua特例：瞬移/分身/召唤落点、邪风实际友军、创建失败与AI预估不发纯视觉包；已保留预估中的数值变更。
- 原生功能：`simulate.py --scenario scenarios/demon-vs-talisman.json --output .codex/skill-vfx/native-demon-talisman --count 3 --seed 42 --rounds 60`；三场完成，魔血12、雷符12、符兵6、尸傀3、邪风1次，无新增动画包错误。
- 配置一致性：剔除视觉字段后12项法术配置与安装前备份完全相同。
- 实机：独立测试窗口已看到七星符阵展开和七格小阵驻留；没有逐项手动验收所有技能。
- 发现并修复：AI预估不接收BattleAnimationPlayed，五处回调现用已有describeChanges判断。
- 日志遗留非本批路径问题：地图兼容警告、Dungeon音乐和zvs指挥官图标/翻译缺失。
- `git diff --check`通过；未提交、未推送；保留既有工作区修改。

预览和来源：[特效说明](art_assets/skill-effects/README.md)；完整审查：[review-report.md](.codex/skill-vfx/review-report.md)。

## 英雄施法动作（2026-11-04 · Codex）

修复隐藏场边英雄仍接收施法动画的问题，四宗真实肉身现在复用 CastAnimation 与已有 skill01。无目标技能的目标格回退修复为写入成员。客户端构建通过，61 项本地测试通过（22.842 秒），含四宗三方向动作帧、三种密度文件与非静止图像检查；根目录和 engine diff --check 通过。日志位于 `.codex/hero-cast-{build,all-tests,assets-tests}.log`。

独立新客户端观察到符阵生效和后续行动状态，未捕获施法中间帧，未逐项验收全部技能时序。审查与限制见 `.codex/hero-cast-review.md`。运行中的旧客户端需重启。

## 英雄技能网页预演（2026-11-04 · Codex）

`art_assets/skill-preview/`完成四宗、11项技能的本地交互预演，地址`http://127.0.0.1:4180/`。2项Python素材测试与2项Node时间轴测试通过；浏览器逐项切换全部技能和拖动时间轴通过，实见施法帧、剑光多目标、邪风友军落点及七格符阵。播放、暂停、重播和图层切换正常。已修复初始素材请求过多和切换后的负时间帧问题。详情见`.codex/skill-web-preview/review-report.md`。仅视觉模拟；召唤单位为有标注的位置示意，没有原生战斗结算；未发布到外网。


2026-11-04 · Codex：用户指定HUOSHAN_TTA_API_KEY后单项生成成功，复用原CLI并发2完成剩余11段。prepare.py保留原件，调整边缘静音/峰值/淡入淡出，纠正固定阈值误裁轻柔尾音的问题。网页Web Audio同步、独立试听、音量/静音/暂停/切换已完成；原生12项sounds.cast注册，同批WAV三处字节一致。66项Python和3项Node测试通过。CUA旧绑定报browser.user不可用，重置REPL后恢复标签页2；一次PNG加载失败后并发降3并单次重试恢复。11技能解码/调度、暂停0声源、独立试听1声源、符阵2事件验证通过。未逐技能录制原生音频输出。ZIP约1.85MB，无CI、无外网发布、无提交推送。详情见 .codex/skill-audio/review-report.md。


2026-11-04 · Codex：音效提示词编辑已完成，12项完整prompt、浏览器草稿、SeedAudio重生成、进度及失败提示、历史版本回退接入4180本地服务。71项Python测试通过（23.719秒），3项Node时间轴测试通过；旧URL后缀断言适配版本参数后通过。CUA真实修改雷符并生成1.26秒版本，试听后恢复原1.23秒版本，原WAV哈希一致，新版本保留；触阵音独立编辑/试听通过。详情见 `.codex/skill-audio/editor-review.md`，完整日志editor-all-tests.log和editor-timeline-tests.log。无CI或外网发布。


2026-11-04 · Codex：修复网页受击0.15秒窗口与全局时钟错相位，目标6帧从命中起按15FPS播放一次共0.4秒；辅助技能不触发敌军受击。5项Node和2项Python素材测试通过，语法与diff检查通过；CUA魔血0.80秒受击、1.20秒恢复，控制台无错误。详见.codex/skill-web-preview/hit-review.md。仅网页改动，无CI。


2026-11-04 · Codex：华丽版网页技能预演完成。A16库筛选384项后选用24组1106帧，11技能分层编排、原版切换、素材来源展示、音效编辑保留。72项Python完整测试与7项Node测试通过，最终素材参数复测3项资源测试/7项Node；CUA逐项加载拖动11技能及原版切换、同步音频/暂停验证通过，无控制台错误。仅网页更新，原生仍为旧版；详见.codex/skill-vfx-rich/review-report.md。

2026-11-05 · Codex：按用户示例完成12项 `[开始s: 结束s]` 音效prompt并实际重生成。新音轨保留施法零点和段间静音，万剑三波目标时间为0.49/1.04/1.54秒，符阵触阵独立；版本回退恢复对应播放起点。85项Python完整测试、生成后21项音效测试及8项Node通过，CUA逐项播放和编辑还原验证通过。当前输出1.85–3.60秒，三处WAV一致，旧版本保留。SeedAudio时间遵循仍有偏差，未宣称逐帧或原生听感验收；证据见 `.codex/skill-audio-timed/review-report.md`。本地4180服务运行中，无CI或外网发布。

2026-11-05 · Codex：按用户新反馈，取消上述逐波时间要求，12项prompt现在只写2–3个宽阶段，重点说明开头与收尾，万剑中段合并为连续剑雨。用简化prompt重生成12项全部成功，原时长/播放起点及旧版本保留。21项音效测试通过（1.841秒），安装/提示词一致性/ZIP校验通过；CUA抽查万剑、分身与触阵成功，原标签页已刷新。详见 `.codex/skill-audio-simple/review-report.md`，不宣称逐帧或主观听感验证。

2026-11-05 · Codex：已将当前技能特效展示工作流与最新音效Prompt写作规则整理为SKILL_VFX_AUDIO_WORKFLOW.md。引用存在性、代码围栏、实际示例和资源数量核对通过，独立审查通过。仅文档，无音效生成、素材导出或业务逻辑变更。

2026-11-12 · Codex：大地图/城镇资源静态预览已生成，实际 file:// 打开通过。1647条记录、1870个独立资源、6779张PNG，解码失败0；六项原图已看图确认。四宗按原版坐标与z叠放，18保留档位去除互斥低档后同时显示12层；卡片筛选、分组播放、附图、悬停、320px窄屏通过，最终控制台无错误。7项标准库unittest通过；指定pytest命令因环境缺少pytest无法启动，未安装依赖。完整日志与截图见art_assets/adventure-town/preview/check/，审查见.codex/adventure-town-preview/review-report.md。未改原版资源或engine，未提交。

2026-11-13 · Codex：预览已按v0.3设计目录重组为九页签，351项（建筑37、资源9、地物70、地形道路4、英雄部队63、界面158、不做10），制作项改绘251/新做90；旧1647行原图库保留。生成7269张PNG、1890资源、0解码失败。12项标准库unittest及node --check通过；实际file://浏览、跨页搜索/双筛选、资源指定帧、仙宫悬停与新设计详情、320px无横向溢出、控制台为空均通过。三截图与完整日志见art_assets/adventure-town/preview/check/。源码确认可动态扩展九资源，陨铁须避免默认随机资源投放，未做原生运行验证。独立审查P2修复后复审通过，报告.codex/adventure-town-preview-v03/review-report.md。只读设计文档/engine/原版资源，未安装依赖或提交。

2026-11-16 · Claude：主菜单与胜负结算音乐替换。Meowa `music-run --output-mode pro` 生成主菜单曲 1 首（162.6 秒），`sound-run --variants` 生成胜利（7 秒）、失败（8 秒）短曲各 3 个变体；按分段音量包络选用连贯下行收尾的 01 版，02/03 中段有静音空档未选。ffmpeg 增益加限幅处理，复测：Win Battle -15.1 LUFS / 峰值 -2.0 dBFS，LoseCombat -15.7 / -2.0，MainMenu -14.0 / -2.3（结尾 8 秒淡出至静音）；处理后包络形状保持。三文件放入 `engine/Mods/cultivation/Content/Music/`。实机启动一边倒验证场景：退出战斗后日志显示 `loading ./Mods/cultivation/Content/Music/MainMenu.mp3`，主菜单覆盖生效；资源扫描中 WIN BATTLE、LOSECOMBAT 与已生效的 MAINMENU 同样各被发现 2 次（原版+模组覆盖），仅原版资源为 1 次。自动战斗按键未能经桌面自动化送达，结算画面的实际播放未实机触发；也未做主观听感验收。无 CI、无提交。

2026-11-16 · Claude：菜单、结算与整局结束音乐换为用户自行生成的 Suno/Mureka 版本，共 7 首，替换此前的 Meowa 版 3 首并新增 4 首。原件在 `audio_assets/menu_result_v2/source/`。

- 选曲前按 0.5 秒（短曲）或 4 秒（长曲）分段统计 RMS 包络，所有曲目中段都没有静音空档。
- 结尾按 0.1 秒精度检查：`道消`（尾部 -23 dB）和 `宗门大捷`（尾部 -35 dB）尾音被截断，分别加 1.75 秒和 1.9 秒淡出；`遁走`、`山门倾` 裁掉尾部静音；其余曲目本身已自然收尾，只加了极短的防爆音淡出。
- ffmpeg 增益加 alimiter 处理后复测：MainMenu -14.1 LUFS / -1.0 dBTP，Win Scenario -14.0 / -2.5，Win Battle -15.0 / -2.8，LoseCombat -15.0 / -4.7，Retreat Battle -15.0 / -3.5，Surrender Battle -15.0 / -4.8，UltimateLose -15.1 / -2.0。
- 7 个文件经 cmp 校验与 processed 副本一致，已放入 `engine/Mods/cultivation/Content/Music/`。
- 实机启动一边倒验证场景，客户端日志中 MAINMENU、WIN BATTLE、LOSECOMBAT、RETREAT BATTLE、SURRENDER BATTLE、WIN SCENARIO、ULTIMATELOSE 各被发现 2 次（原版加模组覆盖）；作为对照，未替换的 LOSECASTLE 只被发现 1 次。

未实机触发各结算画面的实际播放，也未做主观听感验收。无 CI、无提交。

2026-11-16 · Claude：战斗胜利结算改为随机播放两首曲子之一。

- 引擎改动：`CMusicHandler` 把所有 `MUSIC/Win Battle*` 资源收进 `win-battle` 集合，SDL2 和 SDL3 两个后端都已修改；`BattleResultWindow` 普通胜利时调用 `playMusicFromSet("win-battle", false, true)`。
- 模组文件：`Win Battle.mp3` 对应 `战斗胜利_1`（9.06 秒），`Win Battle 2.mp3` 对应 `战斗胜利_2`（6.51 秒），两者经 cmp 校验与 processed 副本一致。
- `cmake --build build --target vcmiclient` 编译通过，只有既有的链接警告。
- 实机运行，客户端日志显示：
  - `Found music file MUSIC/WIN BATTLE` 两次（原版加模组覆盖），`MUSIC/WIN BATTLE 2` 一次。
  - 战斗胜利后出现 `Loading music file MUSIC/Win Battle` 和 `Playing music file MUSIC/Win Battle`。路径前缀为大写 `MUSIC/`，说明这首是从集合中选出的；写死路径时日志里是 `Music/`。
  - 结算后回到主菜单，正常播放 `Music/MainMenu`。

本次只观察到一次胜利，抽到 Win Battle。随机选曲沿用战斗背景音乐已在使用的 `RandomGeneratorUtil::nextItem`，没有通过多次胜利统计验证两首都会被抽到。引擎改动未提交，无 CI。

2026-11-16 · Claude：音乐拆成独立模组 `cultivation-audio`。

起因：用 `HOME=build/town-preview-home` 启动时，该 HOME 的预设没有启用 `cultivation`，日志里 MAINMENU 只被发现 1 次，播放的是原版主菜单曲。

改动：
- `engine/Mods/cultivation-audio/`：mod.json 类型为 Music，设置 keepDisabled；`cultivation` 的 `Content/Music/` 全部 13 个文件和 `Content/Sounds/BATTLE00~07.wav` 移入。技能音效 `Sounds/cultivation/skills` 留在原模组。
- `clientapp/EntryPoint.cpp`：`--battle-scenario` 的强制模组列表加入 `cultivation-audio`。
- 预览 HOME 的 `modSettings.json` 预设加入 `cultivation-audio`，改前备份在会话草稿目录。
- `cmake --build build --target vcmiclient` 编译通过。

实机验证：
- 预览方式（`HOME=build/town-preview-home ... vcmiclient --nointro`）：日志加载了 `Mods/cultivation-audio/mod.json`；MAINMENU、WIN BATTLE、LOSECOMBAT、RETREAT BATTLE、SURRENDER BATTLE、WIN SCENARIO、ULTIMATELOSE、COMBAT01 各被发现 2 次，WIN BATTLE 2 被发现 1 次；主菜单播放的是 `Mods/cultivation-audio/Content/Music/MainMenu.mp3`。
- 战斗场景方式（`simulate.py --play`）：同样加载了新模组，战斗曲 COMBAT02 从 `cultivation-audio` 读取。

开场音效的加载不写日志，没有直接证据，靠与音乐同一套资源覆盖机制推断应已生效。无 CI、无提交。

2026-11-17 · Claude：大地图音乐替换（九种地形、敌方回合三首、体修山门城镇）。

- 原件：用户按提示词文档「第二批」生成的 13 首，复制到 `audio_assets/map_bgm_v1/source/`。
- 处理前检查：逐秒测量结尾音量，发现 `荒原古垒`（202–211 秒）、`敌宗异动2`（168 秒后）、`敌宗异动3`（178 秒后）在曲子收尾、静音之后又冒出一段声音，后两首的残段是被直接截断的，判断为生成残段，一并裁掉。`西域驼铃` 结尾后有约 1.6 秒的小声残响，也裁掉了。
- 处理：按截止点裁剪，开头 0.05 秒淡入、末尾 1.5 秒淡出，增益到 -14 LUFS，`alimiter=limit=0.79:level=0`，再转为 44.1 kHz、双声道、256 kbps MP3。
  - 第一次导出没有关闭 alimiter 默认的自动电平补偿，成品偏高到 -12 LUFS；ffmpeg 在 while 循环中还读走了 here-doc 输入，导致一半文件名被截断。加上 `level=0` 和 `-nostdin` 后重新导出。
- 复测：13 首成品响度为 -14.0 到 -14.2 LUFS，真峰值在 -3.1 到 -0.6 dBFS 之间。
- 安装：复制到 `engine/Mods/cultivation-audio/Content/Music/`，mod.json 的说明同步更新。
- 实机（`HOME=build/town-preview-home ... vcmiclient --nointro`）：Dirt、Grass、Sand、Snow、Swamp、Rough、Lava、Water、Underground、AITheme0/1/2、CstleTown 在日志里各被发现 2 次（原版加模组覆盖），主菜单从 `Mods/cultivation-audio` 读取。

未验证：没有进入大地图实际触发地形切换、敌方回合和进城，日志里没有这些曲目的播放记录；没有做主观听感验收。启动前的 `pkill -f vcmiclient` 关掉了一个正在运行的客户端，那个客户端用的也是预览 HOME，当时正在播放 `MUSIC/Snow`。无 CI、无提交。

2026-11-17 · Claude：验证 SDL3 后端和自定义着色器（为大地图特效做准备）。

- 构建：另开 `build-sdl3`，原 `build` 不动。用同一个 conan toolchain，加 `-DENABLE_SDL3=ON`，关掉测试、启动器、编辑器和大厅。`cmake --build build-sdl3 --target vcmiclient -j 10` 成功，没有编译错误，只有原来就有的链接搜索路径警告（日志 `.codex/sdl3-build.log`）。SDL 版本 3.4.14（conan）。工作区里未提交的 `clientsdl3/render/RenderHandler.cpp` 修改是第一次编译，通过。
- 实机：把 `build/town-preview-home` 复制成 `build/sdl3-preview-home`，原预览 HOME 不动。主菜单按 l、s、Return 载入存档「倒转世界(可以结盟) 2026-11-17 1/Autosave-111」。
  - 默认驱动：SDL3 选的是 `metal`。主菜单、读档、大地图都正常，性能叠加层显示 118–120 FPS。日志 `.codex/sdl3-run-metal.log`。
  - 设成 `video.driver = "gpu"`（窗口模式 1366×800）：日志出现 `Created renderer gpu`、`GPU rendering enabled, using driver 'gpu'`。大地图的水墨地形、秋林、山、水面和物件显示正常，120 FPS。截图 `.codex/sdl3-shader-probe/out/game-gpu.png`，日志 `.codex/sdl3-run-gpu.log`。
- 着色器探针：`.codex/sdl3-shader-probe/probe.c` 是独立小程序，不改引擎。gpu 渲染器底层的 GPU 设备是 metal，支持 MSL 着色器。三项检查全部通过：运行时编译 MSL 片元着色器；用 `SDL_SetGPURenderStateFragmentUniforms` 传入时间参数；用 `sampler_bindings` 额外绑定一张噪声贴图。用真实的秋林和水面素材画出了风吹树冠和水中倒影（`out/contact.png`、`out/wind.gif`、`out/reflection.gif`，结果文本 `probe-result.txt`）。按引擎现在的写法 `SDL_CreateRenderer(window, "gpu")` 创建渲染器，同样全部通过（`probe-result-plain.txt`），所以 macOS 上不用改渲染器的创建方式。
- 结论：大地图特效走 shader 路线可行，前提是用 SDL3 构建，并把渲染驱动设为 `gpu`。默认的 `metal` 渲染器不支持 `SDL_GPURenderState`。

未验证与遗留：
- 只看了静止画面和空闲帧率，没有回归长时间游玩、战斗、城镇界面、窗口缩放和全屏切换。
- 大厅界面出现 1 次 `accessing unavailable frame 0:2 in CAnimation!`（界面控件，不在大地图上）。当前 SDL2 客户端日志里没有这条，原因没查。
- 第一次用 metal 运行时，大地图缩放被写成了 `tileZoom: 15`（缩到最小），原因没确定，当时窗口上有人工操作，可能是触控板捏合。gpu 那次删掉这一项后是默认缩放。
- `--testsave` 和 `--testmap` 一样会让所有玩家改由 AI 控制，进去后很快自动退出，不能用来预览。
- 只验证了 macOS（Metal）。其他平台要另外提供 SPIR-V、DXIL 版着色器。
- 没有改引擎代码，没有提交，没有 CI。

2026-11-17 · Claude：大地图水面着色器（倒影、扰动、深浅、浪花、波光）。

改动（未提交）：
- 素材：`h3_art_design/map-terrain-2026-11-16/tools/build_terrain.py` 生成 `WATRTL_MASK`（与 WATRTL 逐帧对应的水面遮罩），装进 `engine/Mods/cultivation-map`。先导出到临时目录、与现有模组逐文件比对，确认只多出遮罩文件后才复制进去。
- `client/mapView/MapRenderer`：新增 `MapRendererWaterMask`、按层渲染的 `renderTileLayer`、水面图块定格开关；原来的 `renderTile` 只把地面部分提成函数，画的内容不变。
- `client/mapView/MapViewCache`：分层模式（地面、物件、覆盖物三张画布加水面遮罩）。要重画的图块先收集，再按层批量画。
- `clientsdl3/render/MapLayerCompositor`（新文件）：遮罩逐级缩小到 1/8、1/16，MSL 着色器合成；着色器不可用时逐层混合。`ScreenHandler` 接入合成，缓存画布重建时作废已绑定的渲染状态。
- 两套后端的 `IScreenHandler`、`Canvas` 加了对应接口（SDL2 是空实现，不分层）。设置 `video.mapEffects`，默认开。

验证：
- `cmake --build build-sdl3 --target vcmiclient` 与 `cmake --build build --target vcmiclient`（SDL2）都通过，没有编译错误，只有原来就有的链接警告。改动文件 `git diff --check` 通过。
- 实机（SDL3、gpu 驱动、`build/sdl3-preview-home`）：日志出现 `Map cache uses separate layers for water effects`、`Map water shader ready`。用户在游戏里确认岸边物件出现了倒影，但帧率只有 10 FPS。
- 用 `sample` 查出瓶颈在 CPU：逐块轮流往四张画布上画，每次切换渲染目标 gpu 渲染器都要新开一个 Metal 渲染通道。改成按层批量画，并把着色器的大范围取样挪到缩小的遮罩上后，同一画面（揭开整张地图、缩小视野、满屏是水）从 10 FPS 回到 98 FPS。截图 `.codex/sdl3-shader-probe/out/water-v3.png`：水面有扰动，水上的漂浮物、沉船清晰没被扭曲，近岸水色更浅。

未验证与遗留：
- 第一版有一次截图满屏都是迷雾星空，推测是缓存重建后渲染状态还绑着旧纹理；已改为缓存画布重建时作废渲染状态，之后几次运行都没再出现，但没有专门复现。
- 没有测关掉特效时同一画面的基准帧率；没有回归战斗、城镇、世界视图、拼图地图、传送过渡。
- 浪花和波光强度没细调；河流和湖（装饰物）没有特效；只有 MSL 着色器（macOS）。
- 没有单元测试覆盖（地图渲染在客户端，现有 gtest 不覆盖）。无 CI，无提交。

2026-11-17 · Claude：修复水面不动。

原因：上一版在分层模式下让水面图块停在第 0 帧，只靠着色器做动态，但着色器的涟漪噪声约 10 秒才挪过一个波纹，开阔海面看上去是静止的（用户截图反馈）。
改动：撤掉水面定格（`MapRendererTerrain` 恢复原样），水面图块照旧播放 12 帧动画；着色器涟漪流速提高到约 3 秒一个波纹，波光阈值放宽、亮度略增。
验证：`build-sdl3` 和 `build`（SDL2）的 vcmiclient 都编译通过。实机（gpu 驱动、揭开整张地图、满屏是水）间隔约 1 秒连拍两帧，开阔海面 58% 的像素有明显变化（任一通道差大于 8），对照的雪山区域只有 3%；性能叠加层 116–119 FPS。截图 `.codex/sdl3-shader-probe/out/water-v4c.png`、`water-v4d.png`。无提交、无 CI。

2026-11-17 · Claude：细调浪花和倒影。

调参方式：新增离线预览 `.codex/sdl3-shader-probe/water_preview.cpp`。它直接从 `MapLayerCompositor.cpp` 截取同一份 MSL 着色器，噪声、遮罩缩小、uniform 都与引擎相同；`build_scene.py` 用模组真实素材拼测试场景（北岸草地加沙滩，岸上有松林、秋林和山，有一棵退后一格；西岸有一棵树；南面开阔水面）。不用每改一次就重开游戏。
改动（只改着色器，`clientsdl3/render/MapLayerCompositor.cpp`）：
- 倒影：加强到约 0.75，色调提亮；倒影处先把白浪压平一些，免得倒影淹没在碎白浪里；离岸越远横向晃动越大，并加细密横纹抖动；竖向两点平均，略软；渐隐距离 2.6 个图块。
- 岸影：北岸下方约 0.45 个图块的水面压暗 16%。
- 浪花：拍岸白边用 1/8 遮罩定位，宽度随浪一涨一退，用噪声扭曲、断开；涌浪经过时提亮水面贴图原有的白浪，向岸推进、到岸前淡出。中间试过程序画的平行浪线，在直的岸线上像画出来的直线，转角还交成 L 形，已放弃。
验证：离线预览前后对比 `.codex/sdl3-shader-probe/water-tune-before-after.gif`。近岸带亮度随时间的起伏从 0.6 增到 2.3（浪花在涨退），平均亮度基本不变（浪花提亮和岸影压暗相抵）。`build-sdl3` 编译通过；实机揭开整张地图、满屏是水时 116 FPS，截图 `.codex/sdl3-shader-probe/out/water-v5.png` 里北岸物件有倒影、有岸影和断续白边。
遗留：浪花强度是主观的，还没让用户确认；倒影只对水面北边紧挨岸的物件有效，离岸一格以上的物件倒影会偏移、被渐隐吃掉。自动揭图的按键有一次落到了大地图上，触发退出确认后游戏关闭（不是崩溃）。无提交、无 CI。

2026-11-17 · Claude：河流和湖的水面特效。

素材（`h3_art_design/map-terrain-2026-11-16/tools`）：
- `build_terrain.py --water-mask` 现在同时生成 `CLRRVR_MASK`、`MUDRVR_MASK`。不透明度与河流帧的 alpha 逐像素相同（实测最大差 0），颜色只有绿色。冰河、岩浆河不做。
- 新增 `water_masks.py`：给湖（AVLLK*，13 个）和清水河口（CLRDELT*，4 个）生成 `mask.png`。按水色、亮度挑出成片水面，湖边青绿色的灌木、湖中的石头都排除在外。湖为黄色，河口为绿色。冰湖、泥水河口不做。`export_mod.py` 据此写 `<DEF>_MASK.json`。先导出到临时目录比对，确认只多出遮罩后再同步进模组。
引擎（未提交）：
- `MapRendererWaterMask` 加画河流遮罩，帧号、翻转与河流图块相同。
- `MapRendererObjects` 加“水面装饰物”（有 `<动画名>_MASK` 的物件）：分层时本体画在地面层（`MapObjectSelection::WATER_SURFACES`），遮罩画进水面遮罩，其余物件照旧画在物件层。不分层时与原来完全相同。
- 着色器靠遮罩颜色区分：蓝 = 海，红减蓝 = 湖，绿减红 = 河。河面只加扰动（略强）、波光、倒影，岸影减半；湖面不加涌浪浪花，白边减到 40%，倒影晃动减半、强度略增。
验证：
- 离线预览新场景 `build_scene_river.py`（湖北岸有树，河横穿，北岸有树）。海面场景与改动前逐像素一致（最大差 1）。河北岸的树在河里有倒影。第一版湖面被涌浪逻辑整片刷白（湖水颜色浅），改为湖单独处理后正常。1 秒内湖面 9% 像素有明显变化，河面 75%（主要来自原有的河流帧动画）。对比动图 `.codex/sdl3-shader-probe/river-lake-before-after.gif`。
- `build-sdl3`、`build`（SDL2）的 vcmiclient 都编译通过，没有错误。
- 实机（gpu 驱动）：日志无报错，116–118 FPS。雪原上的清水河有波纹，冰河保持原样，河口与海面衔接自然。用户当时在操作窗口、画面在滚动，没能在游戏里做连拍对比，也没在游戏里专门找到湖近看。
遗留：泥水河口、冰湖、地图上的其他水面装饰物（礁石、海草等）没有特效；只有 MSL 着色器。无提交、无 CI。

2026-11-17 · Claude：修复缩小视野后掉到 10 FPS。

原因（`sample` 抓栈确认）：用户把地图缩到 `tileZoom 15`。图块小于 16 像素时缓存改存缩小后的图块，原条件因此关掉了分层特效，退回 VCMI 原来的写法：每个图块先画到单格临时画布，再缩小拷进缓存。每块图切两次渲染目标，gpu 驱动每切一次新开一个 Metal 渲染通道；缩小后屏幕上图块和会动的物件很多，主线程一半时间在切目标、一半在 `SDL_RenderPresent` 等 GPU，只有 10 FPS。
改动（`client/mapView/MapViewCache`、`MapRenderer`，未提交）：
- 所有模式都先收集要重画的图块再批量画。缓存存缩小图块时，经一张 16×16 格的图集中转：先把一批图块按原尺寸画进图集，再一起缩小拷进缓存，每批只切两次目标。软件表面的缩放拷贝只能整张拷，所以那时图集只有一格。
- `MapTileLayer::ALL` 表示不分层整块画；去掉了单格的 `intermediate` 画布和 `getTile`。
- 分层条件放宽为“缓存正好是 槽位数 × 图块尺寸”（GPU 缓存都满足），缩小视野时水面特效也保留。
验证：`build-sdl3`、`build`（SDL2）都编译通过，没有错误。实机揭开整张地图：`tileZoom 15` 从 10 FPS 升到 116 FPS，间隔 1 秒连拍，海面 54% 像素有明显变化（对照山地 1%）；`tileZoom 8`（屏幕上约 140×90 个图块）114 FPS。截图 `.codex/sdl3-shader-probe/out/zoom15-a.png`、`zoom8.png`。
遗留：最小缩放 4 和缩放过程中的帧率没有测（每次缩放都会重建缓存、整屏重画一次）。预览目录的 `tileZoom` 留在 8。无提交、无 CI。

2026-11-17 · Claude：海面改为湛蓝、通透，分出浅滩、近海、深海。

用户反馈：海面偏灰、不够通透，近海和深海看不出区别。原因：海水颜色基本来自水墨图块（青灰底、密集碎白浪）；着色器的“深浅”只看离岸一个图块以内。
改动（未提交）：
- 离岸距离图：`MapViewCache::sendDepthField` 对当前地图层做一次倒角距离变换（陆地 0，水面取到最近陆地的距离，地图外不算陆地），编码 0~8 个图块，经新接口 `IScreenHandler::setMapDepthField`（SDL2 为空实现）交给 `MapLayerCompositor`，存成每图块一像素的纹理，用夹边采样器按地图坐标取样。与屏幕边缘、缩放、缓存无关。
- 着色器（只改海面，湖、河不变）：离岸距离加低频噪声扭动后映射到深浅，按深浅在浅滩青绿、近海湛蓝、深海深蓝之间上色；原图块的笔触以亮度起伏保留，白浪淡到原来的约 40%；深海大片明暗缓慢起伏；浅滩隐约透沙、紧贴岸线一窄条沙色；浅水加流动焦散亮纹。倒影处压平白浪改用当地水色；涌浪浪花按图块本身亮度判断，不受重新上色影响。
- 中间试过用 1/32 遮罩取样估深度：缓存只覆盖屏幕，屏幕边缘外被当成陆地，屏幕边缘出现一圈假浅滩，已改用距离图。
- 离线预览 `water_preview.cpp` 同步支持距离图；`build_scene.py` 可指定场景大小；新增 `depth_field.py`（与引擎相同的距离变换）。
验证：`build-sdl3`、`build`（SDL2）都编译通过，改动文件 `git diff --check` 通过。离线预览 20×14 图块的大海前后对比见 `.codex/sdl3-shader-probe/compare-sea.png`。实机揭开整张地图：默认缩放海岸处 120 FPS，最小缩放（tileZoom 4）孤岛周围一圈青绿浅滩、外海深蓝，116 FPS；缩放过程中瞬时 50 FPS（每档缩放会重建缓存）。截图 `.codex/sdl3-shader-probe/out/sea-b.png`、`sea-c.png`。
遗留：配色是主观的，待用户确认；地下层的水面同样处理但没看过。自动输入作弊码时有几个字母落到了大地图上，英雄的预定路线变了（没有存档）。无提交、无 CI。

2026-11-17 · Claude：缩到最小（tileZoom 4）时掉帧（用户截图 31 FPS）。

`sample` 结果：主线程几乎全在重画地图缓存。第一次抓栈：一半时间在把图块逐块缩小拷回缓存（每块都要重设纹理状态，SDL 的对象校验和单独提交很贵），另一半在画图块，且一棵树换帧时四层全重画。
改动（未提交）：
- `Canvas::drawScaledBatch`（SDL3 用一次 `SDL_RenderGeometry` 拷完一整批，SDL2 逐块拷）：图集拷回缓存改为整批一次。
- `MapViewCache`：按校验值分项判断哪些层要重画。只有物件变了，只重画物件层（图块上有湖时也重画地面层）；只有路径、覆盖图标、迷雾变了，只重画覆盖层；地形、河流动画换帧只重画地面层；其他地面变化（如迷雾揭开）重画地面层和水面遮罩。中间一版漏了水面遮罩，揭图后海面变回灰色，已修好。
- 第二次抓栈（批量拷贝已生效）：剩下的几乎都是画物件，整张地图上几千棵树、植物、旗子每 180 毫秒换一帧。`MapRendererAdventureContext::objectAnimationPaused`：图块小于 16 像素时物件动画停在第 0 帧（VCMI 世界视图本来就不播动画，`MapRendererBaseContext::objectImageIndex` 返回 0）。走路的英雄、地形和水面动画不受影响。
验证：`build-sdl3`、`build`（SDL2）都编译通过，`git diff --check` 通过。中间版本（只有批量拷贝和分层）揭开整张地图、tileZoom 4 为 15 FPS（比用户截图的视野陆地更多）。最终版本只测到：揭图前 118 FPS；揭图后用户接手窗口来回缩放，我看到的几个画面为 113–118 FPS，海面颜色正常。最终版本在 tileZoom 4、整张地图揭开时的帧率还没测到。
遗留：缩放切换那一下仍会整屏重画；无提交、无 CI。

2026-11-17 · Claude：修复屏幕上边缘水面出现莫名倒影。

原因：地图缓存按图块环形存放，只装着可见窗口那一片，窗口最上一行的上方紧挨着的是窗口最下一行。着色器往旁边取样时直接环绕，在屏幕顶部两三行水面向上找岸线，就越过窗口上边找到了屏幕底部的陆地，把屏幕底部的城堡、山倒映到了顶部；往下滑时底部内容不断变化，假倒影也跟着变。开阔度、扰动这些取样在屏幕四边也有同样的问题，只是幅度小。
改动（只改 `clientsdl3/render/MapLayerCompositor.cpp` 的着色器，未提交）：所有往旁边的取样先换算成“窗口内位置”（`windowPosition`），越界的夹在窗口边上再换回缓存坐标（`windowToUV`），不再环绕。向上找岸线碰到窗口上边就停；镜像位置在窗口上边附近渐隐，出界不画。倒影的横纹相位改按地图坐标算，滚动时不跳。
验证：离线预览加了“窗口起点槽位”参数来模拟滚动后的环形错开（`water_preview ... 0 4`）。旧取样在窗口顶部的水面上画出了窗口底部的山和树，新取样没有（`.codex/sdl3-shader-probe/compare-edge.png`），顶部两行水面 28% 的像素不同，其余区域 0.24%。窗口不错开时与改动前比较，差异 97.5% 在测试场景的下边和右边（原来环绕到对边，现在夹边），内部基本不变。`build-sdl3` 编译通过；同一份着色器在离线预览中由 Metal 编译运行成功。
未验证：游戏里没能复现滚动场景，用户锁屏，键盘输入被系统拒绝。游戏停在主菜单，运行的是新版本。
限制：岸线刚好在屏幕上方外面时，屏幕顶部一两行水面暂时没有倒影，岸线滑进屏幕才出现；要彻底解决，需要缓存在上方多存几行。无提交、无 CI。

2026-11-17 · Claude：大地图树木风场摇摆。

用户嫌树木晃动生硬（原来是 4 帧程序晃动，树梢只动 1 个原版像素，180 毫秒跳一帧）。改为着色器风场，只在 SDL3 + gpu 驱动、`video.mapEffects` 打开时生效，其余情况保持原来的逐帧晃动。
改动（未提交）：
- 素材：地形模组新增 214 个 `<DEF>_WIND` 风场参数图（`h3_art_design/map-terrain-2026-11-16/tools/wind_masks.py` 生成，R 弯曲权重、G 叶片抖动、B 恒 1、A 本体 alpha），已导出到 `engine/Mods/cultivation-map`。
- `MapRenderer`：新层 `SWAY_OBJECTS`（摇摆物件本体，定格第 0 帧）、`WIND_MASK`（风场遮罩）；`MapObjectSelection::SWAYING`；摇摆物件的阴影仍画在静止物件层；摇摆物件不再参与动画校验值（所在图块不再每 180 毫秒重画）；物件属于哪类特效物件按帧缓存（`getEffectKind`），免得每层每图块按动画名查表。
- 风场遮罩按与物件层相同的前后顺序画：摇摆物件画参数图（RGB 叠加、A 乘 1−alpha），其余物件画剪影（RGB 不动、A 叠加）。新接口 `Canvas::drawWindMask` + `WindMaskBlend`；SDL3 由 `GpuResources::setImageBlendOverride` 让 `SDLImageShared` 换成自定义混合模式（`SDL_ComposeCustomBlendMode`，先用探针确认 gpu 渲染器逐像素结果正确）；SDL2 按普通方式画（该后端不分层）。
- `MapViewCache`、`MapLayerSet`、`ScreenHandler`、`MapLayerCompositor`：多两张画布并绑定到着色器（texture 9、10，取样器 11 个）。着色器：沿风向推进的阵风噪声 + 按位置错开相位的摆动 + 叶片细颤与闪亮；逐像素倒推被吹到这里的树木像素（两处起点各迭代两步），按遮罩 A 与静止物件排前后；倒影也随风摆。无着色器时摇摆层叠在静止物件之上。
验证：`build-sdl3`、`build`（SDL2）编译通过，`git diff --check` 通过。离线预览（`.codex/sdl3-shader-probe/build_scene_wind.py` + `water_preview`）：块匹配测得秋林、松林树梢来回约 6～7 个屏幕像素（3× 图块），树根、石头、山不动，没有空洞。实机（预览存档）：秋林树冠在摆，城堡、凉亭、英雄、木材堆的像素逐帧不变，英雄与树林交界处没有扭动；默认缩放约 108～120 FPS，最小缩放（迷雾未揭）116～120 FPS，缩放切换瞬时 67 FPS（重建缓存）。日志里唯一的错误 `accessing unavailable frame 0:2` 出现在读档大厅、地图加载之前。
未验证：SDL3 版里自动输入的按键（后台、前台都试过）打不进聊天框，作弊码没能揭开地图，整图帧率和雪松、松林、棕榈、沼泽林的实机效果没看到。无提交、无 CI。
用户确认（2026-11-17）：风场的摆幅和节奏合适。

2026-11-17 · Claude：大地图植被粒子（落叶、飞花、萤火、惊鸟），按地形类型放。

改动（未提交）：
- 素材：`_WIND.json` 新增 `vegetation` 字段（落叶、飞花、栖鸟），由地形项目 `tools/wind_masks.py` 生成，已导出到 `engine/Mods/cultivation-map`。
- `MapRenderer`：`MapVegetation`、`vegetationAt`（读 `_WIND.json` 的 `vegetation`，按动画名缓存）。
- `MapViewCache`：`sendVegetationField`（换地图层时算每图块的植被场：落叶、飞花、萤火、能飘到的范围，地形系数表 `terrainParticles`），`updateBirds`（英雄走近有鸟栖的树林七成机会惊起鸟群；没人惊动时 18~40 秒自己飞起一群；25 秒、3 格内不重复）。`MapViewController::onHeroMoved` 在看得见的移动后调用 `noteHeroStep`（加锁排队，渲染线程处理）。
- `IScreenHandler`：`setMapVegetationField`、`startMapBirdFlock`（SDL2 空实现）。
- `MapLayerCompositor`：离岸距离图与植被场合并成 `TileField`；鸟群状态（最多 4 群）；uniform 增加 `particles`、`flocks[4]`、`flockHeadings[4]`；着色器新增 `driftingBits`（落叶、飞花）、`fireflyGlow`、`birdFlocks`，画在物件之上、覆盖层之下；屏幕上图块小于约 16 像素时淡出。
验证：`build-sdl3`、`build`（SDL2）编译通过，`git diff --check` 通过。离线预览（`build_scene_wind.py` 新增 `vegetation.png`、`flocks.txt`）逐帧与无粒子版本相减，看到落叶轨迹、两群飞鸟和萤火虫，初版问题（萤火虫过多、飞鸟太细、落叶太少）已调。实机：用户自己输入作弊码揭开了地图，正常缩放 118 FPS；三帧相减看到秋林飘出的橙色叶片、沼泽上的萤火、飞过泥地的鸟群，静止物件不受影响。
未验证：最小缩放（粒子淡出）帧率；专门让英雄走近树林惊鸟（看到的鸟群也可能是自己飞起的）。日志唯一报错仍是读档大厅的 `frame 0:2`。无提交、无 CI。
用户确认（2026-11-17）：植被粒子的密度、大小合适。

2026-11-17 · Claude：植被粒子掉帧、滚屏掉帧。

1. 用户反馈加了植被粒子后满屏树林时 68 FPS。原因：落叶、飞花、萤火在全屏合成着色器里逐像素找附近的粒子（每像素约 12 个格子 × 2 片 + 9 格萤火）。改为新文件 `clientsdl3/render/MapParticles.{h,cpp}`：CPU 每帧按同样的哈希规律算出可见窗口里的粒子，画成一批小四边形（粒子片元着色器画叶片、花瓣、光点、飞鸟、鸟影；落叶出发点和取色仍在片元着色器里查风场遮罩、摇摆层）。合成器全屏着色器去掉粒子和覆盖层取样（纹理依次前移，取样器 14→12，uniform 去掉 particles/flocks/flockHeadings 共 36 个 float），合成后先画粒子、再按预乘 alpha 叠覆盖层。与并行会话「大地图地形视觉效果优化」约定先后改合成器，保留了它的光影段。
   验证：`build-sdl3` 编译通过；探针确认 gpu 渲染器的 SDL_RenderGeometry 能挂自定义片元着色器、顶点颜色为浮点精度；粒子着色器编译并画出五种粒子；离线基准（3456×2234、满屏树林最坏情况）合成着色器每帧 44.2 ms → 12.7 ms；实机采样中粒子占主线程 0.2%。
2. 用户反馈移动视野时掉到 20~40 FPS。采样：主线程 60% 等 GPU，滚屏重画图块时大量 `Canvas::drawViaScratchSurface` → `SDL_UpdateTexture`（每次新建传输缓冲、刷新命令队列、开新渲染通道）。临时诊断查出全是并行会话新加的接触阴影里 124 张全透明的 contact.png：加载时裁掉透明边后没有表面，GPU 路径失败，退回路径同样画不出东西却每次上传纹理。引擎保险：`SDLImageShared::scaledDrawTexture` 在没有表面时直接返回 true（小地图英雄图标同理受益）；素材侧由并行会话改为不导出空的接触阴影。
   验证：旧素材下滚屏采样 drawViaScratchSurface 204 → 0，SDL_UpdateTexture 130 → 5，等 GPU 60% → 35%；静止 92~99 FPS（另一实例同时运行，数据不完全干净）。临时诊断代码已删除，`git diff --check` 通过。
未验证：滚屏时的稳定帧率（视野由用户操作，未能在固定路线上测）；SDL2 构建本轮未重编（本轮改动只在 clientsdl3）。无提交、无 CI。
用户确认（2026-11-17）：滚动地图不卡了。
提交（2026-11-17）：引擎改动已由并行会话按用户要求提交到 battle-hero3/engine 分支 89897f9e9（大地图着色器特效，含风场、植被粒子 MapParticles、SDLImage 空表面保险），未推送。

2026-11-19 · Claude：修仙宗门争霸 4 人局大地图随机生成器第一版（`mapgen/`）。

依据《大地图野外与奇遇 v0.1》第三—十二节、《野外妖兽与首领 v0.1》第二—四、六—九节、《英雄属性与法器 v0.1》4.1 / 4.2 / 4.4、《城镇经营与资源体系 v0.3》第二、三节、《大地图行动与远征规则 v0.1》第一节。Python 3 标准库，暂不接入 VCMI，不导出 .vmap。
改动（未提交）：新增 `mapgen/`（`config/xiuxian_4p.json` 模板与全部数量/档位/概率，`grid.py`、`layout.py`、`content.py`、`checks.py`、`render.py`、`generator.py`、`__main__.py`）和 `tests/test_mapgen.py`。流程：72×72、9 区（B0–B3 四角、Z0–Z3 夹在相邻两家之间、C 居中）→ 带两层平滑噪声的加权 Voronoi 分区（只算左上象限，绕中心旋转 90° 复制）→ 区域边界山崖，12 个关口（Bi–Zi、Bi–Z(i-1)、Zi–C）→ 主城/空城址 → 主路 → 地形（林地/山地费用 2，乱石不可通行，主路两侧 1 格不放障碍）→ 金丹禁制密室、中央 4 个石室（0/2 号元婴禁制密室，1/3 号首领巢）→ 4 对传送阵 → 物件（在基本域 F = B0 + Z0 + 中央左上四分之一生成后旋转复制）→ 守军/奖励/波次 → 12 项检查，失败换子种子重试。
验证：`python3 -m mapgen --seed 42 / 7 / 2026` 均通过 12 项检查（seed 7 第 2 次尝试通过）：全图 470 个物件，宝物点 120、守护宝库 40、储物袋 60、五行灵物 28、仙洞/遗迹 40（阵图 20：出生 4 + 中立 14 + 中央特殊 2）、秘境 8、首领巢 2 等 30 项预算全部吻合；地形与分区逐格 90° 对称；四家主城到相邻两个中立区和中央区路程一致（seed 42：13 / 12 / 18）；29 类物件到四家路程多重集合完全相同，中央 2 个一组的物件差 ≤ 2 点；中立区每区一次性 53 处按 32 / 11 / 10 分三波，阵图全在第一波。另抽 seed 1—40 全部生成成功（平均每个 seed 重试约 1.7 次，最多 10 次）。`python3 -m unittest tests.test_mapgen` 12 项通过；`python3 -m unittest discover -s tests` 共 109 项通过。预览页在无头 Chrome 中截图检查，并对全部物件跑悬停详情函数，无脚本错误。
限制：2 个一组的中央物件（元婴禁制、首领巢、洗髓池、#14、#15）和全图 6 份的流派类物件（散修聚落、问道台、流派古冢、驿站）在 90° 旋转下无法逐格对称，前者按路程差 ≤ 2 点放置，后者按 Z0/Z2 各 2、Z1/Z3 各 1、多出的一份放在到两侧主城路程相等的格上；#18 祸水东引全图只有 1 处，第一版未放；妖王、凶兽本体战力未标定，守军战力只计护卫。无提交、无 CI。

2026-11-19 · Claude：大地图生成器第二轮——改为奇数边长（默认 97×97）、正中心建中枢、补模拟接口文档。

改动（未提交，只动 `mapgen/`、`tests/test_mapgen.py`）：
- 尺寸：地图边长改为奇数，正中心格是唯一的旋转不变格。新增 `--size`（不小于 61 的奇数，默认 97）。分区种子改为相对中心的比例坐标，噪声和面积上限按边长 / 72 缩放。物件数量不变。
- 中央中枢（13×13）：四条对角走廊各指向一家出生区，在正中心汇合。正中心格放首领双巢，凶墟 + 大荒合成 1 个物件。四个三角内室各由一个元婴禁制把守，禁制格紧挨走廊内端。北、南内室各放 #15，东、西内室各放 #14 和洗髓池。元婴禁制由文档的 2 处改为 4 处，禁制后的内容数量不变。原来的中央石室和路程搜索取消。
- 地形：离道路超过 7 格的地方补支路；乱石改成沿噪声等值线的山脊形。
- 接口：`generate(seed, size=None, lineages=None, …)`（流派改为关键字参数）、`generate_batch()`，命令行 `--seeds 1-300`、`--no-preview`。新增 `mapgen/SCHEMA.md`（format 升到 `xiuxian-mapgen/2`，首领巢改为 `lairs[]` + `lair_count`，新增 `center`、`hub`、`zone_info` 密度字段、`params.size` 和 `params.config_sha1`）。
验证：
- 97 尺寸 seed 42 / 7 / 2026、73 尺寸 seed 42 均第 1 次尝试通过，12 项检查全部通过。
- 首领双巢到四家路程完全相同（seed 42：53），4 个元婴禁制四家都是 53 / 53 / 55 / 55，#14、#15、洗髓池四家都是 56 / 58，差 0。
- 每个中立区可通行格（97）：seed 42 为 782、seed 7 为 798、seed 2026 为 737，82 个物件，每个物件 9.0–9.7 格。73 尺寸 seed 42 为 415 格、5.1 格。
- seed 1–40：97 尺寸全部成功，平均 1.70 次尝试（最多 5 次），平均 1.00 秒 / 张，中立区每物件 8.4–12.4 格（均值 10.2），中枢成对物件 38 张差 0、2 张差 1；73 尺寸全部成功，平均 1.65 次，0.55 秒 / 张。
- 乱石（97，seed 1–12 对照旧规则）：离道路超过 6 格的乱石占比由 52.7% 降到 3.4%，中立区最大乱石块均值由 97 格降到 61 格。
- `python3 -m unittest tests.test_mapgen` 14 项通过；`python3 -m unittest discover -s tests` 共 111 项通过。预览页在无头 Chrome 中检查，全部物件的悬停详情无脚本错误。
限制：中枢成对物件在个别布局下差 1 点（某家到相邻走廊几乎和到自家走廊一样近），差超过 1 点的布局会被重试掉；仍有个别 seed 的中立区出现约 150 格的乱石块；6 份一组的流派类物件维持 Z0/Z2 各 2、Z1/Z3 各 1。无提交、无 CI。

2026-11-20 · Claude：大地图生成器第三轮——第三波放近出生区、中央一次性物件补守军、中央第二波改 R37。

改动（未提交，只动 `mapgen/`、`tests/test_mapgen.py`）：
- 第三波位置：每个中立区先从一次性物件里抽出 10 处定为第三波，优先放在「到两侧主城中较近一家的路程」位于本区可放格前 25% 分位的格上（配置 `waves.wave3_near_birth`）。放不下就换子种子重试，不放到范围外。阵图和金丹禁制密室里的物件不进第三波。第一、二波规则不变，每区仍按 32 / 11 / 10 分波，位置仍旋转复制。
- 中央守军：中央区 8 个储物袋原来没有守军，现在加元婴档（约 59）。其余中央一次性物件原本就是元婴档或化神档，不变。
- 中央第二波 `wave_round` 由 36 改为 37（配置 `waves.center_rounds`）；中立区第二波仍是 36、第三波仍是 50。
- 检查新增第 13 项「中央一次性物件守军不低于元婴档」。「波次规则」逐个核对第三波是否在范围内；路程公平检查同时按中立区各波整体比较。
- map.json 新增 `summary.neutral_wave_distances`、`summary.wave3_near_limit`。SCHEMA.md 加了第 8 节，format 仍是 `xiuxian-mapgen/2`。
验证：
- 97 尺寸 seed 42 / 7 / 2026 都第 1 次尝试通过，13 项检查全部通过；73 尺寸 seed 42 也通过。
- seed 1–40（97）全部成功，平均 1.70 次尝试（最多 5 次），约 1.0 秒 / 张。
- 第三波到两侧较近主城的平均路程：29.8 → 22.8；到本区空城址的平均路程：13.2 → 14.3。第一、二波基本不变（30.1 / 29.9 → 30.7 / 30.9）。seed 42 / 7 / 2026 的第三波分别为 21.5 / 23.2 / 22.1。
- `python3 -m unittest discover -s tests` 共 112 项通过（新增 1 项：第三波位置、中央守军、各波开放回合）。
限制：第三波「近」的口径是到两侧主城中较近一家的路程，不区分具体靠哪个关口；空城址只是区中心的近似。无提交、无 CI。

2026-11-20 · Claude：大地图生成器第四轮——第三波改为最后放置，把近处格位留给第一波。

起因：v02-r2 模拟发现第三波放近后挤占了第一波的近处格位。第一波到最近主城的平均路程由 29.84 升到 30.43，一弱 AI 第一波 R20 拿取率只比阈值高 1.0pp。
改动（未提交，只动 `mapgen/`、`tests/test_mapgen.py`）：
- 放置顺序：仍先抽出 10 处第三波，但其余物件（第一、二波和非一次性物件）先按第二轮的顺序和规则放，第三波最后只从剩下的格里挑（`waves.wave3_near_birth.order = "last"`；`"first"` 为第三轮做法，仅作对照）。
- 近处口径：上限按本区地形固定计算，取本区全部可放格（不看是否已占用）「到两侧主城中较近一家的路程」的 0.25 分位。剩下的近处格不够时按 0.05 一步放宽，最多到 0.35；仍不够就换子种子重试，不会去占第一波的格位。
- 每区 32 / 11 / 10、阵图只在第一波、旋转复制、四家公平检查都不变。
- map.json 的 `summary.neutral_wave_distances` 各波新增 `share_within_20`、`share_within_25`；新增 `summary.wave3_near_quantile`。format 仍是 `xiuxian-mapgen/2`，SCHEMA.md 加了第 9 节。
验证（97 尺寸，seed 1–200，三种做法各跑一遍；第二轮做法由关掉 `wave3_near_birth` 得到，中立区放置顺序与第二轮相同，数值与模拟报告的第二轮基本一致）：

| 指标 | 第二轮 | 第三轮 | 第四轮 |
|---|---|---|---|
| 第一波到最近主城平均路程 | 29.78 | 30.45 | 29.77 |
| 第一波 ≤ 25 点占比 | 26.7% | 21.5% | 26.6% |
| 第一波 ≤ 20 点占比 | 7.3% | 5.2% | 7.6% |
| 第三波到最近主城平均路程 | 29.46 | 22.45 | 22.35 |

- 第四轮 200 张全部成功，平均 1.60 次尝试，最多 7 次，被拒原因与第二、三轮相同，没有一次因第三波放不下。分位从未放宽，都是 0.25。
- seed 42 / 7 / 2026 都第 1 次尝试通过，13 项检查全部通过；73 尺寸 seed 42 也通过。
- `python3 -m unittest discover -s tests` 共 112 项通过。
限制：第二轮一列是用配置开关复现的，不是第二轮的原始代码（mapgen/ 从未提交，没有旧快照）；与模拟报告的第二轮数值（29.84 / 26.6% / 7.3%）相差不超过 0.1 点 / 0.1pp。无提交、无 CI。

2026-11-21 · Claude：mapgen 地图导出为 VCMI `.vmap`，并在游戏引擎里读回验证。

改动（未提交，只动 `mapgen/`、新测试文件 `tests/test_mapgen_vmap.py`，另装了一张地图 `~/Library/Application Support/vcmi/Maps/XiuxianMapgen-seed20261120.vmap`；没改引擎和模组）：
- `mapgen/export_vmap.py`：`python3 -m mapgen.export_vmap --seed N [--size] [--lineages] [--factions] [--map-json] [--out] [--install]`，默认输出 `results/mapgen/seed-N/xiuxian-seedN.vmap`。
- `mapgen/vcmi/vmap_tool.cpp` + `mapgen/vcmi_tool.py`：一个小的 C++ 工具，按 `build-sdl3/build.ninja` 里 battle_sim 的编译、链接参数链接 libvcmi，编译产物放在 `results/mapgen/.vmap_tool/`。
  - 建图：用引擎的地图编辑操作画地形（视图、过渡边）和道路，用物件自己的模板放物件，最后用 `CMapService` 保存。
  - 障碍物：沿用引擎挑选障碍模板的规则，但要求每个阻挡格都落在待填的不可通行格里（编辑器自带的填充会溢出压到道路）。
  - 放置检查：物件放不下时访问格在小范围内平移；每放一件都用广度优先搜索确认，已放物件的访问邻格仍和第一座城相连。
  - 读回：`check` 模式用引擎读回地图，从每家主城出发（无视守军）统计能走到的物件。
- `mapgen/config/vmap_mapping.json`：物件映射、五虫 × 境界兵种表、战力换算（等效战力 × 105 ÷ 原版兵种 AI 价值）、禁制守军、悬赏任务、平移半径。
验证：
- seed 20261120（97×97）：
  - mapgen 物件 471 件全部放下，其中 67 件访问格平移，最多 3 格；邻格守军 183/183。
  - 不可通行格 2,460 格全部被 805 个障碍物盖住。
  - 引擎读回：97×97、单层，日志无问题；四家都有主城和开局英雄，可达物件都是 654/654。
- 安装后用 `build-sdl3` 客户端 `--headless --testmap Maps/XiuxianMapgen-seed20261120` 实际开局，日志依次出现 `Map loaded!`、`Gamestate initialized!`、`will handle 5 player: -1 0 1 2 3`。
  - 唯一的错误是 `Cannot answer question -1!` 刷屏：预览 HOME 把冒险 AI 设成了 EmptyAI，它不会回答物件对话。用原版地图 `mod.h3m` 做同样测试也一样刷屏，与本图无关。
  - `build-sdl3` 没有编译 Nullkiller2，换默认 AI 会直接终止，所以只能用 EmptyAI。
- seed 1–30（97）全部通过：物件全放下，四家可达全部物件，日志无问题。邻格守军 5,293/5,294，访问格最多平移 4 格，约 3.3 秒一张。73×73 抽查 seed 42 也通过。
- `python3 -m unittest discover -s tests` 共 118 项通过（新增 6 项）。
未验证：
- 大地图截图没取到：屏幕锁着（CGSSessionScreenIsLocked = true），系统截图只有黑屏；本会话没有开启桌面输入，也无法在游戏里按 Shift+F3 导出整图。
- 水墨美术、城镇、物件和道路的实际显示效果还没有人工看过。
- 没有实际游玩，也没有 AI 对局。
- 无提交、无 CI。

2026-11-26 · Claude：mapgen 第七轮阶段 A：自然地形、默认改为“公平但不对称”。

改动（未提交，只动 `mapgen/`、`tests/test_mapgen.py`、`tests/test_mapgen_vmap.py`；没改引擎和模组）：
- 新选项 `--symmetry fair|rotational`，默认 fair；配置新增 `options`、`fairness`、`natural` 三段。rotational 与改前逐格、逐物件一致（seed 1/2/3/7/20261120 对比，只有空城址灵脉改成跟所在中立区地表一致）。
- fair 的布局在新文件 `mapgen/natural.py`：
  - 高度场用分形噪声加域扭曲；
  - 分区用加权 Voronoi，每区一张扭曲噪声，种子各自独立抖动，按面积迭代调权重；
  - 分区之间用山脉（2–4 格）或河道（2 格）隔开，关口开在山口或浅滩；
  - 地表按灵脉五行，分区交界处互相渗入。
- 物件四份守军、奖励相同，位置不同，按“到各家主城的路程画像”配对。中立区放完后，同区不同波次的一次性物件可以互换位置，让各波中位路程拉近。
- 布局级微调：大出生区从边缘补山；偏近一家在关口通道或出口外整圈铺山地（+1 点），也可以把某家最短路上的困难地形改回平地。主路上的格改成新地形“山道 `:`”（2 点，仍画路），主路不断。
- 河道在 mapgen 里不可通行，只能走浅滩；导出到 VCMI 时河道写成水面，浅滩是陆地并画河流贴图。
- map.json 改为 `xiuxian-mapgen/3`，新增 `ground`、`rivers`、`fairness`、`connections[].kind`、`zone_info[].element/ground`、`params.options`；SCHEMA.md 加了第 11 节。
- 预览新增“地表类型”着色和公平检查表；导出 `.vmap` 按地表层写地形，山脉铺障碍，浅滩画 `waterRiver`。
验证：
- seed 1–40（97，fair）全部成功：
  - 平均 3.70 次尝试，最多 12 次；按尝试算的重试率 73%；平均 8.1 秒，最长 27 秒。
  - 被拒原因：布局级公平 55 次，物件级公平 11 次，其他 42 次（主要是分区面积越界、第三波放不下）。按尝试算的公平检查通过率 55.4%。
  - 22 组公平检查的最大偏差平均 7.6%，最大 10.0%（容差 10%）。
- seed 1–40 rotational：全部成功，平均 1.70 次尝试，1.2 秒。
- seed 2（fair）导出 `.vmap`：471 件全部放下，引擎读回四家可达物件 652/652，日志无问题。
- `python3 -m unittest discover -s tests` 共 122 项通过。新增 FairMapTests 4 项，用 map.json 重算公平检查。
- 预览：`results/mapgen/round7/phaseA/seed-2-fair/preview.html`（另有 overview.png）、`results/mapgen/round7/phaseA/seed-2-rot/preview.html`。
已知问题：
- 困难地形按灵脉导出成不同的 VCMI 地表（荒地 125、沙/雪 150、沼泽 175）。mapgen 一律按 2 点算，游戏里四家穿越困难地形的实际花费不同。
- “主城→相邻中立区最近格”约 15–20 点，10% 只容得下 1–2 点差，是重试的主因。
- 无提交、无 CI。

2026-11-26 · Claude：mapgen 第七轮阶段 B：水面、渡口、海路（只在 fair 模式下）。

改动（未提交，范围同阶段 A；新文件 `mapgen/water.py`）：
- 新选项：
  - `--water-ratio`（0–0.6，默认 0.15）、`--continents`（1/2/4）、`--islands`（0–12）、`--center-island`；
  - `--preset` 预设：大陆 0.15/1/0、内海 0.25/1/4 + 中央岛、多岛 0.35/2/8、群岛 0.5/4/12；
  - 水面比例超过 0.15 且没给 `--size` 时地图自动放大，陆地面积大致不变：内海 105、多岛 111、群岛 127；
  - 水面达到 0.15 时区内乱石减半。
- 铺水规则：
  - 出生区靠地图边缘一带可以是海，四角必为海，每个出生区都靠海；
  - 中立区紧挨出生区的一带、中枢周围必为陆地；
  - continents ≥ 2 时沿中立区中线开海峡，中央区成岛；
  - 没被海峡切开的分区若被水意外切开，补一条陆桥；
  - 小岛只放在有渡口的海里；河道不连海，河口改成山。
- 渡口（`ferry`，不计入预算）：
  - 每个出生区 1 个，地形铺完后按真实路程四家配对，放在离关口远的外侧；
  - 中央岛时每个中立区 1 个海路关口渡口；
  - 被海峡切开的中立区，另一半再放 1 个。
- 岸线与登岸：出生区岸边除港口一圈外都是礁岸；中央岛、小岛只留登岸滩。
- 海路守军：
  - 原“中立区–中央区”关口在中央岛时变成海路：渡口 → 登岸滩，关口守军站在滩上，只用鳞、介两类；
  - 小岛登岸滩各站一支海路守军（`sea_guard`，不计入预算，强度按所属分区）。
- 被海峡切开的中立区：传送阵放在海峡正中“坐船到两侧路程最接近”的小岛上；中立区传送阵改为先挑到两侧主城路程最接近的一批。
- 水上行军按《大地图行动与远征规则》第三节计算：登船 2 点、水上每格 1 点、上岸 2 点。公平检查新增“主城→本家渡口”。
- 新检查“水路规则”：
  - 每个出生区有渡口；出生区物件不坐船都能到；
  - 要坐船才能到的一次性内容只在中立区、中央区；
  - 步行相连的大陆块数等于 continents；四家都能到中枢；河道不连海。
- map.json 新增 `water` 段；SCHEMA.md 11.6 写了规则、字段和预设。预览显示水面、渡口、海路守军、小岛。
验证（seed 1–40，每个预设各跑一遍）：

| 预设 | 边长 | 成功 | 平均尝试（最多） | 按尝试的重试率 | 平均 / 最长耗时 | 按尝试的公平通过率 | 最大偏差平均 / 最大 |
|---|---|---|---|---|---|---|---|
| 大陆 | 97 | 40/40 | 1.88（8） | 47% | 5.7s / 29s | 70.7% | 7.6% / 9.9% |
| 内海 | 105 | 40/40 | 2.12（7） | 53% | 7.2s / 30s | 64.7% | 7.5% / 10.0% |
| 多岛 | 111 | 40/40 | 5.60（24） | 82% | 21.5s / 86s | 44.6% | 7.9% / 10.0% |
| 群岛 | 127 | 40/40 | 3.42（11） | 71% | 19.4s / 58s | 42.3% | 7.9% / 10.0% |

- 最常卡住的检查项：“主城→本家渡口”（约 18 点，±10% 只容 1–2 点）和“主城→中央中枢”。
- seed 1 各预设：
  - 渡口：大陆 8（出生区 4 + 中立区 4），内海 8，多岛 10，群岛 12；
  - 海路守军：0 / 4 / 8 / 12；小岛：0 / 4 / 8 / 12；
  - 实际水面：0.15 / 0.24 / 0.35 / 0.50。
- 物件总数、30 项预算、分波 32/11/10、阵图第一波、中枢、中央守军都不变（WaterMapTests 校验）。
- `python3 -m unittest discover -s tests` 共 126 项通过：新增 WaterMapTests 4 项；FairMapTests 的路程重算支持坐船；导出测试暂用全陆地。
- 预览：`results/mapgen/round7/phaseB/seed-1-{大陆,内海,多岛,群岛}/preview.html`（各有 overview.png）。
已知问题：
- 多岛、群岛平均要 3–6 次尝试，单张 20 秒左右，最长 86 秒。
- 多岛只有 Z1、Z3 被切开，两个半区渡口模板只落两份。
- rotational 不支持水面（显式给出水面选项会报错，默认按全陆地处理）。
- 无提交、无 CI。

2026-11-26 · Claude：mapgen 第七轮阶段 C：地下层（只在 fair 模式下）。

改动（未提交，范围同阶段 A；新文件 `mapgen/underground.py`）：
- 新选项：
  - `--underground`（默认关）；
  - `--caves`（1–8，默认 4）；
  - `--underground-share`（默认 0.25）；
  - `--underground-center`（默认 0，需洞穴 ≥ 5 个）；
  - 预设“地下” = 大陆 + 地下（4 洞、0.25）。
- 地下层与地表同大，默认全是岩层。洞穴的规则：
  - 每个中立区 caves // 4 个；少于 4 个时相邻中立区合用：2 个 = Z0+Z1、Z2+Z3，1 个 = 四区合用，3 个 = Z0、Z1、Z2+Z3；
  - 洞穴挖在所属分区地表范围的底下，不同洞之间隔着岩壁；
  - 合用的洞挖隧道穿过别的分区底下，离别的洞至少 wall + 1 格；
  - 洞里约一成石柱，不切断洞穴。
- 地下通道（`underground_gate`，不计入预算）：
  - 每个洞（合用的洞每个所属分区一处）一对；
  - 地表入口在所属分区靠边的空地上，四个中立区按“到两侧主城的路程画像”配对；
  - 从洞里挖隧道到入口正下方，地下一端就在正下方；
  - 生成时按引擎 `CGSubterraneanGate::postInit` 的就近配对规则核对，配错就换子种子；
  - 公平检查新增“主城→最近地下入口”。
- 挪到地下的内容：
  - 中立区按波次各挑 round(share × 该波件数) 个模板，四区同一批；禁制密室里的、等距格上的不挪；
  - 地下位置按画像配对；第三波另算近处上限；
  - 守军档位跟原分区，阵图仍在第一波（可在地下）；
  - 总数、预算、分波 32/11/10 不变；
  - 换位再平衡只在同一层里换。
- map.json：`underground` 段（terrain / ground / zones / caves / passages / moved / wave3_limits），物件 `level`，通道 `tunnel_to`；SCHEMA.md 11.7。
- 预览加了“图层”切换（地表 / 地下），地下通道两端画黄圈；`preview.html#layer=1` 直接打开地下层。
- 新检查“地下规则”：
  - 四个中立区地下各波数量相同，并等于按比例算出的数；
  - 不同洞之间没有相邻可走格；每个洞都有通道；阵图在第一波。
验证：

| 选项 | 成功 | 平均尝试（最多） | 按尝试的重试率 | 平均 / 最长耗时 | 按尝试的公平通过率 | 最大偏差平均 / 最大 |
|---|---|---|---|---|---|---|
| 地下（4 洞，0.25），seed 1–40 | 40/40 | 2.05（6） | 51% | 6.1s / 14.9s | 65.9% | 7.9% / 10.0% |
| 8 洞，0.3，seed 1–20 | 20/20 | 2.20（6） | 55% | 6.6s / 16.2s | 59.1% | 8.0% / 10.0% |
| 2 洞（合用），seed 1–20 | 20/20 | 2.25（5） | 56% | 6.7s / 12.8s | 66.7% | 7.9% / 10.0% |

- seed 1 的地下内容：
  - 4 洞：每个中立区 53 件一次性内容里 13 件在地下，按波 8/3/2；
  - 8 洞、0.3：每区 16 件，按波 10/3/3，另有 8 对通道；
  - 2 洞：Z0+Z1、Z2+Z3 各合用一个洞。
- `python3 -m unittest discover -s tests` 共 131 项通过。新增 UndergroundMapTests 3 项：两层最短路重算可达和入口公平、洞与洞不相连、各区各波数量；另有 VmapWaterUndergroundTests 2 项（见阶段 D）。
- 预览：`results/mapgen/round7/phaseC/seed-1-地下/preview.html`（加 `#layer=1` 看地下），另有 `seed-1-地下-cv8-us0.3`、`seed-1-地下-cv2`。
已知问题：
- 3 个洞时 Z2、Z3 合用一个洞，Z0、Z1 各一个，地下连通程度四区不一致，会写进 warnings。
- underground_center 需要洞穴 ≥ 5 个，否则不挪中央内容（写进 warnings）。
- 无提交、无 CI。

## 2026-11-26 地图生成第七轮 阶段 D：导出到 VCMI（新地形、水路、地下层）
改动（`mapgen/export_vmap.py`、`mapgen/vcmi/vmap_tool.cpp`、`mapgen/config/vmap_mapping.json`、`mapgen/water.py`、`mapgen/natural.py`、`mapgen/content.py`、SCHEMA.md 11.8）：
- 地形按 `ground` 层写：五行地表、水面；山脉、乱石铺障碍物；山道画路；河道是水面，浅滩是陆地并画河流贴图。
  - 浅滩周围一圈河道格也画成陆地，否则 VCMI 的地形校正会把两格宽的陆桥改回水。
  - 曾试过把这些加宽格铺成障碍物：12 张图里多出 2 个关口守军放不下，已撤回。
  - 加宽格都在浅滩守军的 8 邻格内（野怪拦截路过邻格的英雄，驻军的墙格压住这一行），绕不过守军。
- 渡口导出为原版船坞加一条船：
  - 出船格按引擎 `SHIPYARD_OUT` 顺序取；
  - 要求有“既能访问船坞又紧挨出船格”的陆地；
  - 放不下船坞时只在水面停一条船（`ferry_boat_only`）。
- 海路守军导出为野怪。
- 地下层：
  - 地图两层，地下物件放在第 2 层；
  - 通道是原版 `subterraneanGate`；
  - 按引擎 `postInit` 的就近配对规则核对，结果写进 `gate_pair_mismatch`（应为空，比较时不论两端先后）。
- 连通检查（vmap_tool）：
  - 从各家主城出发（多块大陆时彼此走不到）；
  - 走陆路、坐船（只能从船所在格登船）、地下通道；
  - 物件墙格压在水上时也会堵水道；
  - 船坞登船格只按陆路新格核对。
- 放置顺序改为：主城 → 渡口 → 地下通道 → 其他。
- 生成侧修正（会改变地图）：
  - 小岛的登岸滩、渡口格本身是乱石时清成平地；岛心被乱石围住时沿路清出一条；
  - 海岸平滑后，出生区只保留主城所在的那块陆地；
  - 陆桥不穿过小岛；
  - 小岛可达性按“任一家坐船到得了”判断；
  - 公平模式下普通物件不放在地图最外一圈（VCMI 在图边给不出访问格）。
- 预设名写进文件名：`xiuxian-seedN-<预设>.vmap`，安装为 `XiuxianMapgen-seedN-<预设>.vmap`。
验证：
- `python3 -m unittest discover -s tests`：131 项全部通过（测试 2 套：test_mapgen、test_mapgen_vmap，其中 VmapWaterUndergroundTests 2 项）。
- 已安装 4 张 seed 1 地图（`~/Library/Application Support/vcmi/Maps/XiuxianMapgen-seed1-{大陆,多岛,群岛,地下}.vmap`）：
  - 四张都是物件全部放下、四家可达物件全部可达、引擎读回日志问题 0 条，导出退出码 0。

| 预设 | 边长 | 物件放下 | 四家可达物件 | 船坞 / 船（其中只停船） | 关口守军改野怪 | 地下通道（引擎配对 / 不符） |
|---|---|---|---|---|---|---|
| 大陆 | 97 | 479/479 | 662/662 | 6 / 8（2） | 0 | 0 |
| 多岛 | 111 | 489/489 | 645/645 | 8 / 10（2） | 4 | 0 |
| 群岛 | 127 | 495/495 | 688/688 | 12 / 12（0） | 4 | 0 |
| 地下 | 97×2 层 | 487/487 | 670/670 | 6 / 8（2） | 0 | 8（4 对 / 0） |

- 无界面开局（`vcmiclient --headless --testmap`，HOME 指向临时目录）：
  - 4 张都打出了 Map loaded、Gamestate initialized，并开始处理 5 个玩家；
  - AI 在每张图上都移动了约 1,900–2,200 次；
  - 地下图上 AI 用了地下通道（日志里有 TeleportDialog）；
  - 除已知无害的 `battleGetFightingHero` 访问检查、`Mod not found: 'cultivation'`、NK2AI 子目标信息外，没有 ERROR。
- 截图（观战模式、按窗口截）：`results/mapgen/round7/phaseD/screenshot-seed1-{大陆,多岛,群岛,地下}.png`，四张都是冒险地图画面。
- 稳健性：seed 1–4 × 4 个预设共 16 张图，14 张干净。
  - 多岛-4：Z3 的 1 件宝物放不下（VCMI 把一段对角的窄陆地校正成了水）；
  - 地下-2：Z1 金丹禁制 1 处、Z3 地下洞 5 件放不下。
- 40 个种子统计（最终代码，seed 1–40）：

| 预设 | 成功 | 平均尝试（最多） | 按尝试的重试率 | 平均 / 最长耗时 | 按尝试的公平通过率 | 最大偏差平均 / 最大 |
|---|---|---|---|---|---|---|
| 大陆 | 40/40 | 1.62（4） | 38.5% | 5.4s / 15.6s | 80.0% | 7.8% / 10.0% |
| 内海 | 40/40 | 1.98（7） | 49.4% | 6.7s / 16.1s | 72.2% | 7.6% / 10.0% |
| 多岛 | 40/40 | 5.80（33） | 82.8% | 21.0s / 107.3s | 49.6% | 8.0% / 10.0% |
| 群岛 | 40/40 | 4.75（19） | 78.9% | 23.8s / 91.8s | 45.3% | 8.0% / 10.0% |
| 地下 | 40/40 | 1.93（5） | 48.1% | 6.6s / 17.6s | 67.5% | 7.9% / 10.0% |
| rotational | 40/40 | 1.70（5） | 41.2% | 1.4s / 2.4s | — | — |

- 修正小岛登岸滩之前，群岛是 39/40、平均尝试 9.28 次（大部分重试是“小岛接不到”）。
- 阶段 B、C 记录里的统计是在这些修正之前跑的，以本表为准。
- 预览：`results/mapgen/round7/phaseD/seed-1-{大陆,内海,多岛,群岛,地下}/preview.html`（最终代码）。
已知问题：
- VCMI 的地形校正会把窄陆地改成水。已做加宽浅滩、平滑海岸、加宽登岸滩、隧道 3 格宽，但对角方向一格宽的陆地还会被改掉（见多岛-4）。
- 朝南的海岸放不下船坞时，渡口只停一条船，买不了新船。
- 关口一侧被改成水时，关口守军改成同战力野怪（`gate_guard_as_monster`）。
- 小岛登岸滩旁加宽的两格如果原本是乱石，不会清成平地。
- 地下-2 的 Z3 地下洞有 5 件放不下，原因未查清。
- 无提交、无 CI。

## 2026-11-26 地图生成第七轮：困难地形费用差异（记录用户决定）
- 用户决定“先接受差异”：设定和 mapgen 仍以困难地形 = 2 点为准；导出时继续按灵脉写不同地表；不改模组，不改引擎。
- 已知差异：VCMI 里各灵脉的困难地形费用不同（荒地 125、沙/雪 150、沼泽 175，平地 100），mapgen 一律按 2 点算。
- 上船、下船的规则也和 mapgen 不同（见阶段 D）。
- 所以 mapgen 的公平检查（最大偏差 ≤ 10%）在 VCMI 里只是近似。
- SCHEMA.md 11.8 的“与 mapgen 规则的差别”下面已加一条“已知差异：困难地形费用”。
- 只改了文档，没改代码，不需要重跑测试。

## 2026-11-27 地图生成第八轮：按拿取节奏重测（map-objects-v02-r4b）调整
改动（mapgen/、tests/test_mapgen.py、SCHEMA.md；未提交）：
- **地下按波次分比例**：
  - 新选项 `underground_share_w1`，默认 0.10；命令行 `--underground-share-w1`；
  - `underground_share` 只作用于第二、三波，默认仍是 0.25；
  - 每个中立区按波挪到地下 3/3/2 件，原来是 8/3/2；
  - map.json 的 `underground.wave_share` 记各波比例；
  - 预设“地下”加了 `underground_share_w1: 0.10`；
  - 默认值放在配置 `options` 里，和其他选项一起，没有另设 `underground.wave_share` 配置段；
  - SCHEMA 11.1、11.7 已更新。
- **带水预设自动放大更保守**：
  - 公式：`size × √(land_area_factor × (1 − 0.15) / (1 − ratio))`，`water.land_area_factor = 0.9`；
  - 陆地面积 ≈ 0.9 × 97 格、0.15 水面时的陆地面积；
  - 新边长：内海 105 → 99，多岛 111 → 107，群岛 127 → 121；大陆、地下仍是 97。
- **中立区渡口**：
  - 中央区不是岛时，若有中立区没有可放渡口的海岸，原来只记提示、四区都不放渡口，违背“每个中立区 1 个渡口”；
  - 现在改为换子种子重试。40 个种子里大陆、地下各只多重试 1 次。
- **守军战力越界**：
  - 原因：GuardRoller 随机凑阵容时，30 次都凑不进区间就取最接近的那组。单兵战力粗、目标贴着区间边时会越界，例如矿点守军 4 只狌狌 = 4.2 < 4.5；
  - 改为主力数量 ±1、±2 调回区间；
  - 7 档 × 2 种物种池 × 20000 次抽样，越界次数从 36 降到 0。
- **重试**：
  - fair 模式下放物件或检查没过时，同一张布局换子种子再放最多 2 次（`map.content_retries`），还不行才重做布局；
  - 依据：复制一份布局 0.07 秒，重做布局约 2.3 秒；
  - `max_attempts` 只数布局；map.json 新增 `content_attempt`；rotational 不受影响。
- **为导出让路**：
  - 地下入口离禁制密室（含墙）至少 4 格。地下-2 放不下的原因：入口在密室墙和海之间一格宽的窄条上，导出时被平移进密室，堵住了 Z1 金丹禁制的访问格；
  - 等距物件不放在小岛上，并优先挑 2 格以内没有别的物件的格；
  - `vmap_mapping.shift.retry_extra` 从 3 改成 5。
- 测试新增 Round8Tests 3 项：守军战力区间、分波比例选项、自动边长；另改了 2 处断言（群岛边长 121、地下各波数量）。
验证：
- `python3 -m unittest discover -s tests`：134 项全部通过。
- seed 1–40 统计（“尝试”含同一布局重放物件；“布局”= 重做布局的次数）：

| 预设 | 边长 | 成功 | 平均尝试（最多） | 平均布局（最多） | 平均 / 最长耗时 | 按尝试的公平通过率 | 最大偏差平均 / 最大 |
|---|---|---|---|---|---|---|---|
| 大陆 | 97 | 40/40 | 1.98（8） | 1.57（4） | 5.3s / 21.8s | 69.6% | 7.7% / 10.0% |
| 内海 | 99 | 40/40 | 2.50（7） | 2.00（7） | 6.6s / 23.4s | 57.0% | 7.9% / 10.0% |
| 多岛 | 107 | 40/40 | 5.92（19） | 3.92（13） | 16.4s / 49.0s | 48.1% | 8.5% / 10.0% |
| 群岛 | 121 | 40/40 | 5.30（20） | 3.85（10） | 18.2s / 66.1s | 47.2% | 7.9% / 10.0% |
| 地下 | 97 | 40/40 | 2.02（6） | 1.77（4） | 5.9s / 16.3s | 64.2% | 7.9% / 10.0% |
| rotational | 97 | 40/40 | 1.70（5） | 1.70（5） | 1.3s / 2.2s | — | — |

- 对比第七轮：多岛平均 / 最长耗时 21.0s / 107.3s → 16.4s / 49.0s，群岛 23.8s / 91.8s → 18.2s / 66.1s。
- 导出稳健性：seed 1–4 × 大陆 / 多岛 / 群岛 / 地下，16/16 张物件全部放下，退出码 0。第七轮是 14/16。
- 覆盖安装 `XiuxianMapgen-seed1-{大陆,多岛,群岛,地下}.vmap`：

| 预设 | 边长 | 物件放下 | 四家可达物件 | 船坞 / 船（只停船） | 关口守军改野怪 | 地下通道 |
|---|---|---|---|---|---|---|
| 大陆 | 97 | 479/479 | 646/646 | 6 / 8（2） | 0 | — |
| 多岛 | 107 | 489/489 | 682/682 | 10 / 10（0） | 4 | — |
| 群岛 | 121 | 495/495 | 687/687 | 12 / 12（0） | 4 | — |
| 地下 | 97×2 层 | 487/487 | 654/654 | 6 / 8（2） | 0 | 8 个，引擎配成 4 对，与设计不符 0 处 |

- 无界面开局：4 张图都正常，Map loaded、Gamestate initialized、5 个玩家；AI 各移动约 1,900–2,500 次；地下图上 AI 用了地下通道；没有新的 ERROR。
- 截图：`results/mapgen/round7/phaseD/screenshot-seed1-*.png`，已覆盖为第八轮的图。
- 预览：`results/mapgen/round8/seed-1-{大陆,内海,多岛,群岛,地下}/preview.html`。
已知问题：
- 多岛、群岛按尝试的公平通过率仍只有 47–48%，最多 19–20 次尝试（13 / 10 次布局），主要是公平检查。没找到比“同一布局重放物件”更便宜的改法，布局级的公平检查本来就在布局末尾、放物件之前。
- `retry_extra` 改成 5 后，导出时物件最多可平移 8 格，在 VCMI 里的位置和 mapgen 的设计格可能差得更远（VCMI 里的公平性本来就是近似）。
- 第七轮已知的 VCMI 差异不变：上船下船规则、困难地形费用、窄陆地被改成水、只停船的渡口。
- 无提交、无 CI。

## 2026-11-27 · Codex · 骨架试玩的宝物和生物命名

- `cultivation-core` 的简体中文覆盖了 144 件宝物和 150 种生物。宝物采用 69 个设定名、补充 75 个，生物采用 29 个设定名、补充 121 个。逐条对应、出处和补充名审阅清单见 [NAMING.md](mods/cultivation-core/NAMING.md)。宝物说明引用设定效果，游戏仍按原配置结算。
- 翻译顺序由 `softDepends: ["chinese-translation"]` 固定。SDL3 试玩日志显示中文翻译在解析和加载两个阶段都先于 `cultivation-core`，两者均为 OK。用同一套 `libvcmi` 比对启用覆盖前后的翻译结果，909 个声明键全部生效，其余文本键无差异。新名与运行时城镇建筑、资源和地图物件名称无冲突。
- `tools/playtest.sh` 启动 SDL3 主菜单。无界面模式用同一配置加载既有骨架地图，Nullkiller2 推进至第 2 天。两次均无本次翻译加载报错。日志保留原有地下城音乐缺失和城堡建筑覆盖调试记录。运行证据在 `results/2026-11-27-naming/final/`，其中 `ui-text-probe.json` 记录了实际加载的宝物说明、四个城堡招募兵种的名称与描述、41 种地图守军的悬停文字及描述，以及保留术法名的符卷拾取提示。
- `python3 -m unittest discover -s tests -v` 共 139 项通过，其中命名专项 5 项。检查覆盖单双数名称、描述、拾取、独立能力文本、翻译顺序、内部注释、重复翻译键和重名。命名范围的 `git diff --check` 通过。
- 本会话的桌面控制未启用，英雄宝物栏、城镇招募、大地图悬停和兵种详情的实机截图待补。
- 范围外保留原版措辞，例如索萨专长的“剑士或十字军”和简介的“埃拉西亚”，壁垒的“半人马厩”、城堡力士院描述的“枪兵”、地图“随机巢穴”及法术“攻击加速”。炮术等技能说明仍引用原版战械称呼。

## 2026-11-27 · Codex · 宝物命名第二轮

- 144 件宝物中采用设定名 110 件、补充 34 件。§4.10 底材使用 69 个，九个凡器素件使用 §4.2 的地图小效果。剩余 9 个均为戒类底材。原版 11 个英雄戒位中一件为组合本体，其余十件已分配底材，具体例外列在 [NAMING.md](mods/cultivation-core/NAMING.md) 和命名测试中。
- 12 个组合本体采用设定套名。`wizardsWell` 对应聚灵，`ringOfTheMagi` 对应灵枢。49 个部件均说明原版合炼去向，其中 48 个使用同部位底材，太乙剑装的 `celestialNecklaceOfBliss` 因佩类底材用满而保留补充名清元玉佩。套装归属按设定部位标注，太乙剑装和玄武甲采用本轮指定的三槽口径。
- SDL3 同版 `libvcmi` 核对 909 条覆盖均生效，较第一轮只有 209 条宝物文本变化。生物翻译和命名表逐字一致。证据见 `results/2026-11-27-naming/round2/runtime-comparison.txt`。
- `python3 -m unittest discover -s tests -v` 共 141 项通过，耗时 205.949 秒。七项命名专项含新增的底材槽位、用尽及唯一性检查，以及“·”只连接设定称号和底材的检查。日志见 `.codex/naming-round2/final-tests.log`。本轮文件空白检查通过，实机截图按本轮要求暂缓。

## 2026-11-27 · Codex · 宝物命名第三轮

- §4.2 现行九个仙器名均分配给同部位的原版圣物。恢复流霞宝衣、三叠剑、守一佩、磐石盾、夺元戒、潮音螺，也恢复第二轮丢失的缩地履。§4.2 原文已删除 X9“斩将”。详见 [仙器对应](mods/cultivation-core/NAMING.md#仙器对应)。
- 留用 68 个 §4.10 底材。腾出的云锦法衣、雷纹剑、踏云履分别转给 `scalesOfTheGreaterBasilisk`、`ogresClubOfHavoc`、`bootsOfPolarity`。新增副器例外寒光匕，磐石盾占一件原版副器，其余七件的底材均已使用。144 件中，设定名 115 件，补充名 29 件。
- `ringOfTheMagi` 是唯一原版戒位圣物，显示为夺元戒。保留原组合关系，三个部件的说明同步改为合炼夺元戒。49 个部件的说明均以对应组合的当前新名结尾。SDL3 同版 `libvcmi` 比对 909 个覆盖键，较第二轮只有 33 个宝物文本键变化。证据见 `results/2026-11-27-naming/round3/runtime-comparison.txt`。
- 新增回归测试，检查现行九个仙器名各用一次、原版装备为圣物级且部位相符，以及已删除的 X9 未分配。`python3 -m unittest discover -s tests -v` 共 142 项通过，其中命名专项 8 项。最终日志为 `.codex/naming-round3/final-tests.log`，耗时 184.602 秒。本轮文件空白检查通过。

## 2026-11-27 · Codex · 地图物件、城镇建筑与资源命名

- 地图文本覆盖 976 键，包含 273 个物件名称对应项和默认访问、拾取、悬赏等提示。273 项中，设定 139、美术表 44、补充 84、沿用既有命名 6；另拟 48 个悬赏发布者名。九城 333 项建筑的名称和描述全部覆盖，设定 148、美术表 28、补充 157。八种资源采用五个骨架设定名及三个本轮指定的美术名。逐项来源、补充名和两份差异清单见 [NAMING.md](mods/cultivation-core/NAMING.md#地图物件城镇建筑与资源统计)。
- `cultivation-core` 在中文翻译、地图美术和城镇美术之后加载。城堡的 36 项美术内嵌建筑文案通过只包含 `name`、`description` 的文本补丁覆盖。地图、城镇及资源名和说明统一在中文翻译文件登记。
- 正式 SDL3 预览当时仍在运行，使用其 HOME 副本和同版 `libvcmi` 验证。逐键比对五个翻译文件，共 2,559 键全部匹配，宝物、生物和范围外文本与前轮一致。直接从风车运行时对象取得悬停“野生灵田（未访问）”、首次访问“每周期可采一次：灵木或灵矿 5 份”和再次访问提示。九城 333 项建筑名称、说明及据点 35 项清单均由运行时导出核对。八种资源的显示名、原战斗动画和战场配置一并核对，样本及日志在 `results/2026-11-27-naming-round4/`。
- `python3 -m unittest discover -s tests -v` 共 148 项通过，耗时 120.333 秒。其中命名专项 14 项，检查物件与建筑覆盖、资源名、占位符、重复键、内部注释和常见原版称谓。日志见 `.codex/naming-round4/release-tests.log`。当前会话没有桌面控制，未采集截图。地图作者自定义的字样、英雄传记和专长、法术与技能条目及阵营或城镇的专名仍保留其既有来源。

## 2026-11-27 · Codex · 第五轮地图物件命名复核

- 复核地图物件的 44 个美术表名称键，按设定核对原型后改写其中 25 键。共改 36 个地图对象和子类型的名称键，另改 9 个城镇建筑名称键，逐项来源见 [NAMING.md](mods/cultivation-core/NAMING.md#第五轮地图物件命名复核与重名处理)。地图物件 273 项中，设定 128、美术表 19、补充 120、沿用 6。城镇建筑 333 项中，设定 139、美术表 28、补充 166。
- 观星台用于灯塔，星轴改为引星坛。灵泉用于魔井，水车改为聚财水车。常规外部兵营沿用散修聚落，按周换募兵种的难民营改为散修客寨。四座元素祭坛、四处元素汇聚地与四灵巢穴各有独立名称。同步访问提示、19 条加成来源、3 条已引述的酒馆传闻和交易所的旧版文字索引。
- 新增 5 项专项检查。归并对应的引擎别名、副本和方向键后，259 个独立地图命名实体无重名。地图物件、城镇建筑和兵种的完整名称跨类无交集，同一城内无建筑重名。跨城同类设施可共名。地图端与同一件圣杯或符卷的装备名称一致，地图封灵宝匣与法器乾坤袋已分开命名。
- 用户的客户端仍在运行，使用正式预览 HOME 的副本，从 SDL3 同版 `libvcmi` 导出运行时文本。2,582 个声明键均匹配，较第四轮差异仅在 107 个地图文本键和 17 个城镇建筑文本键。风车悬停和访问样本、八种资源、战斗兵种与战场样本与上轮一致。中文翻译先于 `cultivation-core` 解析和加载，日志无错误，仍有旧版地下城音乐警告。导出和差异在 `results/2026-11-27-naming-round5/`。
- `python3 -m unittest discover -s tests -v` 全量 153 项通过，其中命名专项 19 项，耗时 120.080 秒。命名表 606 个地图和建筑条目均与对应翻译一致，运行时全文复查用户点名的旧称及原版变体共 15 种，均无命中。全量日志见 `.codex/naming-round5/final-tests.log`，改动文件空白检查通过。

## 2026-11-29 地图生成第九轮：自定义参数一步生成、导出、安装
改动（mapgen/、tests/test_mapgen.py、SCHEMA.md 第 11.1、11.8、11.9 节；未提交；没碰 engine、Mods 和 mods/cultivation-core）：
- 新文件 `mapgen/cli_options.py`：
  - `python3 -m mapgen` 和 `python3 -m mapgen.export_vmap` 共用同一份生成参数（`--symmetry`、`--preset`、`--water-ratio`、`--continents`、`--islands`、`--center-island`、`--underground`、`--caves`、`--underground-share`、`--underground-share-w1`、`--underground-center`）和数值解析；
  - 取值范围、组合由 `resolve_options` 统一校验；单独给出的参数覆盖 `--preset`。
- 一步到位：`python3 -m mapgen --seed N <参数> --install`。
  - `--install` 隐含 `--export`；另有 `--no-check`；
  - 导出直接用刚写出的 map.json，不重新生成。
- 给了 `--caves` 就自动开地下层；默认值不变。
- 文件名和地图名：
  - 安装文件名后缀只写与“默认值 / 预设”不同的项，如 `XiuxianMapgen-seed7-w30-c2-i6-cv4.vmap`；不带参数时与以前同名；
  - 游戏内地图名如 `修仙宗门争霸 · seed 7 · 水30% · 2陆 · 6岛 · 4洞`。
- 中文报错，写明参数名和合法范围：
  - 非法值，如 `--continents 3`；
  - rotational 加水面 / 地下；
  - 水面为 0 却要岛 / 大陆 / 中央岛；
  - 数值写错；
  - 生成失败时第一行写明所用参数、最常见的三种原因及次数，并给出建议。
- 修了两个生成问题：小岛数不是 4 的倍数时，余数小岛放在中央区周围，原来会被当成中央岛的岸。这类组合以前必定失败，seed 7 的示例组合 40 次全败。
  - 修法一：`build_shores` 不再把这些小岛的登岸滩当中央岛登岸滩；
  - 修法二：`sea_gates` 选中央岛岸边时排除小岛。
- 导出连通检查加严（vmap_tool）：
  - 渡口之后放的物件，还要求每座主城单独出发（主城格周围 8 格为起点）时，“放之前走得到的本出生区访问格”放之后仍走得到、本出生区的新物件也走得到；
  - 引擎读回里有玩家走不到全部物件时，导出退出码为 2；
  - 起因：seed 7 示例里 B3 主城出口被平移过来的伐木场和宝箱堵死，green 只到得了 2/676，原来的“所有主城一起出发”检查查不出来，退出码却是 0。
- 测试新增 Round9Tests 6 项：两个命令解析结果相同、`--caves` 开地下层与默认值、中文报错、文件名与地图名、命令行先校验参数、余数小岛组合能生成。
验证：
- `python3 -m unittest discover -s tests`：159 项全部通过（含用户自己的 test_cultivation_core_translations）。
- 默认值一致性：
  - 生成：7 个用例（默认 seed 1/7、群岛 2、地下 3、rotational 5、内海 4、多岛 6）的完整 map.json，与改动前的哈希完全相同；
  - 导出：5 个用例（默认 1/7、群岛 2、地下 3、rotational 5）的 vmap，`surface_terrain.json` / `underground_terrain.json` / `objects.json` 与改动前逐字节相同；header 只有地图名和创建时间不同。
- 一步到位 `python3 -m mapgen --seed 7 --water-ratio 0.3 --continents 2 --islands 6 --caves 4 --install`：
  - 生成：103×103，第 9 次布局尝试通过，最大偏差 8.6%；
  - 导出：495/495 件放下，引擎读回 2 层、日志问题 0 条；
  - 四家可达物件都是 676/676；船坞 10、船 10；地下通道 8 个，引擎配成 4 对，与设计不符 0 处；退出码 0；
  - 安装为 `XiuxianMapgen-seed7-w30-c2-i6-cv4.vmap`，游戏内名 `修仙宗门争霸 · seed 7 · 水30% · 2陆 · 6岛 · 4洞`；
  - 无界面开局：Map loaded、Gamestate initialized、5 个玩家，AI 移动 2352 次，用了地下通道，没有其他 ERROR；
  - 截图：`results/mapgen/seed-7-w30-c2-i6-cv4/screenshot-seed7.png`。
- 导出稳健性：seed 1–4 × 大陆 / 多岛 / 群岛 / 地下，16/16 物件全部放下，没有玩家走不到。
- seed 1 的四张预设图重新安装，内容不变，换成带参数的地图名。
- 抽查非预设组合（每组 seed 1–3，最多 40 次布局）：
  - 都成功：水 0.4 + 4 陆 + 3 岛、水 0.2 + 2 岛、水 0.3 + 2 陆 + 2 洞、水 0.45 + 10 岛 + 中央岛、水 0.15 + 1 洞、水 0.6 + 4 陆 + 12 岛、水 0 + 4 洞、群岛 / 多岛 + 4 洞；
  - 群岛 + 8 洞：3 个 seed 都失败，主要卡在“主城→最近地下入口”的公平检查。
已知问题：
- 群岛 + 8 洞生成失败；多岛、群岛加地下层能生成但很慢（15–40 次布局，1–2.5 分钟）。
- `export_vmap` 内部连通模型里，船只能从停船格登，跨大陆的路不完整，所以只核对“本出生区”。全图可达仍以引擎读回为准。
- 无提交、无 CI。

## 2026-11-29 地图生成第十轮：全图一片海、海上进攻、河道入海
改动（mapgen/、tests/test_mapgen*.py、SCHEMA.md 第 11.3 / 11.6 / 11.8 / 11.10 节；未提交；没碰 engine、Mods 和 mods/cultivation-core）：
- **铺水**（water.py）：
  - 地图外圈 `water.outer_ring` = 3 格必为海；
  - 其余水面从已有的海往里按势逐格长（`_grow_sea`），平滑、补陆桥之后把不连强制海（外圈、海峡、中央环海）的水面（死水）填成陆地；
  - 出生区只留一块陆地，最后一次沉掉的碎块不挨海时换子种子；
  - 删掉已不起作用的配置 `min_lake`、`birth_corner_cells`。
- **内海特例**：中央环海要接外海就得把一个中立区切成两半，所以单独一片，由 Z0–Z3 四个海路渡口连着。
- **海上进攻**：
  - 出生区港口（渡口周围 5×5）外的岸边一律礁岸，路、通道也不例外；主城挨海、港口外还有能靠岸的岸边时换子种子；
  - 新增布局公平三行：主城→顺时针 / 逆时针相邻家港口（坐船），主城→最近别家港口（坐船），都按登船 2、每格 1、上岸 2；
  - 出生区港口的位置纳入配对：步行路程窗口 ±4，候选按方位均匀抽 14 个，四家组合穷举，取四行最大比值最小的一组；同样均衡时选离关口远的。
- **河道入海**：
  - 只在分界碰得到海（按只属于这一对分区的分界格判断）的两区之间设河道，否则改成山脉；河口不再改成山；
  - 地表层里河道、浅滩是陆地；
  - 导出：河道是陆地 + 河流贴图 + 障碍物，浅滩是陆地 + 河流贴图；取消浅滩加宽。
- **新检查“水域连通”**（checks.py）：外海一片；没有渡口少于 2 个（来自不同分区）的水域；每条河道至少一端入海、不接湖；每个渡口挨着可登船的水。
- **map.json `water` 新增**：
  - `seas`：每片水域的格数、是否外海、渡口、渡口所在分区；
  - 渡口的 `sea`、`boat_exit`、`board_cells`；
  - `landing`：各分区可登陆的岸格，出生区的标明属于哪个港口。
- **导出读回**：
  - vmap_tool check 新增按船走法划分的水域（`seaSizes`、`boatSeas`）和探测格（`--probes`）；
  - export 的 `sea_check` 核对：河道不可走、浅滩可走、mapgen 同片水域的渡口在引擎里也同片、每家港口能靠岸；有不符时退出码 2。
验证：
- `python3 -m unittest discover -s tests`：160 项全部通过。新增 WaterMapTests.test_one_sea_no_dead_water，改了河道两处旧断言，导出测试加了 sea_check 断言。
- seed 1–40（“尝试”含同一布局重放物件；括号里是第八轮）：

| 预设 | 边长 | 成功 | 平均尝试（最多） | 平均布局 | 平均 / 最长耗时 | 水域片数 | 死水格 | 水面比例 平均（最小–最大） |
|---|---|---|---|---|---|---|---|---|
| 大陆 | 97 | 40/40 | 2.90（7）（1.98） | 2.52 | 7.3s / 18.9s（5.3s） | 每张 1 | 0 | 0.150（0.150–0.150） |
| 内海 | 99 | 40/40 | 3.42（12）（2.50） | 3.05 | 8.5s / 29.2s（6.6s） | 每张 2（外海 + 中央海） | 0 | 0.250（0.249–0.250） |
| 多岛 | 107 | 40/40 | 9.25（32）（5.92） | 7.65 | 25.1s / 90.1s（16.4s） | 每张 1 | 0 | 0.348（0.337–0.359） |
| 群岛 | 121 | 39/40 | 8.21（27）（5.30） | 7.18 | 31.4s / 149.7s（18.2s） | 每张 1 | 0 | 0.490（0.459–0.500） |
| 地下 | 97 | 40/40 | 3.23（10）（2.02） | 3.12 | 8.7s / 21.8s（5.9s） | 每张 1 | 0 | 0.150（0.150–0.150） |
| rotational | 97 | 40/40 | 1.70（5） | 1.70 | 1.1s / 2.0s | 0（全陆地） | 0 | — |

- 所有成功图的最大偏差都不超过 10%；海上三行的最大比值都不超过 1.10。
- 群岛 seed 29 失败：40 次布局里最好的一次，顺时针 / 逆时针相邻家港口的比值是 1.22 / 1.23。该种子的 44 次失败尝试里，海上进攻三行分别出现 21 / 20 / 14 次。
- 大陆 seed 1–10 的 14 次失败尝试里，海上三行合计出现 9 次。
- 导出安装（seed 1 四张预设 + seed 7 自定义）：
  - 五张都是物件全部放下、四家可达全部物件、退出码 0；
  - 引擎水域都是 1 片（内海预设没有导出安装）；
  - 河道读回可走 0 格；被改成水的河口格：大陆 2、多岛 0、群岛 4、地下 3、seed 7 4 格；浅滩全部可走；mapgen 同片水域被改断 0 处；四家港口都能靠岸；
  - 内海 seed 1 另导出到临时目录核对过：引擎 2 片水域，与设计相同。
- 无界面开局：五张都正常（Map loaded、Gamestate initialized、5 个玩家），AI 移动约 2,500–2,900 次，日志里有大量坐船记录，没有其他 ERROR。
- 截图：屏幕锁着（screencapture 全黑），游戏截图没拍成。用 map.json 画了地形总览 `results/mapgen/round10/*/overview.png`：外海蓝、河道青、浅滩黄、出生区可登陆岸格橙、渡口红框、主城白框。预览在同目录的 preview.html。
已知问题：
- 多岛、群岛重试明显变多（平均尝试 5.9 → 9.3、5.3 → 8.2），群岛 1 个种子失败。主要原因是海上进攻三行：港口间坐船约 90–150 点，±10% 只容 10 格左右，各家海岸线结构不同，穷举组合后仍常有超出。
- 大陆 15% 水面里，外圈占去约 12%，内陆海湾很少。
- 河口一两格会被 VCMI 地形校正改成水，船能开进一两格，过不了河。
- 港口穷举每次布局多花约 1–2 秒。
- 无提交、无 CI。

## 2026-11-29 地图生成第十轮补充：海上进攻三行容差放宽到 1.20
改动（mapgen/、tests/test_mapgen.py、SCHEMA.md 第 11.10 节；未提交）：
- **配置**：`fairness.sea_tolerance = 1.20`，只用于海上进攻三行（主城→顺时针 / 逆时针相邻家港口、→最近别家港口，坐船）。
  其余所有公平行仍按 `tolerance` = 1.10，所有预设统一。
- **港口配对**：先满足“主城→本家渡口 ≤ 1.10、海上三行 ≤ 1.20”，满足的组合里再挑最大比值最小的；同样均衡时离关口远的优先。
- **输出**：
  - `fairness.rows[]` 新增 `tolerance`，海上三行另有 `kind = "sea"`；
  - `fairness.max_ratio` / `worst` 只看非海上行，海上三行另给 `sea_tolerance`、`sea_max_ratio`、`sea_worst`；
  - 预览页公平检查表每行显示自己的容差；检查摘要里单独写海上三行。
- **测试**：WaterMapTests 加了断言：每行容差、海上行标记、`max_ratio` ≤ 1.10、`sea_max_ratio` ≤ 1.20。
验证：
- `python3 -m unittest discover -s tests`：160 项全部通过。
- seed 1–40（“尝试”含同一布局重放物件；括号里是第十轮 1.10 时的数）：

| 预设 | 成功 | 平均尝试（最多） | 平均布局 | 平均 / 最长耗时 | 海上三行最大比值 平均 / 最大 | 其中 >1.10 的图 | 其余行最大偏差 平均 / 最大 | 水域 / 死水 |
|---|---|---|---|---|---|---|---|---|
| 大陆 | 40/40（40） | 2.33（5）（2.90） | 2.02（2.52） | 6.7s / 16.0s（7.3s） | 1.082 / 1.158 | 11 | 8.1% / 10.0% | 1 片 / 0 |
| 内海 | 40/40（40） | 2.73（12）（3.42） | 2.20（3.05） | 7.8s / 31.3s（8.5s） | 1.092 / 1.178 | 12 | 8.3% / 10.0% | 2 片 / 0 |
| 多岛 | 40/40（40） | 6.83（22）（9.25） | 5.08（7.65） | 20.1s / 60.4s（25.1s） | 1.099 / 1.192 | 14 | 8.6% / 10.0% | 1 片 / 0 |
| 群岛 | 40/40（39） | 6.22（41）（8.21） | 5.03（7.18） | 22.7s / 149.6s（31.4s） | 1.109 / 1.189 | 21 | 8.0% / 10.0% | 1 片 / 0 |
| 地下 | 40/40（40） | 2.65（10）（3.23） | 2.60（3.12） | 8.2s / 24.3s（8.7s） | 1.088 / 1.190 | 11 | 8.0% / 10.0% | 1 片 / 0 |
| rotational | 40/40 | 1.70（5）（1.70） | 1.70 | 1.3s / 2.3s | — | — | — | 无水 |

- 群岛 seed 29 能生成了：第 37 次布局、共 41 次尝试通过，用时 149.6 秒（布局上限 40 次）。
- **安装图**：
  - 只有群岛 seed 1 的内容变了（第 6 次布局通过，原来第 9 次），已重新导出并安装 `XiuxianMapgen-seed1-群岛.vmap`：
    - 导出：121×121，495/495 件放下，四家可达物件 681/681，船坞 12、船 12，引擎水域 1 片；
    - 水路读回：河道 203 格，可走 0 格、被改成水 0 格；浅滩 6 格全部可走；港口都能靠岸；
    - 无界面开局正常：AI 移动 2742 次，没有其他 ERROR。
  - 大陆、多岛、地下 seed 1 和 seed 7 自定义图逐格比对地形、地表、分区、物件、地下层，都未变，未重装。
- 预览与总览图已用最终代码重新生成：`results/mapgen/round10/*/preview.html`、`overview.png`。
已知问题：
- 群岛 seed 29 只在第 37 次布局才通过，离 40 次上限很近；群岛最长耗时约 150 秒。
- 海上三行放宽后，约四分之一到一半的图（群岛 21/40）这三行实际比值在 1.10–1.20 之间，最大 1.19。
- 游戏截图仍待屏幕解锁后补拍。
- 无提交、无 CI。

2026-11-30 · Claude：剑修山门城镇曲（壁垒 `Rampart`）。

- 生成：本会话没有加载 Mureka MCP 工具，改用脚本调用同一接口 `POST /v1/instrumental/generate`（model auto，实际 mureka-9.5），提示词是文档里的 Mureka 描述（849 字）。一次返回两版：188.5 秒和 194.9 秒，扣 30 积分，余额 955。用户选第 2 版。
- 处理：裁到 194.4 秒（193.99 秒后是静音），末尾 1.5 秒淡出，-14 LUFS，`alimiter=limit=0.79:level=0`，44.1 kHz / 256 kbps。复测 -14.1 LUFS，峰值 -1.8 dBFS。
- 安装：`hero-sprite-test/content/Music/Rampart.mp3`（测试模组）。
- 实机：用 `build-sdl3/bin/vcmiclient`、`HOME=build/sdl3-preview-home` 启动到主菜单，日志加载了 `hero-sprite-test/mod.json`，`MUSIC/RAMPART` 被发现 2 次（原版加模组覆盖）。客户端收到 SIGTERM 没有退出，用 kill -9 关掉了本次启动的那一个进程；启动前确认没有其他客户端在运行。
- 未验证：没有进壁垒城镇实际听到播放；没有做主观听感验收。无 CI、无提交。

2026-12-04 · Codex：额外小岛内容。

- 新增 `water.island_content`：每岛从宝库/仙洞遗迹/坐化洞府抽1件，再从储物袋/宝物点/灵物抽1–2件；中立区按岛序号共享模板、守军与奖励。中央宝库/宝物点必为宝器，中央洞府英雄为金丹，中央奇遇用元婴守军。
- 岛奖励带 `island: true`，不计大陆预算、不分波、不参与大陆路程公平比较；仍检查重叠、可通行和四家主城可达。水域摘要列出每岛内容ID，预算摘要单列奖励数量。
- 生成及引擎导出：内海seed1/7（4岛，布局尝试索引2/1）；多岛seed1/7（8岛，0/0）；群岛seed1/7（12岛，1/2）；内海seed3加islands=6（6岛，2，其中2个中央周边岛）。各图每岛2–3件、恰好1建筑，四区同组多重集合相同，所有生成检查通过，岛上物件全部导出、全图物件放置失败0、日志问题0；四家主城可达分别662/669/695/686/708/719/699件（均等于全部可访问物件数）。证据：`results/mapgen/island-content/validation*.log`、各图 `.build.log.report.json` / `.check.log.report.json`。
- 默认seed7（不加水域参数）与修改前逐字段比较：除 `params.config_sha1`（新增配置的必然变化）外完全一致。
- rotational + islands=4：现有参数契约明确禁止水域，与修改前相同，返回说明性ValueError；未扩展旋转水域生成。
- 取舍：增大半径至3/最小25格导致内海seed7在40次布局内失败，已撤回；最终保留半径2/最小9格，岛内清为平地、登岸路径保留，并开放小岛岸线以容纳建筑占地与访问格。因此可以从更多岸格登陆，原海路守军仍在原登岸滩。海峡传送阵islet未改。
- 本地回归日志：`results/mapgen/island-content/tests-final.log`、`tests-vmap-final.log`。最初回归中原预算断言将岛奖励算进总数而失败，已修正为过滤island；新增同组奖励与不分波测试。
- 未提交，无CI；已有engine子模块差异未修改。
- 最终结果：mapgen相关完整回归45项通过（164.682秒）；预算摘要单列调整后补跑VCMI导出回归8项通过（37.689秒）。compileall与git diff --check通过。
