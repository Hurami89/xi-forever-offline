-- Gambits 0.4.41 (alliances, 2026-12-13; server cap ally1): a rule's scope, tactics gate, "in turn" and "fires on its own",
-- conditions 5 to 8, the targets Main tank / Off tank and the watchlist, enemy effects, kill order and enmity conditions.
-- The editor's rule lines against the server's (both directions), old lines unchanged, the helpers behind the chips and the
-- scope's greying. Stand-in tests, no game, no server, no Ashita.
--   luajit test_gambits_alliance.lua <server>/modules/custom/lua <server>/scripts/globals/gambits.lua
--                                    <server>/scripts/enum/job_ability.lua <kit>/addons-src/Gambits <work folder> <server root>
-- What does NOT run here: the C++ (the engine reading the marks) and the drawing of the new controls: checked in game.
local LUA_DIR, GAMBITS, JA_ENUM, ADDON_DIR, WORK, SERVER_ROOT = arg[1], arg[2], arg[3], arg[4], arg[5], arg[6]
assert(LUA_DIR and GAMBITS and JA_ENUM and ADDON_DIR and WORK and SERVER_ROOT,
       'usage: test_gambits_alliance.lua lua-dir gambits.lua job_ability.lua addon-dir work-dir server-root')
package.path = ADDON_DIR .. '/?.lua;' .. package.path
local passed, failed = 0, 0
local function check(c, l) if c then passed = passed + 1 else failed = failed + 1; io.write('FAIL: ', l, '\n') end end

-- ---------------------------------------------------------------- the server bits, from the server's own files
dofile(GAMBITS)
xi = rawget(_G, 'xi') or {}
-- (the alliance switch, SQUAD_ALLIANCES: on here, as squad.lua answers with it set)
xi.squad = xi.squad or {}
xi.squad.alliancesOn = function() return true end
for _, e in ipairs({ 'effect', 'mod', 'job', 'merit', 'skill', 'inv', 'element', 'msg_basic', 'spell', 'spell_family' }) do
    pcall(dofile, SERVER_ROOT .. '/scripts/enum/' .. e .. '.codegen.lua')
end
dofile(SERVER_ROOT .. '/scripts/enum/magic.lua')
dofile(JA_ENUM)
xi.msg = xi.msg or {}
xi.msg.channel = { SYSTEM_3 = 121 }
xi.module = xi.module or { registerCommand = function() end }
for _, e in ipairs({ 'SquadJobExpansionEngine', 'SquadRoleFilterEngine', 'SquadStatusTierEngine', 'SquadFeedbackEngine', 'SquadCondSubjectEngine',
                     'SquadEcosystemEngine', 'SquadLogicEngine', 'SquadAlsoOocEngine', 'SquadRefreshEarlyEngine', 'SquadAllianceEngine' }) do
    _G[e] = function() return 1 end
end
SquadApplyWeaponSkills = function() return true end
package.preload['modules/custom/lua/squad_rulesets'] = function() return dofile(LUA_DIR .. '/squad_rulesets.lua') end
package.preload['modules/custom/lua/squad_ability_rules'] = function() return dofile(LUA_DIR .. '/squad_ability_rules.lua') end
package.preload['modules/custom/lua/squad_ja_jobs_data'] = function() return dofile(LUA_DIR .. '/squad_ja_jobs_data.lua') end
package.preload['modules/custom/lua/squad_rulesets_store'] = function() return dofile(LUA_DIR .. '/squad_rulesets_store.lua') end
package.preload['modules/custom/lua/squad_rulesets_data'] = function() return { format = 'xifo-ruleset-store', version = 1, sets = {} } end
local G = dofile(LUA_DIR .. '/gambits_squad.lua')
local M = dofile(ADDON_DIR .. '/squad_editor.lua')
M.init({ now = function() return 100 end, queue_command = function() end })
local S = M._S

-- ---------------------------------------------------------------- 1. old lines: read and written back the same, by both sides
for _, line in ipairs({
    '1,PARTY,HPP_LT,50,,,f,CURE,',
    '0,MELEE-TANK,NOT_STATUS,HASTE,MPP_GTE,30,s,HASTE,5,40,mine',
    '1,PARTY,HPP_LT,50,MPP_GTE.S,30,f,CURE,,,,STATUS,SLEEP_I,HPP_GTE.E,20,w',
    '1,SELF,NOT_STATUS,PROTECT,,,f,PROTECTRA,,,,,,,,oe',
}) do
    local r = M.decode_rule(line)
    check(r ~= nil and M.encode_rule(r) == line, 'the editor reads and writes an old line as before: ' .. line)
    check(r ~= nil and not M.needs_wide(r), 'and it needs no wide form')
    local rule = G.decodeRule(line, 1)
    check(rule ~= nil and G.encodeRule(rule, 1) == line, 'so does the server: ' .. line)
end

-- ---------------------------------------------------------------- 2. the 28 fields (v0.4.27: field 17 the gear set; v0.4.29: 18 its start set), both directions
do
    local row = assert(M.decode_rule('1,TARGET,ALWAYS,,,,i,BOTTLE_OF_TERROANIMA,30'))
    row.turn = true
    local line = M.encode_rule(row)
    local rule = assert(G.decodeRule(line, 1))
    check(rule.turn and rule.retry == 30 and rule.action[1] == 'item' and rule.action[2] == 'BOTTLE_OF_TERROANIMA',
        'the server receives both the shared item turn and the wait')
    local back = assert(M.decode_rule(G.encodeRule(rule, 1)))
    check(back.turn and tonumber(back.retry) == 30 and back.kind == 'item' and back.name == 'BOTTLE_OF_TERROANIMA',
        'the shared item turn and wait survive a round trip')
end

local wide = '1,TANK,HPP_LT,60,MPP_GTE.S,20,f,CURE,,,,NOT_STATUS,SLEEP_I,HPP_GTE,5,wtx,,,ENEMY_WATCH,STUN,ENEMY_EFFECTS,CHAINSPELL.MANAFONT,,,,,A,air.cleave-burn'
local r = M.decode_rule(wide)
check(r ~= nil, 'the editor reads the 28 fields')
if r then
    check(r.scope == 'A' and r.tacticsIn == 'air.cleave' and r.tacticsNot == 'burn' and r.turn == true and r.free2hr == true and r.wake == true,
          'scope, tactics, in turn, fires on its own')
    check(r.cond5 == 'ENEMY_WATCH' and r.arg5 == 'STUN' and r.cond6 == 'ENEMY_EFFECTS' and r.arg6 == 'CHAINSPELL.MANAFONT' and r.cond7 == nil,
          'conditions five and six')
    check(M.encode_rule(r) == wide, 'and writes them back the same: ' .. tostring(M.encode_rule(r)))
    check(M.needs_wide(r) and M.needs_long(r), 'such a row needs the wide form')
