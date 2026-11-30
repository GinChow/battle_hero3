-- 2026-11-30 · Claude。修仙宗门伤害公式，挂在 core:damageCalculator 上的补丁。
-- 依据：《战斗系统设定 v0.1》§7（防御系数、境界压制）、《流派分支 v0.1》各分支影响伤害的被动。
-- 设定的伤害是乘法链；VCMI 的伤害计算把正向系数相加、负向系数相乘，所以多个增伤同时生效时比设定略低（例如 1.25 × 1.1 记成 1.35），先接受。
-- 兵种的原版攻防置 0，原版“攻防差每点 5%/2.5%”不起作用；设定的防御写在 CULTIVATION_DEFENSE 里。
local Script = setmetatable({}, {__index = Base})
Script.__index = Script

local function value(unit, name)
	if not unit then return 0 end
	return unit:getBonusesValue({type = name})
end

local function distance(a, b)
	return a:getPosition():getDistanceTo(b:getPosition())
end

local function allies(battle, unit)
	return battle:getUnitsIf(function(other)
		return other:isAlive() and other:getSide() == unit:getSide() and other:unitID() ~= unit:unitID()
	end)
end

local function isCultivator(unit)
	return unit and unit:hasBonuses({type = "CULTIVATION_REALM"}) and not unit:hasBonuses({type = "CULTIVATION_SPIRIT_BEAST"})
end

--- 防御系数 100 /（100 + 防御），有效防御最低 0
function Script:getSectDefenseFactor(info)
	if not self:hasBonusOfType(info.defenderBonuses, "CULTIVATION_DEFENSE") then return 0 end
	local defense = math.max(0, self:getBonusValueOfType(info.defender, info.defenderBonuses, "CULTIVATION_DEFENSE"))
	return -defense / (100 + defense)
end

--- 境界压制 1.25^(攻方境界 − 受方境界)，只结算一次
function Script:getSectRealmFactor(info)
	if not self:hasBonusOfType(info.attackerBonuses, "CULTIVATION_REALM") or not self:hasBonusOfType(info.defenderBonuses, "CULTIVATION_REALM") then
		return 0
	end
	local delta = self:getBonusValueOfType(info.attacker, info.attackerBonuses, "CULTIVATION_REALM")
		- self:getBonusValueOfType(info.defender, info.defenderBonuses, "CULTIVATION_REALM")
	if delta == 0 then return 0 end
	return 1.25 ^ delta - 1
end

--- 攻方自身的增减伤：诛邪（对远程）、血战、药引、被封灵
function Script:getSectAttackerFactor(info)
	local attacker = info.attacker
	local result = 0
	local antiRanged = value(attacker, "CULTIVATION_ANTI_RANGED")
	if antiRanged > 0 and info.defender:isShooter() then
		result = result + antiRanged / 100
	end
	local fury = value(attacker, "CULTIVATION_BLOOD_FURY")
	if fury > 0 then
		-- 血战：起步 +5%，本编队每阵亡开战人数的 10% 再 +5%，额外部分最多 +25%
		local base = math.max(1, attacker:getBaseAmount())
		local lost = math.max(0, base - attacker:getCount()) / base
		result = result + (fury + math.min(25, 5 * math.floor(lost * 10))) / 100
	end
	result = result + value(attacker, "CULTIVATION_ELIXIR") / 100
	return result
end

--- 封灵：被挂上的编队造成的伤害降低
function Script:getSectSealFactor(info)
	local seal = value(info.attacker, "CULTIVATION_SEAL_MARK")
	if seal <= 0 then return 0 end
	return -seal / 100
end

--- 剑痕：目标受到我方普通编队的伤害提高；包夹：目标与驭灵编队或灵兽相邻时提高
function Script:getSectTargetFactor(info)
	local result = 0
	if isCultivator(info.attacker) then
		result = result + value(info.defender, "CULTIVATION_SWORD_MARK") / 100
	end
	local flank = 0
	local friends = allies(info.battle, info.attacker)
	local hasFlanker = false
	for _, ally in ipairs(friends) do
		local f = value(ally, "CULTIVATION_FLANK")
		if f > 0 then
			hasFlanker = true
			if distance(ally, info.defender) <= 1 then flank = math.max(flank, f) end
		end
	end
	if hasFlanker then
		for _, ally in ipairs(friends) do
			if ally:hasBonuses({type = "CULTIVATION_SPIRIT_BEAST"}) and distance(ally, info.defender) <= 1 then
				for _, owner in ipairs(friends) do flank = math.max(flank, value(owner, "CULTIVATION_FLANK")) end
			end
		end
	end
	return result + flank / 100
end

--- 守方的减伤：结界、拦剑（远程）、兽契、护群、替身符
function Script:getSectDefenderFactor(info)
	local defender = info.defender
	local reduction = 0
	local friends = allies(info.battle, defender)
	local hasBeast = false
	local barrier = value(defender, "CULTIVATION_BARRIER")
	local intercept = value(defender, "CULTIVATION_INTERCEPT")
	local packGuard = 0
	for _, ally in ipairs(friends) do
		local d = distance(ally, defender)
		if d <= 2 then barrier = math.max(barrier, value(ally, "CULTIVATION_BARRIER")) end
		if d <= 1 then intercept = math.max(intercept, value(ally, "CULTIVATION_INTERCEPT")) end
		if ally:hasBonuses({type = "CULTIVATION_SPIRIT_BEAST"}) then
			hasBeast = true
			if d <= 1 then packGuard = math.max(packGuard, value(ally, "CULTIVATION_PACK_GUARD")) end
		end
	end
	reduction = reduction + barrier
	if info.shooting then reduction = reduction + intercept end
	if hasBeast then reduction = reduction + value(defender, "CULTIVATION_BEAST_PACT") end
	reduction = reduction + packGuard
	reduction = reduction + value(defender, "CULTIVATION_SUBSTITUTE")
	-- 同类减伤合计上限 95%（设定 D02）
	reduction = math.min(95, reduction)
	if reduction <= 0 then return 0 end
	return -reduction / 100
end

Script:declareBonus("CULTIVATION_DEFENSE")
Script:declareBonus("CULTIVATION_REALM")
Script:addDamageFactor("getSectDefenseFactor")
Script:addDamageFactor("getSectRealmFactor")
Script:addDamageFactor("getSectAttackerFactor")
Script:addDamageFactor("getSectSealFactor")
Script:addDamageFactor("getSectTargetFactor")
Script:addDamageFactor("getSectDefenderFactor")

return Script
