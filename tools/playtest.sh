#!/bin/bash
# 2026-11-24 · Claude：骨架试玩启动脚本（第 1 周周日 2026-11-29 试玩用）。
# 2026-12-01 · Claude：第 2 周正式试玩——打开 cultivation-ui（资源栏已有息壤、陨铁）和 cultivation-battle，已有的试玩目录每次启动都校正模组列表。
#
#   tools/playtest.sh            第一次运行时建 build/playtest-home，然后启动 SDL3 客户端
#   tools/playtest.sh --reset    删掉 build/playtest-home 的配置（存档保留）后重建
#   其余参数原样传给 vcmiclient（如 --testmap、--spectate 自测用）
#
# 用 build-sdl3（大地图着色器只有 SDL3；SDL2 的 build/ 自 2026-11-16 起编译不过，见 README）。
# 启用模组（PLAYTEST_MODS）：vcmi、中文翻译、cultivation-town、cultivation-audio、cultivation-map、cultivation-ui、cultivation-battle、cultivation-core。
# 不启用：旧的四宗 cultivation 模组（作废）、测试模组 hero-sprite-test（不进试玩环境）、roe-demo。
# 模组列表每次启动都按 PLAYTEST_MODS 写回 default 预设（其余设置、校验记录保留）；要临时换模组就改这个变量。
# 冒险 AI 用 Nullkiller2（已有的预览 HOME 写死成 EmptyAI，AI 什么都不做）。
# 随机地图默认选 cultivation-core 的“修仙骨架 2-4 人”模板、中号 72×72 单层（levelMapLayers [0]，旧字段 levels 已不起作用）、3 家（1 人 + 2 电脑），开局界面里可以改。
# 原版数据（Data、Mp3、中文翻译模组）链接到 ~/Library/Application Support/vcmi。
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
BIN="$ROOT/build-sdl3/bin"
PLAY_HOME="$ROOT/build/playtest-home"
VCMI_DIR="$PLAY_HOME/Library/Application Support/vcmi"
SRC="$HOME/Library/Application Support/vcmi"
PLAYTEST_MODS="vcmi core chinese-translation cultivation-town cultivation-audio cultivation-map cultivation-ui cultivation-battle cultivation-core"

if [ "${1:-}" = "--reset" ]; then
	rm -rf "$VCMI_DIR/config"
	shift
fi

if [ ! -x "$BIN/vcmiclient" ]; then
	echo "找不到 $BIN/vcmiclient，先编译：ninja -C \"$ROOT/build-sdl3\"" >&2
	exit 1
fi
if [ ! -d "$SRC/Data" ]; then
	echo "找不到英雄无敌 3 原版数据 $SRC/Data" >&2
	exit 1
fi
if [ ! -e "$ROOT/engine/Mods/cultivation-core" ]; then
	ln -s ../../mods/cultivation-core "$ROOT/engine/Mods/cultivation-core"
fi
for m in $PLAYTEST_MODS; do
	case "$m" in vcmi|core|chinese-translation) continue ;; esac
	if [ ! -f "$ROOT/engine/Mods/$m/mod.json" ]; then
		echo "找不到模组 engine/Mods/$m（engine/Mods 不在 git 里，从本机备份或 NAS 拷回来，见 README）" >&2
		exit 1
	fi
done

mkdir -p "$VCMI_DIR/config" "$VCMI_DIR/Mods" "$VCMI_DIR/Saves" "$VCMI_DIR/Maps" "$PLAY_HOME/Library/Logs/vcmi"
for d in Data Mp3; do
	[ -e "$VCMI_DIR/$d" ] || ln -s "$SRC/$d" "$VCMI_DIR/$d"
done
if [ -d "$SRC/Mods/chinese-translation" ] && [ ! -e "$VCMI_DIR/Mods/chinese-translation" ]; then
	ln -s "$SRC/Mods/chinese-translation" "$VCMI_DIR/Mods/chinese-translation"
fi

if [ ! -f "$VCMI_DIR/config/modSettings.json" ]; then
	cat > "$VCMI_DIR/config/modSettings.json" <<'EOF'
{
	"activeMods" : null,
	"activePreset" : "default",
	"presets" : {
		"default" : {
			"mods" : [ ],
			"settings" : {
				"chinese-translation" : { "chinesetruetypefonts" : true }
			}
		}
	},
	"validatedMods" : {}
}
EOF
fi
# 已有的试玩目录也按 PLAYTEST_MODS 校正 default 预设的模组列表（第 1 周的目录没开 cultivation-ui、cultivation-battle）
python3 - "$VCMI_DIR/config/modSettings.json" $PLAYTEST_MODS <<'PY'
import json, sys
path, mods = sys.argv[1], sys.argv[2:]
with open(path, encoding="utf-8") as f:
	data = json.load(f)
preset = data.setdefault("presets", {}).setdefault(data.get("activePreset") or "default", {})
if preset.get("mods") != mods:
	preset["mods"] = mods
	with open(path, "w", encoding="utf-8") as f:
		json.dump(data, f, ensure_ascii=False, indent="\t")
		f.write("\n")
	print("试玩模组：" + " ".join(mods))
PY

if [ ! -f "$VCMI_DIR/config/settings.json" ]; then
	cat > "$VCMI_DIR/config/settings.json" <<'EOF'
{
	"ai" : {
		"adventureAlliedAI" : "Nullkiller2",
		"adventureEnemyAI" : "Nullkiller2"
	},
	"general" : {
		"language" : "chinese"
	},
	"video" : {
		"driver" : "gpu",
		"fullscreen" : false,
		"performanceOverlay" : { "show" : false },
		"resolution" : { "width" : 1510, "height" : 852, "scaling" : 200 },
		"upscalingFilter" : "xbrz3"
	}
}
EOF
fi

if [ ! -f "$VCMI_DIR/config/persistentStorage.json" ]; then
	cat > "$VCMI_DIR/config/persistentStorage.json" <<'EOF'
{
	"rmg" : {
		"rmg" : {
			"lastSettings" : {
				"width" : 72,
				"height" : 72,
				"levelMapLayers" : [ 0 ],
				"humanOrCpuPlayerCount" : 3,
				"teamCount" : -1,
				"compOnlyPlayerCount" : 0,
				"compOnlyTeamCount" : -1,
				"waterContent" : 0,
				"monsterStrength" : 3,
				"templateName" : "cultivation-core:修仙骨架 2-4 人",
				"roads" : [ "dirtRoad", "gravelRoad", "cobblestoneRoad" ]
			}
		}
	}
}
EOF
fi

cd "$BIN"
exec env HOME="$PLAY_HOME" "./Battle Simulator.app/Contents/MacOS/vcmiclient" --nointro "$@"
