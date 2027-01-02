-- The Squads menu's traffic (servermenu 1.83e, the owner: "check to make sure commands are not being sent excessively or
-- repetitively from the addon"): every line the menu sends, typed or as the addon packet, with its time, for five minutes of
-- stand-in time in each situation (menu closed with and without the orders bar, each tab and Plan part, the Profile views,
-- zoning, a fight), with a stand-in server that answers like the real one (the squad panel for 17 squadmates with the short
-- answers and p1, the plan's answers of plan_standin.lua's alliance formed: 2 more parties, tactics, marks, a camp). The count of
-- each command in each situation is asserted, so the traffic cannot creep back. Without plans1 the release's sequence is
-- compared with the release's own file (git show) in the same stand-in.
-- SIMULATION: the real servermenu.lua and squadplan*.lua with the stand-ins of test_squad_menu_ui.lua. Not a gameplay test.
--   luajit test_squad_traffic.lua        (from this folder)   TRAFFIC=1: print each situation's table
local HERE = (arg and arg[0] and arg[0]:match('^(.*)[/\\][^/\\]*$')) or '.'
rawset(_G, 'SQUAD_MENU_UI_LIB', true)
local args = arg; arg = { [0] = HERE .. '/test_squad_menu_ui.lua' }
local LIB = assert(loadfile(HERE .. '/test_squad_menu_ui.lua'))()
arg = args
local SI = dofile(HERE .. '/plan_standin.lua')
local passed, failed = 0, 0
local function check(c, label) if c then passed = passed + 1 else failed = failed + 1 io.write('FAIL: ', label, '\n') end end
local function section(n) io.write('\n== ', n, '\n') end
local function has(text, needle) return tostring(text):find(needle, 1, true) ~= nil end
local SHOW = os.getenv('TRAFFIC') ~= nil

local MATES = 17
local DT = 0.5             -- s between two frames (and two client syncs)
local PER_SYNC = 48        -- lines the server sends at one sync
local MINUTES = 5
local JOBS = { 'PLD', 'WHM', 'NIN', 'BLM', 'RDM', 'THF', 'WAR', 'MNK', 'BRD', 'RNG', 'SAM', 'DRG', 'SMN', 'BLU', 'COR', 'PUP', 'DRK' }
local CAPS4 = 'alliance1,alliance2,alliance3,alliance4,alliance5,alliance6,alliance7,plans1,friends1'

