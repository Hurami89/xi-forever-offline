-- Gambits 0.4.75 (2026-12-31, the owner on DEV r234): the server's capability lines (GSQ|n|caps|..., before the hello line) must
-- not be lost when its answer comes in two halves with more than the timeout between, or when they never came. Without them
-- the editor takes the server for an old one: half the conditions and actions are gone and rules are locked.
--   luajit test_gambits_caps_kept.lua <kit>/addons-src/Gambits
local dir = assert(arg[1], 'the Gambits folder')
package.path = dir .. '/?.lua;' .. package.path
local clock, sent = 100, {}
local M = dofile(dir .. '/squad_editor.lua')
local T = M.transport or require('transport')
local api = { now = function() return clock end, queue_command = function(l) sent[#sent + 1] = l end, log = function() end,
              print = function() end, input_open = function() return false end }
if M.init then M.init(api) end
T.init(api)
local passed, failed = 0, 0
local function check(ok, what) if ok then passed = passed + 1 else failed = failed + 1; print('FAIL ' .. what) end end
local function pass(seconds) for _ = 1, math.ceil(seconds * 20) do clock = clock + 0.05; T.tick() end end
local function asked()
    local n, id = 0, nil
    for _, l in ipairs(sent) do
        local this = l:match('^/say !gsq hello (%d+)')
        if this then n, id = n + 1, this end
    end
    return n, id
end
local CAPS1, CAPS2 = 'healer1,wsonly1,ws1,stock1', 'smart3,hatename1,jobcond1'
local HELLO = '|hello|12|32|120|64|live,ecosys,subj'
local function line(id, rest) T.text_in('GSQ|' .. id .. rest) end
local function start()
    T.reset()
    sent, M._S.server = {}, nil
    pass(3)
    M.refresh()
    pass(1.5)
    return assert(select(2, asked()), 'no hello was sent')
end
local function all() return M.cap('healer1') and M.cap('wsonly1') and M.cap('hatename1') and M.cap('subj') end

local id = start()
line(id, '|caps|' .. CAPS1); line(id, '|caps|' .. CAPS2); line(id, HELLO)
check(all(), 'an answer in one piece: every word')
pass(2)
check(asked() == 1, 'and it is asked once: ' .. asked())

id = start()
line(id, '|caps|' .. CAPS1); line(id, '|caps|' .. CAPS2); pass(4.2); line(id, HELLO)
check(all(), 'the hello line comes 4.2 s after the caps lines: the words are kept')

id = start()
line(id, HELLO)
pass(1.5)
local _, again = asked()
check(again ~= id, 'a new server without a caps line: asked again')
if again ~= id then line(again, '|caps|' .. CAPS1); line(again, '|caps|' .. CAPS2); line(again, HELLO) end
check(all(), 'and the second answer counts')

start()
for _ = 1, 6 do local _, i = asked(); line(i, HELLO); pass(1.5) end
check(asked() == 3 and type(M._S.server) == 'table', 'a server that has none: asked 3 times at most, then used as it is: ' .. asked())
-- Refresh asks for the words again, and no answer keeps the window
start()
do local _, i = asked(); line(i, '|caps|item1'); line(i, HELLO) end
check(not M.cap('healer1') and type(M._S.server) == 'table', 'a short list to begin with')
T.reset(); M._S.catJob = 'BRD75'; M.refresh(); pass(1.5)
do local _, i = asked(); line(i, '|caps|' .. CAPS1); line(i, '|caps|' .. CAPS2); line(i, HELLO) end
check(all() and M._S.catJob == nil, 'asked again: every word, and the choices are read again')
T.reset(); M.refresh(); pass(16)
check(type(M._S.server) == 'table' and all(), 'no answer to a Refresh: the window stays as it was')
print(string.format('%d checks passed, %d failed', passed, failed))
os.exit(failed == 0 and 0 or 1)
