--[[
gr_ticket.lua: "Report a problem". Builds a GitHub new-issue page with a prefilled template and opens it in the player's browser when the player presses
the button. Nothing is sent by this add-on: GitHub shows the page, the player reads it, edits it and presses Submit there (or closes the tab).

What goes into the template: the add-on version and build, your main job and level, the zone. What never goes in: your character name, account name,
log-in details, any file path, party names, chat. The text is shown in the window before anything opens, and Copy puts it on the clipboard instead.

  /gambit ticket          open the Report a problem window
  Options > About > Report a problem

  T = require('gr_ticket')
  T.url(info)              -> the https://github.com/.../issues/new?... address for an info table
  T.body(info)             -> the markdown text of the prefilled issue
  T.gather(env)            -> info {version, build, job, level, zone, zone_id} read from the client (every read is pcall'd)
  T.show() / T.hide()      open or close the window
  T.draw(imgui, env)       every frame (a no-op while closed); the caller catches errors
]]

local T = { VERSION = 1 }

T.REPO = 'SirTanta/gambits-revamped-releases'
T.NEW_ISSUE = 'https://github.com/' .. T.REPO .. '/issues/new'
T.open = { false }

local JOBS = {
    [1] = 'WAR', [2] = 'MNK', [3] = 'WHM', [4] = 'BLM', [5] = 'RDM', [6] = 'THF', [7] = 'PLD', [8] = 'DRK', [9] = 'BST', [10] = 'BRD',
    [11] = 'RNG', [12] = 'SAM', [13] = 'NIN', [14] = 'DRG', [15] = 'SMN', [16] = 'BLU', [17] = 'COR', [18] = 'PUP', [19] = 'DNC', [20] = 'SCH',
    [21] = 'GEO', [22] = 'RUN',
}

-- percent-encode everything but the unreserved characters (RFC 3986); a newline is %0A
function T.encode(s)
    return (tostring(s):gsub('[^%w%-%._~]', function(c) return string.format('%%%02X', c:byte()) end))
end

local function clean(v, fallback)
    v = tostring(v == nil and '' or v)
    v = v:gsub('[%c]', ' '):gsub('^%s+', ''):gsub('%s+$', '')
    if v == '' then return fallback end
    return v:sub(1, 80)
end

function T.body(info)
    info = info or {}
    local zone = clean(info.zone, '?')
    if info.zone_id then zone = zone .. ' (' .. clean(info.zone_id, '?') .. ')' end
    local lines = {
        '**Gambits Revamped** ' .. clean(info.version, '?') .. ', build ' .. clean(info.build, '?'),
        '**Job and level:** ' .. clean(info.job, '?') .. ' ' .. clean(info.level, '?'),
        '**Zone:** ' .. zone,
        '**Which mate(s), which rule set (Starter / Standard / Full):** ',
        '',
        '### What happened',
        '',
        '',
        '### What you expected',
        '',
        '',
        '### How to repeat it',
        '1. ',
        '',
        '_Nothing was sent by the game. Read this over before you press Submit. Do not paste log-in details or account names._',
    }
    return table.concat(lines, '\n')
end

function T.title(info)
    return '[public test] '
end

function T.url(info)
    return T.NEW_ISSUE .. '?title=' .. T.encode(T.title(info)) .. '&body=' .. T.encode(T.body(info))
end

-- read the client; env.player / env.party / env.resources are optional overrides for a test, env.version / env.build come from the add-on
function T.gather(env)
    env = env or {}
    local info = { version = env.version, build = env.build }
    pcall(function()
        local core = rawget(_G, 'AshitaCore')
        local mm = env.memory or (core and core:GetMemoryManager())
        if not mm then return end
        local p = mm:GetPlayer()
        if p then
            info.job = JOBS[tonumber(p:GetMainJob()) or 0]
            info.level = tonumber(p:GetMainJobLevel())
        end
        local party = mm:GetParty()
        if party then
            local z = tonumber(party:GetMemberZone(0))
            if z then
                info.zone_id = z
                local res = env.resources or (core and core:GetResourceManager())
                local name = res and res:GetString('zones.names', z)
                if name and name ~= '' then info.zone = name end
            end
        end
    end)
    return info
end

-- open the page in the default browser: ShellExecuteA, only called from a button press. Returns true when the call was made.
function T.launch(url)
    local ok, ffi = pcall(require, 'ffi')
    if not ok or type(ffi) ~= 'table' or type(ffi.cdef) ~= 'function' or ffi.C == nil then return false end
    pcall(function()
        ffi.cdef([[ void* ShellExecuteA(void* hwnd, const char* op, const char* file, const char* params, const char* dir, int show); ]])
    end)
    -- a second cdef of the same name raises: that is fine, the declaration is already there
    local ran = pcall(function() ffi.C.ShellExecuteA(nil, 'open', url, nil, nil, 1) end)
    return ran
end

function T.show() T.open[1] = true end
function T.hide() T.open[1] = false end

local function note(env, text)
    if env and env.say then env.say(text) elseif print then print('[GambitsRevamped] ' .. text) end
end

function T.draw(imgui, env)
    if not T.open[1] or not imgui then return end
    env = env or {}
    local info = T.gather(env)
    local body = T.body(info)
    local flags = rawget(_G, 'ImGuiWindowFlags_AlwaysAutoResize') or 0
    if imgui.SetNextWindowSize then imgui.SetNextWindowSize({ 520, 0 }, rawget(_G, 'ImGuiCond_FirstUseEver') or 4) end
    local shown = imgui.Begin('Report a problem##GambitsRevampedTicket', T.open, flags)
    if shown then
        imgui.TextWrapped('This opens a pre-filled GitHub page in your browser. Nothing is sent from the game: you read it, write what happened, and press Submit on the GitHub page yourself.')
        imgui.Separator()
        imgui.TextWrapped('What goes in: add-on version, your job and level, the zone. Not your name, account, any file path or chat.')
        imgui.Spacing()
        imgui.TextWrapped(body)
        imgui.Spacing()
        if imgui.Button('Open GitHub##gr-ticket-open') then
            if T.launch(T.url(info)) then
                note(env, 'report a problem: the GitHub page is opening in your browser.')
            else
                if imgui.SetClipboardText then pcall(imgui.SetClipboardText, T.url(info)) end
                note(env, 'report a problem: could not open the browser; the link is on your clipboard, paste it into a browser. ' .. T.NEW_ISSUE)
            end
        end
        imgui.SameLine()
        if imgui.Button('Copy text##gr-ticket-copy') then
            if imgui.SetClipboardText and pcall(imgui.SetClipboardText, body) then
                note(env, 'report a problem: the text is on your clipboard. Paste it at ' .. T.NEW_ISSUE)
            end
        end
        imgui.SameLine()
        if imgui.Button('Close##gr-ticket-close') then T.open[1] = false end
    end
    imgui.End()
end

return T
