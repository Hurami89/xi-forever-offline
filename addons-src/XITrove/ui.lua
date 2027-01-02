--[[
XITrove window contents (drawn inside the window XITrove.lua opens, with theme.lua's colours already pushed).
Everything it shows comes from client.lua's state and from the game's own inventory; every action is a call into
client.lua. Nothing here decides whether a transfer is allowed: buttons are disabled from the server's answers, and the
server checks every request again.

  ui.init({ imgui, theme, client, protocol, view, xifo (xifo_ui), inventory = { max, get }, item_name = function(id),
            item = function(id), icon = function(id) -> texture or nil (optional), prefs = table (optional),
            on_prefs = function() (optional: prefs changed), on_theme = function(name) (optional),
            own_button = function() -> bool, on_own_button = function(on) (optional, 0.6.0: the "Own button" tick) })
  ui.draw()

(1.1) Both lists can be searched by name, filtered by the game's item categories and sorted; equal plain stacks are
shown as ONE line with the sum of their quantities and can be opened to see each stack. That is display only: a
deposit or a withdrawal is always for ONE stack (one bag slot, one trove row), exactly as before. The trove list is the
WHOLE trove (client.lua reads it page after page), so a search or a sort is never about one page only; while it is
still being read, the list says so.

(0.5.1, DD1) Drag & drop: a row dragged onto the other list is stored or taken out, a stored row dropped on a place of
the strip below the lists is moved there, and a double-click sends the whole stack to the other side. Every drop calls
the same client functions as the buttons (see "drag & drop" below).
]]

local U = {}
local A = {}

-- what the player has typed and chosen in the two lists (search text is not kept between sessions; the rest is, in
-- A.prefs when XITrove.lua gives one)
local L = {
    inv = { search = { '' }, expanded = {} },
    trove = { search = { '' }, expanded = {} },
    craft = { search = { '' } },
}
U.lists = L

function U.init(api)
    A = api or {}
    A.prefs = A.prefs or {}
    if A.recipes_ui ~= nil then
        A.recipe_view = A.recipes_ui.new(U.helpers()) -- (0.8.0)
    end
end

local function g()
    return A.imgui
end

local function c()
    return A.theme.colors
end

local function s(px)
    return A.theme.s(px)
end

local function colored(color, text)
    if g().TextColored then
        g().TextColored(color, text)
    else
        g().Text(text)
    end
end

local function wrapped(color, text)
    if not g().TextWrapped then
        colored(color, text)
        return
    end

    -- (TextWrapped reads its text as a format in Ashita: a '%' in an item name must not be one)
    local safe = string.gsub(tostring(text or ''), '%%', '%%%%')
    A.theme.with_colors(g(), { { 'ImGuiCol_Text', color } }, function() g().TextWrapped(safe) end)
end

local function same(spacing)
    g().SameLine(0, spacing or s(6))
end

local function avail()
    local a, b = g().GetContentRegionAvail()
    if type(a) == 'table' then
        return tonumber(a[1] or a.x) or s(600), tonumber(a[2] or a.y) or s(400)
    end

    return tonumber(a) or s(600), tonumber(b) or s(400)
end

-- runs fn between Begin... and End...; the End always runs (ImGui's stacks must stay balanced after an error)
local function scoped(close, fn)
    local ok, err = pcall(fn)
    close()
    if not ok then
        error(err, 0)
    end
end

local function child(id, size, fn)
    local shown = g().BeginChild(id, size, rawget(_G, 'ImGuiChildFlags_Borders') or 1)
    scoped(function() g().EndChild() end, function()
        if shown then
            fn()
        end
    end)
end

local function text_size(text)
    if g().CalcTextSize then
        local ok, a, b = pcall(g().CalcTextSize, text)
        if ok then
            if type(a) == 'table' then
                a, b = a[1] or a.x, a[2] or a.y
            end

            if tonumber(a) and tonumber(a) > 0 then
                return tonumber(a), tonumber(b) or s(14)
            end
        end
    end

    return #text * s(7), s(14)
end

-- a button that is inert (and looks it) when `enabled` is false
local function button(label, enabled, colors, w)
    local clicked = false
    if w ~= nil then
        -- (0.6.1, owner: "Store everythi") never narrower than its own text: a larger font or another theme cut it off
        local shown = string.match(label, '^(.-)##') or label
        w = math.max(w, math.ceil(text_size(shown) + s(12))) -- (the same room the search's x is given)
    end
    local disable = (not enabled) and g().BeginDisabled ~= nil
    if disable then
        g().BeginDisabled(true)
    end

    scoped(function()
        if disable then
            g().EndDisabled()
        end
    end, function()
        A.theme.with_colors(g(), colors or {}, function()
            clicked = g().Button(label, { w or 0, 0 }) == true
        end)
    end)

    return clicked and enabled
end

local function primary()
    local t = A.theme.times
    return { { 'ImGuiCol_Button', c().goGold }, { 'ImGuiCol_ButtonHovered', t(c().goGold, 1.15) },
             { 'ImGuiCol_ButtonActive', t(c().goGold, 1.25) }, { 'ImGuiCol_Text', c().goText } }
end

-- the game's own name of an item, or nil when its files do not describe it (XITrove.lua item_name)
local function game_name(id)
    local ok, text = pcall(A.item_name, id)
    return (ok and type(text) == 'string' and text ~= '') and text or nil
end

-- (2026-12-21, Jaymz on Discord: "Trove - blank custom items") for an item the game's files do not describe: what the
-- server calls it, { name, cat }, or nil (not known yet: the client asks the server for it)
local function server_item(id)
    if A.client == nil or A.client.server_item == nil then
        return nil
    end

    local ok, known = pcall(A.client.server_item, id)
    return ok and type(known) == 'table' and known or nil
end

local function name_of(id)
    local text = game_name(id)
    if text ~= nil then
        return text
    end

    local known = server_item(id)
    return (known and known.name) or ('Item ' .. tostring(id))
end

local function resource(id)
    local ok, res = pcall(A.item, id)
    -- (the game hands its item resources out as userdata, not as Lua tables: anything that can hold fields is one)
    local kind = type(res)
    return (ok and (kind == 'table' or kind == 'userdata' or kind == 'cdata')) and res or nil
end

-- a tooltip that never reads its text as a format
local function tip(text)
    if text == nil or not (g().IsItemHovered and g().IsItemHovered()) then
        return
    end

    if A.xifo and A.xifo.tooltip then
        A.xifo.tooltip(g(), text)
    elseif g().SetTooltip then
        g().SetTooltip((string.gsub(tostring(text), '%%', '%%%%')))
    end
end

-- (0.8.6) the tooltip of an item under the mouse: its name, what the game says about it (view.lua describe), then `note`
-- (what this window has to say about the stack). ids: one item id or a list of them; none: the note alone. Read only while
-- the mouse is on it. Nothing during a drag: the picture that follows the mouse is a tooltip too.
local function item_tip(ids, note)
    if U.drag ~= nil or not (g().IsItemHovered and g().IsItemHovered()) then
        return
    end

    ids = type(ids) == 'table' and ids or { ids }
    local lines = {}
    for i, id in ipairs(ids) do
        lines[#lines + 1] = { color = c().gold, text = name_of(id), gap = i > 1 }
        -- (the game's record of an item it does not name says nothing true about it)
        for _, one in ipairs(game_name(id) ~= nil and A.view.describe and A.view.describe(resource(id)) or {}) do
            lines[#lines + 1] = { color = one.role == 'help' and c().text or c().secondary, text = one.text }
        end
    end

    if note ~= nil then
        lines[#lines + 1] = { color = c().muted, text = note, gap = #lines > 0 }
    end

    if #lines == 0 then
        return
    end

    if not (g().BeginTooltip and g().EndTooltip and g().TextUnformatted) then
        local plain = {}
        for i, one in ipairs(lines) do
            plain[i] = one.text
        end

        tip(table.concat(plain, '\n'))
        return
    end

    if g().BeginTooltip() == false then
        return
    end

    scoped(function() g().EndTooltip() end, function()
        local wrap = g().PushTextWrapPos ~= nil and g().PopTextWrapPos ~= nil
        if wrap then
            g().PushTextWrapPos(s(340))
        end

        scoped(function()
            if wrap then
                g().PopTextWrapPos()
            end
        end, function()
            for _, one in ipairs(lines) do
                if one.gap and g().Separator then
                    g().Separator()
                end

                -- (TextUnformatted: a '%' in a help text is never read as a format)
                A.theme.with_colors(g(), { { 'ImGuiCol_Text', one.color } }, function() g().TextUnformatted(one.text) end)
            end
        end)
    end)
end

local function category_of(id)
    if game_name(id) == nil then
        local known = server_item(id) -- (the game's record of such an item says nothing true about it)
        return known and known.cat or 'other'
    end

    return A.view.category(resource(id))
end

-- jobs, level and slots of a weapon or armor (nil for anything else): for the gear filter
local function gear_of(id)
    return A.view.gear and A.view.gear(resource(id)) or nil
end

-- the character's main job and its level, or nil while the game does not say
local function my_job()
    if A.player_job == nil then
        return nil
    end

    local ok, job, level = pcall(A.player_job)
    job, level = ok and tonumber(job) or nil, ok and tonumber(level) or nil
    if job == nil or job < 1 or level == nil or level < 1 then
        return nil
    end

    return job, level
end

-- the item's picture, or an empty square of the same size (rows stay aligned with or without one)
local function icon(id, size)
    local shown = false
    if A.icon and g().Image then
        local ok, texture = pcall(A.icon, id)
        if ok and texture ~= nil then
            shown = pcall(g().Image, texture, { size, size })
        end
    end

    if not shown and g().Dummy then
        g().Dummy({ size, size })
    end
end

local function pref(key, fallback)
    local v = A.prefs[key]
    return v ~= nil and v or fallback
end

local function set_pref(key, value)
    if A.prefs[key] ~= value then
        A.prefs[key] = value
        if A.on_prefs then
            pcall(A.on_prefs)
        end
    end
end

-- a drop-down over { { key, label }, ... }; returns the key picked this frame, or nil
local function combo(id, current, options, width)
    if not (g().BeginCombo and g().EndCombo) then
        return nil
    end

    local label = '?'
    for _, o in ipairs(options) do
        if o.key == current then
            label = o.label
        end
    end

    if g().SetNextItemWidth then
        g().SetNextItemWidth(width)
    end

    local picked
    if g().BeginCombo('##' .. id, label) then
        if A.esc then
            A.esc.popup(g()) -- Escape closes the list first
        end

        scoped(function() g().EndCombo() end, function()
            for _, o in ipairs(options) do
                if g().Selectable(o.label .. '##' .. id .. o.key, o.key == current) then
                    picked = o.key
                end
            end
        end)
    end

    return picked
end

local LEVEL = { ok = 'ok', bad = 'bad', warn = 'gold', muted = 'muted', info = 'secondary' }

-- ------------------------------------------------------------------ drag & drop (DD1, 2026-12-07)
-- A row of one list dragged onto the other list does what the buttons do: inventory -> trove (or the bag shown) =
-- select + Deposit, trove (or bag) -> inventory = select + Withdraw; a stored row dropped on a place in the strip that
-- appears below the lists = select + Move. A double-click on a row = the whole stack to the other side. Every drop
-- only calls the client functions the buttons call, so the server, the protocol and every check stay exactly as
-- they are: one transfer at a time, the confirm step, the refusals. Nothing starts a drag while a transfer is being
-- checked or transfers are blocked.
-- The drag is drawn by hand (as XIUI's satchel does it): the press on a row, then IsMouseDragging; the target is found
-- from the mouse position and the rectangles of the two lists and of the strip's places, recorded while they are drawn.
-- An ImGui without the functions this needs simply has no drag & drop (the buttons work as before).
U.drag = nil      -- { side = 'inv' | 'trove', slot | row, id, qty, name, place } while a row is dragged
U.dropMove = nil  -- { sel, to, at }: a dropped Move that waits for the server to describe the stack
U.note = nil      -- { text, at }: what a drop that sent nothing has to say

local DROP_WAIT = 15      -- seconds a dropped Move waits for the server's description
local NOTE_SECS = 5

local zones = { inv = nil, trove = nil, places = {} }

local function clock()
    return os.time()
end

local function can_drag()
    local im = g()
    return im.IsItemActive ~= nil and im.IsMouseDragging ~= nil and im.IsMouseReleased ~= nil and im.GetMousePos ~= nil
        and im.GetWindowPos ~= nil and im.GetWindowSize ~= nil
end

-- two numbers from an ImGui call that gives either a table { x, y } or two numbers
local function pair(fn)
    local ok, a, b = pcall(fn)
    if not ok then
        return nil, nil
    end

    if type(a) == 'table' then
        a, b = a[1] or a.x, a[2] or a.y
    end

    return tonumber(a), tonumber(b)
end

-- the rectangle of the window (child) being drawn now
local function window_rect()
    local x, y = pair(g().GetWindowPos)
    local w, h = pair(g().GetWindowSize)
    if x == nil or w == nil then
        return nil
    end

    return { x, y, x + w, y + h }
end

local function inside(rect, x, y)
    return rect ~= nil and x ~= nil and x >= rect[1] and x <= rect[3] and y >= rect[2] and y <= rect[4]
end

local function note(text)
    U.note = { text = text, at = clock() }
end

-- may a drag begin now? (the same conditions under which a transfer button can be pressed at all)
local function drag_allowed()
    local S = A.client.S
    return S.pending == nil and S.mergeAsk == nil and S.fillAsk == nil and S.confirm == nil and S.allAsk == nil and S.takeAsk == nil and S.sellAsk == nil and S.tossAsk == nil and S.avail == nil and A.client.blocked() == nil
end

local function start_drag(side, stack)
    if U.drag ~= nil or stack == nil or stack.dim or not drag_allowed() then
        return
    end

    if stack.multi then
        -- (0.6.3) the picked stacks, dragged together
        U.drag = { side = side, multi = true, keys = stack.keys, n = stack.n, id = stack.id, name = string.format('%d picked stacks', stack.n),
                   place = A.client.S.bag, src = A.client.S.src or 0 }
    else
        U.drag = { side = side, slot = stack.slot, row = stack.row, id = stack.id, qty = stack.qty, name = stack.name, place = A.client.S.bag,
                   src = A.client.S.src or 0 }
    end
    U.dropMove, U.note = nil, nil
end

-- ------------------------------------------------------------------ picking several stacks (0.6.3)
-- (owner 2026-12-16: "like a spreadsheet: shift click to mark several, ctrl click for separate items, then drag them
-- all") Ctrl+click adds a stack to the picked ones or takes it out again; Shift+click picks every stack from the last
-- one clicked to this one, in the order the list shows now. A closed group line stands for all its stacks. A stack in
-- use (equipped, in the bazaar) cannot be picked. A plain click, Esc, or another bag or place shown ends the picking.
-- Dragging any picked stack drags them all: dropped on the other list, they go over as one run (several stacks per
-- request), through the client's store_picked / withdraw_picked - the same checks as Store all / Withdraw all.
U.pick = { inv = nil, trove = nil } -- per list: { keys = { [stack key] = true }, n, anchor = stack key, at = the bag or place shown }

-- Escape (xifo_escape): ends the picking in both lists; false when nothing was picked
function U.drop_picks()
    local had = U.pick.inv ~= nil or U.pick.trove ~= nil
    U.pick.inv, U.pick.trove = nil, nil
    return had
end

-- the modifier keys held now (Ashita's ImGui: GetIO().KeyCtrl / KeyShift); both false where ImGui does not say
local function mods()
    local im = g()
    if im.GetIO == nil then
        return false, false
    end

    local ok, ctrl, shift = pcall(function()
        local io = im.GetIO()
        return io ~= nil and io.KeyCtrl == true, io ~= nil and io.KeyShift == true
    end)
    if not ok then
        return false, false
    end

    return ctrl, shift
end

-- what a list shows now: the bag on the left, the place on the right (picks are only good for what they were made in)
local function place_of(side)
    local S = A.client.S
    return side == 'inv' and ('src' .. tostring(S.src or 0)) or ('bag' .. tostring(S.bag or 0))
end

-- the picks of a list, or nil (dropped when the list shows another bag or place now)
local function picks(side)
    local p = U.pick[side]
    if p ~= nil and p.at ~= place_of(side) then
        U.pick[side] = nil
        return nil
    end

    return p
end

-- may stacks be picked at all? (the client can move picked stacks, and ImGui says which keys are held)
local function can_pick()
    return A.client.store_picked ~= nil and A.client.withdraw_picked ~= nil and g().GetIO ~= nil
end

local function pick_count(p)
    local n = 0
    for _ in pairs(p.keys) do
        n = n + 1
    end

    p.n = n
    return n
end

-- "3 picked" beside a list's heading while stacks are picked there
local function picked_count(side)
    local p = picks(side)
    if p ~= nil and (p.n or 0) > 0 then
        same()
        colored(c().gold, string.format('%d picked', p.n))
        tip('Drag one of them to move them all. Ctrl+click picks or unpicks one, Shift+click a range; a plain click or Esc ends the picking.')
    end
end

-- picked inventory stacks dropped on the place shown: stored as one run
local function drop_store_picked(d)
    local S = A.client.S
    U.pick.inv = nil
    if (S.src or 0) ~= (d.src or 0) or S.bag ~= d.place then
        note('The lists show another place now. Nothing was sent.')
        return
    end

    local slots = {}
    for key in pairs(d.keys) do
        slots[#slots + 1] = tonumber(string.match(key, '^i(%d+)$'))
    end

    table.sort(slots)
    A.client.store_picked(slots)
end

-- the stored rows among picked keys
local function picked_rows(keys)
    local rows = {}
    for key in pairs(keys) do
        rows[#rows + 1] = tonumber(string.match(key, '^t(%d+)$'))
    end

    table.sort(rows)
    return rows
end

-- picked stored stacks dropped on the inventory: taken out as one run
local function drop_take_picked(d)
    U.pick.trove = nil
    if A.client.S.bag ~= d.place then
        note('The list shows another place now. Nothing was sent.')
        return
    end

    A.client.withdraw_picked(picked_rows(d.keys))
end

-- the inventory (or bag) stack in `slot` is still the one that was dragged (nothing moved it meanwhile), and the left
-- list still shows that bag
local function same_inventory_stack(d)
    local src = d.src or 0
    if (A.client.S.src or 0) ~= src then
        return false
    end

    local ok, item = pcall(A.inventory.get, d.slot, src)
    return ok and type(item) == 'table' and item.id == d.id and (tonumber(item.count) or 0) == d.qty
end

-- inventory -> the place shown: select (unless that very stack is selected: then its quantity field counts) + Deposit
local function drop_deposit(d)
    if not same_inventory_stack(d) then
        note('That stack changed while you dragged it. Nothing was sent.')
        return
    end

    local sel = A.client.S.sel
    if not (sel ~= nil and sel.side == 'inv' and sel.slot == d.slot and (sel.src or 0) == (d.src or 0)) then
        A.client.select_inventory(d.slot)
    end

    A.client.deposit()
end

-- the stored row of the drag, selected (unless it is selected already); false when the list shows another place now
local function select_dragged_row(d)
    local S = A.client.S
    if S.bag ~= d.place or type(d.row) ~= 'table' then
        note('The list shows another place now. Nothing was sent.')
        return false
    end

    local sel = S.sel
    if not (sel ~= nil and sel.side == 'trove' and sel.row == d.row.id) then
        A.client.select_row(d.row)
    end

    return true
end

-- the place shown -> inventory: select + Withdraw
local function drop_withdraw(d)
    if select_dragged_row(d) then
        A.client.withdraw()
    end
end

-- the place shown -> another place: select + Move. When the server has not described the stack yet, the drop waits
-- for that (a few seconds) instead of asking the player to press again.
local function drop_move(d, to)
    if A.client.move == nil or not select_dragged_row(d) then
        return
    end

    local verdict = A.client.check_move(to)
    if verdict == 'ahead' then
        U.dropMove = { sel = A.client.S.sel, to = to, at = clock() }
        return
    end

    A.client.move(to) -- ('ok': sent; anything else: the client says why)
end

-- a dropped Move whose stack has been described meanwhile
local function follow_drop_move()
    local w = U.dropMove
    if w == nil then
        return
    end

    local S = A.client.S
    if S.sel ~= w.sel or S.pending ~= nil or clock() - w.at > DROP_WAIT then
        U.dropMove = nil
        return
    end

    local verdict = A.client.check_move(w.to)
    if verdict ~= 'ahead' then
        U.dropMove = nil
        A.client.move(w.to)
    end
end

-- a double-click on a row: the whole stack to the other side
local function quick(side, stack)
    if stack ~= nil then
        U.note = nil
    end

    if stack == nil or not drag_allowed() then
        if stack ~= nil and A.client.blocked() ~= nil then
            note(A.client.blocked())
        end

        return
    end

    if side == 'inv' then
        if not stack.dim then
            drop_deposit({ slot = stack.slot, id = stack.id, qty = stack.qty, src = A.client.S.src or 0 })
        end
    else
        drop_withdraw({ row = stack.row, place = A.client.S.bag })
    end
end

-- where the mouse is over now: 'inv', 'trove', a place key of the strip, or nil
local function target_under_mouse()
    local x, y = pair(g().GetMousePos)
    for _, p in ipairs(zones.places) do
        if inside(p.rect, x, y) then
            return p.key, p.label
        end
    end

    if inside(zones.inv, x, y) then
        return 'inv'
    elseif inside(zones.trove, x, y) then
        return 'trove'
    end

    return nil
end

-- what a release over `target` would do, as words; nil when nothing
local function drop_words(d, target, label)
    if d.multi then
        -- (0.6.3) picked stacks go between the two lists only (a Move to another place stays one stack at a time)
        if d.side == 'inv' and target == 'trove' then
            return string.format('Release to store the %d picked stacks', d.n)
        elseif d.side == 'trove' and target == 'inv' then
            return string.format('Release to take the %d picked stacks out', d.n)
        end

        return nil
    end

    if d.side == 'inv' and target == 'trove' then
        return 'Release to store it'
    elseif d.side == 'trove' and target == 'inv' then
        return 'Release to take it out'
    elseif d.side == 'trove' and type(target) == 'number' then
        return 'Release to move it to ' .. tostring(label)
    end

    return nil
end

-- the picture and the name follow the mouse, with what a release here would do
local function ghost(d, words)
    if not g().BeginTooltip then
        return
    end

    g().BeginTooltip()
    scoped(function() g().EndTooltip() end, function()
        icon(d.id, s(24))
        same()
        colored(c().gold, d.multi and d.name or string.format('%s x%d', d.name or name_of(d.id), d.qty or 1))
        colored(words and c().ok or c().muted, words or (d.multi and (d.side == 'inv' and 'Drop them on the list on the right' or 'Drop them on your inventory')
            or (d.side == 'inv' and 'Drop it on the list on the right' or 'Drop it on your inventory, or on a place below')))
    end)
end

-- at the end of a frame: the ghost, and the drop when the button was let go
local function finish_drag()
    local d = U.drag
    if d == nil then
        return
    end

    local target, label = target_under_mouse()
    local words = drop_words(d, target, label)
    if g().IsMouseReleased(0) then
        U.drag = nil
        if words == nil then
            return
        end

        if not drag_allowed() then
            note(A.client.blocked() or 'A transfer is still being checked. Nothing was sent.')
        elseif d.multi and target == 'trove' then
            drop_store_picked(d)
        elseif d.multi and target == 'inv' then
            drop_take_picked(d)
        elseif target == 'trove' then
            drop_deposit(d)
        elseif target == 'inv' then
            drop_withdraw(d)
        else
            drop_move(d, target)
        end

        return
    end

    if g().IsMouseDown and not g().IsMouseDown(0) then
        U.drag = nil -- (the release happened where this window did not see it)
        return
    end

    ghost(d, words)
end

-- ------------------------------------------------------------------ the two lists
-- search field, category and order of one list. Returns the options for view.build.
-- width and height of a text as this ImGui draws it now (font and UI scale included); an estimate where it cannot say
-- the width a drop-down needs to show its longest entry in full, with room between the text and its arrow
local function combo_width(options)
    local widest, height = 0, s(14)
    for _, o in ipairs(options) do
        local tw, th = text_size(o.label)
        widest, height = math.max(widest, tw), math.max(height, th)
    end

    return math.ceil(widest + height + s(26)) -- (text + the arrow's square + the frame's padding on both sides and a gap)
end

-- How one list's controls are laid out for a panel `w` wide: the search field, its clear button, the category and
-- the order on one row where everything fits in full; otherwise the search field on a row of its own and the two
-- drop-downs side by side under it. A drop-down is never narrower than its longest entry needs unless the panel
-- itself is narrower than both of them.
local function toolbar_layout(w)
    local catW, sortW = combo_width(A.view.CATEGORIES), combo_width(A.view.SORTS)
    local clearW = math.ceil(text_size('x') + s(12))
    local gap = s(6)
    local searchMin = s(120)
    local one = searchMin + s(2) + clearW + gap + catW + gap + sortW
    if w >= one then
        return { rows = 1, searchW = w - (one - searchMin), catW = catW, sortW = sortW, gap = gap, clearW = clearW }
    end

    local room = w - gap
    if catW + sortW > room then -- (a very narrow panel: they share what there is, in proportion)
        catW = math.max(s(60), math.floor(room * catW / (catW + sortW)))
        sortW = math.max(s(60), room - catW)
    else -- (spare room goes to both, so the row ends where the search row ends)
        local spare = room - catW - sortW
        catW = catW + math.floor(spare / 2)
        sortW = room - catW
    end

    return { rows = 2, searchW = math.max(s(60), w - s(2) - clearW), catW = catW, sortW = sortW, gap = gap, clearW = clearW }
end

-- the height the controls of one list take beyond the first row (the gear row is always there)
local function toolbar_extra(layout)
    local _, th = text_size('Ag')
    local row = math.ceil(th + s(12))
    return layout.rows < 2 and row or row * 2
end

local function toolbar(side, layout)
    local state = L[side]
    local catW, sortW, searchW = layout.catW, layout.sortW, layout.searchW
    if g().SetNextItemWidth then
        g().SetNextItemWidth(searchW)
    end

    -- (the field with a grey "Search" in it where this ImGui has one; else the plain field the Squads menu uses)
    local hinted = false
    if g().InputTextWithHint and not L.noHint then
        hinted = pcall(g().InputTextWithHint, '##xt-find-' .. side, 'Search', state.search, 48)
        L.noHint = not hinted or nil
    end

    if not hinted and g().InputText then
        g().InputText('##xt-find-' .. side, state.search, 48)
    end

    tip('Shows the items whose name contains this text.')
    same(s(2))
    if button('x##xt-clear-' .. side, (state.search[1] or '') ~= '', nil, layout.clearW) then -- (0.6.1: the width the row below counts on)
        state.search[1] = ''
    end

    if layout.rows < 2 then
        same(layout.gap)
    end

    local cat = combo('xt-cat-' .. side, pref(side .. '_cat', 'all'), A.view.CATEGORIES, catW)
    if cat then
        set_pref(side .. '_cat', cat)
    end

    tip('Shows only this kind of item.')
    same(layout.gap)
    local sort = combo('xt-sort-' .. side, pref(side .. '_sort', 'order'), A.view.SORTS, sortW)
    if sort then
        set_pref(side .. '_sort', sort)
    end

    tip('The order of the list.')

    -- (2026-12-16, Ryusajin) gear for a job, a level and a slot, on a row of its own
    local job, level = my_job()
    local jobs = A.view.job_options and A.view.job_options(job, level) or nil
    if jobs ~= nil and A.view.SLOTS ~= nil then
        -- (0.6.1, owner: "this can be tidied") in the columns of the row above: the job under the search field and its
        -- x, the slot under the two drop-downs, so both rows end at the same edge and part at the same place
        local jobW, slotW
        if layout.rows < 2 then
            jobW, slotW = layout.searchW + s(2) + (layout.clearW or 0), layout.catW + layout.gap + layout.sortW
        else
            jobW, slotW = layout.catW, layout.sortW
        end
        local picked = combo('xt-job-' .. side, pref(side .. '_job', 'any'), jobs, jobW)
        if picked then
            set_pref(side .. '_job', picked)
        end

        tip('Shows only weapons and armor this job can wear. My job: your main job, up to its level.')
        same(layout.gap)
        local slot = combo('xt-slot-' .. side, pref(side .. '_slot', 'all'), A.view.SLOTS, slotW)
        if slot then
            set_pref(side .. '_slot', slot)
        end

        tip('Shows only weapons and armor for this slot.')
    end
end

-- what one list shows now: its search text, category, order and opened groups (for view.build)
local function list_options(side)
    local state = L[side]
    local job, level = my_job()
    return { search = state.search[1], category = pref(side .. '_cat', 'all'), sort = pref(side .. '_sort', 'order'),
             group = true, expanded = state.expanded, job = pref(side .. '_job', 'any'), myJob = job, myLevel = level,
             slot = pref(side .. '_slot', 'all') }
end

-- One list. entries: from view.build. selectedKey: the key of the selected stack. Returns the stack that was clicked
-- (a click on a group opens or closes it and, when it opens, picks its first stack), then the stack whose drag began
-- this frame and the stack that was double-clicked (DD1; a group line is not double-clicked; 0.6.1: dragged, it moves its first stack).
local function list(id, side, entries, selectedKey, h)
    local clicked, dragged, doubled
    local dragging = can_drag() and U.drag == nil
    -- (0.6.3) picking several stacks: what is picked, the order of the lines that can be picked, the click with a key held
    local pickOn = can_pick()
    local p = pickOn and picks(side) or nil
    if p ~= nil and g().IsKeyPressed and rawget(_G, 'ImGuiKey_Escape') and g().IsKeyPressed(rawget(_G, 'ImGuiKey_Escape')) then
        U.pick[side], p = nil, nil
    end

    local order, pickClick, dragPicked = {}, nil, false
    local function keys_of(e)
        local out = {}
        if e.kind == 'group' then
            if not e.open then
                for _, member in ipairs(e.members) do
                    if not member.dim then
                        out[#out + 1] = member.key
                    end
                end
            end
        elseif not e.stack.dim then
            out[1] = e.stack.key
        end

        return out
    end

    local function is_picked(keys)
        if p == nil then
            return false
        end

        for _, k in ipairs(keys) do
            if p.keys[k] then
                return true
            end
        end

        return false
    end
    local flags = 0
    for _, name in ipairs({ 'ImGuiTableFlags_RowBg', 'ImGuiTableFlags_BordersInnerH', 'ImGuiTableFlags_ScrollY', 'ImGuiTableFlags_SizingStretchProp' }) do
        flags = flags + (rawget(_G, name) or 0)
    end

    local t = A.theme.times
    local size = s(20)
    A.theme.with_colors(g(), { { 'ImGuiCol_Header', c().rowSel }, { 'ImGuiCol_HeaderHovered', t(c().rowSel, 1.25) },
                               { 'ImGuiCol_HeaderActive', c().rowSel } }, function()
        if g().BeginTable(id, 3, flags, { 0, h }) then
            scoped(function() g().EndTable() end, function()
                g().TableSetupColumn('Icon', rawget(_G, 'ImGuiTableColumnFlags_WidthFixed') or 0, size)
                g().TableSetupColumn('Item', rawget(_G, 'ImGuiTableColumnFlags_WidthStretch') or 0)
                g().TableSetupColumn('Qty', rawget(_G, 'ImGuiTableColumnFlags_WidthFixed') or 0, s(54))
                local span = rawget(_G, 'ImGuiSelectableFlags_SpanAllColumns') or 0
                for _, e in ipairs(entries) do
                    g().TableNextRow() -- (every row is as high as its picture or the empty square in its place)
                    g().TableSetColumnIndex(0)
                    local stack = e.stack
                    local label, qty, dim, selected, key, note
                    if e.kind == 'group' then
                        key = e.key
                        label = (e.open and '- ' or '+ ') .. e.name
                        qty = 'x' .. e.qty
                        note = string.format('%d stacks of this item, %d in all. Click to %s them. Drag this line to move one stack at a time.', #e.members, e.qty,
                            e.open and 'hide' or 'show')
                        selected = false
                        if not e.open then
                            for _, member in ipairs(e.members) do
                                selected = selected or member.key == selectedKey
                            end
                        end

                        icon(e.id, size)
                    elseif e.kind == 'member' then
                        key = stack.key
                        label = string.format('      stack %d of %d', e.index, #e.group.members)
                        qty, dim, selected, note = tostring(stack.qty), stack.dim, stack.key == selectedKey, stack.tip
                        if g().Dummy then
                            g().Dummy({ size, size })
                        end
                    else
                        key = stack.key
                        label = stack.name .. (stack.marked and ' *' or '')
                        qty, dim, selected, note = tostring(stack.qty), stack.dim, stack.key == selectedKey, stack.tip
                        icon(stack.id, size)
                    end

                    local unitKeys = pickOn and keys_of(e) or {}
                    if #unitKeys > 0 then
                        order[#order + 1] = unitKeys
                    end

                    local picked = is_picked(unitKeys)
                    selected = selected or picked
                    g().TableSetColumnIndex(1)
                    A.theme.with_colors(g(), { { 'ImGuiCol_Text', dim and c().muted or nil } }, function()
                        if g().Selectable(label .. '##' .. id .. key, selected, span) then
                            local ctrl, shift = false, false
                            if pickOn then
                                ctrl, shift = mods()
                            end

                            if (ctrl or shift) and #unitKeys > 0 then
                                pickClick = { at = #order, ctrl = ctrl, shift = shift }
                            elseif not (ctrl or shift) then
                                clicked = e
                                U.pick[side], p = nil, nil -- (a plain click ends the picking)
                            end
                        end

                        if picked and dragging and g().IsItemActive() and g().IsMouseDragging(0, s(6)) then
                            dragPicked = true
                        end

                        if e.kind == 'group' then
                            -- (0.6.1, owner) a group line can be dragged too: it moves one of its stacks (the first that
                            -- can go), so a drag needs no opening of the group; drag it again for the next stack
                            if dragging and dragged == nil and g().IsItemActive() and g().IsMouseDragging(0, s(6)) then
                                for _, member in ipairs(e.members) do
                                    if dragged == nil and not member.dim then
                                        dragged = member
                                    end
                                end
                            end
                        else
                            if dragging and dragged == nil and g().IsItemActive() and g().IsMouseDragging(0, s(6)) then
                                dragged = stack
                            end

                            if g().IsMouseDoubleClicked and g().IsItemHovered and g().IsItemHovered() and g().IsMouseDoubleClicked(0) then
                                doubled = stack
                            end
                        end
                    end)

                    -- (a stack this game does not know has nothing but its note)
                    item_tip((stack ~= nil and stack.row ~= nil and stack.row.unknown) and {} or (e.kind == 'group' and e.id or stack.id), note)
                    g().TableSetColumnIndex(2)
                    colored(e.kind == 'group' and c().text or c().secondary, qty)
                end
            end)
        end
    end)

    -- (0.6.3) a click with Ctrl (one line in or out) or Shift (every line from the last one clicked to this one)
    if pickClick ~= nil then
        local q = picks(side) or { keys = {}, n = 0, at = place_of(side) }
        if (q.n or 0) == 0 and selectedKey ~= nil then
            -- the stack selected the plain way is the first one picked (as in a spreadsheet)
            for _, keys in ipairs(order) do
                if #keys == 1 and keys[1] == selectedKey then
                    q.keys[selectedKey], q.anchor = true, selectedKey
                end
            end
        end

        local unit = order[pickClick.at]
        if pickClick.shift then
            local from = pickClick.at
            for i, keys in ipairs(order) do
                for _, k in ipairs(keys) do
                    if k == q.anchor then
                        from = i
                    end
                end
            end

            if not pickClick.ctrl then
                q.keys = {}
            end

            for i = math.min(from, pickClick.at), math.max(from, pickClick.at) do
                for _, k in ipairs(order[i]) do
                    q.keys[k] = true
                end
            end

            q.anchor = q.anchor or unit[1]
        else
            local all = true
            for _, k in ipairs(unit) do
                all = all and q.keys[k] == true
            end

            for _, k in ipairs(unit) do
                q.keys[k] = (not all) or nil
            end

            q.anchor = unit[1]
        end

        U.pick[side] = pick_count(q) > 0 and q or nil
    end

    -- (0.6.3) a picked line dragged: all the picked stacks go (two or more; one alone is dragged as before)
    if dragged ~= nil and dragPicked and p ~= nil and (p.n or 0) >= 2 then
        local keys = {}
        for k in pairs(p.keys) do
            keys[k] = true
        end

        dragged = { multi = true, keys = keys, n = p.n, id = dragged.id }
    end

    if clicked == nil then
        return nil, dragged, doubled
    end

    if clicked.kind == 'group' then
        local state = L[side]
        local open = not (state.expanded[clicked.key] == true)
        state.expanded[clicked.key] = open or nil
        if open then
            local already = false
            for _, member in ipairs(clicked.members) do
                already = already or member.key == selectedKey
            end

            return (not already) and clicked.members[1] or nil, dragged, doubled
        end

        return nil, dragged, doubled
    end

    return clicked.stack, dragged, doubled
end

-- the game's own flags of an inventory item (5 = equipped, 19 = linkshell worn, 25 = in the bazaar)
local BUSY_FLAGS = { [5] = 'equipped', [19] = 'worn linkshell', [25] = 'in your bazaar' }
local NO_DATA = string.rep('0', 48)

local function inventory_stacks()
    local stacks, used = {}, 0
    local src = A.client.S.src or 0 -- (2026-12-10) the inventory, or the Mog Satchel / Sack / Case picked above the list
    local okMax, max = pcall(A.inventory.max, src)
    max = (okMax and tonumber(max)) or 0
    for slot = 1, max do
        local ok, item = pcall(A.inventory.get, slot, src)
        if ok and type(item) == 'table' and (item.id or 0) ~= 0 then
            used = used + 1
            local busy = BUSY_FLAGS[item.flags or 0]
            -- plain: nothing of its own that the game client can see (no signature, augments, charges...) and not in
            -- use. A stack whose own data the client does not give is never taken for plain.
            local plain = busy == nil and item.extra == NO_DATA
            stacks[#stacks + 1] = { key = 'i' .. slot, slot = slot, id = item.id, name = name_of(item.id), qty = tonumber(item.count) or 0,
                                    cat = category_of(item.id), gear = gear_of(item.id), plain = plain, order = slot, dim = busy ~= nil,
                                    marked = item.extra ~= nil and item.extra ~= NO_DATA,
                                    tip = busy and ('This item is ' .. busy .. '.') or nil }
        end
    end

    return stacks, used, max
end

-- "12 shown" beside a list's heading while a search or a category hides some of its stacks. It stands with the heading
-- so that the controls keep their row to themselves; the number is the one of the list as it was last drawn.
local function shown_count(side)
    if L[side].shown ~= nil then
        same()
        colored(c().muted, string.format('%d shown', L[side].shown))
    end
end

local function inventory_panel(w, h)
    local S = A.client.S
    local stacks, used, max = inventory_stacks()
    -- (2026-12-10, Minx) the bags a player carries everywhere, where the server takes a deposit from them
    local sources = A.client.sources and A.client.sources() or { { id = 0, name = 'Inventory' } }
    if #sources > 1 then
        local options = {}
        for _, o in ipairs(sources) do
            options[#options + 1] = { key = o.id, label = o.name }
        end

        local picked = combo('xt-src', S.src or 0, options, s(120))
        if picked ~= nil and picked ~= (S.src or 0) then
            A.client.set_source(picked)
        end

        tip('Store straight from your inventory, Mog Satchel, Mog Sack or Mog Case.')
    else
        colored(c().gold, 'Inventory')
    end

    same()
    colored(c().secondary, string.format('%d / %d', used, max))
    shown_count('inv')
    picked_count('inv')
    local layout = toolbar_layout(w)
    toolbar('inv', layout)
    local entries, stats = A.view.build(stacks, list_options('inv'))
    L.inv.shown = stats.stacks < stats.total and stats.stacks or nil
    local sel = S.sel
    local picked, dragged, doubled = list('xt-inv', 'inv', entries, (sel and sel.side == 'inv') and ('i' .. tostring(sel.slot)) or nil,
                                          h - s(52) - toolbar_extra(layout))
    if picked then
        A.client.select_inventory(picked.slot)
    end

    start_drag('inv', dragged)
    quick('inv', doubled)
    return entries
end

-- the rows of the trove the window may show, and how complete they are
local function trove_rows()
    local S = A.client.S
    local cat = S.cat
    if type(cat) ~= 'table' or cat.on ~= true then
        return S.rows or {}, S.pageLoaded == true, nil -- (one page only: a client that does not read the whole trove)
    end

    if cat.loaded then
        return cat.rows, true, cat
    end

    return (cat.build and cat.build.rows) or {}, false, cat
end

local function trove_stacks(rows)
    local stacks = {}
    for _, row in ipairs(rows) do
        local name = row.unknown and ('Unknown item ' .. row.itemId) or name_of(row.itemId)
        stacks[#stacks + 1] = {
            key = 't' .. tostring(row.id), row = row, id = row.itemId, name = name, qty = tonumber(row.qty) or 0,
            cat = row.unknown and 'other' or category_of(row.itemId), order = row.id,
            gear = (not row.unknown) and gear_of(row.itemId) or nil,
            -- plain: the server marks nothing on this row (not signed, no own data, known, undamaged)
            plain = not (row.signed or row.extra or row.unknown or row.corrupt or row.fresh),
            marked = row.signed == true or row.extra == true, dim = row.unknown or row.corrupt,
            tip = row.corrupt and A.protocol.message('corrupt') or (row.unknown and A.protocol.message('unknown')
                or ((row.signed or row.extra) and 'Signed, or with data of its own (augments, charges): always shown as its own line.' or nil)),
        }
    end

    return stacks
end

-- ------------------------------------------------------------------ the Craft tab (0.7.0, owner 2026-12-18)
-- One more tab beside the ordinary trove: the account's crafting materials, one line per material with its total and no
-- limit. Each craft has a tab of its own, shown as a picture with the name on hover; a material stands under
-- every craft that uses it (A.craft: item id -> a sum of these bits, craftlist.lua).
local CRAFTS = {
    { key = 'all', name = 'All materials', short = 'All' },
    { key = 'crystal', name = 'Crystals', short = 'Crystals', bit = 1, pic = 'crystals' },
    { key = 'wood', name = 'Woodworking', short = 'Wood', bit = 2, pic = 'woodworking', index = 0 },
    { key = 'smith', name = 'Smithing', short = 'Smith', bit = 4, pic = 'smithing', index = 1 },
    { key = 'gold', name = 'Goldsmithing', short = 'Gold', bit = 8, pic = 'goldsmithing', index = 2 },
    { key = 'cloth', name = 'Clothcraft', short = 'Cloth', bit = 16, pic = 'clothcraft', index = 3 },
    { key = 'leather', name = 'Leathercraft', short = 'Leather', bit = 32, pic = 'leathercraft', index = 4 },
    { key = 'bone', name = 'Bonecraft', short = 'Bone', bit = 64, pic = 'bonecraft', index = 5 },
    { key = 'alchemy', name = 'Alchemy', short = 'Alchemy', bit = 128, pic = 'alchemy', index = 6 },
    { key = 'cook', name = 'Cooking', short = 'Cooking', bit = 256, pic = 'cooking', index = 7 },
}
U.CRAFTS = CRAFTS

local CRAFT_SORTS = { { key = 'name', label = 'Name A-Z' }, { key = 'name_desc', label = 'Name Z-A' }, { key = 'qty', label = 'Quantity' } }

local function in_craft()
    return A.protocol ~= nil and A.protocol.CRAFT ~= nil and A.client.S.bag == A.protocol.CRAFT
end

local function craft_chosen()
    local key = pref('craft_tab', 'all')
    for _, one in ipairs(CRAFTS) do
        if one.key == key then
            return one
        end
    end

    return CRAFTS[1]
end

-- (0.8.0, owner: the guilds' emblems could hardly be told apart) the crafts' own pictures: XITrove's icons folder
local function picture(name)
    if name == nil or not (A.craft_icon and g().Image and g().SetCursorScreenPos and g().GetCursorScreenPos) then
        return nil
    end

    local ok, texture = pcall(A.craft_icon, name)
    return ok and texture or nil
end

-- A row of crafts: list = { { key, pic, short, name, text = shown beside the picture or nil } }, `now` the chosen key,
-- pick(key) when another is pressed. Returns the height it takes.
local function craft_row(w, list, now, id, pick)
    local size, pad, gap = s(32), s(2), s(2)
    local cell = size + 2 * pad
    local x0, y0
    if g().GetCursorScreenPos then
        x0, y0 = pair(g().GetCursorScreenPos)
    end

    local x, lines, first = 0, 1, true
    for _, one in ipairs(list) do
        local texture = x0 ~= nil and picture(one.pic) or nil
        local textW, textH = 0, 0
        if one.text then
            textW, textH = text_size(one.text)
        end

        local words = one.short .. (one.text and ' ' .. one.text or '')
        local wide = texture and cell + (one.text and math.ceil(textW) + s(6) or 0) or math.ceil(text_size(words) + s(12))
        if not first and x + wide > w then
            x, lines = 0, lines + 1
        elseif not first and x0 == nil then
            same(gap)
        end

        if x0 ~= nil then
            g().SetCursorScreenPos({ x0 + x, y0 + (lines - 1) * (cell + gap) })
        end

        local clicked = false
        A.theme.with_colors(g(), one.key == now and primary() or {}, function()
            clicked = g().Button((texture and '' or words) .. '##' .. id .. one.key, { wide, cell }) == true
        end)
        tip(one.name)
        if clicked then
            pick(one.key)
        end

        if texture then
            local top = y0 + (lines - 1) * (cell + gap)
            g().SetCursorScreenPos({ x0 + x + pad, top + pad })
            pcall(g().Image, texture, { size, size })
            if one.text then
                g().SetCursorScreenPos({ x0 + x + cell + s(1), top + math.floor((cell - textH) / 2) })
                colored(one.key == now and c().goText or c().text, one.text)
            end
        end

        x, first = x + wide + gap, false
    end

    if x0 ~= nil then
        g().SetCursorScreenPos({ x0, y0 + lines * (cell + gap) + s(2) })
    end

    return lines * (cell + gap) + s(2)
end

-- the crafts of the Craft tab
local function craft_tabs(w)
    return craft_row(w, CRAFTS, craft_chosen().key, 'xt-craft-', function(key) set_pref('craft_tab', key) end)
end

-- search and order of the Craft tab, on one row
local function craft_toolbar(w)
    local sortW, clearW, gap = combo_width(CRAFT_SORTS), math.ceil(text_size('x') + s(12)), s(6)
    if g().SetNextItemWidth then
        g().SetNextItemWidth(math.max(s(60), w - sortW - clearW - gap - s(2)))
    end

    local state, hinted = L.craft, false
    if g().InputTextWithHint and not L.noHint then
        hinted = pcall(g().InputTextWithHint, '##xt-find-craft', 'Search', state.search, 48)
        L.noHint = not hinted or nil
    end

    if not hinted and g().InputText then
        g().InputText('##xt-find-craft', state.search, 48)
    end

    tip('Shows the materials whose name contains this text.')
    same(s(2))
    if button('x##xt-clear-craft', (state.search[1] or '') ~= '', nil, clearW) then
        state.search[1] = ''
    end

    same(gap)
    local sort = combo('xt-sort-craft', pref('craft_sort', 'name'), CRAFT_SORTS, sortW)
    if sort then
        set_pref('craft_sort', sort)
    end

    tip('The order of the list.')
end

-- the rows of the craft chosen (all of them for "All")
local function craft_rows(rows)
    local bit = craft_chosen().bit
    if bit == nil then
        return rows
    end

    local out = {}
    for _, row in ipairs(rows) do
        local mask = (A.craft or {})[row.itemId] or 0
        if math.floor(mask / bit) % 2 == 1 then
            out[#out + 1] = row
        end
    end

    return out
end

-- (0.8.0) is the Recipes view shown? Only where the server crafts out of storage.
local function recipes_shown()
    return U.recipes == true and A.recipe_view ~= nil and A.client.recipes_ready ~= nil and A.client.recipes_ready() and A.client.S.craft ~= nil
end

-- back to the lists (XITrove.lua: "/trove bag")
function U.show_lists()
    U.recipes = false
end

-- "Trove", "Craft" and "Recipes" above the list on the right (only where the server has a craft storage); returns their width
local function place_tabs()
    local S = A.client.S
    local width = 0
    for i, one in ipairs({ { bag = 0, name = 'Trove', tip = 'Everything you keep in your trove.' },
                           { bag = A.protocol.CRAFT, name = 'Craft', tip = 'Crafting materials and crystals, shared by your characters. No limit.' } }) do
        if i > 1 then
            same(s(2))
            width = width + s(2)
        end

        local here = S.bag == one.bag and not recipes_shown()
        local tabW = math.ceil(text_size(one.name) + s(18))
        if button(one.name .. '##xt-tab-' .. i, true, here and primary() or nil, tabW) and not here then
            U.recipes = false
            A.client.set_bag(one.bag)
        end

        tip(one.tip)
        width = width + tabW
    end

    if A.recipe_view ~= nil and A.client.recipes_ready ~= nil and A.client.recipes_ready() then
        local here = recipes_shown()
        local tabW = math.ceil(text_size('Recipes') + s(18))
        same(s(2))
        if button('Recipes##xt-tab-3', true, here and primary() or nil, tabW) then
            U.recipes = true
        end

        tip('What you can make out of your storages now, and make it here.')
        width = width + s(2) + tabW
    end

    return width
end

local function trove_panel(w, h)
    local S = A.client.S
    local rows, complete, cat = trove_rows()
    local placeName = 'Trove'
    if A.client.where then
        local _, name = A.client.where()
        placeName = name or placeName
    end

    local craft, headW = in_craft(), 0
    if S.craft ~= nil then
        headW = place_tabs()
        h = h - s(6) -- (a row of buttons is higher than a line of text)
        if S.bag ~= 0 and not craft then
            same()
            colored(c().gold, placeName)
            headW = headW + s(6) + text_size(placeName)
        end
    else
        colored(c().gold, placeName)
        headW = text_size(placeName)
    end

    same()
    if not S.pageLoaded and #rows == 0 then
        colored(c().muted, 'Loading...')
        return {}
    end

    local total = S.info and tonumber(S.info.used) or nil
    local room = S.info and tonumber(S.info.capacity) or nil
    if A.client.where then
        local _, _, usedHere, capHere = A.client.where()
        total, room = tonumber(usedHere), tonumber(capHere)
    end

    -- (0.6.1, owner: "this can be tidied") the same header as the inventory's: the name, then used / room ("31 / 3000";
    -- the trove's room grows with the nation rank), so both sides read alike
    local countText
    if complete and craft then
        local n, chosen = #craft_rows(rows), craft_chosen()
        countText = string.format('%s: %d', chosen.name, n)
        colored(c().secondary, countText)
        tip('Kinds of material here. The craft storage has no limit.')
    elseif complete then
        countText = room and string.format('%d / %d', #rows, room) or string.format('%d stack%s', #rows, #rows == 1 and '' or 's')
        colored(c().secondary, countText)
        if room then
            tip(string.format('%d of the %d stacks this place holds are used.', #rows, room))
        end
    elseif cat and cat.failed then
        countText = string.format('%d of %s read. Press Refresh.', #rows, total and tostring(total) or '?')
        colored(c().bad, countText)
    else
        countText = string.format('Reading %d of %s...', #rows, total and tostring(total) or '?')
        colored(c().gold, countText)
        tip('The whole trove is being read from the server. Until that is done, the list, the search and the order cover only what has been read.')
    end

    -- Merge Stacks: offered where the server can do it; usable once the whole trove is read and the list shows
    -- something to join. The press only opens the question below the lists (nothing is sent by it).
    if cat ~= nil and A.client.check_merge ~= nil then
        local verdict, text, est = A.client.check_merge()
        if verdict ~= 'off' then
            -- (0.6.1) at the right edge of the panel, so the header reads as the inventory's does
            local label = 'Merge stacks'
            local btnW = math.ceil(text_size(label) + s(16))
            local usedW = headW + s(6) + text_size(countText)
            same(math.max(s(10), math.floor(w - usedW - btnW - s(2))))
            if button(label .. '##xt-merge', verdict == 'ok' and A.client.blocked() == nil, nil, btnW) then
                A.client.merge()
            end

            if verdict == 'ok' and est then
                tip(string.format('Joins stored stacks of the same item so that they take fewer slots (about %d could be freed).', est.freed))
            else
                tip(text)
            end
        end
    end

    if cat == nil then
        -- one page at a time (no whole-trove reading): the page buttons, as before
        same()
        colored(c().secondary, 'Page ' .. A.client.page_number())
        same()
        if button('<##xt-prev', A.client.page_number() > 1) then
            A.client.page_prev()
        end

        same(s(2))
        if button('>##xt-next', S.more == true) then
            A.client.page_next()
        end
    end

    if craft then
        picked_count('trove')
        L.trove.shown = nil
        local tabsH = craft_tabs(w)
        craft_toolbar(w)
        local mine = craft_rows(rows)
        local entries = A.view.build(trove_stacks(mine), { search = L.craft.search[1], sort = pref('craft_sort', 'name'), group = false })
        if #entries == 0 then
            colored(c().muted, (not complete) and 'Reading your materials...' or (#rows == 0 and 'No materials stored yet.' or 'No material matches.'))
            return entries
        end

        local sel = S.sel
        local picked, dragged, doubled = list('xt-craft', 'trove', entries, (sel and sel.side == 'trove') and ('t' .. tostring(sel.row)) or nil,
                                              h - s(52) - tabsH)
        if picked then
            A.client.select_row(picked.row)
        end

        start_drag('trove', dragged)
        quick('trove', doubled)
        return entries
    end

    shown_count('trove')
    picked_count('trove')
    local layout = toolbar_layout(w)
    toolbar('trove', layout)
    L.trove.shown = nil
    if #rows == 0 then
        colored(c().muted, complete and 'Nothing stored yet.' or 'Reading your trove...')
        return {}
    end

    local entries, stats = A.view.build(trove_stacks(rows), list_options('trove'))
    L.trove.shown = stats.stacks < stats.total and stats.stacks or nil
    if #entries == 0 then
        colored(c().muted, complete and 'No stored item matches.' or 'No item read so far matches.')
        return entries
    end

    local sel = S.sel
    local picked, dragged, doubled = list('xt-trove', 'trove', entries, (sel and sel.side == 'trove') and ('t' .. tostring(sel.row)) or nil,
                                          h - s(52) - toolbar_extra(layout))
    if picked then
        A.client.select_row(picked.row)
    end

    start_drag('trove', dragged)
    quick('trove', doubled)
    return entries
end

-- ------------------------------------------------------------------ the selected stack
-- what tells this stack from another one with the same name
local function instance_lines(view, itemId)
    local lines = {}
    if view == nil then
        return lines
    end

    if view.signature and view.signature ~= '' then
        lines[#lines + 1] = 'Signed: ' .. view.signature
    end

    local res = resource(itemId)
    local extra = view.extra
    if extra and extra ~= NO_DATA then
        if res and (tonumber(res.MaxCharges) or 0) > 0 then
            lines[#lines + 1] = string.format('Charges: %d / %d', tonumber(string.sub(extra, 3, 4), 16) or 0, res.MaxCharges)
        else
            lines[#lines + 1] = 'Has its own data (augments or similar).'
        end
    end

    if view.fp then
        lines[#lines + 1] = 'Stack code: ' .. string.sub(view.fp, 1, 8)
    end

    return lines
end

local function quantity(sel, most)
    if most <= 1 then
        colored(c().secondary, 'Quantity: 1')
        return
    end

    colored(c().secondary, 'Quantity:')
    same()
    if button('-##xt-q', sel.qty > 1) then
        A.client.set_quantity(sel.qty - 1)
    end

    same(s(2))
    if g().SetNextItemWidth then
        g().SetNextItemWidth(s(60))
    end

    local buf = { sel.qty }
    if g().InputInt and g().InputInt('##xt-qty', buf, 0, 0) then
        A.client.set_quantity(buf[1])
    end

    same(s(2))
    if button('+##xt-q', sel.qty < most) then
        A.client.set_quantity(sel.qty + 1)
    end

    same()
    if button('All##xt-q', sel.qty ~= most) then
        A.client.set_quantity(most)
    end

    same()
    colored(c().muted, 'of ' .. most)
end

-- the first line of the details: picture, name, how many, where; then what is its own
local function headline(itemId, title, count, where, view, group)
    icon(itemId, s(24))
    same()
    colored(c().gold, title)
    item_tip((view ~= nil and view.unknown) and {} or itemId)
    same()
    colored(c().secondary, string.format('x %d  (%s)', count, where))
    if group ~= nil then
        same()
        colored(c().muted, string.format('one of %d stacks, x%d in all', #group.members, group.qty))
        tip('Stacks of the same item are shown as one line. A deposit or a withdrawal is always for the one stack selected here.')
    end

    for _, line in ipairs(instance_lines(view, itemId)) do
        same(s(10))
        colored(c().secondary, line)
    end
end

-- Squad bags: the places a stored stack can be moved to from the place shown ({ key, label }; empty without bags)
local function move_options()
    local S = A.client.S
    local options = {}
    if not (A.client.move and S.bagsOff == nil and S.bags ~= nil) or in_craft() then
        return options
    end

    if (S.bag or 0) ~= 0 then
        options[#options + 1] = { key = 0, label = 'Trove' }
    end

    for _, b in ipairs(S.bags) do
        if b.slot ~= (S.bag or 0) then
            options[#options + 1] = { key = b.slot, label = b.slot > A.protocol.OVERFLOW and string.format('%d+ %s (squad bag)', b.slot - A.protocol.OVERFLOW, b.name) or string.format('%d %s', b.slot, b.name) }
        end
    end

    return options
end

-- (DD1) while a row is dragged the details say where it can go; a stored row gets a strip of the other places
local function drag_details()
    local d = U.drag
    if d.multi then
        -- (0.6.4, owner's r186 screenshot) picked stacks: their number, and no strip of places (a Move stays one stack)
        colored(c().gold, d.side == 'inv' and string.format('Drop them on the list on the right to store the %d picked stacks.', d.n)
            or string.format('Drop them on your inventory to take the %d picked stacks out.', d.n))
        return
    end

    colored(c().gold, d.side == 'inv' and 'Drop it on the list on the right to store it.' or 'Drop it on your inventory to take it out.')
    if d.side ~= 'trove' or not (g().GetItemRectMin and g().GetItemRectMax) then
        return
    end

    local options = move_options()
    if #options == 0 then
        return
    end

    colored(c().muted, 'Or move it to')
    for _, o in ipairs(options) do
        same()
        button(o.label .. '##xt-drop' .. o.key, true, nil)
        local x1, y1 = pair(g().GetItemRectMin)
        local x2, y2 = pair(g().GetItemRectMax)
        if x1 ~= nil and x2 ~= nil then
            zones.places[#zones.places + 1] = { key = o.key, label = o.label, rect = { x1, y1, x2, y2 } }
        end
    end
end

-- 1234567 -> 1,234,567
local function commas(n)
    local text = string.format('%.0f', n)
    local out = string.reverse((string.gsub(string.reverse(text), '(%d%d%d)', '%1,')))
    return (string.gsub(out, '^,', ''))
end

-- (2026-12-18, Discord Miraglyth, the owner's mockup) Sell on AH: the sale table, in the place of the two lists. A line per
-- item: how many (a number to change when it comes from Craft), its prices, what that makes; then one button for all.
local function sale_panel(h)
    local sale = A.client.S.sellAsk
    local craft = sale.at == A.protocol.CRAFT
    local size = s(20)
    local fixed, stretch = rawget(_G, 'ImGuiTableColumnFlags_WidthFixed') or 0, rawget(_G, 'ImGuiTableColumnFlags_WidthStretch') or 0
    colored(c().gold, 'Sell on the auction house, from ' .. (craft and 'Craft' or 'the Trove'))

    local function field(line, which, value, width)
        if g().SetNextItemWidth then
            g().SetNextItemWidth(width)
        end

        local buf = { value }
        if g().InputInt and g().InputInt('##xt-sell-' .. which .. '-' .. line.itemId, buf, 0, 0) then
            A.client.set_sell(line.itemId, which, buf[1])
        end
    end

    local flags = 0
    for _, name in ipairs({ 'ImGuiTableFlags_RowBg', 'ImGuiTableFlags_BordersInnerH', 'ImGuiTableFlags_ScrollY', 'ImGuiTableFlags_SizingStretchProp' }) do
        flags = flags + (rawget(_G, name) or 0)
    end

    local out
    if g().BeginTable('xt-sale', 6, flags, { 0, math.max(s(80), h - s(112)) }) then
        scoped(function() g().EndTable() end, function()
            g().TableSetupColumn('Icon', fixed, size)
            g().TableSetupColumn('Item', stretch)
            g().TableSetupColumn('Quantity', fixed, s(craft and 130 or 64))
            g().TableSetupColumn('Stack', fixed, s(96))
            g().TableSetupColumn('Each', fixed, s(96))
            g().TableSetupColumn('Out', fixed, s(28))
            g().TableNextRow()
            for i, text in ipairs({ 'Item', 'Quantity', 'Price a stack', 'Price each' }) do
                g().TableSetColumnIndex(i)
                colored(c().muted, text)
            end

            for _, line in ipairs(sale.rows) do
                local ready, why = A.client.sell_ready(line)
                local known = line.state == 'ok'
                g().TableNextRow()
                g().TableSetColumnIndex(0)
                icon(line.itemId, size)
                g().TableSetColumnIndex(1)
                g().Text(name_of(line.itemId))
                item_tip(line.itemId)
                if ready then
                    local stacks, singles, gil = A.client.sell_split(line)
                    local parts = {}
                    if stacks > 0 then
                        parts[1] = string.format('%d stack%s', stacks, stacks == 1 and '' or 's')
                    end
                    if singles > 0 then
                        parts[#parts + 1] = singles .. ' single'
                    end

                    colored(c().muted, table.concat(parts, ', ') .. ' = ' .. commas(gil) .. ' gil')
                else
                    colored(line.state == 'ask' and c().muted or c().bad, why)
                end

                g().TableSetColumnIndex(2)
                if craft then
                    field(line, 'want', line.want, s(64))
                    same(s(4))
                    colored(c().muted, '/ ' .. line.total)
                else
                    g().Text(tostring(line.total))
                end

                g().TableSetColumnIndex(3)
                if known and line.size > 1 then
                    field(line, 'stack', line.stack, s(90))
                    tip(string.format('For a full stack of %d. 0 lists everything one by one.', line.size))
                else
                    colored(c().muted, '-')
                end

                g().TableSetColumnIndex(4)
                if known then
                    field(line, 'single', line.single, s(90))
                else
                    colored(c().muted, '-')
                end

                g().TableSetColumnIndex(5)
                if button('x##xt-sell-out-' .. line.itemId, true) then
                    out = line.itemId
                end

                tip('Leave this one out.')
            end
        end)
    end

    local ready, gil, waiting = A.client.sell_total()
    local why = A.client.blocked()
    if button(string.format('Put up %d of %d item%s##xt-sell-yes', ready, #sale.rows, #sale.rows == 1 and '' or 's'), ready > 0 and waiting == 0 and why == nil, primary(), s(150)) then
        U.pick.trove = nil
        A.client.confirm_sell()
    end

    same()
    if button('Cancel##xt-sell-no', true) then
        A.client.cancel_sell()
    end

    same()
    colored(c().gold, waiting > 0 and string.format('Asking for prices: %d left...', waiting) or commas(gil) .. ' gil if everything sells')
    if why then
        wrapped(c().muted, why)
    end

    if #sale.no > 0 then
        local names = {}
        for i, id in ipairs(sale.no) do
            names[i] = name_of(id)
        end

        wrapped(c().muted, 'Not sold on the auction house, left where it is: ' .. table.concat(names, ', ') .. '.')
    end

    if sale.skipped > 0 then
        wrapped(c().muted, string.format('%d signed or unreadable stack%s left where it is.', sale.skipped, sale.skipped == 1 and '' or 's'))
    end

    wrapped(c().muted, 'Prices are suggested from recent sales. Items without a price are not put up. The gil comes when they sell.')
    if out ~= nil then
        A.client.drop_sell(out) -- (after the table is drawn: it may have been the last line)
    end
end

-- One kind of item may take hundreds of listings. Count confirmed pieces, and leave enough room for Stop.
local function batch_progress(b, waiting)
    local progress
    if b.ah then
        local total = 0
        for _, row in ipairs(b.slots) do
            total = total + row.count
        end

        progress = string.format('Auction house: %d of %d pieces listed.', b.qty, total)
    elseif b.toss then
        progress = string.format('Discarding: %d of %d stacks...', b.stored, #b.slots)
    else
        progress = string.format('%s all: %d of %d stacks...', b.take and 'Withdrawing' or 'Storing', b.stored, (b.done or 0) + #b.slots)
    end

    local color = waiting and c().secondary or c().gold
    local width = math.max(s(70), math.ceil(text_size('Stop') + s(12)))
    if text_size(progress) + s(12) + width <= avail() then
        colored(color, progress)
        if A.client.stop_batch then
            same(s(12))
        end
    else
        wrapped(color, progress)
    end

    if A.client.stop_batch then
        if button(waiting and 'Stop##xt-batchstop-wait' or 'Stop##xt-batchstop', true, nil, width) then
            A.client.stop_batch()
        end

        tip('Sends nothing more. The current request still finishes. Completed transfers stay in place.')
    end
end

local function details(invEntries, troveEntries)
    local S = A.client.S
    local sel = S.sel
    local p = S.pending
    if U.drag ~= nil then
        drag_details()
        return
    end

    if p ~= nil then
        -- one transfer whose outcome is not known yet: nothing else may be sent
        -- (0.6.2) several stacks in one request: how many, not the first stack's item
        local parts = (p.op == 'putm' or p.op == 'takem') and A.client.parts and A.client.parts(p) or nil
        colored(c().gold, p.op == 'merge' and 'Merging stacks'
            or (p.op == 'fill' and 'Moving the materials from the Trove tab to Craft')
            or (parts ~= nil and string.format('%s %d stacks (%d in all)', p.op == 'putm' and 'Storing' or 'Withdrawing', #parts, p.qty or 0))
              or ((p.op == 'use' and 'Using ' or p.op == 'toss' and 'Discarding ' or p.op == 'list' and 'Listing ' or p.op == 'put' and 'Storing ' or p.op == 'move' and 'Moving ' or 'Withdrawing ') .. p.qty .. ' x ' .. name_of(p.itemId)))
        if p.state == 'absent' and p.resendAt ~= nil then
            -- (0.6.1) the server never received it: the client sends the same request again by itself in a moment
            colored(c().muted, 'The server did not receive it; sending it again...')
        elseif p.state == 'absent' then
            if button('Send again##xt-retry', true, primary()) then
                A.client.retry_pending()
            end

            same()
            if button('Cancel transfer##xt-cancel', true) then
                A.client.cancel_pending()
            end
        elseif p.state == 'unresolved' or p.state == 'conflict' then
            if button('Check now##xt-check', not A.client.busy()) then
                A.client.check_pending()
            end

            same()
            colored(c().muted, 'No other transfer can start until the server has answered.')
        else
            colored(c().muted, 'Waiting for the server...')
        end

        -- (0.6.1) Store all waits for this stack and then goes on: its progress and its Stop stay in reach
        local b = S.batch
        if b ~= nil and A.client.stop_batch then
            batch_progress(b, true)
        end

        return
    end

    -- (2026-12-28, Pyke) Discard was pressed: one question that names everything that goes
    local toss = S.tossAsk
    if toss ~= nil then
        local names, rare, ex = {}, false, false
        for i, line in ipairs(toss.lines) do
            rare, ex = rare or line.rare, ex or line.ex
            if i <= 12 then
                names[i] = name_of(line.itemId) .. ' x ' .. line.qty
            end
        end

        if #toss.lines > 12 then
            names[#names + 1] = string.format('and %d more kinds', #toss.lines - 12)
        end

        wrapped(c().bad, 'Discard ' .. table.concat(names, ', ') .. '?')
        wrapped(c().secondary, 'They are gone for good. This cannot be undone.')
        if rare or ex then
            wrapped(c().gold, 'There are ' .. (rare and ex and 'Rare and Exclusive' or (rare and 'Rare' or 'Exclusive')) .. ' items among them.')
        end

        if button(string.format('Discard %d item%s##xt-toss-yes', toss.total, toss.total == 1 and '' or 's'), A.client.blocked() == nil, nil, s(130)) then
            U.pick.trove = nil
            A.client.confirm_toss()
        end

        same()
        if button('Cancel##xt-toss-no', true) then
            A.client.cancel_toss()
        end

        if A.client.blocked() then
            wrapped(c().muted, A.client.blocked())
        end

        return
    end

    -- Merge Stacks was pressed: the question, with what the list here suggests. The numbers are an estimate; what the
    -- server did is shown when it has answered.
    local ask = S.mergeAsk
    if ask ~= nil and ask.estimate ~= nil then
        local e = ask.estimate
        colored(c().gold, 'Merge stacks?')
        wrapped(c().secondary, string.format('About %d stacks would become %d, freeing about %d slot%s.', e.stacks, e.into, e.freed, e.freed == 1 and '' or 's'))
        if button('Merge##xt-merge-yes', A.client.blocked() == nil, primary(), s(96)) then
            A.client.confirm_merge()
        end

        same()
        if button('Cancel##xt-merge-no', true) then
            A.client.cancel_merge()
        end

        wrapped(c().muted, 'An estimate from the list shown here. The server joins what its own rules allow and then says how many slots it freed. Signed, augmented and charged stacks are never joined.')
        return
    end

    -- (2026-12-10, Akiraheaven) Store all was pressed: one question for every stack of the item
    local all = S.allAsk
    if all ~= nil then
        local placeName = 'the trove'
        if A.client.where then
            local _, name = A.client.where()
            placeName = (name == 'Trove' or name == nil) and 'the trove' or name
        end

        local fromName = select(2, A.client.source())
        if all.everything then
            colored(c().gold, string.format('%s: %d stack%s?', in_craft() and 'Store all materials' or 'Store everything', #all.slots, #all.slots == 1 and '' or 's'))
        else
            icon(all.itemId, s(24))
            same()
            wrapped(c().gold, string.format('Store all %d stacks of %s?', #all.slots, name_of(all.itemId)))
        end
        wrapped(c().secondary, string.format('%d in all, from your %s into %s.', all.total, fromName, placeName))
        if button('Store all##xt-all-yes', A.client.blocked() == nil, primary(), s(96)) then
            A.client.confirm_store_all()
        end

        same()
        if button('Cancel##xt-all-no', true) then
            A.client.cancel_store_all()
        end

        local more = (S.bag or 0) == 0 and ' Then the stacks in the trove are merged (Merge stacks).' or ''
        if all.skipped > 0 then
            more = more .. string.format(' %d stack%s with data of its own (signed, augmented, charged), equipped or in use stay%s.', all.skipped,
                all.skipped == 1 and '' or 's', all.skipped == 1 and 's' or '')
        end

        wrapped(c().muted, 'One stack after the other. If the server refuses one, the rest stay where they are.' .. more)
        return
    end

    -- (2026-12-14, Hasuko / silenthill27 / Dugahst) Withdraw all was pressed: one question for every stack of the item
    local takeAll = S.takeAsk
    if takeAll ~= nil then
        icon(takeAll.itemId, s(24))
        same()
        colored(c().gold, string.format('Withdraw all %d stacks of %s?', #takeAll.slots, name_of(takeAll.itemId)))
        wrapped(c().secondary, string.format('%d in all, into your inventory.', takeAll.total))
        if button('Withdraw all##xt-takeall-yes', A.client.blocked() == nil, primary(), s(110)) then
            A.client.confirm_withdraw_all()
        end

        same()
        if button('Cancel##xt-takeall-no', true) then
            A.client.cancel_withdraw_all()
        end

        local more = ''
        if takeAll.skipped > 0 then
            more = string.format(' %d stack%s stay%s ' .. (in_craft() and 'in Craft (no room in your inventory).' or 'in the trove (no room in your inventory, or data of its own).'), takeAll.skipped,
                takeAll.skipped == 1 and '' or 's', takeAll.skipped == 1 and 's' or '')
        end

        wrapped(c().muted, 'One stack after the other. If the server refuses one, the rest stay where they are.' .. more)
        return
    end

    if S.batch ~= nil then
        batch_progress(S.batch, false)
        return
    end

    -- (0.7.0) "Move materials from the Trove" was pressed: one question
    if S.fillAsk then
        colored(c().gold, 'Move every crafting material from the Trove tab to Craft?')
        if button('Move them##xt-fill-yes', A.client.blocked() == nil, primary(), s(96)) then
            A.client.confirm_fill()
        end

        same()
        if button('Cancel##xt-fill-no', true) then
            A.client.cancel_fill()
        end

        wrapped(c().muted, 'All at once. Signed materials stay where they are.')
        return
    end

    -- (2026-12-18, Discord Miraglyth) several stacks picked on the right: what can be done with all of them
    local chosen = picks('trove')
    if chosen ~= nil and (chosen.n or 0) > 0 then
        local can = A.client.blocked() == nil
        colored(c().gold, string.format('%d picked', chosen.n))
        same(s(12))
        if button('Withdraw picked##xt-pick-take', can, nil, s(130)) then
            drop_take_picked({ keys = chosen.keys, place = S.bag })
        end

        tip('Takes them all out, as many as your inventory has room for.')
        local ids = picked_rows(chosen.keys)
        local ahVerdict, ahText = 'off', nil
        if A.client.check_sell then
            ahVerdict, ahText = A.client.check_sell(ids)
        end

        if ahVerdict ~= 'off' then
            same()
            if button('Sell on AH##xt-pick-ah', can and ahVerdict == 'ok', primary(), s(96)) then
                A.client.sell(ids)
            end

            tip(ahText or 'Puts them up on the auction house as your own listings. You see the prices first.')
        end

        local tossPicked = A.client.check_toss and A.client.check_toss(ids) or 'off' -- (it goes through the list: once a frame)
        if tossPicked ~= 'off' then
            same()
            if button('Discard picked##xt-pick-toss', can and tossPicked == 'ok', nil, s(116)) then
                A.client.toss(ids)
            end

            tip('Throws them all away. You are asked first.')
        end

        same()
        if button('Clear##xt-pick-clear', true) then
            U.pick.trove = nil
        end

        return
    end

    if sel == nil and in_craft() then
        local evVerdict, evText, plan = 'none', nil, nil
        if A.client.check_store_everything then
            evVerdict, evText, plan = A.client.check_store_everything()
        end

        if button('Store all materials##xt-everything', evVerdict == 'ok' and A.client.blocked() == nil, primary(), s(140)) then
            A.client.store_everything()
        end

        tip(evVerdict == 'ok' and plan ~= nil and string.format('Stores every crafting material on the left (%d stack%s).', #plan.slots, #plan.slots == 1 and '' or 's') or evText)
        same()
        if button('Move materials from the Trove tab##xt-fill', A.client.blocked() == nil, nil, s(230)) then
            A.client.fill()
        end

        tip('Moves every crafting material you keep in the Trove tab here, which frees its slots.')
        return
    end

    if sel == nil then
        colored(c().muted, 'Select an item on the left to store it, or on the right to take it out.')
        -- (2026-12-14, Dugahst) Store everything: every plain stack in the bag on the left, after one question
        if A.client.check_store_everything then
            local evVerdict, _, plan = A.client.check_store_everything()
            if evVerdict == 'ok' and plan ~= nil then
                same(s(12))
                if button('Store everything##xt-everything', A.client.blocked() == nil, nil, s(130)) then
                    A.client.store_everything()
                end

                tip(string.format('Stores every stack on the left (%d stack%s), one after the other. Equipped items and items with data of their own stay.',
                    #plan.slots, #plan.slots == 1 and '' or 's'))
            end
        end

        return
    end

    local why = A.client.blocked()
    if sel.side == 'inv' then
        local fromName = A.client.source and string.lower(select(2, A.client.source())) or 'inventory'
        headline(sel.id, name_of(sel.id), sel.count, fromName, sel.view, A.view.group_of(invEntries, 'i' .. tostring(sel.slot)))
        local verdict, text = A.client.check_deposit()
        -- (a plain stack can be stored in part before the server has described it: the server decides at the deposit)
        local canSplit = (sel.view ~= nil and sel.view.canSplit) or (A.client.can_split ~= nil and A.client.can_split() == true)
        if canSplit then
            quantity(sel, sel.count)
        else
            -- this stack goes as a whole (or the server has not described it yet): show what a deposit would move
            if sel.qty ~= sel.count then
                A.client.set_quantity(sel.count)
            end

            colored(c().secondary, sel.count > 1 and string.format('Quantity: %d (the whole stack)', sel.count) or 'Quantity: 1')
        end

        if S.confirm ~= nil then
            same(s(12))
            if button('Confirm deposit##xt-confirm', why == nil, primary()) then
                A.client.confirm_deposit()
            end

            same()
            if button('Cancel##xt-noconfirm', true) then
                A.client.cancel_confirm()
            end

            wrapped(c().gold, 'This is how the server describes the stack in that slot. Store it?')
            return
        end

        -- 'ahead': the server has not described this stack yet - the press is remembered and carried out when it has.
        -- 'armed': such a press was made; the button rests until the server has answered (one press, one deposit).
        local can = why == nil and (verdict == 'ok' or verdict == 'confirm' or verdict == 'ahead')
        same(s(12))
        if button('Deposit##xt-put', can, primary(), s(96)) then
            A.client.deposit()
        end

        -- (2026-12-10) Store all: every plain stack of this item in the list on the left, after one question
        if A.client.check_store_all then
            local allVerdict, allText, plan = A.client.check_store_all()
            if allVerdict == 'ok' or allVerdict == 'ask' then
                same()
                if button('Store all##xt-all', why == nil and allVerdict == 'ok', nil, s(96)) then
                    A.client.store_all()
                end

                tip(string.format('Stores all %d stacks of this item (%d in all), one after the other.', #plan.slots, plan.total))
            end
        end

        local reason = why or ((verdict ~= 'ok' and verdict ~= 'confirm' and verdict ~= 'ahead') and text or nil)
        if reason then
            wrapped(c().muted, reason)
        end
    else
        local v = sel.view
        local shown, placeName = 0, nil
        if A.client.where then
            shown, placeName = A.client.where()
        end

        headline(sel.itemId, v and v.unknown and ('Unknown item ' .. sel.itemId) or name_of(sel.itemId), sel.count, in_craft() and 'craft storage' or (shown ~= 0 and placeName or 'trove'), v,
            A.view.group_of(troveEntries, 't' .. tostring(sel.row)))
        local most = sel.count
        if v and v.stack and not in_craft() then
            most = math.min(most, v.stack)
        end

        quantity(sel, most)
        local verdict, text = A.client.check_withdraw()
        same(s(12))
        -- (2026-12-28, Xombie) Use: one of it, at once, also in a fight
        local useVerdict, useText = 'off', nil
        if A.client.check_use then
            useVerdict, useText = A.client.check_use()
        end

        if useVerdict ~= 'off' then
            if button('Use##xt-use', useVerdict == 'ok', primary(), s(56)) then
                A.client.use()
            end

            tip(useText or 'Uses one on yourself, straight from the Trove. It needs a free inventory slot. Works in a fight too; a Rare item once per fight.')
            same()
        end

        if button('Withdraw##xt-take', why == nil and (verdict == 'ok' or verdict == 'ahead'), useVerdict == 'off' and primary() or nil, s(96)) then
            A.client.withdraw()
        end

        -- (2026-12-14, Hasuko / silenthill27 / Dugahst) Withdraw all: every stack of this item, after one question
        if A.client.check_withdraw_all then
            local allVerdict, _, plan = A.client.check_withdraw_all()
            if (allVerdict == 'ok' or allVerdict == 'ask') and plan ~= nil then
                same()
                if button('Withdraw all##xt-takeall', why == nil and allVerdict == 'ok', nil, s(110)) then
                    A.client.withdraw_all()
                end

                tip(string.format(in_craft() and 'Takes %d stacks of this material (%d in all) out: as much as your inventory has room for.'
                    or 'Takes all %d stacks of this item (%d in all) out, one after the other.', #plan.slots, plan.total))
            end
        end

        -- (2026-12-14, silenthill27 / Hurami) every stack of this item up on the auction house, after the prices
        if A.client.check_sell then
            if A.client.check_sell() == 'ok' then
                same()
                if button('Sell on AH##xt-ah', why == nil, nil, s(96)) then
                    A.client.sell()
                end

                tip((in_craft() and 'Puts this material' or 'Puts every stack of this item') .. ' up on the auction house as your own listings. You see the prices first. Ctrl+click or Shift+click picks several items to sell together.')
            end
        end

        -- (2026-12-28, Pyke) throw it away: one piece, or every stack of it, after a question
        if A.client.check_toss and A.client.check_toss('all') ~= 'off' then
            local canToss, _, plan = A.client.check_toss('all')
            if sel.count > 1 or (plan ~= nil and #plan.slots > 1) then
                if button('Discard 1##xt-toss-one', why == nil and canToss == 'ok', nil, s(80)) then
                    A.client.toss('one')
                end

                tip('Throws one of them away. You are asked first.')
                same()
            end

            if button('Discard all##xt-toss-all', why == nil and canToss == 'ok', nil, s(90)) then
                A.client.toss('all')
            end

            tip(plan ~= nil and plan.total > 0 and string.format('Throws away all you keep here of this item (%d in all). You are asked first.', plan.total) or 'Throws this item away. You are asked first.')
            if A.client.move and S.bagsOff == nil and S.bags ~= nil and not in_craft() then
                same()
            end
        end

        -- Squad bags: the same stack to another place (the trove or a bag), without going through the inventory.
        -- Offered once the player has asked for the bags (the selector in the header).
        if A.client.move and S.bagsOff == nil and S.bags ~= nil and not in_craft() then
            local options = move_options()
            if #options > 0 then
                local target, known = U.moveTo, false
                for _, o in ipairs(options) do
                    known = known or o.key == target
                end

                if not known then
                    target = options[1].key
                end

                colored(c().muted, 'Move to')
                same()
                local picked = combo('xt-moveto', target, options, s(130))
                if picked ~= nil then
                    target = picked
                end

                U.moveTo = target
                same()
                local can = A.client.check_move(target)
                if button('Move##xt-move', why == nil and (can == 'ok' or can == 'ahead'), nil, s(72)) then
                    A.client.move(target)
                end

                tip('Moves this stack (the quantity chosen) straight to the place chosen, without putting it into your inventory.')
            end
        end

        if U.dropMove ~= nil and U.dropMove.sel == sel then
            wrapped(c().gold, 'Moving it as soon as the server has checked this item...')
            return
        end

        local reason = why or ((verdict ~= 'ok' and verdict ~= 'ahead') and text or nil)
        if why ~= nil and useVerdict == 'ok' then
            reason = 'In combat you can only use items from the Trove.'
        end

        if reason then
            wrapped(c().muted, reason)
        end
    end
end

-- ------------------------------------------------------------------ the window
function U.draw()
    local S = A.client.S
    local P = A.protocol

    -- header: how full the place shown is (the trove, or a squad mate's bag), Refresh, and the look
    local place, _, used, capacity = 0, 'Trove', S.info and S.info.used or nil, S.info and S.info.capacity or nil
    if A.client.where then
        place, _, used, capacity = A.client.where()
    end

    if used ~= nil and capacity ~= nil then
        local full = used >= capacity
        colored(full and c().gold or c().secondary, string.format('%d / %d slots', used, capacity))
        if full then
            tip(place == 0 and 'Your trove is full: take something out before you store more.' or 'This bag is full: take something out before you put more in.')
        end

        same(s(12))
    end

    local reading = type(S.cat) == 'table' and S.cat.loading == true
    if button('Refresh##xt-refresh', S.char ~= nil and (not A.client.busy() or reading)) then
        A.client.refresh()
    end

    -- Squad bags: which place the list shows. The mates are asked for only when the player wants them (a button
    -- first), so a player who never uses bags sends nothing for them. Not offered where the server has no bags.
    if A.client.refresh_bags and S.bagsOff == nil and S.char ~= nil and S.avail == nil then
        same(s(12))
        if S.bags == nil then
            if button('Squad bags##xt-bags', true) then
                A.client.refresh_bags()
            end

            tip('Show the bags of your squad mates here: look into one, put things in, take them out, or move them between a bag and the trove.')
        else
            local options = { { key = 0, label = 'Trove' } }
            if S.craft ~= nil then
                options[2] = { key = P.CRAFT, label = 'Craft' }
            end

            for _, b in ipairs(S.bags) do
                options[#options + 1] = { key = b.slot, label = b.slot > A.protocol.OVERFLOW and string.format('%d+ %s (squad bag)  %d/%d', b.slot - A.protocol.OVERFLOW, b.name, b.used, b.capacity)
                    or string.format('%d %s  %d/%d', b.slot, b.name, b.used, b.capacity) }
            end

            colored(c().muted, 'Show')
            same()
            local picked = combo('xt-place', S.bag or 0, options, s(170))
            if picked ~= nil then
                U.recipes = false
            end

            if picked ~= nil and picked ~= (S.bag or 0) then
                A.client.set_bag(picked)
            end

            if #S.bags == 0 then
                tip('This character has no squad mates.')
            elseif S.bagMode == false then
                tip('Your mates do not use what is in their bags in this world (an older server). You can still look into a bag and empty it.')
            else
                tip('The trove, or the bag of one squad mate. Your mates eat, drink and take medicine only out of their own bags.')
            end
        end
    end

    if A.on_theme and A.theme.ORDER then
        local options = {}
        for _, name in ipairs(A.theme.ORDER) do
            options[#options + 1] = { key = name, label = A.theme.NAMES[name] or name }
        end

        same(s(12))
        colored(c().muted, 'Theme')
        same()
        local picked = combo('xt-theme', A.theme.name, options, s(92))
        if picked and picked ~= A.theme.name then
            A.on_theme(picked)
        end
    end

    -- (2027-01-01) the size of this window's text and controls
    do
        local zoom = math.max(70, math.min(200, tonumber(pref('zoom', '100')) or 100))
        same(s(12))
        colored(c().muted, 'Zoom')
        same()
        if button('-##xt-zoomout', zoom > 70, nil, s(22)) then
            set_pref('zoom', tostring(math.max(70, zoom - 10)))
        end

        tip('Smaller text and controls.')
        same(s(3))
        if button(string.format('%d%%##xt-zoom', zoom), zoom ~= 100) then
            set_pref('zoom', '100')
        end

        tip('Back to 100 percent.')
        same(s(3))
        if button('+##xt-zoomin', zoom < 200, nil, s(22)) then
            set_pref('zoom', tostring(math.min(200, zoom + 10)))
        end

        tip('Larger text and controls.')
    end

    -- (0.6.0) XITrove's own small Trove button (the Squads | Gambits launcher has a Trove half as well)
    if A.own_button and A.on_own_button and g().Checkbox then
        same(s(12))
        local box = { A.own_button() == true }
        if g().Checkbox('Own button##xt-ownbutton', box) then
            A.on_own_button(box[1] == true)
        end

        tip('A small Trove button of its own: drag it to move it. The Squads | Gambits launcher has a Trove half too (Options there).')
    end

    -- (0.7.0, owner 2026-12-18) which drops go straight to the trove: three choices of this character, all off at first
    local drops = A.client.drops and A.client.drops() or nil
    if drops ~= nil and S.avail == nil and g().Checkbox then
        local label = 'Auto-store drops: ' .. (drops == 0 and 'off' or 'on')
        local fits = false
        if g().GetItemRectMax and g().GetWindowPos and g().GetWindowSize then
            local right, rect = pair(g().GetItemRectMax), window_rect()
            fits = right ~= nil and rect ~= nil and right + s(12) + text_size(label) + s(24) < rect[3]
        end

        if fits then
            same(s(12))
        end

        if button(label .. '##xt-drops', true, drops ~= 0 and primary() or nil) then
            U.dropsOpen = not U.dropsOpen
        end

        tip('Send what you win straight to your trove instead of your inventory.')
        if U.dropsOpen then
            for i, one in ipairs({ { 'crystals', 'Crystals', 'Crystals you win go to the Craft tab.' },
                                   { 'materials', 'Craft materials', 'Crafting materials you win go to the Craft tab.' },
                                   { 'rest', 'Everything else', 'Everything else you win goes to the Trove tab, gear too. What cannot be stored goes to your inventory.' } }) do
                if i > 1 then
                    same(s(14))
                end

                local box = { math.floor(drops / P.DROPS[one[1]]) % 2 == 1 }
                if g().Checkbox(one[2] .. '##xt-drop-' .. one[1], box) then
                    A.client.set_drop(one[1], box[1] == true)
                end

                tip(one[3])
            end

            colored(c().muted, 'For this character. Works with a full inventory too.')
        end
    end

    if S.char == nil or S.avail ~= nil then
        U.drag, U.dropMove = nil, nil -- (no lists: nothing can be dragged or dropped)
    end

    if S.char == nil then
        wrapped(c().muted, 'Log in to use your trove.')
        return
    end

    if S.avail ~= nil then
        -- this character cannot use the trove at all (visiting another world, switched off, ...): no lists, no buttons
        g().Separator()
        wrapped(S.avail == 'visitor' and c().text or c().bad, P.message(S.avail))
        return
    end

    if S.info and P.LOCKS[S.info.locked] then
        wrapped(c().gold, P.message(S.info.locked) .. ' You can look at it, but nothing can be moved until the server owner has checked it.')
    end

    g().Separator()
    local w, h = avail()
    local statusH = s(24)
    -- the details take the room they need: one line while nothing is selected, three while something is
    local busyDetails = S.sel ~= nil or S.fillAsk ~= nil or S.pending ~= nil or S.mergeAsk ~= nil or U.drag ~= nil or S.tossAsk ~= nil or S.allAsk ~= nil or S.takeAsk ~= nil or S.batch ~= nil or picks('trove') ~= nil
    local detailH = busyDetails and s(84) or s(34)
    -- (0.7.0, Discord Miraglyth 2026-12-18: "I have to scroll down every time") a question with its prices and buttons is
    -- taller than three lines: as tall as it was when last drawn, the lists keep their smallest height. Not during a
    -- drag, whose places to drop on must not move.
    if busyDetails and U.drag == nil and U.detailNeed ~= nil then
        detailH = math.max(detailH, math.min(U.detailNeed, h - statusH - s(12) - s(140)))
    end

    local panelH = math.max(s(140), h - detailH - statusH - s(12))
    local leftW = math.floor((w - s(6)) / 2)
    local invEntries, troveEntries
    local drag = can_drag()
    zones.inv, zones.trove, zones.places = nil, nil, {}
    if drag then
        follow_drop_move()
    else
        U.drag, U.dropMove = nil, nil
    end

    -- (0.8.0) the recipes take the place of the two lists
    local recipes = recipes_shown() and S.sellAsk == nil
    if A.client.recipes_view ~= nil and A.client.recipes_ready() then
        A.client.recipes_view(recipes)
    end

    if recipes then
        U.drag, U.dropMove = nil, nil
        colored(c().gold, 'Crafting')
        same()
        if g().SetCursorPosX and g().GetCursorPosX then
            g().SetCursorPosX(math.max(g().GetCursorPosX(), leftW + s(22))) -- (where they stand above the list)
        end

        place_tabs()
        A.recipe_view.draw(w, h)
    elseif S.sellAsk ~= nil then
        U.drag, U.dropMove = nil, nil
        local saleH = math.max(s(200), h - statusH - s(12))
        child('##xt-sale', { 0, saleH }, function()
            sale_panel(saleH - s(16))
        end)
    else
        child('##xt-left', { leftW, panelH }, function()
            zones.inv = drag and window_rect() or nil
            invEntries = inventory_panel(leftW - s(16), panelH - s(16))
        end)
        same()
        child('##xt-right', { 0, panelH }, function()
            zones.trove = drag and window_rect() or nil
            troveEntries = trove_panel(w - leftW - s(22), panelH - s(16))
        end)

        U.detailNeed = nil
        child('##xt-detail', { 0, detailH }, function()
            details(invEntries or {}, troveEntries or {})
            local y = g().GetCursorPosY and g().GetCursorPosY() or nil
            U.detailNeed = type(y) == 'number' and math.ceil(y + s(8)) or nil -- (where the text ended, and the frame's padding)
        end)

        if drag then
            finish_drag()
        end
    end

    local st = S.status or {}
    local mine = U.note ~= nil and clock() - U.note.at <= NOTE_SECS and U.note.text or nil
    if mine then
        wrapped(c().bad, mine)
    elseif st.text and st.text ~= '' then
        wrapped(c()[LEVEL[st.level] or 'muted'], st.text)
    elseif A.client.busy() and not reading then
        colored(c().muted, 'Talking to the server...')
    end
end

-- what recipes_ui.lua draws with
function U.helpers()
    return {
        api = function() return A end, g = g, c = c, s = s, colored = colored, wrapped = wrapped, same = same, avail = avail, child = child, text_size = text_size,
        button = button, primary = primary, tip = tip, item_tip = item_tip, icon = icon, combo = combo, combo_width = combo_width, pref = pref, set_pref = set_pref, name_of = name_of,
        craft_row = craft_row, crafts = CRAFTS, LEVEL = LEVEL, recipes = A.recipes,
        craft_name = function(i) return A.recipes.CRAFTS[i] or '?' end,
        times = function(...) return A.theme.times(...) end,
        with_colors = function(colors, fn) A.theme.with_colors(g(), colors, fn) end,
    }
end

return U
