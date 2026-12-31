-- The Squads menu 1.95 (2026-12-30, Discord #squad-suggestions, the small ones):
--   1   a food's tooltip on its whole row, not only on the price (X.foodRow)
--   4   the launcher in two rows, a right-click choice (X.launcherRows, X.launcherLayout, the launcher window)
--   5   a New mate at the level cap: limit points and merit points in place of "max level" (the server's lp line)
--   12  an attack order on the primary target is one In force button; its x ends both (alin's fifth field "kill")
-- SIMULATION: the real servermenu.lua and its parts with the stand-ins of test_squad_menu_ui.lua and plan_standin.lua. Not a
-- gameplay test; nothing is written outside a temporary folder.
--   luajit test_squad_suggestions_1230_ui.lua [<another servermenu.lua, for section 1 only: an older menu fails it>]
local HERE = (arg and arg[0] and arg[0]:match('^(.*)[/\\][^/\\]*$')) or '.'
rawset(_G, 'SQUAD_MENU_UI_LIB', true)
local args = arg; arg = { [0] = HERE .. '/test_squad_menu_ui.lua' }
local LIB = assert(loadfile(HERE .. '/test_squad_menu_ui.lua'))()
arg = args
local SI = dofile(HERE .. '/plan_standin.lua')
local Ux = dofile(HERE .. '/../../addons-src/servermenu/xifo_ui.lua')
local passed, failed = 0, 0
local function check(c, label) if c then passed = passed + 1 else failed = failed + 1 io.write('FAIL: ', label, '\n') end end
local function section(n) io.write('\n== ', n, '\n') end
local function has(text, needle) return tostring(text):find(needle, 1, true) ~= nil end
local function tipHas(W, needle) for _, t in ipairs(W.tips) do if has(t, needle) then return true end end return false end
local function saidExactly(W, line) local n = 0 for _, l in ipairs(W.sent) do if l == line then n = n + 1 end end return n end
local win = package.config:sub(1, 1) == '\\'
local function mkdir(p) if win then os.execute('mkdir "' .. p:gsub('/', '\\'):gsub('\\+$', '') .. '" 2>nul') else os.execute('mkdir -p "' .. p .. '"') end end
local function put(p, text) local f = assert(io.open(p, 'w')) f:write(text) f:close() end
local function X_of() local plan = package.loaded['squadplan']; return plan and plan.K and plan.K.X, plan end

-- ================================================================= 1
section('1. a food\'s tooltip on its whole row')
do
    local W = LIB.world({ cfg = 'theme=squad\nbutton_wide=true\n', file = args and args[1] })
    local im = package.loaded['imgui']
    -- the mouse as ImGui has it: IsItemHovered is about the LAST thing drawn. W.over1 = the id under the mouse
    local last = nil
    for _, name in ipairs({ 'Selectable', 'Button', 'Text', 'TextColored', 'TextUnformatted' }) do
        local real = im[name]
        im[name] = function(a, b, ...)
            if not W.inTip then last = (name == 'TextColored') and b or a end
            return real(a, b, ...)
        end
    end
    local beginTip, endTip = im.BeginTooltip, im.EndTooltip
    im.BeginTooltip = function() W.inTip = true; return beginTip() end
    im.EndTooltip = function() W.inTip = false; return endTip() end
    im.IsItemHovered = function() return W.over1 ~= nil and tostring(last) == W.over1 end

    W.command('/menu squad'); LIB.feed(W, { cap = 'reapply1,food1' }); W.frame()
    W.click('Food##food1'); LIB.feedSheet(W, 1, { slotLine = true }); W.frame()
    for _ = 1, 3 do W.frame(2.5) end
    for _, l in ipairs({ 'slot|1', 'hdr|0|0|0|2500|10|75|4413|4413|900|4413|1800|1', 'k|mage|4413.0.1,5718.2000.0', 'k|attack|4438.2000.0', 'end' }) do
        W.line('squadfood:' .. l)
    end
    W.frame()
    check(W.text('2,000 gil') ~= nil, 'the Food view lists the foods with their price')
    local rowTip = nil
    W.over1 = '##sf1_5718'; W.frame()
    for _, t in ipairs(W.tips) do if has(t, 'DEF:3') then rowTip = t end end
    check(rowTip ~= nil, 'the mouse on the row (not on its price): the tooltip with the food\'s stats is shown')
    check(rowTip ~= nil and has(rowTip, 'Click'), '... with what a click does: ' .. tostring(rowTip))
    W.over1 = '##sf1_4438'; W.frame()
    local n = 0
    for _, t in ipairs(W.tips) do if has(t, 'DEF:3') then n = n + 1 end end
    check(n == 1, 'one tooltip, for the row under the mouse only (' .. n .. ')')
    W.over1 = nil; W.frame()
    n = 0
    for _, t in ipairs(W.tips) do if has(t, 'DEF:3') then n = n + 1 end end
    check(n == 0, 'the mouse elsewhere: no food tooltip')
    check(W.colors == 0 and W.vars == 0 and W.begins == W.ends, 'the Food view pops what it pushes')
    W.close()
end

-- ================================================================= 4
section('4. the launcher in two rows: the layout')
do
    local W = LIB.world({ cfg = 'theme=squad\nbutton_wide=true\n' })
    local X = X_of()
    check(type(X) == 'table' and type(X.launcherLayout) == 'function' and type(X.launcherRows) == 'function', 'the menu\'s own layout functions are there')
    local function lay(widths, rows)
        local top, rowW = X.launcherLayout(widths, rows)
        local a, b = 0, 0
        for i = 1, top do a = a + widths[i] end
        a = a + math.max(0, top - 1)
        for i = top + 1, #widths do b = b + widths[i] end
        b = b + math.max(0, #widths - top - 1)
        return top, rowW, a, b
    end
    local w = { 58, 62, 54, 54, 58 }
    local top, rowW, a, b = lay(w, 2)
    check(top == 3 and a == 176 and b == 176 and rowW == 176, 'five: 3 over 2, both rows 176 wide (' .. top .. ', ' .. a .. ', ' .. b .. ')')
    check(w[1] == 58 and w[2] == 62 and w[3] == 54 and w[4] + w[5] == 175 and w[4] == 85 and w[5] == 90, 'the bottom two are widened, the last takes the odd pixel: ' .. w[4] .. ', ' .. w[5])
    w = { 58, 62, 54, 58 }; top, rowW, a, b = lay(w, 2)
    check(top == 2 and a == b and rowW == 121, 'four: 2 over 2, equally wide (' .. a .. ', ' .. b .. ')')
    w = { 58, 62, 54 }; top, rowW, a, b = lay(w, 2)
    check(top == 2 and w[3] == 121 and a == 121 and b == 121, 'three: 2 over 1, the one below as wide as the row (' .. w[3] .. ')')
    w = { 50, 50, 60, 60 }; top, rowW, a, b = lay(w, 2)
    check(top == 2 and a == b and rowW == 121 and w[1] + w[2] == 120 and w[3] == 60, 'a wider bottom row: the top row is widened instead')
    w = { 58, 62, 54, 54, 58 }; top, rowW, a, b = lay(w, 1)
    check(top == 5 and rowW == 290 and b == 0 and w[5] == 58, 'one row: all five in it, nothing widened, 290 wide with its four dividers')
    w = { 58 }; top, rowW = lay(w, 1)
    check(top == 1 and rowW == 58, 'one half alone')
    W.close()
end

section('4. the launcher in two rows: drawn')
do
    -- which halves stand in which row, from where each control starts (a new line starts at x 0)
    local function rows(W)
        local out, row = {}, nil
        local inButton = false
        for _, e in ipairs(W.at) do
            local id = e.label:match('##(sm_%a+)$')
            if id == 'sm_open' then inButton = true; row = { w = 0 }; out[1] = row
            elseif inButton and e.x == 0 and (id or e.label == 'dummy') then
                if e.label ~= 'dummy' or e.w > 1 then
                    if id then row = { w = 0 }; out[#out + 1] = row end
                end
            end
            if inButton and row then
                if id then row[#row + 1] = id; row.w = row.w + e.w
                elseif e.label == 'dummy' and e.w == 1 then row.w = row.w + 1 end
            end
            if id == W.lastHalf then break end
        end
        return out
    end
    local function names(row) return row and table.concat(row, ',') or '' end
    local function setUp(cfg, o)
        o = o or {}
        local W = LIB.world({ cfg = 'theme=squad\nbutton_wide=true\nbutton_x=100\nbutton_y=180\n' .. (cfg or '') })
        local im = package.loaded['imgui']
        local dir = W.dir .. '/config/addons/xiforever/Testcharone_1'
        mkdir(dir); put(dir .. '/gambits.loaded', Ux.presence_text('0.3.9'))
        if o.trove ~= false then put(dir .. '/trove.loaded', Ux.presence_text('0.6.0')) end
        if o.port then put(dir .. '/port.loaded', Ux.presence_text('1.4.0')); put(dir .. '/port.row', Ux.presence_text('1.4.0')) end
        LIB.feed(W); W.frame(2.1); W.frame()
        local X = X_of()
        if o.orders then X.ordersShortcut = function() return true end end
        if o.stacked then
            X.barIcon = function(name) return { ptr = name } end
            W.icons, W.labels = {}, {}
            local getList = im.GetWindowDrawList
            im.GetWindowDrawList = function()
                local d = getList()
                d.AddImage = function(_, ptr) W.icons[#W.icons + 1] = ptr end
                d.AddText = function(_, _, _, text) W.labels[#W.labels + 1] = text end
                return d
            end
        end
        W.lastHalf = o.orders and 'sm_orders' or (o.port and 'sm_port') or (o.trove ~= false and 'sm_trove') or 'sm_gsq'
        W.frame()
        return W, X, im
    end

    -- one row is the default, and what it was
    local W, X = setUp('', { port = true, orders = true })
    local r = rows(W)
    check(#r == 1 and names(r[1]) == 'sm_open,sm_gsq,sm_trove,sm_port,sm_orders', 'no setting: one row of five, as before: ' .. names(r[1]))
    check(r[1].w == 54 + 60 + 50 + 50 + 54 + 4, 'names only: the widths of before and four dividers (' .. r[1].w .. ')')
    check(not has(W.cfg(), 'launcher_rows=2'), 'the setting is not 2 by itself')
    W.close()

    -- two rows, names only, five halves
    W, X = setUp('launcher_rows=2\n', { port = true, orders = true })
    r = rows(W)
    check(#r == 2 and names(r[1]) == 'sm_open,sm_gsq,sm_trove' and names(r[2]) == 'sm_port,sm_orders', 'Two rows, five: Squads, Gambits, Trove over Port, Orders: ' .. names(r[1]) .. ' / ' .. names(r[2]))
    check(r[1].w == r[2].w and r[1].w == 54 + 60 + 50 + 2, 'both rows equally wide (' .. r[1].w .. ', ' .. tostring(r[2] and r[2].w) .. ')')
    check(W.sizes['Port##sm_port'][2] == 20 and W.sizes['Squads##sm_open'][2] == 20, 'names only: every half 20 high, in both rows')
    local line = false
    for _, e in ipairs(W.at) do line = line or (e.label == 'dummy' and e.x == 0 and e.w == r[1].w) end
    check(line, 'a line as wide as the rows stands between them')
    -- every half still works: click, lit, tooltip, drag
    local from = #W.sent + 1
    W.clicks['Port##sm_port'] = true; W.frame(); W.frame()
    check(W.said('/port open', from) == 1, 'a half of the bottom row is clicked as before (/port open)')
    W.clicks['Squads##sm_open'] = true; W.frame(); W.frame()
    local sel = X_of() and package.loaded['squadplan'].K.C.sel
    check(W.look['Squads##sm_open'] == sel or (type(W.look['Squads##sm_open']) == 'table' and W.look['Squads##sm_open'][1] == sel[1] and W.look['Squads##sm_open'][2] == sel[2]),
        'the Squads half is lit while the menu is open')
    W.clicks['Squads##sm_open'] = true; W.frame(); W.frame()
    W.hoverOn = 'Orders##sm_orders'; W.frame(); W.hoverOn = nil
    check(tipHas(W, 'orders bar'), 'a tooltip on a half of the bottom row')
    W.dragOn, W.dragDelta = 'Orders##sm_orders', { 30, -20 }; W.frame()
    W.dragOn = nil; W.frame(); W.frame(1.2)
    check(W.winPos['##servermenu_button'][1] == 130 and W.winPos['##servermenu_button'][2] == 160, 'dragging a half of the bottom row moves the launcher: ' ..
        tostring(W.winPos['##servermenu_button'][1]) .. ', ' .. tostring(W.winPos['##servermenu_button'][2]))
    check(W.colors == 0 and W.vars == 0 and W.begins == W.ends, 'the launcher pops what it pushes')
    W.close()

    -- the right-click menu, on every half, switches it
    local im
    W, X, im = setUp('', { port = true, orders = true })
    local menus, items = {}, {}
    im.BeginPopupContextItem = function(id) menus[#menus + 1] = id; return W.menuOn == id end
    im.EndPopup = function() end
    im.MenuItem = function(label) items[#items + 1] = label; if W.pickItem == label then W.pickItem = nil; return true end return false end
    W.frame()
    check(#menus == 5, 'one row: a right-click menu on each of the five halves (' .. #menus .. ')')
    W.menuOn = '##sm_buttonmenu_sm_trove'; items = {}; W.frame()
    check(has(table.concat(items, '|'), 'Two rows') and not has(table.concat(items, '|'), 'One row'), 'the menu offers Two rows')
    W.pickItem = 'Two rows'; W.frame(); W.menuOn = nil; menus = {}; W.frame(); W.frame(3)
    r = rows(W)
    check(#r == 2 and #r[1] == 3 and #r[2] == 2 and has(W.cfg(), 'launcher_rows=2'), 'Two rows: drawn in two rows at once, and saved')
    menus = {}; W.frame()
    check(#menus == 5, 'two rows: still a right-click menu on each half (' .. #menus .. ')')
    W.menuOn = '##sm_buttonmenu_sm_orders'; items = {}; W.frame()
    check(has(table.concat(items, '|'), 'One row') and not has(table.concat(items, '|'), 'Two rows'), 'in two rows the menu offers One row (from a half of the bottom row)')
    W.pickItem = 'One row'; W.frame(); W.menuOn = nil; W.frame(); W.frame(3)
    r = rows(W)
    check(#r == 1 and #r[1] == 5 and has(W.cfg(), 'launcher_rows=1'), 'One row: back, and saved')
    W.close()

    -- four, three, two
    W = setUp('launcher_rows=2\n', { orders = true })
    r = rows(W)
    check(#r == 2 and names(r[1]) == 'sm_open,sm_gsq' and names(r[2]) == 'sm_trove,sm_orders' and r[1].w == r[2].w, 'four: 2 over 2, equally wide: ' .. names(r[1]) .. ' / ' .. names(r[2]))
    W.close()
    W = setUp('launcher_rows=2\n')
    r = rows(W)
    check(#r == 2 and names(r[1]) == 'sm_open,sm_gsq' and names(r[2]) == 'sm_trove' and W.sizes['Trove##sm_trove'][1] == 54 + 60 + 1, 'three: 2 over 1, Trove as wide as the row: ' .. tostring(W.sizes['Trove##sm_trove'][1]))
    W.close()
    W, X, im = setUp('launcher_rows=2\n', { trove = false })
    r = rows(W)
    check(#r == 1 and names(r[1]) == 'sm_open,sm_gsq' and W.sizes['Gambits##sm_gsq'][1] == 60, 'two halves: one row whatever the setting says')
    items = {}
    im.BeginPopupContextItem = function(id) return id == '##sm_buttonmenu_sm_open' end
    im.EndPopup = function() end
    im.MenuItem = function(label) items[#items + 1] = label; return false end
    W.frame()
    check(has(table.concat(items, '|'), 'One row'), 'the setting can still be turned off there')
    W.close()

    -- stacked (the pictures), five halves, and the right edge of the screen
    W, X, im = setUp('launcher_rows=2\nbutton_x=700\n', { port = true, orders = true, stacked = true })
    im.GetIO = function() return { DisplaySize = { x = 800, y = 600 } } end
    W.icons, W.labels = {}, {}; W.frame()
    r = rows(W)
    check(table.concat(W.icons, ',') == 'squads,gambits,trove,port,orders' and table.concat(W.labels, ',') == 'Squads,Gambits,Trove,Port,Orders',
        'stacked: every half has its picture and its name, in order: ' .. table.concat(W.icons, ','))
    check(#r == 2 and #r[1] == 3 and #r[2] == 2 and r[1].w == r[2].w and r[1].w == 58 + 62 + 54 + 2, 'stacked: 3 over 2, equally wide (' .. tostring(r[1] and r[1].w) .. ')')
    check(W.sizes['##sm_orders'][2] == 45 and W.sizes['##sm_open'][2] == 45, 'stacked: every half 45 high')
    W.frame(); W.frame()
    check(W.winPos['##servermenu_button'][1] + r[1].w + 2 <= 800 and W.winPos['##servermenu_button'][1] >= 700 - 176,
        'two rows near the right edge: moved in by the width of a ROW, not of all five (' .. tostring(W.winPos['##servermenu_button'][1]) .. ')')
    W.close()
    W, X, im = setUp('button_x=700\n', { port = true, orders = true, stacked = true })
    im.GetIO = function() return { DisplaySize = { x = 800, y = 600 } } end
    W.frame(); W.frame(); W.frame()
    check(W.winPos['##servermenu_button'][1] + 58 + 62 + 54 + 54 + 58 + 4 + 2 <= 800, 'one row near the right edge: moved in by all five, as before (' .. tostring(W.winPos['##servermenu_button'][1]) .. ')')
    W.close()
end

-- ================================================================= 5
section('5. limit points and merit points at the level cap')
do
    local W = LIB.world({ cfg = 'theme=squad\nbutton_wide=true\n' })
    local X = X_of()
    local cap, low = { job = 'WHM', level = 75, cur = 0, needed = 0 }, { job = 'WHM', level = 60, cur = 1200, needed = 44000 }
    local t, ratio = X.expRowText(cap, nil)
    check(t == 'EXP  WHM 75  -  max level' and ratio == 1, 'an older server (no lp line): the row of before: ' .. t)
    t, ratio = X.expRowText(cap, { cur = 6420, per = 10000, merits = 3, most = 30, mode = 1 })
    check(t == 'Limit points  6,420 / 10,000     Merit points  3 / 30', 'earning limit points: ' .. t)
    check(math.abs(ratio - 0.642) < 1e-9, 'the bar is the limit points (' .. ratio .. ')')
    t, ratio = X.expRowText(cap, { cur = 6420, per = 10000, merits = 3, most = 30, mode = 0 })
    check(t == 'EXP  WHM 75  -  max level     Merit points  3 / 30' and ratio == 1, 'in EXP mode: the row of before, then the merit points: ' .. t)
    t = X.expRowText(cap, { cur = 6420, per = 10000, merits = 3, most = 30, mode = -1 })
    check(t == 'EXP  WHM 75  -  max level     Merit points  3 / 30', 'mode not known: as EXP mode')
    t, ratio = X.expRowText(low, { cur = 6420, per = 10000, merits = 3, most = 30, mode = 1 })
    check(t == 'EXP  1,200 / 44,000   (42,800 to WHM 61)' and math.abs(ratio - 1200 / 44000) < 1e-9, 'below the cap the EXP row is never replaced: ' .. t)

    -- through the sheet, as the server sends it
    local function sheet(lp, exp)
        local function s(l) W.line('squadsheet:' .. l) end
        s('slot|1'); s('hdr|Mate1|WHM|75|BLM|37|auto|balanced|Hume|15'); s('job|WHM|75')
        s(exp or 'exp|WHM|75|0|0')
        if lp then s(lp) end
        s('vital|HP|1500|1600'); s('vital|MP|0|0'); s('vital|TP|1200|3000')
        s('stat|STR|70'); s('combat|Attack|300'); s('haste|gear|500')
        s('end')
    end
    W.command('/menu squad'); LIB.feed(W); W.frame()
    W.click('Profile##sheet1'); sheet(nil); W.frame()
    check(W.text('EXP  WHM 75  -  max level') ~= nil and W.text('Merit points') == nil, 'the Profile, no lp line: EXP ... max level')
    for _ = 1, 4 do W.frame(2.5) end
    sheet('lp|6420|10000|3|30|1'); W.frame()
    check(W.text('Limit points  6,420 / 10,000     Merit points  3 / 30') ~= nil and W.text('max level') == nil,
        'the Profile with the lp line: limit points and merit points in place of the EXP row')
    for _ = 1, 4 do W.frame(2.5) end
    sheet('lp|6420|10000|3|30|0'); W.frame()
    check(W.text('EXP  WHM 75  -  max level     Merit points  3 / 30') ~= nil, 'the Profile, EXP mode: max level and the merit points')
    for _ = 1, 4 do W.frame(2.5) end
    sheet(nil); W.frame()
    check(W.text('EXP  WHM 75  -  max level') ~= nil and W.text('Merit points') == nil, 'an answer without the line again (a Classic mate): no merit points left over')
    for _ = 1, 4 do W.frame(2.5) end
    sheet('lp|bad'); W.frame()
    check(W.text('EXP  WHM 75  -  max level') ~= nil and #W.prints == 0 or not has(table.concat(W.prints, ' '), 'hit a problem'), 'a line that cannot be read is skipped')
    check(W.colors == 0 and W.vars == 0 and W.begins == W.ends, 'the Profile pops what it pushes')
    W.close()

    -- the kept sheet's live line (squadkeep.lua): the lp word becomes the lp line
    local keep = io.open(HERE .. '/../../addons-src/servermenu/squadkeep.lua', 'rb'):read('*a')
    check(has(keep, "elseif name == 'lp' then feed('lp|' .. value);"), 'squadkeep.lua hands the live line\'s lp word to the sheet reader')
end

-- ================================================================= 12
section('12. an attack order on the primary target: one In force button')
do
    local W = LIB.world()
    local im = package.loaded['imgui']
    W.popups = {}; W.openCombos = {}
    im.OpenPopup = function(id) W.popups[id] = true end
    im.BeginPopup = function(id) W.curPopup = id; return W.popups[id] == true end
    im.CollapsingHeader = function() return true end
    W.command('/menu squad'); W.frame()
    local srv = SI.attach(W, 'formed')
    W.frame()
    local plan = package.loaded['squadplan']
    plan.setBarOpen(true); srv.frames(6)
    local function chips(pattern)
        local out = {}
        for _, b in ipairs(W.buttons) do
            local l, id = b:match('^(.*) x(##k2chip%d+)$')
            if id and l:lower():find(pattern) then out[#out + 1] = { l, id } end
        end
        return out
    end
    W.line('squadpanel:alin|-|attack Wyvern Add|all|attack|kill'); W.line('squadpanel:alend|0'); W.frame()
    local attack, primary = chips('attack'), chips('primary')
    check(#attack == 1 and #primary == 0, 'one button for the two (' .. #attack .. ' attack, ' .. #primary .. ' primary target)')
    check(#attack == 1 and has(attack[1][1], 'Wyvern') and has(attack[1][1]:lower(), 'wyvern add'), 'the name is not shortened: ' .. tostring(attack[1] and attack[1][1]))
    W.hover = true; W.frame(); W.hover = false
    check(tipHas(W, 'It is the primary target too') and tipHas(W, 'Click to cancel both.'), 'its tooltip says it is the primary target too, and that a click ends both')
    attack = chips('attack')
    W.click(attack[1][2], 0); W.frame()
    check(#chips('attack') == 0, 'it goes at once')
    srv.frames(6)
    check(saidExactly(W, '/say !squad plan inforce off all attack') == 1, 'its x: plan inforce off all attack (the server ends both)')

    -- two monsters: two buttons as before, and the plain attack button's tooltip
    W.line('squadpanel:alin|kill off|primary target: Fafnir|all|kill'); W.line('squadpanel:alin|-|attack Wyvern Add|pt2|attack'); W.line('squadpanel:alend|0'); W.frame()
    attack, primary = chips('attack'), chips('primary')
    check(#attack == 1 and #primary == 1, 'two monsters: two buttons (' .. #attack .. ', ' .. #primary .. ')')
    W.hover = true; W.frame(); W.hover = false
    check(not tipHas(W, 'It is the primary target too'), 'a plain attack button says nothing of the primary target')
    W.close()
end

local strict = STRICT_DONE and STRICT_DONE() or 0
io.write(string.format('\npassed %d, failed %d\n', passed, failed + strict))
os.exit((failed + strict) == 0 and 0 or 1)
