-- Exercise the menu command, poll gate and real response parser in isolation.
local here = arg[0]:match('^(.*)[/\\]') or '.'
local path = arg[1] or (here .. '/../../addons-src/servermenu/servermenu.lua')
local f = assert(io.open(path, 'rb'))
local src = f:read('*a'):gsub('\r\n', '\n')
f:close()
local compile = loadstring or load
assert(compile(src, '@' .. path))
local function section(first, last)
    local at = assert(src:find(first, 1, true), first)
    return src:sub(at, assert(src:find(last, at, true)) - 1)
end
local clock, online, wire = 0, true, {}
S = { sheetOpen = { false }, lastSheetAsk = -1000, sheetWaitUntil = 0, mates = {}, queue = {} }
X = { caps = { plans1 = true }, inWorld = function() return online end }
function setOpen() end
function setTab() end
function say() end
function now() return clock end
function enqueue(cmd) wire[#wire+1] = cmd end
local api = assert(compile(
    section('X.ANSWER_WAIT =', '-- (1.78) the server') ..
    section('local function askSheet(delay)', '-- "cure_ii"') ..
    section('function X.sheetPolls()', "ashita.events.register('unload'") ..
    'local function command(first, sub, args, e)\n' ..
    section("    if first == '/sq' or first == '/squadpanel' then", "    if first ~= '/menu'") ..
    'end\nlocal function tick(t)\n' ..
    section('    if S.sheetOpen[1] and ', '    if t - S.duoRead') ..
    'end\nreturn { command = command, tick = tick, line = onSheetLine }'))()
local function tick(t) clock = t; api.tick(t) end
local function reply(slot,name)
    api.line('slot|' .. slot)
    api.line('hdr|' .. name .. '|RUN|60|WAR|30|tank|melee|Hume|15')
    api.line('end')
end
local away = { slot = 4, name = 'Aster', out = false }
local other = { slot = 2, name = 'Fern', out = true }
if arg[2] ~= 'away' then
    api.command('/sq', 'gear', {}, {})
    tick(1)
    assert(#wire == 0 and S.sheetOpen[1])
    S.mates = { away, other }
    online = false
    tick(2)
    assert(#wire == 0)
    online = true
    tick(3)
    assert(#wire == 1 and wire[1] == '/say !squad sheet 4' and S.sheetTab == 'gear', 'delayed roster did not open Gear')
else
    S.mates = { away, other }
    api.command('/sq', 'gear', { '/sq', 'gear', '4' }, {})
end
tick(6)
assert(#wire == 1)
tick(25)
assert(#wire == 2 and wire[2] == '/say !squad sheet 4', 'missing away sheet never retried')
reply(2, 'Fern')
assert(not X.sheetShown(), 'wrong slot was displayed')
tick(32)
assert(#wire == 3 and wire[3] == '/say !squad sheet 4')
reply(4, 'Aster')
assert(X.sheetShown().hdr.name == 'Aster')
tick(60)
assert(#wire == 3, 'an answered away sheet should not keep polling')
api.command('/sq', 'gear', { '/sq', 'gear', '2' }, {})
reply(4, 'Aster')
assert(not X.sheetShown() and S.sheetSlot == 2)
reply(2, 'Fern')
tick(69)
assert(#wire == 5 and wire[5] == '/say !squad sheet 2', 'active mate was not polled')
S.sheetCloseRequested = true
tick(99)
assert(#wire == 5, 'new request while closing')
print('PASS delayed roster, lost away response, wrong slot, answered away, active and closing')
