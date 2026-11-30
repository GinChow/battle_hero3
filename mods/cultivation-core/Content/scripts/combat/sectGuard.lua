-- 2026-11-30 · Claude。修仙宗门：所有修士和灵兽都带的受击处理。
-- ① 护盾：引擎没有原生护盾，受击后按 CULTIVATION_SHIELD 剩余值回补（含复活本次阵亡的人数），护盾随之扣减。
--    与设定“护盾先吸收”的差别：反击、减员判定已经按扣血后的人数算过一次；整队被打光时护盾救不回来。
-- ② 替身符：受到一次攻击后消耗。
local Base = require("combat/combatScript")
local Script = setmetatable({}, {__index = Base})
Script.__index = Script

function Script:onAfterAttacked(server, battle, unit, other, payload)
	local substitute = unit:getBonuses({type = "CULTIVATION_SUBSTITUTE"})
	if substitute:size() > 0 then server:removeUnitBonuses(battle, unit, substitute) end

	if not unit:isAlive() then return end
	local shield = unit:getBonusesValue({type = "CULTIVATION_SHIELD"})
	if shield <= 0 then return end
	local entry = self:ownEntry(unit, payload)
	local damage = entry and entry.damage or 0
	if damage <= 0 then return end

	local absorbed = math.min(shield, damage)
	server:healUnit(battle, unit, absorbed, ENUM.HealLevel.resurrect, ENUM.HealPower.permanent)
	local old = unit:getBonuses({type = "CULTIVATION_SHIELD"})
	server:removeUnitBonuses(battle, unit, old)
	if shield - absorbed > 0 then
		server:addUnitBonus(battle, unit, {
			type = "CULTIVATION_SHIELD", val = shield - absorbed, duration = ENUM.BonusDuration.nTurns, turns = 1, stacking = "sectShield"
		}, false)
	end
end

return Script
