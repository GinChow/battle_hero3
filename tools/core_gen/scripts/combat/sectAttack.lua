-- 2026-11-30 · Claude。修仙宗门分支：攻击命中后的效果（挂在攻方）。
-- 参数（addInfo）：
--   mark / markValue / markTurns：给目标挂标记（剑痕 CULTIVATION_SWORD_MARK、封灵 CULTIVATION_SEAL_MARK），同名取强、持续取长
--   poison：丹毒，目标每回合开始受 poison% × 本编队单人攻击 × 人数，共 2 次（设定是“目标行动开始时”，引擎没有该事件，按回合开始结算）
--   splash / splashFrom：溅射，另对目标（target）或攻方（attacker）身边一个敌人造成本次伤害的 splash%（破军、爆裂）
--   followUp：群袭，攻击后本方一只灵兽对身边一个敌人追击，伤害为灵兽普攻的 followUp%
local Base = require("combat/combatScript")
local Script = setmetatable({}, {__index = Base})
Script.__index = Script

local function distance(a, b)
	return a:getPosition():getDistanceTo(b:getPosition())
end

local function enemiesNear(battle, center, side, radius, exclude)
	local result = battle:getUnitsIf(function(other)
		return other:isAlive() and other:getSide() ~= side and distance(other, center) <= radius
			and (not exclude or other:unitID() ~= exclude:unitID())
	end)
	table.sort(result, function(a, b) return a:unitID() < b:unitID() end)
	return result
end

function Script:onAfterAttack(server, battle, unit, other, payload)
	if not unit:isAlive() then return end

	-- 药引：自己的一次普攻后消耗
	if not payload.isCounter then
		local elixir = unit:getBonuses({type = "CULTIVATION_ELIXIR"})
		if elixir:size() > 0 then server:removeUnitBonuses(battle, unit, elixir) end
	end

	local target = other
	if target and target:isAlive() and self.mark then
		server:addUnitBonus(battle, target, {
			type = self.mark, val = self.markValue or 10,
			duration = ENUM.BonusDuration.nTurns, turns = self.markTurns or 2,
			stacking = "sect" .. self.mark
		}, false)
	end

	if target and target:isAlive() and (self.poison or 0) > 0 then
		local tick = math.floor(self.poison / 100 * unit:getMinDamage() * unit:getCount())
		if tick > 0 then
			server:addUnitBonus(battle, target, {
				type = "COMBAT_EVENT_TRIGGER", subtype = "sectPoisonTick", val = tick,
				duration = ENUM.BonusDuration.nTurns, turns = 2, stacking = "sectPoison"
			}, false)
		end
	end

	if (self.splash or 0) > 0 and target then
		local entry = self:ownEntry(target, payload)
		local dealt = entry and entry.damage or 0
		if dealt > 0 then
			local center = self.splashFrom == "attacker" and unit or target
			local victims = enemiesNear(battle, center, unit:getSide(), 1, target)
			if #victims > 0 then
				server:damageUnit(battle, victims[1], math.floor(dealt * self.splash / 100), unit)
			end
		end
	end

	if (self.followUp or 0) > 0 and not payload.isCounter then
		local beasts = battle:getUnitsIf(function(ally)
			return ally:isAlive() and ally:getSide() == unit:getSide() and ally:hasBonuses({type = "CULTIVATION_SPIRIT_BEAST"})
		end)
		table.sort(beasts, function(a, b) return a:unitID() < b:unitID() end)
		for _, beast in ipairs(beasts) do
			local victims = {}
			if target and target:isAlive() and distance(beast, target) <= 1 then
				victims = {target}
			else
				victims = enemiesNear(battle, beast, unit:getSide(), 1, nil)
			end
			if #victims > 0 then
				local damage = math.floor(beast:getMinDamage() * beast:getCount() * self.followUp / 100)
				server:damageUnit(battle, victims[1], damage, beast)
				break
			end
		end
	end
end

return Script
