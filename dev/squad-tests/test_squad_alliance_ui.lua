-- The Squads menu 1.80 (2026-12-13, alliances step A6) to 1.99a, and 1.82g: what is left of the alliance branch's library
-- (squadally.lua): the menu without plans1 (the release's), the settings keys, /menu plan and /menu selfcheck only with
-- plans1, and the self-check's care for the menu's ImGui. (1.82g) The old Plan view, tactic editor and Raid bar are gone with
-- their tests: the plans menu's parts are tested in test_squad_plan_*.lua.
-- Before 1.82g: the library of the alliance branch's screens
-- (squadally.lua beside servermenu.lua): the old Plan view and tactic editor, the Raid bar and its pieces. (servermenu
-- 1.82b) The menu itself no longer draws them: the Alliance tab, its Alliance view (party boxes, HP / MP / TP), the party
-- selector and the Raid row of the Squad tab and the Bots tab by party are gone, and so are their tests. Until the new
-- menu's parts (squadplan_*.lua) take the pieces over, these tests draw them through the new menu's registration API, as a
-- part would: the old Plan view as the Plan tab's Tactics part, the Raid bar as the orders bar (with its old ask).
-- SIMULATION: the real servermenu.lua, squadplan.lua and squadally.lua with the stand-ins of test_squad_menu_ui.lua. Not a
-- gameplay test; nothing is written outside a temporary folder.
--   luajit test_squad_alliance_ui.lua
local HERE = (arg and arg[0] and arg[0]:match('^(.*)[/\\][^/\\]*$')) or '.'
rawset(_G, 'SQUAD_MENU_UI_LIB', true)
local args = arg; arg = { [0] = HERE .. '/test_squad_menu_ui.lua' }
local LIB = assert(loadfile(HERE .. '/test_squad_menu_ui.lua'))()
arg = args
local passed, failed = 0, 0
local function check(c, label) if c then passed = passed + 1 else failed = failed + 1 io.write('FAIL: ', label, '\n') end end
local function section(n) io.write('\n== ', n, '\n') end
local function has(text, needle) return tostring(text):find(needle, 1, true) ~= nil end

-- the server's panel answer: two mates; o.cap = false: a server without alliances; o.sum: the alsum line
local function panel(W, o)
    o = o or {}
    for i = 1, 2 do
        W.line(string.format('squadpanel:%d|Mate%d|WAR|60|MNK|30|auto|balanced|1|15', i, i))
        W.line(string.format('squadpanel:rs|%d|set|-|1|Set %d|1|Set %d|0|0|WAR', i, i, i))
    end
    W.line('squadpanel:camp|1|0|0|0')
    W.line('squadpanel:engage|0')
    W.line('squadpanel:cap|reapply1,campmove')
    -- (servermenu 1.86, v0.4.27) the alliance words come on a cap4 line of their own (cap3 is full); o.cap3 = the old place
    if o.cap3 then
        W.line('squadpanel:cap3|perjob,panelpage,presets1' .. (o.cap == false and '' or ',alliance1') .. (o.v2 and ',alliance2' or ''))
        if o.cap ~= false and o.plans ~= false then W.line('squadpanel:cap4|plans1') end
    else
        W.line('squadpanel:cap3|perjob,panelpage,presets1,gearsave1,gearsets1')
        if o.cap ~= false then W.line('squadpanel:cap4|alliance1' .. (o.v2 and ',alliance2' or '') .. (o.v3 and ',alliance3' or '') .. (o.v4 and ',alliance4' or '')
            .. (o.v5 and ',alliance5' or '') .. (o.plans == false and '' or ',plans1')) end
    end
    if o.sum then W.line('squadpanel:alsum|' .. o.sum) end
    W.line('squadpanel:end')
end
-- the answer to !squad plan ui
local function alliance(W, o)
    o = o or {}
    W.line('squadpanel:al|' .. (o.sum or '1|tiamat|0|pt1|north|pt3|7|c'))
    W.line('squadpanel:alm|1|1|Oriel|PLD|75|WAR|1|100|80|300|-')
    W.line('squadpanel:alm|2|1|Koten|NIN|75|WAR|1|64|100|1200|-')
    W.line('squadpanel:alm|2|2|Mira|WHM|75|BLM|2|100|35|0|WHM/BLM')
    W.line('squadpanel:alm|3|1|Paku|BLM|0|WHM|0|0|0|0|-')
    W.line('squadpanel:alm|3|0|Extra|RNG|70|NIN|1|90|90|0|-')
    W.line('squadpanel:alo|3|3|any healer')
    W.line('squadpanel:ald|Koten|tanks 1|air|at ledge,hold2hr')
    W.line('squadpanel:alr|tanks|koten,oriel')
    W.line('squadpanel:alr|stunners|#3.2')
    W.line('squadpanel:alt|air|' .. (o.mask or 5) .. '|Tiamat flies: 100% ranged')
    W.line('squadpanel:alt|ground|0|')
    W.line('squadpanel:all|air,groundline')
    W.line('squadpanel:alk|ledge,wall')
    W.line('squadpanel:alx|Zed,Hana')
    W.line('squadpanel:alend|5')
end
-- (1.96) a tooltip seen with the mouse over everything (W.hover): the one line per member keeps the rest there
local function tipped(W, needle)
    W.hover = true; W.frame(); W.hover = nil
    for _, t in ipairs(W.tips) do if has(t, needle) then return t end end
end
local function last(W, needle) for i = #W.sent, 1, -1 do if has(W.sent[i], needle) then return W.sent[i] end end end
local function drain(W, n) for _ = 1, n or 6 do W.frame(2.5) end end
-- (1.81) pop-ups, a click on a text or a right click on a control, and the clipboard, in the stand-in ImGui
local function popups(W)
    local im = package.loaded['imgui']
    W.popups, W.menu = {}, {}
    im.OpenPopup = function(id) W.popups[id] = true end
    im.BeginPopup = function(id) W.curPopup = id; if W.popups[id] then W.menu[id] = true end return W.popups[id] == true end
    im.CloseCurrentPopup = function() if W.curPopup then W.popups[W.curPopup] = nil end end
    im.EndPopup = function() W.curPopup = nil end
    local button, colored, plain = im.Button, im.TextColored, im.Text
    im.Button = function(label, size) W.lastItem = label; return button(label, size) end
    im.TextColored = function(c, t) W.lastItem = tostring(t); return colored(c, t) end
    im.Text = function(t) W.lastItem = tostring(t); return plain(t) end
    -- W.right = the id a right click lands on, W.leftText = the text a click lands on (one frame each)
    im.IsItemClicked = function(b)
        local item = W.lastItem or ''
        if b == 1 then return W.right ~= nil and item:sub(-#W.right) == W.right end
        return W.leftText ~= nil and item == W.leftText
    end
    im.SetClipboardText = function(t) W.clip = t end
    return W
end

local function open(o, tab)
    local W = popups(LIB.world({ cfg = o and o.cfg }))
    -- (a box of several lines takes what the test types, as the one-line box of the stand-in does)
    package.loaded['imgui'].InputTextMultiline = function(id, buf) if W.inputs[id] then buf[1] = W.inputs[id] end return false end
    W.command('/menu squad'); panel(W, o); W.frame()
    if tab == 'alliance' then W.command('/menu plan tactics'); W.frame()
    elseif tab then W.command('/menu ' .. tab); W.frame() end
    return W
end

section('a server without alliances: nothing new is shown')
do
    local W = open({ cap = false })
    check(not W.button('##tabAlliance'), 'no Alliance tab')
    check(W.button('##tabSquad') and W.button('##tabBots'), 'the other tabs are there')
    check(not W.button('##allyselfight0') and not W.text('Plan') and not W.button('##raidholdmelee'), 'no party selector, no Plan row, no Raid bar')
    W.clicks['##sqstop'] = true; W.frame(); drain(W, 2)
    check(last(W, 'stop') == '/say !squad stop', 'Stop is the squad\'s own command, as before: ' .. tostring(last(W, 'stop')))
    drain(W, 8)
    check(W.said('plan ui') == 0, 'and the server is never asked about an alliance')
    W.close()
end

section('a server with alliances but without plans1: the release menu')
do
    local W = open({ plans = false, sum = '1|tiamat|0|pt1|north|pt3|7|c' })
    check(not W.button('##tabAlliance') and not W.button('##tabPlan') and W.button('##tabBots') ~= nil, 'no Alliance tab, no Plan tab: the release tabs')
    check(not W.button('##allyselfight0') and not W.button('##raidsel0') and not W.button('##allyraidbar'), 'no party selector, no Raid row')
    check(W.wins['Raid bar###sm_raidbar'] == nil, 'no Raid bar, though an alliance is formed')
    W.clicks['##sqattack'] = true; W.frame(); drain(W, 2)
    check(last(W, 'attack') == '/say !squad attack', 'Attack is the squad\'s own command: ' .. tostring(last(W, 'attack')))
    W.clicks['##sqstop'] = true; W.frame(); drain(W, 2)
    check(last(W, 'stop') == '/say !squad stop', 'and Stop: ' .. tostring(last(W, 'stop')))
    drain(W, 8)
    check(W.said('plan ui') == 0, 'and nothing asks about an alliance')
    W.close()
end

section('before the server has said what it can do')
do
    -- /menu plan needs the server's plans1 word: before its first answer it is a word the menu does not know
    local W = LIB.world()
    W.command('/menu plan'); W.frame()
    check(not W.text('Alliances are not available'), 'nothing is said about the server before its first answer')
    check(W.button('##tabSquad') ~= nil and not W.button('##tabPlan') and not W.button('##tabAlliance'), 'the menu opens without the Plan tab')
    panel(W, { cap = false }); W.frame()
    check(not W.button('##tabPlan') and not W.text('Alliances are not available'), 'nor once the answer is in')
    W.close()
end

section('(1.94) no alliance word (switched off, or an older server): the release\'s text, settings keys and help line')
do
    -- the release's keys: servermenu's own defaults (S.cfg), the same table as in v0.4.30; squadally adds six more
    local src = assert(io.open(HERE .. '/../../addons-src/servermenu/servermenu.lua', 'rb')):read('*a')
    local release = {}
    for key in assert(src:match('\n    cfg = (%b{})')):gmatch('([%w_]+) = \'') do release[#release + 1] = key end
    release[#release + 1] = 'auto_me'   -- (not a default: the load event writes it, as the release's does)
    table.sort(release)
    local function keysOf(text)
        local out = {}
        for key in text:gmatch('([%w_]+)=[^\n]*\n') do out[#out + 1] = key end
        table.sort(out)
        return table.concat(out, ',')
    end
    -- (servermenu 1.95, 2026-12-30) launcher_rows: the launcher's right-click choice Two rows / One row
    check(#release == 20, string.format('the settings have 20 keys (17 in v0.4.30, then launcher_icons, escape_closes and launcher_rows): %d', #release))
    local RELEASE_HELP = '/menu  open or close  |  /menu squad|dualbox  |  /menu gambits (dualbox)  |  /menu button  |  /menu resetbutton  |  /menu scale <0.75-3>  |  /menu opacity <10-100>  |  /menu theme classic|squad|crimson  |  /sq  |  /sq gear [slot]'
    local function help(W)
        local lines, real = {}, print
        print = function(...) lines[#lines + 1] = table.concat({ ... }, ' ') end
        W.command('/menu help')
        print = real
        return lines[#lines] or ''
    end

    -- a new installation (no settings file) on a server without the word
    local W = open({ cap = false })
    W.command('/menu opacity 50'); drain(W, 2)
    check(keysOf(W.cfg()) == table.concat(release, ','), 'the settings file has the release\'s keys and no more: ' .. keysOf(W.cfg()))
    check(not W.cfg():find('raidbar', 1, true) and not W.cfg():find('ally_advanced', 1, true) and not W.cfg():find('plan_part', 1, true)
          and not W.cfg():find('orders_bar', 1, true), 'no raidbar*, ally_advanced, plan_part or orders_bar line')
    check(help(W) == '[servermenu] ' .. RELEASE_HELP, '/menu help is the release\'s line')
    W.close()

    -- (1.82g) with plans1 the plans menu's keys are written (the old Raid bar's raidbar* and ally_advanced are gone) and help
    -- names /menu selfcheck
    W = open({})
    W.command('/menu opacity 50'); drain(W, 2)
    local five = 0
    for _, key in ipairs({ 'plan_part', 'orders_bar', 'orders_bar_auto', 'orders_row', 'orders_in_chat' }) do   -- (1.83b, F13: orders_in_chat, not raidbar_silent)
        if W.cfg():find('\n' .. key .. '=', 1, true) or W.cfg():find('^' .. key .. '=') then five = five + 1 end
    end
    check(five == 5 and not W.cfg():find('ally_advanced', 1, true) and not W.cfg():find('raidbar_pins', 1, true) and not W.cfg():find('raidbar_silent', 1, true),
          string.format('with plans1 the plans menu\'s keys are written, not the old Raid bar\'s: %d', five))
    check(help(W):find('/menu plan [part]  |  /menu friends  |  /menu selfcheck', 1, true) ~= nil, '(1.82b) and /menu help names /menu plan, /menu friends and /menu selfcheck')
    check(W.cfg():find('plan_part=', 1, true) ~= nil and W.cfg():find('orders_bar=', 1, true) ~= nil, '(1.82b) and the new menu\'s two keys')
    W.close()
end

section('(1.95; 1.82b) /menu plan and /menu selfcheck only with the plans1 word: else the release\'s answer to an unknown word')
do
    -- the release (v0.4.28) has neither word: an unknown /menu word opens or closes the menu and does nothing else.
    -- The add-on's files go to a folder of their own (as test_alliance_screens.lua does), so a self-check that did run
    -- could write its selfcheck.txt there and nowhere in the kit.
    local win = package.config:sub(1, 1) == '\\'
    local function world(o)
        local W = open(o)
        local dir = W.dir .. '/addons/servermenu/'
        os.execute(win and ('mkdir "' .. dir:gsub('/', '\\'):gsub('\\$', '') .. '" 2>nul') or ('mkdir -p "' .. dir .. '"'))
        for _, name in ipairs({ 'squadally.lua', 'imstrict.lua', 'squadcheck.lua', 'squadcheck_states.lua' }) do
            local h = assert(io.open(HERE .. '/../../addons-src/servermenu/' .. name, 'rb'))
            local text = h:read('*a'); h:close()
            local out = assert(io.open(dir .. name, 'wb')); out:write(text); out:close()
        end
        addon.path = dir
        W.selfcheckPath = dir .. 'selfcheck-100.txt'
        return W
    end
    local function written(W)
        local h = io.open(W.selfcheckPath, 'rb')
        if h then h:close() end
        return h ~= nil
    end
    local function said(W, text)
        local lines, real = {}, print
        print = function(...) lines[#lines + 1] = table.concat({ ... }, ' ') end
        local blocked = W.command(text)
        print = real
        return lines, blocked
    end
    local function shown(W) W.frame(); return W.button('##tabSquad') ~= nil end

    for _, word in ipairs({ 'plan', 'friends', 'selfcheck', 'alliance' }) do
        local W = world({ cap = false })
        local wasOpen = shown(W)
        local sent = #W.sent
        local lines, blocked = said(W, '/menu ' .. word)
        local nowOpen = shown(W)
        check(blocked and nowOpen == not wasOpen and #lines == 0,
              string.format('without plans1, /menu %s opens or closes the menu and says nothing (shown %s -> %s, %d lines)',
                  word, tostring(wasOpen), tostring(nowOpen), #lines))
        said(W, '/menu ' .. word)
        check(shown(W) == wasOpen and not W.button('##tabPlan') and not W.button('##tabAlliance'), string.format('and again: back as it was, no Plan tab (/menu %s)', word))
        for _ = 1, 150 do W.frame(0.02) end
        check(not written(W), string.format('no selfcheck.txt is written (/menu %s)', word))
        local extra = 0
        for i = sent + 1, #W.sent do if not W.sent[i]:find('^/say !squad panel') then extra = extra + 1 end end
        check(extra == 0 and W.said('plan ui', sent + 1) == 0, string.format('and nothing is sent for it (/menu %s)', word))
        W.close()
    end

    -- with the word: the Plan tab opens, and the self-check runs and writes its file
    local W = world({})
    said(W, '/menu plan')
    check(shown(W) and W.button('##tabPlan') ~= nil and W.button('##planpartMembers') ~= nil, 'with plans1, /menu plan opens the Plan tab')
    local lines = said(W, '/menu selfcheck')
    check(lines[1] ~= nil and lines[1]:find('self-check', 1, true) ~= nil, 'with plans1, /menu selfcheck starts: ' .. tostring(lines[1]))
    for _ = 1, 150 do W.frame(0.02) end
    check(written(W), 'and writes selfcheck-100.txt (one file per Size)')
    W.close()
    for _, m in ipairs({ 'squadally' }) do package.loaded[m] = nil end
end

section('(1.96, review U2) the self-check puts the menu\'s ImGui back, whatever fails')
do
    local dir = HERE .. '/../../addons-src/servermenu/'
    local realS = dofile(dir .. 'imstrict.lua')
    local C = dofile(dir .. 'squadcheck.lua')
    local function fake()
        local im = {}
        for _, n in ipairs({ 'Begin', 'End', 'BeginChild', 'EndChild', 'BeginPopup', 'EndPopup', 'OpenPopup', 'CloseCurrentPopup', 'SetNextWindowPos',
                             'SetNextWindowSize', 'SetClipboardText', 'Button', 'Text', 'SameLine', 'PushID', 'PopID' }) do
            im[n] = function() return true end
        end
        local kept = {}
        for k, v in pairs(im) do kept[k] = v end
        return im, kept
    end
    local function same(im, kept)
        for k, v in pairs(kept) do if rawget(im, k) ~= v then return false end end
        for k in pairs(im) do if kept[k] == nil then return false end end
        return true
    end
    local function run(im, strict)
        return C.new({ imgui = im, strict = strict or realS, S = { cfg = {} }, X = {}, K = {}, dir = dir, say = function() end, now = os.clock })
    end
    -- the watcher's own frame fails
    local im, kept = fake()
    local r = run(im)
    check(r.fail == nil and #r.steps > 0, 'the self-check starts: ' .. tostring(r.fail))
    r.st.frameBegin = function() error('the watcher failed', 0) end
    local okF = pcall(C.frame, r)
    check(okF and same(im, kept), 'an error in the watcher\'s frame: every ImGui function is put back')
    check(#r.errors == 1 and tostring(r.errors[1].text):find('the watcher failed', 1, true) ~= nil, 'and the error is in its report')
    -- the patching fails half way (imstrict has put its wrappers in, then fails)
    local im2, kept2 = fake()
    local strict2 = setmetatable({ patch = function(st, t, names) realS.patch(st, t, names); error('patch failed half way', 0) end }, { __index = realS })
    local r2 = run(im2, strict2)
    local okP = pcall(C.frame, r2)
    check(okP and same(im2, kept2), 'an error half way through the patching: every ImGui function is put back')
    -- the watcher's frame end fails after a drawing error
    local im3, kept3 = fake()
    local r3 = run(im3)
    r3.st.frameEnd = function() error('frame end failed', 0) end
    local okE = pcall(C.frame, r3)
    check(okE and same(im3, kept3), 'an error in the watcher\'s frame end: every ImGui function is put back')
end

io.write(string.format('\npassed %d, failed %d\n', passed, failed))
if failed > 0 then os.exit(1) end
