-- texluajit dev/stinkshell/test_stinkshell_percent.lua   (from the kit folder; a path as its argument tests that file instead)
-- (2026-12-24) A '%' in a Stinkshell line. Ashita's Text and TextWrapped read their text as a printf format, and the panel
-- draws what people typed, so "100% sure" or "%s" was a conversion with nothing behind it: the C runtime can end the game on
-- that (0xC0000409), for everyone who has the panel open. Takes the add-on's own drawing function out of its source and runs
-- it on a stand-in imgui that writes down every call, and whose Text and TextWrapped fail on a format they would read.
local path = arg and arg[1] or 'addons-src/stinkshell/stinkshell.lua'
local f = assert(io.open(path, 'rb'))
local src = f:read('*a'):gsub('\r\n', '\n')
f:close()
local from = assert(src:find('local function pushColors(list)', 1, true))
local to = assert(src:find('local function sameLine(', from, true))
local chunk = src:sub(from, to - 1) .. '\nreturn colored, plain'

local pass, fail = 0, 0
local function check(ok, what) if ok then pass = pass + 1 else fail = fail + 1 print('FAIL: ' .. what) end end

ImGuiCol_Text = 0
local function standIn(without, broken)
    local calls, g = {}, {}
    for _, name in ipairs({ 'PushStyleColor', 'PopStyleColor', 'PushTextWrapPos', 'PopTextWrapPos', 'TextUnformatted' }) do
        g[name] = function(...)
            table.insert(calls, { name, ... })
            if name == broken then error('stand-in: ' .. name .. ' failed') end
        end
    end
    for _, name in ipairs({ 'Text', 'TextWrapped' }) do
        g[name] = function(text)
            table.insert(calls, { name, text })
            -- what printf does with it: once every "%%" is taken out, a '%' left over is read as a conversion
            if (text:gsub('%%%%', '')):find('%%') then error('read as a format: ' .. text) end
        end
    end
    for _, name in ipairs(without or {}) do g[name] = nil end
    return g, calls
end

local function draw(without, broken, text, wrap)
    local g, calls = standIn(without, broken)
    imgui = g
    local colored = assert(loadstring(chunk))()
    local ok, err = pcall(colored, { 1, 1, 1, 1 }, text, wrap)
    local names = {}
    for i, call in ipairs(calls) do names[i] = call[1] end
    return ok, err, calls, table.concat(names, ' ')
end

local function count(calls, name)
    local n = 0
    for _, call in ipairs(calls) do if call[1] == name then n = n + 1 end end
    return n
end
local function drawn(calls, name)
    for _, call in ipairs(calls) do if call[1] == name then return call[2] end end
    return nil
end
local function balanced(calls)
    return count(calls, 'PushStyleColor') == count(calls, 'PopStyleColor')
        and count(calls, 'PushTextWrapPos') == count(calls, 'PopTextWrapPos')
end

local LINES = { '100% sure', 'drop rate 5%', '%s%s%s%s', '%n', 'HP % that', '50%% off', '%', 'a %d b %x c', 'no percent at all' }

-- 1. the game's own binding (everything there): a chat line is drawn unformatted and wrapped, exactly as typed
for _, line in ipairs(LINES) do
    local ok, err, calls, order = draw(nil, nil, line, true)
    check(ok, 'wrapped, no error: ' .. line .. ' (' .. tostring(err) .. ')')
    check(order == 'PushStyleColor PushTextWrapPos TextUnformatted PopTextWrapPos PopStyleColor', 'wrapped, the calls in order: ' .. line .. ' -> ' .. order)
    check(drawn(calls, 'TextUnformatted') == line, 'wrapped, drawn as typed: ' .. line)
    check(count(calls, 'Text') == 0 and count(calls, 'TextWrapped') == 0, 'wrapped, never through a format: ' .. line)
end
do
    local ok, _, calls = draw(nil, nil, '100% sure', true)
    local wrapAt
    for _, call in ipairs(calls) do if call[1] == 'PushTextWrapPos' then wrapAt = call[2] end end
    check(ok and wrapAt == 0, 'wraps at the window edge (0), as TextWrapped does')
end

-- 2. a name or a heading (not wrapped): unformatted too, no wrap position touched
for _, line in ipairs({ '<Bob>', '<website: Bob_1>', '50% <odd>' }) do
    local ok, _, calls, order = draw(nil, nil, line, nil)
    check(ok and order == 'PushStyleColor TextUnformatted PopStyleColor', 'plain, the calls in order: ' .. line .. ' -> ' .. order)
    check(drawn(calls, 'TextUnformatted') == line, 'plain, drawn as typed: ' .. line)
end

-- 3. a binding without TextUnformatted: every '%' doubled, so the format prints it and reads nothing
for _, line in ipairs(LINES) do
    local ok, err, calls = draw({ 'TextUnformatted' }, nil, line, true)
    check(ok, 'no TextUnformatted, wrapped, no error: ' .. line .. ' (' .. tostring(err) .. ')')
    check(drawn(calls, 'TextWrapped') == line:gsub('%%', '%%%%'), 'no TextUnformatted, wrapped: every % doubled: ' .. line)
    check(count(calls, 'TextWrapped') == 1 and count(calls, 'Text') == 0, 'no TextUnformatted, wrapped: one TextWrapped: ' .. line)
    ok, err, calls = draw({ 'TextUnformatted' }, nil, line, false)
    check(ok and drawn(calls, 'Text') == line:gsub('%%', '%%%%'), 'no TextUnformatted, plain: every % doubled: ' .. line)
