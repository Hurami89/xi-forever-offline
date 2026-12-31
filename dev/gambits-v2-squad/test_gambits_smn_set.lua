-- Gambits 0.4.73 (2026-12-30, Discord squad-suggestions): a gear set on a Blood Pact rule (server cap pactgear1), and the
-- Summoner settings a Rule Set carries (server cap smnset1; the share code's format 18, "I"). Stand-in tests, no game, no
-- Ashita: share_code.lua by itself, and the editor's own functions read out of squad_editor.lua and run with stand-ins
-- for the window; with a server folder, the editor's words go through the real gambits_squad.lua.
--   luajit test_gambits_smn_set.lua <kit>/addons-src/Gambits [<server root>]
local ADDON = assert(arg[1], 'usage: test_gambits_smn_set.lua addon-dir [server root]')
local SERVER = arg[2]
package.path = ADDON .. '/?.lua;' .. package.path
local passed, failed = 0, 0
local function check(c, l) if c then passed = passed + 1 else failed = failed + 1; io.write('FAIL: ', tostring(l), '\n') end end
local function section(n) io.write('\n== ', n, '\n') end
local function readAll(p) local f = assert(io.open(p, 'rb')); local s = f:read('*a'); f:close(); return (s:gsub('\r\n', '\n')) end

local SC = dofile(ADDON .. '/share_code.lua')
local src = readAll(ADDON .. '/squad_editor.lua')

-- ================================================================= the share code
section('the share code: the Summoner settings a set carries (format 18, "I")')
local rules = {
    { on = true, target = 'ENEMY', cond = 'ALWAYS', kind = 'pact', name = 'CLAW', gs = 'BP damage' },
    { on = true, target = 'PARTY', cond = 'NOT_STATUS', arg = 'HASTE', kind = 'pact', name = 'HASTEGA' },
}
local plain = SC.encode({ job = 'SMN', name = 'Pacts', rules = rules })
check(type(plain) == 'string' and plain:match('^GSA') ~= nil, 'a pact rule with a gear set and no Summoner settings: format 10, as a spell\'s: ' .. tostring(plain))
check(SC.encode({ job = 'SMN', name = 'Pacts', rules = rules, smn = {} }) == plain, 'an empty smn table changes nothing: the same code, byte for byte')
local back0 = SC.decode(plain)
check(back0 ~= nil and back0.smn == nil and back0.rules[1].gs == 'BP damage' and back0.rules[1].kind == 'pact', 'it reads back, with the pact\'s gear set and no settings')

local function trip(smn)
    local code, why = SC.encode({ job = 'SMN', name = 'Pacts', rules = rules, smn = smn })
    local back, bwhy = SC.decode(code or '')
    return code, back, why or bwhy
end
for _, smn in ipairs({ { avatar = 0 }, { avatar = 5 }, { avatar = 9 }, { avatar = 10 }, { avatar = 11 }, { engage = true }, { engage = false }, { between = 0 },
    { between = 2 }, { avatar = 5, engage = false, between = 1 }, { avatar = 0, engage = true, between = 0 } }) do
    local code, back, why = trip(smn)
    local got = back and back.smn or {}
    check(code ~= nil and code:match('^GSI') ~= nil and got.avatar == smn.avatar and got.engage == smn.engage and got.between == smn.between
        and SC.encode(back) == code and back.rules[1].gs == 'BP damage' and #back.rules == 2,
        string.format('avatar %s, attacks %s, between %s: written "I", read back the same (%s)', tostring(smn.avatar), tostring(smn.engage), tostring(smn.between), tostring(why)))
end
check(SC.VERSION >= 18 and SC.SMN_FORMAT == 18 and SC.wire(18) == 'I', 'this file writes and reads format 18')
check(select(2, SC.encode({ job = 'SMN', name = 'x', rules = rules, smn = { avatar = 12 } })) ~= nil and SC.encode({ job = 'SMN', name = 'x', rules = rules, smn = { avatar = 12 } }) == nil,
    'an avatar that is none is refused, not sent wrong')
check(SC.encode({ job = 'SMN', name = 'x', rules = rules, smn = { between = 3 } }) == nil and SC.encode({ job = 'SMN', name = 'x', rules = rules, smn = { engage = 1 } }) == nil,
    'so are a between pulls and a normal attacks that are no choice')
check(SC.encode({ job = 'WHM', name = 'x', rules = { { on = true, target = 'PARTY', cond = 'HPP_LT', arg = '50', kind = 'family', name = 'CURE' } }, smn = { avatar = 5 } }) == nil,
    'Summoner settings on another job\'s set are refused')
local full = trip({ avatar = 5, engage = false, between = 1 })
local broken = full:sub(1, #full - 3) .. (full:sub(-3, -3) == 'z' and 'y' or 'z') .. full:sub(-2)
check(SC.decode(broken) == nil, 'a changed code is refused (the check number)')
local _, future = SC.decode((full:gsub('^GSI', 'GSK')))
check(tostring(future):find('update Gambits', 1, true) ~= nil, 'GSK (the next format) asks for an update')
-- format 17 ("H": the party roles as condition subjects) was made at the same time by another change. Without that change
-- this file does not write it and a GSH code asks for an update; with it, 17 is one of this file's own formats
local ROLES = SC.SUBJECTS[5] ~= nil
if not ROLES then
    local _, free = SC.decode((plain:gsub('^GSA', 'GSH')))
    check(SC.FREE_FORMATS[17] == true and tostring(free):find('newer Gambits', 1, true) ~= nil, 'GSH (format 17, not written by this Gambits) asks for an update too')
else
    check(SC.FREE_FORMATS[17] == nil and SC.SUBJECTS[6] == 'ROLE_HEALER', 'with the party roles as subjects, format 17 is this file\'s own')
end

section('format 18 is laid out as format 17: "I" means one layout, with or without the party roles as subjects')
do
    -- a Gambits that knows the roles as subjects 5-9: this file itself, or this file with the five names added
    local Newer = SC
    if not ROLES then
        local text, n1 = readAll(ADDON .. '/share_code.lua'):gsub("C%.SUBJECTS = { 'SELF', 'ENEMY', 'ENEMY_TARGET', 'PET' }",
            "C.SUBJECTS = { 'SELF', 'ENEMY', 'ENEMY_TARGET', 'PET', 'ROLE_TANK', 'ROLE_HEALER', 'ROLE_MELEE', 'ROLE_MAGE', 'ROLE_RANGED' }", 1)
        local n2
        text, n2 = text:gsub('C%.SUBJECTS_16 = #C%.SUBJECTS', 'C.SUBJECTS_16 = 4', 1)
        check(n1 == 1 and n2 == 1, 'the stand-in for a Gambits with role subjects could be made')
        Newer = assert((loadstring or load)(text, '=share_code.lua with role subjects'))()
    end

    local function same(a, b)
        for _, key in ipairs({ 'target', 'cond', 'arg', 'cond2', 'arg2', 'of1', 'of2', 'cond5', 'arg5', 'of5', 'kind', 'name', 'gs' }) do
            if a[key] ~= b[key] then
                return false, key
            end
        end

        return true
    end
    -- "Party: HP below 50% and Any Healer: MP below 35% -> Healing Ruby", one more condition about the Tank among the wide
    -- ones, and Summoner settings on the set
    local roleRule = { on = true, target = 'PARTY', cond = 'HPP_LT', arg = '50', cond2 = 'MPP_LT', arg2 = '35', of2 = 'ROLE_HEALER',
        cond5 = 'HPP_LT', arg5 = '80', of5 = 'ROLE_TANK', kind = 'pact', name = 'HEALING_RUBY', gs = 'BP damage' }
    local both = { job = 'SMN', name = 'Roles', rules = { roleRule, rules[1] }, smn = { avatar = 1, engage = false, between = 2 } }
    local code, why = Newer.encode(both)
    local back, bwhy = Newer.decode(code or '')
    check(code ~= nil and code:match('^GSI') ~= nil, 'a Summoner set with a role subject and Summoner settings: one code, format 18: ' .. tostring(code or why))
    check(back ~= nil and same(back.rules[1], roleRule) and same(back.rules[2], rules[1]) and back.smn ~= nil and back.smn.avatar == 1 and back.smn.engage == false
        and back.smn.between == 2, 'it imports unchanged: the role subjects, the pact\'s gear set and the three settings: ' .. tostring(bwhy))
    check(back ~= nil and Newer.encode(back) == code, 'and exports to the same code again')
    if ROLES then
        local rolesOnly = SC.encode({ job = 'SMN', name = 'Roles', rules = { roleRule, rules[1] } })
        check(rolesOnly ~= nil and rolesOnly:match('^GSH') ~= nil and SC.decode(rolesOnly).smn == nil and same(SC.decode(rolesOnly).rules[1], roleRule),
            'the same set without Summoner settings stays format 17 ("H")')
    end

    -- a set without role subjects: the same "I" code from both, read the same by both
    local pet = { on = true, target = 'SELF', cond = 'HPP_LT', arg = '50', of1 = 'PET', cond2 = 'MPP_LT', arg2 = '30', of2 = 'SELF', kind = 'pact', name = 'HEALING_RUBY' }
    local plainI = { job = 'SMN', name = 'Pets', rules = { pet }, smn = { avatar = 5 } }
    local mine, theirs = SC.encode(plainI), Newer.encode(plainI)
    check(mine ~= nil and mine == theirs and mine:match('^GSI') ~= nil, 'without a role subject both write the very same "I" code: ' .. tostring(mine) .. ' / ' .. tostring(theirs))
    local a, b = SC.decode(mine or ''), Newer.decode(mine or '')
    check(a ~= nil and b ~= nil and a.rules[1].of1 == 'PET' and a.rules[1].of2 == 'SELF' and b.rules[1].of1 == 'PET' and a.smn.avatar == 5 and b.smn.avatar == 5,
        'and both read it the same (its subjects take 4 bits each)')

    if not ROLES then
        -- this Gambits without the roles, given the code with them: refused with a reason, never read as another subject
        local okD, none, whyD = pcall(SC.decode, code or '')
        check(okD and none == nil and tostring(whyD):find('update Gambits', 1, true) ~= nil and tostring(whyD):find('unknown condition subject', 1, true) ~= nil,
            'a role subject this Gambits does not know: "update Gambits", nothing is read: ' .. tostring(whyD))
    end
end

section('an older Gambits and the new codes; this Gambits and the old codes')
-- the share_code.lua of before, as far as the format goes: it knows 1-16
local olderText = readAll(ADDON .. '/share_code.lua'):gsub('C%.VERSION = %d+', 'C.VERSION = 16', 1)
local Older = assert((loadstring or load)(olderText, '=share_code.lua of 0.4.72'))()
local none, why16 = Older.decode(full)
check(Older.VERSION == 16 and none == nil and tostring(why16):find('newer Gambits', 1, true) ~= nil and tostring(why16):find('update Gambits', 1, true) ~= nil,
    'a code with Summoner settings in an older Gambits: refused with "update Gambits", nothing half read: ' .. tostring(why16))
check(Older.decode(plain) ~= nil and Older.decode(plain).rules[1].gs == 'BP damage', 'a set without them is a code the older Gambits still reads')
for _, old in ipairs({
    { job = 'WHM', name = 'Healer', rules = { { on = true, target = 'PARTY', cond = 'HPP_LT', arg = '50', kind = 'family', name = 'CURE' } } },
    { job = 'WHM', name = 'Healer', gear = { fight = 'TP' }, rules = { { on = true, target = 'PARTY', cond = 'HPP_LT', arg = '50', kind = 'family', name = 'CURE', gs = 'Cure', gss = 'Fast Cast' } } },
    { job = 'SMN', name = 'Old pacts', rules = { { on = true, target = 'ENEMY', cond = 'ALWAYS', kind = 'pact', name = 'CLAW' } } },
}) do
    local code = Older.encode(old)
    local back = SC.decode(code)
    check(code ~= nil and SC.encode(old) == code and back ~= nil and back.smn == nil and #back.rules == #old.rules,
        'an older code (' .. tostring(code and code:sub(1, 3)) .. ') is read as before, and written the same, byte for byte')
end

-- ================================================================= the editor's own functions
-- a block of squad_editor.lua, run with stand-ins for the window (the upvalues it uses, by name)
local function cut(from, to)
    local a = assert(src:find(from, 1, true), 'squad_editor.lua: not found: ' .. from)
    local b = assert(src:find(to, a + #from, true), 'squad_editor.lua: not found: ' .. to)
    return src:sub(a, b - 1)
end

local CAPS, SENT, SAID, DRAWN, PICK, clock, BUSY = {}, {}, {}, {}, {}, 1000, false
local S = {}
local M = { theme = { secondary = 'grey', gold = 'gold' }, cap = function(word) return CAPS[word] == true end,
    SMN_AVATARS = { [0] = 'Auto (weakness)', 'Carbuncle', 'Ifrit', 'Titan', 'Leviathan', 'Garuda', 'Shiva', 'Ramuh', 'Fenrir', 'Keep current', 'None: only for pacts', 'Diabolos' },
    SMN_BETWEEN = { [0] = 'Keep it out', 'Release it', 'Release when MP < 50%' } }
local T = { busy = function() return BUSY end }
local g = { TextDisabled = function(text) DRAWN[#DRAWN + 1] = 'grey:' .. tostring(text) end, TextColored = function(_, text) DRAWN[#DRAWN + 1] = 'gold:' .. tostring(text) end,
    SameLine = function() end, SetCursorPosX = function() end }
local function read_request(words, onItems, onFail)
    SENT[#SENT + 1] = { words = table.concat(words, ' '), ok = onItems, fail = onFail }
    BUSY = true -- (as in the window: one question at a time, until its answer has come)
end
local env = { M, S, T, function() return clock end, read_request, function() SAID[#SAID + 1] = 'busy'; return false end,
    function(text) SAID[#SAID + 1] = text end, function() return g end, function(n) return n end, function() end, function() end,
    function(id, current) DRAWN[#DRAWN + 1] = 'combo:' .. id .. '=' .. tostring(current); if PICK[id] ~= nil then return PICK[id] end return current end,
    function() end, function(_, text) DRAWN[#DRAWN + 1] = 'text:' .. tostring(text) end, function(text) DRAWN[#DRAWN + 1] = 'label:' .. tostring(text) end }
local HEAD = 'local M, S, T, now, read_request, busy_say, say, imgui, s, same, width, combo, tooltip, wrapped, label_text = ...\n'
assert((loadstring or load)(HEAD .. cut('M.SMNSET_FROM = {', 'function M.smn_dirty()'), '=squad_editor.lua smnset'))((unpack or table.unpack)(env))
local function answer(n, line) -- the server's answer to request n: one line of fields
    local f = {}
    for word in (line .. '|'):gmatch('(.-)|') do f[#f + 1] = word end
    BUSY = false
    return SENT[n].ok({ f })
end

section('the editor: what a Rule Set carries is asked for, kept and worded')
check(M.smnset_ready() == false and M.smnset_get(6) == nil and #SENT == 0, 'a server without smnset1: nothing is asked')
CAPS.smnset1 = true
check(M.smnset_get(6) == nil and #SENT == 1 and SENT[1].words == 'smnmode 6', 'a saved set: asked for once: ' .. tostring(SENT[1] and SENT[1].words))
check(M.smnset_get(6) == nil and #SENT == 1, 'not asked again while the answer is on its way')
check(answer(1, 'GSQ|1|smnmode|5|0|-') == nil and S.smnSet.modes[6].avatar == 5 and S.smnSet.modes[6].engage == false and S.smnSet.modes[6].between == nil,
    'the answer: Garuda, normal attacks Off, between pulls not in the set')
check(M.smnset_get(6) ~= nil and #SENT == 1, 'known: not asked again')
check(M.smnset_text(S.smnSet.modes[6]) == 'default avatar Garuda, normal attacks Off', 'in words: ' .. M.smnset_text(S.smnSet.modes[6]))
check(M.smnset_text({ avatar = 0, engage = true, between = 2 }) == 'default avatar Auto (weakness), normal attacks On, between pulls Release when MP < 50%', 'all three in words')
check(table.concat({ M.smnset_words({ avatar = 0, engage = true }) }, ' ') == '0 1 -' and table.concat({ M.smnset_words(nil) }, ' ') == '- - -', 'the wire\'s three words')
check(M.smnset_any({}) == false and M.smnset_any({ avatar = 0 }) == true and M.smnset_any({ engage = false }) == true and M.smnset_any(nil) == false,
    'Auto and Off are values: a set that carries them carries something')
check(select(1, M.smnset_take(7, { { 'GSQ', '1', 'gmode', '-' } })) == false, 'another kind of answer is not taken')
check(M.smnset_get(0) == nil and M.smnset_get(-1) == nil and #SENT == 1, 'an unsaved set and a built-in one are never asked about')

section('the editor: which Rule Set may carry them')
S.draft = { num = 6, job = 'SMN', name = 'Pacts' }
check(M.smnset_draft() == S.draft, 'a saved Summoner set that is open')
S.draft = { num = 0, job = 'SMN' }; check(M.smnset_draft() == nil, 'not one that is not saved yet')
S.draft = { num = 6, job = 'WHM' }; check(M.smnset_draft() == nil, 'not another job\'s')
S.draft = { num = 6, job = 'SMN', stockView = true }; check(M.smnset_draft() == nil, 'not the Stock view')
S.draft = nil; check(M.smnset_draft() == nil, 'not without a set open')

section('the editor: one setting chosen is saved on the set at once')
check(M.smnset_put(6, 'between', 2) == true and SENT[2].words == 'smnmodeset 6 5 0 2', 'between pulls added, the other two as the set has them: ' .. SENT[2].words)
answer(2, 'GSQ|2|smnmode|5|0|2')
check(S.smnSet.modes[6].between == 2, 'the server\'s answer is what is shown')
check(M.smnset_put(6, 'avatar', nil) == true and SENT[3].words == 'smnmodeset 6 - 0 2', 'the avatar taken out of the set (back to the mate\'s own): ' .. SENT[3].words)
answer(3, 'GSQ|3|smnmode|-|0|2')
check(S.smnSet.modes[6].avatar == nil and S.smnSet.modes[6].engage == false, 'taken out')
BUSY = true
check(M.smnset_put(6, 'engage', true) == false and #SENT == 3 and SAID[#SAID] == 'busy', 'while the editor talks to the server: not sent, said')
BUSY = false
M.smnset_put(6, 'engage', true)
BUSY = false
SENT[4].fail('x', 'x', { error = 'not your Rule Set' })
check(tostring(SAID[#SAID]):find('not saved on the Rule Set: not your Rule Set', 1, true) ~= nil and S.smnSet.modes[6].engage == false, 'a refusal is said, and nothing changes here')

section('the Summoner section: Mate\'s own or This Rule Set, beside each of the three')
local setD = { num = 6, job = 'SMN', name = 'Pacts' }
DRAWN, PICK = {}, {}
M.smnset_from('avatar', nil, nil, 3)
check(#DRAWN == 0, 'no saved Summoner set open: no choice is drawn')
M.smnset_from('avatar', setD, nil, 3)
check(#DRAWN == 0, 'what the set carries is not known yet: no choice is drawn')
M.smnset_from('avatar', setD, S.smnSet.modes[6], 3)
check(DRAWN[1] == 'combo:##gsq-smn-from-avatar=0' and #SENT == 4, 'the set does not carry the avatar: "Mate\'s own" is shown, nothing is sent')
DRAWN = {}
M.smnset_from('between', setD, S.smnSet.modes[6], 0)
check(DRAWN[1] == 'combo:##gsq-smn-from-between=1', 'it carries between pulls: "This Rule Set" is shown')
PICK['##gsq-smn-from-avatar'] = 1
M.smnset_from('avatar', setD, S.smnSet.modes[6], 3)
check(SENT[5] and SENT[5].words == 'smnmodeset 6 3 0 2', 'This Rule Set chosen: the mate\'s own value (Titan) goes into the set: ' .. tostring(SENT[5] and SENT[5].words))
answer(5, 'GSQ|5|smnmode|3|0|2')
PICK = { ['##gsq-smn-from-between'] = 0 }
M.smnset_from('between', setD, S.smnSet.modes[6], 0)
check(SENT[6] and SENT[6].words == 'smnmodeset 6 3 0 -', 'Mate\'s own chosen: taken out of the set: ' .. tostring(SENT[6] and SENT[6].words))
answer(6, 'GSQ|6|smnmode|3|0|-')
PICK, DRAWN = { ['##gsq-smn-from-avatar'] = 0 }, {}
M.smnset_from('avatar', { num = 6, job = 'SMN', name = 'Pacts', readonly = true }, S.smnSet.modes[6], 3)
check(DRAWN[1] == 'grey:This Rule Set' and #SENT == 6, 'a set you cannot change: shown as text, no choice, nothing sent')
check(M.SMNSET_FROM[0] == 'Mate\'s own' and M.SMNSET_FROM[1] == 'This Rule Set', 'the two words')

section('export, import and Duplicate')
S.draft = nil
check(M.smnset_of({ num = 6, job = 'SMN' }).avatar == 3 and M.smnset_of({ num = 6, job = 'SMN' }).between == nil, 'a saved set: what the server said')
check(M.smnset_of({ num = 0, job = 'SMN', smnWant = { engage = false } }).engage == false, 'an unsaved one: what the code or the copy brought')
check(M.smnset_of({ num = 0, job = 'SMN' }) == nil and M.smnset_of({ num = 6, job = 'WHM' }) == nil, 'none: nil, so the code keeps its older format')
check(M.smnset_waits({ num = 6, job = 'SMN' }) == false and M.smnset_waits({ num = 9, job = 'SMN' }) == true and M.smnset_waits({ num = 9, job = 'WHM' }) == false
    and M.smnset_waits({ num = 0, job = 'SMN' }) == false, 'the Export waits only for a saved Summoner set that has not been read yet')
check(src:find("return SC.encode({ job = d.job, name = d.name, rules = rows, gear = gear, smn = M.smnset_of(d) })", 1, true) ~= nil, 'the Export gives them to the code')
check(src:find("M.importSmn = set.smn", 1, true) ~= nil and src:find("d.smnWant = (job == 'SMN') and M.importSmn or nil", 1, true) ~= nil, 'the Import keeps them for the Save')
check(src:find("d.smnWant = { avatar = carried.avatar, engage = carried.engage, between = carried.between }", 1, true) ~= nil, 'Duplicate takes them along')
-- once the imported set is saved they are put on it, once
SENT, DRAWN = {}, {}
local d = { num = 0, job = 'SMN', name = 'Imported', imported = true, dirty = true, smnWant = { avatar = 5, between = 1 } }
M.smnset_draw(d)
check(#SENT == 0 and DRAWN[1] == 'grey:Summoner settings from the code (default avatar Garuda, between pulls Release it): set when you save the Rule Set.',
    'before the Save: said under the title, nothing sent: ' .. tostring(DRAWN[1]))
d.num, d.dirty = 12, false
M.smnset_draw(d)
check(#SENT == 1 and SENT[1].words == 'smnmodeset 12 5 - 1' and d.smnWant == nil, 'after the Save: put on the new set: ' .. tostring(SENT[1] and SENT[1].words))
answer(1, 'GSQ|1|smnmode|5|-|1')
DRAWN = {}
M.smnset_draw(d)
check(#SENT == 1 and DRAWN[1] == 'text:For every Summoner that uses this Rule Set: default avatar Garuda, between pulls Release it (Summoner section below).',
    'once only; then the set\'s line says what it carries: ' .. tostring(DRAWN[1]))
DRAWN = {}
M.smnset_draw({ num = 12, job = 'WHM' })
check(#DRAWN == 0, 'nothing of this on another job\'s set')

section('a Blood Pact rule\'s gear set (the rule\'s Gear row)')
local GEARCOMBO = nil
M.GEAR_KINDS = { spell = true, ja = true, ws = true }
M.GEAR_START_KINDS = { spell = true }
M.GEAR_WS_KINDS = { ws = true }
M.gear_ready = function() return true end
M.gear_combo = function(id, _, current) DRAWN[#DRAWN + 1] = 'gear:' .. id; if GEARCOMBO ~= nil then return GEARCOMBO end return current end
M.gear_missing = function() return false end
M.gear_has_weapon = function() return false end
assert((loadstring or load)(HEAD .. cut('function M.draw_rule_gear(r, d, labelW)', '-- the Rule Set\'s gear sets for its mate\'s modes'), '=squad_editor.lua draw_rule_gear'))((unpack or table.unpack)(env))
local draft = { job = 'SMN', dirty = false }
local r = { kind = 'pact', name = 'CLAW', gs = 'BP damage' }
CAPS = { gearset1 = true, gearset2 = true }
DRAWN, BUSY = {}, false
M.draw_rule_gear(r, draft)
check(r.gs == nil and #DRAWN == 0 and draft.dirty == true, 'a server without pactgear1: no Gear row for a pact, a set it had is taken off (as before)')
CAPS.pactgear1 = true
r.gs, draft.dirty, DRAWN = 'BP damage', false, {}
M.draw_rule_gear(r, draft)
check(r.gs == 'BP damage' and draft.dirty == false and DRAWN[1] == 'label:Gear' and DRAWN[2] == 'gear:##gsq-rulegear', 'with it: the Gear row, the set is kept')
check(#DRAWN == 2, 'no "At the start of the cast" for a pact: ' .. table.concat(DRAWN, ' / '))
r.gss, DRAWN = 'Fast Cast', {}
M.draw_rule_gear(r, draft)
check(r.gss == nil and r.gs == 'BP damage', 'a start set on a pact rule is taken off, its gear set stays')
GEARCOMBO, draft.dirty = 'Other', false
M.draw_rule_gear(r, draft)
check(r.gs == 'Other' and draft.dirty == true, 'another set chosen: the rule is changed')
GEARCOMBO = nil
local pet = { kind = 'pet', name = 'FIGHT', gs = 'TP' }
M.draw_rule_gear(pet, draft)
check(pet.gs == nil, 'a pet command still takes no gear set')
local spell = { kind = 'spell', name = 'CURE', gs = 'Cure' }
DRAWN = {}
M.draw_rule_gear(spell, draft)
check(spell.gs == 'Cure' and DRAWN[3] == 'label:At the start of the cast', 'a spell\'s row is as before, with its start set')

section('the texts of the section and the version')
check(src:find("'Store ' .. mate.name .. '\\'s own settings (the server checks them). An out mate uses them at once.'", 1, true) ~= nil,
    'Save settings says it stores the mate\'s own')
check(src:find("Save settings stores only %s\\'s own.", 1, true) ~= nil and src:find("does not use this Rule Set now: its own settings apply to it.", 1, true) ~= nil,
    'which is which is said under the button')
check(src:find("M.smnset_from('avatar', setD, carried, e.avatar)", 1, true) ~= nil and src:find("M.smnset_from('engage', setD, carried, e.engage)", 1, true) ~= nil
    and src:find("M.smnset_from('between', setD, carried, e.between)", 1, true) ~= nil, 'the choice stands beside each of the three settings')
check(src:find("e.avatar = combo('##gsq-smn-av', e.avatar, M.smn_avatar_values()", 1, true) ~= nil and src:find("e.between = combo('##gsq-smn-btw', e.between, { 0, 1, 2 }", 1, true) ~= nil,
    'the mate\'s own fields are the ones of before')
check(readAll(ADDON .. '/Gambits.lua'):find("(0.4.73, 2026-12-30", 1, true) ~= nil, 'Gambits 0.4.73 or later')

section('the Summoner section itself, drawn (the real smn_panel with stand-ins for the window)')
do
    local onoff = function(id, value) DRAWN[#DRAWN + 1] = 'onoff:' .. id .. '=' .. tostring(value); if PICK[id] ~= nil then return PICK[id] end return value end
    local HEAD2 = 'local M, S, imgui, s, note, colored, button, wrapped, label_text, width, combo, tooltip, onoff, smn_switch_field, with_colors, times, heading, '
        .. 'same_if_fits, smn_label_w, text_field = ...\n'
    local gp = { Separator = function() end, SameLine = function() end, TextDisabled = g.TextDisabled, TextColored = g.TextColored }
    assert((loadstring or load)(HEAD2 .. cut('local function smn_panel(mate)', 'local function smn_section(mate)'), '=squad_editor.lua smn_panel'))(M, S,
        function() return gp end, function(n) return n end, function(text) DRAWN[#DRAWN + 1] = 'note:' .. tostring(text) end,
        function(_, text) DRAWN[#DRAWN + 1] = 'colored:' .. tostring(text) end, function() return false end,
        function(color, text) DRAWN[#DRAWN + 1] = (color == 'gold' and 'gold:' or 'text:') .. tostring(text) end,
        function(text) DRAWN[#DRAWN + 1] = 'label:' .. tostring(text) end, function() end, env[12], function() end, onoff, function() end,
        function(_, fn) fn() end, function(c) return c end, function(text) DRAWN[#DRAWN + 1] = 'heading:' .. tostring(text) end, function() end,
        function() return 100 end, function(_, v) return v end)
    M.busy = function() return BUSY end
    M.smn_avatar_values = function() return { 0, 1, 2, 3, 4, 5, 6, 7, 8, 11, 9, 10 } end
    M.SMN_HELP = setmetatable({}, { __index = function() return '' end })
    M.smn_dirty = function() return false end
    M.pretty = function(v) return tostring(v) end
    local function drawn(text)
        for i, line in ipairs(DRAWN) do
            if line:find(text, 1, true) then
                return i
            end
        end

        return nil
    end
    local mate = { slot = 2, name = 'Mira', job = 'SMN', chosen = 6 }
    local function open(setNow)
        S.smn = { slot = 2, data = { avatar = 2, engage = true, between = 0, out = false, engine = true, setPacts = 1, rules = {} },
                  edit = { avatar = 2, engage = true, between = 0 } }
        S.smnSet = { modes = { [6] = setNow } }
        CAPS, SENT, DRAWN, PICK, BUSY = { smnset1 = true, smn4 = true }, {}, {}, {}, false
    end

    -- no Rule Set open: the section as before, and a line that says what Save settings stores
    open(nil)
    S.draft = nil
    M.smn_panel(mate)
    check(drawn('combo:##gsq-smn-av=2') and drawn('onoff:##gsq-smn-eng=true') and drawn('combo:##gsq-smn-btw=0') and not drawn('gsq-smn-from'),
        'no Rule Set open: the mate\'s own three settings, no choice beside them')
    check(drawn('text:Save settings stores these for Mira. Default avatar, Normal attacks and Between pulls can also be kept in a saved Summoner Rule Set'),
        '... and the line under Save settings says so')

    -- its saved Summoner set is open and carries nothing yet
    open({})
    S.draft = { num = 6, job = 'SMN', name = 'Pacts' }
    M.smn_panel(mate)
    check(drawn('combo:##gsq-smn-av=2') and drawn('combo:##gsq-smn-from-avatar=0') and drawn('combo:##gsq-smn-from-engage=0') and drawn('combo:##gsq-smn-from-between=0'),
        'the set carries nothing: its own values, and "Mate\'s own" beside each of the three')
    check(drawn('text:Save settings stores these for Mira. Choose "This Rule Set" beside a setting to keep it in "Pacts" instead.'), '... the line says how')
    check(#SENT == 0, 'drawing it sends nothing')

    -- the set carries the avatar and between pulls
    open({ avatar = 5, between = 1 })
    M.smn_panel(mate)
    check(drawn('combo:##gsq-smn-av-set=5') and not drawn('combo:##gsq-smn-av=') and drawn('combo:##gsq-smn-from-avatar=1'),
        'the avatar comes from the set: the set\'s value (Garuda) is shown in place of the mate\'s own (Ifrit), with "This Rule Set"')
    check(drawn('onoff:##gsq-smn-eng=true') and drawn('combo:##gsq-smn-from-engage=0'), 'normal attacks stay the mate\'s own')
    check(drawn('combo:##gsq-smn-btw-set=1') and drawn('combo:##gsq-smn-from-between=1'), 'between pulls comes from the set')
    check(drawn('text:From this Rule Set ("Pacts"): default avatar Garuda, between pulls Release it. Saved in the Rule Set at once, for every Summoner that uses it. '
        .. 'Save settings stores only Mira\'s own.'), 'the line names what comes from the set and what Save settings stores')
    check(not drawn('gold:'), 'Mira uses this set: no warning')
    check(S.smn.edit.avatar == 2 and S.smn.edit.between == 0 and #SENT == 0, 'her own values are untouched underneath, nothing is sent')

    -- another avatar chosen in the set's field: saved on the set at once
    PICK = { ['##gsq-smn-av-set'] = 6 }
    M.smn_panel(mate)
    check(#SENT == 1 and SENT[1].words == 'smnmodeset 6 6 - 1' and S.smn.edit.avatar == 2, 'Shiva chosen there: sent for the set, her own is not changed: ' .. tostring(SENT[1] and SENT[1].words))
    open({ avatar = 5 })
    PICK = { ['##gsq-smn-eng'] = false }
    M.smn_panel(mate)
    check(S.smn.edit.engage == false and #SENT == 0, 'a field that is her own changes her own (kept for Save settings), nothing goes to the set')

    -- the open set is not the one she uses
    open({ avatar = 5 })
    mate.chosen = 9
    M.smn_panel(mate)
    check(drawn('gold:Mira does not use this Rule Set now: its own settings apply to it.'), 'a set she does not use: said in gold')
    -- another set is open that carries nothing, and the one she uses carries something
    open({})
    S.smnSet.modes[9] = { engage = false }
    M.smn_panel(mate)
    check(drawn('gold:Mira\'s own Rule Set (9) sets: normal attacks Off. That wins over the settings here.'), 'what her own set carries is said too')
    mate.chosen = 6

    -- a set she cannot change
    open({ avatar = 5 })
    S.draft = { num = 6, job = 'SMN', name = 'Pacts', readonly = true }
    PICK = { ['##gsq-smn-av-set'] = 6 }
    M.smn_panel(mate)
    check(drawn('grey:This Rule Set') and #SENT == 0, 'a read-only set: its value is shown, nothing can be sent')

    -- an older server: the section exactly as before
    open(nil)
    CAPS = { smn4 = true }
    S.draft = { num = 6, job = 'SMN', name = 'Pacts' }
    M.smn_panel(mate)
    check(drawn('combo:##gsq-smn-av=2') and not drawn('gsq-smn-from') and not drawn('Save settings stores') and #SENT == 0,
        'a server without smnset1: no choice, no new line, nothing asked')
    S.draft = nil
end

-- ================================================================= with the real server
if SERVER then
    section('the editor\'s words through the real gambits_squad.lua')
    xi = { msg = { channel = { SYSTEM_3 = 1 } }, objType = { PC = 1, TRUST = 2 }, job = { SMN = 15 } }
    package.path = SERVER .. '/?.lua;' .. package.path
    local G = dofile(SERVER .. '/modules/custom/lua/gambits_squad.lua')
    local R = require('modules/custom/lua/squad_rulesets')
    local St = require('modules/custom/lua/squad_rulesets_store')
    local STORE = { [6] = { num = 6, id = 'user.4.6', job = 'SMN', owner = 4, rules = {} } }
    R.load = function() return { byNum = STORE, list = { STORE[6] } } end
    St.setSmn = function(num, t)
        local keptNow = {}
        for k, v in pairs(t) do keptNow[k] = v end
        STORE[num].smn = next(keptNow) ~= nil and keptNow or nil
        return true
    end
    local LINES = {}
    local player = { getID = function() return 4 end, printToPlayer = function(_, l) LINES[#LINES + 1] = l end, getCharVar = function() return 0 end,
        getPartyWithTrusts = function() return {} end }
    function GetSquad() return {} end
    check(type(G.smnSetReady) == 'function' and G.smnSetReady() == true, 'the server has the capability')
    -- the editor asks; the server answers; the editor reads the answer
    local function ask(words)
        LINES = {}
        local w = {} -- (the request's words as the server splits them: its name, the question's number, then what it asks)
        for word in words:gmatch('%S+') do w[#w + 1] = word end
        table.insert(w, 2, '1')
        G.requests[w[1]](player, w)
        local f = {}
        for word in (tostring(LINES[1]) .. '|'):gmatch('(.-)|') do f[#f + 1] = word end
        return f
    end
    local function reply(n) -- the real server's answer to request n, read by the editor
        BUSY = false
        return SENT[n].ok({ ask(SENT[n].words) })
    end
    S.smnSet, SENT, BUSY, CAPS = nil, {}, false, { smnset1 = true }
    M.smnset_get(6)
    check(reply(1) == nil and M.smnset_any(S.smnSet.modes[6]) == false, 'smnmode of a set that carries none: read as none')
    M.smnset_put(6, 'avatar', 11)
    reply(2)
    check(S.smnSet.modes[6].avatar == 11 and STORE[6].smn.avatar == 11, 'Diabolos chosen for the set: saved there, and read back')
    M.smnset_put(6, 'engage', false)
    reply(3)
    M.smnset_put(6, 'between', 0)
    reply(4)
    check(S.smnSet.modes[6].avatar == 11 and S.smnSet.modes[6].engage == false and S.smnSet.modes[6].between == 0 and STORE[6].smn.engage == false
        and STORE[6].smn.between == 0, 'Off and "Keep it out" are values the server keeps (not "none")')
    M.smnset_put(6, 'avatar', nil)
    reply(5)
    check(S.smnSet.modes[6].avatar == nil and STORE[6].smn.avatar == nil and STORE[6].smn.engage == false, 'one taken out, the others stay')
    -- and what the code carries is what the server's own check takes
    local Smn = require('modules/custom/lua/squad_summoner')
    local code = SC.encode({ job = 'SMN', name = 'Pacts', rules = rules, smn = M.smnset_of({ num = 6, job = 'SMN' }) })
    check(code ~= nil and #Smn.setProblems(SC.decode(code).smn) == 0 and SC.decode(code).smn.engage == false, 'the share code of that set carries what the server would take')
end

io.write(string.format('\n%d passed, %d failed\n', passed, failed))
os.exit(failed == 0 and 0 or 1)
