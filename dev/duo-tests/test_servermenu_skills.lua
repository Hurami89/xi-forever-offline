-- Tests for servermenu 1.80 (2026-12-14): the Profile window's Skills view.
-- The view's functions (X.skills*) are read out of servermenu.lua and run on stand-ins for ImGui and the menu's helpers.
-- The squadskills: lines below are what modules/custom/lua/squad.lua (!squad sheet <slot> skills) wrote in play: a
-- Warrior 20 / Monk 1 that is out (a New mate, its skills below the caps), and a Black Mage 20 / White Mage 1 that is
-- away (caps only). The answers for two mates come in turns, as they did when two copies of the menu showed two mates.
-- How it looks is checked in game.
--   luajit test_servermenu_skills.lua [servermenu.lua]
local HERE = (arg and arg[0] and arg[0]:match('^(.*)[/\\][^/\\]*$')) or '.'
local MENU = arg[1] or (HERE .. '/../../addons-src/servermenu/servermenu.lua')
local passed, failed = 0, 0
local function check(c, l) if c then passed = passed + 1 else failed = failed + 1; io.write('FAIL: ', tostring(l), '\n') end end
local function section(n) io.write('\n== ', n, '\n') end
local function readAll(p) local f = assert(io.open(p, 'rb')); local s = f:read('*a'); f:close(); return (s:gsub('\r\n', '\n')) end
local loadChunk = loadstring or load

local src = readAll(MENU)
local function grab(name)
    local a = assert(src:find('\nfunction ' .. name:gsub('%.', '%%.') .. '%('), 'missing ' .. name)
    local b = assert(src:find('\nend\n', a, true), 'no end for ' .. name)
    return src:sub(a + 1, b + 4)
end
local function grabTable(name)
    local a = assert(src:find('\n' .. name:gsub('%.', '%%.') .. ' = '), 'missing ' .. name)
    local b = assert(src:find(';\n', a, true), 'no end for ' .. name)
    return src:sub(a + 1, b + 1)
end
local function grabLine(start)
    local a = assert(src:find('\n' .. start, 1, true), 'missing ' .. start)
    local b = assert(src:find('\n', a + 1, true))
    return src:sub(a + 1, b)
end

local WAR_OUT = [[
squadskills:1|1|20|1|c|1.31.55,2.34.60,3.36.60,4.34.60,5.60.63,6.36.63,7.34.60,8.34.60,11.34.60,12.34.60,25.31.55,26.31.55,27.31.55
squadskills:1|1|20|1|d|28.0.6,29.55.58,30.55.58,31.55.58
squadskills:1|1|20|1|m|
squadskills:1|end
]]
-- the away Black Mage (slot 3) and a White Mage that is out (slot 5), line by line in turns
local TURNS = [[
squadskills:3|0|20|1|c|2.55.55,7.51.51,11.58.58,12.60.60,27.55.55
squadskills:5|1|20|1|c|2.0.4,7.0.4,11.47.60,12.33.58,27.29.51
squadskills:3|0|20|1|d|29.51.51,30.4.4
squadskills:5|1|20|1|d|29.39.51,30.38.55
squadskills:3|0|20|1|m|32.6.6,33.6.6,34.51.51,35.58.58,36.63.63,37.63.63
squadskills:5|1|20|1|m|32.36.63,33.61.63,34.38.58,35.41.58,36.0.6,37.0.6
squadskills:3|end
squadskills:5|end
]]

