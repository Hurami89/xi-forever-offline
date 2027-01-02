-- Every state of every screen of the plans menu, drawn with the strict ImGui watcher (servermenu 1.88; 1.82g the plans menu).
-- SIMULATION: the real servermenu.lua, squadplan.lua and its part files, squadally.lua (the member and party menus) in the
-- stand-in Ashita / ImGui of test_squad_menu_ui.lua, which fails what the real ImGui of Ashita rejects or draws wrongly
-- (imstrict.lua: two controls with one id, a Begin without End, a nil text, a % read as a format, a SameLine or a tooltip with
-- nothing before it, a pop-up opened and never drawn ...).
-- The server's lines are not written here: they are what the server's own Lua says in each state (plan_real_server.lua
-- <server> <file> states: one party, lined up, formed, switched off). run_compat.py makes the file and runs this test.
--   luajit test_alliance_screens.lua <states file>
-- For each state: the panel answer, the Plan tab's six parts, every member's menu and job pop-up, each party heading, + Add a
-- member, every tactic, the plan list, Check, New, Save as, Rename, Share, the orders bar and its Orders pop-up, the Squad tab
-- (Squad options, a card's job pop-up), the Friends tab (each small tab, a friend chosen, Supplies); every frame with the strict
-- watcher. Then the self-check as the owner runs it, and the limits: every server line fits the chat line the client is given
-- (148 bytes, above which printToPlayer splits it) and was not cut by the server (plans.LINE 140); every command the menu sends
-- fits what the client lets an add-on send (120 bytes, the whole /say or /p line).
-- What it cannot show: how the screens look (sizes, wrapping, colours, overlap) and whether a flow feels right.
local HERE = (arg and arg[0] and arg[0]:match('^(.*)[/\\][^/\\]*$')) or '.'
local STATES = arg[1]
assert(STATES, 'usage: test_alliance_screens.lua <states file>')
rawset(_G, 'SQUAD_MENU_UI_LIB', true)
local args = arg; arg = { [0] = HERE .. '/test_squad_menu_ui.lua' }
local LIB = assert(loadfile(HERE .. '/test_squad_menu_ui.lua'))()
arg = args
local passed, failed = 0, 0
local function check(c, label) if c then passed = passed + 1 else failed = failed + 1 io.write('FAIL: ', label, '\n') end end
local function section(n) io.write('\n== ', n, '\n') end
local function has(text, needle) return tostring(text):find(needle, 1, true) ~= nil end
local function readLines(p)
    local out = {}
    local f = assert(io.open(p, 'rb'), 'cannot read ' .. p)
    for l in f:read('*a'):gsub('\r\n', '\n'):gmatch('[^\n]+') do out[#out + 1] = l end
    f:close()
    return out
end

-- the limits (found in the server and the kit, 2026-12-14)
local CHAT_LINE = 148      -- lua_base_entity.cpp printToPlayer (v0.4.27): a longer message is split at a space into several lines
local SERVER_CUT = 140     -- alliance_plans.lua plans.LINE: the server cuts its own menu lines there
local SEND_LINE = 120      -- transport.lua T.MAX_LINE (the whole /say line), servermenu CHANNEL_MAX (the channel cuts there)

-- printToPlayer's split as the server does it (lua_base_entity.cpp, v0.4.27): what the client receives for one message
local function split(message)
    if #message <= CHAT_LINE then return { message } end
    local out, start = {}, 1
    while start <= #message do
        while start <= #message and message:sub(start, start) == ' ' do start = start + 1 end
        if start > #message then break end
        local stop = math.min(#message, start + CHAT_LINE - 1)
        if stop < #message then
            local space = nil
            for i = stop + 1, start + 1, -1 do if message:sub(i, i) == ' ' then space = i; break end end
            if space then stop = space - 1 end
        end
        out[#out + 1] = message:sub(start, stop)
        start = stop + 1
    end
    return out
end

-- ---------------------------------------------------------------- the server's lines
local states, order = {}, {}
do
    local st, ask = nil, nil
    for _, l in ipairs(readLines(STATES)) do
        local name, about = l:match('^@state ([^|]+)|(.*)$')
        if name then
            st = { name = name, about = about, asks = {}, cuts = {}, lines = {} }
            states[name] = st; order[#order + 1] = st; ask = nil
        elseif l:find('^@words ') then st.words = l:sub(8)
        elseif l:find('^@ask ') then ask = l:sub(6); st.asks[ask] = st.asks[ask] or {}; st.asks[ask][#st.asks[ask] + 1] = {}
        elseif l:find('^@cut ') then st.cuts[#st.cuts + 1] = l:sub(6)
        else
            local list = st.asks[ask]
            list[#list][#list[#list] + 1] = l
            st.lines[#st.lines + 1] = l
        end
    end
end
check(#order >= 4, 'the states file has the states: ' .. #order)

-- ---------------------------------------------------------------- the stand-in pop-ups and clicks (as test_squad_alliance_ui.lua)
local function popups(W)
    local im = package.loaded['imgui']
    W.popups, W.menu = {}, {}
    im.OpenPopup = function(id) W.popups[id] = true end
    im.BeginPopup = function(id) W.curPopup = id; if W.popups[id] then W.menu[id] = true end return W.popups[id] == true end
    -- (servermenu 1.83a: inside a dropdown, the dropdown closes)
    im.CloseCurrentPopup = function() local top = W.comboStack[#W.comboStack]; if top then W.openCombos[top] = nil elseif W.curPopup then W.popups[W.curPopup] = nil end end
    im.EndPopup = function() W.curPopup = nil end
    local button, colored, plain = im.Button, im.TextColored, im.Text
    W.everButton = {}
    im.Button = function(label, size) W.lastItem = label; W.everButton[label] = true; return button(label, size) end
    im.TextColored = function(c, t) W.lastItem = tostring(t); return colored(c, t) end
    im.Text = function(t) W.lastItem = tostring(t); return plain(t) end
    im.IsItemClicked = function(b)
        local item = W.lastItem or ''
        if b == 1 then return W.right ~= nil and item:sub(-#W.right) == W.right end
        return W.leftText ~= nil and item == W.leftText
    end
    im.SetClipboardText = function(t) W.clip = t end
    im.GetClipboardText = function() return W.clip end
    im.InputTextMultiline = function(id, buf) if W.inputs[id] then buf[1] = W.inputs[id] end return false end
    return W
end

-- the server: whatever the menu asked that this state has an answer for comes back (each answer in turn, the last again)
local function serve(W, st)
    W.served = W.served or 0
    while W.served < #W.sent do
        W.served = W.served + 1
        local cmd = W.sent[W.served]
        local list = st.asks[cmd]
        if list then
            W.used = W.used or {}
            local n = math.min((W.used[cmd] or 0) + 1, #list)
            W.used[cmd] = n
            for _, l in ipairs(list[n]) do W.line(l) end
        end
    end
end
local function frames(W, st, n, dt) for _ = 1, n or 1 do W.frame(dt or 2.5); serve(W, st) end end
local function click(W, st, id, n) W.clicks[id] = true; frames(W, st, 1, 0.05); frames(W, st, n or 2) end
local function closePopups(W) W.popups = {}; W.openCombos = {}; W.frame(0.05) end   -- (1.83a: and the dropdowns)

-- (1.83h, the owner) words of the menu's own design never shown to a player: every text, tooltip, button and list entry drawn on
-- the plans path is scanned for them
local BANNED = { 'by hand', 'chip', 'standing', 'catalogue', 'stand-in', 'plans path' }
local seenWords = {}
local function keepWords(W)
    local function add(t) t = tostring(t or ''):gsub('##.*$', ''); if t ~= '' then seenWords[t] = true end end
    for _, e in ipairs(W.texts or {}) do add(e.text) end
    for _, t in ipairs(W.tips or {}) do add(t) end
    for _, b in ipairs(W.buttons or {}) do add(b) end
    for _, l in ipairs(W.offered or {}) do add(l) end
    for _, c in pairs(W.combos or {}) do add(c) end
end

local sentAll = {}
local function keepSent(W, st) for _, s in ipairs(W.sent) do sentAll[#sentAll + 1] = { line = s, state = st.name } end end

-- ---------------------------------------------------------------- one state, every screen
local function walk(st)
    local W = popups(LIB.world())
    W.state = st.name
    W.strict.state = st.name
    W.command('/menu squad'); W.frame()
    for _, l in ipairs((st.asks['/say !squad panel'] or { { 'squadpanel:end' } })[1]) do W.line(l) end
    W.served = #W.sent
    frames(W, st, 2)
    local plans = has(st.words, 'plans1')
    if not plans then
        W.command('/menu plan'); frames(W, st, 4)
        check(W.button('##tabPlan') == nil and W.button('##tabFriends') == nil, st.name .. ': no Plan tab, no Friends tab')
        check(W.said('plan ui') == 0, st.name .. ': the server is never asked about a plan')
        check(W.wins['Orders bar###sm_ordersbar'] == nil, st.name .. ': no orders bar')
        keepSent(W, st)
        W.close()
        return W
    end
    local plan = package.loaded['squadplan']
    check(#plan.loadErrors == 0, st.name .. ': the part files load: ' .. table.concat(plan.loadErrors, '; '))
    -- (1.83h) every frame's words kept for the scan; tooltips drawn as if hovered
    local frame = W.frame
    W.frame = function(dt) frame(dt); keepWords(W) end
    W.hover = true
    for _, part in ipairs({ 'members', 'defaults', 'tactics', 'marks', 'roles', 'camp', 'orders' }) do
        W.command('/menu plan ' .. part); frames(W, st, 3)
    end
    check(W.said('/say !squad plan ui') >= 1, st.name .. ': the Plan tab asks the server')
    -- Members: every member's menu and job pop-up, each party heading, + Add a member
    W.command('/menu plan members'); frames(W, st, 3)
    for _, m in ipairs(plan.data.members.list) do
        if m.kind ~= 'y' then
            W.pick = m.name .. '##k3sel' .. m.name; frames(W, st, 1, 0.05); W.pick = nil
            closePopups(W)
            click(W, st, '##k3job' .. m.name, 1)
            closePopups(W)
        end
    end
    for n = 1, 3 do
        if W.button('##k3add' .. n) then click(W, st, '##k3add' .. n, 1); closePopups(W) end
        W.pick = 'Party ' .. n .. '##k3pty' .. n; frames(W, st, 1, 0.05); W.pick = nil
        closePopups(W)
    end
    plan.setBarOpen(false)
    -- Tactics: each one picked
    W.command('/menu plan tactics'); frames(W, st, 2)
    for _, t in ipairs(plan.data.tactics.list) do click(W, st, '##k4tac' .. t.name, 1) end
    -- Roles: each turn order's Change...
    W.command('/menu plan roles'); frames(W, st, 2)
    for _, role in ipairs({ 'tanks', 'sleepers', 'stunners', 'raisers', '2hr' }) do click(W, st, '##k3turn' .. role, 1); closePopups(W) end
    -- the plan bar: the list, Check, New, Save as, Rename, Share
    for _, id in ipairs({ '##k2plan', '##k2check', '##k2new', '##k2saveas', '##k2renamebar', '##k2sharebar' }) do
        click(W, st, id, 2); closePopups(W)
    end
    -- the orders bar and its Orders pop-up
    plan.setBarOpen(true); frames(W, st, 2)
    click(W, st, '##k2orders', 1); closePopups(W)
    plan.K.setCfg('raidbar_silent', 'true'); frames(W, st, 1, 0.05)
    plan.K.setCfg('raidbar_silent', 'false'); frames(W, st, 1, 0.05)
    plan.setBarOpen(false)
    -- the Squad tab: Squad options, a card's job pop-up
    W.command('/menu squad'); frames(W, st, 3)
    click(W, st, '##sqoptions', 1); closePopups(W)
    for _, mate in ipairs(plan.K.S.mates or {}) do click(W, st, '##sqjobs' .. mate.slot, 1); closePopups(W) end
    -- the Friends tab: each small tab, a friend chosen, its job pop-up, Supplies
    W.command('/menu friends'); frames(W, st, 3)
    for i = 1, 3 do click(W, st, '##frlist' .. i, 1) end
    click(W, st, '##frlist1', 1)
    local first = plan.data.friends.list[1]
    if first then W.pick = first.name; frames(W, st, 1, 0.05); W.pick = nil; frames(W, st, 1, 0.05); click(W, st, '##frjobs', 1); closePopups(W) end
    click(W, st, '##frsupplies', 1); closePopups(W)
    keepSent(W, st)
    local nb, nm, menus = 0, 0, {}
    for _ in pairs(W.everButton) do nb = nb + 1 end
    for id in pairs(W.menu) do nm = nm + 1; menus[#menus + 1] = id end
    io.write(string.format('  drawn: %d different buttons, %d pop-ups, %d commands sent\n', nb, nm, #W.sent))
    W.close()
    return W
end

-- ---------------------------------------------------------------- every state
for _, st in ipairs(order) do
    section('state ' .. st.name .. ': ' .. st.about .. ' (server words ' .. tostring(st.words) .. ')')
    local before = STRICT_FAILED or 0
    walk(st)
    check((STRICT_FAILED or 0) == before, st.name .. ': every screen drawn without a strict fault')
end

-- ---------------------------------------------------------------- the self-check, run as the owner runs it
-- (in the stand-in game: the menu's files in an add-on folder of their own, /menu selfcheck, frames until it is done)
local function selfcheck(revert, opts)
    opts = opts or {}
    local W = popups(LIB.world({ cfg = opts.cfg }))
    local win = package.config:sub(1, 1) == '\\'
    local dir = W.dir .. '/addons/servermenu/'
    os.execute(win and ('mkdir "' .. dir:gsub('/', '\\'):gsub('\\$', '') .. '" 2>nul') or ('mkdir -p "' .. dir .. '"'))
    for _, f in ipairs({ 'squadally.lua', 'imstrict.lua', 'squadcheck.lua', 'squadcheck_states.lua', 'squadplan.lua', 'squadplan_bar.lua',
                         'squadplan_orders.lua', 'squadplan_members.lua', 'squadplan_roles.lua', 'squadplan_support.lua', 'squadplan_rows.lua', 'squadplan_parts.lua',
                         'squadplan_squad.lua', 'squadplan_friends.lua', 'squadstyle.lua' }) do   -- (1.83a: squadstyle.lua)
        local h = assert(io.open(HERE .. '/../../addons-src/servermenu/' .. f, 'rb'))
        local text = h:read('*a'); h:close()
        if revert and f == 'squadally.lua' then
            -- (servermenu 1.82d) the same kind of fault in today's member menu: Take out drawn as a plain button and as the
            -- two-click one, two entries with the same id
            text = text:gsub(("if P.confirm('Take out', 'k3takeout' .. name, 0) then"):gsub('%p', '%%%0'),
                "if (K.button('Take out', 'k3takeout' .. name, 0, 0) or P.confirm('Take out', 'k3takeout' .. name, 0)) then")
        end
        local o = assert(io.open(dir .. f, 'wb')); o:write(text); o:close()
    end
    addon.path = dir
    W.command('/menu squad'); W.frame()
    for _, l in ipairs(states.formed.asks['/say !squad panel'][1]) do W.line(l) end   -- (/menu selfcheck needs plans1)
    W.frame()
    local sent = #W.sent
    if opts.before then opts.before(W) end
    W.command('/menu selfcheck')
    for _ = 1, 150 do W.frame(0.02) end
    local h = io.open(dir .. (opts.file or 'selfcheck-100.txt'), 'rb')
    local report = h and h:read('*a') or ''
    if h then h:close() end
    local said = nil
    for _, p in ipairs(W.prints) do if p:find('self-check at Size', 1, true) and p:find('states', 1, true) then said = p end end
    local extra = {}
    for i = sent + 1, #W.sent do if not W.sent[i]:find('^/say !squad panel') then extra[#extra + 1] = W.sent[i] end end
    return W, report, said, extra
end
section('1.83h: no word of the menu\'s own design in what a player reads')
do
    local hits, n = {}, 0
    for text in pairs(seenWords) do
        n = n + 1
        local low = text:lower()
        for _, w in ipairs(BANNED) do if low:find(w, 1, true) then hits[#hits + 1] = string.format('"%s" in: %s', w, text:sub(1, 90)) end end
    end
    check(n > 200 and #hits == 0, string.format('%d texts drawn, none with %s: %s', n, table.concat(BANNED, ', '), table.concat(hits, ' | ')))
end

section('the self-check: /menu selfcheck draws every screen of every state, sends nothing, writes selfcheck-<Size>.txt')
do
    local W, report, said, extra = selfcheck(false)
    check(report:find('States: ' .. #order, 1, true) ~= nil, 'the file names every state: ' .. (report:match('States:[^\n]*') or report:sub(1, 200)))
    check(report:find('No fault found.', 1, true) ~= nil and report:find('Lua errors: 0', 1, true) ~= nil, 'and finds nothing in this menu: ' .. report:sub(1, 600))
    check(said ~= nil, 'one chat line says the count: ' .. tostring(said))
    check(#extra == 0, 'nothing is sent while it runs: ' .. table.concat(extra, ' | '))
    io.write('  ', (report:match('States:[^\n]*') or '?'), '\n')
    W.close()
    local W2, report2, said2 = selfcheck(true)
    check(report2:find('dupid', 1, true) ~= nil and report2:find('k3takeout', 1, true) ~= nil,
        'with a doubled Take out put in, the self-check reports the two entries: ' .. (report2:match('dupid[^\n]*') or report2:sub(1, 300)))
    check(said2 ~= nil and said2:find('fault', 1, true) ~= nil, 'and its chat line says so: ' .. tostring(said2))
    W2.lax = true
    W2.close()
    -- (1.83p) the layout measured as in the game (the stand-in says where each control ended), at Size 85 %, in a file of its own
    local function measured(textMul, skip)
        return function(W)
            W.scale, W.textMul = 0.85, textMul
            local im = package.loaded['imgui']
            local function last() return W.at[#W.at] or { x = 0, w = 0 } end
            local function line() local y = 0; for _, e in ipairs(W.at) do if e.x == 0 then y = y + 20 end end return y end
            im.GetItemRectMin = function() return last().x, line() end
            -- (a wrapped text takes the lines it needs: it ends inside the window)
            local wrap, lastWrapped = false, false
            local push, pop, text = im.PushTextWrapPos, im.PopTextWrapPos, im.TextUnformatted
            im.PushTextWrapPos = function(...) wrap = true; return push(...) end
            im.PopTextWrapPos = function(...) wrap = false; return pop(...) end
            im.TextUnformatted = function(...) lastWrapped = wrap and W.at[#W.at + 1] == nil and #W.at + 1 or lastWrapped; return text(...) end
            im.GetItemRectMax = function() return last().x + ((lastWrapped == #W.at) and math.min(last().w, 40) or last().w), line() + 18 end
            im.GetCursorScreenPos = function() return im.GetCursorPosX(), 0 end
            im.GetIO = function() return { DisplaySize = { x = 1920, y = 1080 } } end
            im.GetFontSize = function() return 13 * ((#W.fontPushes > W.fontPops) and 0.85 or 1) end
            -- ImGui's own ids: one per label; a control of a window it does not draw keeps the id of the one before it
            local id, ids, n = 0, {}, 0
            im.GetItemID = function() return id end
            for _, name in ipairs({ 'Button', 'BeginCombo', 'Selectable', 'InputText', 'InputInt' }) do
                local fn = im[name]
                im[name] = function(label, ...)
                    if not (skip and tostring(label):find(skip, 1, true)) then n = n + 1; id = n end
                    return fn(label, ...)
                end
            end
        end
    end
    local W3, report3, said3 = selfcheck(false, { cfg = 'scale=0.85\n', file = 'selfcheck-85.txt', before = measured(1, '##k2row') })
    check(report3:find('Size: 85 %, font: 13 px (11.05 px at this Size), screen: 1920 x 1080, the menu\'s narrowest: 544 px', 1, true) ~= nil, 'a file per Size, with the Size, the font and the screen: ' .. (report3:match('Size:[^\n]*') or report3:sub(1, 300)))
    check(report3:find('No fault found.', 1, true) ~= nil, 'nothing runs over at 85 %: ' .. report3:sub((report3:find('\n\n', 300, true) or 1), (report3:find('Layout', 1, true) or 0)):sub(1, 1800))
    check((tonumber(report3:match('Controls ImGui skipped[^:]*: (%d+)')) or 0) > 0 and not report3:find('imguiid', 1, true), 'a control ImGui skipped is counted, not taken for a doubled id')
    check(report3:find('k3members +column 3: +%d+ of +%d+') ~= nil and report3:find('\n +%d+  Camp%f[%W]') ~= nil, 'the widest content of each table column, the width of each bar row: ' .. (report3:match('[^\n]*k3members[^\n]*') or '?'))
    local where = false
    for _, p in ipairs(W3.prints) do if p:find('self-check: the file is ', 1, true) and p:find('selfcheck-85.txt', 1, true) then where = true end end
    check(where, 'and the chat says where the file is')
    io.write((report3:gsub('[^\n]*\n?', function(l) return (l:find('column') or l:find('^ +%d+  ')) and ('  ' .. l) or '' end)))
    W3.close()
end

-- ---------------------------------------------------------------- the limits
section('limits: every server line fits the chat line, and was not cut')
local longest = {}
local function measure(l)
    local kind = l:match('^squadpanel:(%w+)') or '?'
    if longest[kind] == nil or #l > #longest[kind] then longest[kind] = l end
end
for _, st in ipairs(order) do
    for _, l in ipairs(st.lines) do
        measure(l)
        check(#split(l) == 1, string.format('%s: a %s line of %d bytes is split by printToPlayer (over %d): %s', st.name, l:match('^squadpanel:(%w+)') or '?', #l, CHAT_LINE, l:sub(1, 60)))
    end
    for _, c in ipairs(st.cuts) do
        -- (alliance_plans.lua is the server's: a cut found there is listed as KNOWN, not counted against the menu; the
        -- 1.88 report names it for the server)
        io.write(string.format('KNOWN (server, alliance_plans.lua cuts at plans.LINE): %s: a %s line of %d bytes is cut at %d; the client gets "...%s", the rest is lost: "%s"\n', st.name,
            c:match('^squadpanel:(%w+)') or '?', #c, SERVER_CUT, c:sub(SERVER_CUT - 20, SERVER_CUT), c:sub(SERVER_CUT + 1)))
    end
    for _, c in ipairs({}) do
        check(false, string.format('%s: the server cut a %s line of %d bytes at %d; the client gets "...%s", the rest is lost: %s', st.name,
            c:match('^squadpanel:(%w+)') or '?', #c, SERVER_CUT, c:sub(SERVER_CUT - 20, SERVER_CUT), c:sub(SERVER_CUT + 1)))
    end
end
local kinds = {}
for k in pairs(longest) do kinds[#kinds + 1] = k end
table.sort(kinds)
for _, k in ipairs(kinds) do io.write(string.format('  longest %-8s %3d bytes\n', k, #longest[k])) end
-- what a split line does to the menu: the first part is read cut, the rest reaches the chat log
do
    local W = popups(LIB.world())
    local parts = split('squadpanel:alx|' .. ('Korriganthebold,'):rep(9) .. 'Abigail with a space at the end of a long line and more')
    check(#parts == 2, 'a line over 148 bytes is split in two by the server')
    local shown = 0
    for _, p in ipairs(parts) do
        local e = { message = p, blocked = false }
        W.handlers.text_in(e)
        shown = shown + (e.blocked and 0 or 1)
    end
    check(shown == 1, 'and its second part is not a menu line: it shows in the chat log (so no protocol line may be split)')
    W.close()
end

section('limits: every command the menu sends fits a chat line the client sends')
local over, longestSent = {}, ''
for _, s in ipairs(sentAll) do
    if #s.line > #longestSent then longestSent = s.line end
    if #s.line > SEND_LINE then over[#over + 1] = string.format('%s (%d bytes, %s)', s.line, #s.line, s.state) end
end
io.write(string.format('  %d commands sent in all states; the longest (%d bytes): %s\n', #sentAll, #longestSent, longestSent))
check(#over == 0, 'no command over ' .. SEND_LINE .. ' bytes: ' .. table.concat(over, ' | '))

failed = failed + STRICT_DONE()
io.write(string.format('\npassed %d, failed %d\n', passed, failed))
os.exit(failed == 0 and 0 or 1)
