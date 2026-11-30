#!/usr/bin/env python3
"""修仙宗门：用无界面跑局的日志核对修炼院与藏经阁的结算是否符合规则表。

2026-11-30 · Claude。配合 tools/ai30/run.py 使用（引擎 CultivationProcessor 在 INFO 级别记 “Cultivation: ...”）。

核对项：
1. 每个培养阶段的扣费 = 规则表的每人阶段价 × 人数（特色建筑 Lv2 时灵石与主资源打 85 折，主资源向上取整）。
2. 每个阶段从扣费到出关的回合数 = 修为 + 闭关（特色建筑 Lv1 −20%、灵脉相合再 −10%，四舍五入，最少 1）。
3. 每次研究立项的扣费 = 规则表该境界的研究价。

用法：python3 tools/core_gen/verify_run.py <VCMI_Client_log.txt> [mod.json]
退出码 0 = 全部通过。
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RES_ORDER = ["wood", "mercury", "ore", "sulfur", "crystal", "gems", "gold", "xirang", "yuntie"]
REALMS = ["mortal", "qi", "foundation", "core", "nascent", "spirit"]
SCHOOL_MAIN = {"sword": "crystal", "body": "xirang", "beast": "gems", "talisman": "mercury", "alchemy": "sulfur"}

DAY = re.compile(r"Player 0 \(\w+\) starting turn, day (\d+)")
PAID = re.compile(r"Cultivation: town (\d+) stage cultivation-core:(\w+) -> cultivation-core:(\w+) x(\d+) paid \[([\d, ]+)\]")
FINISHED = re.compile(r"Cultivation: town (\d+) batch finished cultivation-core:(\w+) x(\d+)")
RESEARCH = re.compile(r"Cultivation: player (\w+) starts research school (\d+) realm (\d+) in town \d+, cost \[([\d, ]+)\]")


def load_rules(mod_json: Path):
	text = mod_json.read_text(encoding="utf-8")
	text = re.sub(r"(?m)^\s*//.*$", "", text)
	return json.loads(text)["settings"]["cultivation"]["rules"]


def creature_realm_school(cid):
	for i, suffix in enumerate(["", "Qi", "Foundation", "Core", "Nascent", "Spirit"]):
		if i > 0 and cid.endswith(suffix):
			school = re.match(r"[a-z]+", cid).group(0)
			return i, school
	return 0, None


def main():
	log = Path(sys.argv[1])
	rules = load_rules(Path(sys.argv[2]) if len(sys.argv) > 2 else ROOT / "mods/cultivation-core/mod.json")
	stages = rules["training"]["stages"]
	research = {r["realm"]: r for r in rules["research"]["realms"]}
	school_names = {v["index"]: k for k, v in rules["schools"].items()}

	day = 0
	pending = {}  # (town, next, count) -> (paid day, expected turns set)
	errors, checked_cost, checked_turns, checked_research = [], 0, 0, 0
	for line in log.read_text(encoding="utf-8", errors="replace").splitlines():
		m = DAY.search(line)
		if m:
			day = int(m.group(1))
			continue
		m = PAID.search(line)
		if m:
			town, cur, nxt, count, paid = m.group(1), m.group(2), m.group(3), int(m.group(4)), [int(x) for x in m.group(5).split(",")]
			realm, school = creature_realm_school(nxt)
			st = stages[realm]
			cost = dict(zip(RES_ORDER, paid))
			gold = st["cost"].get("gold", 0) * count
			main = st["cost"].get("main", 0) * count
			main_res = SCHOOL_MAIN.get(school)
			ok_gold = cost["gold"] in (gold, gold * 85 // 100)
			ok_main = main_res is None or cost[main_res] in (main, -(-main * 85 // 100))
			ok_basic = cost["wood"] == st["cost"].get("wood", 0) * count and cost["ore"] == st["cost"].get("ore", 0) * count
			checked_cost += 1
			if not (ok_gold and ok_main and ok_basic):
				errors.append(f"扣费不符：{line.strip()}（应为灵石 {gold}、主资源 {main}、灵木灵矿各 {st['cost'].get('wood', 0) * count}）")
			base = st["cultivateTurns"] + st["breakthroughTurns"]
			allowed = {max(1, int(base * f + 0.5)) for f in (1.0, 0.8, 0.7)}
			pending[(town, nxt, count)] = (day + 1, allowed)  # 扣费在新一天开始时结算，记到即将开始的这一天
			continue
		m = FINISHED.search(line)
		if m:
			key = (m.group(1), m.group(2), int(m.group(3)))
			if key in pending:
				start, allowed = pending.pop(key)
				turns = (day + 1) - start
				checked_turns += 1
				if turns not in allowed:
					errors.append(f"回合不符：{key} 用了 {turns} 回合，应为 {sorted(allowed)} 之一")
			continue
		m = RESEARCH.search(line)
		if m:
			school, realm, paid = int(m.group(2)), int(m.group(3)), [int(x) for x in m.group(4).split(",")]
			r = research[REALMS[realm]]
			cost = dict(zip(RES_ORDER, paid))
			main_res = SCHOOL_MAIN.get(school_names.get(school))
			checked_research += 1
			if cost["gold"] != r["cost"].get("gold", 0) or (main_res and cost[main_res] != r["cost"].get("main", 0)):
				errors.append(f"研究扣费不符：{line.strip()}（应为 {r['cost']}）")

	print(f"核对：阶段扣费 {checked_cost} 次、阶段回合 {checked_turns} 次、研究立项 {checked_research} 次；不符 {len(errors)} 处")
	for e in errors[:20]:
		print("  " + e)
	return 0 if not errors and checked_cost and checked_research else 1


if __name__ == "__main__":
	sys.exit(main())
