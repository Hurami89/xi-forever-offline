-- Gambits 0.4.74 (2026-12-31, Discord blitz): the rules that ask the plan (Squads > Plan > Support): the target Active tank, the
-- condition Plan (HP below its value / says Regen), the actions Songs from the plan and Rolls from the plan (server cap plansup1),
-- and share code format 19. No game, no Ashita.
--   luajit test_gambits_plan_support.lua <server>/modules/custom/lua <server>/scripts/globals/gambits.lua
--                                <server>/scripts/enum/job_ability.codegen.lua <kit>/addons-src/Gambits <work folder> <server root>
-- The stand-ins (server, editor, window) are the first section of test_gambits_rule_status.lua beside this file.
local here = (arg[0] or ''):match('^(.*)[/\\][^/\\]*$') or '.'
local f = assert(io.open(here .. '/test_gambits_rule_status.lua', 'rb'))
local base = f:read('*a'):gsub('\r\n', '\n')
f:close()
local cut = assert(base:find('\n%-%- =+ the member out'), 'test_gambits_rule_status.lua: the first section was not found')
local body = [==[
local SC = dofile(ADDON_DIR .. '/share_code.lua')
for _, name in ipairs({ 'SquadCondSubjectEngine', 'SquadWsRuleEngine', 'SquadPetRuleEngine', 'SquadLogicEngine', 'SquadRoleCondEngine', 'SquadHealerEngine',
                        'SquadEcosystemEngine', 'SquadPactEngine', 'SquadHateNameEngine', 'SquadGambitsBatchEngine', 'SquadFeedbackEngine', 'SquadRoleSubjectEngine' }) do
    rawset(_G, name, function() return 1 end)
end

R.alliancesOn, R.allianceReady, R.tierReady = function() return true end, function() return true end, function() return true end
xi.alliance = xi.alliance or {}
xi.alliance.support = { expand = function() return {} end }
local function engine(on) rawset(_G, 'SquadPlanSupportEngine', on and function() return 1 end or nil) end
local ALL_CAPS = { live = true, subj = true, logic1 = true, rcond = true, pet1 = true, ws1 = true, healer1 = true, ally1 = true, smart1 = true, smart4 = true, plansup1 = true }
local function server(without)
    local out = {}
    for k, v in pairs(ALL_CAPS) do out[k] = v end
    for _, k in ipairs(without or {}) do out[k] = nil end
    S.server = { version = 12, maxRules = 32, maxLine = 120, maxChunks = 64, caps = out }
end
local function catalog(flags) n = n + 1; return parsed(run('catm ' .. n .. ' 1 ' .. flags)) end
local function draftOf(job, rules) return { num = 3, rev = '1', job = job, name = 'X', flags = 'o', rules = rules } end
local function onServer(row, job)
    local rule_, e = G.decodeRule(M.encode_rule(row), 1)
    local problems = rule_ and R.setProblems({ format = R.SET_FORMAT, version = R.VERSION, id = 'x', name = 'X', job = job, num = 1, rules = { rule_ } }) or { tostring(e) }
    return rule_, problems
end
local function same(a, b) return M.encode_rule(a) == M.encode_rule(b) end
local cure  = { on = true, target = 'ACTIVE_TANK', cond = 'PLAN_HP_LT', arg = '70', kind = 'curefit' }
local regen = { on = true, target = 'ACTIVE_TANK', scope = 'A', cond = 'PLAN_REGEN', kind = 'regenfit' }
local songs = { on = true, target = 'SELF', cond = 'ALWAYS', kind = 'plansongs' }
local rolls = { on = true, target = 'SELF', cond = 'ALWAYS', kind = 'planrolls' }
local ROWS = { { 'cure', cure, 'WHM' }, { 'regen', regen, 'WHM' }, { 'songs', songs, 'BRD' }, { 'rolls', rolls, 'COR' } }

rawset(_G, 'SquadSmartPickEngine', function() return 1 end)
rawset(_G, 'SquadSmartFitEngine', function() return 1 end)
section('the word, and an older server')
engine(false)
check(not table.concat(run('hello 1'), ' '):find('plansup1', 1, true), 'an older map server: no plansup1')
engine(true)
check(table.concat(run('hello 1'), ' '):find('plansup1', 1, true) ~= nil, 'with the map server: plansup1')
for _, line in ipairs(run('hello 3')) do check(#line <= 140 and not line:find('|err|', 1, true), #line .. ' bytes: ' .. line) end
for _, flags in ipairs({ 'jm', 'jmfsoh', 'jmfsohgw', 'jmfsohgwab' }) do
    n = n + 1
    check(not table.concat(run('catm ' .. n .. ' 1 ' .. flags), ' '):find('PLAN_', 1, true), 'catm ' .. flags .. ' does not list the conditions')
end
local function lists(list, want) for _, v in ipairs(list) do if v == want then return true end end return false end
server({ 'plansup1' })
local OLD = assert(catalog('jmfsohgw'))
check(OLD.conds.PLAN_HP_LT == nil and not lists(OLD.targets, 'ACTIVE_TANK') and lists(OLD.targets, 'MAIN_TANK'), 'an older server: the editor offers none of it')
server()
local cat = assert(catalog('jmfsohgw'))
check(cat.conds.PLAN_HP_LT and cat.conds.PLAN_REGEN and lists(cat.targets, 'ACTIVE_TANK'), 'with the word: the target and both conditions')

section('the editor and the server agree')
for _, e in ipairs(ROWS) do
    local label, row, job = e[1], e[2], e[3]
    local line = M.encode_rule(row)
    check(#line <= 120, label .. ': the rule line fits - ' .. line)
    check(M.check_draft(draftOf(job, { row }), cat) == nil, label .. ': the editor\'s check - ' .. tostring(M.check_draft(draftOf(job, { row }), cat)))
    check(same(M.decode_rule(line), row), label .. ': read back')
    local rule_, problems = onServer(row, job)
    check(rule_ ~= nil and #problems == 0, label .. ': the server takes it - ' .. tostring(problems[1]))
    check(rule_ ~= nil and G.encodeRule(rule_, 1) ~= nil and same(M.decode_rule(G.encodeRule(rule_, 1)), row), label .. ': and it comes back as it was')
end
local function with(row, more) local out = {}; for k, v in pairs(row) do out[k] = v end; for k, v in pairs(more) do out[k] = v end; return out end
for label, bad in pairs({ ['the plan\'s HP on Party'] = with(cure, { target = 'PARTY' }), ['about this mate'] = with(cure, { of1 = 'SELF' }), ['songs on Party'] = with(songs, { target = 'PARTY' }) }) do
    check(M.check_draft(draftOf('BRD', { bad }), cat) ~= nil, label .. ': the editor refuses it')
    local _, problems = onServer(bad, 'BRD')
    check(#problems > 0, label .. ': and the server - ' .. tostring(problems[1]))
end

section('the texts')
for _, e in ipairs({ { cure, 'Active tank', 'HP below the plan\'s value, else 70%', 'Cure to fit' }, { regen, 'Active tank', 'The plan says Regen', 'Regen to fit' },
                     { songs, 'Self', 'Always', 'Songs from the plan' }, { rolls, 'Self', 'Always', 'Rolls from the plan' } }) do
    local long, short = M.rule_summary(e[1], cat), M.rule_short(e[1], cat)
    check(long:find(e[2], 1, true) and long:find(e[3], 1, true) and long:find(e[4], 1, true), 'the full wording - ' .. long)
    check(short:find(e[2], 1, true) and short:find(e[4], 1, true), 'the short line - ' .. short)
end
for _, k in ipairs({ 'plansongs', 'planrolls' }) do check(#(M.KIND_HELP[k] or '') > 50, k .. ' has its help') end
check(#(M.TARGET_HELP.ACTIVE_TANK or '') > 50, 'and so has the target')

section('where it is offered')
S.showAlly = true -- ("Show alliance fields", as Main tank)
local function offers(target, of) for _, subj in ipairs(M.subjects_for(1, target, cat, true, of)) do if subj.key == 'PLAN' then return true end end return false end
check(offers('ACTIVE_TANK') and not offers('PARTY') and not offers('MAIN_TANK') and not offers('TARGET') and not offers('ACTIVE_TANK', 'SELF'), 'the condition Plan: about the active tank alone')
check(M.kind_job_ok('plansongs', 'BRD') and M.kind_job_ok('plansongs', 'WHM', 'BRD') and not M.kind_job_ok('plansongs', 'WHM', 'BLM'), 'songs: a Bard, main or support job')
check(M.kind_job_ok('planrolls', 'COR') and not M.kind_job_ok('planrolls', 'BRD'), 'rolls: a Corsair')
do
    local r = { on = true, target = 'PARTY', cond = 'ALWAYS', kind = 'family', name = 'MARCH' }
    M.set_action(r, 'plansongs')
    check(r.kind == 'plansongs' and r.name == nil and r.target == 'SELF', 'chosen in the editor: the target becomes Self, no name')
end

section('the window and the share code')
do
    local g = fakeGui()
    setup(g, 1, draftOf('WHM', { cure, regen }))
    server()
    S.cat = cat
    local ok, err = pcall(M.draw)
    check(ok and balanced(g) and g.formats == 0, 'the editor draws such a set: ' .. tostring(err))
end
for _, e in ipairs(ROWS) do
    local code = SC.encode({ job = e[3], name = 'X', rules = { e[2] } })
    local back = code and SC.decode(code)
    check(code and code:sub(1, 3) == 'GSJ' and back and same(back.rules[1], e[2]), e[1] .. ': GSJ, and back - ' .. tostring(code))
end
do
    local code = SC.encode({ job = 'BRD', name = 'X', rules = { { on = true, target = 'TARGET', cond = 'ALWAYS', kind = 'threnweak' } } })
    check(code:sub(1, 3) == 'GSH', 'Best Threnody keeps its format 17: ' .. code:sub(1, 3))
end

print(string.format('\n%d checks passed, %d failed', passed, failed))
os.exit(failed == 0 and 0 or 1)
]==]
local chunk = assert((loadstring or load)(base:sub(1, cut) .. '\n' .. body, '@test_gambits_plan_support.lua'))
chunk(...)