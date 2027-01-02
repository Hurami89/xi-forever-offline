-- Run with LuaJIT from the kit root. No game, server or character files are opened.
local root = 'addons-src/squadtrade/'
local spells = dofile(root .. 'server_spells.lua')
local names = {
    [1] = 'Cure', [6] = 'Cure VI', [38] = 'Banishga', [112] = 'Flash',
    [135] = 'Reraise', [278] = 'Geohelix', [519] = 'Screwdriver', [879] = 'Inundation',
}
local events = {}
local client = {}
function client:GetSpellById(id)
    -- Simulate current client levels different from the server's.
    if names[id] then
        return { Name = { names[id] }, Type = id == 519 and 6 or 1,
                 LevelRequired = { [4] = id == 1 and 1 or 25, [8] = 30 } }
    end
end
local env = setmetatable({
    addon = {}, io = {}, print = function() end,
    require = function(name)
        if name == 'common' then return true end
        if name == 'server_spells' then return spells end
        error(name)
    end,
    ashita = { events = { register = function(_, key, fn) events[key] = fn end } },
    AshitaCore = { GetResourceManager = function() return client end },
}, { __index = _G })
local file = assert(io.open(root .. 'squadtrade.lua', 'rb'))
local source = file:read('*a')
file:close()
local S, rows = setfenv(assert(loadstring(source .. '\nreturn S, spellRows')), env)()
local function shown(job, level, id)
    S.mates = { { name = 'Tester', slot = 1, main = job, level = level } }
    for _, row in ipairs(rows(S.mates)) do
        if row.spell.id == id then return row end
    end
end
local function expansions(words)
    local cmd = { '/sqtrade', 'expansions' }
    for word in words:gmatch('%S+') do table.insert(cmd, word) end
    local event = { command = { args = function() return cmd end } }
    events.squadtrade_command(event)
    assert(event.blocked)
end

assert(not shown('PLD', 75, 38) and not shown('WHM', 75, 38))
assert(not shown('PLD', 36, 112) and shown('PLD', 37, 112).need == 37)
assert(not shown('WHM', 32, 135) and shown('WHM', 33, 135))
assert(shown('SCH', 35, 135) and not shown('SCH', 35, 278))
assert(not shown('RDM', 75, 879))
assert(shown('BLU', 26, 519) and not shown('WHM', 80, 6))
expansions('none')
assert(not shown('BLU', 26, 519) and shown('PLD', 37, 112))
expansions('abyssea toau')
assert(shown('BLU', 26, 519) and shown('WHM', 80, 6))
expansions('invalid')
assert(S.expansions == 'abyssea toau')
S.scrollMode = false
assert(shown('PLD', 37, 112).learned)
print('PASS job and level overrides, automatic spells, blue magic, expansion filters and no-scroll mode')
