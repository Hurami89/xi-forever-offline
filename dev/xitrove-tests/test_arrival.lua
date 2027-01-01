-- Replay the add-on's frame and zone callbacks against disappearing party
-- and entity rows. No installation path, network transport or game needed.
local here = (arg and arg[0] or ''):match('^(.*)[/\\]') or '.'
local dir = os.getenv('XITROVE_ADDON_DIR') or (here .. '/../../addons-src/XITrove')
local events, reads, clock, index = {}, {}, 0, 55
local party, entities, name = {}, {}, 'Tester'
addon = { path = dir }
ashita = {
    events = { register = function(_, id, callback) events[id] = callback end },
    time = { get_tick64 = function() return clock end },
}
AshitaCore = {
    GetMemoryManager = function() return AshitaCore end,
    GetParty = function() return party end,
    GetEntity = function() return entities end,
    GetInstallPath = function() return '' end,
}
function party:GetMemberTargetIndex() return index end
function party:GetMemberServerId() return 1 end
function party:GetMemberName() return name end
function entities:GetStatus(n)
    reads[#reads + 1] = n
    return 0
end

local x = dofile(dir .. '/XITrove.lua')
events.xitrove_load()
assert(x.client and not next(x.errors))
local function frame(ms)
    clock = clock + ms
    events.xitrove_present()
    assert(not next(x.errors))
end
frame(0)
frame(2100)
assert(#reads == 0, 'closed window reads entity memory')
x.open[1] = true
frame(1)
frame(1)
assert(reads[#reads] == 55, 'a ready open window should check engagement')
local n = #reads
events.xitrove_packet_in({id = 0x00B})
frame(2100)
events.xitrove_packet_in({id = 0x00A})
frame(1999)
assert(#reads == n, 'read the entity table before zone-in settled')
for _, bad in ipairs({ -1, 0, 0.5, 0x900, 65535, '55', 0/0 }) do
    index = bad
    frame(1)
end
assert(#reads == n, 'invalid entity index reached native status lookup')
index = 0x8ff
frame(1)
assert(#reads == n + 1 and reads[#reads] == index)
name = nil
frame(1)
assert(#reads == n + 1 and not x.client.S.char)
print('PASS Trove closed, open, zone out, arrival, invalid indices, last valid index and logout')
