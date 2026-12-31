-- Run from the kit root with LuaJIT. A full !squadown response has no r lines
-- when the player owns no gear. The server can still send era race limits.
ashita = { events = { register = function() end } }
local sent = {}
local lab = dofile('addons-src/servermenu/squadkeep.lua')
lab.init({
    X = { gearCache = {} }, S = {},
    enqueue = function(line) sent[#sent + 1] = line end,
    now = function() return 1 end,
})

local empty = 'end|0|1|given|0'
lab.line(empty)
assert(#sent == 1 and sent[1] == '/say !squadown', 'one initial sync')
lab.line(empty)
assert(#sent == 1 and lab.state.owned and lab.state.owned.count == 0, 'empty response retriggered sync')
lab.line(empty)
assert(#sent == 1, 'unchanged empty stamp caused another request')

-- A first piece can still be added, then removed. Never replace good state
-- from a partial response or lose era race limits on a full empty response.
lab.line('end|1|6619237|given|0')
assert(#sent == 2)
lab.line('r|100')
lab.line('end|1|6619237|given|0')
assert(lab.state.owned.ids[1] == 100)
lab.line('r|101')
lab.line('end|1|6619237|given|0')
assert(lab.state.owned.ids[1] == 100, 'bad checksum was accepted')
lab.line('end|0|1|all|0')
assert(#sent == 3)
lab.line('k|64|200-201')
lab.line('end|0|1|all|0')
assert(#sent == 3 and lab.state.owned.count == 0 and lab.state.owned.mode == 'all')
assert(lab.state.race[200] == 64 and lab.state.race[201] == 64)
print('PASS empty collection sync, first item, bad checksum and era race limits')
