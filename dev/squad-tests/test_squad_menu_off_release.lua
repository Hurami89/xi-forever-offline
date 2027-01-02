-- Off = release (servermenu 1.82b, the plans menu's core, K1): without the server's plans1 word this kit's Squads menu is
-- the release's. The release's servermenu.lua and this kit's are drawn side by side in the stand-in Ashita / ImGui of
-- test_squad_menu_ui.lua, fed the same lines, frame by frame: the Squad, Bots, Dualbox and Auto tabs (a card's Settings
-- open too) must draw the same labels, texts and places, offer the same lists, and every button and every list pick must
-- send the same commands. Run twice: a server without alliance words, and one with alliance1-7 but no plans1 (the
-- alliance branch's old menu for those words is gone). SIMULATION; nothing is written outside a temporary folder.
--   luajit test_squad_menu_off_release.lua [<release kit's addons-src/servermenu folder> [<panel lines file>]]
-- Without a folder the release v0.4.29's files are read from this kit's git (git show). The panel lines file (as
-- compat_server_lines.lua writes it) replaces the stand-in's own answer; plans1 and friends1 are taken out of it.
local HERE = (arg and arg[0] and arg[0]:match('^(.*)[/\\][^/\\]*$')) or '.'
local RELEASE, PANEL = arg and arg[1], arg and arg[2]
local KIT = HERE .. '/../../addons-src/servermenu'
local win = package.config:sub(1, 1) == '\\'
local function mkdir(p) if win then os.execute('mkdir "' .. p:gsub('/', '\\') .. '" 2>nul') else os.execute('mkdir -p "' .. p .. '"') end end
local temp = nil
if RELEASE == nil or RELEASE == '-' then
    temp = os.tmpname(); os.remove(temp); mkdir(temp)
    local tag = 'v0.4.29'
    local list = io.popen(string.format('git -C "%s" ls-tree --name-only %s addons-src/servermenu/', HERE .. '/../..', tag))
    for path in list:lines() do
        if path:match('%.lua$') then
            local f = io.popen(string.format('git -C "%s" show %s:%s', HERE .. '/../..', tag, path), 'r')
            local text = f:read('*a'); f:close()
            local out = assert(io.open(temp .. '/' .. path:match('[^/]+$'), 'wb')); out:write(text); out:close()
        end
    end
    list:close()
    RELEASE = temp
end
rawset(_G, 'SQUAD_MENU_UI_LIB', true)
local args = arg; arg = { [0] = HERE .. '/test_squad_menu_ui.lua' }
local LIB = assert(loadfile(HERE .. '/test_squad_menu_ui.lua'))()
arg = args
local passed, failed = 0, 0
local function check(c, label) if c then passed = passed + 1 else failed = failed + 1 io.write('FAIL: ', label, '\n') end end
local function section(n) io.write('\n== ', n, '\n') end

local panelFile = nil
if PANEL and PANEL ~= '-' then
    panelFile = {}
    local f = assert(io.open(PANEL, 'rb'))
    for l in f:read('*a'):gsub('\r\n', '\n'):gmatch('[^\n]+') do
        if l:find('^squadpanel:cap%d?|') then l = l:gsub(',?plans1', ''):gsub(',?friends1', ''):gsub('|,', '|') end
        panelFile[#panelFile + 1] = l
    end
    f:close()
end

-- one world: the menu of one folder, the same lines
local function world(dir, ally)
    for _, m in ipairs({ 'xifo_ui', 'panel_feed', 'gear_draft', 'gear_when', 'squadkeep', 'squadally', 'squadplan' }) do package.loaded[m] = nil end
    local W = LIB.world({ file = dir .. '/servermenu.lua', cfg = 'button_wide=true\ntheme=squad\n' })
    W.command('/menu squad'); W.frame()
    if panelFile then
        for _, l in ipairs(panelFile) do
            if l == 'squadpanel:end' and ally then W.line('squadpanel:cap4|alliance1,alliance2,alliance3,alliance4,alliance5,alliance6,alliance7') end
            W.line(l)
        end
    else
        LIB.feed(W, { cap = 'reapply1,campmove,withyou,behindtank,matepos,stock1,wsrules,pullfrom', extra = {
            'squadpanel:cap3|perjob,panelpage,presets1,gearsave1,gearsets1',
            ally and 'squadpanel:cap4|alliance1,alliance2,alliance3,alliance4,alliance5,alliance6,alliance7' or 'squadpanel:engage|0' } })
    end
    W.line('squadpanel:botopt|Kelric|0|0'); W.line('squadpanel:botp|Kelric|WHM|30|BLM|15|0|')
    W.line('squadpanel:bots|WHM|3|Healer'); W.line('squadpanel:botend|1')
    if ally then
        -- (what an alliance server says to the old menu's asks; the release reads none of it)
        W.line('squadpanel:alsum|1|tiamat|0|pt1|pt2|pt3|7|c')
    end
    W.frame()
    return W
end

-- what a frame drew: labels, texts and where each started
local function snapshot(W)
    local s = {}
    -- (a call timer, "recall in 1:29", counts in the computer's own seconds: the two runs are a moment apart)
    local function clock(t) return (tostring(t):gsub('%d+:%d%d', 'm:ss')) end
    for _, a in ipairs(W.at) do s[#s + 1] = string.format('%s@%d', clock(a.label), math.floor((a.x or 0) + 0.5)) end
    for _, t in ipairs(W.texts) do s[#s + 1] = 'text:' .. clock(t.text) end
    local combos = {}
    for id, preview in pairs(W.combos) do combos[#combos + 1] = id .. '=' .. tostring(preview) end
    table.sort(combos)
    for _, c in ipairs(combos) do s[#s + 1] = 'combo:' .. c end
    return s
end
local function same(a, b, label)
    local n = math.max(#a, #b)
    for i = 1, n do
        if a[i] ~= b[i] then
            check(false, string.format('%s: item %d differs: release %s / kit %s', label, i, tostring(a[i]), tostring(b[i])))
            return false
        end
    end
    check(true, label)
    return true
end
local function frames(W, n) for _ = 1, n or 3 do W.frame(2.5) end end
local function sentFrom(W, from) local out = {} for i = from, #W.sent do out[#out + 1] = W.sent[i] end return out end

local TABS = { 'squad', 'bots', 'dualbox', 'auto' }
local function run(ally)
    local tag = ally and 'alliance1-7, no plans1' or 'no alliance words'
    section('the tabs drawn, ' .. tag)
    -- (one world at a time: the stand-in Ashita is global, a second world would take the first one's clock and chat)
    local function record(dir)
        local W = world(dir, ally)
        local out = { snaps = {}, tips = {}, views = {} }
        for _, tab in ipairs(TABS) do
            W.command('/menu ' .. tab); frames(W, 2)
            out.snaps[tab] = snapshot(W)
            W.hover = true; W.frame(); W.hover = false
            local tips = {}
            for _, t in ipairs(W.tips) do tips[#tips + 1] = t end
            out.tips[tab] = tips
            local v = { buttons = {}, combos = {} }
            for _, b in ipairs(W.buttons) do v.buttons[#v.buttons + 1] = b end
            for id in pairs(W.combos) do v.combos[#v.combos + 1] = id end
            table.sort(v.combos)
            out.views[tab] = v
        end
        -- a card's Settings open (Range, Attack, Position, Rest ...)
        W.command('/menu squad'); W.frame(); W.clicks['##more1'] = true; W.frame(); W.frame()
        out.snaps.settings = snapshot(W)
        local v = { buttons = {}, combos = {} }
        for id in pairs(W.combos) do v.combos[#v.combos + 1] = id end
        table.sort(v.combos)
        out.views.settings = v
        -- the Advanced panel open (Follow, Rest at camp, Pull levels, Call order)
        W.clicks['##advanced'] = true; W.frame(); W.frame()
        out.snaps.advanced = snapshot(W)
        v = { buttons = {}, combos = {} }
        for _, b in ipairs(W.buttons) do v.buttons[#v.buttons + 1] = b end
        for id in pairs(W.combos) do v.combos[#v.combos + 1] = id end
        table.sort(v.combos)
        out.views.advanced = v
        out.sent = sentFrom(W, 1)
        W.close()
        return out
    end
    local R = record(RELEASE)
    local K = record(KIT)
    for _, tab in ipairs(TABS) do
        same(R.snaps[tab], K.snaps[tab], tab .. ' tab')
        same(R.tips[tab], K.tips[tab], tab .. ' tab: the tooltips')
    end
    same(R.snaps.settings, K.snaps.settings, 'Squad tab, a card\'s Settings open')
    same(R.snaps.advanced, K.snaps.advanced, 'Squad tab, Advanced open')
    same(R.sent, K.sent, 'what both sent by themselves meanwhile')
    local views = R.views

    section('every button and every list, ' .. tag)
    local clicks, picks, badClicks, badPicks = 0, 0, {}, {}
    for _, tab in ipairs({ 'squad', 'bots', 'dualbox', 'auto', 'advanced' }) do
        for _, label in ipairs(views[tab].buttons) do
            local outs = {}
            for i, dir in ipairs({ RELEASE, KIT }) do
                local W = world(dir, ally)
                W.command('/menu ' .. (tab == 'advanced' and 'squad' or tab)); W.frame()
                if tab == 'advanced' then W.clicks['##more1'] = true; W.frame(); W.clicks['##advanced'] = true; W.frame() end
                local from = #W.sent + 1
                W.clicks[label] = true; frames(W, 4)
                outs[i] = table.concat(sentFrom(W, from), ' / ')
                W.close()
            end
            clicks = clicks + 1
            if outs[1] ~= outs[2] then badClicks[#badClicks + 1] = string.format('%s %s: release "%s", kit "%s"', tab, label, outs[1], outs[2]) end
        end
    end
    for _, view in ipairs({ 'squad', 'bots', 'settings', 'advanced' }) do
        for _, id in ipairs(views[view].combos) do
            local offered, outs = {}, {}
            for i, dir in ipairs({ RELEASE, KIT }) do
                local W = world(dir, ally)
                W.command('/menu ' .. ((view == 'settings' or view == 'advanced') and 'squad' or view)); W.frame()
                if view == 'settings' or view == 'advanced' then W.clicks['##more1'] = true; W.frame() end
                if view == 'advanced' then W.clicks['##advanced'] = true; W.frame() end
                W.openCombo = id; W.frame()
                offered[i] = table.concat(W.offered, ' | ')
                local pickLabel = W.offered[2] or W.offered[1]
                local from = #W.sent + 1
                if pickLabel then W.pick = pickLabel; W.frame(); W.pick = nil; W.openCombo = nil; frames(W, 4) end
                outs[i] = table.concat(sentFrom(W, from), ' / ')
                W.close()
            end
            picks = picks + 1
            if offered[1] ~= offered[2] or outs[1] ~= outs[2] then
                badPicks[#badPicks + 1] = string.format('%s %s: release [%s] -> "%s", kit [%s] -> "%s"', view, id, offered[1], outs[1], offered[2], outs[2])
            end
        end
    end
    check(#badClicks == 0, string.format('%d buttons: each sends what the release sends%s', clicks, #badClicks > 0 and (': ' .. table.concat(badClicks, ' || ')) or ''))
    check(#badPicks == 0, string.format('%d lists: the same items, a pick sends the same%s', picks, #badPicks > 0 and (': ' .. table.concat(badPicks, ' || ')) or ''))
    check(clicks > 40 and picks > 8, string.format('enough was compared (%d buttons, %d lists)', clicks, picks))
end

run(false)
run(true)

if temp then if win then os.execute('rmdir /s /q "' .. temp:gsub('/', '\\') .. '" 2>nul') else os.execute('rm -rf "' .. temp .. '"') end end
local strict = STRICT_DONE()
io.write(string.format('\n%d passed, %d failed\n', passed, failed + strict))
os.exit((failed + strict) == 0 and 0 or 1)
