-- luajit dev/duo-tests/test_profile_close.lua
-- Exercise the real sheet renderer against an ImGui host with no viewport, Escape key
-- or title-bar close button. No network or player files are used.
local here = arg[0]:match('^(.*)[/\\]') or '.'
local path = here .. '/../../addons-src/servermenu/servermenu.lua'
local f = assert(io.open(path, 'rb'))
local src = f:read('*a'):gsub('\r\n', '\n')
f:close()
local compile = loadstring or load
assert(compile(src, '@' .. path))
local function section(first, last)
    local start = assert(src:find(first, 1, true))
    return src:sub(start, assert(src:find(last, start, true)) - 1)
end
local function noop() end
local function yes() return true end
local frames, starts, ends, prompts, scroll, presses = 0, 0, 0, 0, nil, 0
local pressed, visible, title, screen = false, true, false, {450, 300}
local pos, size, limits
S = {sheetOpen = {true}, sheetFresh = true, sheetSlot = 1, queue = {}, sheetWaitUntil = 1}
X = {inWorld = yes, windowColors = noop, vars = noop, pushFont = noop, popFont = noop,
     sheetShown = noop, orderedMates = function() return {} end, fit = noop,
     draftTick = noop, draftPrompt = function() prompts = prompts + 1 end}
U = {push = noop, pop = noop, esc = {window = noop}}
G, px, scaleWindow, dimText, now = yes, function(v) return v end, noop, noop, function() return 0 end
imgui = {
    GetIO = function() return {DisplaySize = screen} end,
    SetNextWindowPos = function(p) pos = p end,
    SetNextWindowSize = function(s) size = s end,
    SetNextWindowSizeConstraints = function(min, max) limits = {min, max} end,
    SetScrollY = function(y) scroll = y end,
    Begin = function(_, open) starts = starts + 1; if title then open[1] = false end; return visible end,
    End = function() ends = ends + 1 end,
}
function has(name) return type(imgui[name]) == 'function' end
function button(label, id, w, h)
    assert(label == 'Close' and id == 'sheetclose' and w >= 70 and h >= 28)
    presses = presses + 1
    return pressed
end
assert(compile(section('function X.display()', '-- (1.83p) the plans window')))()
assert(compile(section('function X.gearUnsaved()', 'function X.askGearWhen(')))()   -- (1.97) pieces and the When to wear lists
local draw = assert(compile(section('local function renderSheet()', 'local function renderActions()') .. '\nreturn renderSheet'))()
local command = assert(compile([[return function(first, sub, args, e)
]] .. section("    if first == '/sq' or first == '/squadpanel' then", "    if first ~= '/menu'") .. ' end'))()
local function frame()
    draw()
    frames = frames + 1
    assert(starts == frames and ends == frames, 'unbalanced ImGui frame')
end
frame()
assert(S.sheetOpen[1] and presses == 1, 'Close available before server response')
assert(pos[1] == 225 and pos[2] == 150, 'center without GetMainViewport')
assert(size[1] == 450 and size[2] == 300, 'first use fits')
for _, bound in ipairs(limits) do assert(bound[1] == 450 and bound[2] == 300) end
screen, pressed = {860, 370}, true
frame()
assert(limits[2][1] == 800 and limits[2][2] == 370, 'rotation and normal maximum')
assert(not S.sheetOpen[1], 'tap closes an unanswered profile')
S.sheetOpen[1] = true
X.draft = {count = function() return 1 end}
frame()
assert(S.sheetOpen[1] and X.draftAsk and prompts == 1 and scroll == 0, 'gear prompt in view')
pressed, X.draftAsk, title = false, nil, true
frame()
assert(S.sheetOpen[1] and X.draftAsk and prompts == 2, 'title bar also asks')
title, X.draftAsk = false, nil
local e = {}
command('/sq', 'sheet', {'/sq', 'sheet', 'CLOSE'}, e)
frame()
assert(e.blocked and S.sheetOpen[1] and X.draftAsk and prompts == 3, 'command honors draft')
visible, X.draft, X.draftAsk = false, nil, nil
command('/sq', 'sheet', {'/sq', 'sheet', 'close'}, {})
frame()
assert(not S.sheetOpen[1] and not S.sheetCloseRequested, 'command can close off-screen sheet')
command('/sq', 'sheet', {'/sq', 'sheet', 'close'}, {})
assert(not S.sheetCloseRequested, 'closing a closed sheet cannot affect the next one')
print('Profile close passed, including size, loading, gear prompt, command and balanced frames.')
