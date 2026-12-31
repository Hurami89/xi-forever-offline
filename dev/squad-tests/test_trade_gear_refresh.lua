-- Run from the kit root with LuaJIT. No game, network, files written or equipment changes.
local function read(path)
    local file = assert(io.open(path, 'rb'))
    local source = file:read('*a'):gsub('\r\n', '\n')
    file:close()
    return source
end

local function group(title, test)
    local ok, why = pcall(test)
    if not ok then
        io.stderr:write(title, ': ', tostring(why), '\n')
        return 1
    end
    print('PASS ' .. title)
    return 0
end

local function fixture()
    local events, sent = {}, {}
    local menu = read('addons-src/servermenu/servermenu.lua')
    local S = { mates = { { slot = 1, main = 'NIN', mainLevel = 44 } } }
    local X = { gearCache = {} }
    local env = setmetatable({
        S = S, X = X, now = function() return 30 end,
        enqueue = function(line) sent[#sent + 1] = line end,
        ashita = { events = { register = function(_, key, callback) events[key] = callback end } },
        AshitaCore = { GetResourceManager = function()
            return { GetItemById = function(_, id)
                return { Jobs = 2 ^ 13, Slots = 1, Level = 44, Name = { 'Katana ' .. id } }
            end }
        end },
    }, { __index = _G })
    for _, name in ipairs({ 'dropGear', 'askGear' }) do
        local first = assert(menu:find('function X.' .. name .. '(', 1, true))
        local last = assert(menu:find('\nend\n', first, true))
        setfenv(assert(loadstring(menu:sub(first, last + 3))), env)()
    end
    local B = setfenv(assert(loadfile('addons-src/servermenu/squadkeep.lua')), env)()
    X.lab = B
    B.init(env)
    B.state.stampAt = env.now()
    B.line('r|100')
    B.line('end|1|6619237|given|0')
    assert(B.state.owned and B.gear(1, 0) and #S.gear.items == 1 and #sent == 0)
    X.gearCache['2:4'] = { items = {}, at = 20 }
    return S, X, B, events.servermenu_gearlab_text_in, sent, menu
end

local failures = group('Gear Reload bypasses both caches', function()
    local S, X, _, _, sent, menu = fixture()
    X.gearCache['1:0'] = { items = {}, at = 20 }
    assert(X.askGear(1, 0, true), 'served a cached answer')
    assert(not S.gear.done and sent[#sent] == '/say !squad gearlist 1 0')
    assert(menu:match("if button%('Reload', 'gpreload'.-X%.askGear%(slot, e, true%)"), 'Reload is not wired to force a request')
end)

failures = failures + group('Native trades and !squad give invalidate all mates', function()
    for _, text in ipairs({
        'Use the Squad tab in the launcher, or !squad equip, to dress your squad.',
        'You give katana to your squad. Every squad mate can wear it now.',
        'Your squad gets its own katana and you keep yours. Every squad mate can wear it now.',
        'Your squad already has katana. Every mate can wear it.',
    }) do
        local S, X, B, textIn, sent = fixture()
        textIn({ mode = 6, message = '[23:45] ' .. text, blocked = true })
        assert(S.gear == nil and not next(X.gearCache), 'stale gear after ' .. text)
        X.askGear(1, 0)
        assert(#sent == 1 and sent[1] == '/say !squadown stamp')
        local sum = 303 * 65536 + 202
        B.line('end|2|' .. sum .. '|given|0')
        assert(sent[2] == '/say !squadown')
        B.line('r|100-101')
        B.line('end|2|' .. sum .. '|given|0')
        assert(#S.gear.items == 2 and S.gear.items[2].id == 101, 'newly traded piece absent')
        assert(#sent == 2, 'refresh requested more than once')
    end
end)

failures = failures + group('Unrelated text and failed trades preserve cache', function()
    local S, X, _, textIn, sent = fixture()
    local before = S.gear
    textIn({ mode = 6, message = 'You do not have katana with you.' })
    textIn({ mode = 4, message = 'You give katana to your squad. Every squad mate can wear it now.' })
    assert(before == S.gear and X.gearCache['2:4'] and #sent == 0)
end)

local function trade()
    local drawn, escape = {}, {}
    local imgui = setmetatable({
        GetFontSize = function() return 12 end,
        Begin = function() return true end,
        Button = function(label) return label == 'Tick all shown' end,
        TextUnformatted = function(s) drawn[#drawn + 1] = s end,
    }, { __index = function() return function() return false end end })
    local env = setmetatable({
        addon = {},
        require = function(name)
            if name == 'imgui' then return imgui end
            if name == 'xifo_escape' then return {
                register = function() end, window = function(_, name, open) escape[name] = true; open[1] = false end,
            } end
            if name == 'common' then return true end
            error('missing optional module ' .. name)
        end,
        ashita = { events = { register = function() end }, time = { get_tick64 = function() return 1000 end } },
        AshitaCore = { GetResourceManager = function()
            return { GetSpellById = function(_, id)
                if id == 1 then return { Name = { 'Cure' }, Type = 1, LevelRequired = { [4] = 1 } } end
                if id == 38 then return { Name = { 'Banishga' }, Type = 1, LevelRequired = { [4] = 15, [8] = 30 } } end
                if id == 112 then return { Name = { 'Flash' }, Type = 1, LevelRequired = { [8] = 37 } } end
            end }
        end },
    }, { __index = _G })
    local source = read('addons-src/squadtrade/squadtrade.lua') .. '\nreturn S, drawWindow, spellRows, loadSpells'
    local S, draw, rows, spells = setfenv(assert(loadstring(source)), env)()
    return S, draw, rows, spells, drawn, escape
end

failures = failures + group('Squad Trade renders gear and filters rows on the Escape frame', function()
    local S, draw, _, _, drawn, escape = trade()
    S.open[1], S.scannedAt = true, 1
    S.items = { { key = 'k', id = 100, count = 1, container = 0, where = 'Inv', info = {
        name = 'Katana', desc = '', level = 44, slots = 1, jobs = 2 ^ 13,
    } } }
    draw()
    assert(escape.squadtrade and not S.open[1] and S.checked.k[1])
    assert(table.concat(drawn, ' '):find('Katana', 1, true))
end)

failures = failures + group('Squad Trade respects pre-RoV Banishga eligibility', function()
    local _, _, rows, spells = trade()
    local missing = rows({ { main = 'PLD', level = 45, name = 'Tester', slot = 1 } })
    assert(#missing == 1 and missing[1].spell.name == 'Flash')
    local list = spells()
    assert(list[2].name == 'Banishga' and list[2].levels[3] == 15)
end)
assert(failures == 0, 'failed groups: ' .. failures)
