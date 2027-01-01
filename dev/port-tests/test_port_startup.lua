-- luajit dev/port-tests/test_port_startup.lua (kit root). Stub only host APIs.
package.path = 'addons-src/Port/?.lua'
local handlers, output = {}, {}
addon = {}
ashita = {
    events = { register = function(_, key, fn) handlers[key] = fn end },
    fs = { get_directory = function() return {} end },
    time = { clock = function() return 0 end },
}
AshitaCore = { GetInstallPath = function() return 'mock' end }
package.loaded.common = true
package.loaded.imgui = {}
T = function(t) return t end
local function message(value) return value end
package.loaded.chat = {
    header = function() return { append = function(_, text) output[#output + 1] = text; return text end } end,
    success = message, warning = message, error = message, message = message,
}
package.loaded.settings = {
    logged_in = false,
    load = function(defaults, alias) assert(alias == 'port'); return defaults end,
    register = function(alias, key, fn) assert(alias == 'port' and type(fn) == 'function') end,
}
dofile('addons-src/Port/Port.lua')
assert(require('port.catalog').loaded(), 'catalog failed to load')
for _, name in ipairs({'load', 'command', 'packet_in', 'present', 'unload'}) do
    assert(handlers['port_' .. name], 'missing handler ' .. name)
end
handlers.port_load()
assert(output[1] and output[1]:find('Port ' .. addon.version .. ' loaded', 1, true))
local window = require('port.ui.window')
window.open('map')
assert(window.isOpen())
handlers.port_unload()
assert(not window.isOpen())
print('Port startup, map open and unload passed with host stubs')
