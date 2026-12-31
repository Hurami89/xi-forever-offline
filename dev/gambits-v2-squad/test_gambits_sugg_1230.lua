-- Gambits 0.4.73 (2026-12-30, the squad suggestions): Copy rule / Paste rule, "Best Threnody for its weakness" (server cap
-- thren1), a party role as the one a condition is about (rolesubj1), the skillchain partner chosen in the rule (scpartner1),
-- and share code format 17 ("H"). No game, no Ashita.
--   luajit test_gambits_sugg_1230.lua <server>/modules/custom/lua <server>/scripts/globals/gambits.lua
--                                <server>/scripts/enum/job_ability.codegen.lua <kit>/addons-src/Gambits <work folder> <server root>
-- The stand-ins (server, editor, window) are the first section of test_gambits_rule_status.lua beside this file.
local here = (arg[0] or ''):match('^(.*)[/\\][^/\\]*$') or '.'
local f = assert(io.open(here .. '/test_gambits_rule_status.lua', 'rb'))
local base = f:read('*a'):gsub('\r\n', '\n')
f:close()
local cut = assert(base:find('\n%-%- =+ the member out'), 'test_gambits_rule_status.lua: the first section was not found')
local body = [==[
local SC = dofile(ADDON_DIR .. '/share_code.lua')
local ENGINES = { 'SquadCondSubjectEngine', 'SquadWsRuleEngine', 'SquadPetRuleEngine', 'SquadLogicEngine', 'SquadRoleCondEngine', 'SquadHealerEngine',
                  'SquadEcosystemEngine', 'SquadPactEngine', 'SquadHateNameEngine', 'SquadGambitsBatchEngine', 'SquadFeedbackEngine' }
for _, name in ipairs(ENGINES) do rawset(_G, name, function() return 1 end) end
local NEW = { 'SquadThrenodyEngine', 'SquadRoleSubjectEngine', 'SquadScPartnerEngine', 'SquadMemberSubjectEngine' }
local function engines(on) for _, name in ipairs(NEW) do rawset(_G, name, on and function() return 1 end or nil) end end
local ALL_CAPS = { live = true, subj = true, logic1 = true, rcond = true, pet1 = true, ws1 = true, healer1 = true, pact1 = true,
                   thren1 = true, rolesubj1 = true, scpartner1 = true, namesubj1 = true }
local function caps(without)
    local out = {}
    for k, v in pairs(ALL_CAPS) do out[k] = v end
    for _, k in ipairs(without or {}) do out[k] = nil end
    return out
end

local function server(without) S.server = { version = 12, maxRules = 32, maxLine = 120, maxChunks = 64, caps = caps(without) } end
local function catalog(flags) n = n + 1; return parsed(run('catm ' .. n .. ' 1 ' .. flags)) end
local function draftOf(job, rules, more)
    local d = { num = 3, rev = '1', job = job, name = 'X', flags = 'o', rules = rules }
    for k, v in pairs(more or {}) do d[k] = v end
    return d
end

-- the editor's row -> the server's rule and what the server says about it in a set of that job
local function onServer(row, job)
    local rule_, e = G.decodeRule(M.encode_rule(row), 1)
    local problems = rule_ and R.setProblems({ format = R.SET_FORMAT, version = R.VERSION, id = 'x', name = 'X', job = job, num = 1, rules = { rule_ } }) or { tostring(e) }
    return rule_, problems
end

local function same(a, b) return M.encode_rule(a) == M.encode_rule(b) end

section('the server says the three words')
engines(false)
local words = table.concat(run('hello 1'), ' ')
check(not words:find('thren1', 1, true) and not words:find('rolesubj1', 1, true) and not words:find('scpartner1', 1, true), 'an older map server: none of them')
check(not words:find('namesubj1', 1, true), 'nor namesubj1 (2026-12-31)')
engines(true)
words = table.concat(run('hello 1'), ' ')
check(words:find('thren1', 1, true) and words:find('rolesubj1', 1, true) and words:find('scpartner1', 1, true), 'with the map server: thren1, rolesubj1, scpartner1')
check(words:find('namesubj1', 1, true), 'and namesubj1 (2026-12-31)')
do -- every capability there is: no caps line may pass one chat line
    local was = {}
    for name in readAll(LUA_DIR .. '/squad_rulesets.lua'):gmatch("'(Squad%w+)'") do
        if rawget(_G, name) == nil then was[#was + 1] = name; rawset(_G, name, function() return 1 end) end
    end
    for _, l in ipairs(run('hello 3')) do
        check(#l <= 140 and not l:find('|err|', 1, true), #l .. ' bytes: ' .. l)
    end
    for _, name in ipairs(was) do rawset(_G, name, nil) end
end

local cat, why = catalog('jmfsohgw')
check(cat ~= nil and cat.conds.SC_PARTNER_READY ~= nil and cat.conds.SC_PARTNER_READY.kind == 'n', 'the catalog still lists the partner condition without a value: ' .. tostring(why))

-- ================================================================= 1. Best Threnody for its weakness
section('Best Threnody for its weakness')
server()
setup(fakeGui(), 3, nil) -- (Bard, a Bard 28)
server()
check(M.KIND_LABELS.threnweak == 'Best Threnody for its weakness' and M.KIND_HELP.threnweak ~= nil, 'its name and its help')
check(M.NEW_KINDS[#M.NEW_KINDS - 2] == 'threnweak' and SC.KINDS[SC.KINDS_18] == 'threnweak', 'the last kind of format 17, in the editor and in the share code')
check(M.CAP_KINDS.threnweak == 'thren1', 'offered with the server word thren1')
check(M.kind_job_ok('threnweak', 'BRD') and M.kind_job_ok('threnweak', 'WHM', 'BRD') and not M.kind_job_ok('threnweak', 'WAR', 'NIN'), 'for a Bard, main or support job')
check(M.GEAR_KINDS.threnweak and M.GEAR_START_KINDS.threnweak, 'a song: a gear set and a start set go with it')
local thren = { on = true, target = 'TARGET', cond = 'ALWAYS', kind = 'threnweak' }
check(M.encode_rule(thren) == '1,TARGET,ALWAYS,,,,v,,', 'the rule line: kind v, no name - ' .. M.encode_rule(thren))
check(M.decode_rule('1,TARGET,ALWAYS,,,,v,,') ~= nil and M.decode_rule('1,TARGET,ALWAYS,,,,v,,').kind == 'threnweak', 'and read back')
check(M.decode_rule('1,TARGET,ALWAYS,,,,v,FIRE,') == nil, 'a name on it is not a rule')
check(M.action_text(thren) == 'Best Threnody for its weakness', 'the action as text')
check(M.rule_short(thren, cat) == 'Enemy: Always -> Best Threnody for its weakness', 'the rule list\'s line - ' .. M.rule_short(thren, cat))
check(M.check_draft(draftOf('BRD', { thren }), cat) == nil, 'the editor\'s check - ' .. tostring(M.check_draft(draftOf('BRD', { thren }), cat)))
check(tostring(M.check_draft(draftOf('BRD', { { on = true, target = 'SELF', cond = 'ALWAYS', kind = 'threnweak' } }), cat)):find('goes on an enemy', 1, true) ~= nil,
    'on the mate itself: refused, as the server refuses it')
do
    local rule_, problems = onServer(thren, 'BRD')
    check(rule_ ~= nil and rule_.action[1] == 'threnweak' and #problems == 0, 'the server reads and takes it - ' .. tostring(problems[1]))
    local back = rule_ and M.decode_rule(G.encodeRule(rule_, 1))
    check(back ~= nil and same(back, thren), 'and it comes back as it was')
    local _, onSelf = onServer({ on = true, target = 'SELF', cond = 'ALWAYS', kind = 'threnweak' }, 'BRD')
    check(#onSelf > 0, 'the server refuses it on the mate itself - ' .. tostring(onSelf[1]))
    engines(false)
    local _, old = onServer(thren, 'BRD')
    check(#old > 0 and tostring(old[1]):find('needs the updated map server', 1, true) ~= nil, 'an older map server refuses it with the reason - ' .. tostring(old[1]))
    engines(true)
end

do
    local r = { on = true, target = 'SELF', cond = 'ALWAYS', kind = 'family', name = 'MARCH' }
    M.set_action(r, 'threnweak')
    check(r.kind == 'threnweak' and r.name == nil and r.target == 'TARGET', 'chosen as the action: no name, the target becomes the enemy')
    r.target = 'ENEMY_ADD'
    M.set_action(r, 'family'); M.set_action(r, 'threnweak')
    check(r.target == 'ENEMY_ADD', 'an add stays an add')
end

do
    local code = SC.encode({ job = 'BRD', name = 'X', rules = { thren } })
    local back = code and SC.decode(code)
    check(code and code:sub(1, 3) == 'GSH' and back and back.rules[1].kind == 'threnweak' and same(back.rules[1], thren), 'a share code: format 17 (GSH) - ' .. tostring(code))
    local plain = SC.encode({ job = 'BRD', name = 'X', rules = { { on = true, target = 'TARGET', cond = 'ALWAYS', kind = 'family', name = 'ELEGY' } } })
    check(plain and plain:sub(1, 3) == 'GS1', 'a set without it keeps its older format - ' .. tostring(plain and plain:sub(1, 3)))
    check(SC.VERSION >= 17 and SC.wire(17) == 'H', 'format 17 is written H') -- (18, "I": the Summoner settings a set carries, test_gambits_smn_set.lua)
    local _, newer = SC.decode('GSK' .. (code or 'GSHxxxxxxxx'):sub(4))
    check(tostring(newer):find('newer Gambits', 1, true) ~= nil, 'GSK (the next format) asks for an update')
end

-- ================================================================= 2. a party role as the one a condition is about
section('a party role as the one a condition is about')
setup(fakeGui(), 1, nil)
server()
local healerMp = { on = true, target = 'PARTY', cond = 'HPP_LT', arg = '50', cond2 = 'MPP_LT', arg2 = '35', of2 = 'ROLE_HEALER', kind = 'family', name = 'CURE' }
check(M.encode_rule(healerMp) == '1,PARTY,HPP_LT,50,MPP_LT.H,35,f,CURE,,,,,,,,', 'the rule line: ".H" - ' .. M.encode_rule(healerMp))
check(M.rule_short(healerMp, cat) == 'Party: HP < 50% + Healer: MP < 35% -> Best of Cure', 'the rule list\'s line - ' .. M.rule_short(healerMp, cat))
check(M.rule_summary(healerMp, cat):find('a Healer: MP below 35%', 1, true) ~= nil, 'the full wording - ' .. M.rule_summary(healerMp, cat))
check(M.check_draft(draftOf('RDM', { healerMp }), cat) == nil, 'the editor\'s check - ' .. tostring(M.check_draft(draftOf('RDM', { healerMp }), cat)))
for letter, role in pairs({ K = 'ROLE_TANK', H = 'ROLE_HEALER', M = 'ROLE_MELEE', G = 'ROLE_MAGE', R = 'ROLE_RANGED' }) do
    local row = { on = true, target = 'SELF', cond = 'TP_LT', arg = '500', cond2 = 'HPP_LT', arg2 = '40', of2 = role, or2 = true, kind = 'family', name = 'CURE' }
    local wire = M.encode_rule(row)
    check(wire:find(',HPP_LT.' .. letter .. 'O,40,', 1, true) ~= nil, role .. ' is ".' .. letter .. '" (with "or" too) - ' .. wire)
    local back = M.decode_rule(wire)
    check(back ~= nil and back.of2 == role and back.or2 == true and same(back, row), role .. ' reads back')
    local rule_, problems = onServer(row, 'RDM')
    check(rule_ ~= nil and #problems == 0 and rule_.conds[2].of == role, role .. ': the server reads and takes it - ' .. tostring(problems[1]))
    check(rule_ ~= nil and same(M.decode_rule(G.encodeRule(rule_, 1)), row), role .. ': and it comes back as it was')
    check(M.subject_label(role):find('^Any ') ~= nil and M.SUBJECT_PICK_HELP[role] ~= nil, role .. ': its name and help in the "who" list')
end

for _, old in ipairs({ { 'S', 'SELF' }, { 'E', 'ENEMY' }, { 'T', 'ENEMY_TARGET' }, { 'P', 'PET' } }) do
    local r = M.decode_rule('1,SELF,HPP_LT.' .. old[1] .. ',40,,,f,CURE,,,,,,,,')
    check(r ~= nil and r.of1 == old[2], 'the older subject .' .. old[1] .. ' reads as before')
end

do
    local order = table.concat(M.subject_order(nil), ',')
    check(order:find('ROLE_TANK,ROLE_HEALER,ROLE_MELEE,ROLE_MAGE,ROLE_RANGED', 1, true) ~= nil and order:find('^TARGET,SELF,ENEMY') ~= nil, 'the roles are offered after the others - ' .. order)
    server({ 'rolesubj1' })
    order = table.concat(M.subject_order(nil), ',')
    check(order:find('ROLE_', 1, true) == nil, 'an older server: not offered - ' .. order)
    check(table.concat(M.subject_order('ROLE_HEALER'), ','):find('ROLE_HEALER', 1, true) ~= nil, 'but a rule that has one still shows it')
    local whyNot = tostring(M.check_draft(draftOf('RDM', { healerMp }), cat))
    check(whyNot:find('Any Healer needs the server update (2026-12-30)', 1, true) ~= nil, 'and the check says what it needs - ' .. whyNot)
    engines(false)
    local _, old = onServer(healerMp, 'RDM')
    check(#old > 0 and tostring(old[1]):find('party role', 1, true) ~= nil, 'an older map server refuses it with the reason - ' .. tostring(old[1]))
    engines(true)
    server()
end

check(tostring(M.check_draft(draftOf('RDM', { { on = true, target = 'SELF', cond = 'ALWAYS', cond2 = 'SC_PARTNER_READY', of2 = 'ROLE_TANK', kind = 'family', name = 'CURE' } }), cat))
    :find('cannot be about Any Tank', 1, true) ~= nil, 'a condition that reads nobody takes no role')

do -- the "who" list in the window
    local g = fakeGui({ combos = { ['##gsq-who1'] = true } })
    local r = { on = true, target = 'PARTY', cond = 'MPP_LT', arg = '35', kind = 'family', name = 'CURE' }
    setup(g, 1, draftOf('RDM', { r }))
    server()
    S.cat = cat
    g.picks['##gsq-who1'] = 'Any Healer'
    M._draw.condition_editor(r, 1, cat, 100)
    check(balanced(g) and #g.errors == 0, 'the window stays balanced')
    check(hasLabel(g, 'Any Tank') and hasLabel(g, 'Any Ranged'), 'the roles stand in the list')
    check(r.of1 == 'ROLE_HEALER', 'picked: the condition is about Any Healer - ' .. tostring(r.of1))
end

do -- share codes: format 17, 4 bits a subject; older codes read as before
    local code = SC.encode({ job = 'RDM', name = 'X', rules = { healerMp } })
    local back = code and SC.decode(code)
    check(code and code:sub(1, 3) == 'GSH' and back and back.rules[1].of2 == 'ROLE_HEALER' and same(back.rules[1], healerMp), 'a share code: format 17 - ' .. tostring(code))
    for i, role in ipairs(M.ROLE_SUBJECTS) do
        local wide = { on = true, target = 'SELF', cond = 'ALWAYS', cond2 = 'HPP_LT', arg2 = '10', cond3 = 'HPP_LT', arg3 = '20', cond4 = 'HPP_LT', arg4 = '30',
                       cond5 = 'HPP_LT', arg5 = '40', cond6 = 'MPP_LT', arg6 = '50', of6 = role, kind = 'family', name = 'CURE' }
        wide['of' .. (1 + (i - 1) % 4)] = role
        local c = SC.encode({ job = 'RDM', name = 'X', rules = { wide } })
        local b = c and SC.decode(c)
        check(c and c:sub(1, 3) == 'GSH' and b and same(b.rules[1], wide), role .. ' in the first four and in the wide conditions - ' .. tostring(c and c:sub(1, 3)))
    end

    local pet = { on = true, target = 'SELF', cond = 'HPP_LT', arg = '40', of1 = 'PET', kind = 'family', name = 'CURE' }
    local c9 = SC.encode({ job = 'RDM', name = 'X', rules = { pet } })
    check(c9 and c9:sub(1, 3) == 'GS9' and same(SC.decode(c9).rules[1], pet), 'Its pet alone stays format 9, read as before - ' .. tostring(c9 and c9:sub(1, 3)))
    local self2 = { on = true, target = 'PARTY', cond = 'HPP_LT', arg = '40', cond2 = 'MPP_GTE', arg2 = '30', of2 = 'SELF', kind = 'family', name = 'CURE' }
    local c2 = SC.encode({ job = 'RDM', name = 'X', rules = { self2 } })
    check(c2 and c2:sub(1, 3) == 'GS2' and same(SC.decode(c2).rules[1], self2), 'This mate alone stays format 2, read as before')
    local ally = { on = true, target = 'SELF', cond = 'ALWAYS', cond2 = 'HPP_LT', arg2 = '10', cond3 = 'HPP_LT', arg3 = '20', cond4 = 'HPP_LT', arg4 = '30',
                   cond5 = 'HPP_LT', arg5 = '40', of5 = 'PET', kind = 'family', name = 'CURE' }
    local c12 = SC.encode({ job = 'RDM', name = 'X', rules = { ally } })
    check(c12 and c12:sub(1, 3) == 'GSC' and same(SC.decode(c12).rules[1], ally), 'five conditions without a role stay format 12, read as before - ' .. tostring(c12 and c12:sub(1, 3)))
    -- a subject number a format 9-16 code cannot have is still refused there
    check(SC.SUBJECTS_16 == 4 and #SC.SUBJECTS == 10 and SC.SUBJECTS[10] == 'NAME_YOU', 'four subjects up to format 16, ten from 17 (the tenth: you, 2026-12-31)')
end

-- ================================================================= 3. the skillchain partner chosen in the rule
section('the skillchain partner chosen in the rule')
setup(fakeGui(), 4, nil) -- (Rook, a Warrior)
server()
local function opener(partner) return { on = true, target = 'SELF', cond = 'TP_GTE', arg = '1000', cond2 = 'SC_PARTNER_READY', arg2 = partner, kind = 'ws', name = 'BEST' } end
do
    local list = {}
    for _, c in ipairs(M.partner_choices(M.mate())) do list[#list + 1] = c[1] .. '=' .. c[2] end
    local text = table.concat(list, ' ')
    check(text == '=anyone YOU=you MIRA=Mira LYRA=Lyra BARD=Bard VEX=Vex KIT=Kit', 'anyone, you, then the other members (not the member itself) - ' .. text)
    local me = { slot = 9, name = 'Hero', job = 'WAR', level = 75, kind = 'me' }
    list = {}
    for _, c in ipairs(M.partner_choices(me)) do list[#list + 1] = c[1] end
    check(table.concat(list, ' '):find('YOU', 1, true) == nil, 'your own character\'s rules: no "you"')
end

check(M.cond_text('SC_PARTNER_READY', nil, cat) == 'A partner is ready to close a skillchain' and M.cond_short('SC_PARTNER_READY', nil, cat) == 'Partner can close', 'nobody named: the words of before')
check(M.cond_text('SC_PARTNER_READY', 'YOU', cat) == 'You are ready to close a skillchain' and M.cond_short('SC_PARTNER_READY', 'YOU', cat) == 'You can close', 'you')
check(M.cond_text('SC_PARTNER_READY', 'LYRA', cat) == 'Lyra is ready to close a skillchain' and M.cond_short('SC_PARTNER_READY', 'LYRA', cat) == 'Lyra can close', 'a member, by its own spelling')
check(M.rule_short(opener('YOU'), cat) == 'Self: TP >= 1000 + You can close -> Weapon skill (best)', 'the rule list\'s line - ' .. M.rule_short(opener('YOU'), cat))
check(M.partner_known('LYRA') and M.partner_known('YOU') and M.partner_known(nil) and not M.partner_known('GHOST'), 'who is there now')
for _, partner in ipairs({ 'YOU', 'LYRA', 'GHOST' }) do
    local row = opener(partner)
    check(M.check_draft(draftOf('WAR', { row }), cat) == nil, partner .. ': the editor\'s check - ' .. tostring(M.check_draft(draftOf('WAR', { row }), cat)))
    check(M.encode_rule(row):find(',SC_PARTNER_READY,' .. partner .. ',', 1, true) ~= nil, partner .. ': in the value field - ' .. M.encode_rule(row))
    local rule_, problems = onServer(row, 'WAR')
    check(rule_ ~= nil and #problems == 0, partner .. ': the server reads and takes it - ' .. tostring(problems[1]))
    check(rule_ ~= nil and same(M.decode_rule(G.encodeRule(rule_, 1)), row), partner .. ': and it comes back as it was')
end

check(R.partnerArg('YOU') == 1 and R.partnerArg(nil) == 0 and R.partnerArg(M.plain_name('Lyra')) == R.nameHash('LYRA'), 'what the engine is given: 0 anyone, 1 you, else the name\'s number')
check(tostring(M.check_draft(draftOf('WAR', { opener('lyra') }), cat)):find('must be you or a squad mate', 1, true) ~= nil, 'a value that is no name is refused')
do
    server({ 'scpartner1' })
    local whyNot = tostring(M.check_draft(draftOf('WAR', { opener('YOU') }), cat))
    check(whyNot:find('needs the server update (2026-12-30)', 1, true) ~= nil, 'an older server: the check says what it needs - ' .. whyNot)
    check(M.check_draft(draftOf('WAR', { opener(nil) }), cat) == nil, 'and a rule without a partner saves as before')
    engines(false)
    local _, old = onServer(opener('YOU'), 'WAR')
    check(#old > 0 and tostring(old[1]):find('with a partner needs the updated map server', 1, true) ~= nil, 'an older map server refuses a partner with the reason - ' .. tostring(old[1]))
    local _, plain = onServer(opener(nil), 'WAR')
    check(#plain == 0, 'and takes the rule without one')
    engines(true)
    server()
end

do -- the picker
    local r = opener(nil)
    local function draw(g)
        setup(g, 4, draftOf('WAR', { r }))
        server()
        S.cat = cat
        M._draw.condition_editor(r, 2, cat, 100)
        check(balanced(g) and #g.errors == 0, 'the window stays balanced')
    end

    local g = fakeGui({ combos = { ['##gsq-partner2'] = true } })
    g.picks['##gsq-partner2'] = 'you'
    draw(g)
    check(logHas(g, 'combo ##gsq-partner2 = anyone'), 'the partner list is drawn, on "anyone"')
    check(hasLabel(g, 'Lyra') and hasLabel(g, 'you') and not hasLabel(g, 'Rook'), 'you and the other members are offered')
    check(r.arg2 == 'YOU', 'picked: you - ' .. tostring(r.arg2))
    g = fakeGui({ combos = { ['##gsq-partner2'] = true } })
    g.picks['##gsq-partner2'] = 'Lyra'
    draw(g)
    check(r.arg2 == 'LYRA', 'picked: a member, kept by its plain name - ' .. tostring(r.arg2))
    g = fakeGui()
    draw(g)
    check(not hasText(g, 'no such member'), 'a member that is there: nothing to say')
    r.arg2 = 'GHOST'
    g = fakeGui()
    draw(g)
    check(logHas(g, 'combo ##gsq-partner2 = Ghost (not here)') and hasText(g, 'no such member now: anyone counts'), 'a member that is not there: kept, and said plainly')
    g = fakeGui({ combos = { ['##gsq-partner2'] = true } })
    g.picks['##gsq-partner2'] = 'anyone'
    draw(g)
    check(r.arg2 == nil, 'picked: anyone - ' .. tostring(r.arg2))
    M.set_condition(r, 2, 'NOT_SC_AVAILABLE', cat)
    r.arg2 = nil
    M.set_condition(r, 2, 'SC_PARTNER_READY', cat)
    check(r.arg2 == nil, 'chosen anew: anyone')
    -- an older server: no list (a rule that has a partner still shows it)
    server({ 'scpartner1' })
    g = fakeGui()
    S.cat = cat
    api.imgui = g
    M._draw.condition_editor(r, 2, cat, 100)
    check(not logHas(g, 'combo ##gsq-partner2'), 'an older server: no partner list')
    server()
end

do -- share codes: "you" travels, a member's name stays here
    setup(fakeGui(), 4, draftOf('WAR', { opener('LYRA') }))
    server()
    local code = M.export_code(S.draft)
    local back = code and SC.decode(code)
    check(code ~= nil and back ~= nil and back.rules[1].cond2 == 'SC_PARTNER_READY' and back.rules[1].arg2 == nil, 'a member\'s name is left out of the code: anyone')
    check(S.io.partnersLeft == 1 and code:sub(1, 3) ~= 'GSH', 'counted, and the code keeps its older format - ' .. tostring(code and code:sub(1, 3)))
    check(S.draft.rules[1].arg2 == 'LYRA', 'the Rule Set itself keeps the partner')
    S.draft = draftOf('WAR', { opener('YOU') })
    code = M.export_code(S.draft)
    back = code and SC.decode(code)
    check(code ~= nil and code:sub(1, 3) == 'GSH' and back.rules[1].arg2 == 'YOU' and S.io.partnersLeft == 0, '"you" travels, as format 17 - ' .. tostring(code and code:sub(1, 3)))
    local got, problems = M.parse_import(code, nil, nil)
    check(got ~= nil and got.draft.rules[1].arg2 == 'YOU', 'and is imported - ' .. tostring(problems and problems[1]))
    -- a code that names somebody (made by hand, or by another build): never refused, the partner is anyone here
    local ghost = SC.encode({ job = 'WAR', name = 'X', rules = { opener('GHOST') } })
    got, problems = M.parse_import(ghost, nil, nil)
    check(got ~= nil and got.draft.rules[1].cond2 == 'SC_PARTNER_READY' and got.draft.rules[1].arg2 == nil, 'a partner who is none of your members: imported as anyone - ' .. tostring(problems and problems[1]))
    check(got ~= nil and table.concat(got.warnings, ' '):find('Ghost, who is not one of your members', 1, true) ~= nil, 'and said in the preview - ' .. (got and table.concat(got.warnings, ' ') or ''))
    local mine = SC.encode({ job = 'WAR', name = 'X', rules = { opener('LYRA') } })
    got = M.parse_import(mine, nil, nil)
    check(got ~= nil and got.draft.rules[1].arg2 == 'LYRA', 'one of your own members is kept')
    server({ 'scpartner1' })
    got, problems = M.parse_import(code, nil, nil)
    check(got ~= nil and got.draft.rules[1].arg2 == nil and table.concat(got.warnings, ' '):find('needs the server update', 1, true) ~= nil,
        'an older server: imported as anyone, with the reason - ' .. tostring(problems and problems[1]))
    server()
end

-- ================================================================= 3b. one named member as the one a condition is about (2026-12-31)
section('one named member as the one a condition is about')
setup(fakeGui(), 1, nil) -- (Mira)
server()
local function about(of, orPrev)
    return { on = true, target = 'PARTY', cond = 'HPP_LT', arg = '50', cond2 = 'TP_GTE', arg2 = '1000', of2 = of, or2 = orPrev, kind = 'family', name = 'CURE' }
end

local lyraTp = about('NAME_LYRA')
check(M.member_subject('NAME_LYRA') == 'LYRA' and M.member_subject('NAME_YOU') == 'YOU' and M.member_subject('NAME_CHAIN_2') == 'CHAIN_2', 'the subject NAME_ and the plain name')
check(M.member_subject('NAME_') == nil and M.member_subject('NAME_Lyra') == nil and M.member_subject('NAME_12') == nil and M.member_subject('SELF') == nil
    and M.member_subject('ROLE_HEALER') == nil and M.member_subject(nil) == nil and M.member_subject('LYRA') == nil, 'anything else names no member')
check(M.encode_rule(lyraTp) == '1,PARTY,HPP_LT,50,TP_GTE.N-LYRA,1000,f,CURE,,,,,,,,', 'the rule line: ".N-LYRA" - ' .. M.encode_rule(lyraTp))
check(M.encode_rule(about('NAME_YOU')) == '1,PARTY,HPP_LT,50,TP_GTE.N-YOU,1000,f,CURE,,,,,,,,', 'you: ".N-YOU" - ' .. M.encode_rule(about('NAME_YOU')))
check(M.encode_rule(about('NAME_LYRA', true)):find(',TP_GTE.NO-LYRA,1000,', 1, true) ~= nil, 'joined by "or": ".NO-LYRA" - ' .. M.encode_rule(about('NAME_LYRA', true)))
for _, of in ipairs({ 'NAME_LYRA', 'NAME_YOU', 'NAME_GHOST', 'NAME_CHAIN_2' }) do
    for _, orPrev in ipairs({ false, true }) do
        local row = about(of, orPrev or nil)
        local back = M.decode_rule(M.encode_rule(row))
        check(back ~= nil and back.of2 == of and back.or2 == (orPrev or nil) and back.of1 == nil and same(back, row), of .. (orPrev and ' with "or"' or '') .. ' reads back')
        local rule_, problems = onServer(row, 'RDM')
        check(rule_ ~= nil and #problems == 0 and rule_.conds[2].of == of, of .. ': the server reads and takes it (also a member who is not there) - ' .. tostring(problems[1]))
        check(rule_ ~= nil and same(M.decode_rule(G.encodeRule(rule_, 1)), row), of .. ': and it comes back as it was')
    end
end

do
    local r = M.decode_rule('1,SELF,HPP_LT.N,40,,,f,CURE,,,,,,,,')
    check(r == nil or r.of1 == nil, '".N" without a name is no subject')
    r = M.decode_rule('1,SELF,HPP_LT.N-12,40,,,f,CURE,,,,,,,,')
    check(r == nil or r.of1 == nil, 'nor with digits only (the server keeps no such name)')
    r = M.decode_rule('1,SELF,HPP_LT.H-LYRA,40,,,f,CURE,,,,,,,,')
    check(r == nil or r.of1 == nil, 'nor a name after another letter')
end

do
    local rule_ = onServer(lyraTp, 'RDM')
    check(rule_ ~= nil and R.memberArg(rule_.conds[2].of) == R.nameHash('LYRA') and R.memberArg('NAME_YOU') == 1,
        'what the engine is given beside the condition: the name\'s number, 1 for you')
    check(rule_ ~= nil and R.subjectId(ai.c.TP_GTE, rule_.conds[2].of) == ai.c.TP_GTE + 10 * 0x1000, 'and the subject number 10')
end

check(M.rule_short(lyraTp, cat) == 'Party: HP < 50% + Lyra: TP >= 1000 -> Best of Cure', 'the rule list\'s line - ' .. M.rule_short(lyraTp, cat))
check(M.rule_short(about('NAME_YOU'), cat) == 'Party: HP < 50% + You: TP >= 1000 -> Best of Cure', 'you - ' .. M.rule_short(about('NAME_YOU'), cat))
check(M.rule_summary(lyraTp, cat):find('Lyra: TP', 1, true) ~= nil, 'the full wording - ' .. M.rule_summary(lyraTp, cat))
check(M.rule_summary(about('NAME_YOU'), cat):find('you: TP', 1, true) ~= nil, 'the full wording for you - ' .. M.rule_summary(about('NAME_YOU'), cat))
check(M.subject_label('NAME_LYRA') == 'Lyra' and M.subject_label('NAME_YOU') == 'You' and M.subject_label('NAME_GHOST') == 'Ghost (not here)',
    'the names in the "who" list; a member who is not there is said so')
check(M.subject_label('SELF') == 'This mate' and M.subject_label(nil) == 'Target' and M.subject_label('ROLE_HEALER') == 'Any Healer', 'the other subjects as before')
check(M.member_known('NAME_LYRA') and M.member_known('NAME_YOU') and M.member_known('SELF') and not M.member_known('NAME_GHOST'), 'who is there now')
check(M.subject_pick_help('NAME_LYRA'):find('about Lyra', 1, true) ~= nil and M.subject_pick_help('NAME_YOU'):find('about you', 1, true) ~= nil
    and M.subject_pick_help('SELF') == M.SUBJECT_PICK_HELP.SELF and M.subject_pick_help(nil) == M.SUBJECT_PICK_HELP.TARGET, 'the help of each choice')
for _, of in ipairs({ 'NAME_LYRA', 'NAME_YOU', 'NAME_GHOST' }) do
    check(M.check_draft(draftOf('RDM', { about(of) }), cat) == nil, of .. ': the editor\'s check - ' .. tostring(M.check_draft(draftOf('RDM', { about(of) }), cat)))
end

check(tostring(M.check_draft(draftOf('RDM', { { on = true, target = 'SELF', cond = 'ALWAYS', cond2 = 'SC_PARTNER_READY', of2 = 'NAME_LYRA', kind = 'family', name = 'CURE' } }), cat))
    :find('cannot be about Lyra', 1, true) ~= nil, 'a condition that reads nobody takes no member')
check(tostring(M.check_draft(draftOf('RDM', { about('NAME_Lyra') }), cat)):find('cannot be about', 1, true) ~= nil, 'a subject that is no name is refused')

do -- who is offered
    local order = table.concat(M.subject_order(nil), ',')
    check(order:find('ROLE_RANGED,NAME_YOU,NAME_LYRA,NAME_BARD,NAME_VEX,NAME_ROOK,NAME_KIT', 1, true) ~= nil or order:find('ROLE_RANGED,NAME_YOU,NAME_', 1, true) ~= nil,
        'you and the members are offered after the roles - ' .. order)
    check(order:find('NAME_LYRA', 1, true) ~= nil and order:find('NAME_ROOK', 1, true) ~= nil and order:find('NAME_MIRA', 1, true) == nil,
        'the other members, not the member the rules are for - ' .. order)
    check(table.concat(M.subject_order('NAME_GHOST'), ','):find('NAME_GHOST', 1, true) ~= nil, 'a member a saved rule names stays in the list')
    local n = 0
    for _, v in ipairs(M.subject_order('NAME_LYRA')) do n = n + (v == 'NAME_LYRA' and 1 or 0) end
    check(n == 1, 'and one that is there stands once')
    local me = { slot = 9, name = 'Hero', job = 'WAR', level = 75, kind = 'me' }
    local list = {}
    for _, c in ipairs(M.member_choices(me)) do list[#list + 1] = c[1] end
    check(table.concat(list, ' '):find('NAME_YOU', 1, true) == nil and #list > 0, 'your own character\'s rules: no "you" - ' .. table.concat(list, ' '))
    -- an older server: not offered; a rule that has one still shows it, and the check says what it needs
    server({ 'namesubj1' })
    order = table.concat(M.subject_order(nil), ',')
    check(order:find('NAME_', 1, true) == nil and order:find('ROLE_HEALER', 1, true) ~= nil, 'an older server: no names (the roles stay) - ' .. order)
    check(table.concat(M.subject_order('NAME_LYRA'), ','):find('NAME_LYRA', 1, true) ~= nil, 'but a rule that has one still shows it')
    local whyNot = tostring(M.check_draft(draftOf('RDM', { lyraTp }), cat))
    check(whyNot:find('about a named member (Lyra) needs the server update (2026-12-31)', 1, true) ~= nil, 'and the check says what it needs - ' .. whyNot)
    server()
    -- an older map server under the new server files: the save is refused with the reason
    engines(false)
    local _, old = onServer(lyraTp, 'RDM')
    check(#old > 0 and tostring(old[1]):find('a condition about a named member (NAME_LYRA) needs the updated map server', 1, true) ~= nil,
        'an older map server refuses it with the reason - ' .. tostring(old[1]))
    engines(true)
    -- an older server's rule reader (no ".N-NAME"): the name stays part of the condition's name, which no server knows
    local oldBase, oldSuffix = string.match('TP_GTE.N-LYRA', '^([A-Z][A-Z0-9_]*)%.([SETPKHMGR]?)(O?)$')
    check(oldBase == nil and oldSuffix == nil and ai.c['TP_GTE.N-LYRA'] == nil, 'an older server reads "TP_GTE.N-LYRA" as an unknown condition: the save is refused, nothing runs')
end

do -- what never fits: a named member is a member (party role conditions stay offered; a skillchain is on the enemy)
    local roleSubj, chainSubj
    for _, subj in ipairs(M.SUBJECTS) do
        if subj.key == 'ROLE' then roleSubj = subj elseif subj.key == 'SKILLCHAIN' then chainSubj = subj end
    end

    check(roleSubj ~= nil and M.subject_misfit(roleSubj, 'TARGET', 'NAME_LYRA') == nil and M.subject_misfit(roleSubj, 'TARGET', 'NAME_YOU') == nil,
        '"Party role is ..." about a named member is not "always false"')
    check(roleSubj ~= nil and M.subject_misfit(roleSubj, 'TARGET', 'ENEMY') ~= nil, '(about the enemy it still is)')
    check(chainSubj ~= nil and M.chain_misfit(chainSubj, 'TARGET', 'NAME_LYRA') ~= nil, 'a skillchain condition about a named member is marked, as about This mate')
end

do -- the "who" list in the window
    local g = fakeGui({ combos = { ['##gsq-who1'] = true } })
    local r = { on = true, target = 'PARTY', cond = 'MPP_LT', arg = '35', kind = 'family', name = 'CURE' }
    setup(g, 1, draftOf('RDM', { r }))
    server()
    S.cat = cat
    g.picks['##gsq-who1'] = 'Lyra'
    M._draw.condition_editor(r, 1, cat, 100)
    check(balanced(g) and #g.errors == 0, 'the window stays balanced')
    check(hasLabel(g, 'You') and hasLabel(g, 'Lyra') and hasLabel(g, 'Any Healer') and not hasLabel(g, 'Mira'), 'you and the other members stand in the list, after the roles')
    check(r.of1 == 'NAME_LYRA', 'picked: the condition is about Lyra - ' .. tostring(r.of1))
    g = fakeGui()
    setup(g, 1, draftOf('RDM', { r }))
    server()
    S.cat = cat
    M._draw.condition_editor(r, 1, cat, 100)
    check(balanced(g) and logHas(g, 'combo ##gsq-who1 = Lyra') and not hasText(g, '(!)'), 'a member who is there: shown by name, nothing to say')
    r.of1 = 'NAME_GHOST'
    g = fakeGui({ hover = true })
    setup(g, 1, draftOf('RDM', { r }))
    server()
    S.cat = cat
    M._draw.condition_editor(r, 1, cat, 100)
    check(balanced(g) and #g.errors == 0 and logHas(g, 'combo ##gsq-who1 = Ghost (not here)'), 'a member who is not there: kept, shown as "Ghost (not here)"')
    check(hasText(g, '(!)') and hasTip(g, 'who is not in your squad or party now'), 'and marked, with why: false until that member is there')
    check(r.of1 == 'NAME_GHOST', 'the rule keeps it')
    -- an older server: the list has no names, a rule that has one keeps it
    server({ 'namesubj1' })
    g = fakeGui()
    api.imgui = g
    M._draw.condition_editor(r, 1, cat, 100)
    check(balanced(g) and not hasLabel(g, 'Lyra') and r.of1 == 'NAME_GHOST', 'an older server: no names offered, the saved one stays')
    server()
end

do -- share codes: "you" travels; a member's name never does - the rule goes switched off, about its target
    setup(fakeGui(), 1, draftOf('RDM', { about('NAME_LYRA'), about('NAME_YOU'), { on = true, target = 'PARTY', cond = 'HPP_LT', arg = '50', kind = 'family', name = 'CURE' } }))
    server()
    local code = M.export_code(S.draft)
    local back = code and SC.decode(code)
    check(code ~= nil and back ~= nil, 'a set that names a member still gives a code')
    check(back and back.rules[1].of2 == nil and back.rules[1].on == false and back.rules[1].cond2 == 'TP_GTE' and back.rules[1].arg2 == '1000',
        'the name is left out: that condition is about the rule\'s target and the rule is switched off')
    check(back and back.rules[2].of2 == 'NAME_YOU' and back.rules[2].on ~= false, '"you" travels, the rule stays on')
    check(back and back.rules[3].on ~= false, 'the other rules are untouched')
    check(S.io.membersLeft == 1, 'counted for the Export box - ' .. tostring(S.io.membersLeft))
    check(S.draft.rules[1].of2 == 'NAME_LYRA' and S.draft.rules[1].on == true, 'the Rule Set itself keeps the name and stays on')
    check(code and not code:find('LYRA', 1, true), 'the name is nowhere in the code')
    check(M.export_current() == code and tostring(S.message):find('1 rule names a member of your squad by name. A name does not travel', 1, true) ~= nil and S.messageWarn == true,
        'Export says so, in gold - ' .. tostring(S.message))
    check(M.members_left_text(2):find('^2 rules name a member') ~= nil, 'and counts them')
    local got, problems = M.parse_import(code, nil, nil)
    check(got ~= nil and got.draft.rules[1].on == false and got.draft.rules[1].of2 == nil and got.draft.rules[2].of2 == 'NAME_YOU',
        'the code is imported: the rule without its name is off, "you" is kept - ' .. tostring(problems and problems[1]))

    local you = SC.encode({ job = 'RDM', name = 'X', rules = { about('NAME_YOU') } })
    check(you and you:sub(1, 3) == 'GSH' and same(SC.decode(you).rules[1], about('NAME_YOU')), '"you" alone: format 17, no new format - ' .. tostring(you and you:sub(1, 3)))
    local wide = { on = true, target = 'SELF', cond = 'ALWAYS', cond2 = 'HPP_LT', arg2 = '10', cond3 = 'HPP_LT', arg3 = '20', cond4 = 'HPP_LT', arg4 = '30',
                   cond5 = 'HPP_LT', arg5 = '40', cond6 = 'MPP_LT', arg6 = '50', of6 = 'NAME_YOU', of1 = nil, of3 = 'NAME_YOU', kind = 'family', name = 'CURE' }
    local cw = SC.encode({ job = 'RDM', name = 'X', rules = { wide } })
    check(cw and cw:sub(1, 3) == 'GSH' and same(SC.decode(cw).rules[1], wide), '"you" in the first four and in the wide conditions')
    local named, whyNot = SC.encode({ job = 'RDM', name = 'X', rules = { about('NAME_LYRA') } })
    check(named == nil and tostring(whyNot):find('unknown condition subject', 1, true) ~= nil, 'share_code.lua itself refuses a name: none can leave by mistake - ' .. tostring(whyNot))
    S.draft = draftOf('RDM', { about('NAME_YOU') })
    check(M.export_code(S.draft) ~= nil and S.io.membersLeft == 0, 'a set with only "you": nothing left out')
    -- every rule that is on names a member: no code (Import would refuse one with no rule switched on), and why
    S.draft = draftOf('RDM', { about('NAME_LYRA'), { on = false, target = 'PARTY', cond = 'HPP_LT', arg = '50', kind = 'family', name = 'CURE' } })
    local none, whyNone = M.export_code(S.draft)
    check(none == nil and tostring(whyNone):find('every rule that is switched on names a member of your squad', 1, true) ~= nil and S.io.membersLeft == 0,
        'a set whose only rules in use name a member: not exported, with the reason - ' .. tostring(whyNone))
    check(S.draft.rules[1].of2 == 'NAME_LYRA' and S.draft.rules[1].on == true, 'and the Rule Set is as it was')
    check(SC.wire(17) == 'H' and you and you:sub(1, 3) == 'GSH', 'no new share format: "you" is written as format 17 (H)')

    -- a text that names a member (the older text format carries the rule lines as they are)
    local function textOf(of) return M.export_text(draftOf('RDM', { about(of), about('NAME_YOU') })) end
    got, problems = M.parse_import(textOf('NAME_LYRA'), nil, nil)
    check(got ~= nil and got.draft.rules[1].of2 == 'NAME_LYRA' and got.draft.rules[1].on == true, 'one of your own members is kept - ' .. tostring(problems and problems[1]))
    got, problems = M.parse_import(textOf('NAME_GHOST'), nil, nil)
    check(got ~= nil and got.draft.rules[1].of2 == nil and got.draft.rules[1].on == false and got.draft.rules[1].cond2 == 'TP_GTE',
        'a member who is none of yours: imported, about the rule\'s target and switched off - ' .. tostring(problems and problems[1]))
    check(got ~= nil and table.concat(got.warnings, ' '):find('Rule 1 has a condition about Ghost, who is not one of your members', 1, true) ~= nil,
        'and said in the preview - ' .. (got and table.concat(got.warnings, ' ') or ''))
    check(got ~= nil and got.draft.rules[2].of2 == 'NAME_YOU' and got.draft.rules[2].on == true, '"you" is kept beside it')
    -- an older server: nothing about a named member can be saved there, so every one is taken off, the import is not refused
    server({ 'namesubj1' })
    got, problems = M.parse_import(you, nil, nil)
    check(got ~= nil and got.draft.rules[1].of2 == nil and got.draft.rules[1].on == false
        and table.concat(got.warnings, ' '):find('named member (You), which needs the server update', 1, true) ~= nil,
        'an older server: "you" is taken off too, the rule switched off, with the reason - ' .. tostring(problems and problems[1]))
    got, problems = M.parse_import(textOf('NAME_LYRA'), nil, nil)
    check(got ~= nil and got.draft.rules[1].of2 == nil and got.draft.rules[1].on == false and got.draft.rules[2].of2 == nil and #got.warnings >= 2,
        'and so is a member of yours - ' .. tostring(problems and problems[1]))
    server()
end

-- ================================================================= 4. Copy rule, Paste rule
section('Copy rule, Paste rule')
do
    local war = draftOf('WAR', { rule('SELF', 'HPP_LT', '50', nil, nil, 'ja', 'PROVOKE'), rule('TARGET', 'ALWAYS', nil, nil, nil, 'ja', 'BERSERK') })
    war.rules[1].id, war.rules[1].gs = 'r1', 'Tank'
    setup(fakeGui(), 4, war)
    server()
    S.ruleClip = nil
    check(M.rule_clip() == nil, 'nothing is copied at first')
    local at, whyNot = M.paste_rule(war, 1)
    check(at == 1 and whyNot ~= nil and #war.rules == 2 and not war.dirty, 'Paste with nothing copied does nothing, and says so - ' .. tostring(whyNot))
    local ok, noSel = M.copy_rule(war, nil)
    check(not ok and noSel == 'select a rule first', 'Copy without a selected rule')
    ok = M.copy_rule(war, 1)
    local clip = M.rule_clip()
    check(ok and clip ~= nil and clip.job == 'WAR' and clip.set == 'X' and clip.rule ~= war.rules[1] and clip.rule.id == nil and clip.rule.name == 'PROVOKE'
        and clip.rule.gs == 'Tank', 'Copy keeps a copy of its own, without the rule\'s id, with its gear set')
    check(not war.dirty, 'Copy changes nothing in the set')
    war.rules[1].name = 'WARCRY'
    check(M.rule_clip().rule.name == 'PROVOKE', 'a later change of the rule does not change the copy')

    -- into another job's set, for another member
    local rdm = draftOf('RDM', { rule('PARTY', 'HPP_LT', '50', nil, nil, 'family', 'CURE'), rule('TARGET', 'ALWAYS', nil, nil, nil, 'family', 'DIA'), rule('SELF', 'ALWAYS', nil, nil, nil, 'family', 'PROTECT') })
    M.switch_mate(1)
    setup(fakeGui(), 1, rdm)
    server()
    check(M.rule_clip() ~= nil and M.rule_clip().rule.name == 'PROVOKE', 'the copy is still there for another member, job and set')
    at, whyNot = M.paste_rule(rdm, 2)
    check(at == 3 and whyNot == nil and #rdm.rules == 4 and rdm.rules[3].name == 'PROVOKE' and rdm.rules[4].name == 'PROTECT' and rdm.dirty == true,
        'Paste puts it after the selected rule, selected, not saved')
    check(rdm.rules[3] ~= M.rule_clip().rule and rdm.rules[3].id == nil, 'a copy of its own again, without an id')
    check(rdm.rules[3].pastedFrom == 'WAR' and M.rule_clip().rule.pastedFrom == nil, 'the row remembers the job it came from (the copy itself does not)')
    check(M.encode_rule(rdm.rules[3]) == M.encode_rule(M.rule_clip().rule), 'which is never sent: the rule line is the copied rule\'s')
    at = M.paste_rule(rdm, 4)
    check(at == 5 and #rdm.rules == 5 and rdm.rules[5].name == 'PROVOKE' and rdm.rules[5] ~= rdm.rules[3], 'and it can be pasted again')
    at = M.paste_rule(rdm, nil)
    check(at == 6 and #rdm.rules == 6, 'without a selected rule: at the end')

    -- marked: the job does not have the action
    local line, refused = M.rule_job_problem(rdm.rules[3], rdm, S.cat, M.mate())
    check(line == 'RDM cannot use this: change the action or remove the rule' and refused == false, 'a Warrior\'s ability in a Red Mage\'s set is marked - ' .. tostring(line))
    check(M.rule_job_problem(rdm.rules[1], rdm, S.cat, M.mate()) == nil, 'the set\'s own rules are not')
    check(M.rule_job_mark(rdm.rules[3], rdm, S.cat, M.mate()) == line, 'shown for the pasted rule')
    -- a set's own row for a support job the mate does not have (the Stock sets have them): as before, no mark in the list
    local stockRow = rule('TARGET', 'ALWAYS', nil, nil, nil, 'ja', 'SNEAK_ATTACK')
    check(M.rule_job_problem(stockRow, rdm, S.cat, M.mate()) ~= nil and M.rule_job_mark(stockRow, rdm, S.cat, M.mate()) == nil,
        'a row of the set itself that needs another support job is not marked in the list (its own note says it, as before)')
    do
        M.copy_rule(rdm, 1)
        local sameJob = draftOf('RDM', { rule('SELF', 'ALWAYS', nil, nil, nil, 'family', 'PROTECT') })
        local pastedAt = M.paste_rule(sameJob, 1)
        check(sameJob.rules[pastedAt].pastedFrom == nil, 'pasted into a set of the same job: nothing to remember')
        M.copy_rule(rdm, 3)
        check(M.rule_clip().rule.pastedFrom == nil and M.rule_clip().job == 'RDM', 'a pasted rule copied again starts anew')
        M.copy_rule(war, 1)
        M.rule_clip().rule.name = 'PROVOKE'
    end
    check(M.check_draft(rdm, S.cat) == nil, 'it does not stop the editor\'s check - ' .. tostring(M.check_draft(rdm, S.cat)))
    local _, problems = onServer(rdm.rules[3], 'RDM')
    check(#problems == 0, 'nor the server\'s: the set is saved, the rule is left out when the mate is called - ' .. tostring(problems[1]))
    check(M.rule_job_problem(rule('SELF', 'ALWAYS', nil, nil, nil, 'spell', 'UTSUSEMI_ICHI'), rdm, S.cat, M.mate()) ~= nil, 'a spell of another job is marked')
    check(M.rule_job_problem(rule('SELF', 'ALWAYS', nil, nil, nil, 'spell', 'REFRESH'), rdm, S.cat, M.mate()) == nil, 'a spell the job learns later is not (the action\'s note says when)')
    check(M.rule_job_problem(rule('SELF', 'ALWAYS', nil, nil, nil, 'spell', 'CURE'), rdm, S.cat, M.mate()) == nil, 'a spell it has is not')
    check(M.rule_job_problem(rule('TARGET', 'ALWAYS', nil, nil, nil, 'family', 'UTSUSEMI'), rdm, S.cat, M.mate()) ~= nil, 'a spell family with nothing for the job is marked')
    check(M.rule_job_problem(rule('PARTY', 'ALWAYS', nil, nil, nil, 'family', 'CURE'), rdm, S.cat, M.mate()) == nil, 'a family it has is not')
    check(M.rule_job_problem({ on = true, target = 'TARGET', cond = 'ALWAYS', kind = 'threnweak' }, rdm, S.cat, M.mate()) ~= nil, 'Best Threnody in a Red Mage\'s set is marked')
    check(M.rule_job_problem({ on = true, target = 'SELF', cond = 'ALWAYS', kind = 'sata', name = 'BEST' }, rdm, S.cat, M.mate()) ~= nil, 'Sneak + Trick Attack too')
    check(M.rule_job_problem({ opaque = true, text = '?' }, rdm, S.cat, M.mate()) == nil, 'a rule the editor cannot show is not judged')

    -- what the server refuses is said before the save
    local pact = { on = true, target = 'TARGET', cond = 'ALWAYS', kind = 'pact', name = 'PREDATOR_CLAWS' }
    line, refused = M.rule_job_problem(pact, rdm, S.cat, M.mate())
    check(refused == true and line:find('RDM cannot use this (a Blood Pact needs a Summoner Rule Set)', 1, true) ~= nil, 'a Blood Pact in a Red Mage\'s set: the server refuses it - ' .. tostring(line))
    local blocked = draftOf('RDM', { rdm.rules[1], pact })
    check(tostring(M.check_draft(blocked, S.cat)):find('rule 2: RDM cannot use this', 1, true) ~= nil, 'the editor\'s check names the rule - ' .. tostring(M.check_draft(blocked, S.cat)))
    _, problems = onServer(pact, 'RDM')
    check(#problems > 0 and table.concat(problems, ' '):find('needs a Summoner', 1, true) ~= nil, 'as the server would - ' .. tostring(problems[1]))
    check(M.rule_job_refused(pact, 'SMN') == nil, 'a Summoner\'s set takes it')
    local fight = { on = true, target = 'SELF', cond = 'ALWAYS', kind = 'pet', name = 'FIGHT' }
    check(M.rule_job_refused(fight, 'RDM') ~= nil and M.rule_job_refused(fight, 'BST') == nil, 'a pet command: only a job with a pet')
    _, problems = onServer(fight, 'RDM')
    check(#problems > 0, 'the server refuses it for a Red Mage too - ' .. tostring(problems[1]))
    check(M.rule_job_refused({ on = true, target = 'SELF', cond = 'ALWAYS', kind = 'pet', name = 'REPAIR' }, 'BST') ~= nil, 'a command the job does not have')
    check(M.rule_job_refused({ on = true, target = 'SELF', cond = 'ALWAYS', kind = 'pet', name = 'CALL__GARUDA' }, 'BST') ~= nil
        and M.rule_job_refused({ on = true, target = 'SELF', cond = 'ALWAYS', kind = 'pet', name = 'CALL__GARUDA' }, 'SMN') == nil
        and M.rule_job_refused({ on = true, target = 'SELF', cond = 'ALWAYS', kind = 'pet', name = 'CALL__TIGER_FAMILIAR' }, 'BST') == nil, 'a choice that is another job\'s')
    _, problems = onServer({ on = true, target = 'SELF', cond = 'ALWAYS', kind = 'pet', name = 'CALL__GARUDA' }, 'BST')
    check(#problems > 0, 'the server refuses another job\'s choice too - ' .. tostring(problems[1]))

    -- limits
    local full = draftOf('RDM', {})
    for i = 1, M.MAX_RULES do full.rules[i] = rule('SELF', 'ALWAYS', nil, nil, nil, 'family', 'PROTECT') end
    at, whyNot = M.paste_rule(full, 2)
    check(at == 2 and #full.rules == M.MAX_RULES and tostring(whyNot):find('at most 32 rules', 1, true) ~= nil, 'a full set takes no more - ' .. tostring(whyNot))
    local held = draftOf('RDM', {}, { held = { { pos = 1, text = 'h' }, { pos = 2, text = 'h' } } })
    for i = 1, M.MAX_RULES - 2 do held.rules[i] = rule('SELF', 'ALWAYS', nil, nil, nil, 'family', 'PROTECT') end
    at, whyNot = M.paste_rule(held, 1)
    check(at == 1 and #held.rules == M.MAX_RULES - 2 and whyNot ~= nil, 'held rows count toward the limit')
    local ro = draftOf('RDM', { rule('SELF', 'ALWAYS', nil, nil, nil, 'family', 'PROTECT') }, { readonly = true })
    at, whyNot = M.paste_rule(ro, 1)
    check(at == 1 and #ro.rules == 1 and not ro.dirty and tostring(whyNot):find('read-only', 1, true) ~= nil, 'a read-only set takes none')
    ok = M.copy_rule(ro, 1)
    check(ok and M.rule_clip().rule.name == 'PROTECT', 'but its rules can be copied')
    local kept = draftOf('RDM', { { opaque = true, text = '1,?', on = true }, rule('SELF', 'ALWAYS', nil, nil, nil, 'family', 'SHELL') }, { uneditable = true })
    ok, whyNot = M.copy_rule(kept, 1)
    check(not ok and tostring(whyNot):find('cannot show', 1, true) ~= nil and M.rule_clip().rule.name == 'PROTECT', 'a rule the editor cannot show is not copied (the copy before stays)')
    at, whyNot = M.paste_rule(kept, 2)
    check(at == 2 and #kept.rules == 2 and whyNot ~= nil, 'and a set with such a rule takes none, as Duplicate')
    check(M.duplicate_rule(kept, 2) == 2 and #kept.rules == 2, '(Duplicate refuses there too)')

    -- a gear set of another job: the warning of before
    M.copy_rule(war, 1)
    local own = draftOf('RDM', { rule('PARTY', 'HPP_LT', '50', nil, nil, 'family', 'CURE') })
    at = M.paste_rule(own, 1)
    check(own.rules[at].gs == 'Tank', 'the gear set\'s name comes along (the editor says "No gear set named" when the job has none of that name)')
end

section('Copy rule and Paste rule in the window')
do
    local rdm = draftOf('RDM', { rule('PARTY', 'HPP_LT', '50', nil, nil, 'family', 'CURE'), rule('TARGET', 'ALWAYS', nil, nil, nil, 'family', 'DIA') })
    local g = fakeGui({ combos = { ['##gsq-rulemore'] = true } })
    setup(g, 1, rdm)
    server()
    S.ruleClip, S.browse = nil, nil
    S.sel = 2
    g.picks['##gsq-rulemore'] = 'Copy rule'
    local ok, err = pcall(M.draw)
    check(ok and balanced(g), 'the editor draws: ' .. tostring(err))
    check(hasLabel(g, 'Duplicate') and hasLabel(g, 'Copy rule') and hasLabel(g, 'Paste rule') and hasLabel(g, 'Move to top'), 'More: Duplicate, Copy rule, Paste rule, Move to top / bottom')
    check(M.rule_clip() ~= nil and M.rule_clip().rule.name == 'DIA' and M.rule_clip().job == 'RDM', 'Copy rule copies the selected rule')
    check(tostring(S.message):find('Rule copied', 1, true) ~= nil and S.messageOk, 'and says so - ' .. tostring(S.message))
    check(#rdm.rules == 2 and not rdm.dirty, 'nothing changed')

    -- another job's set, read-only: its own Copy rule button
    S.browse = { job = 'WAR', num = 9, hdr = { num = 9, name = 'War set' }, sel = 2, cat = CAT[4],
                 rules = { rule('SELF', 'HPP_LT', '50', nil, nil, 'ja', 'BERSERK'), rule('TARGET', 'ALWAYS', nil, nil, nil, 'ja', 'PROVOKE'), { opaque = true, text = '1,?', on = true } } }
    g = fakeGui()
    api.imgui = g
    g.clicks['Copy rule##gsq-copyrule-browse'] = true
    ok, err = pcall(M.draw)
    check(ok and balanced(g), 'another job\'s set draws: ' .. tostring(err))
    check(hasLabel(g, 'Copy rule##gsq-copyrule-browse') and not hasLabel(g, 'Paste rule'), 'it has Copy rule, and no Paste')
    check(M.rule_clip().job == 'WAR' and M.rule_clip().rule.name == 'PROVOKE' and M.rule_clip().set == 'War set', 'the selected rule of that set is copied')
    check(not hasText(g, 'cannot use this'), 'nothing is marked in another job\'s own set')
    S.browse.sel = 3
    g = fakeGui()
    api.imgui = g
    g.clicks['Copy rule##gsq-copyrule-browse'] = true
    pcall(M.draw)
    check(M.rule_clip().rule.name == 'PROVOKE' and tostring(S.message):find('Not copied', 1, true) ~= nil and not S.messageOk, 'a rule the editor cannot show: not copied, said in red - ' .. tostring(S.message))

    -- back in the mate's own set: Paste rule
    S.browse = nil
    S.sel = 1
    g = fakeGui({ combos = { ['##gsq-rulemore'] = true }, hover = true })
    api.imgui = g
    g.picks['##gsq-rulemore'] = 'Paste rule'
    ok, err = pcall(M.draw)
    check(ok and balanced(g), 'the editor draws: ' .. tostring(err))
    check(#rdm.rules == 3 and rdm.rules[2].name == 'PROVOKE' and S.sel == 2 and rdm.dirty == true, 'Paste rule: after the selected rule, selected, not saved')
    check(tostring(S.message):find('Pasted after the selected rule. Saved only when you press Save.', 1, true) ~= nil, 'it says so - ' .. tostring(S.message))
    check(tostring(S.message):find('RDM cannot use this', 1, true) ~= nil and S.messageWarn == true, 'and that the job cannot use it (in gold: it was pasted)')
    check(hasTip(g, 'Puts the copied rule after the selected one'), 'the tooltip of Paste rule says what is copied')
    g = fakeGui()
    api.imgui = g
    ok, err = pcall(M.draw)
    check(ok and balanced(g) and g.formats == 0, 'drawn again, balanced, no format call: ' .. tostring(err))
    local marks = 0
    for _, t in ipairs(g.texts) do if tostring(t):find('RDM cannot use this: change the action or remove the rule', 1, true) then marks = marks + 1 end end
    check(marks >= 2, 'the rule is marked in the rule list and over its fields - ' .. marks)

    -- a row of the set itself for a support job the mate does not have: no mark, as before
    do
        local own = draftOf('RDM', { rule('PARTY', 'HPP_LT', '50', nil, nil, 'family', 'CURE'), rule('TARGET', 'ALWAYS', nil, nil, nil, 'ja', 'SNEAK_ATTACK') })
        local g2 = fakeGui()
        setup(g2, 1, own)
        server()
        S.sel = 2
        local ok2, err2 = pcall(M.draw)
        check(ok2 and balanced(g2) and not hasText(g2, 'RDM cannot use this'), 'the Stock sets\' support job rows are not marked: ' .. tostring(err2))
        setup(fakeGui(), 1, rdm)
        server()
        S.sel = 2
    end

    -- a rule the server refuses: red, and the Save check names it
    rdm.rules[2] = { on = true, target = 'TARGET', cond = 'ALWAYS', kind = 'pact', name = 'PREDATOR_CLAWS' }
    g = fakeGui()
    api.imgui = g
    ok, err = pcall(M.draw)
    check(ok and balanced(g), 'drawn with a Blood Pact pasted: ' .. tostring(err))
    check(hasText(g, 'a Blood Pact needs a Summoner Rule Set') and hasText(g, 'The server does not save the Rule Set with it'), 'said over the rule\'s fields')
    check(tostring(M.check_draft(rdm, S.cat)):find('rule 2: RDM cannot use this', 1, true) ~= nil, 'and by the check before the save')

    -- a read-only set in the editor (not another job's): Copy rule only
    local ro = draftOf('RDM', { rule('PARTY', 'HPP_LT', '50', nil, nil, 'family', 'CURE') }, { readonly = true })
    g = fakeGui()
    setup(g, 1, ro)
    server()
    g.clicks['Copy rule##gsq-copyrule-ro'] = true
    ok, err = pcall(M.draw)
    check(ok and balanced(g) and hasLabel(g, 'Copy rule##gsq-copyrule-ro') and not hasLabel(g, 'Add rule'), 'a read-only set: Copy rule, no other list button - ' .. tostring(err))
    check(M.rule_clip().rule.name == 'CURE', 'and it copies')
end

print(string.format('\n%d checks passed, %d failed', passed, failed))
os.exit(failed == 0 and 0 or 1)
]==]
local chunk = assert((loadstring or load)(base:sub(1, cut) .. '\n' .. body, '@test_gambits_sugg_1230.lua'))
chunk(...)
