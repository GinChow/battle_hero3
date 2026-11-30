-- 2026-11-30 · Claude。修仙宗门分支：本编队每次行动后给友军的效果（挂在施予方）。
-- 参数（addInfo）：
--   kind：shield 罡气（护盾）、heal 药气（治疗，溢出转护盾）、elixir 药引（下一次普攻增伤）、substitute 替身符（下一次受单体攻击减伤）
--   value：shield/heal 为单人攻击 × 人数的百分比（18 = 0.18pn）；elixir、substitute 为百分比
--   targets：每次给几支（默认 1）；radius：范围格数（默认 2）
-- 护盾不是引擎原生机制：用 CULTIVATION_SHIELD 记数值，受击后由 sectGuard 按护盾值回补（见该脚本）。
local Base = require("combat/combatScript")
local Script = setmetatable({}, {__index = Base})
Script.__index = Script

local function distance(a, b)
	return a:getPosition():getDistanceTo(b:getPosition())
end

local function engaged(battle, unit)
	local adjacent = battle:getUnitsIf(function(other)
		return other:isAlive() and other:getSide() ~= unit:getSide() and distance(other, unit) <= 1
	end)
	return #adjacent > 0
end

local function value(unit, name)
	return unit:getBonusesValue({type = name})
end

function Script:candidates(battle, unit, includeSelf)
	local radius = self.radius or 2
	local result = battle:getUnitsIf(function(ally)
		return ally:isAlive() and ally:getSide() == unit:getSide() and distance(ally, unit) <= radius
			and (includeSelf or ally:unitID() ~= unit:unitID())
			and not ally:hasBonuses({type = "CULTIVATION_SPIRIT_BEAST"})
	end)
	table.sort(result, function(a, b) return a:unitID() < b:unitID() end)
	return result
end

function Script:giveShield(server, battle, target, amount)
	if amount <= 0 then return end
	-- 同名取大
	if value(target, "CULTIVATION_SHIELD") >= amount then return end
	local old = target:getBonuses({type = "CULTIVATION_SHIELD"})
	if old:size() > 0 then server:removeUnitBonuses(battle, target, old) end
	server:addUnitBonus(battle, target, {
		type = "CULTIVATION_SHIELD", val = amount, duration = ENUM.BonusDuration.nTurns, turns = 2, stacking = "sectShield"
	}, false)
end

function Script:onActionFinished(server, battle, unit, other, payload)
	-- 只在本编队自己行动之后触发
	if not other or other:unitID() ~= unit:unitID() or not unit:isAlive() then return end

	local power = unit:getMinDamage() * unit:getCount()
	local amount = math.floor((self.value or 0) / 100 * power)
	local count = self.targets or 1
	local kind = self.kind

	if kind == "heal" then
		-- 药气：2 格内生命缺口最大的友方；没有缺口时给正被贴身的友军，溢出转余药护盾
		local best, bestMissing = nil, 0
		for _, ally in ipairs(self:candidates(battle, unit, true)) do
			local missing = ally:getMaxHealth() * ally:getBaseAmount() - ally:getAvailableHealth()
			if missing > bestMissing then best, bestMissing = ally, missing end
		end
		if best then
			local healed = math.min(amount, bestMissing)
			server:healUnit(battle, best, healed, ENUM.HealLevel.heal, ENUM.HealPower.permanent)
			self:giveShield(server, battle, best, amount - healed)
			return
		end
		for _, ally in ipairs(self:candidates(battle, unit, true)) do
			if engaged(battle, ally) then
				self:giveShield(server, battle, ally, amount)
				return
			end
		end
		return
	end

	local given = 0
	for pass = 1, 2 do
		for _, ally in ipairs(self:candidates(battle, unit, false)) do
			if given >= count then return end
			-- 第一轮只给正被贴身的友军，名额没用完再给其他人
			if (pass == 1) == engaged(battle, ally) then
				if kind == "shield" then
					self:giveShield(server, battle, ally, amount)
					given = given + 1
				elseif kind == "elixir" and value(ally, "CULTIVATION_ELIXIR") == 0 then
					server:addUnitBonus(battle, ally, {
						type = "CULTIVATION_ELIXIR", val = self.value or 8, duration = ENUM.BonusDuration.nTurns, turns = 2, stacking = "sectElixir"
					}, false)
					given = given + 1
				elseif kind == "substitute" and value(ally, "CULTIVATION_SUBSTITUTE") == 0 then
					server:addUnitBonus(battle, ally, {
						type = "CULTIVATION_SUBSTITUTE", val = self.value or 18, duration = ENUM.BonusDuration.nTurns, turns = 3, stacking = "sectSubstitute"
					}, false)
					given = given + 1
				end
			end
		end
		-- 罡气只给正被贴身的友军（设定原文），不进第二轮
		if kind == "shield" then return end
	end
end

return Script
