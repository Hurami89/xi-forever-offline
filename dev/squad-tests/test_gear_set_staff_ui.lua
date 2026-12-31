-- The Gear sets tab's box "Use the matching elemental staff" (servermenu 1.95, 2026-12-31, Discord squad-suggestions):
-- one box per gear set, off unless the server says it is on (the gstaff| line), shown only for a server that says
-- gsstaff1, and a press sends "!squad gearset <mate> staff <no> on|off".
-- SIMULATION: the real servermenu.lua with stand-ins (test_squad_menu_ui.lua). Not a gameplay test.
--   luajit test_gear_set_staff_ui.lua
local HERE = (arg and arg[0] and arg[0]:match('^(.*)[/\\][^/\\]*$')) or '.'
rawset(_G, 'SQUAD_MENU_UI_LIB', true)
arg = { [0] = HERE .. '/test_squad_menu_ui.lua' }
local LIB = assert(loadfile(HERE .. '/test_squad_menu_ui.lua'))()
local passed, failed = 0, 0
local function check(c, label) if c then passed = passed + 1 else failed = failed + 1 io.write('FAIL: ', tostring(label), '\n') end end
local function section(n) io.write('\n== ', n, '\n') end
local D = dofile(HERE .. '/../../addons-src/servermenu/gear_draft.lua')

local BOX = 'Use the matching elemental staff'
local OFF = 'Off: the set\'s own Main is used for every spell.'
local ON = 'On: for each spell the mate takes the staff of the spell\'s element from its bag, the better one first. '
    .. 'Without one, the set\'s own Main. A staff takes the Sub off, and changing weapons resets TP. '
    .. 'Never with Lock weapons, never for a weapon skill.'