-- ---------------------------------------------------------------- stand-ins for the menu's helpers
local clock = 100
function now() return clock end
local sent, drawn, tips, bars = {}, {}, {}, {}
local clicks = {}
function enqueue(command, delay) sent[#sent + 1] = command end
function has(name) return imgui ~= nil and type(imgui[name]) == 'function' end
function px(n) return n end
local function draw(text, color) drawn[#drawn + 1] = { tostring(text), color } end
function colorText(color, text) assert(color ~= nil, 'a colour is missing for "' .. tostring(text) .. '"'); draw(text, color) end
function dimText(text) draw(text) end
function tint(color, text) assert(color ~= nil, 'a colour is missing for "' .. tostring(text) .. '"'); draw(text, color) end
function wrapped(text, color) draw(text, color) end
function tooltip(text) if text ~= nil then tips[#tips + 1] = tostring(text) end end
function gap() end
function contentWidth() return 540 end
function button(label, id)
    draw('[' .. tostring(label) .. ']')
    if clicks[id] then clicks[id] = nil; return true end
    return false
end
U = { push = function() return 1 end, pop = function() end }
C = setmetatable({}, { __index = function(_, k) return { k } end })   -- every colour knows its name
S = { queue = {}, mates = { { slot = 1, out = true }, { slot = 3, out = false }, { slot = 5, out = true } } }
imgui = {
    SameLine = function() end, Separator = function() end,
    ProgressBar = function(fraction, size, label)
        assert(fraction >= 0 and fraction <= 1, 'a bar outside 0-1')
        bars[#bars + 1] = fraction
    end,
}
X = { caps = { skills1 = true } }
function X.fit() return true end
function X.textW(text) return #tostring(text) * 7 end
function X.hovered() return true end

local code = {}
for _, t in ipairs({ 'X.SKILL_NAMES', 'X.SKILL_GROUPS' }) do code[#code + 1] = grabTable(t) end
code[#code + 1] = grabLine('X.SKILLS_RETRY, X.SKILLS_REFRESH = ')
for _, n in ipairs({ 'X.skillsAsk', 'X.skillsLine', 'X.skillsView' }) do code[#code + 1] = grab(n) end
assert(loadChunk(table.concat(code, '\n'), '=1.80 skills view'))()

local function feed(text)
    for line in text:gmatch('[^\n]+') do
        local at = line:find('squadskills:', 1, true)
        if at then X.skillsLine(line:sub(at + 12)) end
    end
end
local function view(slot, name)
    drawn, tips, bars = {}, {}, {}
    local ok, err = pcall(X.skillsView, slot, { hdr = { name = name } })
    if not ok then io.write('  the view failed: ', tostring(err), '\n') end
    return ok
end
local function shown(text)
    for _, t in ipairs(drawn) do if t[1]:find(text, 1, true) then return t end end
    return nil
end
local function tipped(text)
    for _, t in ipairs(tips) do if t:find(text, 1, true) then return true end end
    return false
end

section('the version, the tab and the hidden answer')
check(src:find("addon.version = '1.80';", 1, true) ~= nil, 'servermenu says 1.80')
check(src:find("local skillsTab = X.caps ~= nil and X.caps.skills1 == true;", 1, true) ~= nil, 'the tab only on a server that says skills1')
check(src:find("if view == 'skills' and not skillsTab then view = 'stats'; end", 1, true) ~= nil, 'Skills chosen on an older server shows Stats')
check(src:find("elseif view == 'skills' then\n            X.skillsView(S.sheetSlot, d);", 1, true) ~= nil, 'the tab shows X.skillsView')
check(src:find("local skillsAt = text:find('squadskills:', 1, true);", 1, true) ~= nil
    and src:find("X.skillsLine(text:sub(skillsAt + 12));", 1, true) ~= nil, 'the squadskills: lines are read and kept out of the chat log')

section('asking the server')
check(view(1, 'Elfo'), 'no answer yet: the view is drawn')
check(sent[1] == '/say !squad sheet 1 skills', 'it asks "!squad sheet 1 skills"')
check(shown('Asking the server...') ~= nil, 'and says so')
view(1, 'Elfo')
check(#sent == 1, 'not again in the next frame')
clock = clock + 7
view(1, 'Elfo')
check(#sent == 1 and shown('No answer from the server yet.') ~= nil, 'after 6 s: no answer yet, not asked again')
clock = clock + 4
view(1, 'Elfo')
check(#sent == 2 and sent[2] == '/say !squad sheet 1 skills', 'again after 10 s without an answer')

section('a mate that is out')
feed(WAR_OUT)
check(view(1, 'Elfo'), 'drawn')
check(shown('Read from Elfo while out') ~= nil, 'says the values are read from the mate')
check(shown('Combat skills') ~= nil and shown('Defense') ~= nil, 'its groups')
check(shown('Magic skills') == nil, 'no Magic group when it has none')
check(shown('Axe') ~= nil and shown('60 / 63') ~= nil, 'Axe 60 / 63')
check(shown('Katana') == nil, 'a skill its jobs do not have is not listed')
check(shown('Guard') ~= nil and shown('0 / 6') ~= nil, 'Guard from the support job (cap 6) at 0')
check(#bars == 17 and math.abs(bars[5] - 60 / 63) < 1e-9, 'a bar for each of the 17 skills, Axe at 60/63')
check(tipped('Axe 60: 3 below the cap of 63.'), 'the tooltip says how far from the cap')
check(shown('60 / 63')[2][1] == 'text', 'below the cap: the usual colour')

section('capped and above the cap')
feed('squadskills:1|1|20|1|c|5.63.63,3.66.60\nsquadskills:1|1|20|1|d|\nsquadskills:1|1|20|1|m|\nsquadskills:1|end')
view(1, 'Elfo')
check(shown('63 / 63') ~= nil and shown('63 / 63')[2][1] == 'good', 'at the cap: the good colour')
check(tipped('Axe 63: at the cap of its job at this level.'), 'and the tooltip says so')
check(shown('66 / 60')[2][1] == 'good' and tipped('Sword 66: 6 above the cap of 60 (gear or a bonus).'), 'above the cap (gear): good colour, and by how much')
check(#bars == 2 and bars[2] == 1, 'a bar above the cap stays full')

section('answers for two mates in turns (two menus showing two mates)')
feed(TURNS)
check(view(3, 'Taru'), 'the away mate is drawn')
check(shown('Taru is not out') ~= nil, 'says only the caps are known')
check(shown('Elemental Magic') ~= nil and shown('cap 63') ~= nil, 'Elemental Magic: cap 63')
check(shown('Divine Magic') ~= nil and shown('cap 6') ~= nil, 'Divine Magic from the support job: cap 6')
check(#bars == 0, 'no bars while away (its own skill is not known)')
check(tipped('the cap of its job at this level is 63. Call it to read its own skill.'), 'the tooltip says to call it')
check(view(5, 'Claudia') and shown('Healing Magic') ~= nil and shown('61 / 63') ~= nil, 'the other mate keeps its own answer')
check(view(3, 'Taru') and shown('cap 63') ~= nil, 'and the first one is still there: no "Asking the server..." loop')
local before = #sent
view(3, 'Taru')
check(#sent == before, 'an away mate with its answer is not asked again')

section('asking again')
clock = clock + 25
view(1, 'Elfo')
check(sent[#sent] == '/say !squad sheet 1 skills', 'a mate that is out: read again after 20 s')
S.mates[2].out = true
local count = #sent
clock = clock + 4
view(3, 'Taru')
check(#sent == count + 1 and sent[#sent] == '/say !squad sheet 3 skills', 'a mate called since its answer: asked again')
S.queue = { 'busy' }
clock = clock + 30
count = #sent
view(1, 'Elfo')
check(#sent == count, 'not while the menu still has lines to send')
S.queue = {}

section('lines that are not for the view')
local kept = X.skills.bySlot[1]
X.skillsLine('')
X.skillsLine('x|y')
X.skillsLine('1|1|20|1|c|broken')
X.skillsLine('nonsense')
check(X.skills.bySlot[1] == kept, 'broken lines: the answer in hand stays')
X.skillsLine('7|end')
check(X.skills.bySlot[7] == nil, 'an end without lines: nothing kept')

io.write(string.format('\n%d passed, %d failed\n', passed, failed))
os.exit(failed == 0 and 0 or 1)
