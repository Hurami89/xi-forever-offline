-- Plan > Defaults, Tactics, Marks and Camp (servermenu 1.82e, squadplan_rows.lua and squadplan_parts.lua; PROTOCOL-plans1.md
-- 4.3, 4.5, 5.3-5.5, D11): the rows editor (the orders from the catalogue line, greying by the conflict rule, the always-rows,
-- up / down / remove / add, reset), a tactic (its orders, on / off, On the orders bar, what it is for sent after a pause, delete,
-- new, the chat words), the marks of the area, the camp row tick and the release's pulling settings, and nothing of it
-- without plans1. SIMULATION: the real servermenu.lua and squadplan*.lua with the stand-ins of test_squad_menu_ui.lua and
-- the stand-in server plan_standin.lua. Not a gameplay test.
--   luajit test_squad_plan_parts.lua        (from this folder)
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
local function said(W, needle, from) local n = 0 for i = (from or 1), #W.sent do if has(W.sent[i], needle) then n = n + 1 end end return n end
local function lastSaid(W) return W.sent[#W.sent] end
local function tipHas(W, needle) for _, t in ipairs(W.tips) do if has(t, needle) then return true end end return false end
local function offered(W, prefix) for _, l in ipairs(W.offered) do if l:sub(1, #prefix) == prefix then return true end end return false end

-- (2026-12-16; 1.83b feedback round 1) the server's catalogue (the stand-in's: alliance_calls.lua C.ORDER_LIST with the who
-- field) and Defaults rows in read order: the player's own rows first, then the seven base rows (PROTOCOL-plans1.md, "Feedback
-- round 1, server")
local FINAL_ORDERS = {}
for _, l in ipairs(SI.answer('formed', '!squad plan ui orders')) do
    if l:find('^squadpanel:aldw|') then FINAL_ORDERS[#FINAL_ORDERS + 1] = l:sub(#'squadpanel:' + 1) end
end
local BASE_ROWS = { 'follow|all|place|follow|normal', 'join engage|all|join|join|engage', 'defend on|all|defend|defend|on',
                    'getup safe|all|getup|getup|safe', 'rest 100|all|rest|rest|100',
                    'restfight off|all|restfight|restfight|off' }
-- the aldf lines for own rows (each 'call|who|kind|id|value') and the base rows after them
local function defaultsOf(own)
    local out = {}
    for i, r in ipairs(own) do out[#out + 1] = string.format('aldf|%d|0|%s', i, r) end
    for i, r in ipairs(BASE_ROWS) do out[#out + 1] = string.format('aldf|%d|1|%s', #own + i, r) end
    return out
end
local OWN_ROWS = { 'pt2 to ledge|pt2|place|tomark|ledge', 'hold 2hr|all|hold2hr|hold2hr|on' }
local FINAL_DEFAULTS = defaultsOf(OWN_ROWS)
-- the stand-in's plan answer with the final Defaults rows, then srv.uiMore(out) when a section adds to it
local function finalUi(srv)
    local out = {}
    for _, l in ipairs(SI.answer('formed', '!squad plan ui')) do
        if l:find('^squadpanel:alt|') and not srv.aldfDone then
            srv.aldfDone = true
            for _, d in ipairs(srv.defaults or FINAL_DEFAULTS) do out[#out + 1] = 'squadpanel:' .. d end
        end
        if not l:find('^squadpanel:aldf|') then out[#out + 1] = l end
    end
    srv.aldfDone = nil
    if srv.uiMore then out = srv.uiMore(out) end
    return out
end

local function open(scenario, opts)
    local W = LIB.world({ cfg = opts and opts.cfg })
    -- (a tick: ImGui's check box, as Ashita has it; W.ticks[label] = its state when drawn)
    W.ticks = {}
    package.loaded['imgui'].Checkbox = function(label, t)
        if W.clicks[label] then W.clicks[label] = nil; t[1] = not t[1]; W.ticks[label] = t[1]; return true end
        W.ticks[label] = t[1]; return false
    end
    W.command('/menu squad'); W.frame()
    local srv = SI.attach(W, scenario or 'formed', opts)
    srv.handle('^!squad plan ui orders$', function()
        local l = {}
        for _, o in ipairs(FINAL_ORDERS) do l[#l + 1] = 'squadpanel:' .. o end
        l[#l + 1] = 'squadpanel:alok|orders|' .. #FINAL_ORDERS
        return l
    end)
    if (scenario or 'formed') == 'formed' then srv.handle('^!squad plan ui$', function() return finalUi(srv) end) end
    W.frame()
    return W, srv, package.loaded['squadplan']
end

-- a combo: open it, pick the item whose label starts with label, one frame and the stand-in's answer
local function pick(W, srv, id, label)
    W.openCombo, W.pick = id, label
    W.frame(); W.openCombo, W.pick = nil, nil
    srv.frames(2, 2.5)
end

-- the stand-in's Defaults rows, as a Defaults edit answers them (P 7: all aldf, then alok)
local function defaultsAnswer(extra)
    return function()
        local out = {}
        for _, d in ipairs(FINAL_DEFAULTS) do out[#out + 1] = 'squadpanel:' .. d end
        for _, l in ipairs(extra or {}) do out[#out + 1] = 'squadpanel:' .. l end
        out[#out + 1] = 'squadpanel:alok|default|' .. #out
        return out
    end
end

section('without plans1: nothing of the parts is drawn or sent')
for _, caps in ipairs({ 'gearsave1', 'alliance1,alliance2,alliance3,alliance4,alliance5,alliance6,alliance7' }) do
    local W, srv, plan = open('formed', { caps = caps })
    for _, part in ipairs({ 'defaults', 'tactics', 'marks', 'camp' }) do W.command('/menu plan ' .. part); srv.frames(2) end
    local mine = 0
    for _, b in ipairs(W.buttons) do if has(b, '##k4') then mine = mine + 1 end end
    check(mine == 0 and not W.text('When it is turned on'), caps .. ': no control of the parts drawn')
    check(said(W, 'plan default') == 0 and said(W, 'plan tactic') == 0 and said(W, 'camprow') == 0 and said(W, '!squad mark') == 0,
          caps .. ': nothing of the parts sent')
    check(plan.campRowShown ~= nil and plan.campRowShown() == false, caps .. ': no camp row wanted')
    W.close()
end

section('Defaults (1.83b, F5): the rule, own rows numbered from 1, the base rows for everyone read last, the chat line, the help')
do
    local W, srv, plan = open('formed')
    check(#plan.loadErrors == 0, 'the parts load: ' .. table.concat(plan.loadErrors, '; '))
    W.command('/menu plan defaults'); srv.frames(6)
    check(W.text('Read from the top: for each member the first row that fits it decides. The rows for everyone come last.') ~= nil,
          'one line above the list states the rule')
    for n = 1, 2 do
        check(W.combos['##k4def' .. n .. 'who'] and W.combos['##k4def' .. n .. 'what'] and W.button('Remove##k4def' .. n .. 'rm')
              and W.button('##k4def' .. n .. 'up') and W.button('##k4def' .. n .. 'dn'), 'own row ' .. n .. ': who, what, value, arrows, Remove')
    end
    check(W.combos['##k4def1who'] == 'PT2' and W.combos['##k4def1what'] == 'Go to mark' and W.combos['##k4def1val'] == 'ledge', 'row 1 PT2 / Go to mark / ledge')
    check(W.text('For everyone (read last)') ~= nil, 'the base rows under their title')
    for n = 3, 8 do   -- (F17: six base rows)
        check(W.combos['##k4def' .. n .. 'who'] == nil and W.combos['##k4def' .. n .. 'what'] == nil and not W.button('##k4def' .. n .. 'rm')
              and not W.button('##k4def' .. n .. 'up'), 'base row ' .. n .. ': who and kind fixed, no arrows, no Remove')
    end
    check(W.combos['##k4def3val'] == 'Follow me: normal distance' and W.combos['##k4def4val'] == 'when I engage' and W.ints['##k4defrestb6v'] == 0,
          'base rows: only the value to choose (Follow me: normal distance, when I engage; Rest in fights Off as a number box)')
    -- (1.83r) the texts of the plain-meaning audit
    local R = plan.rows.R
    check(R.WHO_TIP:find('Mages: White', 1, true) and R.WHO_TIP:find('Sleepers: everyone whose Gambits rules', 1, true) and R.WHO_TIP:find('Melee: by job', 1, true), 'Who says what each group means')
    check(R.KIND_TIPS.position:find('wins over its own Position', 1, true) and R.KIND_TIPS.getup:find('own After a Raise', 1, true) and R.MEMBER_TIPS.attack.on:find('too far away to swing', 1, true)
          and R.RANGE_NOTE:find('stands still and casts', 1, true) and R.MARK_TIP:find('60 yalms', 1, true), 'what wins over what, and what really happens')
check(R.kindText('stop') == 'They stop and take no monster by themselves, until you order an attack or put your weapon away and engage again.'
          and plan.orders.tipOf({ key = 'stop' }) == R.kindText('stop') and plan.orders.tipOf({ key = 'attack' }) == R.kindText('attack'), 'one text for Stop and for Attack my target, bar and rows')
    check(R.valueTip(R.entry('range'), 'far', 'WHM'):find('out of its Cure range', 1, true) and not R.valueTip(R.entry('range'), 'far', 'BLM'):find('Cure', 1, true)
          and R.valueTip(R.entry('position'), 'behind', 'THF'):find('Sneak or Trick', 1, true), 'what a White Mage and a Thief add')
    check(R.kindText('attack'):find('Lifts their holds for it, not Hold two-hours', 1, true) and #R.kindText('attack') <= 165 and R.KIND_TIPS.hold:find('An attack order lifts it for that monster', 1, true)
          and R.KIND_TIPS.kill:find('lifts no hold', 1, true), '(1.83t) an attack lifts holds, a primary target does not; Attack my target stays short: ' .. #R.kindText('attack'))
    -- (1.85) full: + Add an order is greyed and says why (16 rows on this server of before round 3)
    do
        local D = plan.data.defaults
        local keep, list = D.list, {}
        for i = 1, 16 do list[i] = D.list[i] or { n = i, call = 'mira hold', who = 'mira', kind = 'hold', id = 'hold', value = 'all', base = i > 10 } end
        for i, r in ipairs(list) do r.n = i end
        D.list = list
        W.hover = true; W.frame(); W.hover = false
        local why = false; for _, t in ipairs(W.tips) do why = why or t:find('16 rows at most', 1, true) ~= nil end
        check(why, 'the Defaults are full: the button says so')
        D.list = keep; for i, r in ipairs(keep) do r.n = i end; W.frame()
    end
    -- a row that does nothing (aldf's last field): grey, why, Remove
    local D = plan.data.defaults
    local row1 = D.byN[1]; row1.dead = true
    W.hover = true; W.frame(); W.hover = false
    local why = false; for _, t in ipairs(W.tips) do why = why or t:find('Bringing the enemy is done once, for one fight', 1, true) ~= nil end
    check(not W.combos['##k4def1what'] and W.text('does nothing') and W.button('Remove##k4def1rm') and W.combos['##k4def2what'] and why, 'a row that does nothing is grey, says why and can be removed')
    row1.dead = false; W.frame()
    check(W.combos['##k4def1what'] == 'Go to mark', 'and is a row again without it')
    check(W.text('Rest in fights') and W.text('Where they are') and W.text('Join fights'), 'the kinds as fixed text')
    check(W.text('/p pt2 to ledge') and W.text('/p hold 2hr') and W.text('/p join engage') and W.text('/p restfight off') and not W.text('sleep adds'),
          'the chat line beside each row')
    check(W.text('A change takes effect at once') and W.text('A command you give stays until you cancel it under In force')
          and W.text('/p reset all goes back to these rows'), '(1.83h) the help in a player\'s words: at once, In force, /p reset all')
    check(W.button('Back to a new plan\'s defaults##k4defreset') ~= nil, 'Back to a new plan\'s defaults')
    -- the place row offers every value of its kind
    W.openCombo = '##k4def3val'; W.frame()
    check(offered(W, 'Follow me: far') and offered(W, 'Position here') and offered(W, 'Back to marks') and offered(W, 'Go to mark: ledge')
          and not offered(W, 'Join fights'), 'the place row offers Follow me, Position here, Back to marks, Go to mark')
    W.openCombo = '##k4def2what'; W.frame()
    check(offered(W, 'Hold##') and offered(W, 'Stand back') and not offered(W, 'Two-hour now') and not offered(W, 'Attack my target')
          and not offered(W, 'Position##') and not offered(W, 'Range') and offered(W, 'Rest in fights'),
          'an own row offers the catalogue without happens-once orders and without Position, Range, Attack (not Defaults rows)')
    W.openCombo = nil
    -- every kind and every value has a tooltip, on the selected value and on each choice of the open list
    W.hover = true; W.openCombo = '##k4def4val'; W.frame(); W.hover = false; W.openCombo = nil
    check(tipHas(W, 'They attack your target as soon as you are engaged') and tipHas(W, 'They leave the monster you fight to you'),
          '"join fights: order" says what it means')
    local R = plan.rows.R
    local missing = {}
    for _, e in ipairs(plan.data.orders.list) do
        if R.kindTip(e) == nil or R.kindTip(e) == '' then missing[#missing + 1] = e.id end
        for _, v in ipairs(R.valuesOf(e)) do
            local t = R.valueTip(e, v, 'WHM')
            if t == nil or t == '' then missing[#missing + 1] = e.id .. ' ' .. v end
        end
    end
    check(#missing == 0 and #plan.data.orders.list >= 29, 'every kind and every value of the catalogue has a tooltip: ' .. table.concat(missing, ', '))
    check(has(R.valueTip(R.entry('hold'), 'magic'), 'Cures, buffs, songs'), '"hold magic" says what it stops and what goes on')
    -- (1.95, 2026-12-31) Run from area spells: Auto and a distance, said in words (the entry comes from the server's list)
    do
        local e = { id = 'dodgespells', label = 'Run from area spells', call = 'dodgespells {v}', values = 'auto,15,20,25,30,off' }
        check(R.valueLabel(e, 'auto') == 'Auto' and R.valueLabel(e, '25') == '25 yalms' and R.valueLabel(e, 'off') == 'off', 'Run from area spells: Auto, 25 yalms, off')
        check(has(R.valueTip(e, 'auto'), 'Meteor: 31 yalms') and has(R.valueTip(e, '25'), 'Meteor is not interrupted') and has(R.valueTip(e, '30'), '30 yalms') and
            not has(R.valueTip(e, '30'), 'not interrupted') and has(R.valueTip(e, 'off'), 'stand where they are'), 'its tips: what Auto means, and that 25 or less does not stop Meteor')
    end
    W.close()
end

section('Defaults: a base row with one possible value draws no dropdown')
do
    local W, srv, plan = open('formed')
    local one = {}
    for _, o in ipairs(FINAL_ORDERS) do
        if o:find('^aldw|getup|') then o = 'aldw|getup|After a Raise|getup|0|getup {v}|now|1|-|1|all' end
        one[#one + 1] = 'squadpanel:' .. o
    end
    one[#one + 1] = 'squadpanel:alok|orders|' .. (#one)
    srv.handlers = {}
    srv.handle('^!squad plan ui orders$', function() return one end)
    srv.handle('^!squad plan ui$', function() srv.defaults = (function() local d = defaultsOf({}); d[4] = 'aldf|4|1|getup now|all|getup|getup|now'; return d end)(); local o = finalUi(srv); srv.defaults = nil; return o end)
    srv.frames(2)
    W.command('/menu plan defaults'); srv.frames(6)
    check(W.combos['##k4def4val'] == nil and W.text('get up at once') ~= nil and W.combos['##k4def3val'] ~= nil,
          'After a Raise with the one value now: fixed text, no dropdown; the others keep theirs')
    W.close()
end

section('Defaults: greyed by the conflict rule (one row per who and kind; a narrower who is no conflict)')
do
    local W, srv, plan = open('formed')
    srv.defaults = defaultsOf({ 'pt2 to ledge|pt2|place|tomark|ledge', 'hold 2hr|all|hold2hr|hold2hr|on', 'pt1 hold 2hr|pt1|hold2hr|hold2hr|on',
                                'koten and mira hold magic|koten_and_mira|hold|hold|magic' })
    W.command('/menu plan defaults'); srv.frames(6)
    check(W.combos['##k4def3who'] == 'PT1', 'a third row: PT1 hold 2hr')
    check(W.combos['##k4def4who'] == 'Koten, Mira' and W.text('/p koten and mira hold magic') ~= nil,
          'a who of several words (koten_and_mira) reads as names')
    -- row 2 (Everyone, Hold two-hours): Follow me is set for everyone by the base row 5: greyed, with the reason
    local before = #W.sent
    W.hover = true; W.openCombo = '##k4def2what'; W.frame()
    check(tipHas(W, 'Row 5 sets Follow me for Everyone already'), 'the reason of a greyed order is its tooltip')
    W.hover = false
    pick(W, srv, '##k4def2what', 'Follow me')
    check(said(W, 'plan default', before + 1) == 0, 'a greyed order cannot be picked (nothing sent)')
    W.openCombo = '##k4def3what'; W.hover = true; W.frame()
    check(not tipHas(W, 'Row 2 sets'), 'PT1 Hold two-hours beside Everyone Hold two-hours: no conflict')
    W.hover = false; W.openCombo = nil
    pick(W, srv, '##k4def2who', 'PT1')
    check(said(W, 'plan default', before + 1) == 0, 'a greyed who cannot be picked')
    pick(W, srv, '##k4def2who', 'PT2')
    check(said(W, '/say !squad plan default set 2 pt2 hold_2hr', before + 1) == 1, 'a free who: set 2 pt2 hold_2hr, sent once (1.83e: a plan ask may follow it) (' .. tostring(lastSaid(W)) .. ')')
    -- (the server's review: a row may name a squadmate at home) the members answer's addable squadmates are offered
    W.openCombo = '##k4def1who'; W.frame(); W.openCombo = nil
    check(offered(W, 'Nuri##') and offered(W, 'Bel##') and offered(W, 'Mira##'), 'who: the members, and the squadmates at home (alav)')
    W.close()
end

section('Defaults: the edits, shown at once, and their commands')
do
    local W, srv, plan = open('formed')
    srv.handle('^!squad plan default ', defaultsAnswer())
    W.command('/menu plan defaults'); srv.frames(6)
    W.openCombo, W.pick = '##k4def3val', 'Follow me: far'; W.frame(); W.openCombo, W.pick = nil, nil; W.frame()
    check(W.combos['##k4def3val'] == 'Follow me: far', 'the value shows at once')
    check(W.text('sending') ~= nil, 'marked sending')
    srv.frames(3)
    check(said(W, '!squad plan default set 3 follow_far') == 1, 'a base row\'s value: set 3 follow_far')
    check(W.text('sending') == nil, 'alok ends sending')
    pick(W, srv, '##k4def4val', 'only on my order')
    check(said(W, 'default set 4 join_order') == 1, 'Join fights only on my order: set 4 join_order')
    pick(W, srv, '##k4def6val', 'get up at once')
    check(said(W, 'default set 6 getup_now') == 1, 'After a Raise at once: set 6 getup_now')
    -- (1.83q) the two rest rows have one control: Off, or below n %, typed or stepped
    check(W.ints['##k4defrestb5v'] == 100 and W.ints['##k4defrestb6v'] == 0 and W.text('Off') and not W.combos['##k4def7val'] and not W.combos['##k4def8val'],
          'Rest between fights below 100 %, Rest in fights Off, as number boxes')
    -- (this stand-in answers a set with its own rows, 100 and Off, again: every check starts from them)
    W.typeInt['##k4defrestb6v'], W.enterOn = 40, '##k4defrestb6v'; W.frame(); W.frame()
    check(W.ints['##k4defrestb6v'] == 40 and W.text('% MP'), 'typed 40: shown at once, % MP after it')
    srv.frames(4)
    check(said(W, 'default set 8 restfight_40') == 1, 'Rest in fights below 40 %: set 8 restfight_40')
    W.typeInt['##k4defrestb5v'], W.enterOn = 85, '##k4defrestb5v'; W.frame(); srv.frames(4)
    check(said(W, 'default set 7 rest_85') == 1, 'Rest between fights below 85 % (any number): set 7 rest_85')
    W.typeInt['##k4defrestb5v'], W.enterOn = 4, '##k4defrestb5v'; W.frame(); srv.frames(4)
    check(said(W, 'default set 7 rest_10') == 1, 'typed 4: 10, the lowest')
    W.typeInt['##k4defrestb5v'], W.enterOn = 0, '##k4defrestb5v'; W.frame(); srv.frames(4)
    check(said(W, 'default set 7 rest_off') == 1, '0 is Off: set 7 rest_off')
    for _ = 1, 3 do W.click('##k4defrestb6up', 0) end
    check(W.ints['##k4defrestb6v'] == 20 or W.ints['##k4defrestb6v'] == 15, 'steps: Off, 10, 15, 20')
    srv.frames(6)
    check(said(W, 'default set 8 restfight_20') == 1 and said(W, 'default set 8 restfight_10') == 0 and said(W, 'default set 8 restfight_15') == 0,
          'three quick clicks on + are one command: restfight_20')
    W.hover = true; W.frame(); W.hover = false
    local tip5, tip6 = false, false
    for _, t in ipairs(W.tips) do
        if t:find('stay down until both are full', 1, true) then tip5 = true end
        if t:find('sit until they have 20 % more', 1, true) then tip6 = true end
    end
    check(tip5 and tip6, 'each says what it does')
    -- a number typed a moment ago goes before a plan is left (R.after)
    W.click('##k4defrestb6up', 0)
    local queued = false
    plan.rows.after(nil, function() for _, q in ipairs(plan.K.S.queue) do if q.command:find('restfight_10', 1, true) then queued = true end end queued = queued or said(W, 'restfight_10') > 0 end)
    srv.frames(4)
    check(queued and said(W, 'default set 8 restfight_10') == 1, 'a step just made is sent before the next thing')
    pick(W, srv, '##k4def3val', 'Position here')
    check(said(W, 'default set 3 stay') == 1, 'the place row: Position here: set 3 stay')
    pick(W, srv, '##k4def1what', 'Stand back')
    check(said(W, 'default set 1 pt2 stand_back_10') == 1, 'a new order takes its first value: set 1 pt2 stand_back_10')
    pick(W, srv, '##k4def1val', 'wall')
    check(said(W, 'default set 1 pt2 to_wall') == 1, 'Go to mark wall: set 1 pt2 to_wall')
    W.click('##k4def1up', 1)
    check(said(W, 'default up') == 0, 'the first row has no up')
    -- (F6) a move shows in the frame of the click
    W.click('##k4def1dn', 0); W.frame()
    check(W.combos['##k4def1what'] == 'Hold two-hours' and W.combos['##k4def2what'] == 'Go to mark', 'down 1: the rows swap at once')
    srv.frames(3)
    check(said(W, '!squad plan default down 1') == 1, 'down 1 sent')
    W.click('##k4def2rm', 0); W.frame()
    check(W.combos['##k4def2what'] == nil and W.combos['##k4def3val'] ~= nil, 'remove 2: the row goes at once (the base rows close up)')
    srv.frames(3)
    check(said(W, '!squad plan default remove 2') == 1, 'remove 2 sent')
    W.click('##k4defadd', 0); W.frame()
    check(W.combos['##k4def1what'] == 'Hold' and W.combos['##k4def2what'] == 'Go to mark', 'add: the new row at the top at once')
    srv.frames(3)
    check(said(W, '!squad plan default add hold_all') == 1, '+ Add an order: the first who and order no row has (add hold_all)')
    W.click('##k4defreset', 1)
    check(said(W, 'default reset') == 0, 'reset asks first')
    W.click('##k4defreset', 1)
    check(said(W, '!squad plan default reset') == 1, 'the second click: default reset')
    W.close()
end

section('Defaults: a refusal puts the server\'s rows back and shows why')
do
    local W, srv, plan = open('formed')
    srv.handle('^!squad plan default set 3 ', function() return {} end)
    srv.handle('^!squad plan default down ', function() return { 'squadpanel:alno|default|-|2|Not kept: row 2 is the last of your rows already.' } end)
    W.command('/menu plan defaults'); srv.frames(6)
    W.openCombo, W.pick = '##k4def3val', 'Follow me: close'; W.frame(); W.openCombo, W.pick = nil, nil; W.frame()
    check(W.combos['##k4def3val'] == 'Follow me: close', 'shown at once')
    srv.frames(2)
    W.line('squadpanel:alno|default|-|-|Row 3 is Follow me'); W.frame()
    check(W.combos['##k4def3val'] == 'Follow me: normal distance' and W.text('Row 3 is Follow me') ~= nil, 'back to normal, the reason shown')
    W.click('##k4def1dn', 0); W.frame()
    check(W.combos['##k4def1what'] == 'Hold two-hours', 'a move shown at once')
    srv.frames(3, 1)
    check(W.combos['##k4def1what'] == 'Go to mark' and W.text('row 2 is the last of your rows already') ~= nil, 'refused: the rows go back, the reason shows')
    W.close()
end

section('Tactics: list, the selected tactic, its orders, on / off, On the orders bar, delete, new')
do
    local W, srv, plan = open('formed')
    -- (the tactic burn as the server keeps it: an edit of what it is for or of its pin answers its lines)
    local burn = { about = 'Burn it down: two-hours and nukes', pin = '1' }
    local function burnLines()
        return { 'squadpanel:alt|burn|0|' .. burn.about .. '|' .. burn.pin, 'squadpanel:alts|burn|off|-', 'squadpanel:altu|burn|2|0|3',
                 'squadpanel:alto|burn|on|1|2hr|all|-|twohour|-|0', 'squadpanel:altw|burn|1|1' }
    end
    srv.handle('^!squad plan tactic burn', function(cmd)
        local text = cmd:match(' about (.+)$')
        if text then burn.about = text:gsub('_', ' ') end
        if cmd:find(' unpin$') then burn.pin = '0' elseif cmd:find(' pin$') then burn.pin = '1' end
        local l = burnLines()
        l[#l + 1] = 'squadpanel:alok|tactic|' .. #l
        return l
    end)
    srv.uiMore = function(lines)
        local out = {}
        for _, l in ipairs(lines) do
            if l:find('^squadpanel:alt[a-z]*|burn|') then
                if l:find('^squadpanel:alt|burn|') then for _, b in ipairs(burnLines()) do out[#out + 1] = b end end
            else
                out[#out + 1] = l
            end
        end
        return out
    end
    W.command('/menu plan tactics'); srv.frames(6)
    check(offered(W, 'burn##k4tacburn') and offered(W, 'air##k4tacair'), 'the tactics on the left (1.83a: a list of entries, not buttons)')
    check(W.text('ON') ~= nil and W.text('off') ~= nil, 'ON / off beside them (air is on in the formed alliance)')
    check(W.text('When it is turned on, it gives these orders:') ~= nil, 'the orders heading')
    check(W.combos['##k4tacburn1what'] == 'Two-hour now' and W.text(' once ') ~= nil, 'burn\'s order: Two-hour now, marked once (alto standing 0)')
    W.hover = true; W.frame(); W.hover = false
    check(tipHas(W, 'Happens once when the tactic is switched; not undone when it ends'), 'the once mark\'s tooltip')
    check(W.text('Read from the top: for each member the first row that fits it decides.') ~= nil, 'the same rule line as the Defaults')
    check(W.text('/p 2hr') ~= nil, 'its chat line')
    W.openCombo = '##k4tacburn1what'; W.frame()
    check(offered(W, 'Two-hour now') and offered(W, 'Attack my target') and offered(W, 'Get up'), 'a tactic offers the happens-once orders')
    W.openCombo = nil
    check(W.text('Turning it off goes back to the Defaults.') and W.text('/p tactic burn to turn it on')
          and W.text('/p tactic burn off to turn it off') and W.text('A command you give while it is on stays until you cancel it')
          and W.text('/p reset all turns every tactic off'), '(1.83h) the tips: off, the macro words, your commands, reset all')
    check(W.text('Rules in play only while it is on:') and W.text('2 rows on 3 members'), 'the rules in play (altu)')
    -- on: burn orders a two-hour: twice
    local n = #W.sent
    W.click('##k4tacturnburn', 1)
    check(said(W, 'tactic burn', n + 1) == 0, 'Turn on of a tactic with a two-hour asks first')
    W.click('##k4tacturnburn', 1)
    check(W.button('On: turn off##k4tacturnburn') ~= nil, '(F6) the button changed in the frame of the click')
    srv.frames(1)
    check(said(W, '/say !p tactic burn', n + 1) == 1 and said(W, 'tactic burn off', n + 1) == 0, 'the second click: !p tactic burn (F13)')
    -- the pin
    check(W.ticks['On the orders bar##k4tacpin'] == true, 'burn is pinned (alt field 4)')
    W.clicks['On the orders bar##k4tacpin'] = true; W.frame()
    check(W.ticks['On the orders bar##k4tacpin'] == false, 'the tick shows at once')
    srv.frames(2)
    check(said(W, '!squad plan tactic burn unpin') == 1, 'unpin sent')
    -- the order rows of a tactic
    W.click('##k4tacburnadd', 1); srv.frames(3)   -- (1.82h: the rows wait for the answer of a change of rows)
    check(said(W, '!squad plan tactic burn add hold_all') == 1, '+ Add an order on a tactic: add hold_all')
    pick(W, srv, '##k4tacburn1what', 'Attack my target')
    check(said(W, '!squad plan tactic burn set 1 attack') == 1, 'set 1 attack')
    W.click('##k4tacburn1rm', 1)
    check(said(W, '!squad plan tactic burn remove 1') == 1, 'remove 1')
    -- what it is for: after a pause in typing, once
    n = #W.sent
    W.inputs['##k4tacabout'] = 'Nukes now'; W.frame(0.3); W.frame(0.3); W.frame(0.3)
    check(said(W, 'about', n + 1) == 0, 'nothing while typing')
    W.frame(1.0); W.frame(0.5); srv.frames(2)
    check(said(W, '!squad plan tactic burn about Nukes_now', n + 1) == 1, 'after the pause: about Nukes_now')
    srv.frames(3)
    check(said(W, 'about', n + 1) == 1, 'sent once')
    W.inputs['##k4tacabout'] = 'Nukes at once'; W.frame(0.1); W.enterOn = '##k4tacabout'; W.frame(0.1); srv.frames(2)
    check(said(W, 'about Nukes_at_once', n + 1) == 1, 'Enter sends at once')
    W.inputs['##k4tacabout'] = nil
    -- (1.82g) a text typed and left before its pause: sent when the player leaves the part, nothing typed is lost
    W.inputs['##k4tacabout'] = 'Left at once'; W.frame(0.1); W.inputs['##k4tacabout'] = nil
    plan.setPart('Marks'); W.frame(0.1); srv.frames(3)
    check(said(W, 'about Left_at_once', n + 1) == 1, 'leaving the part sends what was typed')
    plan.setPart('Tactics'); W.frame(0.1)
    -- the other tactic, on: one click turns it off
    W.click('##k4tacair', 1)
    check(W.button('On: turn off##k4tacturnair') ~= nil, 'air is on: On: turn off')
    W.click('##k4tacturnair', 1)
    check(said(W, '/say !p tactic air off') == 1, '!p tactic air off')
    -- Open in Gambits
    W.click('##k4tacgambits', 1)
    check(said(W, '/gambits show') >= 1, 'Open in Gambits opens the window')
    -- delete
    n = #W.sent
    W.click('##k4tacdelair', 1)
    check(said(W, 'delete', n + 1) == 0, 'Delete asks first')
    W.click('##k4tacdelair', 1)
    check(said(W, '!squad plan tactic air delete', n + 1) == 1, 'the second click: delete')
    -- new
    srv.handle('^!squad plan tactic phase2$', function()
        return { 'squadpanel:alt|phase2|0||0', 'squadpanel:alts|phase2|off|-', 'squadpanel:alok|tactic|2' }
    end)
    W.click('##k4tacnew', 1)
    W.inputs['##k4tacnewname'] = 'Phase 2'; W.frame()
    W.clicks['##k4tacnewgo'] = true; W.frame()
    check(W.text('Making phase2') ~= nil, 'while it is made: says so')
    srv.frames(1); W.frame()
    check(said(W, '!squad plan tactic phase2') == 1, '+ New tactic asks a name: !squad plan tactic phase2')
    check(W.text('It gives no orders yet.') ~= nil and offered(W, 'phase2##k4tacphase2'), 'the new tactic is the one shown')
    W.close()
end

section('Marks: the marks of the area, who holds them, rename, delete, Position here, the camp')
do
    local W, srv, plan = open('formed')
    W.command('/menu plan marks'); srv.frames(6)
    check(W.text('ledge') and W.text('12 yalms north') and W.text('Party 2'), 'ledge, where, held by Party 2')
    check(W.text('wall') and W.text('nobody'), 'wall: nobody holds it')
    check(W.text('the camp spot (pulling is set in Camp)') and W.button('##k4markcamp') and not W.button('##k4markrencamp'),
          'the camp as the mark camp, no rename or delete')
    check(not W.button('##k4markhold') and not W.button('Position here'), '(F7) no Position here on Marks (it is on the orders bar)')
    W.click('##k4markrenwall', 1)
    W.inputs['##k4markrename'] = 'pillar'; W.frame()
    W.click('##k4markrenokwall', 1)
    check(said(W, '!squad mark rename wall pillar') == 1, 'rename wall pillar')
    W.inputs['##k4markrename'] = nil
    W.click('##k4markdelledge', 1)
    check(said(W, 'mark delete') == 0, 'delete asks first')
    W.click('##k4markdelledge', 1)
    check(said(W, '!squad mark delete ledge') == 1, 'delete ledge')
    W.inputs['##k4markname'] = 'gate'; W.frame()
    W.click('##k4markhere', 1)
    check(said(W, '!squad mark gate') == 1 and said(W, '!squad mark gate <t>') == 0, 'Mark where I stand: !squad mark gate')
    W.inputs['##k4markname'] = 'recovery'; W.frame()
    W.click('##k4markhere', 1)
    check(said(W, '!squad mark recovery') == 1, 'a mark named recovery through the same box: !squad mark recovery')
    W.inputs['##k4markname'] = nil
    check(W.text('A mark named "recovery" is where raised members rest before they rejoin; without one they stay where they fell.') ~= nil,
          'the hint about the recovery mark')
    -- the recovery mark as the server lists it: read like the camp, no rename, delete allowed
    srv.uiMore = function(out)
        for i, l in ipairs(out) do
            if l:find('^squadpanel:alk|') then out[i] = l .. ',recovery' end
            if l:find('^squadpanel:alkd|') then out[i] = l .. ',recovery:8:west' end
        end
        return out
    end
    srv.frames(5)
    check(W.text('the recovery spot (raised members rest here)') ~= nil, 'the recovery row reads like the camp row')
    W.click('##k4markrenrecovery', 1)
    check(W.button('##k4markrenokrecovery') == nil, 'no rename for the recovery mark')
    local n = #W.sent
    W.click('##k4markdelrecovery', 1); W.click('##k4markdelrecovery', 1)
    check(said(W, '!squad mark delete recovery', n + 1) == 1, 'delete is allowed (two clicks)')
    W.click('##k4markcamp', 1)
    check(plan.part() == 'Camp', 'the camp mark leads to Camp')
    W.close()
end

section('Camp: the camp row tick, the release\'s pulling settings and their commands')
do
    local W, srv, plan = open('party')
    W.command('/menu plan camp'); srv.frames(6)
    check(W.ticks['Show the camp row on the orders bar##k4camprow'] == true and plan.campRowShown() == true,
          '(1.83h) a plan that never chose, even without a camp: the camp row is on')
    check(W.text('Camp here, Camp on / off, Pulls on / off, Pull target, Puller') ~= nil, 'the line naming what the row has')
    check(W.text('No camp is set here') ~= nil, 'no camp: says where it is set')
    W.clicks['Show the camp row on the orders bar##k4camprow'] = true; W.frame()
    check(plan.campRowShown() == false, 'unticked: hidden at once')
    srv.frames(2)
    check(said(W, '!squad plan camprow off') == 1, '!squad plan camprow off')
    plan.data.plan.camprow = false; W.frame()
    check(plan.campRowShown() == false, 'a player\'s off is kept')
    W.clicks['Show the camp row on the orders bar##k4camprow'] = true; W.frame(); srv.frames(2)
    check(plan.campRowShown() == true and said(W, '!squad plan camprow on') == 1, 'ticked again: !squad plan camprow on')
    check(W.button('##campset') == nil, 'no release camp bar on Camp')
    W.close()
    -- (1.85a) the Puller list: campbots, then campbotsmore for the names that did not fit; an older server sends only campbots
    local function panel(...)
        local l = { 'squadpanel:1|Oriel|PLD|75|WAR|37|auto|balanced|1|15', 'squadpanel:camp|1|0|0|3' }
        for _, x in ipairs({ ... }) do l[#l + 1] = 'squadpanel:' .. x end
        for _, x in ipairs({ 'campst|1|0|idle|3|40|0', 'cap|reapply1,campmove', 'cap3|perjob,panelpage,presets1', 'cap4|' .. srv.caps, 'end' }) do l[#l + 1] = 'squadpanel:' .. x end
        return l
    end
    W, srv, plan = open('formed')
    local answer = panel('campbots|Hana,Quill|Vey', 'campbotsmore|Vey,Dorn', 'campbotsmore|Elke')
    srv.handle('^!squad panel', function() return answer end)
    W.command('/menu plan camp'); plan.K.ask(0); srv.frames(6)
    local camp = plan.K.S.camp
    check(table.concat(camp.bots, ',') == 'Hana,Quill,Vey,Dorn,Elke' and camp.botPuller == 'Vey', 'campbots and two campbotsmore lines make one list: ' .. table.concat(camp.bots or {}, ','))
    check(W.combos['##k4camppuller'] == 'Vey', 'the puller of a later line shows as chosen: ' .. tostring(W.combos['##k4camppuller']))
    plan.setBarOpen(true); srv.frames(3)
    check(W.combos['##k2puller'] == 'Vey', 'on the orders bar too: ' .. tostring(W.combos['##k2puller']))
    answer = panel('campbots|Hana|-'); plan.K.ask(0); srv.frames(6)
    check(table.concat(plan.K.S.camp.bots, ',') == 'Hana' and plan.K.S.camp.botPuller == nil, 'the next campbots starts a new list')
    W.close()
    W, srv, plan = open('formed')
    srv.handle('^!squad panel', function()
        local l = { 'squadpanel:1|Oriel|PLD|75|WAR|37|auto|balanced|1|15', 'squadpanel:2|Mira|WHM|75|BLM|37|auto|balanced|1|15',
                    'squadpanel:camp|1|2|0|3', 'squadpanel:campst|1|0|idle|3|40|0', 'squadpanel:campwant|-', 'squadpanel:campprio|0|0', 'squadpanel:camprange|60|0',
                    'squadpanel:campfight|20', 'squadpanel:adv|0|1|-', 'squadpanel:plvl|-6|2|0',
                    'squadpanel:cap|reapply1,campmove', 'squadpanel:cap3|perjob,panelpage,presets1',
                    'squadpanel:cap4|' .. srv.caps }
        for _, k in ipairs({ 'Goblin_Thug', 'Wild_Rabbit' }) do l[#l + 1] = 'squadpanel:campmob|' .. k .. '|10|12|4|1' end
        l[#l + 1] = 'squadpanel:end'
        return l
    end)
    W.command('/menu plan camp'); srv.frames(4)
    plan.K.X.panelAsked = nil; plan.K.enqueue('/say !squad panel', 0); srv.frames(4)
    check(W.ticks['Show the camp row on the orders bar##k4camprow'] == true and plan.campRowShown() == true,
          'a plan with a camp (the mark camp): the camp row on by itself')
    check(W.combos['##camprange'] ~= nil, 'Pull range: the release\'s control')
    check(W.button('Anything##campany') ~= nil and W.button('##campkindGoblin_Thug') ~= nil, 'What: Anything and the kinds around the camp')
    check(W.button('##advrest') ~= nil and W.combos['##advplow'] ~= nil, 'Levels: Pull levels and Rest at camp')
    local n = #W.sent
    pick(W, srv, '##camprange', '45')
    check(said(W, '!squad camp range 45', n + 1) == 1, 'Pull range sends the release\'s !squad camp range')
    W.click('##campkindGoblin_Thug', 1)
    check(said(W, '!squad camp want Goblin_Thug', n + 1) == 1, 'a kind: !squad camp want Goblin_Thug')
    W.click('##advrest', 1)
    check(said(W, '!squad camp rest ', n + 1) == 1, 'Rest at camp: !squad camp rest')
    pick(W, srv, '##advplow', '-8')
    check(said(W, '!squad camp levels -8 2', n + 1) == 1, 'Pull levels: !squad camp levels -8 2')
    W.clicks['Show the camp row on the orders bar##k4camprow'] = true; W.frame(); srv.frames(2)
    check(said(W, '!squad plan camprow off') == 1, 'unticked: !squad plan camprow off')
    -- Pull when: the fourth choice, You (!squad camp wait); no state from the server: its default until chosen
    check(W.combos['##k4campwait'] == 'No wait', 'You: No wait (the default)')
    pick(W, srv, '##k4campwait', 'Wait while I rest')
    check(said(W, '!squad camp wait on') == 1 and W.combos['##k4campwait'] == 'Wait while I rest or am low on MP', 'You: !squad camp wait on, shown')
    pick(W, srv, '##k4campwait', 'No wait')
    check(said(W, '!squad camp wait off') == 1, 'You: !squad camp wait off')
    -- What: the release's own two switches (X.campPrio), drawn once
    local prio, page = 0, 0
    for _, b in ipairs(W.buttons) do
        if b:find('##campprio$') then prio = prio + 1 end
        if b:find('##camppage$') then page = page + 1 end
    end
    check(prio == 1 and page == 1, 'list order and page switches: the release\'s controls, once each')
    -- (1.82g, the owner's picks) on this path they read In list order and Page first; no Camp bar toggle (the orders bar's row)
    check(W.button('In list order##campprio') ~= nil and W.button('Page first##camppage') ~= nil, 'In list order, Page first')
    check(W.button('##campbar') == nil, 'no camp bar toggle on the plans path')
    W.click('##campprio', 1)
    check(said(W, '!squad camp priority on') == 1, '!squad camp priority on')
    W.click('##camppage', 1)
    check(said(W, '!squad camp page on') == 1, '!squad camp page on')
    W.close()
end

section('Tactics (1.83b, F6): the switch flips in the click\'s frame, a second quick click sends nothing twice, a refusal flips back, alts updates')
do
    local W, srv, plan = open('formed')
    W.command('/menu plan tactics'); srv.frames(6)
    W.click('##k4tacair', 1)
    check(W.button('On: turn off##k4tacturnair') ~= nil, 'air is on')
    local n = #W.sent
    W.clicks['##k4tacturnair'] = true; W.frame(0.01)
    W.frame(0.01)
    check(W.button('Turn on##k4tacturnair') ~= nil and W.text('off') ~= nil, 'flipped in the frame of the click (before any answer)')
    W.clicks['##k4tacturnair'] = true; W.frame(0.01); W.frame(0.01)
    check(W.button('On: turn off##k4tacturnair') ~= nil, 'a second quick click: back to on, shown at once')
    srv.frames(3)
    check(said(W, 'tactic air off', n + 1) <= 1 and said(W, '/say !p tactic air', n + 1) - said(W, 'tactic air off', n + 1) <= 1
          and not (said(W, 'tactic air off', n + 1) == 0 and said(W, '/say !p tactic air', n + 1) > 0),
          'no order sent twice, and never a lone "on" for a tactic already on')
    -- a refusal: no alts comes; after a moment the button shows the server's state and says why
    n = #W.sent
    W.click('##k4tacturnair', 0); W.frame(0.01)
    check(W.button('Turn on##k4tacturnair') ~= nil, 'off at once')
    for _ = 1, 4 do srv.frames(1, 2) end
    check(said(W, '/say !p tactic air off', n + 1) == 1, 'sent once: !p tactic air off')
    for _ = 1, 3 do srv.frames(1, 1) end
    check(W.button('On: turn off##k4tacturnair') ~= nil and W.text('Could not turn it off') ~= nil, 'no answer: back to on, with the reason')
    -- the server pushes alts at once: the button follows that line, not the next refresh
    n = #W.sent
    W.click('##k4tacturnair', 0); W.frame(0.01)
    W.line('squadpanel:alts|air|off|-'); W.frame(0.01)
    check(W.button('Turn on##k4tacturnair') ~= nil and plan.data.tactics.byName.air.state == 'off', 'a pushed alts: off, read from that line')
    for _ = 1, 4 do srv.frames(1, 2) end
    check(W.text('Could not turn it off') == nil, 'answered: no refusal note')
    W.close()
end

section('Tactics (1.83c): a refused switch is answered alno|tactic: back at once with the server\'s reason')
do
    local W, srv, plan = open('formed')
    srv.handle('^!p tactic air off$', function() return { 'squadpanel:alno|tactic|air|-|air is already running in this call' } end)
    W.command('/menu plan tactics'); srv.frames(6)
    W.click('##k4tacair', 1)
    W.click('##k4tacturnair', 0); W.frame(0.01)
    check(W.button('Turn on##k4tacturnair') ~= nil, 'off at once')
    srv.frames(3, 1); W.frame(0.01)
    check(W.button('On: turn off##k4tacturnair') ~= nil and W.text('air is already running in this call') ~= nil and W.text('Could not turn it off') == nil,
          'alno|tactic: back to on, the server\'s reason shown once (no second note)')
    W.close()
end

section('Tactics (1.83d, review 6): a pin has its own answer; a tactic refusal that matches nothing in flight ends nothing')
do
    local W, srv, plan = open('formed')
    srv.handle('^!squad plan tactic burn unpin$', function() return {} end)   -- (the answer comes later, by hand)
    W.command('/menu plan tactics'); srv.frames(6)
    W.clicks['On the orders bar##k4tacpin'] = true; W.frame(); srv.frames(2)
    check(plan.sending('tacticpin', 'burn') and W.ticks['On the orders bar##k4tacpin'] == false, 'unpin: shown at once, on its way')
    W.line('squadpanel:alno|tactic|burn|-|no rule uses burn'); W.frame()
    check(plan.sending('tacticpin', 'burn') and W.ticks['On the orders bar##k4tacpin'] == false, 'a tactic refusal with no switch in flight: the pin is not touched')
    check(W.text('no rule uses burn') ~= nil, 'and it shows once as a note')
    W.line('squadpanel:alok|tactic|1'); W.frame()
    check(not plan.sending('tacticpin', 'burn'), 'the pin\'s own alok settles it')
    W.close()
end

section('Tactics (1.83b, F10, F12): Position, Range and Attack rows; Swap tank names the next tank or a member; Kill takes no who')
do
    local W, srv, plan = open('formed')
    srv.handle('^!squad plan tactic burn', function() return { 'squadpanel:alok|tactic|0' } end)
    srv.uiMore = function(lines)
        local out = {}
        for _, l in ipairs(lines) do
            if l:find('^squadpanel:alto|burn|') or l:find('^squadpanel:altw|burn|') then
                if l:find('^squadpanel:alto|burn|') then
                    for _, r in ipairs({ 'alto|burn|on|1|mira position ta|mira|side|position|ta|1', 'alto|burn|on|2|mira range auto|mira|range|range|auto|1',
                                         'alto|burn|on|3|koten tank swap|koten|-|tankswap|-|0', 'alto|burn|on|4|kill it|-|kill|kill|on|0',
                                         'alto|burn|on|5|zed autoattack off|zed|autoattack|autoattack|off|1' }) do
                        out[#out + 1] = 'squadpanel:' .. r
                    end
                end
            else
                out[#out + 1] = l
            end
        end
        return out
    end
    W.command('/menu plan tactics'); srv.frames(6)
    W.click('##k4tacburn', 1)
    check(W.combos['##k4tacburn1what'] == 'Position' and W.combos['##k4tacburn1val'] == 'For my Trick Attack', 'a Position row: For my Trick Attack')
    check(W.combos['##k4tacburn2what'] == 'Range' and W.combos['##k4tacburn2val'] == 'By job (15 yalms)', 'a Range row for Mira (WHM): by job, with her job\'s distance')
    check(W.combos['##k4tacburn5val'] == 'Off', 'an Attack row: Off')
    W.openCombo = '##k4tacburn1val'; W.frame(); W.openCombo = nil
    check(offered(W, 'Normal##') and offered(W, 'For my Trick Attack') and not offered(W, 'Front##') and not offered(W, 'Side##'),
          'Position\'s list has no front / side of its own (they are the Front / Side orders)')
    W.openCombo = '##k4tacburn1what'; W.frame(); W.openCombo = nil
    check(offered(W, 'Position') and offered(W, 'Range') and offered(W, 'Attack##') and offered(W, 'Front of the enemy'), 'the new kinds in the editor')
    -- Swap tank: the next tank or a member, nothing else
    check(W.combos['##k4tacburn3who'] == 'Koten' and W.text(' once ') ~= nil, 'Swap tank to Koten, once')
    W.openCombo = '##k4tacburn3who'; W.frame(); W.openCombo = nil
    check(offered(W, 'Next tank (turn order)') and offered(W, 'Koten##') and offered(W, 'Mira##') and not offered(W, 'Everyone')
          and not offered(W, 'PT1') and not offered(W, 'Tanks') and not offered(W, 'WHM##'), 'Swap tank\'s who: Next tank or a member only')
    pick(W, srv, '##k4tacburn3who', 'Next tank')
    check(said(W, '!squad plan tactic burn set 3 tank_swap') == 1, 'the next tank: set 3 tank_swap')
    check(W.combos['##k4tacburn4who'] == nil and W.text('Everyone') ~= nil, 'Kill: no who to choose')
    W.hover = true; W.frame(); W.hover = false
    check(tipHas(W, 'This order is for everyone: it takes no who.'), 'and says so')
    W.close()
end

section('Marks (1.83b, F6, F7): who holds a mark, Stop holding, a party\'s own mark, a delete shown at once')
do
    local W, srv, plan = open('formed')
    srv.uiMore = function(out)
        local o = {}
        for _, l in ipairs(out) do
            o[#o + 1] = l
            if l:find('^squadpanel:alpm|2|') then o[#o + 1] = 'squadpanel:alpm|3|wall|0' end
        end
        return o
    end
    W.command('/menu plan marks'); srv.frames(6)
    check(W.button('Stop holding##k4markstop2ledge') ~= nil, 'ledge is held by party 2 (alpm held 1): Stop holding')
    check(W.text('Party 3\'s mark') ~= nil and not W.button('##k4markstop3wall'), 'wall is party 3\'s mark, not held: named, no Stop holding')
    check(not W.text('while it follows you'), 'no "while it follows you"')
    W.click('##k4markstop2ledge', 0); W.frame()
    check(not W.button('##k4markstop2ledge'), 'Stop holding: shown at once')
    srv.frames(1)
    check(said(W, '/say !p pt2 follow') == 1, 'Stop holding: !p pt2 follow')
    W.click('##k4markdelwall', 0); W.click('##k4markdelwall', 0); W.frame()
    check(not W.button('##k4markrenwall') and said(W, 'mark delete wall') <= 1, 'a delete: the row goes in the frame of the click')
    srv.frames(10)
    check(said(W, '!squad mark delete wall') == 1, 'delete sent')
    check(W.button('##k4markrenwall') ~= nil and W.text('wall was not deleted') ~= nil, 'an older server (no answer line) kept it: back with a note after the plan answer')
    -- (1.83c) the server answers a mark edit: alno|mark with its reason, alok|mark when done
    srv.handle('^!squad mark delete ledge', function() return { 'squadpanel:alno|mark|ledge|-|Not deleted: party 2 holds it.' } end)
    W.click('##k4markdelledge', 0); W.click('##k4markdelledge', 0); W.frame()
    check(not W.button('##k4markrenledge'), 'delete ledge: gone at once')
    srv.frames(2, 1); W.frame()
    check(W.button('##k4markrenledge') ~= nil and W.text('Not deleted: party 2 holds it.') ~= nil, 'alno|mark: back at once, with the server\'s reason')
    srv.handle('^!squad mark rename wall', function() return { 'squadpanel:alok|mark|3' } end)
    W.click('##k4markrenwall', 0); W.inputs['##k4markrename'] = 'gate'; W.frame()
    W.click('##k4markrenokwall', 0); W.inputs['##k4markrename'] = nil; W.frame()
    check(W.text('gate') ~= nil, 'rename: the new name at once')
    srv.frames(1)
    check(plan.sending('mark', 'wall') == false, 'alok|mark: the edit is done')
    W.close()
end

section('Marks (1.83c, F15): Send here for everyone, a party, a role, a member; a hand order to the mark shows and ends there')
do
    local W, srv, plan = open('formed')
    srv.uiMore = function(out)
        table.insert(out, #out, 'squadpanel:alin|-|pt3 to wall|pt3|place')
        return out
    end
    srv.handle('^!squad plan inforce off ', function() return { 'squadpanel:alok|inforce|0' } end)
    W.command('/menu plan marks'); srv.frames(6)
    check(W.combos['##k4marksendwall'] == 'Send here' and W.combos['##k4marksendledge'] == 'Send here', 'every mark row: a Send here dropdown')
    W.hover = true; W.frame(); W.hover = false
    check(tipHas(W, 'They go to that mark and hold it'), 'its tooltip (ORDER-TERMS.md)')
    for _, c in ipairs({ { 'all', '/say !p to wall', 'Everyone' }, { 'pt2', '/say !p pt2 to wall', 'PT2' }, { 'mages', '/say !p mages to wall', 'Mages' },
                         { 'mira', '/say !p mira to wall', 'Mira' } }) do
        W.openCombos['##k4marksendwall'] = true; W.frame()
        local before = #W.sent
        W.click('##k4marksendtowall' .. c[1], 0); W.frame()
        check(W.text(c[3]) ~= nil and W.text('sending') ~= nil, 'Send here ' .. c[3] .. ': shown at once on the row')
        srv.frames(2)
        local got = false
        for i = before + 1, #W.sent do if W.sent[i] == c[2] then got = true end end
        check(got, 'Send here ' .. c[3] .. ': ' .. c[2])
    end
    -- the hand order to wall (the server's chip pt3 to wall): on the row, with End
    check(W.button('End##k4markend' .. '1wall') ~= nil or W.button('##k4markend') ~= nil, 'the hand order to the mark shows on its row with End')
    local endId = nil
    for _, b in ipairs(W.buttons) do local id = b:match('^End(##k4markend%d+wall)$'); if id then endId = id end end
    W.click(endId or '##none', 0); W.frame()
    check(endId ~= nil and W.button(endId) == nil, 'End: the hand order goes from the row at once')
    srv.frames(2)
    check(said(W, '!squad plan inforce off pt3 place') == 1, 'End: the same line as its In force chip')
    W.close()
end

section('Camp (1.83b, F8): the camp words as buttons, the same commands as the orders bar')
do
    local W, srv, plan = open('party')
    W.command('/menu plan camp'); srv.frames(6)
    check(W.button('Set camp here##k4campset') and W.button('Move camp here##k4campmove') and W.button('Camp: off##k4campon')
          and W.button('Start pulling##k4camppull') and W.combos['##k4camppuller'] == 'You' and W.button('Pull my target##k4camppulltarget'),
          'Set camp here, Move camp here, Camp on / off, Start / Pause pulling, the puller, Pull my target')
    local n = #W.sent
    W.click('##k4campmove', 1)
    check(said(W, 'camp move', n + 1) == 0, 'no camp: Move does nothing')
    W.click('##k4campset', 0); W.frame()
    check(W.button('Camp: on##k4campon') ~= nil, 'Set camp here: shown on at once')
    srv.frames(1)
    check(said(W, '!squad camp here', n + 1) == 1, 'Set camp here: !squad camp here')
    W.click('##k4camppull', 0); W.frame()
    check(W.button('Pause pulling##k4camppull') ~= nil, 'Start pulling: shown at once')
    srv.frames(1)
    check(said(W, '!squad camp start', n + 1) == 1, 'Start pulling: !squad camp start')
    W.hover = true; W.frame(); W.hover = false
    check(tipHas(W, 'Moves the camp to where you stand') and tipHas(W, 'Pulls stop. The squad still holds the camp.'), 'the tooltips (ORDER-TERMS.md)')
    W.click('##k4campon', 0); srv.frames(1)
    check(said(W, '!squad camp off', n + 1) == 1, 'Camp: on -> !squad camp off')
    W.close()
end

section('Camp (F16): the pulling settings in two plain groups, a number box each, Reset to defaults')
do
    local W, srv, plan = open('formed')
    srv.handle('^!squad panel', function()
        local l = { 'squadpanel:1|Oriel|PLD|75|WAR|37|auto|balanced|1|15', 'squadpanel:2|Mira|WHM|75|BLM|37|auto|balanced|1|15',
                    'squadpanel:camp|1|2|0|3', 'squadpanel:campst|1|0|idle|3|40|0', 'squadpanel:campwant|-', 'squadpanel:campprio|0|0',
                    'squadpanel:camprange|60|0', 'squadpanel:campfight|20', 'squadpanel:campothersmp|30|0', 'squadpanel:campreadyhp|60|0',
                    'squadpanel:cap|reapply1,campmove,othersmp,readyhp', 'squadpanel:cap3|perjob,panelpage,presets1', 'squadpanel:cap4|' .. srv.caps,
                    'squadpanel:end' }
        return l
    end)
    W.command('/menu plan camp'); srv.frames(4)
    plan.K.X.panelAsked = nil; plan.K.enqueue('/say !squad panel', 0); srv.frames(4)
    check(W.text('Pull the next enemy early') and W.text('Before each pull, wait until') and W.text('when this enemy\'s HP is below')
          and W.text('Healers\' MP is at least') and W.text('Others\' MP is at least') and W.text('Everyone\'s HP is at least'),
          'the two groups and their four lines')
    check(not W.text('Next pull at') and not W.text('Healer MP') and W.combos['##camppullat'] == nil and W.combos['##camphealermp'] == nil
          and W.combos['##k4camppullat'] == nil and W.combos['##k4camphealermp'] == nil, 'no release labels, no list of special values')
    check(W.text('same as the others') ~= nil and not W.text('Default'), 'healers at 0: "same as the others"; a default value prints no "Default"')
    W.hover = true; W.frame(); W.hover = false
    check(tipHas(W, 'so the next one arrives as this one dies') and tipHas(W, 'a healer squadmate cures whoever is short'), 'the tooltips say what they do')
    local n = #W.sent
    W.click('##k4campothersmpup', 0); W.click('##k4campothersmpup', 0); W.frame(0.2)
    srv.frames(2)
    check(said(W, '!squad camp othersmp 40', n + 1) == 1 and said(W, 'othersmp 35', n + 1) == 0, 'two + clicks: one command, 30 -> 40')
    W.inputs = W.inputs or {}
    W.typeInt['##k4campreadyhpv'] = 150; W.frame(0.1); W.enterOn = '##k4campreadyhpv'; W.frame(0.1); srv.frames(2)
    check(said(W, '!squad camp readyhp 100', n + 1) == 1, 'a typed number is clamped (150 -> 100)')
    W.click('##k4camppullatdn', 0); srv.frames(2)
    check(said(W, '!squad camp pullat 35', n + 1) == 1, '- on 40: pullat 35')
    W.click('##k4campreset', 0)
    check(said(W, 'pullat off', n + 1) == 0, 'Reset asks first')
    W.click('##k4campreset', 0); srv.frames(4)
    check(said(W, '!squad camp pullat off', n + 1) == 1 and said(W, '!squad camp healermp default', n + 1) == 1
          and said(W, '!squad camp othersmp default', n + 1) == 1 and said(W, '!squad camp readyhp default', n + 1) == 1, 'Reset to defaults: the four default words')
    check(W.combos['##camprange'] ~= nil and W.combos['##campfight'] ~= nil, 'Pull range and Fight radius stay')
    -- (1.83g, review) one label column: the controls after Puller, Pull range, Fight radius, You, What, Pull levels start at one x;
    -- the labels themselves start at the line's start (no x 0 left of the window's padding); Fight radius on its own line
    W.frame()
    local function xOf(label) for _, a in ipairs(W.at) do if a.label == label or a.label:sub(-#label) == label then return a.x end end end
    local function startOf(label) for _, a in ipairs(W.at) do if a.label:find(label, 1, true) == 1 then return a.x end end end
    local xs = { xOf('##k4camppuller'), xOf('##camprange'), xOf('##campfight'), xOf('##k4campwait'), xOf('Anything##campany') }
    local same = xs[1] ~= nil
    for i = 2, #xs do same = same and xs[i] == xs[1] end
    check(same, 'the camp controls share one x: ' .. table.concat((function() local t = {} for i = 1, 5 do t[i] = tostring(xs[i]) end return t end)(), ','))
    check(startOf('You') == startOf('Puller') and startOf('What') == startOf('Puller'), 'You and What start where the other labels start')
    check(startOf('Fight radius') == startOf('Puller'), 'Fight radius on a line of its own')
    local pct = { xOf('##k4camppullatdn'), xOf('##k4camphealermpdn'), xOf('##k4campothersmpdn'), xOf('##k4campreadyhpdn') }
    check(pct[1] ~= nil and pct[1] == pct[2] and pct[2] == pct[3] and pct[3] == pct[4], 'the four percent lines line up')
    check((plan.K.X.textW('20 yalms (default)') + 20) <= plan.K.px(plan.style.comboNeed(plan.K.X.FIGHT_RADII, plan.K.X.FIGHT_RADIUS_LABEL)), 'Fight radius fits its widest choice')
    W.close()
end

section('the parts fit the narrowest window of the new path (780)')
do
    local W, srv, plan = open('formed')
    W.width = 780
    for _, part in ipairs({ 'defaults', 'tactics', 'marks', 'camp' }) do
        W.command('/menu plan ' .. part); srv.frames(4)
        check(#W.over == 0, part .. ': nothing beyond the edge: ' .. table.concat(W.over, '; '))
    end
    W.close()
end

local strict = STRICT_DONE()
io.write(string.format('\npassed %d, failed %d\n', passed, failed + strict))
os.exit((failed + strict) == 0 and 0 or 1)