local zoningPolls = 0
local function server(W, opts)
    opts = opts or {}
    local srv = { out = {}, got = {}, id = 0, held = nil, fight = false, st = nil }
    local function body(page, slim)
        local want = {}
        for s in tostring(page or ''):gmatch('%d+') do want[tonumber(s)] = true end
        local l = {}
        if slim then l[#l + 1] = 'chan|1' end
        if next(want) then
            local names = {}
            for s = 1, MATES do if want[s] then names[#names + 1] = tostring(s) end end
            l[#l + 1] = 'page|' .. table.concat(names, ',')
        end
        for s = 1, MATES do
            local whole = next(want) == nil or want[s]
            -- (a fight: the squad list changes, a mate goes down and comes back)
            local out = (s <= 5) and 1 or 0
            if srv.fight and s == 3 and math.floor(W.clock / 10) % 2 == 1 then out = 0 end
            l[#l + 1] = string.format('%d|Mate%s|%s|75|WAR|37|auto|balanced|%d|15', s, string.char(64 + s), JOBS[s], out)
            l[#l + 1] = string.format('jl|%d|%s:75,WAR:37', s, JOBS[s])
            if whole and not slim then
                for _, x in ipairs({ 'opt|%d|0|0|-|0|-', 'pos|%d|0', 'atk|%d|0', 'rf|%d|0|0', 'delay|%d|0', 'rs|%d|off|-|0|-|0|-|0|0|-' }) do
                    l[#l + 1] = string.format(x, s)
                end
            end
        end
        for _, x in ipairs({ 'camp|1|0|0|3', 'engage|0', 'auto|1', 'fighton|1', 'adv|0|0|-', 'plvl|1|99|0',
                             not slim and 'chan|1' or 'idle|1',
                             'cap|reapply1,campmove,restpose', 'cap2|campwait,avoidlinks,idlerest',
                             'cap3|perjob,panelpage,presets1,paneldiff,bags3,food1', 'cap4|' .. (opts.caps4 or CAPS4),
                             'idle|1', 'idlerest|1', 'town|2', 'mount|0', 'chat|1' }) do l[#l + 1] = x end
        return l
    end
    local function panel(words)
        local page, k, slim = nil, nil, false
        for i = 3, #words do
            local w = words[i]
            if w:match('^k%d+$') then k = tonumber(w:sub(2)) elseif w == 'p1' then slim = true elseif w ~= 'all' then page = w end
        end
        slim = slim and not opts.caps4 and page == nil
        local lines = body(page, slim)
        local key = tostring(page or 'all') .. (slim and 'p' or '')
        srv.id = srv.id + 1
        if k == nil then
            for _, x in ipairs(lines) do srv.out[#srv.out + 1] = x end
            srv.out[#srv.out + 1] = 'end'
            return
        end
        local same = srv.held and srv.held.id == k and srv.held.page == key and table.concat(srv.held.lines, '\n') == table.concat(lines, '\n')
        if same then
            srv.out[#srv.out + 1] = string.format('dlt|%d|%d|1-%d', k, srv.id, #lines)
            srv.out[#srv.out + 1] = string.format('dend|%d|0', srv.id)
        else
            srv.out[#srv.out + 1] = string.format('full|%d|%d', srv.id, #lines)
            for _, x in ipairs(lines) do srv.out[#srv.out + 1] = x end
            srv.out[#srv.out + 1] = 'end'
        end
        srv.held = { id = srv.id, page = key, lines = lines }
    end
    local function take(command, how)
        if W.zoning == 1 and has(command, '!squad panel') then zoningPolls = zoningPolls + 1 end
        srv.got[#srv.got + 1] = { at = W.clock, command = command, how = how }
        local words = {}
        for w in command:gsub('^/say ', ''):gmatch('%S+') do words[#words + 1] = w end
        if words[1] == '!squad' and words[2] == 'panel' then panel(words); return end
        if words[1] == '!squad' and words[2] == 'sheet' then
            local slot = tonumber(words[3]) or 1
            for _, x in ipairs({ 'slot|' .. slot, string.format('hdr|Mate%s|WAR|75|MNK|37|tank|balanced|Hume F|15', string.char(64 + slot)), 'end' }) do
                srv.out[#srv.out + 1] = { 'squadsheet:', x }
            end
            return
        end
        if words[1] == '!squad' and words[2] == 'food' then
            for _, x in ipairs({ 'slot|' .. (tonumber(words[4] or words[3]) or 1), 'hdr|0|0|0|2500|10|75|4413|4413|900|4413|1800|1', 'end' }) do
                srv.out[#srv.out + 1] = { 'squadfood:', x }
            end
            return
        end
        local lines = SI.answer('formed', command, srv.st)
        for _, x in ipairs(lines or {}) do srv.out[#srv.out + 1] = (x:gsub('^squadpanel:', '')) end
    end
    AshitaCore.GetPacketManager = function()
        return { AddOutgoingPacket = function(_, _, bytes)
            local text = {}
            for i = 9, #bytes do if bytes[i] == 0 then break end text[#text + 1] = string.char(bytes[i]) end
            take('/say ' .. table.concat(text), 'packet')
            return true
        end }
    end
    local seen = 0
    function srv.sync()
        for i = seen + 1, #W.sent do take(W.sent[i], 'typed') end
        seen = #W.sent
        for _ = 1, PER_SYNC do
            local x = table.remove(srv.out, 1)
            if x == nil then break end
            if type(x) == 'table' then W.line(x[1] .. x[2]) else W.line('squadpanel:' .. x) end
        end
    end
    return srv
end

local function session(opts)
    if opts and opts.file then
        for _, m in ipairs({ 'xifo_ui', 'panel_feed', 'gear_draft', 'gear_when', 'squadkeep', 'squadally', 'squadplan' }) do package.loaded[m] = nil end
    end
    local W = LIB.world({ cfg = opts and opts.cfg, file = opts and opts.file })
    local mm = AshitaCore.GetMemoryManager
    W.zone = 100
    AshitaCore.GetMemoryManager = function(self)
        local m = mm(self)
        m.GetEntity = function() return setmetatable({}, { __index = function() return function() return 0 end end }) end
        local party = m.GetParty()
        party.GetMemberZone = function() return W.zone end
        return m
    end
    W.login = 0
    W.frame()
    local srv = server(W, opts)
    W.login = 2
    return W, srv
end

local function frames(W, srv, seconds, each)
    for _ = 1, math.floor(seconds / DT + 0.5) do
        W.frame(DT); srv.sync()
        if each then each() end
    end
end

-- the commands of a stretch of time: { [normalized command] = { n, how } }, the numbers of k words and slots kept apart
-- (2026-12-18) the plan's ask names the answer it holds ("ui same <n>"): counted as the plain ask
local function norm(c)
    return ((c:gsub(' k%d+', ' k#'):gsub('^(/say !squad plan ui) same %d+$', '%1')))
end
local function tally(srv, from)
    local t, order = {}, {}
    for i = from + 1, #srv.got do
        local g = srv.got[i]
        local key = norm(g.command)
        if not t[key] then t[key] = { n = 0, how = g.how }; order[#order + 1] = key end
        t[key].n = t[key].n + 1
    end
    table.sort(order)
    return t, order
end
local function total(t) local n = 0 for _, v in pairs(t) do n = n + v.n end return n end
local RESULTS = {}
local function report(name, t, order)
    RESULTS[#RESULTS + 1] = { name, t, order }
    if not SHOW then return end
    io.write(string.format('  %s: %d lines\n', name, total(t)))
    for _, k in ipairs(order) do io.write(string.format('    %4d  %-6s %s\n', t[k].n, t[k].how, k)) end
end
local function count(t, needle)
    local n = 0
    for k, v in pairs(t) do if has(k, needle) then n = n + v.n end end
    return n
end

-- a situation: in the game, the plan formed (2 more parties), warmed up for 20 s, then five minutes of `setup` measured
local function situation(name, setup, opts)
    local W, srv = session(opts)
    frames(W, srv, 20)
    local plan = package.loaded['squadplan']
    if plan and plan.setBarOpen then
        if opts and opts.bar then plan.setBarOpen(true) else plan.setBarOpen(false) end
    end
    local from = #srv.got
    if setup then setup(W, srv, plan) end
    frames(W, srv, MINUTES * 60, opts and opts.each and function() opts.each(W, srv, plan) end)
    local t, order = tally(srv, from)
    report(name, t, order)
    W.close()
    return t
end

section('the traffic of each situation for ' .. MINUTES .. ' minutes')
local T = {}
T.closed = situation('(a) in the game, menu closed, orders bar hidden', nil)
T.bar = situation('(b) menu closed, orders bar shown', nil, { bar = true })
T.squad = situation('(c) menu open on Squad', function(W) W.command('/menu squad') end)
T.friends = situation('(d) menu open on Friends', function(W) W.command('/menu friends') end)
for _, part in ipairs({ 'Members', 'Defaults', 'Tactics', 'Marks', 'Roles', 'Camp' }) do
    T[part] = situation('(e/f) Plan > ' .. part, function(W) W.command('/menu plan ' .. part:lower()) end)
end
T.orders = situation('(f) Plan > Orders bar', function(W, srv, plan) W.command('/menu squad'); plan.open('Plan', 'Orders bar') end)
T.profile = situation('(g) Profile open (Stats), menu on Squad', function(W, srv, plan) W.command('/menu squad'); W.frame(); plan.K.openSheet(2, 'stats') end)
T.gear = situation('(g) Profile on Gear', function(W, srv, plan) W.command('/menu squad'); W.frame(); plan.K.openSheet(2, 'gear') end)
T.away = situation('(g) Profile of a squadmate who is away', function(W, srv, plan) W.command('/menu squad'); W.frame(); plan.K.openSheet(9, 'stats') end)
T.food = situation('(g) Profile on Food', function(W, srv, plan) W.command('/menu squad'); W.frame(); plan.K.openSheet(2, 'food') end)
T.zoning = situation('(h) zoning every minute, menu open on Squad', function(W) W.command('/menu squad') end, { each = function(W)
    local s = W.clock % 60
    W.zoning = (s >= 30 and s < 34) and 1 or 0
    local minute = math.floor(W.clock / 60)
    if s >= 34 and W.zoneMinute ~= minute then W.zoneMinute = minute; W.zone = W.zone == 100 and 101 or 100 end
end })
assert(zoningPolls == 0, 'no squad panel requests while zoning')
T.fight = situation('(i) a fight (the squad list changes), menu open on Squad', function(W, srv) W.command('/menu squad'); srv.fight = true end)

-- the numbers of 1.83e (before it, in the same five minutes: Plan parts 34 plan asks each, the Squad tab 20 squad asks, the closed
-- orders bar 11): each command's count in each situation is exact, so the traffic cannot creep back
local P1 = '/say !squad panel all k# p1'
local EXPECT = {
    closed = {},
    bar = { ['/say !squad plan ui'] = 6, ['/say !squad plan ui orders'] = 1 },
    squad = { [P1] = 11 },
    friends = { ['/say !bots friends panel'] = 10, [P1] = 1 },
    Members = { ['/say !bots friends panel'] = 1, [P1] = 1, ['/say !squad plan ui'] = 13, ['/say !squad plan ui members'] = 10, ['/say !squad plan ui orders'] = 1 },
    Roles = { [P1] = 1, ['/say !squad plan ui'] = 13, ['/say !squad plan ui members'] = 10, ['/say !squad plan ui orders'] = 1 },
    orders = { [P1] = 1, ['/say !squad plan ui'] = 13, ['/say !squad plan ui members'] = 10, ['/say !squad plan ui orders'] = 1 },
    profile = { [P1] = 11, ['/say !squad sheet 2'] = 55 },
    gear = { [P1] = 11, ['/say !squad sheet 2'] = 55 },
    away = { [P1] = 11, ['/say !squad sheet 9'] = 1 },
    food = { [P1] = 11, ['/say !squad sheet 2'] = 55, ['/say !squad food ui 2'] = 10 },
    zoning = { [P1] = 11, ['/say !squad restpose on'] = 5 },
    fight = { [P1] = 19 },
}
for _, part in ipairs({ 'Defaults', 'Tactics', 'Marks', 'Camp' }) do
    EXPECT[part] = { [P1] = 1, ['/say !squad plan ui'] = 13, ['/say !squad plan ui orders'] = 1 }
end
section('the counts')
for name, want in pairs(EXPECT) do
    local got, bad = T[name], {}
    for k, n in pairs(want) do if not (got[k] and got[k].n == n) then bad[#bad + 1] = string.format('%s %s (want %d)', k, tostring(got[k] and got[k].n), n) end end
    for k, v in pairs(got) do if want[k] == nil then bad[#bad + 1] = string.format('%s %d (not expected)', k, v.n) end end
    check(#bad == 0, name .. ': ' .. table.concat(bad, '; '))
end
for name, t in pairs(T) do
    local packets = 0
    for _, v in pairs(t) do if v.how == 'packet' then packets = packets + v.n end end
    check(packets == total(t), name .. ': every "!" line as the addon packet')
end

-- without plans1: the same five minutes beside the release's own file (v0.4.29, git show), the same stand-in, the same lines
section('without plans1 the menu sends what the release sends')
do
    local win = package.config:sub(1, 1) == '\\'
    local function mkdir(p) if win then os.execute('mkdir "' .. p:gsub('/', '\\') .. '" 2>nul') else os.execute('mkdir -p "' .. p .. '"') end end
    local temp = os.tmpname(); os.remove(temp); mkdir(temp)
    local list = io.popen(string.format('git -C "%s" ls-tree --name-only v0.4.29 addons-src/servermenu/', HERE .. '/../..'))
    local n = 0
    for path in list:lines() do
        if path:match('%.lua$') then
            local f = io.popen(string.format('git -C "%s" show v0.4.29:%s', HERE .. '/../..', path), 'r')
            local text = f:read('*a'); f:close()
            local out = assert(io.open(temp .. '/' .. path:match('[^/]+$'), 'wb')); out:write(text); out:close()
            n = n + 1
        end
    end
    list:close()
    check(n > 0, 'the release\'s files (' .. n .. ')')
    local OFF = 'alliance1,alliance2,alliance3,alliance4,alliance5,alliance6,alliance7'
    local function both(label, setup, opts)
        local mine = situation(label .. ', this kit', setup, { caps4 = OFF, file = HERE .. '/../../addons-src/servermenu/servermenu.lua', bar = opts and opts.bar })
        local rel = situation(label .. ', release', setup, { caps4 = OFF, file = temp .. '/servermenu.lua', bar = opts and opts.bar })
        local diff = {}
        for k, v in pairs(rel) do if not (mine[k] and mine[k].n == v.n and mine[k].how == v.how) then diff[#diff + 1] = string.format('%s release %d%s, kit %s', k, v.n, v.how, tostring(mine[k] and mine[k].n)) end end
        for k, v in pairs(mine) do if rel[k] == nil then diff[#diff + 1] = string.format('%s only the kit %d', k, v.n) end end
        check(#diff == 0 and total(rel) > 0, label .. ': the same commands, the same number of times: ' .. table.concat(diff, '; '))
    end
    both('menu open on Squad', function(W) W.command('/menu squad') end)
    both('Profile open', function(W, srv) W.command('/menu squad'); W.frame(); W.command('/sq gear 2') end)
    if win then os.execute('rmdir /s /q "' .. temp:gsub('/', '\\') .. '" 2>nul') else os.execute('rm -rf "' .. temp .. '"') end
end

io.write(string.format('\npassed %d, failed %d\n', passed, failed + STRICT_DONE()))
os.exit((failed + STRICT_DONE()) == 0 and 0 or 1)