-- a world with the Gear sets tab of mate 1 open. caps: more capability lines; checkbox: the ImGui has a Checkbox
local function open(caps, checkbox)
    local W = LIB.world()
    local im = package.loaded.imgui
    im.InputTextWithHint = function(id, _, buf, size) return im.InputText(id, buf, size) end
    W.boxes = {}
    if checkbox then
        im.Checkbox = function(label, t)
            W.boxes[label] = t[1] == true
            if W.clicks[label] then W.clicks[label] = nil; t[1] = not t[1]; return true end
            return false
        end
    else
        im.Checkbox = false   -- (not a function: the menu's has('Checkbox') says no)
    end
    local extra = { 'squadpanel:cap3|perjob,gearsave1,gearsets1' }
    for _, l in ipairs(caps or {}) do extra[#extra + 1] = l end
    W.command('/menu squad'); W.frame()
    LIB.feed(W, { extra = extra }); W.frame()
    W.command('/sq gear 1'); W.frame()
    LIB.feedSheet(W, 1, { slotLine = true }); W.frame(); W.frame()
    W.click('Gear sets##gvsets1')
    return W
end
local function listSets(W, sets, lock)
    for _, s in ipairs(sets) do
        local parts = {}
        for _, p in ipairs(s.pieces or {}) do parts[#parts + 1] = D.piece(p[1], p[2]) end
        W.line(string.format('squadpanel:gst|1|%d|%s|%s', s.no, s.name, table.concat(parts)))
        if s.staff then W.line(string.format('squadpanel:gstaff|1|%d|1', s.no)) end
        W.line(string.format('squadpanel:gsf|1|%d|%d|%d|%s', s.no, #parts, #parts, '-'))
    end
    W.line(string.format('squadpanel:gste|1|%d|16|%d|WAR|-', #sets, lock and 1 or 0))
    W.frame(); W.frame()
end
-- every text drawn this frame, as one string (a wrapped text is drawn line by line)
local function allText(W)
    local out = {}
    for _, e in ipairs(W.texts) do out[#out + 1] = e.text end
    return (table.concat(out, ' '):gsub('%s+', ' '))
end
local function shows(W, text) return allText(W):find((text:gsub('%s+', ' ')), 1, true) ~= nil end
local LABEL = BOX .. '##gsetstaff1'

section('the words are the mockup\'s')
do
    local W = open({ 'squadpanel:cap4|gsstaff1' }, true)
    listSets(W, { { no = 1, name = 'Nuke', pieces = { { 0, 17100 } } } })
    check(W.boxes[LABEL] == false, 'the box is there, under its name, off: ' .. tostring(W.boxes[LABEL]))
    check(shows(W, OFF), 'off: its help text, word for word')
    check(not shows(W, 'On: for each spell'), 'and not the other one')
    listSets(W, { { no = 1, name = 'Nuke', pieces = { { 0, 17100 } }, staff = true } })
    check(W.boxes[LABEL] == true, 'the server says it is on: ticked')
    check(shows(W, ON), 'on: its help text, word for word')
    check(not allText(W):find('XITrove', 1, true), 'the tab never says XITrove')
    W.close()
end

section('a press sends the set\'s number and on or off')
do
    local W = open({ 'squadpanel:cap4|gsstaff1' }, true)
    listSets(W, { { no = 1, name = 'Nuke' }, { no = 4, name = 'Heal', staff = true } })
    local from = #W.sent + 1
    W.click(LABEL)
    check(W.said('/say !squad gearset 1 staff 1 on', from) == 1, 'off -> on, for the set shown: ' .. tostring(W.sent[#W.sent]))
    check(W.boxes[LABEL] == true and shows(W, 'On: for each spell'), 'shown as on at once')
    listSets(W, { { no = 1, name = 'Nuke', staff = true }, { no = 4, name = 'Heal', staff = true } })
    check(W.boxes[LABEL] == true, 'and the server\'s list keeps it on')
    from = #W.sent + 1
    W.click(LABEL)
    check(W.said('/say !squad gearset 1 staff 1 off', from) == 1, 'on -> off: ' .. tostring(W.sent[#W.sent]))
    listSets(W, { { no = 1, name = 'Nuke' }, { no = 4, name = 'Heal', staff = true } })
    check(W.boxes[LABEL] == false and shows(W, OFF), 'a list without the line for that set: off')
    -- the other set has its own
    W.openCombo, W.pick = '##gsetpick1', 'Heal'; W.frame(); W.openCombo, W.pick = nil, nil; W.frame()
    check(W.combos['##gsetpick1'] == 'Heal' and W.boxes[LABEL] == true, 'each set has its own box: the other one is on')
    from = #W.sent + 1
    W.click(LABEL)
    check(W.said('/say !squad gearset 1 staff 4 off', from) == 1, 'by that set\'s own number: ' .. tostring(W.sent[#W.sent]))
    W.close()
end

section('Lock weapons')
do
    local W = open({ 'squadpanel:cap4|gsstaff1' }, true)
    listSets(W, { { no = 1, name = 'Nuke', staff = true } }, true)
    check(W.boxes[LABEL] == true and shows(W, 'Never with Lock weapons'), 'the box stays as it is (the set is the job\'s, the lock is this mate\'s), and the text says it')
    W.close()
end

section('an older server, an older ImGui')
do
    local W = open(nil, true)
    listSets(W, { { no = 1, name = 'Nuke', pieces = { { 0, 17100 } } } })
    check(W.boxes[LABEL] == nil and not shows(W, 'Off: the set') and not W.button('gsetstaff1'), 'a server without gsstaff1: no box, no text')
    check(W.combos['##gsetpick1'] == 'Nuke' and W.button('Try on##gsettry1') ~= nil, 'the rest of the tab is as it was')
    W.close()

    W = open({ 'squadpanel:cap4|gsstaff1' }, false)
    listSets(W, { { no = 1, name = 'Nuke' } })
    check(W.button('[ ] ' .. BOX) ~= nil, 'an ImGui without a Checkbox: a button that shows the state')
    local from = #W.sent + 1
    W.click('[ ] ' .. LABEL)
    check(W.said('/say !squad gearset 1 staff 1 on', from) == 1, 'and it sends the same: ' .. tostring(W.sent[#W.sent]))
    listSets(W, { { no = 1, name = 'Nuke', staff = true } })
    check(W.button('[x] ' .. BOX) ~= nil, 'shown as on')
    W.close()
end

section('a set without the line is off, whatever was shown before')
do
    local W = open({ 'squadpanel:cap4|gsstaff1' }, true)
    listSets(W, { { no = 1, name = 'Nuke', staff = true } })
    listSets(W, { { no = 1, name = 'Nuke' } })
    check(W.boxes[LABEL] == false, 'the list is taken as it comes')
    W.line('squadpanel:gstaff|1|9|1'); W.frame()
    check(W.boxes[LABEL] == false, 'a line for a set that is not in the list changes nothing')
    W.close()
end

failed = failed + STRICT_DONE()   -- what the strict ImGui watcher found (imstrict.lua)
io.write(string.format('\npassed %d, failed %d\n', passed, failed))
os.exit(failed == 0 and 0 or 1)
