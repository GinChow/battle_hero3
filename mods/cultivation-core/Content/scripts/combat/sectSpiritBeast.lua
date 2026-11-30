-- 2026-11-30 · Claude。修仙宗门御兽：本命灵兽（筑基起，三条分支都有）。
-- 开战时随编队出场，数量 ⌊0.5n⌋，第 1 轮即可行动，不耗灵力；持续 rounds 轮（筑基、金丹 4 轮，元婴起 6 轮），每场 1 次。
-- 参数（addInfo）：creature 灵兽兵种、percent 数量百分比（默认 50）、rounds 持续轮数。
-- 同一脚本也挂在灵兽身上（参数 expire=true）：每回合开始倒数，到期移出战场。
local Base = require("combat/combatScript")
local Script = setmetatable({}, {__index = Base})
Script.__index = Script

function Script:onBattleStart(server, battle, unit, other)
	if self.expire then return end
	local beast = LIBRARY:getCreatureByName(self.creature)
	if beast == nil then
		error("本命灵兽：找不到兵种 " .. tostring(self.creature))
	end
	local count = math.floor(unit:getCount() * (self.percent or 50) / 100)
	if count <= 0 then return end

	local side = unit:getSide()
	local surrounding = unit:getSurroundingHexes()
	for i = 1, surrounding:size() do
		local hex = surrounding:at(i)
		if hex:isAvailable() and battle:isAccessibleForNewUnit(hex, beast, side) then
			local summoned = server:addUnit(battle, {count = count, type = beast, side = side, position = hex, summoned = true})
			if summoned then
				server:addUnitBonus(battle, summoned, {
					type = "CULTIVATION_BEAST_EXPIRE", val = self.rounds or 4, duration = ENUM.BonusDuration.oneBattle, stacking = "sectBeastExpire"
				}, false)
			end
			server:refreshBattleUnits(battle)
			return
		end
	end
end

function Script:onRoundStart(server, battle, unit, other)
	if not self.expire or not unit:isAlive() then return end
	local left = unit:getBonusesValue({type = "CULTIVATION_BEAST_EXPIRE"})
	local old = unit:getBonuses({type = "CULTIVATION_BEAST_EXPIRE"})
	if old:size() > 0 then server:removeUnitBonuses(battle, unit, old) end
	if left <= 1 then
		server:removeUnit(battle, unit)
		return
	end
	server:addUnitBonus(battle, unit, {
		type = "CULTIVATION_BEAST_EXPIRE", val = left - 1, duration = ENUM.BonusDuration.oneBattle, stacking = "sectBeastExpire"
	}, false)
end

return Script
