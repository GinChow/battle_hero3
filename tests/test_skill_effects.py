"""2026-11-04 · Codex：验证技能素材完整性、透明边界及特殊技能的真实动画落点。"""
import json
from pathlib import Path
import shutil
import subprocess
import unittest
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
MOD = ROOT / 'engine/Mods/cultivation'
CONTENT = MOD / 'Content'


class SkillEffectTests(unittest.TestCase):
    def setUp(self):
        self.manifest = json.loads((MOD / 'skill-effects-art.json').read_text())

    def test_all_densities_have_complete_transparent_animation_frames(self):
        for effect in self.manifest['effects']:
            for scale in self.manifest['densities']:
                folder = CONTENT / ('Sprites' if scale == 1 else f'Sprites{scale}x')
                config = json.loads((folder / (effect['resource'] + '.json')).read_text())
                frames = config['sequences'][0]['frames']
                self.assertEqual(config['sequences'][0]['group'], 0)
                self.assertEqual(len(frames), effect['frameCount'])
                visible = []
                for file in frames:
                    with self.subTest(effect=effect['id'], scale=scale, file=file):
                        with Image.open(folder / config['basepath'] / file) as image:
                            self.assertEqual(image.mode, 'RGBA')
                            self.assertEqual(image.size, tuple(n * scale for n in effect['logicalSize']))
                            alpha = image.getchannel('A')
                            self.assertEqual(alpha.getextrema()[0], 0)
                            bounds = alpha.getbbox()
                            if bounds:
                                self.assertGreater(bounds[0], 0)
                                self.assertGreater(bounds[1], 0)
                                self.assertLess(bounds[2], image.width)
                                self.assertLess(bounds[3], image.height)
                                visible.append(image.tobytes())
                self.assertGreater(len(set(visible)), 3)

    def test_spell_and_obstacle_resources_resolve_without_screen_fill(self):
        spells = json.loads((CONTENT / 'config/spells.json').read_text())
        resources = {item['resource'] for item in self.manifest['effects']}
        self.assertEqual(set(spells), set(self.manifest['spellHooks']))
        for name, spell in spells.items():
            for queue, values in spell.get('animation', {}).items():
                if queue == 'hit':
                    self.assertEqual(spell['targetType'], 'LOCATION')
                for value in values:
                    self.assertIn(value, resources)
        for side in ('attacker', 'defender'):
            obstacle = spells['talismanFormation']['levels']['base']['battleEffects']['obstacle'][side]
            self.assertEqual(len(obstacle['range']), 7)
            for key in ('animation', 'appearAnimation', 'removalAnimation'):
                self.assertIn(obstacle[key], resources)
        for name in ('evilWind', 'summonTalisman', 'bloodPuppet'):
            self.assertNotIn('animation', spells[name])

    def test_visual_sources_are_from_both_requested_libraries(self):
        sources = [item['source'] for item in self.manifest['effects']]
        self.assertEqual({item['pack'] for item in sources}, {'Spine 技能特效', 'Spine 特效与序列帧'})
        for source in sources:
            self.assertEqual(len(source['sourceHash']), 64)
            self.assertTrue(source['assetId'])
            self.assertEqual(source['visualReview'], 'reviewed-contact-sheet-and-timeline')

    @unittest.skipUnless(shutil.which('lua') or Path('/opt/homebrew/bin/lua').exists(), '本机未安装 Lua')
    def test_special_effects_follow_actual_targets_after_state_changes(self):
        script = r'''
local root = arg[1]
ENUM = {BonusDuration={nTurns=1, untilAttack=2, untilAfterAttackSequence=3, oneBattle=4}, BonusSource={spellEffect=1}}
local calls, bonuses, units = {}, {}, {}
local base = {apply=function(self,m,s,t) calls[#calls+1]='apply'; if self.move then t[1].unit.pos=99 end end}
local body = {side=0, pos=12}
function body:getSide() return self.side end
function body:getPosition() return self.pos end
local battle = {}
function battle:getUnitsIf(predicate) local r={} for _,u in ipairs(units) do if predicate(u) then r[#r+1]=u end end return r end
function battle:getAvailableHex() return 77 end
local mechanics = {}
function mechanics:getBattle() return battle end
function mechanics:getEffectValue() return 2 end
function mechanics:getCasterSide() return 0 end
function mechanics:getSpell() return {getJsonKey=function() return 'cultivation:test' end} end
package.loaded['spells/techniqueGate'] = {body=function() return body end}
package.loaded['cultivationRules'] = {distance=function(a,b) return b.distance end, value=function() return 0 end}
for _,name in ipairs({'summon','teleport','clone','spellEffect','unitEffect'}) do package.loaded['spells/'..name]=base end
local server = {}
function server:describeChanges() return true end
function server:addUnitBonus(b,u,bonus) bonuses[#bonuses+1]={unit=u,bonus=bonus} end
function server:removeUnitBonuses() end
function server:showBattleAnimation(b,t,resource,sound,opacity)
  calls[#calls+1]={targets=t,resource=resource,pos=t[1] and t[1].unit and t[1].unit.pos}
  assert(b==battle and opacity==1)
end
local function load(name) return dofile(root..'/'..name..'.lua') end
local summon=load('talismanSummon')
local destination={{hex=77}}
summon:apply(mechanics,server,destination)
assert(calls[1]=='apply' and calls[2].targets==destination and calls[2].resource:find('summonTalisman'))
calls={}
local escape=load('swordEscape');escape.move=true
escape:apply(mechanics,server,{{unit=body},{hex=99}})
assert(calls[1]=='apply' and calls[2].pos==99 and #bonuses==2)
local function unit(side,distance)
  return {side=side,distance=distance,isAlive=function() return true end,getSide=function(s) return s.side end}
end
calls={};bonuses={};units={unit(0,0),unit(0,3),unit(0,4),unit(1,1)}
load('evilWind'):apply(mechanics,server,{})
assert(#bonuses==2 and #calls==1 and #calls[1].targets==2)
assert(calls[1].targets[1].unit==units[1] and calls[1].targets[2].unit==units[2])
local creature={getJsonKey=function() return 'cultivation:swordSoul' end}
local clone={pos=77,isAlive=function() return true end,isClone=function() return true end,getSide=function() return 0 end,getCreature=function() return creature end,getBonuses=function() return {} end}
calls={};units={clone};body.getCreature=function() return creature end
load('swordClone'):apply(mechanics,server,{{unit=body}})
assert(calls[1]=='apply' and calls[2].targets[1].unit==clone)
LIBRARY={getCreatureByName=function() return creature end}
local puppet=load('bloodPuppet');puppet.amount=function() return 3 end
function server:addUnit() return clone end
function server:removeUnit(b,u) calls[#calls+1]='remove' end
calls={}
puppet:apply(mechanics,server,{{unit=body}})
assert(calls[1]=='remove' and calls[2].targets[1].unit==clone)
function server:addUnit() return nil end
calls={}
puppet:apply(mechanics,server,{{unit=body}})
assert(#calls==0)
function server:describeChanges() return false end
function server:addUnit() return clone end
function server:showBattleAnimation() error('AI预估不应发送动画包') end
calls={};bonuses={}
summon:apply(mechanics,server,destination)
escape:apply(mechanics,server,{{unit=body},{hex=99}})
load('swordClone'):apply(mechanics,server,{{unit=body}})
puppet:apply(mechanics,server,{{unit=body}})
units={unit(0,0),unit(0,3),unit(0,4),unit(1,1)}
local before=#bonuses
load('evilWind'):apply(mechanics,server,{})
assert(#bonuses==before+2)
print('PASS: summon/teleport/clone/wind/puppet targets and failed summon')
'''
        result = subprocess.run([shutil.which('lua') or '/opt/homebrew/bin/lua', '-',
                                 str(CONTENT / 'scripts/spells')], input=script, text=True,
                                capture_output=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn('PASS:', result.stdout)


if __name__ == '__main__':
    unittest.main()
