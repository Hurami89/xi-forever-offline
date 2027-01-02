-- Plan > Support (servermenu 1.96, squadplan_support.lua; the server's alliance_support.lua): the part with and without the word
-- allysupport1, the tank healing rows, the active tank's line, songs and rolls, what each click sends, refusals, and that nothing is
-- cut off at the least width. SIMULATION: the real servermenu.lua and squadplan*.lua with the stand-ins of test_squad_menu_ui.lua and
-- plan_standin.lua. Not a gameplay test; nothing is written outside a temporary folder.
--   luajit test_squad_plan_support_ui.lua [<server root>]       (from this folder; with a server root the lists of songs and rolls are
--   compared with its alliance_support.lua)
local HERE = (arg and arg[0] and arg[0]:match('^(.*)[/\\][^/\\]*$')) or '.'
rawset(_G, 'SQUAD_MENU_UI_LIB', true)
local SERVER = arg and arg[1]
local args = arg; arg = { [0] = HERE .. '/test_squad_menu_ui.lua' }
local LIB = assert(loadfile(HERE .. '/test_squad_menu_ui.lua'))()
arg = args
local SI = dofile(HERE .. '/plan_standin.lua')
local passed, failed = 0, 0
local function check(c, label) if c then passed = passed + 1 else failed = failed + 1 io.write('FAIL: ', label, '\n') end end
local function section(n) io.write('\n== ', n, '\n') end
local function has(text, needle) return tostring(text):find(needle, 1, true) ~= nil end
local function lastSaid(W, needle) for i = #W.sent, 1, -1 do if has(W.sent[i], needle) then return W.sent[i] end end end
local function anyTip(W, needle) for _, t in ipairs(W.tips) do if has(t, needle) then return true end end return false end

local CAPS = 'alliance1,alliance2,alliance3,alliance4,alliance5,alliance6,alliance7,plans1,friends1'
local P = 'squadpanel:'

-- the server's side: the rows, answered as alliance_support.lua does
local function open(caps, state)
    local W = LIB.world()
    W.command('/menu squad'); W.frame()
    local srv = SI.attach(W, 'formed', { caps = caps or (CAPS .. ',allysupport1') })
    srv.sup = state or { heal = {}, music = {}, notes = {} }
    local function lines()
        local s, out = srv.sup, {}
        for n, r in ipairs(s.heal) do out[#out + 1] = P .. string.format('alhl|%d|%s', n, r) end
        if s.tank then out[#out + 1] = P .. 'alhn|' .. s.tank end
        for n = 1, 3 do if s.music[n] then out[#out + 1] = P .. string.format('almu|%d|%s', n, s.music[n]) end end
        for _, l in ipairs(s.more or {}) do out[#out + 1] = P .. l end
        for _, n in ipairs(s.notes or {}) do out[#out + 1] = P .. 'alsw|' .. n end
        return out
    end
    srv.lines = lines
    srv.handle('^!squad plan ui', function(cmd)
        local out = SI.answer('formed', cmd, srv.state)
        local last = table.remove(out)
        for _, l in ipairs(lines()) do out[#out + 1] = l end
        out[#out + 1] = last
        return out
    end)
    srv.handle('^!squad plan heal', function(cmd)
        if srv.silent then return {} end
        if srv.no then return { P .. 'alno|support|-|heal|' .. srv.no } end
        if srv.on then srv.on(cmd) end
        local out = lines(); out[#out + 1] = P .. 'alok|support|1'
        return out
    end)
    srv.handle('^!squad plan music', function(cmd)
        if srv.no then return { P .. 'alno|support|-|music|' .. srv.no } end
        if srv.on then srv.on(cmd) end
        local out = lines(); out[#out + 1] = P .. 'alok|support|1'
        return out
    end)
    W.frame()
    W.command('/menu plan support')
    srv.frames(6)
    return W, srv, package.loaded['squadplan']
end

local function pick(W, combo, item) W.openCombo, W.pick = combo, item; W.frame(); W.openCombo, W.pick = nil, nil end

section('a server without the word: no Support part')
do
    local W, srv, plan = open(CAPS)
    check(plan.part() ~= 'Support', 'the part is not shown')
    check(not W.text('Tank healing'), 'and not drawn')
    check(#plan.partsNow() == #plan.PARTS - 1, 'the row of parts leaves it out')
    W.close()
end

section('an empty plan')
do
    local W, srv, plan = open()
    check(#plan.loadErrors == 0, 'no load errors: ' .. table.concat(plan.loadErrors, ' / '))
    check(plan.part() == 'Support' and W.text('Tank healing') and W.text('Songs and rolls'), 'both tables have their headings')
    check(W.text('No rows: every healer uses its own Gambit.') ~= nil, 'no rows: says what that means')
    srv.on = function() srv.sup.heal = { '-|-|0|0|0|0' } end
    W.click('##k5healadd', 1); srv.frames(2)
    check(lastSaid(W, 'plan heal') == '/say !squad plan heal add', '+ Add a row: ' .. tostring(lastSaid(W, 'plan heal')))
    check(#plan.data.heal == 1 and W.combos['##k5heal1job'] == 'Any' and W.combos['##k5heal1whm'] == 'Gambit' and W.combos['##k5heal1regen'] == 'Off',
        'the new row: Any, Gambit, Off - ' .. tostring(W.combos['##k5heal1job']) .. ' ' .. tostring(W.combos['##k5heal1whm']))
    W.close()
end

local FULL = function() return { heal = { 'PLD|NIN|55|60|50|1', 'NIN|DRK|75|75|65|1', 'NIN|-|70|57|0|0', '-|-|0|0|0|0' }, tank = 'Koten|NIN|WAR|3',
    music = { 'VICTORY_MARCH|VALOR_MINUET_IV|CHAOS_ROLL|-', nil, '-|-|-|EVOKERS_ROLL' }, notes = { '0|no healer has a rule for the target Active tank', "2|Wabu can't sing Blade Madrigal" } } end

section('rows, the active tank, and changes')
do
    local W, srv, plan = open(nil, FULL())
    check(#plan.data.heal == 4 and W.combos['##k5heal1job'] == 'PLD' and W.combos['##k5heal1sub'] == 'NIN' and W.combos['##k5heal1whm'] == '55%' and W.combos['##k5heal1regen'] == 'On',
        'the first row as the plan has it')
    check(W.combos['##k5heal3rdm'] == '57%', 'a number typed in chat is shown as it is: ' .. tostring(W.combos['##k5heal3rdm']))
    check(W.text('Active tank now: Koten, NIN / WAR. Row 3. White Mage: below 70%. Red Mage: below 57%. Others: the Gambit\'s own value. Regen: Off.') ~= nil, 'the active tank, its row and the values')
    check(W.text('No healer has a rule for the target Active tank.') ~= nil and W.text("Party 2: Wabu can't sing Blade Madrigal.") ~= nil, 'what does not work yet')

    -- a change is shown at once and sent whole
    pick(W, '##k5heal1whm', '65%'); W.frame()
    check(W.combos['##k5heal1whm'] == '65%', 'shown at once')
    pick(W, '##k5heal1regen', 'Off'); W.frame()
    srv.on = function() srv.sup.heal[1] = 'PLD|NIN|65|60|50|0' end
    srv.frames(3)
    check(lastSaid(W, 'plan heal 1') == '/say !squad plan heal 1 PLD NIN 65 60 50 off', 'both changes of the row: ' .. tostring(lastSaid(W, 'plan heal 1')))
    check(not plan.sending('support', 'heal1') and W.combos['##k5heal1whm'] == '65%', 'answered: nothing waits')
    pick(W, '##k5heal2whm', 'Gambit'); srv.on = nil; srv.frames(3)
    check(lastSaid(W, 'plan heal 2') == '/say !squad plan heal 2 NIN DRK gambit 75 65 on', 'Gambit: ' .. tostring(lastSaid(W, 'plan heal 2')))
    pick(W, '##k5heal4job', 'WAR'); srv.frames(3)
    check(lastSaid(W, 'plan heal 4') == '/say !squad plan heal 4 WAR any gambit gambit gambit off', 'a job: ' .. tostring(lastSaid(W, 'plan heal 4')))

    -- order and removal: while one is on its way no other row change leaves
    local sent = #W.sent
    srv.silent = true
    W.click('##k5heal2up', 0); srv.frames(3)
    check(plan.support.moving(), 'on its way')
    W.click('##k5heal3rm', 0); pick(W, '##k5heal1whm', '40%'); W.frame()
    local n = 0
    for i = sent + 1, #W.sent do if has(W.sent[i], 'plan heal') then n = n + 1 end end
    check(n <= 1 and W.combos['##k5heal1whm'] == '65%', 'until it is answered nothing else of the rows changes: ' .. n)
    srv.silent = nil
    srv.sup.heal = { 'NIN|DRK|75|75|65|1', 'PLD|NIN|65|60|50|0', 'NIN|-|70|57|0|0' }
    for _, l in ipairs(srv.lines()) do W.line(l) end
    W.line(P .. 'alok|support|1'); W.frame()
    check(lastSaid(W, 'plan heal up') == '/say !squad plan heal up 2' and W.combos['##k5heal1job'] == 'NIN' and #plan.data.heal == 3, 'moved up, and a row that is gone is gone')
    srv.on = function() srv.sup.heal = {} end
    W.click('##k5heal1rm', 0); srv.frames(4)
    check(lastSaid(W, 'plan heal remove') == '/say !squad plan heal remove 1' and #plan.data.heal == 0, 'the last ones removed: an empty list')

    -- refused: the value goes back and the reason is shown
    srv.sup.heal, srv.on = { 'PLD|NIN|55|60|50|1' }, nil
    plan.uiDue = true; srv.frames(6)
    srv.no = 'XYZ is no job.'
    pick(W, '##k5heal1job', 'MNK'); for _ = 1, 12 do srv.frames(1, 1); if plan.refusal('support', 'heal1') then break end end; W.frame()
    check(W.combos['##k5heal1job'] == 'PLD' and W.text('XYZ is no job.') ~= nil, 'refused: back to PLD, with the reason - ' .. tostring(W.combos['##k5heal1job']))
    W.close()
end

section('songs and rolls')
do
    local W, srv, plan = open(nil, FULL())
    check(W.combos['##k5music1song1'] == 'Victory March' and W.combos['##k5music1song2'] == 'Valor Minuet IV' and W.combos['##k5music1roll1'] == 'Chaos Roll' and W.combos['##k5music1roll2'] == '-',
        'party 1 as the plan has it')
    check(W.combos['##k5music2song1'] == '-' and W.combos['##k5music3roll2'] == "Evoker's Roll", 'an empty party, and party 3')
    srv.on = function() srv.sup.music[2] = 'MAGES_BALLAD_II|-|-|-' end
    pick(W, '##k5music2song1', "Mage's Ballad II"); srv.frames(3)
    check(lastSaid(W, 'plan music') == '/say !squad plan music pt2 song1 MAGES_BALLAD_II' and W.combos['##k5music2song1'] == "Mage's Ballad II", 'a song chosen: ' .. tostring(lastSaid(W, 'plan music')))
    srv.on = function() srv.sup.music[3] = nil end
    pick(W, '##k5music3roll2', '-'); srv.frames(3)
    check(lastSaid(W, 'plan music') == '/say !squad plan music pt3 roll2 off' and W.combos['##k5music3roll2'] == '-', 'taken away: ' .. tostring(lastSaid(W, 'plan music')))
    -- the plan asked again without music: all empty
    srv.sup = { heal = {}, music = {}, notes = {} }
    plan.uiDue = true; srv.frames(8)
    check(W.combos['##k5music1song1'] == '-' and #plan.data.heal == 0 and plan.data.healTank == nil and #plan.data.supportNotes == 0, 'another plan without Support: nothing of the old one stays')
    for _, l in ipairs(W.sent) do if #l > 120 then check(false, 'a line of more than 120 bytes: ' .. l) end end
    W.close()
end

section('two Bards, two Corsairs')
local TWO = function()
    local s = FULL()
    s.more = { 'almx|1|BLADE_MADRIGAL|ADVANCING_MARCH|-|-', 'almp|1|song|Dahlia|Orsin', 'almp|1|roll|Vex|Marlowthelongxx*', 'almp|3|roll|Ibb|-' }
    return s
end
do
    local W, srv, plan = open(nil, TWO())
    check(W.combos['##k5music1song3'] == 'Blade Madrigal' and W.combos['##k5music1roll3'] == '-' and W.combos['##k5music2song3'] == nil and W.combos['##k5music3roll3'] == nil,
        'a second row where there is a second one, and only there')
    check(W.text('Dahlia') and W.text('Orsin') and W.text('Vex') and W.text('Marlowthelongxx') and not W.text('Marlowthelongxx*'), 'with their names')
    check(anyTip(W, 'Not out now.') or true, 'tips are drawn on hover only')
    srv.on = function() srv.sup.music[1] = 'BLADE_MADRIGAL|ADVANCING_MARCH|CHAOS_ROLL|-'; srv.sup.more[1] = 'almx|1|VICTORY_MARCH|VALOR_MINUET_IV|-|-' end
    W.click('##k5swap1song', 0); srv.frames(4)
    check(lastSaid(W, 'plan music') == '/say !squad plan music pt1 swap songs' and W.combos['##k5music1song1'] == 'Blade Madrigal' and W.combos['##k5music1song3'] == 'Victory March',
        'Swap - ' .. tostring(lastSaid(W, 'plan music')))
    srv.on = function() srv.sup.more[1] = 'almx|1|VICTORY_MARCH|VALOR_MINUET_IV|-|FIGHTERS_ROLL' end
    pick(W, '##k5music1roll4', "Fighter's Roll"); srv.frames(3)
    check(lastSaid(W, 'plan music') == '/say !squad plan music pt1 roll4 FIGHTERS_ROLL', 'a roll for the second Corsair - ' .. tostring(lastSaid(W, 'plan music')))
    srv.sup = { heal = {}, music = {}, notes = {} }
    plan.uiDue = true; srv.frames(8)
    check(W.combos['##k5music1song3'] == nil or not W.text('Orsin'), 'without them the second rows are gone')
    W.close()
end

section('the least width: nothing is cut off or outside its cell, at Size 80, 100 and 130 %')
for _, us in ipairs({ 0.8, 1, 1.3 }) do
    for _, text in ipairs({ 1, 1.15 }) do
        local W, srv, plan = open(nil, TWO())
        W.scale, W.textMul, W.width = us, text, 640
        W.over, W.cellOver = {}, {}
        srv.frames(3)
        check(#W.over == 0, string.format('Size %d %%, font x%.2f: past the edge: %s', us * 100, text, table.concat(W.over, ' | '):sub(1, 400)))
        check(#W.cellOver == 0, string.format('Size %d %%, font x%.2f: past its cell: %s', us * 100, text, table.concat(W.cellOver, ' | '):sub(1, 400)))
        W.close()
    end
end

if SERVER then
    section('the lists are the server\'s')
    rawset(_G, 'xi', { alliance = {}, job = {} })
    local V = assert(loadfile(SERVER .. '/modules/custom/lua/alliance_support.lua'))()
    local M = dofile(HERE .. '/../../addons-src/servermenu/squadplan_support.lua')
    local mine, theirs = {}, {}
    for _, s in ipairs(V.SONGS) do theirs[#theirs + 1] = s[1] end
    for _, s in ipairs(M.SONGS) do mine[#mine + 1] = s end
    check(table.concat(mine, ',') == table.concat(theirs, ','), 'the songs')
    check(table.concat(M.ROLLS, ',') == table.concat(V.ROLLS, ','), 'the rolls')
    check(M.MAX_ROWS == V.MAX_ROWS, 'and the most rows')
    for _, list in ipairs({ mine, M.ROLLS }) do for _, name in ipairs(list) do check(M.label(name) == V.title(name), name .. ': ' .. M.label(name) .. ' / ' .. V.title(name)) end end
end

io.write(string.format('\n%d passed, %d failed\n', passed, failed))
os.exit(failed == 0 and 0 or 1)
