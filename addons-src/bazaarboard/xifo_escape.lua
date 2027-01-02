--[[
xifo_escape - Escape closes the XI: Forever Offline windows: the Squads menu, Gambits, Trove, Port, Craftzilla, Ventures,
Chocobo Raising, Vana'diel Weather, Squad Trade and World monitor.
Copyright (C) 2026 wildthing. SPDX-License-Identifier: GPL-3.0-only

One file, kept as IDENTICAL copies in the folder of each of those add-ons (Port: Port/port/;
dev/escape-tests/test_escape.lua fails when they differ). Each add-on loads its own copy.

The rules (owner 2026-12-28, asked for by DanosaurusRexx on Discord):
  - only the window that has the focus is closed, the one clicked last. After a click in the game world Escape is the
    game's again, and so it is while the game's chat line is open;
  - one press does one thing: an open list or pop-up is closed first, then what the add-on itself wants to end
    (E.step), then the window. Holding the key down closes nothing more;
  - while a text field is being typed in, ImGui has the key: it ends the typing. The next press closes the window;
  - a press that is used here does not reach the game.
The choice is one tick for all the windows: Squads menu > Options > Close windows with Escape, on until it is cleared.
It is the line escape_closes in the Squads menu's own settings file; the other add-ons only read it.

How a press arrives: the game reads the keyboard twice. The window message (event 'key') is what chat and ImGui see;
DirectInput (events 'key_data' and 'key_state') is what the game's menus and targeting see. A press used here has to be
stopped in both, whichever comes first.

Use:  E.register(prefix)                 the three key events
      E.frame()                          once at the start of every d3d_present
      E.window(imgui, id, open)          right after imgui.Begin(..., open, ...): may set open[1] = false
      E.popup(imgui)                     first thing inside an open BeginCombo / BeginPopup
      E.step = function(id) ... end      optional: true when the add-on ended something itself (then the window stays)
      E.enabled = function() ... end     optional: the choice, instead of reading the file
]]

local E = { VERSION = 1, VK = 0x1B, DIK = 1, READ_EVERY = 1 }

E.focused = nil  -- the id of this add-on's window that had the focus in the last frame drawn
E.typing  = false -- a control in it is in use (a text field, a slider being dragged)
E.inPopup = false -- a list or pop-up of this add-on was open in the last frame drawn
E.closing = nil  -- the window to close when it is drawn next
E.closePopup = false
E.held    = false -- the press that is down now was used here: keep it from the game until it is let go
E.letGo   = nil  -- frames until a released key counts as released (the game may read it later than the message)

local cached, cachedAt = true, nil

-- the player's choice, read from the Squads menu's settings (no file or no such line: on)
function E.read_choice(path)
    local f = path and io.open(path, 'r')
    if not f then
        return true
    end

    local on = true
    for line in f:lines() do
        local v = line:match('^%s*escape_closes%s*=%s*(%a+)')
        if v then
            on = v ~= 'false'
        end
    end

    f:close()
    return on
end

function E.on()
    if type(E.enabled) == 'function' then
        return E.enabled() ~= false
    end

    local t = os.time()
    if cachedAt == nil or t - cachedAt >= E.READ_EVERY or t < cachedAt then
        cachedAt = t
        local ok, base = pcall(function() return AshitaCore:GetInstallPath() end)
        if ok and type(base) == 'string' and base ~= '' then
            if not base:match('[/\\]$') then
                base = base .. '/'
            end

            cached = E.read_choice(base .. 'config/addons/servermenu/settings.cfg')
        end
    end

    return cached
end

-- the game's own chat line is open: Escape belongs to it
function E.chat_open()
    local ok, open = pcall(function() return AshitaCore:GetChatManager():IsInputOpen() end)
    return ok and (open == true or (type(open) == 'number' and open ~= 0))
end

-- would a press now be used by this add-on?
function E.wants()
    return (E.focused ~= nil or E.inPopup) and E.on() and not E.chat_open()
end

-- ---------------------------------------------------------------- drawing
function E.frame()
    -- (a window that was to be closed but was not drawn is gone already)
    E.focused, E.typing, E.inPopup = nil, false, false
    if E.letGo ~= nil then
        E.letGo = E.letGo - 1
        if E.letGo <= 0 then
            E.held, E.letGo = false, nil
        end
    end
end

local function busy(imgui)
    return imgui.IsAnyItemActive ~= nil and imgui.IsAnyItemActive() == true
end

function E.window(imgui, id, open)
    if imgui.IsWindowFocused ~= nil and imgui.IsWindowFocused(rawget(_G, 'ImGuiFocusedFlags_RootAndChildWindows') or 3) == true then
        E.focused = id
        E.typing = busy(imgui)
    end

    if E.closing == id then
        E.closing = nil
        open[1] = false
    end
end

function E.popup(imgui)
    E.inPopup = true
    E.typing = busy(imgui)
    if E.closePopup then
        E.closePopup = false
        if imgui.CloseCurrentPopup ~= nil then
            imgui.CloseCurrentPopup()
        end
    end
end

-- ---------------------------------------------------------------- the key
-- One new press. Returns true when it was used here (nothing else may see it).
function E.press()
    E.held, E.letGo = false, nil
    E.closing, E.closePopup = nil, false
    if not E.wants() then
        return false
    end

    E.held = true
    if E.typing then
        return false -- (ImGui needs the message; the game does not get its own reading of the key)
    end

    if E.inPopup then
        E.closePopup = true
        return true
    end

    if type(E.step) == 'function' and E.step(E.focused) == true then
        return true
    end

    E.closing = E.focused
    return true
end

-- event 'key': bit 31 of lparam = the key goes up, bit 30 = it was down already (held)
function E.on_key(e)
    if tonumber(e.wparam) ~= E.VK then
        return
    end

    local l = tonumber(e.lparam) or 0
    if math.floor(l / 0x80000000) % 2 == 1 then
        if E.held then
            E.letGo = 3
        end

        return
    end

    if math.floor(l / 0x40000000) % 2 == 1 then
        if E.held and not E.typing then
            e.blocked = true
        end

        return
    end

    if e.blocked then
        return -- (another add-on used it)
    end

    if E.press() then
        e.blocked = true
    end
end

-- event 'key_data': one DirectInput key change
function E.on_key_data(e)
    if tonumber(e.key) == E.DIK and e.down and (E.held or E.wants()) then
        e.blocked = true
    end
end

-- event 'key_state': the 256 bytes of keys that are down now
function E.on_key_state(e)
    if e.data_raw == nil or not (E.held or E.focused ~= nil or E.inPopup) then
        return
    end

    local ok, ffi = pcall(require, 'ffi')
    if not ok then
        return
    end

    local keys = ffi.cast('uint8_t*', e.data_raw)
    if keys[E.DIK] ~= 0 and (E.held or E.wants()) then
        keys[E.DIK] = 0
    end
end

function E.register(prefix)
    for name, fn in pairs({ key = E.on_key, key_data = E.on_key_data, key_state = E.on_key_state }) do
        ashita.events.register(name, prefix .. '_escape_' .. name, function(e)
            pcall(fn, e) -- (a fault here must never take the keyboard from the game)
        end)
    end
end

return E
