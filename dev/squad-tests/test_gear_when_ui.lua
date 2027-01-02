-- Squads > Gear > When to wear (servermenu 1.97, 2027-01-01; gear_when.lua): the tab, its unsaved copy, what Save sends and
-- what the server's answers do. SIMULATION: the real servermenu.lua with stand-ins (test_squad_menu_ui.lua). Not a
-- gameplay test.
--   luajit test_gear_when_ui.lua [<server folder>]   (with it: the server's own squad_gearwhen_ui.lua answers the menu)
local SERVER = arg and arg[1]
local HERE = (arg and arg[0] and arg[0]:match('^(.*)[/\\][^/\\]*$')) or '.'
rawset(_G, 'SQUAD_MENU_UI_LIB', true)
arg = { [0] = HERE .. '/test_squad_menu_ui.lua' }
local LIB = assert(loadfile(HERE .. '/test_squad_menu_ui.lua'))()
local L = dofile(HERE .. '/../../addons-src/servermenu/gear_when.lua')
local D = dofile(HERE .. '/../../addons-src/servermenu/gear_draft.lua')
local passed, failed = 0, 0
local function check(c, label) if c then passed = passed + 1 else failed = failed + 1 io.write('FAIL: ', tostring(label), '\n') end end
local function section(n) io.write('\n== ', n, '\n') end

section('the list by itself')
do
    for _, t in ipairs({ 'mfight;0;1;', 'ma;3;0;', 'sk33;0;5;', 'ma;0;7;night', 'ws42;0;1;and(nm,or(mpb50,night))', 'ma;3;0;;31', 'mfight;0;1;and(hrb85,lva3);4294967295' }) do check(L.write(L.parse(t)) == t, 'read and written the same: ' .. t) end
    check(L.write(L.parse('future9;1;2;x|y')) == 'future9;1;2;x|y', 'a row of a later version is kept letter for letter')
    local mixed = { 'ma;0;1;', 'midle;0;2;', 'ma;0;3;night', 'midle;0;4;', 'sk33;0;5;' }
    check(table.concat(L.join(L.split(mixed)), ' ') == 'midle;0;2; ma;0;1; midle;0;4; sk33;0;5; ma;0;3;night', 'a second row for a mode is not lost: ' .. table.concat(L.join(L.split(mixed)), ' '))
    for code, kind in pairs({ mrest = 'mode', ma = 'ma', sk33 = 'ma', el1 = 'ma', fa1 = 'ma', sp4 = 'ma', ja = 'ja', jgwaltz = 'ja', ja35 = 'ja', ws = 'ws', ws42 = 'ws', ra = 'ra', pa = 'pa', pgrage = 'pa', pa634 = 'pa' }) do
        check(L.kind(code) == kind, code .. ' is ' .. kind .. ': ' .. tostring(L.kind(code)))
    end
    local b = L.new()
    b:line('gwe|1|0|60|WAR|-')
    for i = 1, 60 do b:view('WAR').acts[i] = { when = 'sp' .. (100 + i), pre = 3, mid = 14 } end
    for _, channel in ipairs({ true, false }) do
        local lines, at, long = b:lines('WAR', 12, channel), 1, 0
        for _, l in ipairs(lines) do
            long = math.max(long, #('!squad ' .. l))
            local i, n, rows, job = l:match('^gearwhen 12 save (%d+) (%d+) (%S+) (%u+)$')
            check(tonumber(i) == at and n == '60' and job == 'WAR', 'each line says the place of its first row: ' .. l)
            for _ in (rows or ''):gmatch('[^/]+') do at = at + 1 end
        end
        check(at == 61 and long <= (channel and 118 or 100) and #lines <= (channel and 9 or 12), string.format('sixty rows in %d lines, the longest %d letters', #lines, long))
    end
end

-- a world with the When to wear tab of mate 1 (a Warrior) open
local function open(cap4, before)
    local W = LIB.world()
    if before then before(W) end
    local im = package.loaded.imgui
    im.InputTextWithHint = function(id, _, buf, size) return im.InputText(id, buf, size) end
    W.command('/menu squad'); W.frame()
    LIB.feed(W, { extra = { 'squadpanel:cap3|perjob,gearsave1,gearsets1', cap4 } }); W.frame()
    W.command('/sq gear 1'); W.frame()
    LIB.feedSheet(W, 1, { slotLine = true }); W.frame(); W.frame()
    return W
end
local SETS = { { 1, 'Idle' }, { 2, 'TP', { { 0, 17000 } } }, { 3, 'Fast Cast' }, { 4, 'Cure' }, { 5, 'Nuke' } }
local function sets(W, lock)
    for _, s in ipairs(SETS) do
        local parts = {}
        for _, p in ipairs(s[3] or {}) do parts[#parts + 1] = D.piece(p[1], p[2]) end
        W.line(string.format('squadpanel:gst|1|%d|%s|%s', s[1], s[2], table.concat(parts)))
    end
    W.line(string.format('squadpanel:gste|1|%d|16|%d|WAR|-', #SETS, lock and 1 or 0)); W.frame()
end
local function rows(W, list, note, job)
    for i, t in ipairs(list) do W.line(string.format('squadpanel:gw|1|%d|%s', i, t)) end
    W.line(string.format('squadpanel:gwe|1|%d|60|%s|%s', #list, job or 'WAR', note or '-')); W.frame(); W.frame()
end
local function names(W, out)
    W.line('squadpanel:gwn|1|ma=All spells~sk33=Healing magic~el1=Fire spells~fa1=Cure (all tiers)~sp1=Cure~sp4=Cure IV~sp147=Fire IV')
    W.line('squadpanel:gwn|1|ja=All abilities~jgwaltz=Waltzes~ja35=Provoke~ws=All weapon skills~ws42=Savage Blade~ra=Ranged attack~st43=Refresh~st10=Stun')
    W.line('squadpanel:gwne|1|WAR|15|' .. (out == false and 0 or 1)); W.frame()
end
local function choose(W, id, text) W.openCombo, W.pick = '##' .. id, text; W.frame(); W.openCombo, W.pick = nil, nil; W.frame() end
local TAB = 'When to wear##gvwhen1'
local LIST = { 'midle;0;1;', 'mfight;0;2;', 'ma;3;0;', 'sk33;0;4;', 'ws42;0;2;', 'sk33;0;5;mpb50' }
local function ready(list, before, lock)
    local W = open('squadpanel:cap4|gearwhen1', before)
    W.click(TAB); sets(W, lock); names(W); rows(W, list or LIST)
    return W
end

section('offered, asked for, shown')
do
    local W = open(nil)
    check(W.button('Gear sets##gvsets1') and not W.button(TAB), 'a server without gearwhen1: no such tab')
    W.close()
    W = open('squadpanel:cap4|gearwhen1')
    check(W.button(TAB) ~= nil, 'a server that says gearwhen1: the fourth tab')
    local from = #W.sent + 1
    W.click(TAB)
    check(W.said('/say !squad gearset 1 list', from) == 1 and W.said('/say !squad gearwhen 1 list', from) == 1 and W.said('/say !squad gearwhen 1 names', from) == 1, 'opening it asks for the sets, the list and the names, once each')
    check(W.text('Asking the server for the list') ~= nil, 'and says so')
    sets(W); names(W); rows(W, {})
    check(W.text('Modes') and W.text('Actions') and W.text('Extra rules') and W.text('every WAR wears its outfit all the time'), 'empty: the three parts, and what the mates wear then')
    check(W.combos['##gwmidle1'] == 'No change' and not W.combos['##gwa1_1'] and not W.combos['##gwe1_1'], 'no rows, the modes at No change')
    check(not W.button('Save##gwsave1') and not W.button('##slot1_4'), 'nothing unsaved; no slots on this tab')
    rows(W, LIST)
    check(W.combos['##gwmidle1'] == 'Idle' and W.combos['##gwmfight1'] == 'TP' and W.combos['##gwmrest1'] == 'No change', 'the modes\' sets by name')
    check(W.combos['##gwa1_1'] == 'All spells' and W.combos['##gwa1_1p'] == 'Fast Cast' and W.combos['##gwa1_1m'] == 'No change', 'a row: when, Precast, Midcast')
    check(W.combos['##gwa1_3'] == 'Savage Blade' and W.combos['##gwa1_3p'] == nil and W.text('(no cast time)'), 'a weapon skill has no Precast')
    check(W.combos['##gwe1_1'] == 'Healing magic' and W.combos['##gwe1_1c'] == 'MP below' and W.combos['##gwe1_1cv'] == '50%' and W.combos['##gwe1_1m'] == 'Nuke', 'an extra rule: when, if, what')
    check(not W.text('Nothing is saved here yet') and not W.button('Save##gwsave1'), 'a list: no word about Gambits, nothing unsaved')
    check(W.text('(!) Changing Main, Sub or Ranged resets TP') ~= nil, 'a set with a weapon is used: the TP warning')
    from = #W.sent + 1
    W.click('Lock weapons: off##gwlock1')
    check(W.said('/say !squad gearset 1 lock on', from) == 1, 'Lock weapons, for this mate')
    sets(W, true)
    check(W.button('Lock weapons: on##gwlock1') and not W.text('(!) Changing Main'), 'on: shown, and no warning')
    W.click('Gear sets##gvsets1')
    check(W.combos['##gsetpick1'] ~= nil and not W.combos['##gwmidle1'], 'the Gear sets tab is its own')
    W.click('Equipment##gvgear1')
    check(W.button('##slot1_5') ~= nil and not W.combos['##gsetpick1'], 'and Equipment')
    W.close()
end

section('changes stay here until Save')
do
    local W = ready()
    local from = #W.sent + 1
    choose(W, 'gwmrest1', 'Idle')
    choose(W, 'gwa1_2m', 'Nuke')
    check(W.combos['##gwmrest1'] == 'Idle' and W.combos['##gwa1_2m'] == 'Nuke' and W.text('WAR: unsaved changes'), 'two sets picked: shown, and unsaved')
    W.click('+ Add a row##gwadd1')
    check(W.combos['##gwa1_4'] == 'Choose...' and W.said('gearwhen', from) == 0, 'a new row; nothing is sent')
    W.click('Save##gwsave1')
    check(W.said('gearwhen', from) == 0 and W.text('Actions, row 4: choose when.'), 'not filled in: said which row, nothing sent')
    W.openCombo = '##gwa1_4'; W.frame()
    local all = table.concat(W.offered, '|')
    check(all:find('All spells##gwa1_4ma', 1, true) and all:find('Waltzes', 1, true) and all:find('Savage Blade', 1, true) and not all:find('In a fight', 1, true) and not all:find('Refresh', 1, true), 'the list: spells, abilities, weapon skills; no mode, no status')
    check(W.text('Spells by kind') and W.text('Spell families') and W.text('Abilities'), 'under headings')
    W.inputs['##gwa1_4find'] = 'cure'; W.frame(); W.frame()
    local found = {}
    for _, o in ipairs(W.offered) do if o:find('##gwa1_4', 1, true) then found[#found + 1] = o:match('^(.-)##') end end
    check(table.concat(found, ',') == 'Cure (all tiers),Cure,Cure IV', 'searched: ' .. table.concat(found, ','))
    W.inputs['##gwa1_4find'] = nil; W.pick = 'Cure IV'; W.frame(); W.openCombo, W.pick = nil, nil; W.frame()
    check(W.combos['##gwa1_4'] == 'Cure IV', 'picked')
    W.openCombo = '##gwa1_4'; W.frame(); W.frame()
    check(table.concat(W.offered, '|'):find('Fire IV', 1, true) ~= nil, 'opened again: the search is empty')
    W.openCombo = nil; W.frame()
    choose(W, 'gwa1_4p', 'Fast Cast')
    choose(W, 'gwa1_4', 'Provoke')
    check(W.combos['##gwa1_4p'] == nil, 'changed to an ability: no Precast')
    choose(W, 'gwa1_4m', 'TP')
    from = #W.sent + 1
    W.click('Save##gwsave1')
    check(W.said('/say !squad gearwhen 1 save 1 8 midle;0;1;/mfight;0;2;/mrest;0;1;/ma;3;0;/sk33;0;5;/ws42;0;2; WAR', from) == 1, 'Save: several rows a line: ' .. tostring(W.sent[from]))
    check(W.said('/say !squad gearwhen 1 save 7 8 ja35;0;2;/sk33;0;5;mpb50 WAR', from) == 1, 'and the rest: ' .. tostring(W.sent[from + 1]))
    check(W.text('Saving...') and not W.button('Save##gwsave1'), 'waits for the answer')
    rows(W, { 'midle;0;1;', 'mfight;0;2;', 'mrest;0;1;', 'ma;3;0;', 'sk33;0;5;', 'ws42;0;2;', 'ja35;0;2;', 'sk33;0;5;mpb50' })
    check(W.text('Saved: when to wear, for every WAR of yours.') and not W.button('Save##gwsave1') and not W.text('unsaved changes') and W.combos['##gwa1_4'] == 'Provoke', 'answered: saved')
    W.click('x##gwa1_1x')
    check(W.combos['##gwa1_1'] == 'Healing magic' and W.text('WAR: unsaved changes'), 'x takes the row away')
    W.click('Undo all##gwundo1')
    check(W.combos['##gwa1_1'] == 'All spells' and not W.text('unsaved changes'), 'Undo all: the saved list again')
    W.close()
end

section('extra rules')
do
    local W = ready({ 'ws42;0;2;and(nm,or(mpb50,night))', 'future9;1;2;x', 'ma;3;4;night' })
    check(W.combos['##gwe1_1c'] == 'and(nm, or(mpb50, night))' and W.text('A row this menu does not know'), 'several conditions, and a row of a later version: shown')
    W.click('+ Add a rule##gwadde1')
    W.openCombo = '##gwe1_4'; W.frame()
    check(table.concat(W.offered, '|'):find('In a fight', 1, true) ~= nil, 'the modes can have an extra rule')
    W.pick = 'In a fight'; W.frame(); W.openCombo, W.pick = nil, nil; W.frame()
    choose(W, 'gwe1_4c', 'Weather')
    check(W.combos['##gwe1_4c'] == 'It is night', 'a mode has no element: that condition cannot be picked')
    choose(W, 'gwe1_4c', 'MP below')
    choose(W, 'gwe1_4cv', '75%')
    choose(W, 'gwe1_4c', 'HP below')
    check(W.combos['##gwe1_4cv'] == '75%', 'the number stays from MP to HP')
    choose(W, 'gwe1_4c', 'TP at least')
    check(W.combos['##gwe1_4cv'] == '1000', 'TP has its own numbers: ' .. tostring(W.combos['##gwe1_4cv']))
    choose(W, 'gwe1_4c', 'Has the status')
    local from = #W.sent + 1
    W.click('Save##gwsave1')
    check(W.text('Extra rules, row 4: choose what to wear.') ~= nil, 'no set: said so')
    choose(W, 'gwe1_4m', 'Idle')
    W.click('Save##gwsave1')
    check(W.text('Extra rules, row 4: choose the status.') and W.said('gearwhen', from) == 0, 'no status: said so')
    choose(W, 'gwe1_4cv', 'Refresh')
    W.click('Save##gwsave1')
    local sent = table.concat(W.sent, ' ', from)
    check(sent:find('ws42;0;2;and(nm,or(mpb50,night))/future9;1;2;x/ma;3;4;night', 1, true) and sent:find('mfight;0;1;st43 WAR', 1, true), 'what this menu does not change goes back as it was: ' .. sent)
    W.close()
    W = ready({ 'sk33;0;5;wd' })
    choose(W, 'gwe1_1', 'Provoke')
    from = #W.sent + 1
    W.click('Save##gwsave1')
    check(W.text('only a spell can fit the weather or the day') and W.said('gearwhen', from) == 0, 'a weather rule turned into an ability: said, not sent')
    W.close()
end

section('(1.98) rows for one mate')
do
    local W = ready({ 'midle;0;1;', 'mfight;0;2;', 'ma;3;4;', 'sk33;0;5;mpb50', 'mfight;0;4;;31', 'sp4;0;5;;77' })
    check(not W.button('Every WAR##gwevery1'), 'a server that does not say the card: only the shared rows')
    W.line('squadpanel:gwm|1|31'); W.frame()
    check(W.button('Every WAR##gwevery1') and W.button('Only Mate1 (1)##gwonly1'), 'the two views, and how many rows of its own it has')
    check(W.combos['##gwmfight1'] == 'TP' and W.combos['##gwa1_1'] == 'All spells' and not W.combos['##gwa1_2'], 'the shared view: no other mate\'s rows')
    W.click('Only Mate1 (1)##gwonly1'); W.frame()
    check(W.combos['##gwmfight1'] == 'Cure' and W.combos['##gwmidle1'] == 'Same as every WAR' and not W.combos['##gwa1_1'] and not W.combos['##gwe1_1'], 'its own rows only')
    check(W.text('Already for every WAR:') and W.text('All spells: Precast Fast Cast, Midcast Cure') and W.text('Healing magic, MP below 50%: Midcast Nuke'), 'and what it has from the shared ones, in words')
    W.click('+ Add a row##gwadd1'); choose(W, 'gwa1_1', 'Cure IV'); choose(W, 'gwa1_1m', 'Idle')
    local from = #W.sent + 1
    W.click('Save##gwsave1')
    local sent = table.concat(W.sent, ' ', from)
    check(sent:find('midle;0;1;/mfight;0;2;/ma;3;4;/sk33;0;5;mpb50/mfight;0;4;;31', 1, true) and sent:find('sp4;0;1;;31', 1, true) and sent:find('sp4;0;5;;77', 1, true), 'Save: the whole list, the other mate\'s row too: ' .. sent)
    rows(W, { 'midle;0;1;', 'mfight;0;2;', 'ma;3;4;', 'sk33;0;5;mpb50', 'mfight;0;4;;31', 'sp4;0;1;;31', 'sp4;0;5;;77' })
    check(W.text('Saved: when to wear') and W.button('Only Mate1 (2)##gwonly1') and not W.text('unsaved changes'), 'saved')
    W.click('+ Add a row##gwadd1')
    W.click('Save##gwsave1')
    check(W.text('Rows for one mate: Actions, row 2: choose when.'), 'not filled in: said whose row')
    W.click('Undo all##gwundo1')
    W.click('Every WAR##gwevery1'); W.frame()
    check(W.combos['##gwmfight1'] == 'TP' and W.combos['##gwmrest1'] == 'No change', 'back to the shared rows')
    W.close()
end

section('(1.98) the new conditions, and two on a rule')
do
    local W = ready({ 'mfight;0;5;hrb85', 'sk33;0;4;and(lva3,mpb50)' })
    check(W.combos['##gwe1_1c'] == 'Hit rate below' and W.combos['##gwe1_1cv'] == '85%' and W.button('+ and##gwe1_1and'), 'a hit rate')
    check(W.combos['##gwe1_2c'] == 'Enemy above its level by' and W.combos['##gwe1_2cv'] == '3' and W.combos['##gwe1_2d'] == 'MP below' and W.combos['##gwe1_2dv'] == '50%', 'two conditions, each on its own line')
    W.click('+ and##gwe1_1and'); W.frame()
    check(W.combos['##gwe1_1d'] == 'It is night' and not W.button('+ and##gwe1_1and'), '+ and: a second one')
    choose(W, 'gwe1_1d', 'Support job is')
    check(W.combos['##gwe1_1dv'] == 'NIN', 'a support job by name')
    choose(W, 'gwe1_1dv', 'WAR')
    choose(W, 'gwe1_1c', 'Enemy above')
    check(W.combos['##gwe1_1cv'] == '3', 'from percent to levels: its own first number: ' .. tostring(W.combos['##gwe1_1cv']))
    choose(W, 'gwe1_1c', 'An enemy is attacking it')
    choose(W, 'gwe1_2c', 'Hit rate below')
    check(W.combos['##gwe1_2c'] == 'Enemy above its level by', 'no hit rate for a spell')
    W.click('x##gwe1_2dx'); W.frame()
    check(not W.combos['##gwe1_2d'] and W.button('+ and##gwe1_2and'), 'the second one taken away')
    local from = #W.sent + 1
    W.click('Save##gwsave1')
    check(W.said('mfight;0;5;and(hate,sj1)/sk33;0;4;lva3 WAR', from) == 1, 'saved as the server writes them: ' .. tostring(W.sent[from]))
    W.close()
    W = ready({ 'sk33;0;5;mrb70', 'mfight;0;4;night' })
    check(W.combos['##gwe1_1c'] == 'Magic hit rate below' and W.combos['##gwe1_1cv'] == '70%', '(1.99) a magic hit rate')
    choose(W, 'gwe1_2c', 'Magic hit rate')
    check(W.combos['##gwe1_2c'] == 'It is night', 'none for a fight')
    choose(W, 'gwe1_1cv', '50%')
    from = #W.sent + 1
    W.click('Save##gwsave1')
    check(W.said('sk33;0;5;mrb50/mfight;0;4;night WAR', from) == 1, 'saved: ' .. tostring(W.sent[from]))
    W.close()
    W = ready({ 'sk33;0;5;mrb70' })
    choose(W, 'gwe1_1', 'Provoke')
    from = #W.sent + 1
    W.click('Save##gwsave1')
    check(W.text('the magic hit rate is only for spells') and W.said('gearwhen', from) == 0, 'a spell rule turned into an ability: said, not sent')
    W.close()
    W = ready({ 'ws42;0;5;hrb85' })
    choose(W, 'gwe1_1', 'Healing magic')
    W.click('Save##gwsave1')
    check(W.text('the hit rate is only for a fight') ~= nil, 'a hit rate rule turned into a spell: said, not sent')
    W.close()
end

section('(1.98) Gear sets: wear it until I say stop')
do
    local W = ready()
    W.click('Gear sets##gvsets1')
    check(not W.button('Only Mate1##gwearone1'), 'a server that does not say what is worn: no such buttons')
    W.line('squadpanel:gsw|1|0|0'); sets(W)
    check(W.button('Whole squad: wear "Idle"##gwearall1') and W.button('Only Mate1##gwearone1') and not W.button('Mate1: normal gear##gwornone1'), 'nothing on: the two buttons')
    local from = #W.sent + 1
    W.click('Whole squad: wear "Idle"##gwearall1')
    check(W.said('/say !squad gearset all wearp Idle', from) == 1 and W.said('/say !squad gearset 1 list', from) == 1, 'the whole squad, and the list again')
    W.line('squadpanel:gswt|Wearing "Idle": Mate1, Mate2'); W.line('squadpanel:gswt|No gear set "Idle": Mate3 (THF)'); W.line('squadpanel:gsw|1|1|2'); sets(W)
    check(W.text('Wearing "Idle": Mate1, Mate2') and W.text('Mate3 (THF)') and W.text('Mate1 wears "Idle" until you take it off'), 'what the server said, and what is on')
    W.click(TAB); W.frame()
    check(W.button('Mate1: normal gear##gwornone1') and W.button('Whole squad: normal gear (2)##gwornall1'), 'on the other tab too')
    from = #W.sent + 1
    W.click('Mate1: normal gear##gwornone1')
    check(W.said('/say !squad gearset 1 wearp off', from) == 1, 'off, this mate')
    W.line('squadpanel:gsw|1|0|1'); sets(W)
    check(not W.button('Mate1: normal gear##gwornone1') and W.button('Whole squad: normal gear (1)##gwornall1'), 'another mate still has one on')
    W.click('Whole squad: normal gear (1)##gwornall1')
    check(W.said('/say !squad gearset all wearp off', from) == 1, 'off, the whole squad')
    W.close()
end

section('the server says no, or nothing; the last row')
do
    local W = ready()
    choose(W, 'gwmrest1', 'Idle')
    W.click('Save##gwsave1')
    rows(W, LIST, 'Row 3: there is no gear set number 1. Nothing was changed.')
    check(W.text('Row 3: there is no gear set number 1.') and W.button('Save##gwsave1') and W.combos['##gwmrest1'] == 'Idle', 'refused: the reason, and the change is still here')
    W.click('Save##gwsave1')
    for _ = 1, 12 do W.frame(2.5) end
    check(W.text('No answer from the server to the last Save') and W.button('Save##gwsave1') and W.combos['##gwmrest1'] == 'Idle', 'no answer: said, the change is still here')
    W.click('Save##gwsave1')
    choose(W, 'gwmidle1', 'Cure')
    rows(W, { 'midle;0;1;', 'mfight;0;2;', 'mrest;0;1;', 'ma;3;0;', 'sk33;0;4;', 'ws42;0;2;', 'sk33;0;5;mpb50' })
    check(W.combos['##gwmidle1'] == 'Cure' and W.button('Save##gwsave1'), 'changed again while it was on its way: that change stays')
    W.click('Save##gwsave1')
    rows(W, LIST, 'Mate1 is WHM now: the list for WAR was not saved.', 'WHM')
    check(W.text('the list for WAR was not saved') and W.button('Save##gwsave1'), 'the mate changed jobs: the answer comes under its new job, the Save is over')
    W.close()

    W = ready({ 'midle;0;1;' })
    choose(W, 'gwmidle1', 'No change')
    local from = #W.sent + 1
    W.click('Save##gwsave1')
    check(W.said('/say !squad gearwhen 1 save 0 0 - WAR', from) == 1, 'nothing left: the list is emptied')
    rows(W, {})
    check(W.text('Saved: when to wear') and W.text('Nothing is saved here yet'), 'saved')
    W.line('squadpanel:gw|1|1|midle;0;1;'); W.line('squadpanel:gwe|1|2|60|WAR|-'); W.frame()
    check(W.combos['##gwmidle1'] == 'No change', 'an answer that lost a line changes nothing')
    from = #W.sent + 1
    for _ = 1, 5 do W.frame(2.5) end
    check(W.said('gearwhen 1 list', from) >= 1, 'and is asked for again')
    W.line('squadpanel:gwe|1|0|0|WAR|This server does not keep this list yet (it needs the updated map server).'); W.frame()
    check(W.text('needs the updated map server') and not W.button('+ Add a row'), 'a map server without the list: said, nothing to change')
    W.close()
end

section('closing with unsaved changes asks')
do
    local W = ready()
    local im = package.loaded.imgui
    local realBegin = im.Begin
    local function closeProfile()
        im.Begin = function(title, isOpen, flags)
            if title == 'Profile###sm_sheet' and type(isOpen) == 'table' then isOpen[1] = false end
            return realBegin(title, isOpen, flags)
        end
        W.frame(); im.Begin = realBegin; W.frame()
    end
    choose(W, 'gwmrest1', 'Idle')
    closeProfile()
    check(W.text('1 unsaved gear change.') and W.text('When to wear: WAR.') and W.button('Save and close##gdcsave'), 'the window stays and asks')
    local from = #W.sent + 1
    W.click('Save and close##gdcsave')
    check(W.said('gearwhen 1 save 1 7', from) == 1 and W.button('##sheettabstats'), 'Save and close: sent, waits')
    rows(W, { 'midle;0;1;', 'mfight;0;2;', 'mrest;0;1;', 'ma;3;0;', 'sk33;0;4;', 'ws42;0;2;', 'sk33;0;5;mpb50' }); W.frame()
    check(not W.button('##sheettabstats'), 'answered: closed')
    W.command('/sq gear 1'); W.frame(); LIB.feedSheet(W, 1, { slotLine = true }); W.frame(); W.frame()
    W.click('+ Add a row##gwadd1')
    closeProfile()
    W.click('Save and close##gdcsave')
    check(W.button('##sheettabstats') and W.text('choose when.'), 'a row that is not filled in: the window stays and says so')
    closeProfile()
    from = #W.sent + 1
    W.click('Close without saving##gdcdrop')
    check(not W.button('##sheettabstats') and W.said('gearwhen 1 save', from) == 0, 'Close without saving')
    W.close()
end

section('it fits')
do
    for _, w in ipairs({ 540, 620, 800 }) do
        local W = ready({ 'midle;0;1;', 'ma;3;4;', 'ws42;0;2;', 'sk33;0;5;mpb50', 'mfight;0;5;tpa1000', 'ma;0;4;wd', 'ma;0;4;and(st43,lva3)', 'mfight;0;5;;31', 'ma;0;4;night;31' })
        W.line('squadpanel:gwm|1|31'); W.line('squadpanel:gsw|1|2|3'); sets(W)
        W.width = w; W.frame(); W.frame()
        local over = {}
        for _, o in ipairs(W.over) do if o:find('gw', 1, true) then over[#over + 1] = o end end
        check(#over == 0, 'a window ' .. w .. ' wide: ' .. table.concat(over, '; '))
        W.click('Only Mate1 (2)##gwonly1'); W.frame(); W.frame()
        W.click('Gear sets##gvsets1'); W.frame(); W.frame()
        over = {}
        for _, o in ipairs(W.over) do if o:find('gw', 1, true) then over[#over + 1] = o end end
        check(#over == 0, 'its own rows and the Gear sets tab, ' .. w .. ' wide: ' .. table.concat(over, '; '))
        W.click(TAB); W.click('Every WAR##gwevery1'); W.frame()
        local edge = {}
        for _, e in ipairs(W.at) do if e.label:find('^x##gw') then edge[e.x] = true end end
        local n = 0; for _ in pairs(edge) do n = n + 1 end
        check(n <= 3, 'the x buttons stand under each other in each part')
        W.openCombo = '##gwa1_1'; W.frame(); W.openCombo = nil; W.frame()
        W.close()
    end
end

if SERVER then
    section('with the server\'s own files')
    local DB = {}
    local keepXi, keepPath = rawget(_G, 'xi'), package.path
    xi = { magic = { spell = { CURE = 1, CURE_IV = 4, FIRE_IV = 147 }, spellFamily = { CURE = 1, FIRE = 30 } }, jobAbility = { PROVOKE = 35 }, weaponskill = { SAVAGE_BLADE = 42 },
        effect = { REFRESH = 43 }, v2 = {}, gambitsEditor = { mateSpells = function() return { 'CURE:3', 'CURE_IV:48' }, { 'FIRE_IV:73' } end, mateAbilities = function() return { 'PROVOKE:5' } end } }
    function GetSpell(id) local s = ({ [1] = { 33, 7, 1 }, [4] = { 33, 7, 1 }, [147] = { 36, 1, 30 } })[id]; return { getSkillType = function() return s[1] end, getElement = function() return s[2] end, getSpellFamily = function() return s[3] end } end
    function GetSquadGearWhen() local o = {} for i, t in ipairs(DB) do o[i] = t end return o end
    function SaveSquadGearWhen(_, _, list) DB = list return true end
    function GetSquadWeaponSkillIds() return { { id = 42, name = 'Savage Blade' } } end
    package.path = SERVER .. '/?.lua;' .. package.path
    package.loaded['modules/custom/lua/squad_gearsets'] = { list = function() local o = {} for i, s in ipairs(SETS) do o[i] = { no = s[1], name = s[2] } end return o end }
    local U = dofile(SERVER .. '/modules/custom/lua/squad_gearwhen_ui.lua')
    local W = open('squadpanel:cap4|gearwhen1')
    local me = { getID = function() return 7 end }
    local heard = 1
    -- every gearwhen line the menu sent goes to the server's command, and its answers come back
    local function serve()
        for _ = 1, 30 do
            while W.sent[heard] do
                local words = {}
                for w in W.sent[heard]:gmatch('%S+') do words[#words + 1] = w end
                heard = heard + 1
                if words[2] == '!squad' and words[3] == 'gearwhen' then
                    local args = {}
                    for i = 5, #words do args[#args + 1] = words[i] end
                    U.command(me, { id = 1, slot = 1, name = 'Mate1', mjob = 1, sjob = 2 }, args, { say = function(_, t) check(#t < 150, 'a line under 150 bytes'); W.line(t) end, jobNames = { 'WAR', 'MNK' }, mateBody = function() return me end })
                end
            end
            W.frame(2.5)
        end
    end
    W.click(TAB); sets(W); serve()
    choose(W, 'gwmfight1', 'TP')
    for i = 1, 20 do W.click('+ Add a row##gwadd1', 0); choose(W, 'gwa1_' .. i, i % 2 == 0 and 'Fire IV' or 'Savage Blade'); choose(W, 'gwa1_' .. i .. 'm', 'Nuke') end
    W.click('Only Mate1##gwonly1'); choose(W, 'gwmrest1', 'Idle'); W.click('Every WAR##gwevery1')
    W.click('+ Add a rule##gwadde1'); choose(W, 'gwe1_1', 'Healing magic'); choose(W, 'gwe1_1m', 'Cure'); choose(W, 'gwe1_1c', 'Has the status'); choose(W, 'gwe1_1cv', 'Refresh')
    W.click('Save##gwsave1', 0); serve()
    check(#DB == 23 and DB[1] == 'mfight;0;2;' and DB[3] == 'sp147;0;5;' and DB[22] == 'sk33;0;4;st43' and DB[23] == 'mrest;0;1;;1', 'made in the menu, kept by the server: ' .. #DB .. ' ' .. tostring(DB[22]))
    check(not W.text('unsaved changes') and not W.button('Save##gwsave1') and W.combos['##gwa1_20'] == 'Fire IV', 'and the menu knows it is saved')
    for i = 1, 21 do W.click('x##gw' .. (i <= 20 and 'a' or 'e') .. '1_1x', 0); W.frame() end
    choose(W, 'gwmfight1', 'No change')
    W.click('Only Mate1 (1)##gwonly1'); choose(W, 'gwmrest1', 'Same as every WAR')
    W.click('Save##gwsave1', 0); serve()
    check(#DB == 0 and not W.button('Save##gwsave1'), 'and emptied again')
    W.close()
    xi, package.path = keepXi, keepPath
end

failed = failed + STRICT_DONE()   -- what the strict ImGui watcher found (imstrict.lua)
io.write(string.format('\npassed %d, failed %d\n', passed, failed))
os.exit(failed == 0 and 0 or 1)
