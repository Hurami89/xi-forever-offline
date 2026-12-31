--[[
    VanaSync in-game icon (0.4.0, JØ's In-Game Integration phase I)

    One small icon that shows what VanaSync plays, drawn with the game's own ImGui (as the kit's other add-ons draw).
    The VanaSync player is the only authority: what this icon shows comes from the player's own report (through the
    host, in each reply to a snapshot), and what it asks for goes back as a request the player checks like a click.
    Nothing here plays audio, keeps a second copy of the settings or reads game memory beyond what the bridge reads.

      left click          show or hide the player window (playback goes on either way)
      right click         quick controls: Game Sync / Playlist / Radio / Fishing / Venture / Mount, play or pause,
                          previous / next where they mean something, volume, open the player, hide this icon
      Shift + drag        move it (an ordinary click never moves it)
      Shift + wheel       make it smaller or bigger (50 % to 200 %)
      hover               a short text: mode, track, artist, album, what the game is doing, paused or not connected

    The icon's look: Game Sync = blue crystal, Radio = brass gramophone, Playlist = musical parchment, music chosen by
    hand (Fishing, Venture, Mount) = wooden music box, not started = a dormant crystal, an unknown mode = a music note.
    Paused keeps the mode's picture, dimmed, with a pause mark. No connection: a small amber warning, and nothing old is
    shown as if it were live. In Game Sync one small badge may show what the game is doing (battle, fishing, mount,
    ventures, Mog House) when the game itself says so.

    (0.6.0, J's Crystal Resonance, NOX Has Concerns and VSR handoffs) the icon wears the player's look (or the one chosen
    for it under In-game icon): skins\<look>\icons and skins\<look>\badges; a picture a look lacks falls back to the
    Music Box one. The hover text is a small card in the look's colours: VANASYNC · MODE in the mode's colour (Sync
    sapphire, Radio amber, Playlist amethyst, Manual emerald; paused grey, not connected crimson, with the last mode
    still named), then the track, the artist and a click hint. It appears after a short pause, fades in, stays on the
    screen, never takes a click and goes at once when the mouse leaves. Crayon NOX may add one of NOX's remarks after the
    facts (More settings > In-game icon). One icon, at most one badge, as before.

    (0.9.0, J-NULL and NØX's Signature UX proposal) a mini player, off unless chosen (More settings > In-game icon): a small
    arrow on the icon opens a panel beside it with the track, what plays, Previous / Play or Pause / Next, the volume and
    "Open the player". Everything in it is the player's own report; a press is a request for the mode it was drawn for,
    and "waiting for the player" stands there until the player's next report shows it. It is closed at every login,
    and closes by itself in a fight, a cutscene, between areas, while a chat line is typed and when the player stops
    answering; nothing ever opens it but a click on the arrow. Mouse only: it takes no keyboard and no controller input.

    Where it is and how big is kept per character (config\addons\vanasync\<Name>_<id>.txt); everything else is chosen
    in the player (More settings > In-game icon). /vanasync hud shows or hides it, /vanasync hud reset puts it back.
]]
local H = {}

local imgui
do
    local ok, mod = pcall(require, 'imgui')
    if ok then imgui = mod end
end
local ffi = require('ffi')
local d3d8
do
    local ok, mod = pcall(require, 'd3d8')
    if ok then d3d8 = mod end
end

local function has(name) return imgui ~= nil and type(imgui[name]) == 'function' end
local function G(name) return rawget(_G, name) end
local function xy(a, b)
    if type(a) == 'table' then return tonumber(a[1] or a.x) or 0, tonumber(a[2] or a.y) or 0 end
    return tonumber(a) or 0, tonumber(b) or 0
end

H.BASE = 40          -- logical size of the icon at 100 %
H.MIN, H.MAX = 0.5, 2.0
H.REPLY_FRESH = 1.5  -- seconds: a reply this old means the player host is gone
H.REPEAT = 6         -- a request rides on this many snapshots unless the host acknowledges it sooner

H.PENDING = 2.5      -- (0.9.0) seconds a press in the mini player waits for the player's report to show it

H.state = nil        -- the player's last report (hud), or nil
H.mini = { open = false, vol = { 0 }, editing = nil, wait = nil, note = nil }     -- (0.9.0) never saved: closed at login
H.replyAt = -100
H.req = nil          -- { seq, name, left }
H.seq = math.random(1, 9999)
H.cfg = { x = nil, y = nil, scale = 1, hidden = false, reset = 0 }
H.who = nil
H.toast = nil
H.lastTrack = nil
H.lastKey = nil        -- (0.7.0) the track and what plays, as last announced
H.noteDue = nil        -- (0.7.0) when the waiting Now Playing note may show (the music has settled)
H.zonedAt = nil        -- (0.7.0) a zone-in the note has not looked at yet
H.SETTLE = 1.2         -- (0.7.0) seconds without a change before a note shows: one note for zone + track together
H.drag = nil
H.menuOpen = false
H.vol = { 0 }
H.hoverAt = nil      -- (0.6.0) when the mouse came onto the icon (the card waits a moment)
H.cardSize = { 0, 0 }
H.lastMode = nil     -- (0.6.0) the last mode the player reported, named while not connected
H.viewCache = nil
H.say = function(text) print(('\30\81[VanaSync]\30\01 %s'):format(text)) end

-------------------------------------------------------------------------------- a small JSON reader
-- (replies are the host's own JSON: objects, strings, numbers, true/false/null; anything else gives nil)
local function decode(text)
    local pos = 1
    local function ws() pos = text:find('[^ \t\r\n]', pos) or #text + 1 end
    local value
    local function str()
        local out, i = {}, pos + 1
        while true do
            local c = text:sub(i, i)
            if c == '' then error('end') end
            if c == '"' then pos = i + 1; return table.concat(out) end
            if c == '\\' then
                local e = text:sub(i + 1, i + 1)
                if e == 'u' then
                    local code = tonumber(text:sub(i + 2, i + 5), 16) or 63
                    if code >= 0xD800 and code <= 0xDBFF and text:sub(i + 6, i + 7) == '\\u' then
                        local low = tonumber(text:sub(i + 8, i + 11), 16) or 0xDC00
                        code = 0x10000 + (code - 0xD800) * 0x400 + (low - 0xDC00)
                        i = i + 6
                    end
                    if code < 0x80 then out[#out + 1] = string.char(code)
                    elseif code < 0x800 then out[#out + 1] = string.char(0xC0 + math.floor(code / 64), 0x80 + code % 64)
                    elseif code < 0x10000 then
                        out[#out + 1] = string.char(0xE0 + math.floor(code / 4096), 0x80 + math.floor(code / 64) % 64, 0x80 + code % 64)
                    else
                        out[#out + 1] = string.char(0xF0 + math.floor(code / 262144), 0x80 + math.floor(code / 4096) % 64,
                            0x80 + math.floor(code / 64) % 64, 0x80 + code % 64)
                    end
                    i = i + 6
                else
                    out[#out + 1] = ({ n = '\n', t = '\t', r = '\r', b = '\b', f = '\f' })[e] or e
                    i = i + 2
                end
            else
                out[#out + 1] = c
                i = i + 1
            end
        end
    end
    function value()
        ws()
        local c = text:sub(pos, pos)
        if c == '{' then
            local t = {}
            pos = pos + 1
            ws()
            if text:sub(pos, pos) == '}' then pos = pos + 1; return t end
            while true do
                ws()
                if text:sub(pos, pos) ~= '"' then error('key') end
                local k = str()
                ws()
                if text:sub(pos, pos) ~= ':' then error(':') end
                pos = pos + 1
                t[k] = value()
                ws()
                local d = text:sub(pos, pos)
                pos = pos + 1
                if d == '}' then return t end
                if d ~= ',' then error(',') end
            end
        elseif c == '[' then
            local t = {}
            pos = pos + 1
            ws()
            if text:sub(pos, pos) == ']' then pos = pos + 1; return t end
            while true do
                t[#t + 1] = value()
                ws()
                local d = text:sub(pos, pos)
                pos = pos + 1
                if d == ']' then return t end
                if d ~= ',' then error(',') end
            end
        elseif c == '"' then
            return str()
        elseif text:sub(pos, pos + 3) == 'true' then pos = pos + 4; return true
        elseif text:sub(pos, pos + 4) == 'false' then pos = pos + 5; return false
        elseif text:sub(pos, pos + 3) == 'null' then pos = pos + 4; return nil
        end
        local num = text:match('^-?%d+%.?%d*[eE]?[-+]?%d*', pos)
        if not num or num == '' then error('value') end
        pos = pos + #num
        return tonumber(num)
    end
    local ok, result = pcall(value)
    if ok then return result end
    return nil
end
H.decode = decode

-------------------------------------------------------------------------------- talking to the host
-- a request for the player: sent with the next snapshots until the host says it has it
function H.request(name)
    H.seq = (H.seq % 999999) + 1
    H.req = { H.seq, name, H.REPEAT }
end

-- what a snapshot carries for the icon (a string to put before the closing brace)
function H.snapshotExtra()
    local r = H.req
    if not r then return '' end
    r[3] = r[3] - 1
    if r[3] < 0 then H.req = nil; return '' end
    return (',"req":[%d,"%s"]'):format(r[1], r[2])
end

-- every reply from the host: {"own":..., "ack":n, "hud":{...}}
function H.onReply(data, now)
    H.replyAt = now
    if not data:find('"hud"', 1, true) and not data:find('"ack"', 1, true) then return end
    local t = decode(data)
    if type(t) ~= 'table' then return end
    if H.req and t.ack == H.req[1] then H.req = nil end
    if type(t.hud) == 'table' then H.state = t.hud end
end

-------------------------------------------------------------------------------- where the icon is (per character)
local function configDir()
    local ok, base = pcall(function() return AshitaCore:GetInstallPath() end)
    if not ok or type(base) ~= 'string' or base == '' then return nil end
    if not base:match('[\\/]$') then base = base .. '\\' end
    return base .. 'config\\addons\\vanasync\\'
end

local function identity()
    local ok, who = pcall(function()
        local party = AshitaCore:GetMemoryManager():GetParty()
        local name = tostring(party:GetMemberName(0) or ''):gsub('%z', ''):match('^%s*(.-)%s*$') or ''
        local id = tonumber(party:GetMemberServerId(0)) or 0
        if name == '' or id <= 0 then return nil end
        return name:gsub('[^%w_]', '_') .. '_' .. string.format('%d', id)
    end)
    return ok and who or nil
end

local function settingsFile(who)
    local dir = configDir()
    if not dir then return nil end
    return dir .. (who or 'all') .. '.txt'
end

function H.load(who)
    H.cfg = { x = nil, y = nil, scale = 1, hidden = false, reset = 0 }
    local path = settingsFile(who)
    local f = path and io.open(path, 'r')
    if not f then
        local all = settingsFile(nil)
        f = all and io.open(all, 'r')       -- a character without its own place starts where the last one was
    end
    if not f then return end
    for line in f:lines() do
        local k, v = line:match('^%s*(%w+)%s*=%s*(.-)%s*$')
        if k == 'x' or k == 'y' then H.cfg[k] = tonumber(v)
        elseif k == 'scale' then H.cfg.scale = math.max(H.MIN, math.min(H.MAX, tonumber(v) or 1))
        elseif k == 'hidden' then H.cfg.hidden = v == 'yes'
        elseif k == 'reset' then H.cfg.reset = tonumber(v) or 0 end
    end
    f:close()
end

function H.save()
    local dir = configDir()
    if not dir then return end
    if ashita and ashita.fs and ashita.fs.create_directory then pcall(ashita.fs.create_directory, dir) end
    local text = ('scale = %.2f\nhidden = %s\nreset = %d\n'):format(H.cfg.scale, H.cfg.hidden and 'yes' or 'no', H.cfg.reset or 0)
    if H.cfg.x then text = text .. ('x = %d\ny = %d\n'):format(math.floor(H.cfg.x), math.floor(H.cfg.y or 0)) end
    for _, who in ipairs({ H.who, nil }) do
        local path = settingsFile(who)
        local f = path and io.open(path, 'w')
        if f then f:write(text); f:close() end
        if who == nil then break end
    end
end

-------------------------------------------------------------------------------- pictures
local TEX = {}
local function texture(name)
    local t = TEX[name]
    if t ~= nil then return t.ptr and t or nil end
    TEX[name] = {}
    if not d3d8 or not addon or not addon.path then return nil end
    local ok, made = pcall(function()
        local base = addon.path
        if not base:match('[\\/]$') then base = base .. '\\' end   -- (Ashita gives the folder without the last \)
        local f = io.open(base .. name, 'rb')
        if not f then return nil end
        local data = f:read('*a')
        f:close()
        local dev = (type(d3d8.get_device) == 'function' and d3d8.get_device()) or AshitaCore:GetDirect3DDevice()
        if not dev or not data or #data == 0 then return nil end
        local raw = ffi.new('IDirect3DTexture8*[1]')
        local result = ffi.C.D3DXCreateTextureFromFileInMemoryEx(ffi.cast('IDirect3DDevice8*', dev), data, #data,
            0xFFFFFFFF, 0xFFFFFFFF, 1, 0, ffi.C.D3DFMT_A8R8G8B8, ffi.C.D3DPOOL_MANAGED,
            ffi.C.D3DX_DEFAULT, ffi.C.D3DX_DEFAULT, 0, nil, nil, raw)
        if result ~= 0 or raw[0] == nil then return nil end
        local image = d3d8.gc_safe_release(ffi.cast('IDirect3DTexture8*', raw[0]))
        return { image = image, ptr = tonumber(ffi.cast('uint32_t', image)) }
    end)
    if ok and made then TEX[name] = made; return made end
    return nil
end
H.texture = texture

function H.release() TEX = {} end

-- (0.6.0) a picture in the icon's look, else the Music Box one (the original set)
function H.art(skin, path)
    if skin and skin ~= 'musicbox' and H.SKINS[skin] then
        local own = 'skins\\' .. skin .. '\\' .. path
        if texture(own) then return own end
    end
    return path
end

local function color(r, g, b, a)
    local function byte(v) return math.floor(math.max(0, math.min(1, v)) * 255 + 0.5) end
    if has('GetColorU32') then
        local ok, v = pcall(imgui.GetColorU32, { r, g, b, a })
        if ok and type(v) == 'number' then return v end
    end
    return byte(r) + byte(g) * 256 + byte(b) * 65536 + byte(a) * 16777216
end

-------------------------------------------------------------------------------- what to show
H.ICONS = { sync = 'icons\\sync.png', radio = 'icons\\radio.png', playlist = 'icons\\playlist.png', manual = 'icons\\manual.png' }
H.BADGES = { battle = 'badges\\battle.png', fishing = 'badges\\fishing.png', mount = 'badges\\mount.png',
             venture = 'badges\\venture.png', mog = 'badges\\mog.png', boss = 'badges\\boss.png' }   -- (0.8.0) boss: a skull
local CONTEXT_TEXT = { battle = 'In battle', fishing = 'Fishing', mount = 'Riding', venture = 'Ventures window open', mog = 'In a Mog House', boss = 'In a boss fight' }
local MODE_NAME = { sync = 'SYNC', radio = 'RADIO', playlist = 'PLAYLIST', manual = 'MANUAL' }
-- (0.6.0) the mode colours, the same as the player's (VSR has its street palette)
local function hex(h) return { tonumber(h:sub(1, 2), 16) / 255, tonumber(h:sub(3, 4), 16) / 255, tonumber(h:sub(5, 6), 16) / 255 } end
local COLOURS = { sync = hex('51C9FF'), radio = hex('EAB64F'), playlist = hex('B18AFF'), manual = hex('55DBA1'),
                  paused = hex('A0A8B5'), inactive = hex('A0A8B5'), disconnected = hex('EE6868') }
local VSR_COLOURS = { sync = hex('23D5ED'), radio = hex('C7F83E'), playlist = hex('C18AFF'), manual = hex('FF672B'),
                      paused = hex('A0A8B5'), inactive = hex('A0A8B5'), disconnected = hex('EE6868') }
-- (0.6.0) each look's card: background, border, text; light cards get a darker accent so it stays readable
H.CARDS = {
    musicbox = { bg = { 0.98, 0.95, 0.86, 0.97 }, border = hex('C79A4B'), text = hex('2C1C0E'), light = true, round = 6 },
    crystal  = { bg = { 0.043, 0.094, 0.161, 0.95 }, border = hex('C9D6E6'), text = hex('EAF6FF'), light = false, round = 8 },
    nox      = { bg = { 0.96, 0.94, 0.89, 0.98 }, border = hex('3A3A3A'), text = hex('222222'), light = true, round = 3 },
    vsr      = { bg = { 0.93, 0.92, 0.88, 0.98 }, border = nil, text = hex('191919'), light = true, round = 2 },
}
-- (0.6.0) NOX's remarks (Crayon NOX only, optional; always after the facts)
local JOKES = { sync = 'I know where we are.', radio = 'I have excellent taste.', playlist = 'I organized things.',
                manual = 'Fine. You choose.', battle = 'I have concerns.', fishing = 'Still waiting.',
                mount = 'This is transportation.', paused = 'Well?', disconnected = 'J? Hello?' }
H.SKINS = { musicbox = true, crystal = true, nox = true, vsr = true }

-- the picture, the overlays and the text for this moment; `connected`: replies are arriving
-- (0.8.0, Boss Chronicles) the hover card's line in a registered boss fight: "Shadow Lord · Part 2 · 63%". The add-on
-- sets H.boss (boss.lua); an HP that is not known is left out.
H.boss = nil
local function bossLine()
    local b = H.boss
    if not b then return nil end
    return b.name .. ((b.parts or 1) > 1 and (' · Part ' .. b.phase) or '')
        .. (b.hp and b.state == 'active' and (' · ' .. b.hp .. '%') or '')
end

function H.view(now)
    local s = H.state
    local connected = now - H.replyAt < H.REPLY_FRESH
    local live = connected and s ~= nil and s.page ~= false
    -- (0.6.0) the same answer until something changes: no new tables every frame
    local c = H.viewCache
    local fight = s and s.context == 'boss' and bossLine() or nil
    if c and c.state == s and c.live == live and c.fight == fight then return c.view end
    local v = H.build(s, live, connected)
    H.viewCache = { state = s, live = live, fight = fight, view = v }
    return v
end

function H.build(s, live, connected)
    local skin = (s and H.SKINS[s.skin] and s.skin) or H.skin or 'musicbox'
    H.skin = skin
    local palette = skin == 'vsr' and VSR_COLOURS or COLOURS
    local jokes = skin == 'nox' and s ~= nil and s.jokes == true
    if not live then
        -- not connected: the last mode stays named (and drawn, dimmed) with a crimson mark; nothing old is shown as live
        local last = H.lastMode
        local v = { icon = H.art(skin, last and ('icons\\' .. last .. '.png') or 'icons\\unknown.png'), dim = true, warn = true,
                    accent = palette.disconnected, head = 'VANASYNC · NOT CONNECTED' }
        v.lines = { connected and 'The player window is closed.' or 'The VanaSync player is not answering.' }
        if last then v.lines[#v.lines + 1] = 'Last mode: ' .. (MODE_NAME[last] or last):lower() end
        v.hint = connected and 'Click to open the player' or 'Start the world with VanaSync on'
        if jokes then v.joke = JOKES.disconnected end
        return v
    end
    local v = { lines = {} }
    if MODE_NAME[s.mode] then H.lastMode = s.mode end
    if not s.started then
        v.icon = H.art(skin, 'icons\\dormant.png')
        v.accent = palette.inactive
        v.head = 'VANASYNC · NOT STARTED'
        v.lines = { s.label ~= '' and ('Mode: ' .. s.label) or 'Music not started' }
        v.hint = 'Click to open the player'
        return v
    end
    v.icon = H.art(skin, H.ICONS[s.mode] or 'icons\\unknown.png')
    v.paused = s.paused == true
    v.dim = v.paused
    v.glow = s.set and s.set.glow and s.playing
    if s.mode == 'sync' and s.set and s.set.badge and H.BADGES[s.context] then v.badge = H.art(skin, H.BADGES[s.context]) end
    if v.paused then v.pauseMark = H.art(skin, 'badges\\pause.png') end
    v.accent = v.paused and palette.paused or palette[s.mode] or palette.sync
    v.head = 'VANASYNC · ' .. (MODE_NAME[s.mode] or (s.label ~= '' and s.label:upper()) or 'MUSIC') .. (v.paused and ' · PAUSED' or '')
    if s.label ~= '' and s.mode == 'manual' then v.head = v.head .. ' (' .. s.label .. ')' end
    if s.title ~= '' then v.title = s.title end
    if s.artist ~= '' and (not s.set or s.set.artist) then v.lines[#v.lines + 1] = s.artist end
    if s.mode == 'sync' and CONTEXT_TEXT[s.context] then
        v.lines[#v.lines + 1] = s.context == 'boss' and bossLine() or CONTEXT_TEXT[s.context]
    elseif s.source ~= '' then v.lines[#v.lines + 1] = s.source end
    if s.profile and s.profile ~= '' and s.mode == 'sync' then v.lines[#v.lines + 1] = s.profile .. ' profile' end
    if not v.paused and not s.playing then v.lines[#v.lines + 1] = 'The game\'s own music is playing' end
    v.hint = skin == 'vsr' and 'Click to tune in.' or 'Click to open player'
    if jokes then
        v.joke = (v.paused and JOKES.paused) or (s.mode == 'sync' and JOKES[s.context]) or JOKES[s.mode]
    end
    return v
end

-- (0.7.0, J's Single Playback & Notifications handoff) what really plays, for the note: the player's own word
-- ("play") when it sends one, else worked out the 0.6.0 way
local PLAY_FROM_CONTEXT = { battle = 'Battle', fishing = 'Fishing', mount = 'Mount', venture = 'Venture' }
function H.playName(s)
    if s.play and s.play ~= '' then return s.play end
    if s.mode == 'sync' then return PLAY_FROM_CONTEXT[s.context] or 'Zone' end
    if s.mode == 'playlist' then return 'Playlist' end
    if s.mode == 'radio' then return 'Radio' end
    return s.label or ''
end

-- (0.7.0) the vanasync add-on calls this on every zone-in: a note follows once the music has settled
function H.zoneIn(now)
    H.zonedAt = now
end

-- a Now Playing note when the track or what plays really changed, or after a zone-in; never a queue of old ones.
-- (0.7.0) A change starts a short wait (SETTLE); another change in the meantime starts it again, so zoning into a
-- new track gives one note with the settled state. Nothing while paused, stopped or loading.
function H.noteTrack(now, inWorld)
    local s = H.state
    if not s or s.page == false or now - H.replyAt >= H.REPLY_FRESH then return end
    local key = tostring(s.track) .. '|' .. H.playName(s)
    if H.lastKey == nil then            -- the first report after loading: nothing to announce
        H.lastKey, H.lastTrack, H.zonedAt = key, s.track, nil
        return
    end
    if key ~= H.lastKey then
        H.lastKey, H.lastTrack = key, s.track
        H.noteDue = now + H.SETTLE
    end
    if H.zonedAt then
        H.zonedAt = nil
        H.noteDue = now + H.SETTLE
    end
    if not H.noteDue then return end
    if inWorld == false then H.noteDue = now + H.SETTLE; return end   -- still zoning: wait until in the new area
    if now < H.noteDue then return end
    H.noteDue = nil
    if not s.playing or s.paused or s.title == '' or not (s.set and s.set.toast) then return end
    if s.set.quietInCombat and s.combat then return end
    local text = s.title
    -- (0.19.1, NØX's decision 1) "Artist – Title | Album"; "Show the artist" off leaves the title alone
    if s.artist ~= '' and s.set.artist then
        text = s.artist .. ' – ' .. text;
        if s.album ~= nil and s.album ~= '' then text = text .. ' | ' .. s.album end
    end
    H.toast = { text = text, mode = H.playName(s), untilAt = now + (tonumber(s.set.toastSeconds) or 4) }
end

-------------------------------------------------------------------------------- drawing
local function flagsOf(names)
    local f = 0
    for _, n in ipairs(names) do f = f + (G(n) or 0) end
    return f
end

local function tooltip(lines)
    if not (has('BeginTooltip') and has('EndTooltip') and has('TextUnformatted')) then return end
    if imgui.BeginTooltip() ~= false then
        for _, line in ipairs(lines) do pcall(imgui.TextUnformatted, line) end   -- never formatted: a '%' is just a '%'
        imgui.EndTooltip()
    end
end

local function displaySize()
    local ok, w, h = pcall(function()
        local io = imgui.GetIO()
        return xy(io.DisplaySize)
    end)
    if ok and w and w > 0 then return w, h end
    return 1920, 1080
end

local function clampPlace(x, y, size)
    local w, h = displaySize()
    return math.max(0, math.min(w - size, x)), math.max(0, math.min(h - size, y))
end

-- (0.6.0) the hover card in the look's colours: a small window that takes no input and no focus, placed beside the
-- icon and kept on the screen. Without the styling calls (an older ImGui) the plain tooltip above is used.
local CARD_HAS = { 'PushStyleColor', 'PopStyleColor', 'PushStyleVar', 'PopStyleVar', 'SetNextWindowPos', 'Begin', 'End',
                   'TextUnformatted', 'GetWindowSize' }
local function canCard()
    for _, name in ipairs(CARD_HAS) do if not has(name) then return false end end
    return G('ImGuiCol_WindowBg') ~= nil and G('ImGuiCol_Text') ~= nil and G('ImGuiCol_Border') ~= nil
end

local function card(view, x, y, size, alpha, extra)
    local skin = H.skin or 'musicbox'
    local style = H.CARDS[skin] or H.CARDS.musicbox
    local accent = view.accent or COLOURS.sync
    local shade = style.light and 0.58 or 1        -- a lighter card needs a darker accent to stay readable
    local a = { accent[1] * shade, accent[2] * shade, accent[3] * shade, alpha }
    local border = style.border or accent
    if not canCard() then
        local lines = { view.head or 'VanaSync' }
        if view.title then lines[#lines + 1] = view.title end
        for _, l in ipairs(view.lines) do lines[#lines + 1] = l end
        if view.joke then lines[#lines + 1] = view.joke end
        lines[#lines + 1] = view.hint or ''
        for _, l in ipairs(extra) do lines[#lines + 1] = l end
        return tooltip(lines)
    end
    local w, h = displaySize()
    local cw, ch = H.cardSize[1], H.cardSize[2]
    local left = x + size + 10
    if cw > 0 and left + cw > w - 4 then left = x - cw - 10 end      -- no room on the right: the left side
    local top = math.max(4, math.min(h - math.max(ch, 40) - 4, y))
    imgui.SetNextWindowPos({ math.max(4, left), top }, G('ImGuiCond_Always') or 1)
    local colours, vars = 0, 0
    local function col(name, c) if G(name) and pcall(imgui.PushStyleColor, G(name), c) then colours = colours + 1 end end
    local function var(name, v) if G(name) and pcall(imgui.PushStyleVar, G(name), v) then vars = vars + 1 end end
    col('ImGuiCol_WindowBg', { style.bg[1], style.bg[2], style.bg[3], style.bg[4] * alpha })
    col('ImGuiCol_Border', { border[1], border[2], border[3], alpha })
    col('ImGuiCol_Text', { style.text[1], style.text[2], style.text[3], alpha })
    var('ImGuiStyleVar_WindowRounding', style.round)
    var('ImGuiStyleVar_WindowBorderSize', skin == 'vsr' and 3 or 1.5)
    var('ImGuiStyleVar_WindowPadding', { 10, 8 })
    local flags = flagsOf({ 'ImGuiWindowFlags_NoTitleBar', 'ImGuiWindowFlags_NoResize', 'ImGuiWindowFlags_NoScrollbar',
        'ImGuiWindowFlags_NoCollapse', 'ImGuiWindowFlags_AlwaysAutoResize', 'ImGuiWindowFlags_NoSavedSettings',
        'ImGuiWindowFlags_NoFocusOnAppearing', 'ImGuiWindowFlags_NoInputs', 'ImGuiWindowFlags_NoNav',
        'ImGuiWindowFlags_NoMove' })
    if imgui.Begin('##vanasync_card', { true }, flags) then
        local wrap = has('PushTextWrapPos') and pcall(imgui.PushTextWrapPos, 260)
        if pcall(imgui.PushStyleColor, G('ImGuiCol_Text'), a) then
            pcall(imgui.TextUnformatted, view.head or 'VANASYNC')
            imgui.PopStyleColor(1)
        end
        if view.title then pcall(imgui.TextUnformatted, view.title) end
        for _, l in ipairs(view.lines) do pcall(imgui.TextUnformatted, l) end
        if view.joke then pcall(imgui.TextUnformatted, '"' .. view.joke .. '"') end
        if view.hint then
            if pcall(imgui.PushStyleColor, G('ImGuiCol_Text'), { style.text[1], style.text[2], style.text[3], 0.65 * alpha }) then
                pcall(imgui.TextUnformatted, view.hint)
                for _, l in ipairs(extra) do pcall(imgui.TextUnformatted, l) end
                imgui.PopStyleColor(1)
            end
        end
        if wrap and has('PopTextWrapPos') then pcall(imgui.PopTextWrapPos) end
        local cwNow, chNow = xy(imgui.GetWindowSize())
        H.cardSize[1], H.cardSize[2] = cwNow, chNow
    end
    imgui.End()
    if vars > 0 then pcall(imgui.PopStyleVar, vars) end
    if colours > 0 then pcall(imgui.PopStyleColor, colours) end
end

-------------------------------------------------------------------------------- the mini player (0.9.0)
-- `why` it may not be open now: nil when it may. An older player sends no "caps": then there is no arrow at all.
function H.miniBlocked(now, status, inWorld)
    local s = H.state
    if not inWorld then return 'world' end
    if status == 4 then return 'cutscene' end
    if now - H.replyAt >= H.REPLY_FRESH or not s or s.page == false then return 'player' end
    if type(s.caps) ~= 'table' or s.caps.v ~= 1 then return 'old' end
    if status == 1 or s.combat then return 'fight' end
    local ok, typing = pcall(function() return AshitaCore:GetChatManager():IsInputOpen() end)
    if ok and typing ~= nil and typing ~= false and typing ~= 0 then return 'typing' end
    return nil
end

local function miniMark(s)      -- what a press is expected to change
    return ('%s|%s|%s|%s|%s'):format(tostring(s.track), tostring(s.paused), tostring(s.playing), tostring(s.volume), tostring(s.title))
end

-- a press: asked once, for the mode the panel shows; the next one waits until the player's report changed (or PENDING)
function H.press(name, now)
    local s, m = H.state, H.mini
    if m.wait or not s or not s.caps then return false end
    H.request(name .. '@' .. s.caps.listen)
    m.wait, m.note = { seq = H.req[1], at = now, mark = miniMark(s) }, nil
    return true
end

function H.miniTick(now)
    local s, m = H.state, H.mini
    if m.wait and s then
        if miniMark(s) ~= m.wait.mark then m.wait, m.note = nil, nil
        elseif now - m.wait.at >= H.PENDING then m.wait, m.note = nil, { text = 'Not confirmed by the player', at = now } end
    end
    if m.note and now - m.note.at > 3 then m.note = nil end
end

-- the status line: words first, colour second
function H.miniStatus(s)
    local name = s.label ~= '' and s.label or (MODE_NAME[s.mode] or 'Music')
    if not s.started then return name .. ' · Not started' end
    if s.paused then return name .. ' · Paused' end
    if s.playing then return name .. ' · Playing' end
    return name .. ' · The game\'s own music'
end

local MINI_HAS = { 'Begin', 'End', 'SetNextWindowPos', 'TextUnformatted', 'Button', 'SameLine', 'PushStyleColor', 'PopStyleColor' }
function H.canMini()
    for _, n in ipairs(MINI_HAS) do if not has(n) then return false end end
    return true
end

local function miniPanel(now, x, y, size)
    local s, m = H.state, H.mini
    local caps = s.caps
    local skin = H.skin or 'musicbox'
    local style = H.CARDS[skin] or H.CARDS.musicbox
    local accent = (skin == 'vsr' and VSR_COLOURS or COLOURS)[s.mode] or COLOURS.sync
    local shade = style.light and 0.58 or 1
    local w, h = displaySize()
    local cw, ch = (m.size and m.size[1]) or 270, (m.size and m.size[2]) or 150
    local left = x + size + 22
    if left + cw > w - 4 then left = x - cw - 8 end
    imgui.SetNextWindowPos({ math.max(4, left), math.max(4, math.min(h - ch - 4, y)) }, G('ImGuiCond_Always') or 1)
    local colours, vars = 0, 0
    local function col(name, c) if G(name) and pcall(imgui.PushStyleColor, G(name), c) then colours = colours + 1 end end
    local function var(name, v) if G(name) and has('PushStyleVar') and pcall(imgui.PushStyleVar, G(name), v) then vars = vars + 1 end end
    local border = style.border or accent
    col('ImGuiCol_WindowBg', { style.bg[1], style.bg[2], style.bg[3], 0.97 })
    col('ImGuiCol_Border', { border[1], border[2], border[3], 1 })
    col('ImGuiCol_Text', { style.text[1], style.text[2], style.text[3], 1 })
    local face = style.light and { style.bg[1] * 0.86, style.bg[2] * 0.86, style.bg[3] * 0.86, 1 } or { 0.153, 0.176, 0.259, 1 }
    local over = { face[1] * 0.75 + accent[1] * 0.25, face[2] * 0.75 + accent[2] * 0.25, face[3] * 0.75 + accent[3] * 0.25, 1 }
    col('ImGuiCol_Button', face)
    col('ImGuiCol_ButtonHovered', over)
    col('ImGuiCol_ButtonActive', over)
    col('ImGuiCol_FrameBg', face)
    col('ImGuiCol_FrameBgHovered', over)
    col('ImGuiCol_FrameBgActive', over)
    col('ImGuiCol_SliderGrab', { accent[1] * shade, accent[2] * shade, accent[3] * shade, 1 })
    col('ImGuiCol_SliderGrabActive', { accent[1] * shade, accent[2] * shade, accent[3] * shade, 1 })
    var('ImGuiStyleVar_WindowRounding', style.round)
    var('ImGuiStyleVar_WindowBorderSize', 1.5)
    var('ImGuiStyleVar_WindowPadding', { 10, 8 })
    local scale = math.max(0.8, math.min(1.6, H.cfg.scale))
    local flags = flagsOf({ 'ImGuiWindowFlags_NoTitleBar', 'ImGuiWindowFlags_NoResize', 'ImGuiWindowFlags_NoScrollbar',
        'ImGuiWindowFlags_NoCollapse', 'ImGuiWindowFlags_AlwaysAutoResize', 'ImGuiWindowFlags_NoSavedSettings',
        'ImGuiWindowFlags_NoMove', 'ImGuiWindowFlags_NoFocusOnAppearing', 'ImGuiWindowFlags_NoNav',
        'ImGuiWindowFlags_NoScrollWithMouse' })
    local shown = imgui.Begin('##vanasync_mini', { true }, flags)
    local ok, err = pcall(function()
        if not shown then return end
        local wrap = has('PushTextWrapPos') and pcall(imgui.PushTextWrapPos, 250 * scale)
        local function text(line, c)
            local pushed = c and pcall(imgui.PushStyleColor, G('ImGuiCol_Text'), c)
            pcall(imgui.TextUnformatted, line)
            if pushed then imgui.PopStyleColor(1) end
        end
        text(H.miniStatus(s), { accent[1] * shade, accent[2] * shade, accent[3] * shade, 1 })
        text(s.title ~= '' and s.title or 'Nothing of VanaSync\'s plays')
        if s.artist ~= '' then text(s.artist, { style.text[1], style.text[2], style.text[3], 0.8 }) end
        if s.mode == 'sync' and CONTEXT_TEXT[s.context] then text(CONTEXT_TEXT[s.context], { style.text[1], style.text[2], style.text[3], 0.8 }) end
        -- the buttons; one that means nothing now is drawn faint and does nothing
        local function button(label, id, can, name)
            local on = can and not m.wait
            if not on then pcall(imgui.PushStyleColor, G('ImGuiCol_Text'), { style.text[1], style.text[2], style.text[3], 0.4 }) end
            local pressed = imgui.Button(label .. '##vanasync_' .. id, { 62 * scale, 30 * scale })
            if not on then imgui.PopStyleColor(1) end
            if pressed and on then H.press(name, now) end
        end
        button('Previous', 'prev', caps.prev, 'prev')
        imgui.SameLine()
        button(s.paused and 'Play' or 'Pause', 'play', caps.toggle, 'playpause')
        imgui.SameLine()
        button('Next', 'next', caps.next, 'next')
        if caps.volume and has('SliderInt') then
            -- the volume is sent once, when the slider is let go; a mode change under the hand drops it
            local which = caps.listen .. '/' .. caps.channel
            if not m.editing then m.vol[1] = tonumber(s.volume) or 0 end
            if has('PushItemWidth') then pcall(imgui.PushItemWidth, 150 * scale) end
            imgui.SliderInt('Volume##vanasync_mini_vol', m.vol, 0, 100, '%d')
            if has('PushItemWidth') and has('PopItemWidth') then pcall(imgui.PopItemWidth) end
            local active = has('IsItemActive') and imgui.IsItemActive() or false
            if active and not m.editing then m.editing = which end
            if m.editing and not active then
                local level = math.max(0, math.min(100, math.floor(m.vol[1])))
                if m.editing == which and level ~= tonumber(s.volume) then H.press('vol:' .. level, now) end
                m.editing = nil
            end
            text(caps.channel .. ' volume', { style.text[1], style.text[2], style.text[3], 0.7 })
        end
        local hint = m.wait and (H.req and H.req[1] == m.wait.seq and 'Asking the player' or 'Asked; waiting for the player')
            or (m.note and m.note.text) or (s.mode ~= 'playlist' and s.mode ~= 'radio' and not caps.toggle and s.started
                and 'This music follows the game') or nil
        if hint then text(hint, { style.text[1], style.text[2], style.text[3], 0.7 }) end
        if imgui.Button('Open the player##vanasync_mini_open') then H.request('open') end
        imgui.SameLine()
        if imgui.Button('Close##vanasync_mini_close') then m.open = false end
        if wrap and has('PopTextWrapPos') then pcall(imgui.PopTextWrapPos) end
        if has('GetWindowSize') then local a, b = xy(imgui.GetWindowSize()); m.size = { a, b } end
    end)
    imgui.End()
    if vars > 0 then pcall(imgui.PopStyleVar, vars) end
    if colours > 0 then pcall(imgui.PopStyleColor, colours) end
    if not ok then error(err, 0) end
end

-- the arrow: a narrow strip on the icon's right edge (left when there is no room), a window of its own so the icon's own
-- click, right-click, drag and size stay exactly as they were
local function miniArrow(x, y, size)
    local w = displaySize()
    local wide = math.max(14, math.floor(size * 0.4))
    local ax = x + size + wide + 2 > w and x - wide - 2 or x + size + 2
    imgui.SetNextWindowPos({ ax, y + math.floor((size - wide * 1.4) / 2) }, G('ImGuiCond_Always') or 1)
    if has('SetNextWindowBgAlpha') then imgui.SetNextWindowBgAlpha(0) end
    local vars = 0
    if has('PushStyleVar') then
        for _, v in ipairs({ { 'ImGuiStyleVar_WindowPadding', { 0, 0 } }, { 'ImGuiStyleVar_WindowBorderSize', 0 },
                             { 'ImGuiStyleVar_WindowMinSize', { 1, 1 } }, { 'ImGuiStyleVar_FramePadding', { 1, 1 } } }) do
            if G(v[1]) and pcall(imgui.PushStyleVar, G(v[1]), v[2]) then vars = vars + 1 end
        end
    end
    local flags = flagsOf({ 'ImGuiWindowFlags_NoTitleBar', 'ImGuiWindowFlags_NoResize', 'ImGuiWindowFlags_NoScrollbar',
        'ImGuiWindowFlags_NoCollapse', 'ImGuiWindowFlags_AlwaysAutoResize', 'ImGuiWindowFlags_NoSavedSettings',
        'ImGuiWindowFlags_NoMove', 'ImGuiWindowFlags_NoFocusOnAppearing', 'ImGuiWindowFlags_NoNav' })
    if imgui.Begin('##vanasync_mini_arrow', { true }, flags) then
        if imgui.Button((H.mini.open and '<' or '>') .. '##vanasync_arrow', { wide, math.floor(wide * 1.4) }) then
            H.mini.open = not H.mini.open
        end
        if has('IsItemHovered') and imgui.IsItemHovered() then tooltip({ H.mini.open and 'Close the mini player' or 'Mini player' }) end
    end
    imgui.End()
    if vars > 0 and has('PopStyleVar') then pcall(imgui.PopStyleVar, vars) end
end

local function menu(s)
    if not (has('BeginPopup') and has('MenuItem')) then return end
    if not imgui.BeginPopup('##vanasync_hud_menu') then H.menuOpen = false; return end
    H.menuOpen = true
    local mode = s and s.mode or ''
    local listen = s and s.label or ''
    local started = s and s.started
    for _, item in ipairs({ { 'Game Sync', 'listen:game' }, { 'Playlist', 'listen:playlist' }, { 'Radio', 'listen:radio' },
                            { 'Fishing', 'listen:fishing' }, { 'Venture', 'listen:venture' }, { 'Mount', 'listen:mount' } }) do
        local now = listen == item[1]
        if imgui.MenuItem(item[1] .. (now and '   (now)' or '')) and not now then H.request(item[2]) end
    end
    if has('Separator') then imgui.Separator() end
    if not started then
        if imgui.MenuItem('Start music') then H.request('start') end
    elseif mode == 'playlist' or mode == 'radio' then
        if imgui.MenuItem(s.paused and 'Play' or 'Pause') then H.request('playpause') end
        if mode == 'playlist' and imgui.MenuItem('Previous') then H.request('prev') end
        if imgui.MenuItem('Next') then H.request('next') end
    end
    if s and s.page ~= false and has('SliderInt') then
        if not H.volEditing then H.vol[1] = tonumber(s.volume) or 0 end
        local changed = imgui.SliderInt('Volume##vanasync_vol', H.vol, 0, 100, '%d')
        H.volEditing = has('IsItemActive') and imgui.IsItemActive() or false
        if (has('IsItemDeactivatedAfterEdit') and imgui.IsItemDeactivatedAfterEdit()) or (changed and not has('IsItemDeactivatedAfterEdit')) then
            H.request('vol:' .. tostring(math.floor(H.vol[1])))
        end
    end
    if has('Separator') then imgui.Separator() end
    if imgui.MenuItem('Open the player') then H.request('open') end
    if imgui.MenuItem('Hide this icon  (/vanasync hud brings it back)') then
        H.cfg.hidden = true
        H.save()
        H.say('Icon hidden. /vanasync hud, or More settings > In-game icon in the player, brings it back.')
    end
    imgui.EndPopup()
end

local function drawToast(now, x, y, size)
    local t = H.toast
    if not t or now >= t.untilAt then H.toast = nil; return end
    local alpha = math.min(1, (t.untilAt - now) / 0.5)
    local w = displaySize()
    local left = x + size + 8 > w - 260 and x - 268 or x + size + 8
    imgui.SetNextWindowPos({ left, y }, G('ImGuiCond_Always') or 1)
    if has('SetNextWindowBgAlpha') then imgui.SetNextWindowBgAlpha(0.85 * alpha) end
    local flags = flagsOf({ 'ImGuiWindowFlags_NoTitleBar', 'ImGuiWindowFlags_NoResize', 'ImGuiWindowFlags_NoScrollbar',
        'ImGuiWindowFlags_NoCollapse', 'ImGuiWindowFlags_AlwaysAutoResize', 'ImGuiWindowFlags_NoSavedSettings',
        'ImGuiWindowFlags_NoFocusOnAppearing', 'ImGuiWindowFlags_NoInputs', 'ImGuiWindowFlags_NoNav' })
    if imgui.Begin('##vanasync_toast', { true }, flags) then
        pcall(imgui.TextUnformatted, 'Now playing' .. (t.mode ~= '' and (' · ' .. t.mode) or ''))
        pcall(imgui.TextUnformatted, t.text)
    end
    imgui.End()
end

-- each frame. `status`: the character's status (4 = cutscene); `inWorld`: logged in and not between zones
function H.draw(now, status, inWorld)
    if imgui == nil then return end
    local who = identity()
    if who ~= H.who and who ~= nil then
        H.who = who
        H.mini.open = false
        H.load(who)
    end
    local s = H.state
    local set = s and s.set or {}
    -- the player's "Reset icon position and size" (a counter that went up)
    if s and s.page ~= false and set.reset and set.reset ~= (H.cfg.reset or 0) then
        H.cfg = { x = nil, y = nil, scale = 1, hidden = false, reset = set.reset }
        H.save()
    end
    H.noteTrack(now, inWorld)
    H.miniTick(now)
    local mini = set.mini == true and H.canMini() and not H.cfg.hidden and H.miniBlocked(now, status, inWorld) == nil
    if not mini then H.mini.open, H.mini.editing, H.mini.wait, H.mini.note = false, nil, nil, nil end
    if not inWorld or H.cfg.hidden or status == 4 then H.card, H.hoverAt = nil, nil end
    if not inWorld or H.cfg.hidden then return end
    if s and s.page ~= false and set.show == false then return end
    if status == 4 and (set.hideInCutscene ~= false) then return end

    local size = math.floor(H.BASE * H.cfg.scale + 0.5)
    local w, h = displaySize()
    if H.cfg.x == nil then H.cfg.x, H.cfg.y = w - size - 24, math.floor(h * 0.35) end
    H.cfg.x, H.cfg.y = clampPlace(H.cfg.x, H.cfg.y, size)        -- (again after a resolution or UI scale change)

    local view = H.view(now)
    imgui.SetNextWindowPos({ H.cfg.x, H.cfg.y }, G('ImGuiCond_Always') or 1)
    if has('SetNextWindowBgAlpha') then imgui.SetNextWindowBgAlpha(0) end
    local pushedVars = 0
    if has('PushStyleVar') then
        for _, v in ipairs({ { 'ImGuiStyleVar_WindowPadding', { 0, 0 } }, { 'ImGuiStyleVar_WindowBorderSize', 0 },
                             { 'ImGuiStyleVar_WindowMinSize', { 1, 1 } } }) do
            if G(v[1]) and pcall(imgui.PushStyleVar, G(v[1]), v[2]) then pushedVars = pushedVars + 1 end
        end
    end
    local flags = flagsOf({ 'ImGuiWindowFlags_NoTitleBar', 'ImGuiWindowFlags_NoResize', 'ImGuiWindowFlags_NoScrollbar',
        'ImGuiWindowFlags_NoCollapse', 'ImGuiWindowFlags_AlwaysAutoResize', 'ImGuiWindowFlags_NoSavedSettings',
        'ImGuiWindowFlags_NoMove', 'ImGuiWindowFlags_NoFocusOnAppearing', 'ImGuiWindowFlags_NoNav',
        'ImGuiWindowFlags_NoScrollWithMouse' })
    local shown = imgui.Begin('##vanasync_hud', { true }, flags)
    local ok, err = pcall(function()
        if not shown then return end
        local x0, y0 = xy(imgui.GetCursorScreenPos())
        local clicked = imgui.InvisibleButton('##vanasync_icon', { size, size }) == true
        local hovered = has('IsItemHovered') and imgui.IsItemHovered()
        local active = has('IsItemActive') and imgui.IsItemActive()
        local io = imgui.GetIO()
        local shift = io and io.KeyShift == true
        local editable = not set.strictLock

        -- Shift + wheel: the size
        if hovered and shift and editable and io and (tonumber(io.MouseWheel) or 0) ~= 0 then
            H.cfg.scale = math.max(H.MIN, math.min(H.MAX, H.cfg.scale + ((io.MouseWheel > 0) and 0.1 or -0.1)))
            H.savedAt = now
        end
        -- Shift + drag: the place (an ordinary click never moves it)
        if active and editable and has('IsMouseDragging') and has('GetMouseDragDelta') and imgui.IsMouseDragging(0, 2) then
            if H.drag == nil and shift then H.drag = { H.cfg.x, H.cfg.y } end
            if H.drag then
                local dx, dy = xy(imgui.GetMouseDragDelta(0))
                H.cfg.x, H.cfg.y = clampPlace(H.drag[1] + dx, H.drag[2] + dy, size)
                H.moved = true
            end
        end
        -- a click (press and release on the icon) shows or hides the player; a Shift gesture or a drag never does
        if clicked and not shift and not H.moved and not H.drag then H.request('toggle') end
        if has('IsMouseReleased') and imgui.IsMouseReleased(0) then
            if H.drag then
                H.drag = nil
                H.save()
            end
            H.moved = false
        end
        if hovered and has('IsMouseClicked') and imgui.IsMouseClicked(1) and has('OpenPopup') then
            imgui.OpenPopup('##vanasync_hud_menu')
        end

        -- the picture
        local list = has('GetWindowDrawList') and imgui.GetWindowDrawList() or nil
        if list then
            local white = color(1, 1, 1, view.dim and 0.55 or 1)
            if view.glow then
                local g = texture('icons\\glow.png')
                if g then list:AddImage(g.ptr, { x0 - size * 0.2, y0 - size * 0.2 }, { x0 + size * 1.2, y0 + size * 1.2 },
                    { 0, 0 }, { 1, 1 }, color(1, 1, 1, 0.5 + 0.2 * math.sin(now * 2))) end
            end
            local t = texture(view.icon)
            if t then list:AddImage(t.ptr, { x0, y0 }, { x0 + size, y0 + size }, { 0, 0 }, { 1, 1 }, white) end
            local small = math.floor(size * 0.46)
            if view.badge then
                local b = texture(view.badge)
                if b then list:AddImage(b.ptr, { x0 + size - small, y0 + size - small }, { x0 + size, y0 + size }, { 0, 0 }, { 1, 1 }, color(1, 1, 1, 1)) end
            end
            if view.paused then
                local b = texture(view.pauseMark or 'badges\\pause.png')
                if b then list:AddImage(b.ptr, { x0, y0 + size - small }, { x0 + small, y0 + size }, { 0, 0 }, { 1, 1 }, color(1, 1, 1, 1)) end
            end
            if view.warn then
                local b = texture(H.art(H.skin, 'badges\\warning.png'))
                if b then list:AddImage(b.ptr, { x0 + size - small, y0 }, { x0 + size, y0 + small }, { 0, 0 }, { 1, 1 }, color(1, 1, 1, 1)) end
            end
        end
        -- (0.6.0) the card: after a short pause on the icon, fading in; gone at once when the mouse leaves
        if hovered and not H.menuOpen and not H.drag and not H.mini.open then
            H.hoverAt = H.hoverAt or now
            local shown = now - H.hoverAt - 0.25
            if shown >= 0 then
                H.card = { view = view, alpha = math.min(1, shown / 0.12), editable = editable }
            else
                H.card = nil
            end
        else
            H.hoverAt, H.card = nil, nil
        end
        menu(s and s.page ~= false and (now - H.replyAt < H.REPLY_FRESH) and s or nil)
    end)
    imgui.End()
    if pushedVars > 0 and has('PopStyleVar') then pcall(imgui.PopStyleVar, pushedVars) end
    if H.savedAt and now - H.savedAt > 1 then H.savedAt = nil; H.save() end
    if not ok and H.lastError ~= tostring(err) then
        H.lastError = tostring(err)
        H.say('the icon ran into a problem: ' .. tostring(err))
    end
    if H.card then
        local extra = H.card.editable and { 'Right-click: controls · Shift + drag: move' } or { 'Right-click: controls' }
        local okCard, errCard = pcall(card, H.card.view, H.cfg.x, H.cfg.y, size, H.card.alpha, extra)
        if not okCard and H.lastError ~= tostring(errCard) then H.lastError = tostring(errCard); H.say('the hover card: ' .. tostring(errCard)) end
    end
    if mini then
        local okMini, errMini = pcall(miniArrow, H.cfg.x, H.cfg.y, size)
        if okMini and H.mini.open then okMini, errMini = pcall(miniPanel, now, H.cfg.x, H.cfg.y, size) end
        if not okMini and H.lastError ~= tostring(errMini) then H.lastError = tostring(errMini); H.say('the mini player: ' .. tostring(errMini)) end
    end
    if not H.mini.open then pcall(drawToast, now, H.cfg.x, H.cfg.y, size) end
end

-- /vanasync hud [reset]
function H.command(arg)
    if arg == 'reset' then
        H.cfg = { x = nil, y = nil, scale = 1, hidden = false, reset = H.cfg.reset }
        H.save()
        H.say('Icon back in its first place and size.')
    else
        H.cfg.hidden = not H.cfg.hidden
        H.save()
        H.say(H.cfg.hidden and 'Icon hidden. /vanasync hud shows it again.' or 'Icon shown.')
    end
end

return H
