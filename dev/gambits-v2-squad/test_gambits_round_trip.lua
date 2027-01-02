-- Gambits 0.4.58c (2026-12-16, the review's fix pass, B7): a Rule Set loaded and saved without an edit comes out the same.
-- 1. The wire form: every shape of a rule the server sends (the release v0.4.29's short, level / id and long forms, the 17
--    and 18 fields with the gear set and the start set, the 28-field wide form with conditions 5 to 8, reach, turns,
--    fires on its own and tactics in / not, every action kind with and without its "then wait", subjects and "or") decoded
--    by the editor and encoded again is byte-identical.
-- 2. The whole way: a set of the player's own with those shapes, saved by the editor to the real server module, opened
--    fresh and saved again without an edit: the server's stored rules are the same, on the plans path (savenow1) and on
--    the release's path; with the alliance switch off the wide rows come back as held rows and a save keeps them.
-- SIMULATION: the real add-on and the real server modules with the stand-in game client of test_gambitsv2_addon.lua.
--   luajit test_gambits_round_trip.lua <server>/modules/custom/lua <server>/scripts/globals/gambits.lua
--                                      <server>/scripts/enum/job_ability.lua <kit>/addons-src/Gambits <work folder>
local here = (arg and arg[0] and arg[0]:match('^(.*)[/\\][^/\\]*$')) or '.'
local f = assert(io.open(here .. '/test_gambitsv2_addon.lua', 'rb'))
local base = f:read('*a'):gsub('\r\n', '\n')
f:close()
local cut = assert(base:find('\nevents.load.gv2_load()\n', 1, true), 'test_gambitsv2_addon.lua: the load line was not found')
local prefix = base:sub(1, cut) .. 'events.load.gv2_load()\n'

local body = [==[
-- ================================================================= from here: this file's own checks
do
local S = Ed._S
local function idle() return not Ed.busy() and S.apply == nil and not S.pendingApply and not S.afterSaveRun and S.progress == nil end
local function settle(limit) return run_until(idle, limit or 60) end

section('1. the wire form: every shape, decoded and encoded again, byte-identical')
local KINDS = { f = 'CURE', j = 'PROVOKE', s = 'CURE_II', r = '', n = '', b = '', c = 'FIRE', g = '', p = 'CARBUNCLE', e = '', i = 'POTION',
                t = 'SIC', w = 'COMBO', h = '', a = '255', z = '7', x = 'BOLT', k = 'COMBO' }
local SHAPES = {
    '1,PARTY,HPP_LT,40,,,f,CURE,',                                          -- the release's short form
    '0,SELF,MPP_LT,30,HPP_GTE,80,s,CURE_II,5',                              -- off, a second condition, then wait 5
    '1,SELF,MPP_LT,30,,,s,CURE,,10',                                        -- a level
    '1,SELF,MPP_LT,30,,,s,CURE,,10,123',                                    -- a level and an id
    '1,PARTY,HPP_LT,40,MPP_LT.S,20,f,CURE,3,,,HPP_LT.EO,50,,,wo',           -- the long form: subjects, "or", wake, out of combat
    '1,PARTY.T.H-M,HPP_LT,40,MPP_LT,20,f,CURE,,,,MPP_LT,10,HPP_LT,5,e',     -- roles in / out, four conditions, early
    '1,PARTY,HPP_LT,40,,,f,CURE,2,,,,,,,w',                                 -- the long form: wake alone
    '1,PARTY,HPP_LT,40,MPP_LT,20,f,CURE,,,,HPP_LT,30,MPP_LT,10,wt,,,HPP_LT,10,MPP_LT.S,5,HPP_LT.O,2,MPP_LT,1,A,air.burn-cleave',
    '1,PARTY,HPP_LT,40,,,f,CURE,,,,,,,,x,,,,,,,,,,,2,',                      -- wide: reach party 2, fires on its own
    '1,SELF,HPP_LT,40,,,j,PROVOKE,,,,,,,,t,,,,,,,,,,,,-burn',              -- wide: in turn, not while burn
}
for code, name in pairs(KINDS) do
    SHAPES[#SHAPES + 1] = string.format('1,SELF,HPP_LT,50,,,%s,%s,', code, name)
    SHAPES[#SHAPES + 1] = string.format('1,SELF,HPP_LT,50,,,%s,%s,8', code, name)
end
local bad = {}
for _, text in ipairs(SHAPES) do
    local r = Ed.decode_rule(text)
    local back = r and Ed.encode_rule(r) or '(not read)'
    if back ~= text then bad[#bad + 1] = text .. '  ->  ' .. back end
end
check(#bad == 0, #SHAPES .. ' shapes come back byte-identical: ' .. table.concat(bad, ' | '))
-- (0.4.76) fields 17 and 18 once named gear sets: read, and left out
for old, want in pairs({
    ['1,PARTY,HPP_LT,40,,,f,CURE,,,,,,,,,Cure_set'] = '1,PARTY,HPP_LT,40,,,f,CURE,',
    ['1,PARTY,HPP_LT,40,,,f,CURE,,,,,,,,,,Start_set'] = '1,PARTY,HPP_LT,40,,,f,CURE,',
    ['1,PARTY,HPP_LT,40,,,f,CURE,2,,,,,,,w,Cure_set,Start_set'] = '1,PARTY,HPP_LT,40,,,f,CURE,2,,,,,,,w',
}) do
    local r = Ed.decode_rule(old)
    check(r ~= nil and Ed.encode_rule(r) == want, 'a line with gear sets comes back without them: ' .. old)
end

-- the server's stored rules of a set, written out in a fixed order (what a save changed, if anything)
local function dump(v, out)
    out = out or {}
    if type(v) ~= 'table' then out[#out + 1] = tostring(v); return out end
    local keys = {}
    for k in pairs(v) do keys[#keys + 1] = k end
    table.sort(keys, function(a, b) return tostring(a) < tostring(b) end)
    out[#out + 1] = '{'
    for _, k in ipairs(keys) do
        if k ~= 'rev' and k ~= 'saved' and k ~= 'at' then out[#out + 1] = tostring(k) .. '='; dump(v[k], out) end
    end
    out[#out + 1] = '}'
    return out
end
local function stored(num)
    local set = R.load().byNum[num]
    return set and table.concat(dump(set.rules), ' ') or '(none)'
end

section('2. the whole way: saved, opened fresh, saved again without an edit')
-- (the stand-in map server has none of the engine's bindings: the Rule Set module is told it has them all, as a full map
-- server is, so it takes every field; nothing here runs a rule)
for k, v in pairs(R) do
    if type(v) == 'function' and k:match('Ready$') then R[k] = function() return true end end
end
cmd('/gv2')
settle()
run_until(function() return S.server ~= nil and S.cat ~= nil and #S.sets > 0 end, 30)
Ed.switch_mate(1)
settle()
S.server.caps.ally1, S.server.caps.ally2 = true, true
-- (the stand-in map server has none of the engine's bindings, so its module offers few words: the editor is told the ones a
-- full map server says, so it sends every field; the module stores what it is given)
for _, w in ipairs({ 'subj', 'logic1', 'ooc1', 'early1' }) do S.server.caps[w] = true end
S.server.version = math.max(S.server.version or 0, 99)
local switch = xi.squad.alliancesOn
xi.squad.alliancesOn = function() return true end
-- a set of the player's own with the shapes the stand-in server's data accepts
Ed.open_set(1, true)
settle()
local d = S.draft
local first = d.rules[1]
local function rule(text) local r = Ed.decode_rule(text) check(r ~= nil, 'a rule shape is read: ' .. text) return r end
d.rules = {
    rule('1,PARTY,HPP_LT,40,,,f,CURE,'),
    rule('0,SELF,MPP_LT,30,HPP_GTE,80,s,CURE_II,5'),
    rule('1,PARTY,HPP_LT,40,MPP_LT.S,20,f,CURE,3,,,HPP_LT.EO,50,,,wo'),
    rule('1,PARTY,HPP_LT,40,,,f,CURE,2,,,,,,,w,Cure_set,Start_set'),
    rule('1,PARTY,HPP_LT,40,MPP_LT,20,f,CURE,,,,HPP_LT,30,MPP_LT,10,wt,Cure_set,,HPP_LT,10,MPP_LT.S,5,HPP_LT.O,2,MPP_LT,1,A,air.burn-cleave'),
    rule('1,PARTY,HPP_LT,40,,,f,CURE,,,,,,,,x,,,,,,,,,,,2,'),
}
d.dirty = true
Ed.save()
settle(120)
local NUM = S.draft and S.draft.num or 0
check(NUM > 0 and not S.draft.dirty, 'saved as a set of the player\'s own: ' .. tostring(NUM) .. ' ' .. tostring(S.message))
local before = stored(NUM)
check(before ~= '(none)' and before:find('Cure set', 1, true) == nil and before:find('cleave', 1, true) ~= nil,
    'the server stored the set with its tactics, without the gear sets the old lines name')

for _, path in ipairs({ { 'the release\'s path', nil }, { 'the plans path (savenow1)', true } }) do
    S.server.caps.savenow1 = path[2]
    S.setCache = {}
    S.draft = nil
    Ed.select_set(NUM)
    settle()
    d = S.draft
    check(d and d.num == NUM and #d.rules == 6, path[1] .. ': opened with its six rules')
    local wires = {}
    for _, r in ipairs(d and d.rules or {}) do wires[#wires + 1] = Ed.encode_rule(r) end
    d.dirty = true
    Ed.save()
    settle(120)
    check(not S.draft.dirty, path[1] .. ': saved again: ' .. tostring(S.message))
    check(stored(NUM) == before, path[1] .. ': the server\'s stored rules are the same')
    S.setCache = {}
    S.draft = nil
    Ed.select_set(NUM)
    settle()
    local again = {}
    for _, r in ipairs(S.draft and S.draft.rules or {}) do again[#again + 1] = Ed.encode_rule(r) end
    check(table.concat(again, '\n') == table.concat(wires, '\n'), path[1] .. ': read back, every rule byte-identical')
end

section('3. the alliance switch off: the wide rows held, a save keeps them')
S.server.caps.savenow1 = nil
xi.squad.alliancesOn = function() return false end
S.setCache = {}
S.draft = nil
Ed.select_set(NUM)
settle()
d = S.draft
check(d and d.held and #d.held >= 1, 'with the switch off the wide rows are held: ' .. tostring(d and d.held and #d.held))
if d then
    d.dirty = true
    Ed.save()
    settle(120)
end
xi.squad.alliancesOn = function() return true end
check(stored(NUM) == before, 'saved with held rows, then the switch on again: the stored rules are the same')
xi.squad.alliancesOn = switch
end

io.write(string.format('\npassed %d, failed %d\n', passed, failed))
os.exit(failed == 0 and 0 or 1)
]==]

local chunk, err = (loadstring or load)(prefix .. body, '=test_gambits_round_trip')
assert(chunk, err)
chunk()
