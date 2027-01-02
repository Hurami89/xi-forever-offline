-- The real menu against the REAL server (servermenu 1.82g, the kit integration pass, 2026-12-16): the plans menu's files
-- (servermenu.lua, squadplan.lua and squadplan_*.lua) fed the lines the server's own Lua says (plan_real_server.lua: the real
-- alliance_plans.lua, alliance_members.lua, alliance_form.lua, alliance_calls.lua, alliance.lua, alliance_marks.lua and
-- bots_friends.lua in a stand-in world), in one party, an alliance lined up and formed. Checked control by control: the
-- screen shows what the server said (member rows, settings, gambits, Defaults rows and their kinds, tactics and pins, chips,
-- the plan list, Check, friends rows), and every command the menu sends is taken by the real server (answered with alok or a
-- changed line, not a refusal the menu did not expect, an unknown word or a usage text) and changes what it should.
-- SIMULATION with the stand-ins of test_squad_menu_ui.lua; not a gameplay test. Words that live in squad.lua (the release's
-- camp, pull, call words) and !botjob / !recruit are not loaded in plan_real_server.lua: they are listed, not judged.
--   luajit test_squad_plan_real.lua <server root>        (from this folder)
local HERE = (arg and arg[0] and arg[0]:match('^(.*)[/\\][^/\\]*$')) or '.'
local ROOT = arg and arg[1]
assert(ROOT, 'usage: test_squad_plan_real.lua <server root>')
rawset(_G, 'SQUAD_MENU_UI_LIB', true)
local args = arg; arg = { [0] = HERE .. '/test_squad_menu_ui.lua' }
local LIB = assert(loadfile(HERE .. '/test_squad_menu_ui.lua'))()
arg = args
local RS = dofile(HERE .. '/plan_real_server.lua')
local passed, failed = 0, 0
local function check(c, label) if c then passed = passed + 1 else failed = failed + 1 io.write('FAIL: ', label, '\n') end end
local function section(n) io.write('\n== ', n, '\n') end
local function has(text, needle) return tostring(text):find(needle, 1, true) ~= nil end
local function split(text) local f = {} for x in (text .. '|'):gmatch('([^|]*)|') do f[#f + 1] = x end return f end

-- a world with pop-ups that open, tick boxes, text boxes; attached to the real server in a scenario
local function open(scenario)
    local W = LIB.world()
    local im = package.loaded['imgui']
    W.popups = {}; W.openCombos = {}
    im.OpenPopup = function(id) W.popups[id] = true end
    im.BeginPopup = function(id) W.curPopup = id; return W.popups[id] == true end
    im.EndPopup = function() end
    -- (servermenu 1.83a: inside a dropdown, the dropdown closes)
    im.CloseCurrentPopup = function() local top = W.comboStack[#W.comboStack]; if top then W.openCombos[top] = nil elseif W.curPopup then W.popups[W.curPopup] = nil end end
    W.ticks = {}
    im.Checkbox = function(label, t)
        W.ticks[label] = t[1]
        if W.clicks[label] then W.clicks[label] = nil; t[1] = not t[1]; return true end
        for key in pairs(W.clicks) do
            if key:sub(1, 2) == '##' and label:sub(-#key) == key then W.clicks[key] = nil; t[1] = not t[1]; return true end
        end
        return false
    end
    W.command('/menu squad'); W.frame()
    local srv = RS.attach(W, ROOT, scenario)
    W.frame()
    return W, srv, package.loaded['squadplan']
end

-- (1.83a) a tactic is an entry of a list (a selectable), not a button
local function listed(W, label) for _, l in ipairs(W.offered) do if l == label then return true end end return false end
local function frames(W, srv, n) srv.frames(n or 4) end
local function click(W, srv, id) W.clicks[id] = true; W.frame(); srv.frames(3) end
local function pick(W, srv, id, label) W.openCombo, W.pick = id, label; W.frame(); W.openCombo, W.pick = nil, nil; srv.frames(3) end

-- the server's last line of a kind (and key) in everything it said so far
local function lastLines(srv, name)
    local out = {}
    for _, s in ipairs(srv.said) do
        for _, l in ipairs(s.lines) do
            local key, rest = l:match('^squadpanel:(%l+)|(.*)$')
            if key == name then out[#out + 1] = split(rest) end
        end
    end
    return out
end

-- (1.84) the place of a kind among the base rows as the server sent them last (the id of its number box), its call and its number
local function baseAt(srv, kind)
    local last, top, n = {}, 0, 0
    for _, f in ipairs(lastLines(srv, 'aldf')) do local at = tonumber(f[1]); if at == 1 then last, top = {}, 0 end last[at] = f; top = math.max(top, at) end
    for i = 1, top do local f = last[i]; if f and f[2] == '1' then n = n + 1; if f[5] == kind then return n, f[3], i end end end
    return 0
end

-- the almb rows the server sent last, by name
local function rowsOf(srv)
    local by, order = {}, {}
    for _, f in ipairs(lastLines(srv, 'almb')) do
        if by[f[3]] == nil then order[#order + 1] = f[3] end
        by[f[3]] = f
    end
    return by, order
end

-- (1.83p) Range and Attack show what is in effect for auto ("Melee", "On"); WHM and BLM have "By job (15)"
local RANGE = { ['1'] = 'Melee', ['4'] = '6 yalms', ['5'] = '10 yalms', ['2'] = '15 yalms', ['6'] = '18 yalms', ['3'] = '20 yalms' }
local ATTACK = { ['1'] = 'On', ['2'] = 'Off' }
local JOB_RANGE = { WHM = 'By job (15)', BLM = 'By job (15)', RDM = '9 yalms', BRD = '14 yalms', RNG = '12 yalms', SMN = '15 yalms', COR = '10 yalms' }
local JOB_ATTACK = { BLM = 'Off', RNG = 'Off' }
local function rangeLabel(v, job) if v == '0' then return JOB_RANGE[job] or 'Melee' end return RANGE[v] end
local function attackLabel(v, job) if v == '0' then return JOB_ATTACK[job] or 'On' end return ATTACK[v] end
local POS = { ['0'] = 'Normal', ['1'] = 'Behind enemy', ['2'] = 'For my Trick Attack', ['3'] = 'With you', ['4'] = 'Behind tank', ['5'] = 'Front', ['6'] = 'Side' }

-- every command the menu sent to a word of the plans path: taken (alok / a changed line), or listed why not
local PLANS_WORDS = { '^!squad plan', '^!squad alliance', '^!squad role', '^!squad mark', '^!bots friends', '^!bots invite', '^!bots befriend' }
local function judge(srv, expectRefused)
    local bad, notRun = {}, {}
    for _, s in ipairs(srv.said) do
        local mine = false
        for _, p in ipairs(PLANS_WORDS) do if s.cmd:find(p) then mine = true end end
        if mine then
            local text = table.concat(s.lines, '\n')
            local no = text:match('squadpanel:alno|([^\n]*)')
            local expected = false
            for _, e in ipairs(expectRefused or {}) do if s.cmd:find(e) then expected = true end end
            if text:find('@error', 1, true) then bad[#bad + 1] = s.cmd .. '  -> Lua error: ' .. text
            elseif no and not expected then bad[#bad + 1] = s.cmd .. '  -> alno|' .. no
            elseif #s.lines == 0 and not s.cmd:find('code begin', 1, true) and not s.cmd:find('code part', 1, true) then
                bad[#bad + 1] = s.cmd .. '  -> nothing said'
            elseif not text:find('squadpanel:', 1, true) and (text:find('usage', 1, true) or (s.lines[1] or ''):find('^!squad')) then
                bad[#bad + 1] = s.cmd .. '  -> usage: ' .. (s.lines[1] or '')
            end
        elseif s.how and (s.how:find('^release') or s.how:find('^not run')) then
            notRun[s.cmd] = s.how
        end
    end
    return bad, notRun
end

-- ======================================================================== the screens show what the server said
for _, sc in ipairs(RS.SCENARIOS) do
    section('the screens, ' .. sc .. ': what the real server said')
    local W, srv, plan = open(sc)
    check(#plan.loadErrors == 0, sc .. ': the files load: ' .. table.concat(plan.loadErrors, '; '))
    W.command('/menu plan members'); frames(W, srv, 8)
    check(plan.lineError == nil, sc .. ': every line read: ' .. tostring(plan.lineError and (plan.lineError.line .. ' ' .. plan.lineError.err)))
    -- the plan bar: al
    local al = lastLines(srv, 'al')
    al = al[#al]
    check(al and W.combos['##k2plan'] == al[2], sc .. ': the plan bar names the plan in use: ' .. tostring(al and al[2]))
    check(al and (W.button(string.format('Check %s##k2check', al[13])) or (al[13] == '0' and W.button('Check##k2check'))),
          sc .. ': Check with the count of al field 13: ' .. tostring(al and al[13]))
    -- the members
    local rows, order = rowsOf(srv)
    check(#order >= 5 and #plan.data.members.list == #order, sc .. ': one row per almb line (' .. #order .. ')')
    local wrong = {}
    for _, name in ipairs(order) do
        local f = rows[name]
        if f[4] == 'y' then
            if W.combos['##k3job' .. name] then wrong[#wrong + 1] = name .. ': controls on your own row' end
        elseif f[4] == 'b' and f[21] ~= nil and f[21] ~= 'out' then
            -- (fix round 2) a bot player not out: the server sets its row only while it is out; shown, not changeable
            if W.combos['##k3job' .. name] or W.combos['##k3range' .. name] or W.combos['##k3gs' .. name] then
                wrong[#wrong + 1] = name .. ': controls on a bot player not out'
            end
        else
            local job = W.combos['##k3job' .. name]   -- (1.83a: the job is a dropdown field)
            local want = plan.jobText(f[7], tonumber(f[8]), f[9], tonumber(f[10]))
            if not (job and has(job, want)) then wrong[#wrong + 1] = string.format('%s job %s, wanted %s', name, tostring(job), want) end
            if W.combos['##k3range' .. name] ~= rangeLabel(f[12], f[7]) then wrong[#wrong + 1] = name .. ' range ' .. tostring(W.combos['##k3range' .. name]) end
            local wantA = plan.round4() and (({ ['3'] = 'Melee', ['4'] = 'Ranged', ['5'] = 'Off' })[f[13]]
                or string.format('By job (%s)', ({ RNG = 'Ranged', COR = 'Ranged', WHM = 'Off', BLM = 'Off', BRD = 'Off', SMN = 'Off' })[f[7]] or 'Melee')) or attackLabel(f[13], f[7])
            if W.combos['##k3attack' .. name] ~= wantA then wrong[#wrong + 1] = name .. ' attack ' .. tostring(W.combos['##k3attack' .. name]) end
            if W.combos['##k3pos' .. name] ~= (not plan.round4() and POS[f[14]] or nil) then   -- (1.86, round 4: no Position column)
                 wrong[#wrong + 1] = name .. ' pos ' .. tostring(W.combos['##k3pos' .. name]) end
            if W.combos['##k3rest' .. name] ~= nil then wrong[#wrong + 1] = name .. ': a Rest in fights column (1.83b: a Defaults row)' end
            local g = W.combos['##k3gs' .. name]
            local wantG = (f[11] == 's' and (f[4] == 'b' and 'Its own job rules' or ('Stock ' .. f[7]))) or (f[11] == 'a' and ('Stock ' .. f[7] .. ' alliance')) or nil
            if f[11]:match('^%d+$') then
                for _, s in ipairs(lastLines(srv, 'algs')) do if s[2] == f[11] then wantG = s[3] end end
            end
            if g ~= wantG then wrong[#wrong + 1] = string.format('%s gambit %s, wanted %s', name, tostring(g), tostring(wantG)) end
            -- (1.82h) where it is (almb's last field): a few words beside the name, Call for one at home or that could not come
            local where = plan.members.whereText(f[21])
            if where and not W.text(where) then wrong[#wrong + 1] = string.format('%s: no "%s" beside the name', name, where) end
            if plan.members.callable({ where = f[21], party = tonumber(f[1]) }) and not W.button('##k3call' .. name) then wrong[#wrong + 1] = name .. ': no Call' end
        end
    end
    check(#wrong == 0, sc .. ': every member row shows its almb fields: ' .. table.concat(wrong, '; '))
    -- the Defaults: every aldf row drawn, its What known in the catalogue (aldw), who as sent
    W.command('/menu plan defaults'); frames(W, srv, 3)
    -- (1.83b, F5) own rows: who / what / value; base rows (field 2 = 1): their value only (none to choose: fixed text)
    local unknown, count, bases, seenBase = {}, 0, 0, {}
    for _, f in ipairs(lastLines(srv, 'aldf')) do
        count = count + 1
        if f[2] == '1' then
            if not seenBase[f[3]] then seenBase[f[3]] = true; bases = bases + 1 end
            local val = W.combos['##k4def' .. f[1] .. 'val']
            -- (1.83q) the two rest rows: a number box
            -- (1.84) and the Engage distance and Wait for Raise
            if ({ rest = 1, restfight = 1, engagedist = 1, raisewait = 1, spacing = 1 })[f[5]] then val = W.ints['##k4defrestb' .. baseAt(srv, f[5]) .. 'v'] end
            if W.combos['##k4def' .. f[1] .. 'what'] ~= nil or val == nil or val == '?' then unknown[#unknown + 1] = 'base ' .. f[1] .. ' ' .. f[3] .. ' -> ' .. tostring(val) end
        else
            local what = W.combos['##k4def' .. f[1] .. 'what']
            if what == nil or what == f[3] or what == '?' then unknown[#unknown + 1] = f[1] .. ' ' .. f[3] .. ' -> ' .. tostring(what) end
        end
    end
    check(count >= 6 and bases >= 6 and #unknown == 0, sc .. ': every Defaults row drawn with its order from the catalogue, its base rows (round 3: eight, before: six): ' .. table.concat(unknown, '; '))
    check(W.text('Read from the top: for each member the first row that fits it decides.') ~= nil, sc .. ': the rule line')
    check(#plan.data.orders.list == #lastLines(srv, 'aldw'), sc .. ': the whole catalogue read (' .. #plan.data.orders.list .. ')')
    -- Tactics: each alt as a button; a happens-once two-hour row known as Two-hour now
    W.command('/menu plan tactics'); frames(W, srv, 3)
    local missing = {}
    for _, f in ipairs(lastLines(srv, 'alt')) do if not listed(W, f[1] .. '##k4tac' .. f[1]) then missing[#missing + 1] = f[1] end end
    check(#missing == 0, sc .. ': every tactic listed: ' .. table.concat(missing, ','))
    W.clicks['##k4tacopener'] = true; W.frame(); frames(W, srv, 1)
    check(W.combos['##k4tacopener1what'] == 'Two-hour now', sc .. ': the opener tactic\'s row (2hr, id -) reads Two-hour now: ' .. tostring(W.combos['##k4tacopener1what']))
    check(W.button('Turn on##k4tacturnopener') and not W.button('Sure? 2hr##k4tacturnopener'), sc .. ': a tactic that orders a two-hour asks twice (first click)')
    -- Marks, Roles, Camp: drawn with no Lua error
    for _, part in ipairs({ 'marks', 'roles', 'camp' }) do W.command('/menu plan ' .. part); frames(W, srv, 2) end
    check(plan.lineError == nil, sc .. ': no line error after the parts')
    W.command('/menu plan roles'); frames(W, srv, 3)
    local t = W.tables['##k3roles']
    check(t and t.rows == #order, sc .. ': the party roles table has your row and every member: ' .. tostring(t and t.rows))
    -- the plan list and Check
    W.command('/menu plan members'); frames(W, srv, 1)
    W.clicks['##k2plan'] = true; W.frame(); frames(W, srv, 3)
    local listed = 0
    for _, f in ipairs(lastLines(srv, 'alp')) do if W.button('##k2load' .. f[1]) or f[8] == '1' then listed = listed + 1 end end
    check(listed == #lastLines(srv, 'alp') and listed > 0, sc .. ': the plan list has every alp plan (' .. listed .. ')')
    W.popups = {}; W.openCombos = {}
    W.clicks['##k2check'] = true; W.frame(); frames(W, srv, 3)
    local ck = lastLines(srv, 'alck')
    local jumps = 0
    for i, f in ipairs(ck) do if f[2] and f[2] ~= '-' and W.button('##k2checkjump' .. i) then jumps = jumps + 1 end end
    check(#ck == 0 or jumps > 0, sc .. ': Check lines with a jump to their part (' .. jumps .. ' of ' .. #ck .. ')')
    W.popups = {}; W.openCombos = {}
    -- the orders bar: tactic chips and hand orders from alin
    plan.setBarOpen(true); frames(W, srv, 2)
    local hand = nil
    for _, f in ipairs(lastLines(srv, 'alin')) do if f[4] ~= 'tactic' then hand = f end end
    if hand then
        local shown = false
        for _, b in ipairs(W.buttons) do if has(b, 'Mira: Hold, magic x##k2chip') then shown = true end end
        check(shown, sc .. ': the hand order\'s chip: ' .. hand[2])
        W.hover = true; W.frame(); W.hover = false
        local doubled = false
        for _, tip in ipairs(W.tips) do if has(tip, '/p ' .. hand[3] .. ' ' .. hand[3] .. ' ') then doubled = true end end
        check(not doubled, sc .. ': its tooltip names the who once')
    end
    plan.setBarOpen(false)
    -- the Friends tab: 20 a page, counts from frend
    W.command('/menu friends'); frames(W, srv, 3)
    local fr = 0
    for _, l in ipairs(W.offered) do if has(l, '##frFriend') then fr = fr + 1 end end
    check(fr == math.min(20, #lastLines(srv, 'fr')), sc .. ': the friends of page 1 listed (' .. fr .. ')')
    local frend = lastLines(srv, 'frend')
    frend = frend[#frend]
    check(frend and W.button(string.format('Friends %s###frlist1', frend[1])), sc .. ': Friends with the count of frend')
    local bad = judge(srv)
    check(#bad == 0, sc .. ': the reads are all taken: ' .. table.concat(bad, ' | '))
    W.close()
end

-- ======================================================================== every edit the menu sends, taken by the server
section('formed: the edits of Plan > Members, Roles, Defaults, Tactics, Marks, the plan bar, the orders bar')
do
    local W, srv, plan = open('formed')
    W.command('/menu plan members'); frames(W, srv, 8)
    -- Members: a field each, then several merged into one command
    pick(W, srv, '##k3rangeMira', '20 yalms')
    pick(W, srv, '##k3attackMira', 'Off##')
    local r4 = plan.round4()
    if not r4 then pick(W, srv, '##k3posMira', 'For my Trick Attack') end
    pick(W, srv, '##k3gsOriel', 'Tank set')
    pick(W, srv, '##k3gsMira', 'Stock WHM alliance')
    local rows = rowsOf(srv)
    check(rows.Mira[12] == '3' and rows.Mira[13] == (r4 and '5' or '2') and rows.Mira[14] == (r4 and '-' or '2') and rows.Mira[11] == 'a'
          and rows.Oriel[11] == '4', 'the server stored each field: ' .. table.concat(rows.Mira, '|'))
    check(W.combos['##k3rangeMira'] == '20 yalms' and W.combos['##k3posMira'] == (not r4 and 'For my Trick Attack' or nil) and W.combos['##k3gsOriel'] == 'Tank set',
          'the row shows the server\'s answer')
    plan.say('/say !squad plan ui')   -- (the edits below wait behind it: merged)
    W.openCombo, W.pick = '##k3rangeWabu', 'Melee##'; W.frame()
    W.openCombo, W.pick = '##k3attackWabu', 'Off##'; W.frame()
    if not r4 then W.openCombo, W.pick = '##k3posWabu', 'Behind tank'; W.frame() end
    W.openCombo, W.pick = nil, nil
    frames(W, srv, 4)
    local merged = nil
    for _, s in ipairs(srv.said) do if s.cmd:find('^!squad plan member Wabu ') then merged = s.cmd end end
    rows = rowsOf(srv)
    check(merged and select(2, merged:gsub('=', '')) == (r4 and 2 or 3) and rows.Wabu[12] == '1' and rows.Wabu[13] == (r4 and '5' or '2') and rows.Wabu[14] == (r4 and '-' or '4'),
          'three changes in one command of field=value tokens, all three stored: ' .. tostring(merged))
    -- the job pop-up: a squadmate through the plan's setter
    W.clicks['##k3jobKoten'] = true; W.frame(); frames(W, srv, 1)
    pick(W, srv, '##k3jobmainKoten', 'WAR')
    rows = rowsOf(srv)
    check(rows.Koten[7] == 'WAR', 'a squadmate\'s job through the setter: stored WAR')
    W.popups = {}; W.openCombos = {}
    -- a bot player: its own jobs from almj, no Sub job picker without sub jobs
    W.clicks['##k3jobHana'] = true; W.frame(); frames(W, srv, 1)
    W.openCombo = '##k3jobmainHana'; W.frame(); W.openCombo = nil
    local offered = {}
    for _, l in ipairs(W.offered) do local j = l:match('^(%u%u%u)') if j then offered[j] = true end end
    check(offered.RDM and offered.WHM and offered.THF and not offered.PLD, 'the bot\'s pop-up offers only its own jobs (almj)')
    check(W.combos['##k3jobsubHana'] == nil and W.text('No sub job'), 'no Sub job picker: it has not unlocked sub jobs')
    W.popups = {}; W.openCombos = {}
    -- the member menu: Wait and After a Raise
    W.pick = 'Mira##k3selMira'; W.frame(); W.pick = nil; frames(W, srv, 1)
    pick(W, srv, '##k3waitMira', '4 s')
    pick(W, srv, '##k3getupMira', 'wait for my order')
    rows = rowsOf(srv)
    check(rows.Mira[16] == '4' and rows.Mira[17] == 'call', 'Wait and After a Raise stored: ' .. tostring(rows.Mira[16]) .. ' ' .. tostring(rows.Mira[17]))
    W.popups = {}; W.openCombos = {}
    -- Roles: a party role, your own, a turn order
    W.command('/menu plan roles'); frames(W, srv, 4)
    W.clicks['##k3prHOriel'] = true; W.frame(); frames(W, srv, 3)
    W.clicks['##k3prHTestcharone'] = true; W.frame(); frames(W, srv, 3)
    rows = rowsOf(srv)
    check(rows.Oriel[18]:sub(1, 2) == 'TH' or rows.Oriel[18]:find('H', 1, true), 'Oriel healer as well: ' .. tostring(rows.Oriel[18]))
    check(rows.Testcharone[18]:find('H', 1, true) ~= nil, 'your own party roles (role me): ' .. tostring(rows.Testcharone[18]))
    W.clicks['##k3turntanks'] = true; W.frame(); frames(W, srv, 1)
    pick(W, srv, '##k3turnaddtanks', 'Koten')
    local tanks = nil
    for _, f in ipairs(lastLines(srv, 'alr')) do if f[1] == 'tanks' then tanks = f[2] end end
    check(tanks and has(tanks:lower(), 'koten'), 'a turn order: the server lists Koten among the tanks: ' .. tostring(tanks))
    check(plan.K.ally.turnNames(plan, 'tanks')[2] ~= nil, 'the menu shows the server\'s turn order')
    W.popups = {}; W.openCombos = {}
    -- Defaults: change a row's value, add a row, up / down / remove, reset
    W.command('/menu plan defaults'); frames(W, srv, 3)
    -- (1.83b) the place row is a base row: its number follows the player's own rows
    local followN = nil
    for _, f in ipairs(lastLines(srv, 'aldf')) do if f[2] == '1' and f[5] == 'place' then followN = f[1] end end
    pick(W, srv, '##k4def' .. tostring(followN) .. 'val', 'Follow me: close')
    local f1 = nil
    for _, f in ipairs(lastLines(srv, 'aldf')) do if f[2] == '1' and f[5] == 'place' then f1 = f end end
    check(f1 and f1[3] == 'follow close', 'Follow me close stored (base row ' .. tostring(followN) .. '): ' .. tostring(f1 and f1[3]))
    click(W, srv, '##k4defadd')
    click(W, srv, '##k4defreset')
    -- Tactics: pin, about, a row, turn on and off
    W.command('/menu plan tactics'); frames(W, srv, 3)
    W.clicks['##k4tacfallback'] = true; W.frame(); frames(W, srv, 1)
    W.clicks['On the orders bar##k4tacpin'] = true; W.frame(); frames(W, srv, 3)
    local pinned = nil
    for _, f in ipairs(lastLines(srv, 'alt')) do if f[1] == 'fallback' then pinned = f[4] end end
    check(pinned == '1', 'pin stored (alt field 4): ' .. tostring(pinned))
    W.inputs['##k4tacabout'] = 'Back off now'; W.frame(0.2); W.inputs['##k4tacabout'] = nil
    W.command('/menu plan marks'); frames(W, srv, 3)
    local about = nil
    for _, f in ipairs(lastLines(srv, 'alt')) do if f[1] == 'fallback' then about = f[3] end end
    check(about == 'Back off now', 'the about text typed and left is stored: ' .. tostring(about))
    -- Marks: a named mark (1.83b: Position here is on the orders bar only)
    W.inputs['##k4markname'] = 'gate'; W.frame(); W.inputs['##k4markname'] = nil
    click(W, srv, '##k4markhere')
    local marks = lastLines(srv, 'alk')
    check(marks[#marks] and has(table.concat(marks[#marks], ','), 'gate'), 'a named mark: the server lists it: ' .. tostring(marks[#marks] and table.concat(marks[#marks], ',')))
    -- Camp: the row tick
    W.command('/menu plan camp'); frames(W, srv, 3)
    W.clicks['Show the camp row on the orders bar##k4camprow'] = true; W.frame(); frames(W, srv, 3)
    local al = lastLines(srv, 'al')
    check(al[#al][14] == '0' or al[#al][14] == '1', 'the camp row tick stored in al field 14: ' .. tostring(al[#al][14]))
    check(plan.campRowShown() == (al[#al][14] == '1'), 'the menu reads the tick back')
    -- the orders bar: an order, a chip removed, reset all
    plan.setBarOpen(true); frames(W, srv, 2)
    click(W, srv, '##k2row1')
    plan.order('hold magic', 'mira'); frames(W, srv, 2); plan.ask('/say !squad plan ui'); frames(W, srv, 3)
    local chip = nil
    for _, b in ipairs(W.buttons) do local id = b:match('^Mira: Hold, magic x(##k2chip%d+)$') if id then chip = id end end
    check(chip ~= nil, 'the hand order\'s chip on the bar')
    if chip then click(W, srv, chip); frames(W, srv, 2) end
    local still = false
    for _, f in ipairs(lastLines(srv, 'alin')) do if f[2] == 'mira hold magic' then still = true end end
    for _, s in ipairs(srv.said) do if s.cmd:find('inforce off', 1, true) then still = false; for _, l in ipairs(s.lines) do if has(l, 'mira hold magic') then still = true end end end end
    check(not still, 'the chip removed by who and kind: the server no longer lists it')
    plan.setBarOpen(false)
    -- the plan bar: New, Save as, Rename, Share, the list's Load
    W.command('/menu plan members'); frames(W, srv, 2)
    click(W, srv, '##k2new'); W.inputs['##k2namenew'] = 'dynamis'; click(W, srv, '##k2gonew'); W.inputs['##k2namenew'] = nil
    click(W, srv, '##k2saveas'); W.inputs['##k2namesaveas'] = 'dyn2'; click(W, srv, '##k2gosaveas'); W.inputs['##k2namesaveas'] = nil
    click(W, srv, '##k2renamebar'); W.inputs['##k2namerename'] = 'dyn3'; click(W, srv, '##k2gorename'); W.inputs['##k2namerename'] = nil
    frames(W, srv, 3)
    check(plan.data.plan and plan.data.plan.name == 'dyn3', 'New, Save as, Rename: the plan in use is dyn3: ' .. tostring(plan.data.plan and plan.data.plan.name))
    W.popups = {}; W.openCombos = {}
    click(W, srv, '##k2sharebar'); frames(W, srv, 2)
    check(plan.data.code and plan.data.code.text and plan.data.code.text ~= '', 'Share: the server\'s code is shown')
    W.popups = {}; W.openCombos = {}
    click(W, srv, '##k2plan'); click(W, srv, '##k2loadgeneral'); click(W, srv, '##k2loadkeep'); frames(W, srv, 3)
    check(plan.data.plan and plan.data.plan.name == 'general', 'Load "keep who is out": General in use: ' .. tostring(plan.data.plan and plan.data.plan.name))
    W.popups = {}; W.openCombos = {}
    -- the line-up: move, take out, Break up
    W.clicks['##k3outMaximilianusxxx'] = true; W.frame(); W.clicks['##k3outMaximilianusxxx'] = true; W.frame(); frames(W, srv, 3)
    rows = rowsOf(srv)
    check(rows.Maximilianusxxx == nil or plan.data.members.byName.Maximilianusxxx == nil, 'take out: gone from the plan')
    W.pick = 'Paku##k3selPaku'; W.frame(); W.pick = nil; frames(W, srv, 1)
    click(W, srv, '##k3move3Paku')
    rows = rowsOf(srv)
    check(rows.Paku and rows.Paku[1] == '3', 'Move to Party 3: the server has Paku in party 3: ' .. tostring(rows.Paku and rows.Paku[1]))
    W.popups = {}; W.openCombos = {}
    local bad, notRun = judge(srv)
    check(#bad == 0, 'every plans command the menu sent was taken: ' .. table.concat(bad, ' | '))
    local nr = {}
    for cmd, how in pairs(notRun) do nr[#nr + 1] = cmd .. ' (' .. how .. ')' end
    table.sort(nr)
    io.write('not judged here (release words or files not loaded): ', table.concat(nr, '; '), '\n')
    W.close()
end

section('2026-12-18: the plan asked in parts (ui same <n>): the same parts again are one line, the menu shows the same')
do
    local W, srv, plan = open('formed')
    local function ask()
        local from = #srv.said + 1
        plan.ask('/say !squad plan ui'); frames(W, srv, 3)
        for i = from, #srv.said do
            if srv.said[i].cmd:find('^!squad plan ui same %d+$') then return srv.said[i].cmd, srv.said[i].lines end
        end
    end
    local cmd1, first = ask()
    local members1 = 0
    for _ in pairs(plan.data.members and plan.data.members.byName or {}) do members1 = members1 + 1 end
    local shown1 = plan.data.plan and plan.data.plan.name
    check(cmd1 == '!squad plan ui same 0' and first ~= nil and #first > 10, 'the first ask holds nothing (same 0) and gets every part: ' .. tostring(cmd1) .. ', ' .. tostring(first and #first))
    local cmd2, second = ask()
    check(cmd2 ~= nil and cmd2 ~= '!squad plan ui same 0', 'the next ask names the answer the menu holds: ' .. tostring(cmd2))
    check(second ~= nil and #second < #first / 2, string.format('an answer with little changed is short: %d lines, %d before', second and #second or -1, #first))
    local repeated = 0
    for _, l in ipairs(second or {}) do repeated = repeated + (l:find('^squadpanel:alsame|') and 1 or 0) end
    check(repeated >= 1, 'the parts that are the same come as alsame')
    local members2 = 0
    for _ in pairs(plan.data.members and plan.data.members.byName or {}) do members2 = members2 + 1 end
    check(plan.data.plan ~= nil and plan.data.plan.name == shown1 and members2 == members1, 'the menu shows the same plan after the short answer')
    check(plan.uiHeld.n > 0 and plan.uiDue == nil, 'the answer is held, nothing asked again')
    W.close()
end

section('one party: + Add a member calls it, take out sends it home, + Add a second party, Send all home')
do
    local W, srv, plan = open('party')
    W.command('/menu plan members'); frames(W, srv, 8)
    click(W, srv, '##k3add1'); frames(W, srv, 1)
    click(W, srv, '##k3addm1Nuri'); frames(W, srv, 3)
    local rows = rowsOf(srv)
    check(rows.Nuri ~= nil and rows.Nuri[1] == '1', 'Nuri added to party 1: ' .. tostring(rows.Nuri and table.concat(rows.Nuri, '|')))
    W.popups = {}; W.openCombos = {}
    W.clicks['##k3outNuri'] = true; W.frame(); W.clicks['##k3outNuri'] = true; W.frame(); frames(W, srv, 3)
    click(W, srv, '##k3parties3'); frames(W, srv, 3)
    check(plan.data.plan and plan.data.plan.state == 'l', 'a second party: lined up: ' .. tostring(plan.data.plan and plan.data.plan.state))
    W.clicks['##k3parties1'] = true; W.frame(); W.clicks['##k3parties1'] = true; W.frame(); frames(W, srv, 3)
    check(plan.data.plan and plan.data.plan.state == 'o', 'back to one party: ' .. tostring(plan.data.plan and plan.data.plan.state))
    local bad = judge(srv)
    check(#bad == 0, 'every plans command the menu sent was taken: ' .. table.concat(bad, ' | '))
    W.close()
end

section('fix round 2: a member taken out after an edit of its row leaves Members at once (the server pushes the members)')
do
    local W, srv, plan = open('party')
    W.command('/menu plan members'); frames(W, srv, 8)
    click(W, srv, '##k3add1'); frames(W, srv, 1)
    click(W, srv, '##k3addm1Nuri'); frames(W, srv, 3)
    check(plan.data.members.byName.Nuri ~= nil, 'Nuri added')
    frames(W, srv, 14)
    pick(W, srv, '##k3rangeNuri', 'far'); frames(W, srv, 2)
    W.popups = {}; W.openCombos = {}
    W.clicks['##k3outNuri'] = true; W.frame(); W.clicks['##k3outNuri'] = true; W.frame(); frames(W, srv, 1)
    check(plan.data.members.byName.Nuri == nil and not W.button('##k3callNuri'), 'Nuri gone from the menu right after the take out')
    W.close()
end

section('feedback round 1: the owner\'s Defaults example end to end (rest between fights: everyone off, mages on, sleepers off)')
do
    local W, srv, plan = open('party')
    W.command('/menu plan defaults'); frames(W, srv, 6)
    local function rows()
        local own, base, last = {}, {}, {}
        for _, f in ipairs(lastLines(srv, 'aldf')) do last[tonumber(f[1])] = f end
        for n = 1, 30 do local f = last[n]; if f then if f[2] == '1' then base[#base + 1] = f else own[#own + 1] = f end end end
        return own, base
    end
    local function nOf(kind) local _, base = rows() for _, f in ipairs(base) do if f[5] == kind then return f[1] end end end
    -- everyone rest between fights off: the base row
    -- (1.83q) the rest rows are number boxes: the base row, the own rows by their place in the list
    local function rest(n, v)
        local id = n == 'base' and ('b' .. baseAt(srv, 'rest')) or tostring(plan.rows.R.cidAt and plan.rows.R.cidAt('default', n))
        W.typeInt['##k4defrest' .. id .. 'v'], W.enterOn = v, '##k4defrest' .. id .. 'v'; W.frame(); frames(W, srv, 3)
    end
    rest('base', 0)
    -- add mages on (a new row lands at the top)
    click(W, srv, '##k4defadd'); frames(W, srv, 2)
    pick(W, srv, '##k4def1who', 'Mages')
    pick(W, srv, '##k4def1what', 'Rest between fights')
    rest(1, 80)
    -- add sleepers off
    click(W, srv, '##k4defadd'); frames(W, srv, 2)
    pick(W, srv, '##k4def1who', 'Sleepers')
    pick(W, srv, '##k4def1what', 'Rest between fights')
    frames(W, srv, 3)   -- (a new rest row is Off)
    local own, base = rows()
    check(#own == 3 and own[1][3] == 'sleepers rest off' and own[2][3] == 'mages rest 80' and own[3][3] == 'pt1 hold 2hr', 'the list: sleepers as row 1, mages as row 2 (the scenario\'s own row after them): '
          .. tostring(own[1] and own[1][3]) .. ' / ' .. tostring(own[2] and own[2][3]))
    check((#base == 12 and plan.round4() or #base == 8 or (#base == 6 and not plan.rows.R.round3())) and tonumber(base[1][1]) == 4, 'the base rows below, from row 4: ' .. #base)
    local restRow = nil
    for _, f in ipairs(base) do if f[5] == 'rest' then restRow = f[3] end end
    check(restRow == 'rest off', 'everyone: rest off (base row): ' .. tostring(restRow))
    check(W.combos['##k4def1who'] == 'Sleepers' and W.combos['##k4def2who'] == 'Mages', 'the screen shows them in that order')
    -- move mages up
    local n = #srv.said
    W.clicks['##k4def2up'] = true; W.frame()
    W.frame()
    check(W.combos['##k4def1who'] == 'Mages' and W.combos['##k4def2who'] == 'Sleepers', 'move mages up: shown in the frame of the click')
    frames(W, srv, 3)
    own = rows()
    check(own[1][3] == 'mages rest 80' and own[2][3] == 'sleepers rest off', 'the server has mages first now')
    local sent = {}
    for _, x in ipairs(srv.said) do if x.cmd:find('^!squad plan default ') then sent[#sent + 1] = x.cmd:sub(#'!squad plan default ' + 1) end end
    io.write('  sent: ', table.concat(sent, ' ; '), '\n')
    check(sent[#sent] == 'up 2', 'what is sent: up 2')
    local bad = judge(srv)
    check(#bad == 0, 'every command was taken: ' .. table.concat(bad, ' | '))
    W.close()
end

section('round 3: Join fights, Engage distance, Weakness and Wait for Raise against the real server')
do
    local W, srv, plan = open('party')
    local R = plan.rows.R
    W.command('/menu plan defaults'); frames(W, srv, 6)
    if not R.round3() then
        io.write('  (this server is from before round 3: skipped)\n')
    else
        local function value(kind) local _, call, at = baseAt(srv, kind) return call, at end
        local _, joinN = value('join')
        local _, weakN = value('weakness')
        check(W.combos['##k4def' .. joinN .. 'val'] == 'With me, or if attacked' and (W.combos['##k4def' .. weakN .. 'val'] == 'Rest' or W.combos['##k4def' .. weakN .. 'val'] == 'Act normally') and W.text('yalms') and W.text('min.'),
              'With me, or if attacked; a Weakness; 20 yalms; 3 min.: ' .. tostring(W.combos['##k4def' .. joinN .. 'val']) .. ' ' .. tostring(W.combos['##k4def' .. weakN .. 'val']) .. ' ' .. tostring(W.text('yalms') ~= nil) .. tostring(W.text('min.') ~= nil))
        for _, f in ipairs(lastLines(srv, 'aldw')) do check(f[1] ~= 'defend', 'no order Defend the party') end
        pick(W, srv, '##k4def' .. joinN .. 'val', 'With me only')
        check(value('join') == 'join me', 'With me only: join me')
        pick(W, srv, '##k4def' .. joinN .. 'val', 'On my order')
        check(value('join') == 'join order', 'On my order: join order')
        pick(W, srv, '##k4def' .. weakN .. 'val', 'Act normally')
        check(value('weakness') == 'weakness act', 'Act normally: weakness act')
        local function box(kind, v) local id = '##k4defrestb' .. baseAt(srv, kind) .. 'v'; W.typeInt[id], W.enterOn = v, id; W.frame(); frames(W, srv, 3) end
        box('engagedist', 33); check(value('engagedist') == 'engagedist 33', 'typed 33 yalms: ' .. tostring(value('engagedist')))
        box('engagedist', 90); check(value('engagedist') == 'engagedist 60', 'typed 90: 60, the furthest')
        box('raisewait', 7); check(value('raisewait') == 'raisewait 7', 'typed 7 minutes')
        W.clicks['##k4defrestb' .. baseAt(srv, 'raisewait') .. 'up'] = true; W.frame(); frames(W, srv, 4)
        check(value('raisewait') == 'raisewait 10', '+ from 7: 10, the next of the list: ' .. tostring(value('raisewait')))
        -- (2026-12-20, the owner) 0 = Don't wait: - from 1 goes to 0, the server takes it, the box says Don't wait
        box('raisewait', 1); check(value('raisewait') == 'raisewait 1', 'typed 1 minute')
        W.clicks['##k4defrestb' .. baseAt(srv, 'raisewait') .. 'dn'] = true; W.frame(); frames(W, srv, 4)
        check(value('raisewait') == 'raisewait 0' and W.text('Don\'t wait') ~= nil, '- from 1: 0, Don\'t wait: ' .. tostring(value('raisewait')))
        check(R.valueLabel(R.entry('raisewait'), '0') == 'Don\'t wait' and R.valueLabel(R.entry('raisewait'), '1') == '1 minute' and R.valueLabel(R.entry('raisewait'), '5') == '5 minutes',
              'its value in words: Don\'t wait, 1 minute, 5 minutes')
        check(R.kindTip(R.entry('raisewait')):find('0 = Don\'t wait: it goes to its Home Point at once.', 1, true) ~= nil, 'the tooltip says what 0 does')
        box('raisewait', 10); check(value('raisewait') == 'raisewait 10', 'back to 10')
        -- an own row: the Engage distance of a party starts at the usual 20
        click(W, srv, '##k4defadd'); frames(W, srv, 2)
        pick(W, srv, '##k4def1who', 'PT1'); pick(W, srv, '##k4def1what', 'Engage distance'); frames(W, srv, 3)
        local own = lastLines(srv, 'aldf')
        local found = false; for _, f in ipairs(own) do found = found or f[3] == 'pt1 engagedist 20' end
        check(found, 'a row for PT1: 20 yalms')
        -- the Camp part points to the row
        W.command('/menu plan camp'); frames(W, srv, 3); plan.K.X.campFight = 20; plan.K.S.camp = { on = true, puller = 1, pulls = 0, pullAt = 0 }; W.frame()
        check(W.combos['##campfight'] == nil and W.button('##k4campengage') ~= nil, 'Plan > Camp shows the Engage distance, and no second number: ' .. tostring(W.combos['##campfight']) .. ' ' .. tostring(plan.K.X.campFight) .. ' ' .. tostring(plan.K.S.camp and plan.K.S.camp.on) .. ' ' .. tostring(W.text('problem') or W.text('went wrong')))
        W.clicks['##k4campengage'] = true; W.frame(); W.frame()
        check(W.button('##k4defadd') ~= nil, 'its button opens Plan > Defaults')
        -- buttons of the bar saved before: the same order in the words of now
        local O = plan.orders
        O.store().custom = { { id = 90, who = 'pt1', order = 'defend', value = 'off', standing = true, kind = 'defend' }, { id = 91, who = 'all', order = 'join', value = 'first', standing = true, kind = 'join' } }
        O.store().row = { 'attack', 'here', 'c:defend:on', 'c:join:engage', 'u:90', 'u:91' }
        check(table.concat(O.rowKeys(), ',') == 'attack,here,c:join:defend,u:90,u:91', 'the saved row: ' .. table.concat(O.rowKeys(), ','))
        local o1, o2 = O.customOrder(O.store().custom[1]), O.customOrder(O.store().custom[2])
        check(o1 and o1.call == 'join me' and o1.kind == 'join' and o2 and o2.call == 'join defend' and O.customWhy(O.store().custom[1]) == nil, 'own buttons: join me, join defend')
        check(O.chipSays({ who = 'pt1', text = 'pt1 join me' }, o1.call) and O.chipSays({ who = 'all', text = 'join me' }, 'defend off'), 'and they light while that order stands')
        check(O.chipText('pt2 join order') == 'pt2 join on my order' and O.chipText('pt2 stay') == 'pt2 position here' and O.chipText('raisewait 10') == 'wait for Raise 10 min.', 'In force says them in words')
        check(O.chipText('raisewait 0') == 'don\'t wait for a Raise' and O.chipText('pt2 raisewait 0') == 'pt2 don\'t wait for a Raise' and O.chipText('raisewait 30') == 'wait for Raise 30 min.',
              'In force: raisewait 0 in words: ' .. tostring(O.chipText('raisewait 0')))
        -- (2027-01-01) Stack on me, Stack here: the server's list names them, the menu says what they do
        check(R.entry('stackme') ~= nil and R.kindTip(R.entry('stackme')):find('Stack on me: Everybody stands on the very spot', 1, true) == 1 and
              R.kindTip(R.entry('stackhere')):find('Stack here: Puts a mark where you stand', 1, true) == 1 and R.entry('stackmark') == nil and
              O.plain('tanks', 'stack here'):find('Stack here', 1, true) ~= nil and O.chipSays({ who = 'tanks', text = 'tanks stack here' }, 'stack here') and
              O.chipText('pt2 stack on ledge') == 'pt2 stack on ledge' and O.chipText('stack') == 'gather on the tank', 'Stack on me and Stack here in the menu')
        check(R.kindText('attack'):find('beyond the Engage distance', 1, true) and R.kindTip(R.entry('here')):find('Position here: Puts a mark where you stand and sends them there.', 1, true) == 1, 'the tooltips of round 3')
    end
    local bad = judge(srv)
    check(#bad == 0, 'every command was taken: ' .. table.concat(bad, ' | '))
    W.close()
end

section('feedback round 1: a tactic swaps tank to a named member; the tactic button sends !p and the server answers at once')
do
    local W, srv, plan = open('formed')
    W.command('/menu plan tactics'); frames(W, srv, 3)
    W.clicks['##k4tacfallback'] = true; W.frame(); frames(W, srv, 1)
    click(W, srv, '##k4tacfallbackadd'); frames(W, srv, 2)
    pick(W, srv, '##k4tacfallback1what', 'Swap tank')
    W.openCombo = '##k4tacfallback1who'; W.frame(); W.openCombo = nil
    check(listed(W, 'Next tank (turn order)##k4tacfallback1whoall') and not listed(W, 'Everyone##k4tacfallback1whoall'), 'Swap tank: Next tank (turn order), no Everyone')
    pick(W, srv, '##k4tacfallback1who', 'Koten')
    local row = nil
    for _, f in ipairs(lastLines(srv, 'alto')) do if f[1] == 'fallback' and f[3] == '1' then row = f end end
    check(row and row[4]:find('tank', 1, true) and row[5] == 'koten' and row[9] == '0', 'the server keeps a named tank swap, once: ' .. tostring(row and table.concat(row, '|')))
    local bad = judge(srv)
    check(#bad == 0, 'every command was taken: ' .. table.concat(bad, ' | '))
    -- turn the tactic on: the direct command, the server's alts at once
    local before = #srv.said
    local t = plan.data.tactics.byName.fallback
    local wasOn = plan.tacticOn(t)
    W.clicks['##k4tacturnfallback'] = true; W.frame()
    check(plan.tacticOn(t) ~= wasOn, 'the switch flips in the click\'s frame')
    frames(W, srv, 2)
    local cmd, alts = nil, false
    for i = before + 1, #srv.said do
        if srv.said[i].cmd:find('^!p tactic fallback') then cmd = srv.said[i].cmd; for _, l in ipairs(srv.said[i].lines) do if l:find('alts|fallback|', 1, true) then alts = true end end end
    end
    check(cmd ~= nil and alts, 'sent as !p tactic fallback, answered with alts at once: ' .. tostring(cmd))
    check(plan.tacticOn(t) ~= wasOn and plan.refusal('tacticstate', 'fallback') == nil, 'the server\'s state matches the switch')
    W.close()
end

section('feedback round 1: the party header\'s Remove party (lined up) is taken by the server')
do
    local W, srv, plan = open('lined')
    W.command('/menu plan members'); frames(W, srv, 8)
    W.clicks['##k3ptyclear3'] = true; W.frame(); W.clicks['##k3ptyclear3'] = true; W.frame(); frames(W, srv, 4)
    local home, clear = false, false
    for _, x in ipairs(srv.said) do
        if x.cmd == '!squad alliance home pt3' then home = true end
        if x.cmd == '!squad alliance clear pt3' then clear = true end
    end
    local bad = judge(srv)
    check(not home and clear and #bad == 0, 'nobody of pt3 out: only clear pt3, taken: ' .. table.concat(bad, ' | '))
    W.close()
end

section('1.83d: your own buttons are checked by the real server before they are saved')
do
    local W, srv, plan = open('formed')
    W.command('/menu plan orders'); frames(W, srv, 6)
    local O = plan.orders
    pick(W, srv, '##k6order', 'Hold##')
    pick(W, srv, '##k6who', 'PT2')
    pick(W, srv, '##k6value', 'magic')
    click(W, srv, '##k6add'); frames(W, srv, 3)
    local c = O.store().custom[1]
    local ok = nil
    for _, x in ipairs(srv.said) do if x.cmd:find('^!squad plan check call ') then ok = table.concat(x.lines, ' ') end end
    check(c and c.standing == true and c.kind == 'hold', 'PT2 Hold magic: the server says standing, kind hold: ' .. tostring(ok))
    pick(W, srv, '##k6order', 'Swap tank')
    pick(W, srv, '##k6who', 'Koten')
    click(W, srv, '##k6add'); frames(W, srv, 3)
    local c2 = O.store().custom[2]
    check(c2 and c2.standing == false and not O.customOrder(c2).toggle, 'Koten tank swap: happens once, a press')
    W.click('##k6adv', 0); W.frame()
    W.inputs['##k6line'] = 'pt2 readycheck'; W.frame()
    click(W, srv, '##k6add'); frames(W, srv, 3); W.inputs['##k6line'] = nil; W.frame()
    check(#O.store().custom == 2 and plan.orders.form.refused ~= nil, 'the ready check: refused by the server, not saved: '
          .. tostring(plan.orders.form.refused and plan.orders.form.refused.why))
    W.close()
end

section('1.85: every order the bar offers is sent in words the real server takes')
for _, sc in ipairs({ 'party', 'formed' }) do
    local W, srv, plan = open(sc)
    W.command('/menu plan orders'); frames(W, srv, 6)
    local O, R = plan.orders, plan.rows.R
    -- (asked one by one of the server's own check of an order, plans.checkCall, past the menu)
    local bad, count, seen = {}, 0, {}
    local function ask(key, text)
        count, seen[key] = count + 1, true
        local got = table.concat(srv.world.command('/say !squad plan check call ' .. tostring(text):gsub('%s+', '_')), ' ')
        -- (taken, or refused for what the group is now: never as words that are no order)
        if not got:find('squadpanel:alok|call|', 1, true) then bad[#bad + 1] = key .. ' "' .. text .. '": ' .. got:sub(1, 120) end
    end
    local marks = O.marksHere()
    for _, e in ipairs(O.entries()) do
        if e.picker then if marks[1] then ask(e.key, (e.picker.call:gsub('{v}', marks[1]))) end
        elseif not e.custom then ask(e.key, e.words) end
    end
    local real = {}
    for _, b in ipairs(bad) do if not b:find('needs? a formed alliance') and not b:find('no party %d') and not b:find('is empty') then real[#real + 1] = b end end
    check(count > 30 and #real == 0, sc .. ': ' .. count .. ' orders, refused: ' .. table.concat(real, ' | '):sub(1, 1500))
    -- and every order and value of the form of your own buttons, as it would be sent
    bad = {}
    for _, e in ipairs(plan.data.orders.list) do
        local values = R.valuesOf(e)
        for _, v in ipairs(#values > 0 and values or { false }) do
            local o = O.customOrder({ who = R.personOnly(e, v) and 'pt1' or 'all', order = e.id, value = v or nil })
            ask('own ' .. e.id .. ' ' .. tostring(v), o and ((o.who and (o.who .. ' ') or '') .. o.call) or '?')
        end
    end
    real = {}
    for _, b in ipairs(bad) do if not b:find('needs? a formed alliance') and not b:find('no party %d') and not b:find('is empty') then real[#real + 1] = b end end
    check(#real == 0, sc .. ': your own buttons, refused: ' .. table.concat(real, ' | '):sub(1, 1500))
    if R.round3() then
        -- a button of the bar, clicked: what goes out
        O.store().row = { 'c:join:engage', 'c:defend:off', 'c:engagedist:30', 'c:raisewait:5', 'c:weakness:act' }
        plan.setBarOpen(true); frames(W, srv, 2)
        local sent = {}
        for i = 1, 5 do
            local from = #srv.said
            W.clicks['##k2row' .. i] = true; W.frame(); frames(W, srv, 3)
            for j = from + 1, #srv.said do if srv.said[j].cmd:find('^!p ') then sent[#sent + 1] = srv.said[j].cmd end end
        end
        check(table.concat(sent, ' ; ') == '!p join defend ; !p join me ; !p engagedist 30 ; !p raisewait 5 ; !p weakness act', 'sent: ' .. table.concat(sent, ' ; '))
        -- an own button made from Defend the party: its form opens as Join fights, and typed old words light a button
        O.store().custom = { { id = 95, who = 'pt1', order = 'defend', value = 'off', standing = true, kind = 'defend' }, { id = 96, who = 'all', line = 'pt1 defend off', standing = true, kind = 'defend' } }
        local chip = { who = 'pt1', kind = 'join', text = 'pt1 defend off' }
        plan.data.chips = { chip }; plan.version = (plan.version or 0) + 1
        check(O.customChip(O.store().custom[1]) == chip and O.customChip(O.store().custom[2]) == chip, 'typed "pt1 defend off" lights the button saved as it, and the typed one')
        O.store().row = { 'attack', 'u:95' }; O.store().ver = (O.store().ver or 0) + 1; plan.setBarOpen(false); W.command('/menu plan orders'); W.frame()
        local edit = nil
        for _, b in ipairs(W.buttons) do if b:find('^Edit##') and b:find('u:95', 1, true) then edit = b:match('##.*$') end end
        check(edit ~= nil, 'an Edit button for it')
        if edit then W.clicks[edit] = true; W.frame(); W.frame() end
        check(O.form.order == 'join' and O.form.value == 'me' and W.combos['##k6order'] == 'Join fights', 'Edit opens it as Join fights, With me only: ' .. tostring(O.form.order) .. ' ' .. tostring(O.form.value))
    end
    W.close()
end

section('round 4: where they stand in a fight, and Attack, against the real server')
do
    local W, srv, plan = open('formed')
    local R, O = plan.rows.R, plan.orders
    W.command('/menu plan defaults'); frames(W, srv, 6)
    if not R.round4() then
        io.write('  (this server is from before round 4: skipped)\n')
    else
        local function value(kind) local _, call, at = baseAt(srv, kind) return call, at end
        local function combo(kind) local _, at = value(kind) return '##k4def' .. tostring(at) .. 'val' end
        check(W.combos[combo('tankpos')] == 'In front' and W.combos[combo('meleepos')] == 'Behind' and W.combos[combo('rangedpos')] == 'Any',
              'a new plan: in front, Behind, Any: ' .. tostring(W.combos[combo('meleepos')]))
        check(W.text('Where they stand in a fight') and W.text('Following and fighting') and W.text('After a fall') and W.text('Resting'), 'the twelve rows under four small headings')
        pick(W, srv, combo('meleepos'), 'Side'); check(value('meleepos') == 'meleepos side', 'Melee position Side')
        pick(W, srv, combo('rangedpos'), 'Front'); check(value('rangedpos') == 'rangedpos front', 'Ranged position Front')
        local marks = O.marksHere()
        if marks[1] then pick(W, srv, combo('tankpos'), marks[1]); check(value('tankpos') == 'tankpos ' .. marks[1], 'Tank position on a mark: ' .. tostring(value('tankpos'))) end
        local id = '##k4defrestb' .. baseAt(srv, 'spacing')
        W.typeInt[id .. 'v'], W.enterOn = 0, id .. 'v'; W.frame(); frames(W, srv, 3)
        check(value('spacing') == 'spacing 0' and W.text('close together') ~= nil, 'Ranged spacing 0: close together: ' .. tostring(value('spacing')))
        W.clicks[id .. 'up'] = true; W.frame(); frames(W, srv, 4)
        check(value('spacing') == 'spacing 2', '+ from 0: 2: ' .. tostring(value('spacing')))
        local offered = {}
        for _, e in ipairs(plan.data.orders.list) do offered[e.id] = e end
        W.openCombo = combo('meleepos'); W.frame(); W.openCombo = nil
        local function offers(label) for _, l in ipairs(W.offered) do if l:sub(1, #label) == label then return true end end return false end
        check(offers('Behind##') and not offers('With me') and not offers('Trick Attack partner'), 'the row for everyone offers no place beside somebody')
        click(W, srv, '##k4defadd'); frames(W, srv, 2)
        pick(W, srv, '##k4def1who', 'Koten'); pick(W, srv, '##k4def1what', 'Melee position'); pick(W, srv, '##k4def1val', 'With me'); frames(W, srv, 2)
        local f1 = nil; for _, f in ipairs(lastLines(srv, 'aldf')) do if f[1] == '1' then f1 = f[3] end end
        check(f1 == 'koten meleepos withyou', 'Koten: Melee position With me: ' .. tostring(f1))
        check(offered.side == nil and offered.front == nil and offered.spread == nil and offered.stack.label == 'Gather on the tank', 'the catalogue of round 4')
        check(R.whoLabel('koten_mira') == 'Koten, Mira' and R.valueLabel(R.entry('position'), 'ta') == 'Trick Attack partner' and R.valueLabel(R.entry('meleepos'), 'withyou') == 'With me', 'names and places in words')
        check(R.jobDefault('attack', 'RNG') == 'By job (Ranged)' and R.valueLabel(R.entry('autoattack'), 'auto', 'BRD') == 'By job (Off)' and R.valueLabel(R.entry('autoattack'), 'auto') == 'By job', 'Attack By job says what it means')
        -- Members: no Position column, the window needs less
        W.cellOver = {}; W.command('/menu plan members'); frames(W, srv, 4)
        local t = W.tables['##k3members']
        local names = {}; for i, c in ipairs(t.cols) do names[i] = c.label end
        check(table.concat(names, ',') == 'Member,Job,Gambit,Range,Attack,', 'the columns: ' .. table.concat(names, ','))
        check(W.button('Dismiss party##k3ptyhome1') ~= nil and #W.cellOver == 0, 'Dismiss party stands in its cell')
        pick(W, srv, '##k3attackMira', 'Ranged##'); frames(W, srv, 6)
        check(rowsOf(srv).Mira[13] == '4' and W.combos['##k3attackMira'] == 'Ranged', 'Ranged on a White Mage is taken (Check says what is missing)')
        -- buttons of the bar saved before: side, front, spread, stack, stand back
        O.store().row = { 'c:side', 'c:front', 'c:spread', 'c:stack', 'c:standback:15' }
        check(table.concat(O.rowKeys(), ',') == 'c:position:side,c:position:front,c:spacing:6,c:stack,c:standback:15', 'the saved row: ' .. table.concat(O.rowKeys(), ','))
        plan.setBarOpen(true); frames(W, srv, 2)
        local sent = {}
        for i = 1, 5 do
            local from = #srv.said
            W.clicks['##k2row' .. i] = true; W.frame(); frames(W, srv, 3)
            for j = from + 1, #srv.said do if srv.said[j].cmd:find('^!p ') then sent[#sent + 1] = srv.said[j].cmd end end
        end
        check(table.concat(sent, ' ; ') == '!p position side ; !p position front ; !p spacing 6 ; !p stack ; !p stand back 15', 'they send: ' .. table.concat(sent, ' ; '))
        -- (1.87) "off" of an order of before ends it, Attack "on" is the game's to read: both go out as they were
        local function callOf(order, value, who) local o = O.customOrder({ who = who or 'all', order = order, value = value }) return o and o.call end
        check(callOf('side', 'off') == 'side off' and callOf('front', 'off') == 'front off' and callOf('spread', 'off') == 'spread off' and callOf('autoattack', 'on') == 'autoattack on'
              and callOf('autoattack', 'off') == 'autoattack off', 'old own buttons: side off, front off, spread off, autoattack on')
        for _, c in ipairs({ 'pt1 side off', 'pt1 front off', 'pt1 spread off', 'pt1 autoattack on', 'slot12 meleepos side' }) do
            local got = table.concat(srv.world.command('/say !squad plan check call ' .. c:gsub(' ', '_')), ' ')
            check(got:find('squadpanel:alok|call|', 1, true) ~= nil, 'the server takes "' .. c .. '": ' .. got:sub(1, 120))
        end
        O.store().row = { 'c:autoattack:on' }; O.store().ver = (O.store().ver or 0) + 1; plan.version = (plan.version or 0) + 1; W.frame()
        local from = #srv.said
        W.clicks['##k2row1'] = true; W.frame(); frames(W, srv, 3)
        local on = false; for j = from + 1, #srv.said do on = on or srv.said[j].cmd == '!p autoattack on' end
        check(on, 'Attack: on on the bar sends autoattack on')
        -- no command words: own buttons without a name, and In force
        check(O.customLabel({ who = 'pt1', order = 'meleepos', value = 'withyou' }) == 'Party 1: Melee position, With me' and O.customLabel({ who = 'all', order = 'spacing', value = '0' }) == 'Ranged spacing, close together'
              and O.customLabel({ who = 'pt1', order = 'side', value = 'on' }) == 'Party 1: Position, Side' and O.customLabel({ who = 'all', order = 'here' }) == 'Position here', 'own buttons in words: ' .. O.customLabel({ who = 'pt1', order = 'meleepos', value = 'withyou' }))
        check(O.chipLabel({ who = 'pt2', kind = 'hold', text = 'pt2 hold melee; pt2 hold magic' }) == 'Party 2: Hold, melee; Hold, magic' and O.chipLabel({ who = 'mira', kind = 'autoattack', text = 'mira autoattack ranged' }) == 'Mira: Attack, Ranged'
              and O.chipLabel({ who = 'all', kind = 'attack', text = 'attack Ouryu' }) == 'Attack Ouryu', 'In force in words')
        check(R.whoLabel('slot12') == 'Party 1, place 2' and R.valueTip(R.entry('meleepos'), 'withyou'):find('Next to you', 1, true) and R.jobNote('pos', 'any', 'THF') == '', 'a place nobody has; what With me means; nothing more for a Thief on Any')
        -- own buttons saved before light while the order stands, however it was typed
        local own = { { id = 81, who = 'pt1', order = 'side', value = 'on', standing = true, kind = 'side' }, { id = 82, who = 'pt1', order = 'spread', value = 'on', standing = true, kind = 'spread' },
                      { id = 83, who = 'all', line = 'pt1 spread 8', standing = true, kind = 'spread' }, { id = 84, who = 'pt1', order = 'stack', value = 'on', standing = true, kind = 'spread' } }
        O.store().custom = own
        for _, one in ipairs({ { 1, 'side' }, { 1, 'position side' }, { 2, 'spread' }, { 2, 'spacing 6' }, { 3, 'spread 8' }, { 3, 'spacing 8' }, { 4, 'stack' } }) do
            srv.world.command('/p reset all'); srv.world.command('/p pt1 ' .. one[2])
            plan.say('/say !squad plan ui'); frames(W, srv, 4)
            check(O.customChip(own[one[1]]) ~= nil, 'typed "pt1 ' .. one[2] .. '" lights the own button ' .. one[1] .. ': ' .. tostring(plan.data.chips[1] and (plan.data.chips[1].text .. ' / ' .. tostring(plan.data.chips[1].kind))))
        end
        check(O.chipLabel({ who = 'pt1', kind = 'spacing', text = 'pt1 spread 8' }) == 'Party 1: Ranged spacing, 8 yalms', 'typed in the old words: the same words')
    end
    W.close()
end

section('1.88: holds in force, shown and ended one by one; an own button for a member before Plan > Members was ever opened')
do
    local W, srv, plan = open('formed')
    local O = plan.orders
    plan.setBarOpen(true); frames(W, srv, 6)
    local own = { { id = 81, who = 'wabu', order = 'hold', value = 'melee', standing = true, kind = 'hold' }, { id = 83, who = 'mira', order = 'hold', value = 'off', standing = true, kind = 'hold' } }
    O.store().custom = own; O.store().row = { 'u:81', 'u:83' }; O.store().ver = (O.store().ver or 0) + 1
    local function ask() plan.say('/say !squad plan ui'); frames(W, srv, 5) end
    local function chips() local out = {} for _, b in ipairs(W.buttons) do local l = b:match('^(.*) x##k2chip%d+$') if l then out[#out + 1] = l end end table.sort(out) return table.concat(out, ' + ') end
    local function x(label) for _, b in ipairs(W.buttons) do local id = b:sub(1, #label) == label and b:match('(##k2chip%d+)$') if id then W.clicks[id] = true; W.frame(); frames(W, srv, 4); ask(); return true end end return false end
    check(#plan.data.members.list == 0 and O.customWhy(own[2]) == nil, 'the members are not read yet: the button for Mira is not greyed: ' .. tostring(O.customWhy(own[2])))
    for _, line in ipairs({ '/p reset all', '/p mages hold' }) do srv.world.command(line) end ask()
    W.clicks['##k2row2'] = true; W.frame(); frames(W, srv, 5); ask()
    if chips() == 'Mages: Hold, all damage + Mira: Hold, off' then   -- (a server before b083823597 lists them otherwise)
        check(O.customChip(own[2]) ~= nil, 'Mira: Hold, off stands beside Mages: Hold, and its button is lit')
        W.clicks['##k2row2'] = true; W.frame(); frames(W, srv, 5); ask()
        check(chips() == 'Mages: Hold, all damage' and O.customChip(own[2]) == nil, 'a second click ends it, the hold of the mages stays: ' .. chips())
        for _, line in ipairs({ '/p reset all', '/p wabu hold melee', '/p hold magic' }) do srv.world.command(line) end ask()
        check(chips() == 'Hold, magic + Wabu: Hold, melee' and O.customChip(own[1]) ~= nil, 'both holds are listed, Wabu\'s button is lit: ' .. chips())
        check(x('Hold, magic') and chips() == 'Wabu: Hold, melee' and O.customChip(own[1]) ~= nil, 'the x ends only its own: ' .. chips())
    else
        check(O.customChip(own[2]) ~= nil or not plan.round4(), 'an older server: ' .. chips())
    end
    W.close()
end

section('the Friends tab against the real friends panel')
do
    local W, srv, plan = open('formed')
    W.command('/menu friends'); frames(W, srv, 4)
    W.pick = 'Friend05'; W.frame(); W.pick = nil; W.frame()
    click(W, srv, '##frinvite')
    click(W, srv, '##frmore'); frames(W, srv, 3)
    local fr = 0
    for _, l in ipairs(W.offered) do if has(l, '##frFriend') then fr = fr + 1 end end
    check(fr == #plan.data.friends.list and plan.data.friends.page == 2, 'page 2 read: ' .. fr .. ' friends')
    check(plan.data.friends.set ~= nil, 'frset read with page 1')
    -- (formed, every party full: the server refuses an Invite and says to add it to party 2 or 3: a refusal the menu shows)
    check(plan.refusal('fr', 'Friend05') ~= nil or W.text('Invite refused'), 'the refused Invite shows its reason')
    local bad = judge(srv, { '!bots invite Friend0[45]' })
    check(#bad == 0, 'every Friends command was taken: ' .. table.concat(bad, ' | '))
    W.close()
end

io.write(string.format('\npassed %d, failed %d\n', passed, failed))
if failed > 0 then os.exit(1) end
