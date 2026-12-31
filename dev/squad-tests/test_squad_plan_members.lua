-- Plan > Members and Plan > Roles of the new Squads menu (servermenu 1.82d, squadplan_members.lua, squadplan_roles.lua and
-- the click menus in squadally.lua; PROTOCOL-plans1.md 4.2, 4.5, 5.2, 5.5). SIMULATION: the real servermenu.lua,
-- squadplan.lua and the part files with the stand-ins of test_squad_menu_ui.lua and the stand-in server plan_standin.lua.
-- Not a gameplay test; nothing is written outside a temporary folder.
--   luajit test_squad_plan_members.lua        (from this folder)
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
local function lastSaid(W, needle) for i = #W.sent, 1, -1 do if has(W.sent[i], needle) then return W.sent[i] end end end
local function anyText(W, needle) return W.text(needle) ~= nil end
local function anyTip(W, needle) for _, t in ipairs(W.tips) do if has(t, needle) then return true end end return false end

-- a world on the Members part with pop-ups and tick boxes the test can open and click
local function open(scenario, opts)
    local W = LIB.world()
    local im = package.loaded['imgui']
    W.popupOpen, W.opened = {}, {}
    im.OpenPopup = function(id) W.opened[id] = true end
    im.BeginPopup = function(id) return W.popupOpen[id] == true end
    im.EndPopup = function() end
    im.CloseCurrentPopup = function() W.closed = (W.closed or 0) + 1 end
    im.Checkbox = function(label, box)
        W.boxes = W.boxes or {}; W.boxes[label] = box[1]
        if W.checkOn and label:sub(-#W.checkOn) == W.checkOn then W.checkOn = nil; box[1] = not box[1]; return true end
        return false
    end
    W.command('/menu squad'); W.frame()
    local srv = SI.attach(W, scenario or 'formed', opts)
    W.frame()
    W.command('/menu plan ' .. ((opts and opts.part) or 'members'))
    srv.frames(6)
    return W, srv, package.loaded['squadplan']
end

-- the controls a row draws, by id suffix
local function pick(W, srv, combo, item) W.openCombo, W.pick = combo, item; W.frame(); W.openCombo, W.pick = nil, nil; srv.frames(3) end

section('Members: the files are loaded and register with plans1')
do
    local W, srv, plan = open('formed')
    check(#plan.loadErrors == 0, 'no load errors: ' .. table.concat(plan.loadErrors, ' / '))
    check(plan.members ~= nil and plan.roles ~= nil, 'squadplan_members.lua and squadplan_roles.lua registered')
    check(not W.text('Members: this part is not in this kit yet.'), 'the Members part is drawn (no placeholder)')
    W.close()
end

section('Members: the 17-member table from the stand-in\'s lines')
do
    local W, srv, plan = open('formed')
    local t = W.tables['##k3members']
    check(t ~= nil and #t.cols == 7 and t.freeze and t.freeze[1] == 1 and t.freeze[2] == 1, 'one table, 7 columns, the name column and the heading kept in view')
    check(table.concat(W.headers, ',') == 'Member,Job,Gambit,Range,Attack,Position,', '(1.83b) the heading, no Rest in fights column: ' .. table.concat(W.headers, ','))
    -- (1.83p) at 620 the Gambit and Position dropdowns give; Range and Attack stay as wide as their widest choice
    local fits = true
    for _, f in ipairs({ { 'range', 'WHM' }, { 'attack', 'BLM' } }) do
        local labels, _, items = plan.members.choices(f[1], f[2])
        if (plan.members.cellW[f[1]] or 0) < plan.style.comboNeed(items, labels) then fits = false end
    end
    check(fits, 'Range and Attack are as wide as their widest choice: ' .. plan.members.cellW.range .. ', ' .. plan.members.cellW.attack)
    W.command('/menu plan members'); W.frame()
    check(plan.minWidth() == 640, '(1.83p) the window\'s minimum is the same on Plan > Members as elsewhere: ' .. tostring(plan.minWidth()))
    check(W.pushed['vImGuiStyleVar_CellPadding'] == nil or (W.pushed['vImGuiStyleVar_CellPadding'][1] == 6 and W.pushed['vImGuiStyleVar_CellPadding'][2] == 4),
          '(1.83g) cell padding 6 x 4 where the binding has it')
    -- 3 headings + you + 17 members + an Add row for party 1 (5 of 5 in pt1: full) ... count rows
    check(t.rows == 3 + 18 + 2, 'rows: 3 party headings, you and 17 members, and (1.83g) a spacer above parties 2 and 3: ' .. t.rows)
    for _, name in ipairs({ 'Oriel', 'Mira', 'Koten', 'Wabu', 'Hana', 'Paku', 'Zed', 'Lyss', 'Tarn', 'Quill', 'Abigailfortunat',
                            'Brakk', 'Sena', 'Vey', 'Orrin', 'Ilse', 'Maximilianusxxx' }) do
        if not W.selFlags[name .. '##k3sel' .. name] then check(false, 'row for ' .. name) end
    end
    check(W.selFlags['Testcharone##k3selTestcharone'] == nil and anyText(W, 'Testcharone') and anyText(W, 'RDM75 / WHM37'),
          'you: a first line in party 1 with your main / sub, no controls')
    check(W.combos['##k3jobTestcharone'] == nil and W.button('Gambits##k3editTestcharone') and W.combos['##k3rangeTestcharone'] == nil, '(1.83p) your line: no settings, only the way to your own Gambits')
    check(W.selFlags['Mira##k3selMira'] and W.combos['##k3jobMira'] == 'WHM75 / BLM37', 'a row: the name, the Job field "WHM75 / BLM37" (1.83a: a dropdown)')
    check(W.combos['##k3gsOriel'] == 'Stock PLD' and W.button('Gambits##k3editMira'), 'the Gambit dropdown (Stock PLD) and Gambits')
    check(W.combos['##k3gsMira'] == 'My WHM', 'a set of the player, by its name: ' .. tostring(W.combos['##k3gsMira']))
    check(W.combos['##k3rangeMira'] == 'By job (15)' and W.combos['##k3attackMira'] == 'On' and W.combos['##k3posOriel'] == 'Behind enemy',
          '(1.83p) Attack shows what is in effect; a WHM\'s own Range does what no word does: By job (15)')
    check(W.combos['##k3rangeOriel'] == 'Melee' and W.combos['##k3rangeZed'] == 'By job (15)' and W.combos['##k3attackZed'] == 'Off'
          and W.combos['##k3rangeQuill'] == '12 yalms' and W.combos['##k3attackQuill'] == 'Off', '(1.83p) PLD, BLM, RNG: the job\'s own, no "(job default)"')
    for _, c in pairs(W.combos) do if has(c, 'job default') then check(false, 'job default still shown: ' .. c) end end
    check(W.combos['##k3posPaku'] == 'Away 15' and W.combos['##k3restSena'] == nil, 'a stored Away 15 shows as text (D20); no Rest column')
    check(W.button('Remove##k3outMira') and not W.button('x##k3outMira'), '(F4) the take-out button says Remove')
    check(anyText(W, ' bot ') and anyText(W, ' down '), 'the tags "bot" (Hana, Quill, Vey) and "down" (Zed)')
    check(W.combos['##k3jobTarn'] and has(W.combos['##k3jobTarn'], ' *'), 'a job change that waits for the end of a fight is marked (flag f)')
    check(W.selFlags['##k3pty1line'] and W.selFlags['##k3pty2line'] and anyText(W, 'you and 5 of 5') and anyText(W, '6 of 6'),
          'a heading row per party, with its count')
    check(anyText(W, 'at mark ledge') and anyText(W, 'waits for orders') and anyText(W, 'joins fights'), 'the heading\'s state: where, whether it joins fights')
    check(not anyText(W, 'HP') and not anyText(W, 'MP %') and not anyText(W, 'TP'), 'no HP / MP / TP')
    W.close()
end

section('Members: the top bar in the three states, and its commands')
do
    local W, srv, plan = open('party')
    check(anyText(W, 'One party: you and 4') and W.button('+ Add a second party##k3parties3') and W.button('Send all home##k3homeall'), 'one party')
    check(#W.tables['##k3members'].cols == 7 and not W.selFlags['##k3pty2line'], 'one party: only party 1')
    W.click('##k3parties3', 2)
    check(lastSaid(W, 'parties') == '/say !squad alliance parties 3', '+ Add a second party: ' .. tostring(lastSaid(W, 'parties')))
    W.click('##k3homeall', 0); W.frame()
    check(said(W, 'alliance home') == 0 and W.button('Sure?##k3homeall'), 'Send all home asks first')
    W.click('##k3homeall', 2)
    check(lastSaid(W, 'alliance home') == '/say !squad alliance home', 'then: !squad alliance home')
    check(W.button('Add a member##k3add1') and anyText(W, 'you and 4 of 5'), '(F4) party 1 with a free place: Add a member on its header')
    check(W.button('Dismiss party##k3ptyhome1') and not W.button('##k3ptyclear1') and not W.button('##k3ptyfor1'), 'party 1 in one party: only Dismiss party (and Add)')
    W.close()

    W, srv, plan = open('lined')
    check(W.button('Form the alliance##k3form') and anyText(W, 'lined up: 17 members in 3 parties') and W.button('Fill by job...##k3fill')
          and W.button('Remove parties 2 and 3##k3parties1'), 'lined up')
    check(W.look['Form the alliance##k3form'] ~= W.look['Fill by job...##k3fill'], 'Form is the primary button')
    check(anyText(W, 'not called yet'), 'parties 2 and 3: not called yet')
    W.click('##k3form', 2)
    check(lastSaid(W, 'alliance form') == '/say !squad alliance form', 'Form: !squad alliance form')
    W.click('##k3fill', 2)
    check(lastSaid(W, 'alliance fill') == '/say !squad alliance fill', 'Fill by job: !squad alliance fill')
    W.click('##k3parties1', 0); W.click('##k3parties1', 2)
    check(lastSaid(W, 'parties') == '/say !squad alliance parties 1', 'Remove parties 2 and 3 (two clicks): parties 1')
    W.close()

    W, srv, plan = open('formed')
    check(anyText(W, 'Alliance formed: you and 17') and W.button('Ready check##k3ready') and W.button('Break up##k3breakup'), 'formed')
    W.click('##k3ready', 2)
    check(lastSaid(W, 'readycheck') == '/say !p readycheck', 'Ready check: !p readycheck (F13)')
    W.click('##k3breakup', 0); W.click('##k3breakup', 2)
    check(lastSaid(W, 'breakup') == '/say !squad alliance breakup', 'Break up (two clicks)')
    -- a line-up refusal with no member: shown at the bar
    W.line('squadpanel:alno|lineup|-|-|A bot is in a battlefield.')
    W.frame()
    check(anyText(W, 'A bot is in a battlefield.'), 'a refused line-up edit says why at the bar')
    W.close()
end

section('Members: each control\'s command, shown at once, merged, refused')
do
    local W, srv, plan = open('formed')
    local from = #W.sent
    pick(W, srv, '##k3rangeMira', '20 yalms')
    check(lastSaid(W, 'plan member Mira') == '/say !squad plan member Mira range=far', 'Range: ' .. tostring(lastSaid(W, 'plan member Mira')))
    pick(W, srv, '##k3attackMira', 'Off##')
    check(lastSaid(W, 'plan member Mira') == '/say !squad plan member Mira attack=off', 'Attack')
    pick(W, srv, '##k3posMira', 'For my Trick Attack')
    check(lastSaid(W, 'plan member Mira') == '/say !squad plan member Mira pos=ta', '(F4) Position: For my Trick Attack')
    pick(W, srv, '##k3gsOriel', 'Tank set')
    check(lastSaid(W, 'plan member Oriel') == '/say !squad plan member Oriel gambit=4', 'Gambit: a set of the player: ' .. tostring(lastSaid(W, 'plan member Oriel')))
    pick(W, srv, '##k3gsMira', 'Stock WHM alliance')
    check(lastSaid(W, 'plan member Mira') == '/say !squad plan member Mira gambit=alliance', 'Gambit: Stock Alliance')
    W.frame()
    check(W.combos['##k3rangeMira'] == '20 yalms' and W.combos['##k3posMira'] == 'For my Trick Attack' and W.combos['##k3gsMira'] == 'Stock WHM alliance' and W.combos['##k3gsOriel'] == 'Tank set',
          'the row shows the server\'s answers')
    -- For my Trick Attack's tooltip, and every choice of Position, Range and Attack has one (ORDER-TERMS.md)
    W.hover = true; W.frame(); W.hover = false
    check(anyTip(W, 'your own Trick Attack'), 'For my Trick Attack says it is for the player\'s own Trick Attack')
    local missing = {}
    for _, field in ipairs({ 'range', 'attack', 'pos' }) do
        for _, job in ipairs({ 'WAR', 'WHM', 'BLM', 'RDM', 'RNG' }) do
            local labels, help, items = plan.members.choices(field, job)
            for _, v in ipairs(items) do if not labels[v] or not help[v] or help[v] == '' then missing[#missing + 1] = field .. ' ' .. v end end
        end
    end
    check(#missing == 0, '(F4) every Range, Attack and Position choice has a label and a tooltip: ' .. table.concat(missing, ', '))
    -- (1.83p) the word that is the job's own (auto stored for it), or auto as a choice of its own with a short label
    local want = { WAR = 'melee', PLD = 'melee', BLU = 'melee', COR = 'near', SMN = 'mid', WHM = 'By job (15)', BLM = 'By job (15)', RDM = '9 yalms', BRD = '14 yalms',
                   RNG = '12 yalms' }
    local wrongJob = {}
    for job, word in pairs(want) do
        local labels, _, items, own = plan.members.choices('range', job)
        if (own or labels.auto) ~= word or (own ~= nil) == (items[1] == 'auto') then wrongJob[#wrongJob + 1] = job end
    end
    check(#wrongJob == 0, '(1.83p) the job\'s own Range per job: ' .. table.concat(wrongJob, ','))
    local _, _, attack, off = plan.members.choices('attack', 'BLM')
    local _, _, _, on = plan.members.choices('attack', 'WAR')
    check(table.concat(attack, ',') == 'on,off' and off == 'off' and on == 'on', '(1.83p) Attack offers On and Off only; the job\'s own: BLM Off, WAR On')
    -- shown at once, then merged: hold the queue behind another line
    plan.say('/say !squad alliance fill')
    W.openCombo, W.pick = '##k3rangeWabu', 'Melee##'; W.frame()
    W.openCombo, W.pick = '##k3attackWabu', 'Off##'; W.frame()
    W.openCombo, W.pick = nil, nil; W.frame()
    check(W.combos['##k3rangeWabu'] == 'Melee' and W.combos['##k3attackWabu'] == 'Off', 'the new values show at once')
    check(anyText(W, '...'), 'and the row says "sending"')
    srv.frames(4)
    check(said(W, 'plan member Wabu') == 1 and lastSaid(W, 'plan member Wabu') == '/say !squad plan member Wabu range=melee attack=off',
          'two changes, one command: ' .. tostring(lastSaid(W, 'plan member Wabu')))
    -- (1.83p) picking the job's own value stores auto, so a job change follows the job; another value is stored as it is
    W.openCombo, W.pick = '##k3attackWabu', 'On##'; W.frame(); W.openCombo, W.pick = nil, nil; W.frame()
    check(W.combos['##k3attackWabu'] == 'On', 'On shows at once')
    srv.frames(6)
    check(lastSaid(W, 'plan member Wabu') == '/say !squad plan member Wabu attack=auto', 'a BRD\'s own Attack is On: On is stored as auto: ' .. tostring(lastSaid(W, 'plan member Wabu')))
    W.openCombo, W.pick = '##k3attackWabu', 'On##'; local said0 = said(W, 'plan member Wabu'); W.frame(); W.openCombo, W.pick = nil, nil; srv.frames(4)
    check(said(W, 'plan member Wabu') == said0, 'picking what is shown sends nothing')
    plan.member('Wabu', 'job', 'BLM'); srv.frames(6)
    check(plan.data.members.byName.Wabu.job == 'BLM' and W.combos['##k3attackWabu'] == 'Off', 'now a BLM: its own Attack, Off: ' .. tostring(W.combos['##k3attackWabu']))
    plan.member('Wabu', 'job', 'BRD'); srv.frames(6)
    -- refused: the old value comes back, the reason shows beside the row
    srv.refuse('member', 'Koten', 'range', 'Koten cannot stand that far as a tank.')
    W.openCombo, W.pick = '##k3rangeKoten', '20 yalms'; W.frame(); W.openCombo, W.pick = nil, nil
    for _ = 1, 12 do if said(W, 'plan member Koten') > 0 then break end; srv.frames(1, 0.5) end
    srv.frames(1, 0.1)
    W.frame()
    check(W.combos['##k3rangeKoten'] == 'Melee', 'a refusal puts the old value back: ' .. tostring(W.combos['##k3rangeKoten']))
    check(anyText(W, 'Koten: Koten cannot stand that far as a tank.') and anyText(W, ' ! '), 'its reason shows, and a mark on the row')
    W.frame(6)
    check(not anyText(W, 'cannot stand that far'), 'the reason goes after a few seconds')
    -- Gambits (1.83p): the Gambits window on that member, named so the window can say who it cannot show
    W.click('##k3editMira', 1)
    check(said(W, '/gambits show 2 Mira') == 1, 'Gambits opens the Gambits window on the member: ' .. tostring(lastSaid(W, 'gambits show')))
    W.click('##k3editQuill', 1)
    check(said(W, '/gambits show 21000010 Quill') == 1, 'a bot player: by its id')
    W.click('##k3editTestcharone', 1)
    check(said(W, '/gambits show 99 you') == 1, 'you: 99')
    -- a bot player of the plan that is not with you: the server does not list its rules
    plan.data.members.byName.Quill.where = 'home'; W.hover = true; W.frame(); W.hover = false
    local sentG, whyG = said(W, '/gambits show 21000010'), anyTip(W, 'Invite it first: its Gambits can be edited while it is with you.')
    W.click('##k3editQuill', 1)
    check(said(W, '/gambits show 21000010') == sentG and whyG, 'a bot player that is away: greyed, with the reason')
    plan.data.members.byName.Quill.where = nil
    -- and in the member's click menu
    W.popupOpen['##k3memMira'] = true; W.frame(); W.click('##k3memgambitsMira', 1); W.popupOpen['##k3memMira'] = nil
    check(said(W, '/gambits show 2 Mira') == 2, 'the click menu has it too')
    -- take out (two clicks)
    W.click('##k3outWabu', 0)
    check(said(W, 'kick Wabu') == 0, 'take out asks first')
    W.click('##k3outWabu', 2)
    check(lastSaid(W, 'kick Wabu') == '/say !squad alliance kick Wabu', 'take out: !squad alliance kick')
    W.close()
end

section('Members: the Jobs pop-up (a squadmate sets, a bot player is asked)')
do
    local W, srv, plan = open('formed')
    W.click('##k3jobMira', 1)
    check(W.openCombos['##k3jobMira'], 'the Job field opens the Jobs pop-out')
    W.openCombos['##k3jobMira'] = true; W.frame()
    check(W.combos['##k3jobmainMira'] == 'WHM' and W.combos['##k3jobsubMira'] == 'BLM' and anyText(W, 'Chat: !squad plan member Mira job WHM sub BLM'),
          'Main job / Sub job pickers and the chat word')
    pick(W, srv, '##k3jobmainMira', 'RDM')
    check(lastSaid(W, 'plan member Mira') == '/say !squad plan member Mira job=RDM', 'a squadmate\'s main job: ' .. tostring(lastSaid(W, 'plan member Mira')))
    pick(W, srv, '##k3jobsubMira', 'WHM')
    check(lastSaid(W, 'plan member Mira') == '/say !squad plan member Mira sub=WHM', 'its sub job')
    W.popupOpen = {}; W.openCombos = {}; W.frame()
    check(has(tostring(W.combos['##k3jobMira']), 'RDM'), 'the row shows the new job: ' .. tostring(W.combos['##k3jobMira']))
    -- refused job: back
    srv.refuse('member', 'Koten', 'job', 'No town here.')
    W.openCombos['##k3jobKoten'] = true
    pick(W, srv, '##k3jobmainKoten', 'WAR')
    W.popupOpen = {}; W.openCombos = {}; W.frame()
    check(has(tostring(W.combos['##k3jobKoten']), 'NIN75'), 'a refused job change shows the old job again: ' .. tostring(W.combos['##k3jobKoten']))
    -- a bot player
    W.hover = true; W.frame(); W.hover = false
    check(anyTip(W, 'Ask it to change to another of its own jobs'), 'a bot player\'s Job button asks')
    W.openCombos['##k3jobHana'] = true; W.frame()
    check(anyText(W, 'ask it to change job') and anyText(W, 'only the jobs it levelled itself') and anyText(W, 'Chat: !botjob Hana RDM/BLM'),
          'the bot\'s pop-up: only its own jobs, it keeps the job while with you, the chat word')
    pick(W, srv, '##k3jobmainHana', 'WHM')
    check(lastSaid(W, 'botjob') == '/say !botjob Hana WHM/BLM' and said(W, 'plan member Hana') == 0, 'it is asked with !botjob, not set: ' .. tostring(lastSaid(W, 'botjob')))
    W.frame()
    check(anyText(W, 'Asked for WHM / BLM'), 'the pop-up says what was asked')
    W.popupOpen = {}; W.openCombos = {}; W.frame()
    check(has(tostring(W.combos['##k3jobHana']), 'RDM73'), 'the row keeps the bot\'s own job until the server says otherwise')
    W.close()
end

section('Members: the click menus (a name, a party heading)')
do
    local W, srv, plan = open('formed')
    W.pick = 'Mira##k3selMira'; W.frame(); W.pick = nil
    check(W.opened['##k3memMira'], 'a click on a name opens its menu')
    W.popupOpen['##k3memMira'] = true; W.frame()
    for _, id in ipairs({ 'Main tank##k3tank1Mira', 'Off tank##k3tank2Mira', 'Healer##k3rolehealersMira', 'Sleeper##k3rolesleepersMira',
                          'Stunner##k3rolestunnersMira', 'Hold##k3tell1Mira', 'Get up##k3tell3Mira',
                          'Move to Party 2##k3move2Mira', 'Move to Party 3##k3move3Mira', 'Take out##k3takeoutMira' }) do
        check(W.button(id), 'member menu: ' .. id)
    end
    check(W.combos['##k3waitMira'] == 'as its job (3 s)' and W.combos['##k3getupMira'] == 'as the Defaults', 'Wait (its job\'s seconds) and After a Raise')
    check(not W.button('Rest') and not anyText(W, 'Rest in fights:'), 'no Rest in fights entry (a row of the Defaults)')
    check(not W.button('##k3tell2Mira') and not W.button('Two-hour##'), '(F4) no two-hour button in the member\'s menu')
    W.hover = true; W.openCombo = '##k3waitMira'; W.frame(); W.hover = false; W.openCombo = nil
    check(anyTip(W, 'It waits 4 s where it is before joining a fight') and anyTip(W, '3 s for WHM'), 'every Wait choice has a tooltip')
    check(not W.button('##k3befriendMira'), 'no Add friend for a squadmate')
    check(W.look['Healer##k3rolehealersMira'] ~= W.look['Sleeper##k3rolesleepersMira'], 'Healer lit (Mira is a healer by job)')
    W.click('##k3tank1Mira', 2)
    check(lastSaid(W, 'role tanks') == '/say !squad role tanks mira oriel koten', 'Main tank: first in the tanks: ' .. tostring(lastSaid(W, 'role tanks')))
    W.click('##k3rolesleepersMira', 2)
    check(lastSaid(W, 'role sleepers') == '/say !squad role sleepers mira', 'Sleeper: ' .. tostring(lastSaid(W, 'role sleepers')))
    W.click('##k3rolehealersMira', 2)
    check(lastSaid(W, 'role healers') == '/say !squad role healers lyss', 'Healer lit: a click takes it out: ' .. tostring(lastSaid(W, 'role healers')))
    W.click('##k3tell1Mira', 2)
    check(lastSaid(W, 'hold') == '/say !p mira hold', 'Hold: !p mira hold (F13)')
    local n = #W.sent
    W.click('##k3tell3Mira', 2)
    check(said(W, 'get up', n + 1) == 0, 'Get up is grey for a member that is not down')
    pick(W, srv, '##k3waitMira', '4 s')
    check(lastSaid(W, 'plan member Mira') == '/say !squad plan member Mira wait=4', 'Wait')
    pick(W, srv, '##k3getupMira', 'wait for my order')
    check(lastSaid(W, 'plan member Mira') == '/say !squad plan member Mira getup=call', 'After a Raise exception')
    W.click('##k3move3Mira', 2)
    check(lastSaid(W, 'alliance move') == '/say !squad alliance move Mira pt3', 'move to another party')
    W.click('##k3takeoutMira', 0); W.click('##k3takeoutMira', 2)
    check(lastSaid(W, 'kick Mira') == '/say !squad alliance kick Mira', 'take out (two clicks)')
    W.popupOpen = {}
    -- a fallen member: Get up
    W.popupOpen['##k3memZed'] = true; W.frame()
    W.click('##k3tell3Zed', 2)
    check(lastSaid(W, 'get up') == '/say !p zed get up', 'Get up for a fallen member')
    W.popupOpen = {}
    -- a bot player: Add friend, Recruit (two clicks)
    W.popupOpen['##k3memHana'] = true; W.frame()
    check(W.button('Add friend##k3befriendHana') and W.button('Recruit...##k3recruitHana'), 'a bot player: Add friend and Recruit')
    W.click('##k3befriendHana', 2)
    check(lastSaid(W, 'befriend') == '/say !bots befriend Hana', 'Add friend: !bots befriend')
    W.click('##k3recruitHana', 0); W.frame()
    check(W.button('Sure? It becomes your squadmate##k3recruitHana') and said(W, 'recruit add') == 0, 'Recruit: the first click asks')
    W.click('##k3recruitHana', 2)
    check(lastSaid(W, 'recruit add') == '/say !recruit add Hana', 'the second click: !recruit add')
    W.popupOpen = {}
    -- (1.83b, F4) a party header: its buttons on the line, no click menu
    plan.setBarOpen(false)
    W.pick = '##k3pty2line'; W.frame(); W.pick = nil
    check(not W.opened['##k3pty2'] and plan.orders.sel ~= 2, 'a click on the header line itself opens nothing and sets nothing')
    W.hover = true; W.frame(); W.hover = false
    check(not anyTip(W, 'orders bar\'s orders'), 'no "gets the orders bar\'s orders" wording')
    check(W.button('Orders##k3ptyfor2') and W.button('Add a member##k3add2') and W.button('Dismiss party##k3ptyhome2')
          and W.button('Remove party##k3ptyclear2'), 'party 2\'s header: Orders, Add a member, Dismiss party, Remove party')
    W.click('##k3ptyfor2', 2)
    check(plan.orders.sel == 2 and plan.barOpen(), 'Orders: the orders bar\'s For is party 2, the bar shown (the old header click, kept)')
    plan.setBarOpen(false)
    local n = #W.sent
    W.click('##k3ptyhome2', 0)
    check(said(W, 'alliance home', n + 1) == 0, 'Dismiss party asks first')
    W.click('##k3ptyhome2', 2)
    check(lastSaid(W, 'alliance home') == '/say !squad alliance home pt2', 'Dismiss party: !squad alliance home pt2')
    n = #W.sent
    W.click('##k3ptyclear2', 0); W.click('##k3ptyclear2', 2)
    W.hover = true; W.frame(); W.hover = false
    check(said(W, 'alliance clear', n + 1) == 0 and said(W, 'alliance home', n + 1) == 0 and anyTip(W, 'Break up the alliance first.'),
          'formed: Remove party is shown disabled, says why, sends nothing')
    check(not W.button('##k3ptyclear1') and W.button('Dismiss party##k3ptyhome1'), 'party 1: only Dismiss party')
    W.close()
    W, srv, plan = open('lined')
    local n0 = #W.sent
    W.click('##k3ptyclear3', 0); W.click('##k3ptyclear3', 2); srv.frames(2)
    local home, clear = nil, nil
    for i = n0 + 1, #W.sent do
        if W.sent[i] == '/say !squad alliance home pt3' then home = home or i end
        if W.sent[i] == '/say !squad alliance clear pt3' then clear = clear or i end
    end
    check(home == nil and clear, 'lined up, nobody of pt3 out: Remove party sends clear pt3 only (home would be refused)')
    local before = #W.sent
    W.click('##k3ptyhome3', 0); W.click('##k3ptyhome3', 2)
    W.hover = true; W.frame(); W.hover = false
    check(said(W, 'alliance home pt3', before + 1) == 0 and anyTip(W, 'Nobody of party 3 is out.'), 'nobody of it out: Dismiss party is disabled and says why')
    W.close()
    W, srv, plan = open('party')
    check(not W.button('##k3ptyfor1') and plan.orders.sel == 0, 'one party: no Orders button (no For row on the bar)')
    W.popupOpen = { ['##k3memMira'] = true }; W.frame()
    check(not W.button('##k3move2Mira') and W.button('##k3takeoutMira'), 'one party: no Move to another party')
    W.close()
end

section('Members: + Add a member...')
do
    local W, srv, plan = open('party')
    check(said(W, '!bots friends panel') >= 1, 'the friends are asked for the Add row')
    W.click('##k3add1', 1)
    check(W.opened['##k3addpop1'], 'the Add button opens the list')
    W.popupOpen['##k3addpop1'] = true; W.frame()
    check(W.button('##k3addm1Nuri') and W.button('##k3addm1Bel') and anyText(W, 'Your squadmates and bot players') and anyText(W, 'Friends'),
          'squadmates who can come (alav) and friends')
    check(W.button('##k3addm1Friend01') and not W.button('##k3addm1Mira'), 'friends listed; members already in the plan are not')
    W.click('##k3addm1Nuri', 2)
    check(lastSaid(W, 'alliance add') == '/say !squad alliance add Nuri pt1', 'a squadmate: ' .. tostring(lastSaid(W, 'alliance add')))
    W.click('##k3addm1Friend02', 2)
    check(lastSaid(W, 'alliance add') == '/say !squad alliance add Friend02 pt1', 'a friend')
    W.close()
end

section('Roles: the party roles table and the turn orders')
do
    local W, srv, plan = open('formed', { part = 'roles' })
    srv.handle('^!squad plan role ', function(cmd, s)
        local name, words = cmd:match('^!squad plan role (%S+) (%S+)$')
        if name == 'me' then return { 'squadpanel:alok|role|1' } end
        local m = s.state.members[name]
        local L = { tank = 'T', melee = 'M', mage = 'C', ranged = 'R', healer = 'H' }
        local letters = ''
        for w in words:gmatch('[^,]+') do letters = letters .. (L[w] or '') end
        m.proles = (letters == '' and 'A' or letters) .. '/' .. (m.proles:match('/(.*)$') or '')
        return { 'squadpanel:' .. string.format('almb|%d|%d|%s|%s|%d|%s|%s|%d|%s|%d|%s|%s|%s|%s|%s|%s|%s|%s|%s|%s', m.party, m.place, m.name, m.kind,
            m.gid, m.state, m.job, m.lvl, m.sub, m.slvl, m.gambit, m.range, m.attack, m.pos, m.rest, m.wait, m.getup, m.proles, m.roles, m.flags),
            'squadpanel:alok|role|1' }
    end)
    check(said(W, 'ui members') >= 1, 'Roles asks for the members')
    local t = W.tables['##k3roles']
    check(t and table.concat(W.headers, ',', 1, 8) == 'Member,Job,Tank,Melee,Mage,Ranged,Healer,By job' and t.rows == 18,
          'the party roles table, you and 17 members: ' .. table.concat(W.headers, ','))
    -- (1.82g) your own row: your party roles, set with !squad plan role me
    check(W.boxes['##k3prATestcharone'] ~= nil, 'your own row in the party roles table')
    W.checkOn = '##k3prHTestcharone'; W.frame(); srv.frames(1)
    check(lastSaid(W, 'plan role') and has(lastSaid(W, 'plan role'), '!squad plan role me '), 'your own roles: !squad plan role me: ' .. tostring(lastSaid(W, 'plan role')))
    W.frame(); srv.frames(2)
    check(anyText(W, 'PLD75 / WAR37'), 'jobs as main / sub')
    check(W.boxes['##k3prTOriel'] == true and W.boxes['##k3prMOriel'] == false and W.boxes['##k3prAOriel'] == true, 'Oriel: by job, Tank')
    W.checkOn = '##k3prCOriel'; W.frame(); srv.frames(3)
    check(lastSaid(W, 'plan role') == '/say !squad plan role Oriel tank,mage', 'a tick from by job: its job\'s roles plus this one: ' .. tostring(lastSaid(W, 'plan role')))
    W.frame()
    check(W.boxes['##k3prCOriel'] == true and W.boxes['##k3prAOriel'] == false, 'the server\'s answer: chosen, not by job')
    W.checkOn = '##k3prAOriel'; W.frame(); srv.frames(3)
    check(lastSaid(W, 'plan role') == '/say !squad plan role Oriel auto', 'By job: auto')
    -- refused: the old ticks come back
    srv.handlers = {}
    srv.handle('^!squad plan role ', function() return { 'squadpanel:alno|role|Mira|-|Not in this plan.' } end)
    W.checkOn = '##k3prTMira'; W.frame(0.01)
    check(W.boxes['##k3prTMira'] ~= nil, 'drawn')
    W.frame()
    check(W.boxes['##k3prTMira'] == true, 'shown at once')
    for _ = 1, 12 do if said(W, 'plan role Mira') > 0 then break end; srv.frames(1, 0.5) end
    srv.frames(1, 0.1); W.frame(0.01)
    check(W.boxes['##k3prTMira'] == false and anyText(W, ' ! '), 'a refusal puts the ticks back and marks the row')
    -- turn orders
    check(W.tables['##k3turns'] and anyText(W, 'Tanks') and anyText(W, 'Sleepers') and anyText(W, 'Stunners') and anyText(W, 'Raisers')
          and anyText(W, 'Two-hours') and anyText(W, '1 Oriel - 2 Koten'), 'the five turn orders, the tanks in order')
    -- (1.95, 2026-12-30) the Dispellers order only with the server's word allydispel1
    check(not anyText(W, 'Dispellers') and W.button('##k3turndispellers') == nil, 'no allydispel1 (an older server): no Dispellers order')
    do
        local caps = plan.K ~= nil and plan.K.X ~= nil and plan.K.X.caps or nil
        if caps then
            caps.allydispel1 = true
            W.frame()
            check(anyText(W, 'Dispellers') and anyText(W, 'take turns on Dispel and Finale') and W.button('Change...##k3turndispellers') ~= nil,
                'with allydispel1: the Dispellers order is listed, with its Change... button')
            caps.allydispel1 = nil
            W.frame()
        else
            check(false, 'the test cannot reach the menu\'s cap words')
        end
    end
    W.click('##k3turntanks', 1)
    check(W.opened['##k3turnpoptanks'], 'Change... opens its pop-up')
    W.popupOpen['##k3turnpoptanks'] = true; W.frame()
    W.click('##k3turnuptanksKoten', 2)
    check(lastSaid(W, 'role tanks') == '/say !squad role tanks koten oriel', '(F8) the up arrow: ' .. tostring(lastSaid(W, 'role tanks')))
    check(W.button('##k3turndntanksKoten') and not W.button('Earlier##k3turnuptanksOriel'), 'arrows, not Earlier')
    W.frame()
    check(anyText(W, '1 Koten - 2 Oriel'), 'the new order shows at once')
    pick(W, srv, '##k3turnaddtanks', 'Paku')
    check(lastSaid(W, 'role tanks') == '/say !squad role tanks koten oriel paku', 'Add...: at the end')
    W.click('##k3turnofftanks', 2)
    check(lastSaid(W, 'role tanks') == '/say !squad role tanks off', 'By job: off')
    W.popupOpen = { ['##k3turnpop2hr'] = true }; W.frame()
    pick(W, srv, '##k3turnadd2hr', 'Mira')
    check(lastSaid(W, 'role 2hr') == '/say !squad role 2hr mira', 'Two-hours: !squad role 2hr')
    W.close()
end

section('without plans1: nothing of Members or Roles is drawn or sent')
for _, caps in ipairs({ 'gearsave1', 'alliance1,alliance2,alliance3,alliance4,alliance5,alliance6,alliance7' }) do
    local W, srv, plan = open('formed', { caps = caps })
    srv.frames(4)
    check(W.tables['##k3members'] == nil and W.tables['##k3roles'] == nil, caps .. ': no table')
    local mine = 0
    for _, b in ipairs(W.buttons) do if b:find('##k3') then mine = mine + 1 end end
    check(mine == 0, caps .. ': no control of these parts')
    check(said(W, 'plan member') == 0 and said(W, 'plan role') == 0 and said(W, 'friends panel') == 0 and said(W, 'ui members') == 0,
          caps .. ': nothing of these parts is sent')
    -- the drawers themselves draw nothing when called without plans1
    plan.members.draw(); plan.roles.draw()
    W.close()
end

io.write(string.format('\npassed %d, failed %d\n', passed, failed + STRICT_DONE()))
os.exit((failed + STRICT_DONE()) == 0 and 0 or 1)
