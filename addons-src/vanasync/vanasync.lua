--[[
    VanaSync bridge for XI: Forever Offline (Ashita v4)

    Sends the game's music-relevant state (combat, group size, alliance, zone,
    cutscene) to the local VanaSync player, which plays JØ's battle mixes
    (Solo / Party / Alliance). While VanaSync really is playing one of its own
    tracks, the game's music is faded out with the client's own music-volume
    command (packet 0x060); sound effects and voices are untouched. If the
    player stops answering, crashes or closes, the game's music comes straight
    back.

    (0.2.0, 2026-11-27, J's VanaSync updates) Three more things go with each snapshot, for VanaSync's Fishing,
    Venture and Mog House music:
      fishing  the character is fishing (its status is one of the game's fishing states; a short gap between casts
               is the player's business: it keeps the music going for a while)
      venture  the Ventures window is open (the venture add-on's venture.open mark for this character and this game)
      mog      inside a Mog House: the zone-in packet (0x00A) says so (its login state is "my room"). It is known from
               the next zone-in after this add-on loads; loading the add-on inside a Mog House shows false until then.

    (0.3.0, 2026-11-29, J's Mount Music handoff) one more:
      mount    riding a chocobo or another mount (the character's status is 5, chocobo, or 85, mount). Read on every
               snapshot, so riding when the add-on loads or after a zone change is seen at once.

    Off by default: switch it on at OPTIONS > Addons. While it is on and the
    world runs, the launcher starts the VanaSync player window
    (launcher_vanasync.py); the add-on only talks to it over loopback UDP.

    (0.4.0, 2026-11-29, J's In-Game Integration phase I) the in-game icon (hud.lua): it shows what VanaSync plays and
    shows or hides the player window. The player is the only authority; the icon only asks (each snapshot may carry one
    request, "req", until the host acknowledges it) and shows what the player reports back in each reply ("hud").

    (0.6.0, 2026-11-30, J's Battle Synchronization fix) when a fight starts, from what Ashita really shows (no made-up
    threat API):
      threat   a monster that is fighting (its status is 1, engaged) and claimed by the character or anyone in the
               party or alliance (its claim id is one of their server ids). Monsters someone else claimed, and fights
               nearby that are nobody's in the party, do not count.
      battle   (0.9.0, NOX's battle trigger report) starts with the first proof of a fight: the character is engaged with
               a living monster (the server said so; a target, or an attack only asked for, is no proof), or an action
               packet shows the character, the party or alliance, or a pet of theirs doing something hostile to a monster
               (hit, shot, spell, ability) or a monster doing so to them. It does not wait for the first hit after
               drawing. Once on, it stays on while any threat remains, also after the character disengages (party
               combat goes on), and ends EXIT seconds after the last threat (no flicker between two monsters; a target
               swap changes nothing). Death, zoning and logging out end it at once.
      /vanasync battle aggro   off: only drawing on a monster starts battle music (hostile actions around you do not).
               /vanasync battle exit <seconds> sets EXIT (0 to 5, default 1). /vanasync battle says what started the
               last fight; with /vanasync debug on, every start is written with its time and reason.
    A change of battle is sent at once (not at the next snapshot), and when the player says VanaSync would replace this
    fight's music ("battle": true in its replies) the game's own battle music is quieted the moment the fight starts,
    so its intro does not play first; if VanaSync does not take over within PREMUTE seconds, the music comes back.

    (0.9.0, 2026-12-30, NOX's reports from J's playtest) what starts battle music, see "battle" above; a snapshot says
    when this game's window is in front, so with two games on one PC the player follows that one; the icon can have a
    mini player beside it (hud.lua, off unless chosen in the player).
    (0.8.1, 2026-12-27) a boss victory is told for one second at least (the player's Boss Victory Fanfare), and the
    skull is Boss Chronicles' own mark.
    (0.8.0, 2026-12-27, J-NULL and NØX's Boss Chronicles pilot) boss.lua says which registered boss fight this is (the
    Shadow Lord, Guivre): an extra "boss" in the snapshot, only during such a fight. Everything else stays as it was.
      /vanasync boss           what it sees now. With /vanasync debug on, every change is written with its time.

    Commands: /vanasync [status|open|hud [reset]|restore|fade <time>|battle [aggro|exit <s>]|boss|debug]   (/vsync works too)
    (open brings the player window back after it was closed;
     restore toggles: keep the game's own music on no matter what)
]]

addon.name    = 'vanasync'
addon.author  = 'XI: Forever Offline (VanaSync by JØ × NOX)'
addon.version = '0.9.0'
addon.desc    = 'Plays VanaSync battle music and hands the game music back when it stops.'
addon.link    = 'https://xiforever.com'

require('common')
local socket = require('socket')
-- (0.4.0) the in-game icon; without it (an older Ashita without ImGui) the bridge works exactly as before
local hud
do
    local ok, mod = pcall(require, 'hud')
    if ok and type(mod) == 'table' then hud = mod end
end

-- (0.8.0, J-NULL and NØX's Boss Chronicles pilot) which registered boss fight this is; without the file, none
local boss
do
    local ok, mod = pcall(require, 'boss')
    if ok and type(mod) == 'table' then boss = mod end
end

local HOST, GAME_PORT = '127.0.0.1', 8766
local SEND_EVERY = 0.25    -- seconds between snapshots
local OWNER_TIMEOUT = 1.5  -- no reply this long: give the music back to the game
local FULL, SILENT = 127, 0
-- (2026-11-26, Zaltyz525, JØ: "the regular battle theme is playing underneath") One request was not enough: the game
-- starts a new track at its own volume when a fight begins or ends, after our request, and the cached level meant we
-- never asked again. While VanaSync owns the music the request is repeated (at once, no fade): every REPEAT seconds,
-- and every BURST_EVERY seconds for BURST seconds after combat starts or stops. After the music is handed back, full
-- volume is asked for a few more times too (GIVE_BACK_FOR seconds), so a lost request cannot leave the game silent.
local REPEAT, BURST, BURST_EVERY, GIVE_BACK_FOR = 1.0, 2.0, 0.25, 3.0

local settings = {
    fade = 30,         -- 0x060 fade time (client units; tune on the PC)
    debug = false,
    aggro = true,      -- (0.9.0) a hostile action by or against the party starts battle music too (off: only drawing does)
    exit = 1.0,        -- (0.6.0) seconds after the last threat before battle music ends
}
local PREMUTE = 2.5        -- (0.6.0) seconds the game's battle music stays quiet waiting for VanaSync to take over
local battle_on = false    -- (0.6.0) the fight, as the player is told
local threat_gone = nil    -- when the last threat went away (nil: there is one, or no fight)
local replaces = false     -- the player says a fight now would get VanaSync's battle music
local premute_until = 0
local sent_battle = nil
local sent_boss = ''         -- (0.8.0) the boss fight, as the player was last told
local THREAT_EVERY = 0.1
local threat_now, threat_at = false, -10

local udp = nil
local last_send, last_reply = 0, 0
local own = false          -- VanaSync says it is playing its own track
local volume = nil         -- last volume we asked the client for (nil = untouched)
local last_ask = 0         -- when we last asked for a volume
local gave_at = nil        -- when the music was handed back (nil = not handed back, or the repeats are done)
local burst_until = 0      -- combat just started or stopped: repeat faster until then
local was_engaged = nil
local hold = false         -- /vanasync restore: keep the game's music on until asked again
-- (2026-11-26, Hexblood: "I could not find a way to open it back up while in game if I accidently closed the window")
-- /vanasync open: the next few snapshots carry "open": true and the launcher opens the player window again.
local OPEN_SNAPSHOTS = 3
local ask_open = 0         -- snapshots left that still carry the request

local function msg(text)
    print(('\30\81[VanaSync]\30\01 %s'):format(text))
end

-- (0.7.0, J's Long-Session Stability handoff) the launcher's watch over the player window says what it did, once each
local note_seen = nil
local NOTES = {
    recovered = 'The player window stopped unexpectedly and was opened again. Your music carries on.',
    failed = 'The player window kept stopping and was not opened again (three tries). The game\'s own music is back. '
        .. 'Click the VanaSync icon or type /vanasync open to start it again.',
}
local function take_note(data)
    local first = note_seen == nil          -- the first reply after loading: an older line is not news
    local number, kind = data:match('"note":%[(%d+),"(%a+)"%]')
    if number and not first and number ~= note_seen and NOTES[kind] then msg(NOTES[kind]) end
    note_seen = number or note_seen or false
end

-- 0x060 GP_SERV_COMMAND_MUSICVOLUME: header (id 9 bits | size 7 bits, sync), time, volume.
local function set_music_volume(level, time, again)
    if volume == level and not again then return end
    local changed = volume ~= level
    volume = level
    last_ask = socket.gettime()
    local t = math.max(0, math.min(0xFFFF, time or settings.fade))
    local header = 0x060 + bit.lshift(0x08 / 4, 9)
    local bytes = {
        bit.band(header, 0xFF), bit.rshift(header, 8), 0, 0,
        bit.band(t, 0xFF), bit.rshift(t, 8),
        bit.band(level, 0xFF), 0,
    }
    AshitaCore:GetPacketManager():AddIncomingPacket(0x060, bytes)
    if settings.debug and changed then msg(('game music volume -> %d'):format(level)) end
end

local function give_back(time)
    own = false
    if volume ~= nil and volume ~= FULL then
        set_music_volume(FULL, time)
        gave_at = socket.gettime()
    end
end

-- (0.2.0) the game's fishing states (entity status): casting and waiting, a fish on the line, caught, rod or line
-- broken, a monster, stopped; the older ones (38-43) and the newer ones (56-62). Checked against the server's
-- fishing code; to be seen in the real game.
local FISHING = {}
for _, s in ipairs({ 38, 39, 40, 41, 42, 43, 50, 56, 57, 58, 59, 60, 61, 62 }) do FISHING[s] = true end
local RIDING = { [5] = true, [85] = true }   -- (0.3.0) the game's riding states: chocobo, other mounts
local FERETORY = 285            -- uses the Mog House state too, but it is not a Mog House
local mog = false               -- (0.2.0) set from each zone-in packet
local venture_open, venture_checked = false, -10

-- (0.2.0) the Ventures window: the venture add-on keeps config\addons\xiforever\<Name>_<ServerId>\venture.open while
-- its window is shown, with this game's process id (as the Squads menu reads it). A file another game left: ignored.
local pid = nil
local function process_id()
    if pid == nil then
        pid = false
        local ok, ffi = pcall(require, 'ffi')
        if ok and type(ffi) == 'table' then
            pcall(ffi.cdef, 'unsigned long GetCurrentProcessId(void);')
            local got, value = pcall(function() return tonumber(ffi.C.GetCurrentProcessId()) end)
            if got and value and value > 0 then pid = value end
        end
    end
    return pid or nil
end

local function venture_window_open()
    local ok, path = pcall(function()
        local party = AshitaCore:GetMemoryManager():GetParty()
        local name, id = party:GetMemberName(0), tonumber(party:GetMemberServerId(0)) or 0
        name = tostring(name or ''):gsub('%z', ''):match('^%s*(.-)%s*$') or ''
        if name == '' or id <= 0 then return nil end
        local base = AshitaCore:GetInstallPath()
        if type(base) ~= 'string' or base == '' then return nil end
        if not base:match('[\\/]$') then base = base .. '\\' end
        return base .. 'config\\addons\\xiforever\\' .. (name:gsub('[^%w_]', '_')) .. '_' .. string.format('%d', id)
            .. '\\venture.open'
    end)
    if not ok or not path then return false end
    local f = io.open(path, 'r')
    if not f then return false end
    local text = f:read('*a') or ''
    f:close()
    local theirs, mine = tonumber(text:match('pid=(%d+)')), process_id()
    return theirs == nil or mine == nil or theirs == mine
end

-- (0.6.0) a monster fighting the character or the party: a living monster (spawn flag 0x10), engaged (status 1),
-- whose claim is the server id of the character or of anyone in the party or alliance
local MONSTERS = 0x400     -- the entity indices monsters use (0 .. 1023)
local function party_threat(party, ids, skip)
    local ent = AshitaCore:GetMemoryManager():GetEntity()
    for i = 1, MONSTERS - 1 do
        local flags = ent:GetSpawnFlags(i)
        if flags ~= nil and bit.band(flags, 0x10) ~= 0 and ent:GetStatus(i) == 1 and (ent:GetHPPercent(i) or 0) > 0
            and bit.band(ent:GetRenderFlags0(i) or 0, 0x200) ~= 0 then      -- (0.9.0) shown now, not left over
            local claim = ent:GetClaimStatus(i) or 0
            if claim ~= 0 and ids[claim] and i ~= skip then return true end
        end
    end
    return false
end

-- (0.7.1, Zaltyz525: "the regular battle theme plays until I land a first hit") a monster is only claimed once the first
-- hit lands, so a fight you start had no threat until then, while the game puts its own battle theme on as soon as you
-- draw. The living monster you are drawn on now counts as a threat at once.
-- (0.9.0, NOX's battle trigger report of 30 Dec) What proves a fight, and nothing else does:
--   drawn    the character is engaged (the server's word: status 1) and what is fought is a living monster
--   hostile  an action packet: the character, a party or alliance member or one of their pets really did something to a
--            monster (a hit, a shot, a spell, an ability), or a monster to one of them (its spell or move being readied counts)
-- A target, a monster nearby, an attack that was only asked for and the game's own battle music are never looked at.
-- Until 0.8.1 the monster fought was read from the character's TargetIndex, which is the character's OWN place in the
-- entity list, so drawing alone never started the music; and a monster last seen claimed (one that had walked out of
-- view) stayed a threat for good, so the battle music could stay on, or be there before the next fight began.
local drawn_on = nil           -- the entity index the character is fighting
local foes = {}                -- index -> { id, at }: monsters in a real fight with the party
local hostile = false          -- a hostile action since the fight was last looked at
local party_ids, party_pets = {}, {}
local FOE_HOLD = 3.0           -- seconds a monster just acted on counts before it is itself engaged
local SEEN = 0x200             -- RenderFlags0: the game shows this entity now (its numbers are not left over)
local OURS = { [1] = true, [2] = true, [3] = true, [4] = true, [6] = true, [11] = true, [13] = true, [14] = true, [15] = true }
local THEIRS = { [1] = true, [2] = true, [3] = true, [4] = true, [6] = true, [7] = true, [8] = true, [11] = true }
local started_by = 'none'

local function is_monster(ent, i)
    return i ~= nil and i > 0 and i < 0x900 and not party_pets[i] and bit.band(ent:GetSpawnFlags(i) or 0, 0x10) ~= 0
        and not party_ids[ent:GetServerId(i) or 0]
end

local function living(ent, i)
    local status = ent:GetStatus(i)
    return (ent:GetHPPercent(i) or 0) > 0 and status ~= 2 and status ~= 3
end

local function shown(ent, i) return bit.band(ent:GetRenderFlags0(i) or 0, SEEN) ~= 0 end

-- what the character fights: the target when (and while) engaged; choosing someone else to heal does not change it
local function drawn_on_monster(status)
    if status ~= 1 then drawn_on = nil; return false end
    local mm = AshitaCore:GetMemoryManager()
    local ent, target = mm:GetEntity(), mm:GetTarget()
    for slot = 0, 1 do
        local i = tonumber(target:GetTargetIndex(slot)) or 0
        if is_monster(ent, i) and living(ent, i) then drawn_on = i; break end
    end
    if drawn_on and not (is_monster(ent, drawn_on) and living(ent, drawn_on)) then drawn_on = nil end
    return drawn_on ~= nil
end

-- 0x028, the action packet (bits, lowest first): the actor's id at 40, the kind of action at 82, the first target at 150
local function action_of(data)
    if type(data) ~= 'string' or #data < 23 then return nil end
    local a, b, c, d = data:byte(6, 9)
    local t = 0
    for k = 23, 19, -1 do t = t * 256 + data:byte(k) end
    return a + b * 256 + c * 65536 + d * 16777216, math.floor(data:byte(11) / 4) % 16, math.floor(t / 64) % 4294967296
end

local function index_of(ent, id)
    local i = id % 4096
    if ent:GetServerId(i) == id then return i end
end

local function on_action(data, now)
    local actor, kind, target = action_of(data)
    if not actor or actor == target then return end
    local ent = AshitaCore:GetMemoryManager():GetEntity()
    local a, t = index_of(ent, actor), index_of(ent, target)
    local ours = party_ids[actor] or (a and party_pets[a])
    local us = party_ids[target] or (t and party_pets[t])
    local foe
    if ours and not us and OURS[kind] and t and is_monster(ent, t) then foe = t
    elseif us and not ours and THEIRS[kind] and a and is_monster(ent, a) then foe = a end
    if foe and living(ent, foe) then
        foes[foe] = { id = ent:GetServerId(foe), at = now }
        hostile = true
    end
end

local function foes_left(now)
    local ent = AshitaCore:GetMemoryManager():GetEntity()
    local any = false
    for i, foe in pairs(foes) do
        if ent:GetServerId(i) ~= foe.id or not is_monster(ent, i) or not living(ent, i) then foes[i] = nil
        elseif shown(ent, i) and ent:GetStatus(i) == 1 then foe.at = now; any = true
        elseif now - foe.at < FOE_HOLD then any = true
        else foes[i] = nil end
    end
    return any
end

local function forget_fight()
    foes, hostile, drawn_on = {}, false, nil
end

-- `drawn`: engaged with a living monster. `threat`: a monster really fights the party (or that). A fight begins once, with
-- the first proof, and lasts while there is a threat: changing targets, or drawing after an ally began, starts nothing new.
local function in_battle(drawn, threat, status, now)
    local acted = hostile
    hostile = false
    if status == 2 or status == 3 then          -- dead (a wipe too): over at once
        battle_on, threat_gone = false, nil
        return false
    end
    if not battle_on then
        if status == 4 then return false end    -- a cutscene or a conversation starts no fight
        if drawn or (acted and threat and settings.aggro) then
            battle_on, threat_gone = true, nil
            started_by = drawn and 'you drew on a monster' or 'a hostile action'
            if settings.debug then msg(('%s battle starts: %s'):format(os.date('%H:%M:%S'), started_by)) end
        end
    elseif threat then
        threat_gone = nil
    else
        threat_gone = threat_gone or now
        if now - threat_gone >= settings.exit then battle_on, threat_gone = false, nil end
    end
    return battle_on
end

-- (0.8.0) the registered boss fight, looked at together with the monster list (ten times a second at most) and only in
-- the two zones that have one. It never touches battle, threat or anything else the player was told before 0.8.0.
local function look_for_boss(now, zone, status, party, ids)
    if boss.ZONES[zone] == nil and boss.current() == nil then return end
    local mm = AshitaCore:GetMemoryManager()
    local fight = boss.current()
    local others = false
    if fight then others = party_threat(party, ids, bit.band(fight.id, 0xFFF)) end
    boss.update({ now = now, zone = zone, status = status, drawn = status == 1,
        target = drawn_on or 0, battle = battle_on, others = others, ids = ids,
        ent = mm:GetEntity(), buffs = boss.buffs(mm:GetPlayer()), aggro = settings.aggro, exit = settings.exit,
        foe = function(i) return foes[i] ~= nil end })
end

local function snapshot()
    local mm = AshitaCore:GetMemoryManager()
    local party = mm:GetParty()
    local members, alliance = 0, false
    local ids = {}
    for i = 0, 17 do
        if party:GetMemberIsActive(i) == 1 then
            members = members + 1
            if i >= 6 then alliance = true end
            local sid = tonumber(party:GetMemberServerId(i)) or 0
            if sid > 0 then ids[sid] = true end
        end
    end
    party_ids = ids
    local player = GetPlayerEntity()
    local status = player and player.Status or 0
    local zone = party:GetMemberZone(0) or 0
    -- the monster list is looked at ten times a second at most (a frame-by-frame scan is not needed for music)
    local now = socket.gettime()
    local okDrawn, onMonster = pcall(drawn_on_monster, status)
    local drawn = okDrawn and onMonster == true
    if now - threat_at >= THREAT_EVERY or hostile then
        pcall(function()
            local pets, ent = {}, mm:GetEntity()
            for i = 0, 17 do
                if party:GetMemberIsActive(i) == 1 then
                    local mine = tonumber(party:GetMemberTargetIndex(i)) or 0
                    local pet = mine > 0 and tonumber(ent:GetPetTargetIndex(mine)) or 0
                    if pet > 0 then pets[pet] = true end
                end
            end
            party_pets = pets
        end)
        local okThreat, found = pcall(party_threat, party, ids)
        local okFoes, fighting = pcall(foes_left, now)
        threat_now, threat_at = (okThreat and found == true) or (okFoes and fighting == true), now
        if boss and not pcall(look_for_boss, now, zone, status, party, ids) then boss.reset() end
    end
    if status == 1 and threat_now then drawn = true end      -- drawn beside a fight the party already has
    local threat = threat_now or drawn
    return {
        v = 1,
        engaged = status == 1,
        cutscene = status == 4,
        members = math.max(1, members),
        alliance = alliance,
        zone = zone,
        fishing = FISHING[status] == true,
        venture = venture_open,
        mog = mog and zone ~= FERETORY,
        mount = RIDING[status] == true,
        threat = threat,
        battle = in_battle(drawn, threat, status, now),
    }
end

-- (0.9.0) two games on one PC both talk to the player: it follows the one whose window is in front ("front":true)
local function front_text()
    local ok, front = pcall(function()
        local ffi = require('ffi')
        pcall(ffi.cdef, 'void* GetForegroundWindow(void); unsigned long GetWindowThreadProcessId(void* hWnd, unsigned long* pid);')
        local mine = process_id()
        if not mine then return nil end
        local out = ffi.new('unsigned long[1]')
        ffi.C.GetWindowThreadProcessId(ffi.C.GetForegroundWindow(), out)
        return tonumber(out[0]) == mine
    end)
    return ok and front == true and ',"front":true' or ''
end

local function encode(t, open)
    return ('{"v":1,"engaged":%s,"cutscene":%s,"members":%d,"alliance":%s,"zone":%d,"fishing":%s,"venture":%s,'
        .. '"mog":%s,"mount":%s,"threat":%s,"battle":%s,"addon":"%s"%s%s%s%s}'):format(
        tostring(t.engaged), tostring(t.cutscene), t.members, tostring(t.alliance), t.zone,
        tostring(t.fishing == true), tostring(t.venture == true), tostring(t.mog == true), tostring(t.mount == true),
        tostring(t.threat == true), tostring(t.battle == true),
        addon.version,
        open and ',"open":true' or '',
        front_text(),
        boss and boss.encode() or '',
        hud and hud.snapshotExtra() or '')
end

-- (0.4.0) in the world: logged in and not between two zones (the icon is only drawn then)
local function in_world()
    local ok, ready = pcall(function()
        local player = AshitaCore:GetMemoryManager():GetPlayer()
        if player:GetLoginStatus() ~= 2 then return false end
        if type(player.GetIsZoning) == 'function' then
            local z = player:GetIsZoning()
            if z == true or (type(z) == 'number' and z ~= 0) then return false end
        end
        return true
    end)
    return ok and ready == true
end

ashita.events.register('load', 'vanasync_load', function()
    udp = socket.udp()
    udp:settimeout(0)
    udp:setpeername(HOST, GAME_PORT)
end)

ashita.events.register('unload', 'vanasync_unload', function()
    give_back(0)
    if udp then udp:close() end
    if hud then pcall(hud.save); pcall(hud.release) end
end)

ashita.events.register('d3d_present', 'vanasync_tick', function()
    if not udp then return end
    local now = socket.gettime()

    -- Read every reply waiting: {"own":true|false} (0.4.0: and "ack" / "hud" for the icon)
    while true do
        local data = udp:receive()
        if not data then break end
        last_reply = now
        own = data:find('"own":%s*true') ~= nil
        replaces = data:find('"battle":%s*true') ~= nil       -- (0.6.0)
        if note_seen == nil or data:find('"note"', 1, true) then take_note(data) end   -- (0.7.0)
        if hud then pcall(hud.onReply, data, now) end
    end

    if now - venture_checked >= 1.0 then
        venture_checked = now
        local ok, open = pcall(venture_window_open)
        venture_open = ok and open == true
    end

    -- (0.6.0) the fight is looked at every frame (the monster list ten times a second), and a change goes out at once
    -- instead of at the next snapshot. Logged out or between zones: no fight carries over.
    if not in_world() then
        battle_on, threat_gone = false, nil
        forget_fight()
        if boss then boss.reset() end
    end
    local due = now - last_send >= SEND_EVERY
    local ok, state = pcall(snapshot)
    local boss_now = boss and boss.signature() or ''       -- (0.8.0) a change of the boss fight goes out at once too
    if ok and (due or state.battle ~= sent_battle or boss_now ~= sent_boss) then
        if boss_now ~= sent_boss then
            burst_until = now + BURST
            if settings.debug then msg(('%s boss: %s'):format(os.date('%H:%M:%S'), boss_now ~= '' and boss_now or 'none')) end
            sent_boss = boss_now
        end
        last_send = now
        udp:send(encode(state, ask_open > 0))
        if ask_open > 0 then ask_open = ask_open - 1 end
        if was_engaged ~= nil and state.battle ~= was_engaged then burst_until = now + BURST end
        if state.battle and sent_battle == false and replaces and not hold and now - last_reply < OWNER_TIMEOUT then
            premute_until = now + PREMUTE          -- quiet the game's own battle intro while VanaSync's starts
            set_music_volume(SILENT, 0, true)
            if settings.debug then msg('battle: game music quieted for VanaSync') end
        end
        if not state.battle then premute_until = 0 end
        -- (0.8.0) this boss keeps the game's own music: do not leave the fight silent for the rest of PREMUTE
        if boss_now ~= '' and not replaces then premute_until = 0 end
        was_engaged = state.battle
        sent_battle = state.battle
    end

    if hud then
        hud.boss = boss and boss.current() or nil
        local player = GetPlayerEntity()
        pcall(hud.draw, now, player and player.Status or 0, in_world())
    end

    if (own or now < premute_until) and not hold and now - last_reply < OWNER_TIMEOUT then
        gave_at = nil
        if volume ~= SILENT then
            set_music_volume(SILENT)
        elseif now - last_ask >= (now < burst_until and BURST_EVERY or REPEAT) then
            set_music_volume(SILENT, 0, true)
        end
    else
        give_back()
        if gave_at ~= nil and volume == FULL then
            if now - gave_at > GIVE_BACK_FOR then
                gave_at = nil
            elseif now - last_ask >= REPEAT then
                set_music_volume(FULL, 0, true)
            end
        end
    end
end)

-- After zoning the client restarts its music; ask again for the level we want.
-- (0.2.0) and its login state says whether this zone-in is into a Mog House (byte 0x80: 1 "my room", 5 "my room after
-- leaving the game"; 2 is the open world). Upstairs, visiting and every town's Mog House come the same way.
ashita.events.register('packet_in', 'vanasync_zone', function(e)
    if e.id == 0x0028 then                                       -- (0.9.0) someone did something
        pcall(on_action, e.data, socket.gettime())
    elseif e.id == 0x000A then
        volume = nil; gave_at = nil
        battle_on, threat_gone, premute_until = false, nil, 0    -- (0.6.0) a new zone: no fight carries over
        forget_fight()
        if boss then boss.reset() end
        local data = e.data
        local state = type(data) == 'string' and #data > 0x80 and data:byte(0x80 + 1) or nil
        mog = state == 1 or state == 5
        if hud then pcall(hud.zoneIn, socket.gettime()) end     -- (0.7.0) a Now Playing note once the music settles
        if settings.debug then msg(('zone-in: Mog House %s'):format(mog and 'yes' or 'no')) end
    end
end)

ashita.events.register('command', 'vanasync_command', function(e)
    local args = e.command:args()
    local name = #args > 0 and args[1]:lower() or ''
    if name ~= '/vanasync' and name ~= '/vsync' then return end
    e.blocked = true
    local sub = (args[2] or 'status'):lower()
    if sub == 'restore' then
        hold = not hold
        if hold then
            give_back(0)
            msg('Game music kept on. /vanasync restore again lets VanaSync take over.')
        else
            msg('VanaSync may take over the music again.')
        end
    elseif sub == 'hud' or sub == 'icon' then
        if hud then hud.command((args[3] or ''):lower()) else msg('The in-game icon needs Ashita with ImGui.') end
    elseif sub == 'open' or sub == 'show' then
        if socket.gettime() - last_reply < OWNER_TIMEOUT then
            ask_open = OPEN_SNAPSHOTS
            if hud then hud.request('open') end     -- (0.4.0) the same "show and bring forward" as the icon
            msg('Opening the VanaSync player. Give it a few seconds.')
        else
            msg('VanaSync is not running. It starts with the world while this add-on is switched on in the launcher.')
        end
    elseif sub == 'battle' then
        local what = (args[3] or ''):lower()
        if what == 'aggro' then
            settings.aggro = not settings.aggro
            msg(settings.aggro and 'Battle music starts when you draw, or with the first hostile action by or against your party.'
                or 'Battle music starts only when you draw on a monster.')
        elseif what == 'exit' and tonumber(args[4]) then
            settings.exit = math.max(0, math.min(5, tonumber(args[4])))
            msg(('Battle music ends %.1f s after the last threat.'):format(settings.exit))
        else
            local ok, state = pcall(snapshot)
            msg(('Battle %s; threat %s; engaged %s; last fight started by: %s; hostile actions start music: %s; exit %.1f s.'):format(
                ok and tostring(state.battle) or '?', ok and tostring(state.threat) or '?',
                ok and tostring(state.engaged) or '?', started_by, settings.aggro and 'on' or 'off', settings.exit))
        end
    elseif sub == 'boss' then
        local fight = boss and boss.current()
        if fight then
            msg(('%s: part %d of %d, %s, HP %s, id %d.'):format(fight.name, fight.phase, fight.parts, fight.state,
                fight.hp and (fight.hp .. '%') or 'not known', fight.id))
        else
            msg('No registered boss fight now.')
        end
    elseif sub == 'fade' and tonumber(args[3]) then
        settings.fade = tonumber(args[3])
        msg(('Fade time %d.'):format(settings.fade))
    elseif sub == 'debug' then
        settings.debug = not settings.debug
        msg('Debug ' .. (settings.debug and 'on' or 'off') .. '.')
    else
        local connected = socket.gettime() - last_reply < OWNER_TIMEOUT
        local ok, state = pcall(snapshot)
        local where = ok and ((state.mog and 'in a Mog House') or (state.fishing and 'fishing')
            or (state.mount and 'riding') or (state.venture and 'Ventures window open') or nil)
        msg(('Player %s; %s%s.'):format(connected and 'connected' or 'not connected',
            own and 'VanaSync is playing (game music faded)' or 'game music playing',
            where and ('; ' .. where) or ''))
    end
end)
