-- luajit dev/duo-tests/test_autobox_pup.lua addons-src
-- Puppetmaster (2026-12-29, UnNamedKiller): Deploy and the maneuvers are job abilities in the server's list (0x0AC),
-- blood pacts and Ready are pet moves (from 512). And the maneuver rules' heat check is there.
local root = assert(arg[1], 'expected addons-src')
addon, GAMBITS_TEST = {}, true
ashita = { events = { register = function() end } }
package.loaded.common, package.loaded.bit, package.loaded.imgui = true, package.loaded.bit or {}, {}
local G = assert(loadfile(root .. '/autobox/autobox.lua'))()
local E, S = G._test.E, G._test.S
local passed = 0
local function check(ok, label) assert(ok, label); passed = passed + 1 end

-- the list as the server sends it: 4 bytes of header, then weapon skills, job abilities, pet moves and traits
local bits = {}
local function set(block, id) local at = 4 + block * 64 + math.floor(id / 8); bits[at] = (bits[at] or 0) + 2 ^ (id % 8) end
set(1, 138); set(1, 141)          -- Deploy, Light or Fire Maneuver
set(2, 0)                         -- Healing Ruby (512)
local out = {}
for i = 0, 0xE3 do out[#out + 1] = string.char(bits[i] or 0) end
check(E.availability_packet(table.concat(out)), 'the list is read')
local ctx = { player = { HasAbilityData = function() return true end }, settings = { PetCommandIdOffset = 0, AbilityIdOffset = 0, MPReserve = 10 } }
E.ability_level_allowed = function() return true end
local function known(id) return E.ability_known(ctx, { Id = id, Name = { 'x' } }, 'pet') end
check(known(512 + 138), 'Deploy is known'); check(known(512 + 141), 'a maneuver is known')
check(not known(512 + 142), 'a maneuver that is not learned is not')
check(known(1024), 'Healing Ruby is known (a pet move)'); check(not known(1025), 'the next pact is not')
check(not known(512), 'a pet move does not make job ability 0 known')

-- the check the PUP sheet's maneuver rules ask for
local buffs = {}
E.hasbuff = function(_, name) return buffs[name] end
local me = { self = {} }
check(E.provider('ManeuverHeatSafe', me) ~= true, 'unknown status: wait')
buffs.Overload = false; check(E.provider('ManeuverHeatSafe', me) == true, 'not overloaded: go')
buffs.Overload = true; check(E.provider('ManeuverHeatSafe', me) ~= true, 'overloaded: wait')
G.RegisterProvider('ManeuverHeatSafe', function() return false end)
buffs.Overload = false; check(E.provider('ManeuverHeatSafe', me) == false, 'another add-on can put a stricter one in')
local sheet = {}
local rule = E.rule
E.rule = function(a, id, layer, kind, action, target, extra) a[id] = extra or {}; return a[id] end
G.Definitions.PUP(sheet)
check(sheet['maneuver-1'].RequireProvider == 'ManeuverHeatSafe', 'the default sheet asks for it')
print('Autobox puppetmaster: ' .. passed .. ' passed')
