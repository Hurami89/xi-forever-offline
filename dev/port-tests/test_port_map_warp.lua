-- luajit dev/port-tests/test_port_map_warp.lua (kit root).
-- Simulate stale entity indices while the map is open. No game memory, graphics or network.
package.path = 'addons-src/Port/?.lua'
local reads, floors, messages, checks = 0, 0, 0, 0
local function check(ok, label)
    assert(ok, label)
    checks = checks + 1
end
local flag, login, here, index = 0, 2, 100, 24
local memberId, entityId, positionReads = 1042, 1042, 0
local player = {
    GetIsZoning = function() return flag end,
    GetLoginStatus = function() return login end,
}
local party = {
    GetMemberServerId = function() return memberId end,
    GetMemberTargetIndex = function() return index end,
    GetMemberZone = function() return here end,
}
local function position() positionReads = positionReads + 1; return 1 end
local entity = {
    GetServerId = function() return entityId end,
    GetLocalPositionX = position, GetLocalPositionY = position,
    GetLocalPositionZ = position, GetLocalPositionYaw = position,
}
local mm = {
    GetPlayer = function() return player end,
    GetParty = function() return party end,
    GetEntity = function() reads = reads + 1; return entity end,
}
AshitaCore = { GetMemoryManager = function() return mm end }
package.loaded.imgui = { TextDisabled = function() messages = messages + 1 end }
local zone, maps, view = require('port.zone'), require('port.maps'), require('port.ui.mapview')
-- This is a native client call in production. Count it without calling any native code here.
maps.playerFloor = function() floors = floors + 1; return 1 end
maps.floorOf = function(_, floor) return floor end
maps.project = function() return 100, 100 end
view.init({zone = zone, maps = maps})
zone.tick(0)
view.showPlayer()
check(reads == 1 and floors == 1 and view.view().zone == 100, 'ready map shows player')
local function held(label)
    local r, f, m = reads, floors, messages
    view.view().press = { x = 2 }
    view.showPlayer() -- /port map
    check(reads == r and floors == f, label .. ' command accessed player')
    check(view.draw({}) == nil and messages == m + 1, label .. ' should show loading state')
    check(view.view().press == nil, label .. ' kept an old click')
    check(reads == r and floors == f, label .. ' map accessed player')
end
zone.onPacket({id = 0x000B}, 25)
held('leave before the flag rises')
flag = true
zone.tick(100)
held('zoning')
zone.onPacket({id = 0x000A}, 200)
flag, here = false, 101
zone.tick(300)
zone.tick(14000)
held('inventory not ready')
zone.onPacket({id = 0x001D, data = string.rep('\0', 4) .. string.char(1)}, 15000)
zone.tick(15900)
held('settling')
zone.tick(16100)
view.showPlayer()
check(reads == 2 and floors == 2 and view.view().zone == 101, 'new zone resumes map')
-- The flag can change between zone polls. The player accessor must also check it.
for _, v in ipairs({true, 1}) do
    flag = v
    check(maps.player() == nil and reads == 2, 'live zoning flag')
end
flag, login = 0, 0
check(maps.player() == nil and reads == 2, 'logged out with stale party index')
login, index = 2, 0
check(maps.player() == nil and reads == 2, 'no entity')
index = 24
check(maps.player() == 1 and reads == 3, 'entity usable again')
-- A second trip begins before the first arrival settles. The old inventory
-- completion must not re-enable player or map lookup at the new destination.
zone.onPacket({id = 0x000B}, 17000)
zone.onPacket({id = 0x000A}, 17100)
here = 102
zone.tick(17200)
zone.onPacket({id = 0x001D, data = string.rep('\0', 4) .. string.char(1)}, 17300)
zone.onPacket({id = 0x000B}, 17400)
zone.tick(20900)
held('second leave during settle')
zone.onPacket({id = 0x000A}, 21000)
here = 103
zone.tick(21200)
zone.tick(26000)
held('second inventory not ready')
zone.onPacket({id = 0x001D, data = string.rep('\0', 4) .. string.char(1)}, 26100)
zone.tick(27200)
view.showPlayer()
check(reads == 4 and floors == 3 and view.view().zone == 103, 'second arrival resumes map')
-- The client may still have a party row while replacing its entity table.
-- Never forward an out-of-bounds index, or use another entity's position.
local r, f, p = reads, floors, positionReads
for _, bad in ipairs({ 0xFFFF, 0x900, -1, 0, 1.5, 0/0, math.huge }) do
    index = bad
    view.showPlayer()
    check(reads == r and floors == f, 'invalid index reached the entity table: ' .. tostring(bad))
end
index, memberId = 24, 0
view.showPlayer()
check(reads == r and floors == f, 'stale party member during logout')
memberId, entityId = 1042, 1099
view.showPlayer()
check(positionReads == p and floors == f, 'another entity reused the player index')
entityId, here = memberId, 104
view.showPlayer()
check(positionReads == p and floors == f, 'party zone changed before next poll')
here, index = 103, 0x8FF
view.showPlayer()
check(positionReads == p + 4 and floors == f + 1, 'last valid index works after recovery')
-- Position fields can be incomplete while a valid entity is being rebuilt.
-- No unusable point may reach either the native floor query or projection.
local before = floors
maps.project = function(_, _, x, y) return x / 5, -y / 5 end
for _, key in ipairs({'GetLocalPositionY', 'GetLocalPositionZ', 'GetLocalPositionX'}) do
    for _, bad in ipairs({ false, 0/0, math.huge, -math.huge }) do
        entity[key] = function() return bad or nil end
        local ok = pcall(view.showPlayer)
        check(ok and floors == before, 'invalid ' .. key .. ' reached the map: ' .. tostring(bad))
    end
    entity[key] = position
end
entity.GetLocalPositionYaw = function() return 0/0 end
local x, y, h, yaw = maps.player(here)
check(x == 1 and y == 1 and h == 1 and (yaw == nil or yaw == 0), 'invalid heading cannot reach drawing')
entity.GetLocalPositionYaw = position
view.showPlayer()
check(floors == before + 1, 'normal position resumes after incomplete update')
print('Port map warp checks passed: ' .. checks)