end

-- 4. TextUnformatted but no wrap position: a wrapped line keeps wrapping (TextWrapped, doubled); a plain one is unformatted
do
    local ok, _, calls = draw({ 'PushTextWrapPos', 'PopTextWrapPos' }, nil, '100% sure %s', true)
    check(ok and drawn(calls, 'TextWrapped') == '100%% sure %%s' and count(calls, 'TextUnformatted') == 0, 'no wrap position: wrapped through TextWrapped, doubled')
    ok, _, calls = draw({ 'PushTextWrapPos', 'PopTextWrapPos' }, nil, '100% sure %s', false)
    check(ok and drawn(calls, 'TextUnformatted') == '100% sure %s', 'no wrap position: a plain line is unformatted')
    ok, _, calls = draw({ 'PushTextWrapPos' }, nil, '100% sure', true)
    check(ok and balanced(calls) and drawn(calls, 'TextWrapped') == '100%% sure', 'only half of the wrap pair: not used')
end

-- 5. the oldest binding (Text only)
do
    local ok, _, calls = draw({ 'TextUnformatted', 'TextWrapped' }, nil, '%s 100%', true)
    check(ok and drawn(calls, 'Text') == '%%s 100%%', 'Text only: doubled')
end

-- 6. nothing to draw, or not a string
do
    local ok, _, calls = draw(nil, nil, nil, true)
    check(ok and drawn(calls, 'TextUnformatted') == '', 'nil is an empty line')
    ok, _, calls = draw(nil, nil, 50, false)
    check(ok and drawn(calls, 'TextUnformatted') == '50', 'a number is its text')
    ok, _, calls = draw({ 'TextUnformatted' }, nil, nil, true)
    check(ok and drawn(calls, 'TextWrapped') == '', 'nil without TextUnformatted')
end

-- 7. a draw that fails leaves nothing pushed (the next window would inherit the colour or the wrap position)
for _, broken in ipairs({ 'TextUnformatted' }) do
    for _, wrap in ipairs({ true, false }) do
        local ok, _, calls = draw(nil, broken, '100% sure', wrap)
        check(ok, broken .. ' failing does not stop the frame (wrap ' .. tostring(wrap) .. ')')
        check(balanced(calls), broken .. ' failing: colour and wrap position popped (wrap ' .. tostring(wrap) .. ')')
    end
end
do
    local ok, _, calls = draw({ 'TextUnformatted' }, nil, '100% sure', true)
    check(ok and balanced(calls), 'the doubled path pops its colour')
end

-- 8. every case above pushes and pops in step
for _, without in ipairs({ {}, { 'TextUnformatted' }, { 'PushTextWrapPos', 'PopTextWrapPos' }, { 'TextUnformatted', 'TextWrapped' } }) do
    for _, wrap in ipairs({ true, false }) do
        local ok, _, calls = draw(without, nil, 'a % b', wrap)
        check(ok and balanced(calls), 'balanced without ' .. table.concat(without, ',') .. ' wrap ' .. tostring(wrap))
        check(count(calls, 'PopStyleColor') == 1, 'one colour popped without ' .. table.concat(without, ',') .. ' wrap ' .. tostring(wrap))
    end
end

-- 9. plain(): one value, every '%' doubled
do
    imgui = standIn()
    local _, plain = assert(loadstring(chunk))()
    check(type(plain) == 'function', 'plain() is there')
    if type(plain) == 'function' then
        check(select('#', plain('50%')) == 1 and plain('50%') == '50%%', 'plain: one value, doubled')
        check(plain('%%') == '%%%%' and plain('none') == 'none' and plain(nil) == '', 'plain: each one, none, nil')
    end
end

-- 10. the whole add-on: its only Text and TextWrapped are the ones inside colored(), behind plain()
do
    local direct = 0
    for _ in src:gmatch('imgui%.Text%(') do direct = direct + 1 end
    for _ in src:gmatch('imgui%.TextWrapped%(') do direct = direct + 1 end
    for _ in src:gmatch('imgui%.SetTooltip%(') do direct = direct + 1 end
    for _ in src:gmatch('imgui%.TextColored%(') do direct = direct + 1 end
    for _ in src:gmatch('imgui%.BulletText%(') do direct = direct + 1 end
    check(direct == 0, 'no text handed straight to a formatting call: ' .. direct .. ' found')
    check(src:find("pcall(wrap and imgui.TextWrapped or imgui.Text, plain(text))", 1, true) ~= nil, 'the formatting calls take plain(text) only')
    local major, minor = src:match("addon%.version%s*=%s*'(%d+)%.(%d+)'")
    check(major and (tonumber(major) > 3 or (major == '3' and tonumber(minor) >= 2)), 'version 3.2 or later')
end

print(('%d passed, %d failed'):format(pass, fail))
os.exit(fail == 0 and 0 or 1)
