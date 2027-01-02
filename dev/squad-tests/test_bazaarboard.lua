-- The Bazaar Board add-on (addons-src/bazaarboard) with stand-ins for the game. Run from the kit root with LuaJIT.
local SRC = 'addons-src/'
local function read(path)
    local f = assert(io.open(path, 'rb'), path)
    local text = f:read('*a'):gsub('\r\n', '\n')
    f:close()
    return text
end

-- the copies are the originals
for copy, from in pairs({ ['port/maps.lua'] = 'Port/port/maps.lua', ['port/map_data.lua'] = 'Port/port/map_data.lua',
                          ['xifo_escape.lua'] = 'squadtrade/xifo_escape.lua' }) do
    assert(read(SRC .. 'bazaarboard/' .. copy) == read(SRC .. from), copy .. ' is not the same as ' .. from)
end

local root = os.tmpname(); os.remove(root)
local win = package.config:sub(1, 1) == '\\'
local function mkdir(p) os.execute(win and ('mkdir "' .. p:gsub('/', '\\') .. '" 2>nul') or ('mkdir -p "' .. p .. '"')) end

local clock, said, board = 1000, {}, nil
os.time = function() return clock end
addon, T = { path = root }, function(t) return t end
string.args = function(s) local out = {} for w in s:gmatch('%S+') do out[#out + 1] = w end return out end
local handlers = {}
ashita = { events = { register = function(event, _, fn) handlers[event] = fn end }, fs = { create_directory = mkdir } }
AshitaCore = {
    GetInstallPath = function() return root .. '/' end,
    GetResourceManager = function() return { GetItemById = function(_, id)
        if id == 16535 then return { Name = { 'Bronze Sword' }, Description = { 'DMG:6 Delay:231' }, Level = 1, Jobs = 2 + 32 } end
    end } end,
    GetMemoryManager = function() error('not in the world') end,
}
for _, name in ipairs({ 'ImGuiCond_FirstUseEver', 'ImGuiWindowFlags_NoCollapse', 'ImGuiCol_Text', 'ImGuiWindowFlags_NoScrollbar', 'ImGuiWindowFlags_NoScrollWithMouse' }) do _G[name] = 1 end
local pushed = 0
local draw = setmetatable({}, { __index = function() return function() end end })
local function note(_, text) said[#said + 1] = text end
local imgui = setmetatable({
    Begin = function() return true end, BeginChild = function() return true end,
    TextColored = note, TextWrapped = function(text) said[#said + 1] = text end,
    Selectable = function(text) said[#said + 1] = text return false end,
    IsItemHovered = function() return true end, Button = function() return false end,
    PushStyleColor = function() pushed = pushed + 1 end, PopStyleColor = function() pushed = pushed - 1 end,
    GetCursorScreenPos = function() return 0, 0 end, GetContentRegionAvail = function() return 800, 500 end,
    GetMousePos = function() return 0, 0 end, GetWindowDrawList = function() return draw end,
    GetIO = function() return { MouseWheel = 0 } end, GetColorU32 = function() return 0 end,
}, { __index = function() return function() end end })
package.preload.common = function() return true end
package.preload.imgui = function() return imgui end
package.preload.json = function() return { decode = function(text) assert(text == 'list') return board end } end
package.preload.settings = function() return { load = function(t) return t end, save = function() end, register = function() end } end
package.preload.xifo_escape = function() return { window = function() end, register = function() end, frame = function() end } end
package.preload['port.maps'] = function()
    return { floors = function() return {} end, cached = function() return 0 end, release = function() end, has = function() return false end,
             playerFloor = function() end, floorOf = function() return 1 end }
end
assert(loadfile(SRC .. 'bazaarboard/bazaarboard.lua'))()

local dir = root .. '/config/addons/bazaarboard/'
local function exists(name) local f = io.open(dir .. name) if f then f:close() end return f ~= nil end
local function frame() said = {} handlers.d3d_present() assert(pushed == 0) return table.concat(said, '\n') end

frame()
assert(not exists('want.txt'), 'a closed window asks for nothing')
local e = { command = '/bb' }
handlers.command(e)
assert(e.blocked and frame():find('Asking your world', 1, true))
assert(read(dir .. 'want.txt') == '1000\n', 'the time, for the world to see')
clock = 1030
assert(frame():find('not on The Hub', 1, true), 'no answer: it says why')
assert(read(dir .. 'want.txt') == '1030\n')

board = { time = 1031, bazaars = { { id = 1, zone = 245, area = 'Lower Jeuno', name = 'Bexi', bot = true, x = 1, y = 0, z = 2,
          items = { { id = 16535, name = 'bronze sword', qty = 1, price = 1200 } } } } }
local f = assert(io.open(dir .. 'board.json', 'w')) f:write('list') f:close()
clock = 1033
local shown = frame()
assert(shown:find('Bexi', 1, true) and shown:find('Bronze Sword  -  1,200 g', 1, true), shown)
assert(shown:find('DMG:6 Delay:231', 1, true) and shown:find('Lv. 1  WAR RDM', 1, true), 'its details come from the game')
clock = 1200        -- the world stopped: an old list is not shown as the present one
assert(not frame():find('Bexi', 1, true))

for _, name in ipairs({ 'want.txt', 'board.json' }) do os.remove(dir .. name) end
for _, d in ipairs({ '/config/addons/bazaarboard', '/config/addons', '/config', '' }) do os.remove(root .. d) end
print('bazaarboard: PASS')
