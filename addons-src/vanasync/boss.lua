--[[
    boss.lua (vanasync 0.8.1, J-NULL and NØX's Boss Chronicles pilot v1.3 and v1.4): which registered boss fight this is, read
    only. Two pilots: the Shadow Lord (Throne Room, nation mission 5-2) and Guivre (Kuftal Tunnel).

    A boss is known by its exact server id and nothing else: never by a name, a target, an HP figure or a time. The
    ids are the ones this server's own data gives (data/zones/throne_room/mobs.yaml, data/zones/kuftal_tunnel/mobs.yaml):
      Shadow Lord, first form   17453057, 17453058, 17453059   (one per battlefield area)
      Shadow Lord, second form  17453060, 17453061, 17453062   (the same three areas)
      Guivre                    17490234
    A monster's entity index is the low 12 bits of its id, so only those few entities are looked at: no scan of its own.

    battlefield  The fight starts when the character has the Battlefield status and one of the registered forms stands
                 near by, alive. Nobody has to draw, target or hit anything. It stays the same fight while the status
                 lasts: through stance changes (the same entity), adds, target changes and the cutscene. The first form
                 falling is a gap, never a victory; the second form standing there is part 2. Being in the Throne Room,
                 or in another battlefield there, starts nothing.
    open         The fight starts the way VanaSync's battle music does (vanasync.lua, in_battle): the character is drawn
                 on it, or it fights the party (with /vanasync battle aggro off: only once the character is drawn).
                 Selecting it, walking past it or another party's fight starts nothing. It lasts while that holds.
    Death, a zone change and leaving the game end it at once. Nothing here changes the game.

    update() gives nil, or { key, phase, state, ep, id, hp }: state "active", "gap" (between two forms) or "won" (the
    last form is dead; until the battle music would end). ep: a number of its own for every fight. hp: 0 to 100, or nil
    when it is not known (which is not the same as 0). The HP is only reported: nothing here or in the player acts on it.
]]
local bit = bit or require('bit')
local B = {}

B.BATTLEFIELD = 254          -- the status effect (scripts/enum/effect: BATTLEFIELD)
B.NEAR = 60 * 60             -- a form has to stand this near (squared yalms) to start a battlefield fight
B.WON_HOLD = 1.0           -- (0.8.1) seconds a victory is told at least, so the player never misses one (its fanfare)
B.STATUS_GONE = 1.0          -- seconds without the status before a battlefield fight is over (a refresh is no exit)
B.ZONES = {
    [165] = { key = 'shadow_lord', name = 'Shadow Lord', kind = 'battlefield',
              phases = { { 17453057, 17453058, 17453059 }, { 17453060, 17453061, 17453062 } } },
    [174] = { key = 'guivre', name = 'Guivre', kind = 'open', phases = { { 17490234 } } },
}

local fight, gone_at, over = nil, nil, false
local episode = nil

function B.reset() fight, gone_at, over = nil, nil, false end
function B.current() return fight end

-- the status effects as a set of ids; nil when the game gives no list that can be read
function B.buffs(player)
    local ok, raw = pcall(function() return player:GetBuffs() end)
    if not ok or raw == nil then return nil end
    local ids = {}
    if type(raw) == 'table' then
        for _, v in pairs(raw) do if type(v) == 'number' then ids[v] = true end end
        return ids
    end
    local read = false
    for i = 0, 31 do
        local got, v = pcall(function() return raw[i] end)
        if got and type(v) == 'number' then ids[v] = true; read = true end
    end
    return read and ids or nil
end

-- the registered monster with this id, if the game shows it now: { dead, hp, status, claim, near }
local function look(ent, id)
    local i = bit.band(id, 0xFFF)
    if ent:GetServerId(i) ~= id then return nil end
    if bit.band(ent:GetSpawnFlags(i) or 0, 0x10) == 0 or (ent:GetRenderFlags0(i) or 0) == 0 then return nil end
    local status, hp = ent:GetStatus(i), tonumber(ent:GetHPPercent(i))
    if hp and (hp ~= hp or hp < 0 or hp > 100) then hp = nil end
    local far = ent.GetDistance and tonumber(ent:GetDistance(i)) or nil
    return { index = i, dead = status == 2 or status == 3, hp = hp and math.floor(hp) or nil, status = status,
             claim = ent:GetClaimStatus(i) or 0, near = far == nil or far <= B.NEAR }
end

local function begin(zone, phase, area, id, now)
    episode = ((episode or math.floor(now * 10)) + 1) % 1000000
    fight = { key = zone.key, name = zone.name, parts = #zone.phases, phase = phase, area = area, state = 'active',
              ep = episode, id = id }
    gone_at = nil
end

-- the last form is dead: the fight stays until the battle music would end, so no ordinary theme starts for a second,
-- and WON_HOLD at least: when the battle was over by then (nobody drawn), the victory was never told before 0.8.1
local function finish(c)
    if fight.state ~= 'won' then fight.won_at = c.now end
    fight.state, fight.hp = 'won', nil
    if (not c.battle or c.others) and c.now - fight.won_at >= B.WON_HOLD then fight = nil; over = true end
end

local function battlefield(zone, c)
    local inside = c.buffs ~= nil and c.buffs[B.BATTLEFIELD] == true
    if not inside then
        if not fight then over = false; return end
        gone_at = gone_at or c.now
        if c.now - gone_at >= B.STATUS_GONE then B.reset() end
        return
    end
    gone_at = nil
    if over then return end                          -- won; this visit has no other fight
    local first, last = fight and fight.area or 1, fight and fight.area or #zone.phases[1]
    for phase = #zone.phases, 1, -1 do               -- the later form first: never back to an earlier part
        for area = first, last do
            local id = zone.phases[phase][area]
            local m = look(c.ent, id)
            if m and not m.dead then
                if not fight then
                    if m.near then begin(zone, phase, area, id, c.now); fight.hp = m.hp; return end
                elseif phase >= fight.phase then
                    fight.phase, fight.id, fight.hp, fight.state = phase, id, m.hp, 'active'
                    return
                end
            elseif m and fight and phase == #zone.phases and fight.phase == phase then
                return finish(c)                     -- the last form is really dead (its status, not its HP)
            end
        end
    end
    if fight and fight.state == 'won' then return finish(c) end
    if fight then
        fight.hp = nil                               -- out of sight: not known, which is not 0
        if fight.phase < #zone.phases then fight.state = 'gap' end
    end
end

local function open(zone, c)
    local id = zone.phases[1][1]
    local m = look(c.ent, id)
    if fight and fight.state == 'won' then return finish(c) end
    if m and m.dead then
        if fight then finish(c) end
        return
    end
    over = false
    local on_it = m ~= nil and c.drawn and c.target == m.index
    local party = m ~= nil and m.status == 1 and ((m.claim ~= 0 and c.ids[m.claim] == true) or (c.foe ~= nil and c.foe(m.index)))
    if on_it or party then
        gone_at = nil
        if not fight and (c.drawn or c.aggro) then begin(zone, 1, 1, id, c.now) end
        if fight then fight.hp = m.hp end
    elseif fight then
        fight.hp = m and m.hp or nil
        gone_at = gone_at or c.now
        if c.now - gone_at >= c.exit and (not c.battle or c.others) then fight, gone_at = nil, nil end
    end
end

-- c: now, zone, status (the character's), drawn, target (the index drawn on), battle (as last told), others (another
-- monster still fights the party), ids (the party's server ids), ent (the entity list), buffs, aggro, exit
function B.update(c)
    local zone = B.ZONES[c.zone]
    if not zone or c.status == 2 or c.status == 3 then
        if fight or over then B.reset() end
        return nil
    end
    if fight and fight.key ~= zone.key then B.reset() end
    if zone.kind == 'battlefield' then battlefield(zone, c) else open(zone, c) end
    return fight
end

-- the optional part of the snapshot ('' outside a registered fight: the snapshot is then exactly the older one)
function B.encode()
    if not fight then return '' end
    return (',"boss":{"key":"%s","phase":%d,"state":"%s","ep":%d,"id":%d,"hp":%s}'):format(fight.key, fight.phase,
        fight.state, fight.ep, fight.id, fight.hp and ('%d'):format(fight.hp) or 'null')
end

-- what has to be told at once when it changes (the HP waits for the next snapshot)
function B.signature()
    return fight and ('%s/%d/%s/%d'):format(fight.key, fight.phase, fight.state, fight.ep) or ''
end

return B
