-- luajit dev/port-tests/test_port_zone_sync.lua (kit root). No game or network.
local dir = 'addons-src/Port/port/'
local checks, failed = 0, 0
local function check(ok, label)
    checks = checks + 1
    if not ok then failed = failed + 1; print('FAIL: ' .. label) end
end

local function session()
    local z, c, p = dofile(dir .. 'zone.lua'), dofile(dir .. 'sync.lua'), dofile(dir .. 'fpx.lua')
    local s = { time = 0, flag = 0, zone = 100, sent = 0, warnings = 0 }
    local mm = {
        GetPlayer = function() return { GetIsZoning = function() return s.flag end } end,
        GetParty = function() return { GetMemberZone = function() return s.zone end } end,
    }
    AshitaCore = { GetMemoryManager = function() return mm end }
    p.clock = function() return s.time end
    p.dispatch = function() s.sent = s.sent + 1 end
    p.canSend = function() return not z.inProgress() end
    p.handlers.onSyncState = c.onSyncState
    c.handlers.onReport = function(state) if state == 'timeout' then s.warnings = s.warnings + 1 end end
    c.init(p, { setStatus = function() end }, z)
    z.handlers.onComplete = function(info) c.onZoneComplete(info, s.time) end
    function s.step(t)
        s.time = t
        z.tick(t)
        p.tick(t)
        c.tick(t)
    end
    s.step(0)
    assert(c.request('manual', 0))
    s.step(1)
    s.sync, s.z = c, z
    return s
end

for _, flag in ipairs({ 1, true }) do
    for _, delay in ipairs({ 13000, 18000 }) do
        local s = session()
        s.flag = flag
        s.step(200)
        s.step(11000)
        check(s.z.inProgress(), 'the zoning flag opens the episode')
        check(s.warnings == 0, 'an interrupted sync does not print a false timeout')
        check(not s.sync.status().retryUsed, 'zoning does not spend the one genuine retry')
        if delay > 17000 then
            s.step(16500)
            s.step(17000)
        end
        check(s.sent == 1, 'no automatic sends during the transition')
        local arrived = 200 + delay
        s.zone, s.flag = 101, 0
        s.step(arrived)
        s.step(arrived + 3100)
        s.step(arrived + 3300)
        check(s.sent == 2 and s.sync.status().counts.auto == 1, 'confirmed arrival requests one fresh sync')
        s.step(arrived + 14000)
        check(s.warnings == 1 and s.sync.status().retryUsed, 'a missing reply after arrival is still reported')
    end
end

local s = session()
s.step(10002)
check(s.warnings == 1 and s.sync.status().retryUsed, 'ordinary timeout still visible')
s.step(15200)
s.step(15400)
s.step(26000)
s.step(35000)
check(s.sent == 2 and s.warnings == 2, 'a real outage still uses just one retry')

s = session()
s.flag = 1
s.step(100)
s.step(11100)
s.sync.resetSession()
s.sync.onZoneComplete({ logout = true }, 18000)
check(not s.sync.status().want, 'logout drops interrupted work')

s = session()
s.sync.onZoneComplete({}, 5000)
s.step(11000)
s.step(11300)
check(s.sent == 2 and s.warnings == 0, 'an already pending post-zone refresh supersedes a stale timeout')
-- In Ashita struct.unpack reads the leave type. Standalone LuaJIT has no struct.
local nativeStruct = struct
struct = struct or { unpack = function(fmt, data, at)
    assert(fmt == 'b')
    return string.byte(data, at)
end }
local function packet(s, id, flag, at)
    s.z.onPacket({ id = id, data = string.rep('\0', 4) .. string.char(flag) }, at)
end
local function entered()
    local a = session()
    packet(a, 0x000B, 0, 50)
    packet(a, 0x000A, 0, 100)
    a.zone = 101
    a.step(120)
    return a
end

-- The zoning flag may already be clear while the client still says
-- "Downloading data". Exercise the actual 17–18 s inventory packet delay.
for _, delay in ipairs({ 17000, 18000 }) do
    s = entered()
    s.step(3200)
    s.step(11000)
    packet(s, 0x001D, 0, delay - 1500)
    s.step(delay - 200)
    check(s.sent == 1 and s.z.inProgress() and s.warnings == 0, 'wait for the complete inventory at ' .. delay)
    packet(s, 0x001D, 1, delay)
    s.step(delay + 850)
    check(s.sent == 1 and s.z.inProgress(), 'settle after the complete inventory at ' .. delay)
    s.step(delay + 1100)
    s.step(delay + 1300)
    check(s.sent == 2 and s.sync.status().counts.auto == 1 and s.warnings == 0,
          'one automatic request and no false timeout at ' .. delay)
end

s = entered()
s.step(11000)
packet(s, 0x001D, 1, 13100)
packet(s, 0x001D, 1, 13800) -- an unrelated inventory update
s.step(14150)
check(not s.z.inProgress(), 'inventory changes cannot keep restarting the download settle timer')
s.step(14300)
check(s.sent == 2 and s.warnings == 0, 'one new sync follows the first complete download')

s = entered()
packet(s, 0x001D, 1, 13000)
packet(s, 0x000B, 0, 13200) -- leave again before the first arrival settles
s.step(17000)
s.step(17800)
check(s.z.inProgress() and s.sent == 1, 'the first download cannot release a second departure')
packet(s, 0x000A, 0, 18000)
s.zone = 102
s.step(18100)
packet(s, 0x001D, 0, 19300)
s.step(22000)
check(s.z.inProgress() and s.sent == 1, 'a partial inventory is not ready')
packet(s, 0x001D, 1, 27000)
s.step(28100)
s.step(28300)
check(s.sent == 2 and s.z.status().completed == 1 and s.warnings == 0, 'only the final destination earns a sync')

s = entered()
s.step(16000)
packet(s, 0x000B, 0, 59000)
s.step(60200)
check(s.z.inProgress(), 'a later departure has its own fallback budget')
s.step(119200)
check(not s.z.inProgress() and s.z.status().last.viaFallback, 'the new fallback only releases the wait')
struct = nativeStruct
print(string.format('%d passed, %d failed', checks - failed, failed))
os.exit(failed == 0 and 0 or 1)
