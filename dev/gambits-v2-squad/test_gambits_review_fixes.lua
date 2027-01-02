-- (2026-12-26) the editor's parts of the Gambits review: a kept unsaved draft survives a Save of another Rule Set, gear sets
-- saved on a Rule Set before 0.4.76 stay on the server and are in no copy and no code, and a long effect list
-- fits in a share code. SIMULATION: the real add-on and server modules on the stand-in game of test_gambitsv2_addon.lua.
--   luajit test_gambits_review_fixes.lua <server>/modules/custom/lua <server>/scripts/globals/gambits.lua
--                                        <server>/scripts/enum/job_ability.codegen.lua <kit>/addons-src/Gambits <work folder>
local here = (arg and arg[0] and arg[0]:match('^(.*)[/\\][^/\\]*$')) or '.'
local f = assert(io.open(here .. '/test_gambitsv2_addon.lua', 'rb'))
local base = f:read('*a'):gsub('\r\n', '\n')
f:close()
local cut = assert(base:find('\nevents.load.gv2_load()\n', 1, true), 'test_gambitsv2_addon.lua: the load line was not found')
local body = [==[
do
passed, failed = 0, 0
gui.TextDisabled = gui.TextUnformatted -- (the stand-in game has none)
local S = Ed._S
local Store = require('modules/custom/lua/squad_rulesets_store')
package.path = LUA_DIR:sub(1, -#'/modules/custom/lua' - 1) .. '/?.lua;' .. package.path
require('modules/custom/lua/squad_gearsets').engine = function() return true end
rawset(_G, 'SetGambitGearSet', function() end)
local function quiet() return not Ed.busy() and S.apply == nil and not S.pendingApply and not S.afterSaveRun and S.progress == nil end
local function settle() run_until(quiet, 60) end
local draftFile = cfgDir .. sep .. 'squad_draft.lua'
local function kept_on_disk()
    local h = io.open(draftFile, 'rb')
    if h == nil then return nil end
    local text = h:read('*a')
    h:close()
    return text
end
local function make(name)
    Ed.new_set('WHM')
    S.draft.name, S.draft.dirty = name, true
    if #S.draft.rules == 0 then
        S.draft.rules[1] = { on = true, target = 'PARTY', cond = 'HPP_LT', arg = '50', kind = 'family', name = 'CURE' }
    end
    Ed.save()
    settle()
    check(S.draft.num > 0 and not S.draft.dirty, name .. ' is saved - ' .. tostring(S.message))
    return S.draft.num
end
cmd('/gv2')
settle()
Ed.refresh()
settle()
local A, B = make('Set A'), make('Set B')

section('a kept draft')
S.draft.rules[1].arg, S.draft.dirty = '33', true
Ed.select_set(A)
Ed.confirm_open(true)
settle()
check(S.draft.num == A and S.restorable ~= nil and S.restorable.num == B, 'Set A is open, the changes to Set B are kept')
S.draft.rules[1].arg, S.draft.dirty = '44', true
Ed.save()
settle()
check(not S.draft.dirty, 'Set A is saved')
check(S.restorable ~= nil and S.restorable.num == B and S.restorable.rules[1].arg == '33', 'the changes to Set B are still kept')
check((kept_on_disk() or ''):find('33', 1, true) ~= nil and (kept_on_disk() or ''):find('Set B', 1, true) ~= nil, '... in the file too')
Ed.select_set(B)
settle()
S.draft.rules[1].arg, S.draft.dirty = '55', true
Ed.save()
settle()
check(S.restorable == nil and kept_on_disk() == nil, 'a Save of Set B itself clears them')

section('gear saved on a Rule Set before 0.4.76')
local SC = dofile(ADDON_DIR .. '/share_code.lua')
do
    local raw = Store.readRaw(Store.PATH, Store.fs)
    Store.findByNum(raw, B).gear = { fight = 'TP' }
    check(Store.write(raw, Store.PATH, Store.fs) and true, 'a set with gear from before')
end
do
    local raw = Store.readRaw(Store.PATH)
    local set = Store.findByNum(raw, B)
    check(set.gear ~= nil and set.gear.fight == 'TP', 'it is in the file')
end
S.setCache = {}
Ed.select_set(A)
settle()
Ed.select_set(B)
settle()
S.draft.rules[1].arg, S.draft.dirty = '60', true
Ed.save()
settle()
check(not S.draft.dirty, 'a Save of its rules is taken - ' .. tostring(S.message))
check((Store.findByNum(Store.readRaw(Store.PATH), B).gear or {}).fight == 'TP', 'and leaves the old gear in the file (an older version finds it again)')
Ed.open_set(B, true)
settle()
S.draft.name, S.draft.dirty = 'Set C', true
S.draft.gearWant = { fight = 'TP' } -- (a draft kept by an older Gambits)
Ed.save()
settle()
local copy = S.draft.num > 0 and Store.findByNum(Store.readRaw(Store.PATH), S.draft.num) or nil
check(copy ~= nil and copy.gear == nil, 'Duplicate and an old kept draft bring no gear - ' .. tostring(S.message))
Ed.select_set(B)
settle()
local code, why = Ed.export_code(S.draft)
local back = code and SC.decode(code) or nil
check(back ~= nil and back.gear == nil and back.rules[1].gs == nil, 'Export is ready at once and names no gear - ' .. tostring(why))

section('a share code from before, with gear sets')
local function import(text)
    local got, problems = Ed.parse_import(text, S.cat, nil)
    return got and got.draft, table.concat(got and got.warnings or (type(problems) == 'table' and problems or { tostring(problems) }), ' / ')
end
local cure = { on = true, target = 'PARTY', cond = 'HPP_LT', arg = '50', kind = 'family', name = 'CURE' }
local function with(more) local r = {} for k, v in pairs(cure) do r[k] = v end for k, v in pairs(more) do r[k] = v end return r end
for _, case in ipairs({
    { 'a gear set on a rule', { rules = { with({ gs = 'Cure' }) } }, true },
    { 'one for the start', { rules = { with({ gss = 'Fast Cast' }) } }, true },
    { 'gear for a mode only', { rules = { cure }, gear = { idle = 'Refresh' } }, true },
    { 'no gear', { rules = { cure } }, false },
}) do
    case[2].job, case[2].name = 'WHM', 'Old'
    local d, notes = import(SC.encode(case[2]))
    check(d ~= nil and #d.rules == 1 and d.rules[1].name == 'CURE' and d.rules[1].gs == nil and d.rules[1].gss == nil and d.gearWant == nil, case[1] .. ': the rules come in, the names do not - ' .. notes)
    check((notes:find(Ed.GEAR_MOVED, 1, true) ~= nil) == case[3], case[1] .. ': ' .. (case[3] and 'said where gear is now' or 'nothing is said') .. ' - ' .. notes)
end

section('share codes: long names')
local long = string.rep('MAGIC_EVASION_DOWN+', 3):sub(1, 56)
local function share(name) return SC.encode({ job = 'WHM', name = 'x', rules = { { on = true, target = 'PARTY', cond = 'STATUS', arg = name, kind = 'family', name = 'CURE' } } }) end
local longCode = share(long)
local longBack = longCode and SC.decode(longCode) or nil
check(longBack ~= nil and longBack.rules[1].arg == long, 'a text of 56 characters goes out and comes back')
local tooLong = share(string.rep('A', 400))
check(tooLong == nil, 'one that no code takes is refused at Export')
io.write(string.format('\npassed %d, failed %d\n', passed, failed))
os.exit(failed == 0 and 0 or 1)
end
]==]
assert((loadstring or load)(base:sub(1, cut) .. 'events.load.gv2_load()\n' .. body, '@test_gambits_review_fixes.lua'))()
