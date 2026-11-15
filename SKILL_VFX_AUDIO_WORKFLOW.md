# 英雄技能特效预演工作流与音效 Prompt 规范

更新日期：2026-11-05  
整理：Codex  
适用项目：`/Users/jin/Projects/battle_hero3`

本文记录当前网页预演实际采用的流程，并以最新确认的音效规则为准：**视觉按动作与图层编排；声音只描述少数关键变化，重点写清开头和结尾。**

## 1. 当前成果与使用入口

当前页面包含四宗英雄、11项主动技能，以及七星符阵独立触发的第12段音效。默认展示「华丽版 · 分层演出」，可以切回「原版 · 简洁命中」比较。华丽版使用24组素材、1106帧特效，音效由SeedAudio生成。

手动启动：

```sh
python3 /Users/jin/Projects/battle_hero3/skill_preview_server.py
```

然后打开 [本地技能预演网页](http://127.0.0.1:4180/)。服务已经运行时直接访问即可；在启动服务的终端按 `Ctrl+C` 停止。需要通过这个服务重新生成音效。

当前工具分工：Python标准库提供本地服务；浏览器Canvas展示角色与特效序列；Web Audio控制声音；Node运行现有SeedAudio参考脚本；FFmpeg处理音频。重新导出图片及运行图片资源检查时还需要Pillow。

## 2. 完整工作流

**读取技能描述 → 筛选素材 → 整理透明序列 → 编排施法、特效与受击 → 网页检查 → 编写简洁音效Prompt → SeedAudio生成 → 同步试听与调整 → 保存版本与资源。**

### 第一步：从技能含义确定演出

读取现有技能描述，先明确施法者、作用对象、攻击或辅助性质，以及是否包含位移、召唤、持续驻留或独立触发事件。展示沿用现有技能含义，不通过增加视觉命中次数改变实际伤害、冷却或结算规则。

为每项技能写一句演出描述，例如：

- 万剑归宗：剑阵起势，飞剑连续攻击，剑气消散。
- 剑遁：原位遁离，落点现身，剑光退去。
- 召唤符兵：召唤阵与光柱展开，符兵现身，余光消退。
- 七星符阵：布阵、驻留、敌军触阵；布阵与触阵分别处理。

技能描述来源：[spells.json](/Users/jin/Projects/battle_hero3/engine/Mods/cultivation/Content/config/spells.json)。网页当前展示内容见 [manifest.json](/Users/jin/Projects/battle_hero3/art_assets/skill-preview/manifest.json)。

### 第二步：从素材库筛选完整特效

候选来自「Spine技能特效」「Spine特效与序列帧」。当前华丽版主要使用A16包已有的PNG序列，源目录为 `/Users/jin/Downloads/A16-2200套 spine骨骼动画特效PNG序列帧`；具体序列路径以资源清单为准。

先用缩略联系表筛选颜色、轮廓和题材，再检查多个时间点或连续播放，确认起势、高潮、收尾是否完整。单张最亮的画面不能代表整段动画。

选型重点是技能辨识度：剑修使用冷色剑气与金属锋芒，体修突出地面冲击和重量，魔修使用血焰、魂气或旋风，符修使用符印、雷电、光柱与净化光效。华丽感来自完整变化与合理分层，同时保持人物和目标可辨认。

每段素材保留名称、素材包、源目录、源帧数、保留帧范围、裁剪坐标与校验值，方便追溯和替换。当前记录见 [rich-effects.json](/Users/jin/Projects/battle_hero3/art_assets/skill-preview/rich-effects.json)。

### 第三步：整理可稳定播放的透明序列

当前网页以透明帧序列展示角色和特效。角色沿用项目已有动作；特效采用以下整理方式：

1. 按帧序号整理，保留中间帧及原有顺序，只去除首尾不可见帧。
2. 为整段序列计算共同裁剪框，所有帧使用相同坐标，避免逐帧裁剪造成抖动。
3. 保留透明通道和锚点，区分贴地、角色中心、胸口、目标及落点。
4. 当前华丽版导出为无损WebP，最长边最多760像素；30FPS是本次预演的编排选择，源素材没有可信帧率记录。
5. 普通透明素材使用正常混合；带黑底的发光段按素材单独使用 `screen`，避免把所有颜色都冲淡。

导出入口：[基础角色与原版特效导出](/Users/jin/Projects/battle_hero3/.codex/skill-web-preview/export.py)、[华丽版序列导出](/Users/jin/Projects/battle_hero3/.codex/skill-vfx-rich/export.py)。这些脚本依赖本地源素材和选型记录，调整资源时使用，日常启动网页不需要重跑。

### 第四步：编排施法、特效与受击

将一项演出组织为起势、地面层、主体效果、命中反应及余光。按技能需要选择图层，不必为每项技能套齐全部层次。

| 部分 | 当前约定 |
| --- | --- |
| 角色施法 | 复用角色原有第31组（施法组）的帧，保留裁剪边距与共同锚点；1×时按45FPS播放，施法中间帧作为释放基准。 |
| 特效图层 | 指定素材、位置、宽度、开始事件、延迟、透明度、贴地压缩及是否循环。 |
| 层次与站位 | 地面阵纹位于角色下方；主体效果对应施法者、目标、友军、召唤点或位移落点。 |
| 受击 | 从实际视觉命中时刻开始播放完整受击序列；当前目标6帧、15FPS，共约0.4秒，之后回到待机。 |
| 辅助技能 | 位移、分身、召唤、增益及净化不触发无关敌军的受击动作。 |
| 演出结束 | 时间轴覆盖最后一个图层、完整受击与音效尾部，避免提前切断。 |

具体图层配方在 [rich-scene.mjs](/Users/jin/Projects/battle_hero3/art_assets/skill-preview/rich-scene.mjs)，动作与事件时间在 [scene.mjs](/Users/jin/Projects/battle_hero3/art_assets/skill-preview/scene.mjs)，绘制及播放控制在 [app.mjs](/Users/jin/Projects/battle_hero3/art_assets/skill-preview/app.mjs)。

视觉可以保留多次命中、错峰和细节变化；编写音效时将它们概括为一个连贯的声音过程，不必逐项翻译成时间指令。

### 第五步：先把画面检查清楚

先用1×观察整体节奏，再用0.5×、0.25×和时间轴检查动作、锚点及边界。依次确认施法动作可见、特效作用对象正确、受击完整、余光自然结束，并比较华丽版与原版。

切换技能、暂停和拖动时间轴后，应停止旧声音，避免叠播。当前页面只保留所需的华丽版图像缓存；增加素材后仍需注意加载量与解码内存。

## 3. 音效 Prompt 写作规则

### 写作原则

**通常只写「主体＋收尾」两段；位移、召唤等确有明显转折时，写三段。** 这是本项目当前采用的写作约定，不是SeedAudio官方接口的硬性段数限制。

- 开头：写清第一种可辨识的声音，以及如何迅速进入技能主体。
- 主体：保留核心音色、力度、运动感和持续感，如连续剑雨、厚重岩石冲击、持续环绕的旋风。
- 结尾：写清主体如何停止，余韵如何自然衰减，并说明结束时安静。
- 每个关键阶段用一句清楚的话，公共要求用一句话说明「纯技能音效，无人声、无音乐」。
- 时间范围要宽，只标主要变化。小数位用于表示边界，不代表需要细分成很多短片段。
- 总时长根据当前视觉演出确定，给收尾留出空间。

### 不再使用的写法

不写每一剑、每一波、每颗火花的精确时点；不要求目标之间相差0.12秒；不规定旋风圈数、粒子颗数或符文扣合次数；不在极短时间内反复切换蓄力、命中、静音和再次蓄力。

例如，万剑的声音主体概括为「持续连绵的剑雨，飞剑破空与金属斩击交织」，不再要求模型分别执行三波命中。也避免同时写「单次短促事件」和「持续连续攻击」等相互冲突的要求。

### 时间零点

使用 `[开始秒数s: 结束秒数s]`，例如 `[0.00s: 1.90s]`。数字表示音频文件内的时间。

| 音轨 | 0秒代表什么 | 当前网页位置 |
| --- | --- | --- |
| 普通技能时间标记音轨 | 英雄开始施法 | 时间轴约0.35秒 |
| 符阵灼烧 `formationTrigger` | 敌军触阵 | 华丽版时间轴约3.40秒 |

布阵音只负责布阵与稳定，触阵声由独立音轨负责。旧版无时间标记音轨仍按其原命中起点播放，版本回退会恢复对应起点。

### 通用模板

```text
修仙游戏纯技能音效，无人声、无音乐；时间范围只控制主要变化和收尾。
【技能名称】，总长【总时长】秒。
[0.00s: 主体结束秒数s] 开头【辨识声音】引出【核心动作与音色】，保持【整体力度、运动或持续感】。
[主体结束秒数s: 总时长s] 【主体声音】停止，【余韵】自然减弱，结尾完全安静。
```

使用前将模板中的中文占位项替换成实际内容和数字。确需三段时，把主体拆成两个有明确含义的阶段，例如「遁离原位 → 落点现身」，再接收尾。

### 当前实际示例：万剑归宗，两段

```text
修仙游戏纯技能音效，无人声、无音乐；时间范围只控制主要变化和收尾。
万剑归宗，总长2.60秒。
[0.00s: 1.90s] 开头清亮剑鸣迅速引出持续连绵的剑雨，飞剑破空与锐利金属斩击交织，气势逐渐增强，保持整段连续攻击的流动感。
[1.90s: 2.60s] 剑雨停止，清冷剑鸣和气流余韵自然变弱，结尾完全安静。
```

### 当前实际示例：剑遁，三段

```text
修仙游戏纯技能音效，无人声、无音乐；时间范围只控制主要变化和收尾。
剑遁，总长2.85秒。
[0.00s: 0.80s] 开头锋利剑气划开空气，迅速收束并掠向远处，表现化为剑光离开原位。
[0.80s: 1.70s] 落点出现清脆的空间弹开和轻巧剑鸣，声音凝实，表现角色重新现身。
[1.70s: 2.85s] 残留剑气轻轻旋散，金属余鸣自然衰减，结尾完全安静。
```

完整现用提示词见 [prompts.json](/Users/jin/Projects/battle_hero3/audio_assets/skill-sfx/prompts.json)。优先读取每项 `fullPrompt`；缺少该字段时才拼接 `commonPrompt` 和该项 `prompt`。

## 4. 生成、编辑与版本回退

1. 在网页选择英雄、技能和华丽版演出。七星符阵另有布阵音／灼烧音的编辑选择。
2. 在「完整音效提示词」中修改内容。草稿保存在当前浏览器，编辑本身不会更换正在使用的声音。
3. 点击「重新生成音效」。服务一次运行一项任务，期间仍可试听当前版本。
4. 成功后发布新音频及其真实提示词；失败保留原版本。
5. 用「单独试听」检查原速音色，再用1×同步播放检查开头、持续感、主要变化与收尾。
6. 不满意时，每次优先调整一个主要问题，如开头不明显、主体过短或尾音过长；继续保持简洁阶段，不增加细碎时间指令。
7. 需要比较时，在历史版本中选择并使用旧版本。音频、完整提示词及播放起点一起恢复。

慢放会同时降低音效速度和音调，因此音色判断以1×或单独试听为准。

调用复用 [test_api参考脚本](/Users/jin/Tools/test_api/src/huoshan-tts-audio.ts) 的 `custom` 模式，模型为 `seed-audio-1.0`。当前使用进程环境或 `/Users/jin/Tools/test_api/.env` 中的 `HUOSHAN_TTA_API_KEY`，调用时映射到参考脚本要求的变量名；文档和网页只记录变量名。

## 5. 音频处理与交付约定

交付格式为48kHz、PCM16、立体声WAV。对带时间标记的结果保留音频零点与内部静音，不进行时间拉伸。

总长取所有时间范围结束值的最大值：过长裁尾，短缺不超过0.2秒可补尾部静音，明显不足则拒绝发布。处理还包括音量整理和极短的边缘淡入淡出，并检查有效声音、裁切后的信号和削波。不要再用旧的整体裁静音流程处理这类音轨，以免把起点提前。

成功发布后，同步更新规范音频目录、网页音频、原生音效副本和下载包。原始输出、实际请求Prompt和历史版本均保留。

| 内容 | 位置 |
| --- | --- |
| 完整提示词与当前音频记录 | [prompts.json](/Users/jin/Projects/battle_hero3/audio_assets/skill-sfx/prompts.json)、[manifest.json](/Users/jin/Projects/battle_hero3/audio_assets/skill-sfx/manifest.json) |
| 原始输出／处理后WAV | [raw](/Users/jin/Projects/battle_hero3/audio_assets/skill-sfx/raw)、[wav](/Users/jin/Projects/battle_hero3/audio_assets/skill-sfx/wav) |
| 历史版本与索引 | [versions](/Users/jin/Projects/battle_hero3/audio_assets/skill-sfx/versions)、[versions.json](/Users/jin/Projects/battle_hero3/audio_assets/skill-sfx/versions.json) |
| 网页音频与播放元数据 | [assets/audio](/Users/jin/Projects/battle_hero3/art_assets/skill-preview/assets/audio)、[sound-manifest.json](/Users/jin/Projects/battle_hero3/art_assets/skill-preview/sound-manifest.json) |
| 原生音效副本 | [游戏技能音效目录](/Users/jin/Projects/battle_hero3/engine/Mods/cultivation/Content/Sounds/cultivation/skills) |
| 下载包 | [skill-sfx-seedaudio.zip](/Users/jin/Projects/battle_hero3/audio_assets/skill-sfx/skill-sfx-seedaudio.zip) |
| 生成和安装服务 | [skill_preview_server.py](/Users/jin/Projects/battle_hero3/skill_preview_server.py) |
| 调用与音频处理 | [skill_audio.py](/Users/jin/Projects/battle_hero3/skill_audio.py) |
| 网页提示词编辑器 | [audio-editor.mjs](/Users/jin/Projects/battle_hero3/art_assets/skill-preview/audio-editor.mjs) |

## 6. 验收与后续迭代

每次调整后检查：

- 人物有完整施法动作，素材不抖动、不出现意外黑底，位置与层次合理。
- 伤害技能的受击从命中开始完整播放，辅助技能不误触发受击，时间轴容纳所有尾部。
- Prompt保留少数关键阶段，开头和结尾明确，普通技能与触阵音零点正确。
- 生成后的真实Prompt与当前音频一致；切换、暂停、拖动和回退正常。
- 1×同步播放时声音有正确的整体节奏、持续感和收尾；不能只凭文件时长或波形判断听感满意。
- 文件能够解码，音量无削波，网页及交付目录内容一致。

相关本地检查命令如下。当前已配置Pillow的Python位于下列路径；更换环境时换成具备对应依赖的解释器。

```sh
cd /Users/jin/Projects/battle_hero3
/Users/jin/.pyenv/versions/3.12.12/bin/python3 -m unittest discover -s /Users/jin/Projects/battle_hero3/tests -p 'test_skill_web_preview.py' -v
/Users/jin/.pyenv/versions/3.12.12/bin/python3 -m unittest discover -s /Users/jin/Projects/battle_hero3/tests -p 'test_skill_audio*.py' -v
node --test /Users/jin/Projects/battle_hero3/.codex/skill-web-preview/scene.test.mjs
```

当前网页是视觉与声音预演，不执行战斗数值、冷却和网络结算。华丽版视觉主要接入网页，原生游戏仍使用原有视觉及HIT音频触发方式；虽然WAV会同步复制，原生时序与听感仍需独立验收。SeedAudio时间标记用于整体编排，不保证逐帧对齐。

后续更换特效时，先确定新的视觉长度与主要变化，再更新音效Prompt。继续沿用「少数关键阶段、明确开头与结尾」的规则。

## 7. 当前事实的核对来源

- [网页预演说明](/Users/jin/Projects/battle_hero3/art_assets/skill-preview/README.md)
- [音效资源说明](/Users/jin/Projects/battle_hero3/audio_assets/skill-sfx/README.md)
- [华丽版素材与演出记录](/Users/jin/Projects/battle_hero3/.codex/skill-vfx-rich/review-report.md)
- [最新简化Prompt记录](/Users/jin/Projects/battle_hero3/.codex/skill-audio-simple/review-report.md)

本文中的数量、时长和路径是2026-11-05的当前状态。资源更新后，以对应清单和当前音频版本为准；较早的逐击时间提示词只作为历史版本保留。