end
local rule = G.decodeRule(wide, 1)
check(rule ~= nil and G.encodeRule(rule, 1) == wide, 'the server reads the editor\'s line and answers with the same one')
check(rule ~= nil and rule.scope == 'ALLIANCE' and rule.tactics[2] == 'cleave' and rule.notTactics[1] == 'burn' and rule.turn == true and rule.free2hr == true
      and #rule.conds == 6 and rule.conds[6][2][2] == 'MANAFONT', 'and it means the same rule there')

for _, line in ipairs({
    '1,PARTY,HPP_LT,50,,,f,CURE,,,,,,,,,,,,,,,,,,,3,',
    '1,PARTY,HPP_LT,50,,,f,CURE,,,,,,,,,,,,,,,,,,,,-cleave-burn',
    '1,PARTY,HPP_LT,50,,,f,CURE,,,,,,,,t,,,,,,,,,,,,',
    '1,SELF,HPP_LT,30,,,j,BENEDICTION,,,,,,,,x,,,,,,,,,,,,',
    '1,PARTY,HPP_LT,10,HPP_LT,20,f,CURE,,,,HPP_LT,30,HPP_LT,40,,,,HPP_LT,50,HPP_LT,60,HPP_LT,70,HPP_LT,80,,',
}) do
    local row = M.decode_rule(line)
    check(row ~= nil and M.encode_rule(row) == line, 'the editor: ' .. line .. ' -> ' .. tostring(row and M.encode_rule(row)))
    local back = G.decodeRule(line, 1)
    check(back ~= nil and G.encodeRule(back, 1) == line, 'the server: ' .. line .. ' -> ' .. tostring(back and G.encodeRule(back, 1)))
end

for _, bad in ipairs({
    '1,PARTY,HPP_LT,50,,,f,CURE,,,,,,,,t',                                      -- the new flags only with 28 fields
    '1,PARTY,HPP_LT,50,,,f,CURE,,,,,,,,,,,,,,,,,,,9,',                             -- an unknown scope
    '1,PARTY,HPP_LT,50,,,f,CURE,,,,,,,,,,,,,,,,,,,,Air',                           -- not a lower-case word
    '1,PARTY,HPP_LT,50,,,f,CURE,,,,,,,,,,,,,HPP_LT,60,,,,,,',                      -- a sixth condition without a fifth
    '1,PARTY,HPP_LT,50,,,f,CURE,,,,,,,,,,,,,,,,',                                -- 24 fields
    '1,PARTY,HPP_LT,50,,,f,CURE,,,,,,,,,,,,,,,,,3,',                             -- the 26 fields of v0.4.26 (17 is the gear set now)
}) do
    check(M.decode_rule(bad) == nil, 'the editor keeps a line it cannot read exactly as "?": ' .. bad)
end

-- (v0.4.27) upstream's gear set (field 17) beside the wide fields, and alone in its 17-field form
do
    local both = '1,PARTY,HPP_LT,50,,,f,CURE,,,,,,,,,MP_recovery,,,,,,,,,,A,'
    local row = M.decode_rule(both)
    check(row ~= nil and row.gs == 'MP recovery' and row.scope == 'A' and M.encode_rule(row) == both, 'a gear set and a scope: 28 fields, both kept - ' .. tostring(row and M.encode_rule(row)))
    local alone = M.decode_rule('1,PARTY,HPP_LT,50,,,f,CURE,,,,,,,,,MP_recovery')
    check(alone ~= nil and alone.gs == 'MP recovery' and M.encode_rule(alone) == '1,PARTY,HPP_LT,50,,,f,CURE,,,,,,,,,MP_recovery', 'a gear set alone: upstream\'s 17 fields')
end

-- (v0.4.29) the 27 fields of the alliance test builds before upstream's start set (field 18): read, with no start set, and
-- written in the 28 fields, by both sides
do
    local old = '1,TANK,HPP_LT,60,MPP_GTE.S,20,f,CURE,,,,NOT_STATUS,SLEEP_I,HPP_GTE,5,wtx,MP_recovery,ENEMY_WATCH,STUN,,,,,,,A,air'
    local row = M.decode_rule(old)
    check(row ~= nil and row.gs == 'MP recovery' and row.gss == nil and row.cond5 == 'ENEMY_WATCH' and row.scope == 'A' and row.tacticsIn == 'air'
          and M.encode_rule(row) == '1,TANK,HPP_LT,60,MPP_GTE.S,20,f,CURE,,,,NOT_STATUS,SLEEP_I,HPP_GTE,5,wtx,MP_recovery,,ENEMY_WATCH,STUN,,,,,,,A,air',
          'the editor reads an old 27-field line and writes 28 - ' .. tostring(row and M.encode_rule(row)))
    local rule = G.decodeRule(old, 1)
    check(rule ~= nil and G.encodeRule(rule, 1) == M.encode_rule(row or {}), 'so does the server - ' .. tostring(rule and G.encodeRule(rule, 1)))
    -- a start set beside the wide fields: field 18
    local start = '1,PARTY,HPP_LT,50,,,f,CURE,,,,,,,,,Cure,Fast_Cast,,,,,,,,,1,'
    local both = M.decode_rule(start)
    check(both ~= nil and both.gs == 'Cure' and both.gss == 'Fast Cast' and both.scope == '1' and M.encode_rule(both) == start,
          'a gear set, a start set and a reach: 28 fields, all kept - ' .. tostring(both and M.encode_rule(both)))
    local srv = G.decodeRule(start, 1)
    check(srv ~= nil and G.encodeRule(srv, 1) == start, 'and the server reads and writes it the same - ' .. tostring(srv and G.encodeRule(srv, 1)))
    local alone = M.decode_rule('1,PARTY,HPP_LT,50,,,f,CURE,,,,,,,,,,Fast_Cast')
    check(alone ~= nil and alone.gss == 'Fast Cast' and not M.needs_wide(alone) and M.encode_rule(alone) == '1,PARTY,HPP_LT,50,,,f,CURE,,,,,,,,,,Fast_Cast',
          'a start set alone: upstream\'s 18 fields')
end

-- ---------------------------------------------------------------- 3. the chips: off -> in -> not -> off
local row = { on = true, target = 'PARTY', cond = 'HPP_LT', arg = '50', kind = 'family', name = 'CURE' }
check(M.tactic_state(row, 'air') == nil and not M.needs_wide(row), 'a row without tactics')
M.set_tactic_state(row, 'air', 'in')
M.set_tactic_state(row, 'cleave', 'in')
check(row.tacticsIn == 'air.cleave' and M.tactic_state(row, 'cleave') == 'in', 'two tactics in')
M.set_tactic_state(row, 'air', 'not')
check(row.tacticsIn == 'cleave' and row.tacticsNot == 'air' and M.tactic_state(row, 'air') == 'not', 'a second click: not (never both)')
M.set_tactic_state(row, 'air', nil)
M.set_tactic_state(row, 'cleave', nil)
check(row.tacticsIn == nil and row.tacticsNot == nil and not M.needs_wide(row), 'a third click: off, and the row is as before')
check(M.is_tactic_name('air') and M.is_tactic_name('pt2burn') and not M.is_tactic_name('Air') and not M.is_tactic_name('two words')
      and not M.is_tactic_name('averyveryverylongname'), 'a tactic name is a lower-case word of at most 16')
local names = M.tactic_names({ { tacticsIn = 'air.cleave' }, { tacticsNot = 'cleave.burn' }, {} })
check(table.concat(names, ',') == 'air,cleave,burn', 'the tactics a set names, in the order they first appear (the server gives them the same bits)')
check(M.tactics_text({ tacticsIn = 'air.cleave', tacticsNot = 'burn' }) == 'tactic air or cleave; not tactic burn' and M.tactics_text({}) == nil, 'the gate in words')
-- (0.4.52, the owner) the built-in gates are the game's state: conditions, not tactics
do
    local gated = { on = true, target = 'MAIN_TANK', scope = 'A', tacticsIn = 'alliance', cond = 'HPP_LT', arg = '50', kind = 'family', name = 'CURE' }
    check(M.tactics_text(gated) == nil and #M.tactic_names({ gated }) == 0 and #M.tactic_names({ gated }, true) == 1,
          'a rule in "alliance" has no tactic of the player\'s (the server still counts it)')
    local ins = M.state_words(gated)
    check(ins[1] == 'In an alliance', 'it is the condition In an alliance')
    local line = M.rule_short(gated)
    check(line:find('In an alliance', 1, true) ~= nil and line:find('[', 1, true) == nil and line:find('(reach: whole alliance)', 1, true) ~= nil,
          'the rule line shows it among the conditions, and the reach: ' .. line)
    local notAlly = { on = true, target = 'SELF', tacticsNot = 'alliance', cond = 'HAS_TOP_ENMITY', kind = 'ja', name = 'COUNTERSTANCE' }
    check(M.rule_short(notAlly):find('Not in an alliance', 1, true) ~= nil, 'and Not in an alliance: ' .. M.rule_short(notAlly))
    -- (0.4.58i, F17) Sleep adds is no game state any more; the name is reserved, and a rule that names it has it taken off
    check(M.is_reserved_tactic('sleepadds') and not M.is_state_gate('sleepadds'), 'sleepadds: reserved, no game state')
    local wide = M.encode_rule({ on = true, target = 'ENEMY_ADD', tacticsIn = 'air', cond = 'NOT_FOUGHT', kind = 'family', name = 'SLEEP', turn = true })
    local withGate = wide:gsub(',air$', ',air.sleepadds')
    local back = M.decode_rule(withGate)
    local report = back and M.sleep_report({ back }) or {}
    check(withGate ~= wide and back ~= nil and back.tacticsIn == 'air' and back.on ~= false and #report == 1 and report[1].still == 'air',
          'a read rule loses sleepadds, keeps air and stays on: ' .. tostring(back and back.tacticsIn))
    local always = { on = true, target = 'SELF', tacticsIn = 'alliance', cond = 'ALWAYS', kind = 'ja', name = 'PROVOKE' }
    check(M.rule_short(always):find(': In an alliance ->', 1, true) ~= nil, 'Always alone gives way to the game state: ' .. M.rule_short(always))
    local mixed = { on = true, target = 'SELF', tacticsIn = 'air.alliance', cond = 'ALWAYS', kind = 'ja', name = 'PROVOKE' }
    check(M.tactics_text(mixed) == 'tactic air or In an alliance', 'in both a tactic and a game state: one group, any of them: ' .. tostring(M.tactics_text(mixed)))
    check(M.is_state_gate('alliance') and not M.is_state_gate('sleepadds') and not M.is_state_gate('air') and #M.STATE_GATES == 1, 'the one built-in name')
    -- set and cleared through the same storage
    local r = { on = true, target = 'SELF', cond = 'ALWAYS', kind = 'ja', name = 'PROVOKE' }
    M.set_tactic_state(r, 'alliance', 'not')
    check(r.tacticsNot == 'alliance' and select(2, M.state_words(r))[1] == 'Not in an alliance' and M.needs_wide(r), 'Not in an alliance: stored as before')
    -- Reach: the game's rule said where it applies
    check(M.reach_note({ kind = 'spell', name = 'REFRESH' }) == 'Refresh can only be cast on the caster\'s own party (the game\'s rule). For the whole alliance, put a Red Mage in each party.',
          'Refresh: ' .. M.reach_note({ kind = 'spell', name = 'REFRESH' }))
    check(M.reach_note({ kind = 'family', name = 'VALOR_MINUET' }):find('Bard in each party', 1, true) ~= nil
          and M.reach_note({ kind = 'ja', name = 'CHAOS_ROLL' }):find('Corsair', 1, true) ~= nil
          and M.reach_note({ kind = 'spell', name = 'SOMETHING' }):find('give a member of each party', 1, true) ~= nil, 'songs, rolls, and the general sentence')
    check(M.SCOPE_LABELS.A == 'Whole alliance' and M.RULE_STATES[13][1] == 'off by tactic or state', 'the words')
end

-- ---------------------------------------------------------------- 4. the scope's greying follows the server's list
check(M.scope_allowed({ kind = 'family', name = 'CURE' }) == nil, 'without the list: not known')
local by = M.parse_awd({ { 'GSQ', '1', 'cat', '1', 'f', 'CURE,HASTE,RAISE' }, { 'GSQ', '1', 'cat', '2', 's', 'CURE_IV,PARALYNA' }, { 'GSQ', '1', 'cat', '3', 'j', '' } })
check(by ~= nil and by.f.CURE and by.s.PARALYNA and next(by.j) == nil, 'the list is read')
S.wide = { by = by }
check(M.scope_allowed({ kind = 'family', name = 'CURE' }) == true and M.scope_allowed({ kind = 'spell', name = 'PARALYNA' }) == true, 'Cure and Paralyna may reach further')
check(M.scope_allowed({ kind = 'family', name = 'CURAGA' }) == false and M.scope_allowed({ kind = 'ja', name = 'PROVOKE' }) == false
      and M.scope_allowed({ kind = 'ranged' }) == false, 'Curaga, Provoke, a ranged attack: the own party only')
check(M.scope_allowed({ kind = 'curefit' }) == true, 'Cure to fit may')
check(M.parse_awd({ { 'GSQ', '1', 'cat', '1', 'z', 'X' } }) == nil, 'a list with a line of another kind is refused')
check(M.SCOPE_TARGETS.MAIN_TANK and M.SCOPE_TARGETS.PARTY_FALLEN and not M.SCOPE_TARGETS.SELF and not M.SCOPE_TARGETS.TARGET, 'a scope belongs to a party target')

-- ---------------------------------------------------------------- 5. what the server offers, and to whom
local sent = {}
local player = { getID = function() return 4 end, printToPlayer = function(_, line) sent[#sent + 1] = line end, getParty = function() return {} end }
local caps = G.capsMore2()
check((',' .. caps .. ','):find(',ally1,', 1, true) ~= nil, 'the server says ally1 - ' .. caps)
SquadAllianceEngine = nil
check((',' .. G.capsMore2() .. ','):find(',ally1,', 1, true) == nil, 'an older map server does not')
SquadAllianceEngine = function() return 1 end
check(#G.capsMore2() + #'GSQ|999999|caps|' <= G.REPLY_MAX, 'the caps line still fits one chat line')
check(M.TARGET_LABELS.MAIN_TANK == 'Main tank' and M.TARGET_LABELS.OFF_TANK == 'Off tank', 'the new targets have their words')
for _, cond in ipairs({ 'ENEMY_WATCH', 'ENEMY_EFFECTS', 'ENEMY_KILL_NEXT' }) do
    check(M.SUBJECT_OF[cond] ~= nil and M.SUBJECTLESS[cond] == true and M.cond_label(cond) ~= nil, 'the editor knows ' .. cond)
end
-- (2026-12-14, wildthing) "My enmity is above (of the holder's)" is gone: My hate below N% of the tank's does that job
check(M.SUBJECT_OF.ENMITY_ABOVE == nil and M.SUBJECTLESS.ENMITY_ABOVE == nil, 'the editor no longer offers ENMITY_ABOVE')

-- ---------------------------------------------------------------- 6. share codes: format 12 (written GSC) only for a set that needs it
local SC = dofile(ADDON_DIR .. '/share_code.lua')
local plainRows = { M.decode_rule('1,PARTY,HPP_LT,50,,,f,CURE,'), M.decode_rule('1,PARTY,HPP_LT,50,MPP_GTE.S,30,f,CURE,,,,STATUS,SLEEP_I,HPP_GTE.E,20,w') }
local plainCode = assert(SC.encode({ job = 'WHM', name = 'Old set', rules = plainRows }))
check(plainCode:match('^GS(%d)') == '2', 'a set without the new fields keeps its older code (format 2) - ' .. plainCode:sub(1, 4))
local wideRows = { M.decode_rule(wide), M.decode_rule('1,PARTY,HPP_LT,50,,,f,CURE,'),
                   M.decode_rule('1,PARTY,HPP_LT,10,HPP_LT,20,f,CURE,,,,HPP_LT,30,HPP_LT,40,,,HPP_LT.S,50,HPP_LT.O,60,HPP_LT,70,HPP_LT,80,2,-cleave') }
local wideCode, whyCode = SC.encode({ job = 'WHM', name = 'Raid healer', rules = wideRows })
check(wideCode ~= nil and wideCode:sub(1, 3) == 'GSC', 'a set with them is format 12, written GSC - ' .. tostring(wideCode or whyCode):sub(1, 40))
local set, whySet = SC.decode(wideCode or '')
check(set ~= nil and #set.rules == 3, 'and is read back - ' .. tostring(whySet))
for i, row in ipairs(set and set.rules or {}) do
    check(M.encode_rule(row) == M.encode_rule(wideRows[i]), string.format('rule %d comes back the same: %s', i, M.encode_rule(row)))
end
local tankCode = SC.encode({ job = 'WHM', name = 'Tanks', rules = { M.decode_rule('1,MAIN_TANK,HPP_LT,60,,,f,CURE,') } })
check(tankCode ~= nil and tankCode:sub(1, 3) == 'GSC', 'the target Main tank alone makes it format 12 (an older Gambits says "update")')
local watchCode = SC.encode({ job = 'BLM', name = 'Stun', rules = { M.decode_rule('1,TARGET,ENEMY_WATCH,STUN,,,s,STUN,') } })
check(watchCode ~= nil and watchCode:sub(1, 3) == 'GSC', 'so does a watchlist condition')
local back = SC.decode(watchCode or '')
check(back ~= nil and M.encode_rule(back.rules[1]) == '1,TARGET,ENEMY_WATCH,STUN,,,s,STUN,', 'and it comes back the same')
-- (0.4.50) format 13 (GSD) is read, as format 12 (only My hate below N% of the tank's writes it), 14 (GSE), 15 (GSF) and 16 (GSG, 2026-12-27: Rune to fit and the optional jobs' conditions) too. GSH is the next
check(SC.decode((wideCode:gsub('^GSC', 'GSD'))) ~= nil, 'GSD (format 13) is read')
check(SC.decode((wideCode:gsub('^GSC', 'GSE'))) ~= nil, 'GSE (format 14) is read')
check(SC.decode((wideCode:gsub('^GSC', 'GSF'))) ~= nil, 'GSF (format 15) is read')
check(SC.decode((wideCode:gsub('^GSC', 'GSG'))) ~= nil, 'GSG (format 16) is read')
-- (2026-12-30, Gambits 0.4.73) GSH (format 17) is this Gambits' own: 4 bits a condition subject, so a GSC code renamed to GSH
-- is not one. GSI (format 18) adds the Summoner settings a set carries, GSJ (19, 2026-12-31) the job conditions. GSK is the next
local _, future = SC.decode((wideCode:gsub('^GSC', 'GSK')))
check(tostring(future):find('update Gambits', 1, true) ~= nil, 'a future GSK code asks for an update')
check(SC.VERSION == 19 and SC.wire(19) == 'J' and SC.wire(18) == 'I' and SC.wire(17) == 'H' and SC.wire(16) == 'G' and SC.wire(15) == 'F' and SC.wire(14) == 'E' and SC.wire(9) == '9' and SC.wire(10) == 'A' and SC.wire(11) == 'B' and SC.wire(12) == 'C' and SC.wire(13) == 'D', 'formats past 9 are one letter (upstream: 10 = A, 11 = B)')
check(tostring(select(2, SC.decode('GS01' .. wideCode:sub(4)))):find('before v0.4.27', 1, true) ~= nil, 'a GS01 code of the test build before v0.4.27 is named as such')
-- (v0.4.27) a set with gear sets and the wide fields: format 12, both come back
do
    local gsRow = M.decode_rule('1,PARTY,HPP_LT,50,,,f,CURE,,,,,,,,,MP_recovery,,,,,,,,,A,')
    local gsCode, whyGs = SC.encode({ job = 'WHM', name = 'Geared', rules = { gsRow }, gear = { fight = 'Melee' } })
    local gsBack = SC.decode(gsCode or '')
    check(gsCode ~= nil and gsCode:sub(1, 3) == 'GSC' and gsBack ~= nil and gsBack.rules[1].gs == 'MP recovery' and gsBack.rules[1].scope == 'A'
          and gsBack.gear and gsBack.gear.fight == 'Melee', 'gear sets and the wide fields in one code (format 12) - ' .. tostring(gsCode or whyGs):sub(1, 30))
end
-- (0.4.42) the Stock sets' alliance conditions make a set format 12 too (a Gambits before it says "update")
for _, line in ipairs({ '1,ENEMY_ADD,NOT_FOUGHT,,NOT_IMMUNE_TO,DARK_SLEEP,f,SLEEP,', '1,TARGET,READYING_MS_AOE,,CASTING_MA_AOE.O,,s,STUN,' }) do
    local code = SC.encode({ job = 'BLM', name = 'Raid', rules = { M.decode_rule(line) } })
    local again = SC.decode(code or '')
    check(code ~= nil and code:sub(1, 3) == 'GSC' and again ~= nil and M.encode_rule(again.rules[1]) == M.encode_rule(M.decode_rule(line)),
          'format 12, and back the same: ' .. line)
end
-- the formats upstream took meanwhile (8: My hate / Enemy name / Enemy move; 9: Its pet, Healer as a filter) keep their codes,
-- and their fields travel beside the wide ones: conditions 5 to 8 about Its pet take the 3 bits format 9 gave a subject
local hateCode = SC.encode({ job = 'BLM', name = 'Hate', rules = { M.decode_rule('1,TARGET,HATE_LT,80,,,s,STUN,') } })
check(hateCode ~= nil and hateCode:sub(1, 3) == 'GS8', 'a set with My hate alone stays format 8 - ' .. tostring(hateCode):sub(1, 4))
local petRow = { on = true, target = 'SELF', cond = 'HPP_LT', arg = '50', of1 = 'PET', kind = 'pet', name = 'REWARD' }
local petCode = SC.encode({ job = 'BST', name = 'Pet', rules = { petRow } })
check(petCode ~= nil and petCode:sub(1, 3) == 'GS9', 'a set about Its pet alone stays format 9 - ' .. tostring(petCode):sub(1, 4))
local both = { on = true, target = 'MAIN_TANK', rolesOut = 'HEALER', cond = 'HPP_LT', arg = '50', of1 = 'PET', cond2 = 'HATE_LT', arg2 = '80',
               cond3 = 'ENEMY_NAMED', arg3 = 'MAAT', cond4 = 'ENEMY_WATCH', arg4 = 'STUN', cond5 = 'HPP_LT', arg5 = '40', of5 = 'PET',
               cond6 = 'MPP_LT', arg6 = '30', of6 = 'ENEMY_TARGET', or6 = true, cond7 = 'TP_GTE', arg7 = '1000', of7 = 'SELF',
               cond8 = 'HPP_GTE', arg8 = '10', of8 = 'ENEMY', scope = 'A', turn = true, tacticsIn = 'air', kind = 'family', name = 'CURE' }
for order, rows in ipairs({ { both, petRow }, { petRow, both } }) do -- (a later rule about Its pet must not take the set back to format 9)
    local bothCode, whyBoth = SC.encode({ job = 'WHM', name = 'Both', rules = rows })
    check(bothCode ~= nil and bothCode:sub(1, 3) == 'GSC', 'upstream\'s fields and the wide ones in one set, order ' .. order .. ': format 12 - ' .. tostring(bothCode or whyBoth):sub(1, 30))
    local bothBack, whyBack = SC.decode(bothCode or '')
    check(bothBack ~= nil and #bothBack.rules == 2, 'and it is read back - ' .. tostring(whyBack))
    for i, row in ipairs(bothBack and bothBack.rules or {}) do
        local same = true
        for k, v in pairs(rows[i]) do same = same and row[k] == v end
        for k, v in pairs(row) do same = same and rows[i][k] == v end
        check(same, 'order ' .. order .. ', rule ' .. i .. ' comes back with every field')
    end
end

-- ---------------------------------------------------------------- 7. the catalog an ally1 server writes, read by the editor
-- The list is the server's own: gambits_squad.lua answers "catm <slot> jmfsohga" and "catm <slot> jmfsohgwa" here, with every
-- engine squad_rulesets.lua asks for in place (a map server that has them all), and the editor's parse_catalog reads the
-- lines. An editor that refuses one entry refuses the list, and then no rule can be built: every kind letter must be known.
do
    local function readAll(p) local f = io.open(p, 'rb'); if not f then return nil end local s = f:read('*a'); f:close(); return s end
    local loadChunk = loadstring or load
    local rulesSrc, squadSrc, gsqSrc = assert(readAll(LUA_DIR .. '/squad_rulesets.lua')), assert(readAll(LUA_DIR .. '/squad.lua')), assert(readAll(LUA_DIR .. '/gambits_squad.lua'))
    for engine in (rulesSrc .. gsqSrc):gmatch("rawget%(_G, '(Squad%w+)'%)") do
        if rawget(_G, engine) == nil then _G[engine] = function() return 1 end end
    end
    for _, name in ipairs({ 'spell', 'magic_spell', 'magic_spell_family' }) do
        local chunk = loadfile(SERVER_ROOT .. '/scripts/enum/' .. name .. '.codegen.lua')
        if chunk then chunk() end
    end
    xi.objType = xi.objType or { PC = 1, TRUST = 2 }
    xi.settings = xi.settings or { main = { RESTRICT_CONTENT = 1, ENABLE_COP = 1, ENABLE_ROTZ = 1, ENABLE_TOAU = 1, ENABLE_WOTG = 1, ENABLE_ABYSSEA = 1, ENABLE_SOA = 1 } }
    SquadOwnerMerit = function() return 0 end
    GetSquadWeaponSkillIds = function() return {} end
    GetAbility = function(id) return { id = id } end
    GetSpell = function() return { getSpellFamily = function() return 0 end } end
    squadScrollsOn = function() return false end
    GetSquadUnlocks = function() return {} end
    package.preload['modules/custom/lua/squad_spell_jobs_data'] = function() return dofile(LUA_DIR .. '/squad_spell_jobs_data.lua') end
    package.preload['modules/custom/lua/squad_ws'] = function() return dofile(LUA_DIR .. '/squad_ws.lua') end
    do
        local a = assert(squadSrc:find('local function jobLevel%('))
        local b = assert(squadSrc:find('\nxi%.squad%.levelsFor = levelsFor', a))
        xi.squad = xi.squad or {}
        xi.squad.levelsFor = assert(loadChunk('local SUB_UNLOCK_LEVEL = ' .. squadSrc:match('local SUB_UNLOCK_LEVEL = (%d+)')
            .. '\n' .. squadSrc:sub(a, b) .. '\nreturn levelsFor', '=squad.lua levelsFor'))()
    end
    local srv = { printed = {} }
    function srv:getID() return 1 end
    function srv:getCharVar() return 0 end
    function srv:setCharVar() end
    function srv:getLocalVar() return 0 end
    function srv:setLocalVar() end
    function srv:printToPlayer(text) self.printed[#self.printed + 1] = text end
    function srv:getPartyWithTrusts() return {} end
    function srv:getParty() return {} end
    function srv:getObjType() return xi.objType.PC end
    GetSquad = function() return { { slot = 1, id = 101, name = 'Vex', mjob = 5, sjob = 3, jobs = { [5] = { level = 75 }, [3] = { level = 37 } } } } end
    local G2 = dofile(LUA_DIR .. '/gambits_squad.lua') -- (read again: with every engine there now)
    S.server = { version = 12, maxRules = 32, maxLine = 120, maxChunks = 64, caps = {} }
    local seq = 0
    -- the server's answer lines as the editor's transport hands them on: fields, and the end line apart
    local function answer(flags)
        seq = seq + 1
        srv.printed = {}
        G2.handle(srv, 'catm ' .. seq .. ' 1 ' .. flags)
        local items, endF = {}, nil
        for _, l in ipairs(srv.printed) do
            local ff = G2.splitPlain(string.sub(l, 1, 150), '|')
            if ff[3] == 'end' then endF = ff else items[#items + 1] = ff end
        end
        return items, endF
    end
    local function conds(items)
        local out = {}
        for _, f in ipairs(items) do
            if f[5] == 'c' then
                for entry in tostring(f[6]):gmatch('[^,]+') do out[#out + 1] = entry end
            end
        end
        return out
    end

    local wrote = {} -- every kind letter the server wrote in these lists
    for _, flags in ipairs({ 'jmfsohga', 'jmfsohgwa', 'jmfsohgw', 'jmfsohg' }) do
        local ally, named = flags:find('a', 1, true) ~= nil, flags:find('w', 1, true) ~= nil
        S.server.caps = { ally1 = ally or nil, hatename1 = named or nil }
        local items, endF = answer(flags)
        check(endF ~= nil and #items > 3, flags .. ': the server answers with a list - ' .. tostring(srv.printed[1]))
        local cat, why = M.parse_catalog(items, endF or {})
        check(cat ~= nil and cat.perMate == true, flags .. ': the editor reads the whole list - ' .. tostring(why))
        local entries = conds(items)
        for _, entry in ipairs(entries) do wrote[entry:match(':(%l)')] = true end
        check(cat ~= nil and #cat.condNames == #entries and #cat.newer == 0, flags .. ': every condition the server wrote is offered ('
            .. #entries .. ' written, ' .. tostring(cat and #cat.condNames) .. ' read)')
        local c = cat and cat.conds or {}
        if ally then
            check(c.ENEMY_WATCH ~= nil and c.ENEMY_WATCH.kind == 'w' and c.ENEMY_EFFECTS ~= nil and c.ENEMY_EFFECTS.kind == 'x'
                  and c.ENEMY_KILL_NEXT ~= nil and c.ENEMY_KILL_NEXT.kind == 'n' and c.ENMITY_ABOVE == nil,
                  flags .. ': the watchlist (w), enemy effects (x) and kill order (n) conditions are there, ENMITY_ABOVE is not')
            check(cat ~= nil and table.concat(cat.targets, ','):find('TANK,MAIN_TANK,OFF_TANK', 1, true) ~= nil, flags .. ': Main tank and Off tank follow Tank')
        else
            check(c.ENEMY_WATCH == nil and c.ENEMY_EFFECTS == nil and c.ENEMY_KILL_NEXT == nil and c.ENMITY_ABOVE == nil, flags .. ': no alliance condition without the "a"')
        end
        check((c.ENEMY_NAMED ~= nil and c.ENEMY_NAMED.kind == 'w' and c.ENEMY_MOVE ~= nil and c.HATE_LT ~= nil and c.HATE_LT.kind == 'r') == named,
              flags .. ': the hate and name conditions come with the "w" only')
    end

    -- the letters: what the server's list maker can write at all (its source), what it wrote here, what the editor reads
    local maker = assert(gsqSrc:match('local function baseLists%(.-\nrequests%.cat = '), 'gambits_squad.lua baseLists')
    local can = {}
    for letter in maker:gmatch("lists%.c%[#lists%.c %+ 1%] = [^\n]-':(%l)'") do can[letter] = true end          -- name .. ':j'
    for letter in maker:gmatch("lists%.c%[#lists%.c %+ 1%] = string%.format%('%%s:(%l)") do can[letter] = true end -- '%s:x', '%s:r:%d:%d'
    for letter in (maker:match("lists%.c%[#lists%.c %+ 1%] = name %.%. ':' %.%. %(({.-})%)") or ''):gmatch("= '(%l)'") do can[letter] = true end -- y p q
    local function letters(set) local out = {} for l in pairs(set) do out[#out + 1] = l end table.sort(out) return table.concat(out) end
    local reads = {}
    for l in M.CAT_COND_KINDS:gmatch('.') do reads[l] = true end
    check(letters(can) == letters(reads), 'the editor reads exactly the kinds the server can write: server ' .. letters(can) .. ', editor ' .. letters(reads))
    for l in pairs(wrote) do check(can[l] == true, 'a kind written here is one the source scan found: ' .. l) end
    check(wrote.w and wrote.x and wrote.n and wrote.r and wrote.e and wrote.j, 'the lists above held the kinds w x n r e j: ' .. letters(wrote))

    -- a kind of a newer server: that condition is left out with one note, the rest of the list loads
    local function relabel(items, endF, from, to)
        local out, sum, found = {}, 7, false
        for i, f in ipairs(items) do
            local g = {}
            for k, v in ipairs(f) do g[k] = v end
            if g[5] == 'c' and g[6]:find(from, 1, true) then
                local a, b = g[6]:find(from, 1, true)
                g[6], found = g[6]:sub(1, a - 1) .. to .. g[6]:sub(b + 1), true
            end
            for entry in tostring(g[6]):gmatch('[^,]+') do sum = M.check(g[5] .. ':' .. entry .. '\n', sum) end
            out[i] = g
        end
        local e = {}
        for k, v in ipairs(endF) do e[k] = v end
        e[6] = string.format('%d', sum)
        return out, e, found
    end
    S.server.caps = { ally1 = true, hatename1 = true }
    local items, endF = answer('jmfsohgwa')
    local same, sameEnd = relabel(items, endF, 'ENEMY_EFFECTS:x', 'ENEMY_EFFECTS:x')
    check(sameEnd[6] == endF[6], 'the check number of the test is the server\'s')
    local newer, newerEnd, found = relabel(items, endF, 'ENEMY_EFFECTS:x', 'ENEMY_EFFECTS:z:3')
    local cat, why = M.parse_catalog(newer, newerEnd)
    check(found and cat ~= nil, 'a list with a kind this editor does not know still loads - ' .. tostring(why))
    check(cat ~= nil and cat.conds.ENEMY_EFFECTS == nil and #cat.newer == 1 and cat.newer[1] == 'ENEMY_EFFECTS', 'that condition is left out and named')
    check(cat ~= nil and cat.conds.ENEMY_WATCH ~= nil and cat.conds.HPP_LT ~= nil and #cat.condNames == #conds(items) - 1 and #cat.spells > 0 and #cat.targets > 3,
          'everything else is there')
    local held = M.decode_rule('1,TARGET,ENEMY_EFFECTS,CHAINSPELL.MANAFONT,,,s,STUN,')
    check(cat ~= nil and M.protected(held, cat) ~= nil and M.protected(M.decode_rule('1,TARGET,ENEMY_WATCH,STUN,,,s,STUN,'), cat) == nil,
          'a rule that has it is kept as it is; the others can be changed')
    S.message = nil
    M.catalog_newer_note(cat)
    check(tostring(S.message):find('ENEMY_EFFECTS', 1, true) ~= nil and tostring(S.message):find('Update Gambits', 1, true) ~= nil, 'one note says which: ' .. tostring(S.message))
    S.message = nil
    M.catalog_newer_note(cat)
    check(S.message == nil, 'and it is said once')
    for _, bad in ipairs({ 'ENEMY_EFFECTS:', 'ENEMY_EFFECTS:X', 'ENEMY_EFFECTS', 'enemy_effects:x', 'ENEMY_EFFECTS:xx', 'ENEMY_EFFECTS:x;' }) do
        local cut, cutEnd = relabel(items, endF, 'ENEMY_EFFECTS:x', bad)
        check(M.parse_catalog(cut, cutEnd) == nil, 'an entry that is cut or changed still refuses the list: ' .. bad)
    end
    local _, wrongEnd = relabel(items, endF, 'ENEMY_EFFECTS:x', 'ENEMY_EFFECTS:x')
    check(M.parse_catalog(newer, wrongEnd) == nil, 'and so does a list that does not match its check number')

    -- the request: the "a" after whichever form this server gets
    local asked, clock = {}, 100
    M.init({ now = function() return clock end, queue_command = function(l) asked[#asked + 1] = l end })
    S = M._S
    for _, case in ipairs({ { { ally1 = true, hatename1 = true }, 'jmfsohgwa' }, { { ally1 = true }, 'jmfsohga' }, { { hatename1 = true }, 'jmfsohgw' }, { {}, 'jmfsohg' } }) do
        local caps = { ecosys = true, healer1 = true, pet1 = true, ws1 = true }
        for k, v in pairs(case[1]) do caps[k] = v end
        S.server = { version = 12, maxRules = 32, maxLine = 120, maxChunks = 64, caps = caps }
        S.cat, S.catJob, S.catCache, S.wide = nil, nil, nil, { by = {} }
        asked = {}
        require('transport').reset()
        M.load_catalog_for({ slot = 1, name = 'Vex', job = 'RDM', level = 75, sub = 'WHM', subLevel = 37 })
        for _ = 1, 5 do clock = clock + 1; M.tick() end
        local word = nil
        for _, l in ipairs(asked) do word = word or l:match('catm %d+ %d+ (%w+)') end
        check(word == case[2], 'the editor asks for catm ... ' .. case[2] .. ': ' .. tostring(word) .. ' (' .. table.concat(asked, ' ; ') .. ')')
    end

    -- (0.4.42, cap ally2) "...ab": the conditions of the Stock sets' alliance rows, asked only from a server that says ally2
    for _, case in ipairs({ { { ally1 = true, ally2 = true, hatename1 = true }, 'jmfsohgwab' }, { { ally1 = true, ally2 = true }, 'jmfsohgab' },
                            { { ally2 = true }, 'jmfsohg' } }) do
        local caps = { ecosys = true, healer1 = true, pet1 = true, ws1 = true }
        for k, v in pairs(case[1]) do caps[k] = v end
        S.server = { version = 12, maxRules = 32, maxLine = 120, maxChunks = 64, caps = caps }
        S.cat, S.catJob, S.catCache, S.wide = nil, nil, nil, { by = {} }
        asked = {}
        require('transport').reset()
        M.load_catalog_for({ slot = 1, name = 'Vex', job = 'RDM', level = 75, sub = 'WHM', subLevel = 37 })
        for _ = 1, 5 do clock = clock + 1; M.tick() end
        local word = nil
        for _, l in ipairs(asked) do word = word or l:match('catm %d+ %d+ (%w+)') end
        check(word == case[2], 'the editor asks for catm ... ' .. case[2] .. ': ' .. tostring(word))
    end

    -- the server: the cap word only with the map server that has them, and the names only to an editor that asks with "ab"
    local hadStock = SquadAllianceStockEngine
    SquadAllianceStockEngine = nil
    check(G2.capsMore2():find('ally2', 1, true) == nil, 'no ally2 from a map server without SquadAllianceStockEngine')
    local noB = M.parse_catalog(answer('jmfsohgab'))
    check(noB ~= nil and noB.conds.NOT_FOUGHT == nil and noB.conds.ENEMY_KILL_NEXT ~= nil, 'and no Stock alliance condition from it, whatever is asked')
    SquadAllianceStockEngine = hadStock or function() return 1 end
    check(G2.capsMore2():find('ally2', 1, true) ~= nil, 'ally2 from a map server with it')
    local stockConds = { 'NOT_FOUGHT', 'READYING_MS_AOE', 'CASTING_MA_AOE' }
    for _, flags in ipairs({ 'jmfsohgab', 'jmfsohgwab', 'jmfsohga', 'jmfsohgwa', 'jmfsohg' }) do
        local withB = flags:sub(-1) == 'b'
        -- (the targets Main tank and Fallen party member are added by the editor for the caps the server has)
        S.server.caps = flags == 'jmfsohg' and { fallen1 = true } or { ally1 = true, ally2 = withB or nil, hatename1 = true, fallen1 = true }
        local items, endF = answer(flags)
        local cat2 = M.parse_catalog(items, endF or {})
        local c = cat2 and cat2.conds or {}
        local all, none = true, true
        for _, name in ipairs(stockConds) do
            all = all and c[name] ~= nil and c[name].kind == 'n'
            none = none and c[name] == nil
        end
        check(cat2 ~= nil and #cat2.newer == 0 and (withB and all or (not withB and none)) and (c.ENEMY_KILL_NEXT ~= nil) == (flags ~= 'jmfsohg'),
              flags .. ': the Stock alliance conditions ' .. (withB and 'are offered' or 'are not offered to an editor that does not ask'))
        if flags == 'jmfsohgab' then
            S.catStock = cat2
        elseif flags == 'jmfsohg' then
            S.catNoStock = cat2
        end
    end
end

-- ---------------------------------------------------------------- 7b. (0.4.42; 0.4.43 the Stock Alliance sets) the alliance rows
-- Since 0.4.43 the Stock sets are the party sets as shipped (no gated row) and the alliance rows live in the Stock Alliance
-- sets (M.ALLIANCE_TEMPLATES): the Stock rows plus the alliance rows, gated on the built-in tactics.
do
    local catNew, catOld = S.catStock, S.catNoStock
    local function rowsOf(job, caps, cat, template)
        S.server = { version = 12, maxRules = 32, maxLine = 120, maxChunks = 64, caps = caps }
        S.draft = nil
        local d = M.new_from_template(job, template or 1, cat)
        return d and d.rules or {}
    end
    local stockCaps = { live = true, subj = true, ecosys = true, healer1 = true, pet1 = true, ws1 = true, stock1 = true, fallen1 = true, ally1 = true, ally2 = true }
    local oldCaps = { live = true, subj = true, ecosys = true, healer1 = true, pet1 = true, ws1 = true, stock1 = true, fallen1 = true }
    for job, want in pairs({ WHM = { 'MAIN_TANK', 'ENEMY_ADD', 'alliance' }, BLM = { 'ENEMY_ADD', 'alliance' }, RDM = { 'MAIN_TANK', 'ENEMY_ADD' },
                             BRD = { 'ENEMY_ADD' }, DRK = { 'ENEMY_ADD', 'alliance' } }) do
        local allyT = M.ALLIANCE_TEMPLATES[job]
        local rows = rowsOf(job, stockCaps, catNew, allyT)
        local seen = {}
        for _, r in ipairs(rows) do
            seen[r.target] = true
            for name in (r.tacticsIn or ''):gmatch('[^%.]+') do seen[name] = true end
        end
        local ok = #rows == #allyT.rules
        for _, w in ipairs(want) do ok = ok and seen[w] == true end
        check(ok, job .. ': a server with ally2 gets every Stock Alliance row, the alliance rows too (' .. #rows .. ' of ' .. #allyT.rules .. ')')
        -- an older server (no ally1 / ally2): the rows gated on a built-in tactic are left out, the others lose scope and gate
        local old = rowsOf(job, oldCaps, catOld, allyT)
        local clean = #old > 0
        for _, r in ipairs(old) do
            clean = clean and r.scope == nil and r.tacticsIn == nil and r.tacticsNot == nil and not r.turn and r.target ~= 'ENEMY_ADD'
        end
        local gated = 0
        for _, r in ipairs(allyT.rules) do gated = gated + ((r.tacticsIn ~= nil or (r.turn and r.target == 'ENEMY_ADD')) and 1 or 0) end
        check(clean and #old == #allyT.rules - gated, job .. ': an older server gets the rows it had before (' .. #old .. ')')
        -- the party Stock set: the same rows on any server, no alliance row
        check(#rowsOf(job, stockCaps, catNew) == #M.STOCK_TEMPLATES[job].rules, job .. ': the Stock starter is whole on a server with ally2')
    end
    -- the alliance rows of every Stock Alliance set: gated on a built-in tactic, so a single party never has them in play; the
    -- party Stock sets carry no alliance field at all
    for job, t in pairs(M.ALLIANCE_TEMPLATES) do
        check(t.alliance == true and t.stock == true and t.name:find('^Stock Alliance ') ~= nil, job .. ': a built-in Stock Alliance set: ' .. tostring(t.name))
        for i, r in ipairs(t.rules) do
            if r.turn or r.target == 'ENEMY_ADD' or r.target == 'MAIN_TANK' or (r.cond and r.cond:find('_AOE', 1, true)) then
                -- (0.4.58i, F17) the sleep rows on adds are plain rules (no gate); the other alliance rows stay gated on alliance
                if r.target == 'ENEMY_ADD' then
                    check(r.tacticsIn == nil and r.tacticsNot == nil and r.cond == 'NOT_FOUGHT', string.format('%s row %d: a sleep row, no gate', job, i))
                else
                    check(r.tacticsIn == 'alliance', string.format('%s row %d: gated on alliance', job, i))
                end
            end
        end
    end

    local plainFields = 0
    for _, t in pairs(M.STOCK_TEMPLATES) do
        for _, r in ipairs(t.rules) do
            plainFields = plainFields + ((r.turn or r.scope or r.tacticsIn or r.tacticsNot or r.target == 'ENEMY_ADD' or r.target == 'MAIN_TANK') and 1 or 0)
        end
    end
    check(plainFields == 0, 'the party Stock sets carry no alliance field and no alliance target: ' .. plainFields)
    -- every party Stock row is in the job's Stock Alliance set, in the same order (an upstream change to a Stock row that is not
    -- carried over to the Stock Alliance set shows here)
    for job, t in pairs(M.STOCK_TEMPLATES) do
        local at, inOrder = 1, true
        local ally = M.ALLIANCE_TEMPLATES[job].rules
        for _, r in ipairs(t.rules) do
            local found = nil
            for j = at, #ally do
                local o = ally[j]
                if found == nil and o.kind == r.kind and o.name == r.name and o.target == r.target and o.cond == r.cond and o.arg == r.arg
                    and (o.cond2 == r.cond2 or (r.cond2 == nil and o.cond2 == M.NOT_MAIN_TANKS)) and o.arg2 == r.arg2 and o.retry == r.retry and o.tacticsIn == nil then
                    found = j
                end
            end

            inOrder = inOrder and found ~= nil
            at = found and found + 1 or at
        end

        check(inOrder, job .. ': the Stock Alliance set holds every Stock row, in the same order')
    end
end

-- ---------------------------------------------------------------- 7d. (0.4.46) the Stock Alliance sets as a difference over Stock
-- M.ALLIANCE_DELTA applied to the Stock sets as they are (M.stock_alliance): every step applies today, nothing of a Stock set
-- is changed, an upstream change to a Stock row is followed, and a step that no longer applies fails with the job, the step
-- and the row named.
do
    local function deep(v)
        if type(v) ~= 'table' then
            return type(v) .. ':' .. tostring(v)
        end

        local keys = {}
        for k in pairs(v) do keys[#keys + 1] = k end
        table.sort(keys, function(a, b) return tostring(a) < tostring(b) end)
        local p = {}
        for _, k in ipairs(keys) do p[#p + 1] = tostring(k) .. '=' .. deep(v[k]) end
        return '{' .. table.concat(p, ',') .. '}'
    end

    check(#M.ALLIANCE_PROBLEMS == 0, 'every Stock Alliance step applies to the Stock sets: ' .. table.concat(M.ALLIANCE_PROBLEMS, ' | '))
    local stockBefore, same, jobs = deep(M.STOCK_TEMPLATES), 0, 0
    for job in pairs(M.STOCK_TEMPLATES) do
        jobs = jobs + 1
        same = same + ((deep(M.stock_alliance(job)) == deep(M.ALLIANCE_TEMPLATES[job])) and 1 or 0)
    end

    -- (2026-12-26) 22: the 18 jobs of the era and the four optional ones (Dancer, Scholar, Geomancer, Rune Fencer)
    check(same == jobs and jobs == 22, string.format('M.stock_alliance gives the Stock Alliance set of every job again (%d of %d)', same, jobs))
    check(deep(M.STOCK_TEMPLATES) == stockBefore, 'making the Stock Alliance sets changes nothing of the Stock sets')
    -- The tankless-party and designated-tank Provoke rows both need the alliance guard, as does Flash.
    local guarded = { PROVOKE = 0, FLASH = 0 }
    for i, row in ipairs(M.ALLIANCE_TEMPLATES.RUN.rules) do
        if row.target == 'TARGET' and guarded[row.name] then
            local original = M.STOCK_TEMPLATES.RUN.rules[i]
            local slot = row.name == 'PROVOKE' and 'cond3' or 'cond2'
            check(row[slot] == 'MAIN_TANK_NOT_ON' and original[slot] == nil,
                  'RUN row ' .. i .. ' guards ' .. row.name .. ' only in Stock Alliance')
            guarded[row.name] = guarded[row.name] + 1
        end
    end
    check(guarded.PROVOKE == 2 and guarded.FLASH == 1, 'RUN retains both Provoke branches and Flash')
    check(M.stock_row_key({ target = 'PARTY', kind = 'family', name = 'CURE' }) == 'PARTY family:CURE' and M.stock_row_key({ target = 'TARGET', kind = 'nuke' }) == 'TARGET nuke',
          'a Stock row is named by its target and action')

    -- an upstream change to the job's Stock set, then the job's Stock Alliance set (the Stock set is put back)
    local function withStock(job, change)
        local was = M.STOCK_TEMPLATES[job]
        local copy = {}
        for k, v in pairs(was) do copy[k] = v end
        copy.rules = {}
        for _, r in ipairs(was.rules) do
            local row = {}
            for k, v in pairs(r) do row[k] = v end
            copy.rules[#copy.rules + 1] = row
        end

        change(copy.rules)
        M.STOCK_TEMPLATES[job] = copy
        local t, why = M.stock_alliance(job)
        M.STOCK_TEMPLATES[job] = was
        return t, why
    end

    local function find(rules, key)
        for i, r in ipairs(rules) do
            if M.stock_row_key(r) == key then
                return i
            end
        end
    end

    -- followed: a new Stock row first, the -na rows in another order, the Cure threshold changed
    local t = withStock('WHM', function(rules)
        table.insert(rules, 1, { on = true, target = 'SELF', cond = 'MPP_LT', arg = '20', kind = 'item', name = 'ETHER' })
        local a, b = find(rules, 'PARTY spell:POISONA'), find(rules, 'PARTY spell:CURSNA')
        rules[a], rules[b] = rules[b], rules[a]
        for _, r in ipairs(rules) do
            if r.kind == 'family' and r.name == 'CURE' and r.arg == '75' then r.arg = '80' end
        end
    end)
    local ally = t and t.rules or {}
    local na, cure80 = find(ally, 'PARTY spell:CURSNA'), nil
    for i, r in ipairs(ally) do
        if r.target == 'PARTY' and r.name == 'CURE' and r.arg == '80' then cure80 = i end
    end

    check(t ~= nil and #ally == #M.ALLIANCE_TEMPLATES.WHM.rules + 1 and find(ally, 'SELF item:ETHER') ~= nil and na ~= nil and ally[na].scope == 'A'
          and na < find(ally, 'PARTY spell:POISONA') and cure80 ~= nil and ally[cure80 + 1].target == 'MAIN_TANK',
          'upstream adds, moves and changes Stock rows: the Stock Alliance set follows (the new row, the -na rows in the new order and alliance-wide, the main tank\'s Cure below the changed Cure)')

    -- a Stock row a step needs is gone
    local none, why = withStock('PLD', function(rules) table.remove(rules, find(rules, 'TARGET spell:FLASH')) end)
    check(none == nil and tostring(why):find('Stock Alliance PLD', 1, true) ~= nil and tostring(why):find('"TARGET spell:FLASH"', 1, true) ~= nil
          and tostring(why):find('step 2', 1, true) ~= nil, 'a Stock row removed upstream: the job, the step and the row named - ' .. tostring(why))
    -- a changed row (its target): the same
    none, why = withStock('WAR', function(rules)
        for _, r in ipairs(rules) do
            if r.name == 'PROVOKE' then r.target = 'ENEMY' end
        end
    end)
    check(none == nil and tostring(why):find('"TARGET ja:PROVOKE"', 1, true) ~= nil, 'a Stock row with another target: named - ' .. tostring(why))
    -- a row a step changes is there twice now
    none, why = withStock('MNK', function(rules)
        local i = find(rules, 'SELF ja:COUNTERSTANCE')
        local twice = {}
        for k, v in pairs(rules[i]) do twice[k] = v end
        twice.cond = 'HPP_LT'
        table.insert(rules, i + 1, twice)
    end)
    check(none == nil and tostring(why):find('has 2 rows "SELF ja:COUNTERSTANCE"', 1, true) ~= nil, 'a changed Stock row there twice: named - ' .. tostring(why))
    -- a field a step adds is the Stock row's own now
    none, why = withStock('WHM', function(rules)
        local r = rules[find(rules, 'PARTY family:PROTECTRA')]
        r.cond3, r.arg3 = 'MPP_GTE', '50'
    end)
    -- (either of the two fields is named first: the order of a Lua table's keys)
    check(none == nil and (tostring(why):find('field "cond3"', 1, true) ~= nil or tostring(why):find('field "arg3"', 1, true) ~= nil)
          and tostring(why):find('PARTY family:PROTECTRA', 1, true) ~= nil,
          'a field the step sets is the Stock row\'s own now: named - ' .. tostring(why))
    check(deep(M.STOCK_TEMPLATES) == stockBefore, 'the Stock sets are as they were after the trials')
end

-- ---------------------------------------------------------------- 7c. (0.4.43, cap allyset1) the Stock Alliance set in the editor
do
    local cat = S.catStock
    local mate = { slot = 3, id = 9, name = 'Vex', job = 'WHM', level = 75, sub = 'BLM', subLevel = 37, chosen = 0, out = true,
                   live = { state = 'job', why = '-', num = 0, fb = 0, dropped = 0 } }
    S.server = { version = 12, maxRules = 32, maxLine = 120, maxChunks = 64,
                 caps = { live = true, stock1 = true, ally1 = true, ally2 = true, fallen1 = true, ecosys = true, healer1 = true, pet1 = true, ws1 = true } }
    S.draft = nil
    check(M.open_stock('WHM', cat, true) == nil, 'no Stock Alliance view from a server without allyset1')
    S.server.caps.allyset1 = true
    local d = M.open_stock('WHM', cat, true)
    check(d ~= nil and d.stockView and d.allianceView and d.name == 'Stock Alliance White Mage' and not d.dirty, 'the Stock Alliance set opens as a view')
    local st = M.bar_state(d, mate)
    check(st.state:find('in a formed alliance', 1, true) ~= nil and st.actions[1] and st.actions[1].id == 'assign', 'its bar: used in a formed alliance, and "Use always": ' .. tostring(st.state))
    local sent = {}
    local savedEnq, savedRead, savedBusy = M.enqueue, M.read_mates, M.busy
    M.enqueue = function(job) sent[#sent + 1] = job.lines[1] end
    M.read_mates = function() end
    M.busy = function() return false end
    M.bar_do('assign', d, mate)
    check(sent[1] == '/say !squad ruleset 3 alliance', 'Use always sends !squad ruleset 3 alliance: ' .. tostring(sent[1]))
    sent = {}
    M.assign(3, nil, true)
    check(sent[1] == '/say !squad ruleset 3 off', 'Back to the Stock set sends off: ' .. tostring(sent[1]))
    M.enqueue, M.read_mates, M.busy = savedEnq, savedRead, savedBusy
    S.progress = nil
    mate.chosen = M.ALLY_NUM
    check(M.bar_state(d, mate).state:find('also outside an alliance', 1, true) ~= nil, 'chosen by hand: said')
    check(M.set_label(M.ALLY_NUM) == 'Stock Alliance set', 'its label')
    mate.chosen, mate.builtin = 0, 'alliance'
    check(M.running_line(mate, d) == 'Stock Alliance set', 'what it runs, in a formed alliance: ' .. tostring(M.running_line(mate, d)))
    mate.builtin, mate.fromPlan = 'stock', true
    check(M.running_line(mate, d) == 'Stock set  (chosen by the plan in use)', 'in a party, the plan chose it: ' .. tostring(M.running_line(mate, d)))
    mate.fromPlan = nil
    -- a change makes it a set of the player's own
    d.dirty = true
    check(M.stock_touched(d) and not d.stockView and not d.allianceView and d.name == 'My WHM alliance rules', 'changed: a set of your own to save: ' .. tostring(d.name))
    -- the mate line's fields 22-23
    local fields = {}
    for v in ('GSQ|1|mate|3|9|Vex|WHM|75|BLM|-1|1|37|job|-|0|0|0|mate|out|1|2|a|p'):gmatch('[^|]+') do fields[#fields + 1] = v end
    local parsed = M._parse_mates and M._parse_mates({ fields }) or nil
    if parsed then
        check(parsed[1].chosen == M.ALLY_NUM and parsed[1].builtin == 'alliance' and parsed[1].fromPlan == true and parsed[1].party == 2,
            'the mate line: chosen -1, the Stock Alliance set running, chosen by the plan')
    end
end

-- ---------------------------------------------------------------- 8. the words: conditions, rule status, the name a "w" takes
check(M.cond_text('ENEMY_WATCH', 'STUN') == 'Enemy starts something on the watchlist stun', 'the watchlist condition in words: ' .. M.cond_text('ENEMY_WATCH', 'STUN'))
check(M.cond_text('ENEMY_EFFECTS', 'CHAINSPELL.MANAFONT') == 'Enemy has one of Chainspell, Manafont', 'the effects condition in words: ' .. M.cond_text('ENEMY_EFFECTS', 'CHAINSPELL.MANAFONT'))
check(M.cond_text('ENEMY_EFFECTS', 'SOUL_VOICE') == 'Enemy has one of Soul Voice' and M.cond_text('ENEMY_WATCH', nil) == 'Enemy starts something on the watchlist ?'
      and M.cond_text('ENEMY_EFFECTS', nil) == 'Enemy has one of ?', 'one effect, and no value yet')
check(M.cond_text('ENEMY_NAMED', 'GOBLIN_THUG') == 'Enemy is Goblin Thug' and M.cond_text('ENEMY_KILL_NEXT') == 'Enemy is the kill target', 'the others as before')
for _, id in ipairs({ 'ENEMY_WATCH', 'ENEMY_EFFECTS', 'ENEMY_KILL_NEXT' }) do
    local text = M.cond_text(id, 'STUN') .. ' / ' .. M.cond_short(id, 'STUN')
    check(not text:find('watchlist$') and not text:find('effects$') and not text:find('STUN%l'), id .. ': no unit word stuck to the value: ' .. text)
end
check(M.count_problem('w', nil, 'ENEMY_WATCH') == 'needs the name of a watchlist' and M.count_problem('w', 'STUN', 'ENEMY_WATCH') == nil
      and M.count_problem('w', 'two words', 'ENEMY_WATCH') ~= nil, 'a watchlist condition asks for a watchlist\'s name')
check(M.count_problem('w', nil, 'ENEMY_NAMED') == 'needs the name of a monster' and M.count_problem('w', nil, 'ENEMY_MOVE') == 'needs the name of a move',
      'the name conditions ask for a monster or a move, as before')
do
    local cat = { conds = { ENEMY_WATCH = { kind = 'w' }, ENEMY_EFFECTS = { kind = 'x' }, ENEMY_NAMED = { kind = 'w' } }, targets = { 'TARGET' } }
    local function problem(line)
        return tostring(M.check_draft({ job = 'BLM', name = 'Stun', rules = { (assert(M.decode_rule(line), line)) } }, cat))
    end
    check(problem('1,TARGET,ENEMY_WATCH,,,,s,STUN,'):find('needs the name of a watchlist', 1, true) ~= nil, 'a rule without the watchlist\'s name says so: ' .. problem('1,TARGET,ENEMY_WATCH,,,,s,STUN,'))
    check(problem('1,TARGET,ENEMY_NAMED,,,,s,STUN,'):find('needs the name of a monster', 1, true) ~= nil, 'a rule without the monster\'s name says so: ' .. problem('1,TARGET,ENEMY_NAMED,,,,s,STUN,'))
    check(problem('1,TARGET,ENEMY_EFFECTS,,,,s,STUN,'):find('one to three status effects', 1, true) ~= nil, 'a rule without effects says so')
    check(problem('1,TARGET,ENEMY_WATCH,STUN,ENEMY_EFFECTS,CHAINSPELL.MANAFONT,s,STUN,') == 'nil', 'a rule with both is fine: ' .. problem('1,TARGET,ENEMY_WATCH,STUN,ENEMY_EFFECTS,CHAINSPELL.MANAFONT,s,STUN,'))
end
check(M.TARGET_HELP.MAIN_TANK:find('"/p tank swap"', 1, true) ~= nil and M.TARGET_HELP.MAIN_TANK:find('"/p swap"', 1, true) == nil, 'Main tank: the call is /p tank swap')
-- rule status: the engine's alliance states have words (gambits_rule_note.h Gated 13 ... Asleep 16; 0.4.44: careful 17 is gone)
do
    local header = io.open(SERVER_ROOT .. '/src/map/ai/helpers/gambits_rule_note.h', 'rb')
    local text = header and header:read('*a') or ''
    if header then header:close() end
    local want = { Gated = 13, Held = 14, OthersTurn = 15, Asleep = 16 }
    for name, number in pairs(want) do
        check(text == '' or tonumber(text:match(name .. '%s*=%s*(%d+)')) == number, 'the engine\'s number for ' .. name .. ' is ' .. number)
        local short, tone, long = M.rule_status_text({ on = true, target = 'TARGET', cond = 'ALWAYS', kind = 'ranged' }, { state = number, arg = 0 })
        check(type(short) == 'string' and #short <= 24 and tone == 'note' and type(long) == 'string' and #long > #short, name .. ': ' .. tostring(short))
    end
    check(M.RULE_STATES[13][1] == 'off by tactic or state' and M.RULE_STATES[14][1] == 'held' and M.RULE_STATES[15][1] == 'another member\'s turn'
          and M.RULE_STATES[16][1] == 'target asleep', 'their short words')
    -- (0.4.60) one number, two cases: told apart by the rule
    local function said(r, state) local a, _, c = M.rule_status_text(r, { state = state, arg = 0 }) return a, c end
    local hate = { on = true, target = 'TARGET', cond = 'ALWAYS', kind = 'ja', name = 'PROVOKE' }
    local short, long = said(hate, 15)
    check(short == 'main tank holds it' and long:find('The main tank holds this monster', 1, true) ~= nil, 'a hate rule held back names the main tank: ' .. tostring(short))
    hate.turn = true
    check(said(hate, 15) == 'another member\'s turn', 'a rule In turn keeps its words')
    check(said({ on = true, target = 'PARTY', cond = 'HPP_LT', arg = '70', kind = 'family', name = 'CURE' }, 8) == 'someone is casting it', 'a Cure left out: another member is casting it')
    local cs, cl = said({ on = true, target = 'PARTY', cond = 'HPP_LT', arg = '70', kind = 'curefit' }, 8)
    check(cs == 'nothing to use' and cl:find('Or another member is casting a cure', 1, true) ~= nil, 'Cure to fit: either')
    -- (0.4.60) the help names the jobs the server counts (squad_party_role.h ByJob)
    check(not M.TARGET_HELP.CASTER:find('RUN', 1, true) and not M.TARGET_HELP.MELEE:find('BLU', 1, true) and M.TARGET_HELP.MELEE:find('not PLD or RUN', 1, true) ~= nil
          and not M.TARGET_HELP.PARTY_LOWEST_HPP:find('15 yalms', 1, true) and M.SUBJECT_HELP.OOC:find('3 seconds', 1, true) ~= nil, 'targets and Out of combat say what the server does')
    check(text == '' or text:match('Careful%s*=') == nil, '(0.4.44) the engine has no careful state any more')
    check(M.RULE_STATES[17] == nil and M.rule_status_text({ on = true, target = 'TARGET', cond = 'ALWAYS', kind = 'nuke' }, { state = 17, arg = 0 }) == nil,
          '(0.4.44) an older server\'s careful state 17 shows no status (quiet)')
end

-- ---------------------------------------------------------------- (0.4.53) Reraise in the Stock Alliance sets
-- (the owner, after a wipe with nobody on Reraise: "put it into the alliance gambits for classes that have reraise")
do
    local function reraiseAt(rules)
        for i, r in ipairs(rules) do
            if r.kind == 'family' and r.name == 'RERAISE' then
                return i, r
            end
        end

        return nil
    end

    local have = {}
    for job, t in pairs(M.ALLIANCE_TEMPLATES) do
        local at, r = reraiseAt(t.rules)
        if at then
            have[#have + 1] = job
            check(r.target == 'SELF' and r.tacticsIn == 'alliance' and r.ooc == true and r.cond == 'NOT_STATUS' and r.arg == 'RERAISE'
                  and r.cond2 == 'MPP_GTE' and r.arg2 == '25' and r.cond3 == 'NOT_STATUS' and r.arg3 == 'WEAKNESS',
                  job .. ': Self, no Reraise, MP 25 %+, not weakened, In an alliance, also out of combat')
            local lastCure, firstDamage = 0, nil
            for i, o in ipairs(t.rules) do
                if o.name == 'CURE' then lastCure = i end
                if firstDamage == nil and (o.kind == 'burst' or o.kind == 'nuke' or o.name == 'ELEMENTAL_SEAL') then firstDamage = i end
            end

            check(at > lastCure or job == 'BLM', job .. ': below every Cure (the BLM\'s only Cure, for itself, stands after its nukes)')
            check(firstDamage == nil or at < firstDamage, job .. ': above the nukes')
        end

        check(reraiseAt(M.STOCK_TEMPLATES[job].rules) == nil, job .. ': none in the Stock set (upstream\'s)')
    end

    table.sort(have)
    check(table.concat(have, ' ') == 'BLM BRD RDM SMN WHM', 'the jobs with the Reraise row: ' .. table.concat(have, ' '))
    local _, whm = reraiseAt(M.ALLIANCE_TEMPLATES.WHM.rules)
    check(M.rule_short(whm) == 'Self: No Reraise + MP >= 25% + No Weakness + In an alliance -> Best of Reraise (also out of combat)', 'its line: ' .. M.rule_short(whm))
    -- a member whose jobs do not know Reraise (a Black Mage without White Mage as support job): the engine finds no spell of the
    -- family and notes "not ready" (state 9), as for the /WHM Cure row of the Stock sets
    local short = M.rule_status_text(whm, { state = 9, arg = 0 })
    check(short == 'not ready', 'the status of the row for a member that does not know it: ' .. tostring(short))
    io.write('Reraise row: ', M.rule_short(whm), '\n')
end

io.write(string.format('\npassed %d, failed %d\n', passed, failed))
os.exit(failed == 0 and 0 or 1)
