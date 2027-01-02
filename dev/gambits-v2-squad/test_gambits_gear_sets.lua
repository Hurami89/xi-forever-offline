-- Gambits 0.4.76 (2027-01-02): gear is no longer chosen in Gambits. Share codes that name gear sets (formats 10 and 11) still read,
-- and the editor and the server leave the names out. Before, 0.4.42: the rule line's 17th field and the share code's format 10
-- ("A"). Stand-in tests, no game, no Ashita: share_code.lua by itself, and the editor's own encode_rule / decode_rule read
-- out of squad_editor.lua.
--   luajit test_gambits_gear_sets.lua <kit>/addons-src/Gambits [<server>/modules/custom/lua]
local ADDON = assert(arg[1], 'usage: test_gambits_gear_sets.lua addon-dir [server lua-dir]')
local SERVER = arg[2]
package.path = ADDON .. '/?.lua;' .. package.path
local passed, failed = 0, 0
local function check(c, l) if c then passed = passed + 1 else failed = failed + 1; io.write('FAIL: ', tostring(l), '\n') end end
local function section(n) io.write('\n== ', n, '\n') end
local function readAll(p) local f = assert(io.open(p, 'rb')); local s = f:read('*a'); f:close(); return (s:gsub('\r\n', '\n')) end

local SC = dofile(ADDON .. '/share_code.lua')

section('the share code')
local plain = { job = 'WHM', name = 'Healer', rules = {
    { on = true, target = 'PARTY', cond = 'HPP_LT', arg = '50', kind = 'family', name = 'CURE' },
    { on = true, target = 'SELF', cond = 'MPP_LT', arg = '30', kind = 'ja', name = 'CONVERT', ooc = true },
} }
local before = SC.encode(plain)
check(type(before) == 'string' and before:match('^' .. SC.PREFIX .. '%d') ~= nil and not before:match('^' .. SC.PREFIX .. 'A'),
    'a set without gear sets is a code of an older format: ' .. tostring(before))
plain.gear = {}
check(SC.encode(plain) == before, 'an empty gear table changes nothing: the same code, byte for byte')
plain.gear = nil

