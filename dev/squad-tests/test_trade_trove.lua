-- Run from the kit root with LuaJIT: test_trade_trove.lua <server root>
-- The server protocol is real. Its C++ item operations and the game client are stand-ins.
local root = 'addons-src/squadtrade/'
local function read(path)
    local file = assert(io.open(path, 'rb'))
    local data = file:read('*a')
    file:close()
    return (data:gsub('\r\n', '\n'))
end

local protocol = read(root .. 'trove_protocol.lua')
assert(protocol == read('addons-src/XITrove/protocol.lua'), 'Trove protocols differ')
local P = assert(loadstring(protocol))()
local trade = dofile(root .. 'trove.lua')
local server = assert(arg[1], 'pass the server root as argument 1')
local world = { scope = '0123456789abcdef' }
local backend = setmetatable({}, { __index = _G })
backend._G = backend
function backend.XiTroveScope() return world.scope end
function backend.XiTroveInfo()
    if world.disabled then return { ok = false, code = 'disabled' } end
    return { ok = true, used = world.size, capacity = 900, rev = 1, canTransfer = true }
end

function backend.XiTrovePage(_, after, count)
    local rows = {}
    for i = after + 1, math.min(after + count, world.size) do
        rows[#rows + 1] = { id = i, itemId = world.item, qty = 1 }
    end
    return { ok = true, rev = 1, rows = rows, more = after + #rows < world.size }
end

function backend.XiTroveTake(_, scope, id, row, item, qty)
    assert(row == 1 and item == world.item and qty == 1)
    world.takes = world.takes + 1
    if scope ~= world.scope then return { ok = false, code = 'epoch' } end
    if world.invFull then return { ok = false, code = 'invfull' } end
    world.held = item
    return { ok = true, row = row, slot = 4, qty = qty, rev = 2 }
end

function backend.XiTroveInvSlot(_, slot)
    assert(slot == 4)
    return { ok = true, slot = slot, itemId = world.held, qty = 1, stackSize = 1, fp = 'cafecafecafecafe' }
end

function backend.XiTrovePut(_, scope, id, slot, item, qty, fp)
    assert(scope == world.scope and slot == 4 and item == world.held and qty == 1 and fp == 'cafecafecafecafe')
    world.puts = world.puts + 1
    if world.full then return { ok = false, code = 'full' } end
    world.held = nil
    return { ok = true, row = 2, slot = 4, qty = qty, rev = 3 }
end

function backend.XiTroveVoid(_, scope, id)
    assert(scope == world.scope and id == world.lost)
    world.voids = world.voids + 1
    return { ok = true, voided = world.cancelled }
end

local X = setfenv(assert(loadfile(server .. '/modules/custom/lua/xitrove.lua')), backend)()
local function stepWire(trove, now, lost)
    local line = trove.next(now, true)
    if not line then return end
    local body = assert(line:match('^!trove (.*)'))
    local op = assert(body:match('^2 %w+ (%w+)'))
    if op == 'rows' then world.pages = world.pages + 1 end
    if op == lost then
        world.lost = assert(body:match('^2 %w+ %w+ %w+ ([^ ]+)'))
        if world.cancelled then return end
    end
    X.handle({}, body, function(reply)
        if op ~= lost then
            if world.mismatch and op == 'take' then
                reply = reply:gsub('ok|take|[^|]+|', 'ok|take|other|')
            end
            assert(trove.line(reply, now), reply)
        end
    end)
end

local function load(trove, count, item)
    world = { scope = '0123456789abcdef', size = count, item = item or 100, pages = 0, takes = 0, puts = 0, voids = 0 }
    trove.refresh()
    for t = 1, 8 do stepWire(trove, t) end
    assert(trove.status == 'ready' and #trove.rows == count, tostring(trove.message))
end

local t = trade.new(P, 1)
load(t, 450)
assert(world.pages == 3 and t.rows[450].id == 450)
world.disabled = true
t.refresh()
stepWire(t, 10)
assert(t.status == 'error' and #t.rows == 0)
print('PASS 450 rows in 3 pages and disabled Trove')

load(t, 1)
local done
assert(t.take(t.rows[1], 1, function(ok) done = ok end))
world.cancelled = true
stepWire(t, 10, 'take')
t.tick(22)
stepWire(t, 23)
assert(done == false and world.voids == 1 and not world.held and not t.next(26, true))
print('PASS lost withdrawal cancelled once')

load(t, 1)
done = nil
assert(t.take(t.rows[1], 1, function(ok) done = ok end))
world.scope = 'aaaaaaaaaaaaaaaa'
stepWire(t, 10)
stepWire(t, 11)
stepWire(t, 12)
assert(done == false and world.takes == 1 and not world.held, 'retried a withdrawal in another world')
print('PASS no replay after a world or character change')

load(t, 1)
local stale = t.rows[1]
world.scope = 'bbbbbbbbbbbbbbbb'
t.refresh()
stepWire(t, 10)
stepWire(t, 11)
done = nil
assert(t.take(stale, 1, function(ok) done = ok end))
stepWire(t, 12)
assert(done == false and world.takes == 0)
print('PASS cached rows remain tied to their original world')

load(t, 1)
done = nil
assert(t.take(t.rows[1], 1, function(ok) done = ok end))
world.mismatch = true
stepWire(t, 10)
assert(done == nil, 'a different request completed the transfer')
t.reset()
assert(not t.next(12, true))
print('PASS unrelated reply and character reset')

local inv = {}
function inv:GetContainerCountMax(bag) return bag == 0 and 80 or 0 end
function inv:GetContainerItem(bag, slot)
    if slot == 4 and world.held then return { Id = world.held, Count = 1 } end
end

local resources = {}
function resources:GetItemById(id)
    return { Name = { id == 4720 and 'Scroll of Flash' or 'Katana' }, Slots = id == 4720 and 0 or 1, Level = 1 }
end
function resources:GetSpellById(id)
    if id == 112 then return { Name = { 'Flash' }, Type = 1, LevelRequired = { [8] = 37 } } end
end

local function give(opts)
    local now = 20
    local env = setmetatable({
        addon = {}, io = {}, require = function(name)
            if name == 'common' then return true end
            if name == 'trove_protocol' then return P end
            if name == 'trove' then return trade end
            if name == 'server_spells' then return dofile(root .. 'server_spells.lua') end
            error(name)
        end,
        ashita = { events = { register = function() end }, time = { get_tick64 = function() return now * 1000 end } },
        AshitaCore = {
            GetResourceManager = function() return resources end,
            GetMemoryManager = function() return { GetInventory = function()
                if not world.noInventory then return inv end
            end } end,
            GetChatManager = function() return { QueueCommand = function(_, _, text)
                world.sent = text
            end } end,
        }
    }, { __index = _G })
    local src = read(root .. 'squadtrade.lua') .. '\nreturn S,scan,queueItem,queueScroll,step,onReply'
    local S, scan, enqueue, scroll, step, reply = setfenv(assert(loadstring(src)), env)()
    load(S.trove, 1, opts.scroll and 4720 or 100)
    if opts.held then world.held = world.item end
    world.full, world.invFull = opts.full, opts.invFull
    scan()
    if opts.scroll then
        assert(scroll(S.scrolls.flash))
    else
        for _, item in ipairs(S.items) do
            if item.row then assert(enqueue(item)) end
        end
    end
    assert(#S.queue == 1)
    world.noInventory = opts.noInventory
    for i = 1, 24 do
        now = now + 3
        step(now)
        S.trove.tick(now)
        stepWire(S.trove, now, opts.lost)
        if S.cur and S.cur.state == 'giveWait' and not S.cur.reply then
            assert(world.sent == '/say !squad give ' .. world.item)
            assert(reply(opts.reply, now))
            if S.cur.reply == 'took' then world.held = nil end
            if opts.replaced then world.held = 101 end
        end
        if not S.cur then break end
    end
    assert(not S.cur and not next(S.queued), 'work queue stuck')
    return S
end

local kept = 'Your squad gets its own Katana and you keep yours. Every squad mate can wear it now.'
local took = 'You give Katana to your squad. Every squad mate can wear it now.'
local refused = 'Your squad already has Katana. Every mate can wear it.'
local S = give({ reply = kept })
assert(world.takes == 1 and world.puts == 1 and not world.held and S.trove.rows[1].id == 2)
give({ reply = refused })
assert(world.puts == 1 and not world.held)
give({ reply = took })
assert(world.takes == 1 and world.puts == 0 and not world.held)
give({ reply = kept, held = true })
assert(world.takes == 0 and world.puts == 0 and world.held == 100)
give({ invFull = true })
assert(world.takes == 1 and not world.sent and world.puts == 0)
give({ noInventory = true })
assert(world.takes == 0 and not world.sent and world.puts == 0)
give({ reply = refused, full = true })
assert(world.puts == 1 and world.held == 100)
give({ reply = kept, replaced = true })
assert(world.puts == 0 and world.held == 101)
give({ reply = kept, lost = 'put' })
assert(world.puts == 1 and world.voids == 1 and not world.held)
S = give({ reply = 'Your squad learns Flash. Every mate whose job and level fit', scroll = true })
assert(S.learned.flash and world.takes == 1 and world.puts == 0 and not world.held)
print('PASS gear and scroll queue, kept/refused/used pieces, carried copy, both full cases, swapped slot and lost deposit')
