#!/bin/bash
# 2026-11-24 · Claude：骨架试玩启动脚本（第 1 周周日 2026-11-29 试玩用）。
#
#   tools/playtest.sh            第一次运行时建 build/playtest-home，然后启动 SDL3 客户端
#   tools/playtest.sh --reset    删掉 build/playtest-home 的配置（存档保留）后重建
#
# 用 build-sdl3（大地图着色器只有 SDL3；SDL2 的 build/ 自 2026-11-16 起编译不过，见 README）。
# 启用模组：vcmi、中文翻译、cultivation-town、cultivation-audio、cultivation-map、cultivation-core；
# 不启用 cultivation-ui（它的大地图布局里没有新增资源的位置，开着它资源栏看不到息壤）和 cultivation 战斗模组（第 4 周迁移）。
# 冒险 AI 用 Nullkiller2（已有的预览 HOME 写死成 EmptyAI，AI 什么都不做）。
# 随机地图默认选 cultivation-core 的“修仙骨架 2-4 人”模板、中号 72×72 单层（levelMapLayers [0]，旧字段 levels 已不起作用）、3 家（1 人 + 2 电脑），开局界面里可以改。
# 原版数据（Data、Mp3、中文翻译模组）链接到 ~/Library/Application Support/vcmi。
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
BIN="$ROOT/build-sdl3/bin"
PLAY_HOME="$ROOT/build/playtest-home"
VCMI_DIR="$PLAY_HOME/Library/Application Support/vcmi"
SRC="$HOME/Library/Application Support/vcmi"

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
			"mods" : [ "vcmi", "core", "chinese-translation", "cultivation-town", "cultivation-audio", "cultivation-map", "cultivation-core" ],
			"settings" : {
				"chinese-translation" : { "chinesetruetypefonts" : true },
				"cultivation-core" : { "lab-fork-upgrade" : false }
			}
		}
	},
	"validatedMods" : {}
}
EOF
fi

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
