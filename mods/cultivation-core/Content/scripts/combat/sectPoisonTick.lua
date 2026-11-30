-- 2026-11-30 · Claude。修仙宗门丹修毒丹：中毒。由 sectAttack 以 COMBAT_EVENT_TRIGGER 加成挂到目标身上（val = 每次伤害，持续 2 回合）。
-- 设定是“目标行动开始时受伤”，引擎没有该事件，按每回合开始结算；同源刷新、不叠层（stacking sectPoison）。
local Base = require("combat/combatScript")
local Script = setmetatable({}, {__index = Base})
Script.__index = Script

function Script:onRoundStart(server, battle, unit, other)
	if not unit:isAlive() or (self.val or 0) <= 0 then return end
	server:damageUnit(battle, unit, self.val, nil)
end

return Script