local with = { job = 'WHM', name = 'Healer', gear = { fight = 'TP', rest = 'MP recovery' }, rules = {
    { on = true, target = 'PARTY', cond = 'HPP_LT', arg = '50', kind = 'family', name = 'CURE', gs = 'Cure' },
    { on = true, target = 'SELF', cond = 'MPP_LT', arg = '30', kind = 'ja', name = 'CONVERT', ooc = true },
    { on = true, target = 'ENEMY', cond = 'ALWAYS', kind = 'spell', name = 'SLOW', gs = 'Enfeeble v.2' },
    { on = true, target = 'ENEMY', cond = 'ALWAYS', kind = 'spell', name = 'PARALYZE', gs = 'Enfeeble v.2' },
} }
local code, why = SC.encode(with)
check(type(code) == 'string' and code:match('^' .. SC.PREFIX .. 'A') ~= nil, 'with gear sets: format 10, written "A": ' .. tostring(code or why))
check(SC.looks_like(code) and SC.looks_like(before), 'both look like share codes')
local back, bwhy = SC.decode(code or '')
check(back ~= nil and back.job == 'WHM' and #back.rules == 4, 'it reads back: ' .. tostring(bwhy))
if back then
    check(back.rules[1].gs == 'Cure' and back.rules[2].gs == nil and back.rules[3].gs == 'Enfeeble v.2' and back.rules[4].gs == 'Enfeeble v.2', 'each rule\'s gear set, by name')
    check(back.gear ~= nil and back.gear.fight == 'TP' and back.gear.idle == nil and back.gear.rest == 'MP recovery', 'and the sets for Fighting and Resting')
    check(back.rules[2].ooc == true and back.rules[1].name == 'CURE', 'the rest of the rules as they were')
    check(SC.encode(back) == code, 'the code of what was read is the same code')
end
local old = SC.decode(before)
check(old ~= nil and old.gear == nil and old.rules[1].gs == nil, 'an older code has no gear sets')
check(SC.encode({ job = 'WHM', name = 'x', rules = { { on = true, target = 'PARTY', cond = 'HPP_LT', arg = '50', kind = 'family', name = 'CURE', gs = 'a+b' } } }) == nil,
    'a set name a code cannot carry is refused, not sent wrong')
check(SC.encode({ job = 'WHM', name = 'x', gear = { idle = string.rep('n', 17) }, rules = plain.rules }) == nil, 'a name that is too long too')
local numbered = SC.encode({ job = 'WHM', name = 'x', rules = { { on = true, target = 'PARTY', cond = 'HPP_LT', arg = '50', kind = 'family', name = 'CURE', gs = '2' } } })
check(numbered ~= nil and SC.decode(numbered).rules[1].gs == '2', 'a set named with a number is a name too')
-- a code that was changed on the way is still refused
local broken = code and (code:sub(1, #code - 3) .. (code:sub(-3, -3) == 'z' and 'y' or 'z') .. code:sub(-2)) or ''
check(SC.decode(broken) == nil, 'a changed code is refused (the check number)')
check(SC.VERSION >= 11 and SC.wire(10) == 'A' and SC.wire(11) == 'B', 'this file writes format 10 as "A" and 11 as "B" (alliances: 12 and 13 after it)')

section('the share code: a gear set for the start of a cast (format 11, "B")')
check(code ~= nil and code:match('^' .. SC.PREFIX .. 'A') ~= nil, 'a set without a start set is still format 10: ' .. tostring(code))
local startSet = { job = 'WHM', name = 'Healer', rules = {
    { on = true, target = 'PARTY', cond = 'HPP_LT', arg = '50', kind = 'family', name = 'CURE', gs = 'Cure', gss = 'Fast Cast' },
    { on = true, target = 'ENEMY', cond = 'ALWAYS', kind = 'spell', name = 'SLOW', gss = 'Fast Cast' },
    { on = true, target = 'SELF', cond = 'MPP_LT', arg = '30', kind = 'ja', name = 'CONVERT' },
} }
local codeB, whyB = SC.encode(startSet)
check(type(codeB) == 'string' and codeB:match('^' .. SC.PREFIX .. 'B') ~= nil and SC.looks_like(codeB), 'with a start set: format 11, written "B": ' .. tostring(codeB or whyB))
local backB = SC.decode(codeB or '')
check(backB ~= nil and backB.rules[1].gs == 'Cure' and backB.rules[1].gss == 'Fast Cast', 'both sets of a rule read back')
check(backB ~= nil and backB.rules[2].gs == nil and backB.rules[2].gss == 'Fast Cast' and backB.rules[3].gss == nil, 'a start set alone, and a rule without any')
check(backB ~= nil and SC.encode(backB) == codeB, 'the code of what was read is the same code')
check(SC.encode({ job = 'WHM', name = 'x', rules = { { on = true, target = 'PARTY', cond = 'HPP_LT', arg = '50', kind = 'family', name = 'CURE', gss = 'a+b' } } }) == nil,
    'a start set name a code cannot carry is refused')

section('the editor no longer has any gear')
local src = readAll(ADDON .. '/squad_editor.lua')
check(src:find("if #f < 8 or (#f > 11 and #f ~= 16 and #f ~= 17 and #f ~= 18 and #f ~= 27 and #f ~= 28) then", 1, true) ~= nil, 'decode_rule still takes 17 and 18 fields (alliances: 28, and 27 of the test builds)')
for _, gone in ipairs({ 'draw_rule_gear', 'draw_set_gear', 'gear_combo', 'gear_modes', 'gear_weapon_warning', 'gearWant', 'importGear', "'gsets'", "'gmode'", "'gmodeset'",
    'gearset1', 'gearset2', 'pactgear1', 'the tab Gear sets' }) do
    check(src:find(gone, 1, true) == nil, 'gone from the editor: ' .. gone)
end

if SERVER then
    section('the server takes an old line and leaves the names out (gambits_squad.lua)')
    xi = { msg = { channel = { SYSTEM_3 = 1 } } }
    local here = SERVER:gsub('[/\\]modules[/\\]custom[/\\]lua[/\\]?$', '')
    package.path = here .. '/?.lua;' .. package.path
    local G = dofile(SERVER .. '/gambits_squad.lua')
    local rule, rwhy = G.decodeRule('1,PARTY,HPP_LT,50,,,f,CURE,,,,,,,,,Cure,Fast_Cast', 1)
    check(rule ~= nil and rule.gs == nil and rule.gss == nil and G.encodeRule(rule, 1) == '1,PARTY,HPP_LT,50,,,f,CURE,', 'the 18-field line: ' .. tostring(rwhy))
end

io.write(string.format('\n%d passed, %d failed\n', passed, failed))
os.exit(failed == 0 and 0 or 1)
