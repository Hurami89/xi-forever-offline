--[[
bazaarboard: the XIFO Bazaar Board as a window in the game.

  /bb          show or hide the window

The list comes from the world on this PC (the server's modules/custom/late/bazaar_board.lua), through two files in
Ashita's config\addons\bazaarboard: while this window is open it keeps the time in want.txt, and the world answers with
board.json every 10 seconds. A closed window costs the world nothing. Item names and descriptions, icons and maps are
the game's own, read from your client (the maps by port\maps.lua, from the Port add-on).
Drag the bar between the list and the map to resize the list.
Map: mouse wheel zooms, drag moves. Escape closes the window.
]]

addon.name    = 'bazaarboard';
addon.author  = 'Unnamedkiller';
addon.version = '2.4.1';      -- (2.4.1) the world makes the list only while the window is open; item details from the game itself
addon.desc    = 'XIFO Bazaar Board window (/bb).';

require('common');
local imgui = require('imgui');
local bit   = require('bit');
local json  = require('json');
local settings = require('settings');
local esc   = require('xifo_escape');
local maps  = require('port.maps');       -- the game client's own maps (from the Port add-on)

-- where the world and this window meet (see the top)
local MEET = AshitaCore:GetInstallPath():gsub('[\\/]+$', '') .. '/config/addons/bazaarboard';
local WANT, BOARD = MEET .. '/want.txt', MEET .. '/board.json';

local cfg = settings.load(T{ listWidth = 340 });    -- kept between game sessions

local S = { open = { false }, data = nil, err = nil, readAt = 0, wantAt = 0, openedAt = 0, filter = { '' }, botsOnly = { false },
            pick = nil, items = {}, floor = {}, views = {} };

local WHITE, GOLD, GREY = { 0.93, 0.94, 0.98, 1 }, { 0.95, 0.82, 0.5, 1 }, { 0.6, 0.64, 0.78, 1 };
local BLUE, GREEN = { 0.62, 0.82, 1, 1 }, { 0.58, 0.88, 0.65, 1 };

local function say(text) print(('\30\81[bazaarboard]\30\01 %s'):format(text)); end
local function safe(s) return (tostring(s):gsub('%%', '%%%%')); end     -- ImGui text is a printf format
local function text(s, colour) imgui.TextColored(colour or WHITE, safe(s)); end
local function commas(n)
    local s = tostring(math.floor(tonumber(n) or 0));
    return (s:reverse():gsub('(%d%d%d)', '%1,'):reverse():gsub('^,', ''));
end
local function pair(a, b)       -- Ashita's ImGui gives a point as a table or as two numbers
    if type(a) == 'table' then return tonumber(a[1] or a.x) or 0, tonumber(a[2] or a.y) or 0; end
    return tonumber(a) or 0, tonumber(b) or 0;
end

-- ------------------------------------------------------------------ data
local function askBoard()
    local now = os.time();
    if now - S.wantAt < 10 then return; end
    S.wantAt = now;
    if ashita and ashita.fs and ashita.fs.create_directory then pcall(ashita.fs.create_directory, MEET); end
    local f = io.open(WANT, 'w');
    if f then
        f:write(tostring(now), '\n');
        f:close();
    end
end

local function readBoard()
    askBoard();
    local now = os.time();
    if now - S.readAt < 2 then return; end
    S.readAt = now;
    local f = io.open(BOARD, 'rb');
    local body = f and f:read('*a');
    if f then f:close(); end
    local ok, data = pcall(json.decode, body or '');
    if ok and type(data) == 'table' and type(data.bazaars) == 'table' and math.abs(now - (tonumber(data.time) or 0)) <= 60 then
        S.data, S.err = data, nil;
    elseif S.data and now - S.data.time > 60 then       -- (one unreadable file: the last list stays)
        S.data = nil;
    end
    if S.data == nil then
        S.err = now - S.openedAt < 20 and 'Asking your world for its bazaars...'
            or 'No list from this world. The board works in the world on this PC, not on The Hub or as a visitor in someone else\'s.';
    end
end

-- the item's name and the lines under it, from the game itself
local JOBS = { 'WAR', 'MNK', 'WHM', 'BLM', 'RDM', 'THF', 'PLD', 'DRK', 'BST', 'BRD', 'RNG', 'SAM', 'NIN', 'DRG', 'SMN', 'BLU',
    'COR', 'PUP', 'DNC', 'SCH', 'GEO', 'RUN' };
local function itemInfo(id)
    local known = S.items[id];
    if known then return known; end
    local parts = {};
    pcall(function ()
        local item = AshitaCore:GetResourceManager():GetItemById(id);
        if item == nil then return; end
        parts[1] = item.Name and item.Name[1] and tostring(item.Name[1]) or nil;
        local about = item.Description and item.Description[1] and tostring(item.Description[1]) or '';
        for line in about:gmatch('[^\r\n]+') do parts[#parts + 1] = line; end
        local mask, jobs = tonumber(item.Jobs) or 0, {};
        for i, job in ipairs(JOBS) do
            if math.floor(mask / 2 ^ i) % 2 == 1 then jobs[#jobs + 1] = job; end
        end
        if (tonumber(item.Level) or 0) > 0 and #jobs > 0 then
            parts[#parts + 1] = ('Lv. %d  %s'):format(item.Level, #jobs == #JOBS and 'All Jobs' or table.concat(jobs, ' '));
        end
    end);
    if parts[1] then S.items[id] = parts; end
    return parts;       -- name first, then the detail lines
end

-- where you are now, read from the game. Ashita's Y is north/south (the server's z).
local function me()
    local ok, found = pcall(function ()
        local mm = AshitaCore:GetMemoryManager();
        local party, ent = mm:GetParty(), mm:GetEntity();
        local i = party:GetMemberTargetIndex(0);
        return { zone = party:GetMemberZone(0), x = ent:GetLocalPositionX(i), z = ent:GetLocalPositionY(i),
            y = ent:GetLocalPositionZ(i) };
    end);
    return ok and found or nil;
end

local function distance(b, you)
    if you == nil or you.zone ~= b.zone then return nil; end
    return math.floor(math.sqrt((b.x - you.x) ^ 2 + (b.z - you.z) ^ 2) + 0.5);
end

local function who(b) return ('%s:%s'):format(tostring(b.id), tostring(b.zone)); end

local function shown(you)
    local f, out = (S.filter[1] or ''):lower(), {};
    for _, b in ipairs(S.data and S.data.bazaars or {}) do
        local hit = f == '' or (b.name .. ' ' .. (b.area or '')):lower():find(f, 1, true) ~= nil;
        for _, it in ipairs(b.items) do
            hit = hit or it.name:lower():find(f, 1, true) ~= nil;
        end
        if hit and (b.bot or not S.botsOnly[1]) then table.insert(out, b); end
    end
    table.sort(out, function (a, b)     -- your area first, nearest first
        local x, y = distance(a, you) or 1e9, distance(b, you) or 1e9;
        if x ~= y then return x < y; end
        if a.area ~= b.area then return tostring(a.area) < tostring(b.area); end
        return a.name < b.name;
    end);
    return out;
end

-- ------------------------------------------------------------------ item icons, from the game's own files
local ICON, LOADS = 20, 4;          -- size on screen; most new icons made in one frame (no stutter)
local icons, loads = {}, 0;

local function loadIcon(id)
    local ffi, d3d8 = require('ffi'), require('d3d8');
    local item = AshitaCore:GetResourceManager():GetItemById(id);
    if item == nil or item.Bitmap == nil or item.ImageSize == nil or item.ImageSize <= 0 then return nil; end
    local raw = ffi.new('IDirect3DTexture8*[1]');
    local hr = ffi.C.D3DXCreateTextureFromFileInMemoryEx(ffi.cast('IDirect3DDevice8*', d3d8.get_device()),
        item.Bitmap, item.ImageSize, 0xFFFFFFFF, 0xFFFFFFFF, 1, 0, ffi.C.D3DFMT_A8R8G8B8, ffi.C.D3DPOOL_MANAGED,
        ffi.C.D3DX_DEFAULT, ffi.C.D3DX_DEFAULT, 0xFF000000, nil, nil, raw);    -- black is the see-through colour
    if hr ~= 0 or raw[0] == nil then return nil; end
    local image = d3d8.gc_safe_release(ffi.cast('IDirect3DTexture8*', raw[0]));
    return { image = image, ptr = tonumber(ffi.cast('uint32_t', image)) };
end

-- draws the item's icon where the next line starts; true while the mouse is on it
local function icon(id)
    local t = icons[id];
    if t == nil and loads < LOADS then
        loads = loads + 1;
        local ok, made = pcall(loadIcon, id);
        t = ok and made or false;
        icons[id] = t;
    end
    local x, y = pair(imgui.GetCursorScreenPos());
    imgui.Dummy({ ICON, ICON });        -- the space is kept even without a picture, so names line up
    local hot = imgui.IsItemHovered();
    if t then
        imgui.GetWindowDrawList():AddImage(t.ptr, { x, y }, { x + ICON, y + ICON }, { 0, 0 }, { 1, 1 }, 0xFFFFFFFF);
    end
    imgui.SameLine();
    return hot;
end

-- ------------------------------------------------------------------ the list
local function tooltip(it)
    local info = itemInfo(it.id);
    imgui.BeginTooltip();
    text(info[1] or it.name, GOLD);
    for i = 2, #info do text(info[i]); end
    imgui.Separator();
    text(('%s gil each, %s for all %d'):format(commas(it.price), commas(it.price * it.qty), it.qty), GREY);
    imgui.EndTooltip();
end

local function list(rows, you)
    local area;
    for _, b in ipairs(rows) do
        if b.area ~= area then
            area = b.area;
            text(area, GOLD);
            imgui.Separator();
        end
        local d = distance(b, you);
        imgui.PushStyleColor(ImGuiCol_Text, b.bot and GREEN or BLUE);
        if imgui.Selectable(('%s%s##bb%s'):format(b.name, d and ('   ' .. d .. ' yalms') or '', who(b)), S.pick == who(b)) then
            S.pick = who(b);
            S.floor[b.zone] = nil;
            S.focus = who(b);       -- the map zooms to them
        end
        imgui.PopStyleColor(1);
        if b.message and b.message ~= '' then text('  "' .. b.message .. '"', GREY); end
        for _, it in ipairs(b.items) do
            local name = itemInfo(it.id)[1] or it.name;
            local onIcon = icon(it.id);
            text(('%s%s  -  %s g'):format(name, it.qty > 1 and (' x' .. it.qty) or '', commas(it.price)));
            if imgui.IsItemHovered() or onIcon then tooltip(it); end
        end
        imgui.Spacing();
    end
    if #rows == 0 then text('No bazaars to show.', GREY); end
end

-- ------------------------------------------------------------------ the map
local function col(r, g, b, a) return imgui.GetColorU32({ r, g, b, a or 1 }); end

-- the square as the game names it: 15 x 15 inside the map picture's 16 px frame
local function square(px, py)
    local c, r = math.floor((px - 16) / 32), math.floor((py - 16) / 32) + 1;
    if c < 0 or c > 14 or r < 1 or r > 15 then return ''; end
    return string.char(65 + c) .. '-' .. r;
end

-- which of a zone's maps a spot is on. In your own zone the game says; elsewhere, the map of the nearest
-- known landmark (a travel point or zone exit).
local function floorFor(zone, x, y, height, here)
    if here then
        local f = maps.playerFloor(x, y, height or 0);
        if f and maps.has(zone, f) then return f; end
    end
    local data = require('port.map_data');
    local best, near;
    local function try(px, py, floor)
        local d = (px - x) ^ 2 + (py - y) ^ 2;
        if maps.has(zone, floor) and (near == nil or d < near) then best, near = floor, d; end
    end
    for _, e in ipairs(data.exits[zone] or {}) do try(e[1], e[2], e[3]); end
    for _, tab in pairs(data.dest or {}) do
        for _, d in pairs(tab) do
            if d[4] == zone then try(d[1], d[2], d[3]); end
        end
    end
    return best or maps.floorOf(zone);
end

local FOCUS_ZOOM = 3.5;     -- how close a click on a seller goes

local function map(zone, rows, pick, you)
    local floors = maps.floors(zone);
    if #floors == 0 then text('The game has no map of this area.', GREY); return; end
    local here = you ~= nil and you.zone == zone;

    -- who is on which map (server z is north/south, its y the height)
    local marks = {};
    for _, b in ipairs(rows) do
        if b.zone == zone then
            table.insert(marks, { x = b.x, y = b.z, name = b.name, big = S.pick == who(b),
                floor = floorFor(zone, b.x, b.z, b.y, here), bot = b.bot });
        end
    end
    local mine = here and floorFor(zone, you.x, you.z, you.y, true) or nil;

    -- the map you chose, else the picked seller's, else yours, else the first seller's
    local floor = S.floor[zone];
    if floor == nil and pick and pick.zone == zone then floor = floorFor(zone, pick.x, pick.z, pick.y, here); end
    floor = floor or mine or (marks[1] and marks[1].floor) or floors[1];

    local v = S.views[zone];
    if v == nil then v = { cx = 256, cy = 256, zoom = 1 }; S.views[zone] = v; end
    if pick and S.focus == who(pick) and pick.zone == zone then
        local px, py = maps.project(zone, floor, pick.x, pick.z);
        if px then v.cx, v.cy, v.zoom = px, py, FOCUS_ZOOM; end
        S.focus = nil;
    end
    if imgui.Button('Reset view') then v.cx, v.cy, v.zoom, S.floor[zone] = 256, 256, 1, nil; end
    if #floors > 1 then
        for _, f in ipairs(floors) do
            imgui.SameLine();
            if imgui.Button((f == floor and ('[Map %d]') or ('Map %d')):format(f) .. '##bb_floor' .. f) then S.floor[zone] = f; end
        end
    end

    local w, h = pair(imgui.GetContentRegionAvail());
    w, h = math.max(w, 100), math.max(h, 100);
    local left, top = pair(imgui.GetCursorScreenPos());
    imgui.InvisibleButton('##bb_map', { w, h });
    local hovered, active = imgui.IsItemHovered(), imgui.IsItemActive();

    local fit = math.min(w, h) / 512;
    local scale = fit * v.zoom;
    local mx, my = pair(imgui.GetMousePos());
    local wheel = hovered and tonumber(imgui.GetIO().MouseWheel) or 0;
    if wheel ~= 0 then      -- zoom about the spot under the mouse
        local zoom = math.max(1, math.min(8, v.zoom * (wheel > 0 and 1.25 or 0.8)));
        local k = v.zoom / zoom;
        local px, py = v.cx + (mx - left - w / 2) / scale, v.cy + (my - top - h / 2) / scale;
        v.cx, v.cy, v.zoom = px + (v.cx - px) * k, py + (v.cy - py) * k, zoom;
        scale = fit * zoom;
    end
    if active then
        local dx, dy = pair(imgui.GetMouseDragDelta(0, 0));
        v.cx, v.cy = v.cx - dx / scale, v.cy - dy / scale;
        imgui.ResetMouseDragDelta(0);
    end
    v.cx, v.cy = math.max(0, math.min(512, v.cx)), math.max(0, math.min(512, v.cy));

    local function X(px) return left + w / 2 + (px - v.cx) * scale; end
    local function Y(py) return top + h / 2 + (py - v.cy) * scale; end
    local dl = imgui.GetWindowDrawList();
    dl:PushClipRect({ left, top }, { left + w, top + h }, true);
    dl:AddRectFilled({ left, top }, { left + w, top + h }, col(0.07, 0.08, 0.14));

    local tex, why = maps.texture(zone, floor);     -- the game's own picture, grid and all
    if tex then
        dl:AddImage(tex, { X(0), Y(0) }, { X(512), Y(512) }, { 0, 0 }, { 1, 1 }, 0xFFFFFFFF);
    else
        dl:AddText({ left + 10, top + 10 }, col(1, 0.6, 0.5), 'Map picture: ' .. tostring(why));
    end

    local tip;
    local function dot(x, y, fill, name, big)
        local px, py = maps.project(zone, floor, x, y);
        if px == nil then return; end
        local sx, sy = X(px), Y(py);
        dl:AddCircleFilled({ sx, sy }, big and 8 or 6, col(1, 0.97, 0.88));
        dl:AddCircleFilled({ sx, sy }, big and 6 or 4, fill);
        dl:AddText({ sx + 10, sy - 6 }, col(1, 0.97, 0.88), name);
        dl:AddText({ sx + 9, sy - 7 }, fill, name);
        if hovered and (mx - sx) ^ 2 + (my - sy) ^ 2 < 81 then tip = name .. '  (' .. square(px, py) .. ')'; end
    end
    for _, m in ipairs(marks) do
        if m.floor == floor then
            dot(m.x, m.y, m.bot and col(0.1, 0.45, 0.2) or col(0.1, 0.3, 0.75), m.name, m.big);
        end
    end
    if here and mine == floor then dot(you.x, you.z, col(0.78, 0.12, 0.08), 'You'); end
    dl:PopClipRect();

    if tip then
        imgui.BeginTooltip(); text(tip); imgui.EndTooltip();
    end
end

-- ------------------------------------------------------------------ the window
-- the bar between the list and the map: drag it to make the list wider or narrower
local function splitter()
    local w = pair(imgui.GetContentRegionAvail());
    local most = math.max(200, w - 260);     -- always leave room for the map
    cfg.listWidth = math.max(200, math.min(most, cfg.listWidth));
    return cfg.listWidth;
end

local function bar()
    local x, y = pair(imgui.GetCursorScreenPos());
    local _, h = pair(imgui.GetContentRegionAvail());
    h = math.max(h, 50);
    imgui.InvisibleButton('##bb_split', { 8, h });
    local active, hot = imgui.IsItemActive(), imgui.IsItemHovered();
    if active then
        local dx = pair(imgui.GetMouseDragDelta(0, 0));
        cfg.listWidth = cfg.listWidth + dx;
        imgui.ResetMouseDragDelta(0);
        S.resized = true;
    elseif S.resized then
        S.resized = false;
        settings.save();
    end
    local c = (active or hot) and col(0.95, 0.82, 0.5) or col(0.25, 0.3, 0.5);
    imgui.GetWindowDrawList():AddRectFilled({ x + 2, y }, { x + 6, y + h }, c);
end

local function draw()
    loads = 0;
    readBoard();
    local you = me();
    imgui.SetNextWindowSize({ 900, 560 }, ImGuiCond_FirstUseEver);
    if imgui.Begin('XIFO Bazaar Board###bazaarboard', S.open, ImGuiWindowFlags_NoCollapse) then
        esc.window(imgui, 'bazaarboard', S.open);
        if S.err then imgui.TextWrapped(safe(S.err)); end
        imgui.PushItemWidth(220);
        imgui.InputText('Search##bb', S.filter, 64);
        imgui.PopItemWidth();
        imgui.SameLine();
        imgui.Checkbox('Bots and AFK shops only', S.botsOnly);

        local rows = shown(you);
        local pick;
        for _, b in ipairs(rows) do
            if who(b) == S.pick then pick = b; end
        end

        local width = splitter();
        if imgui.BeginChild('##bb_list', { width, 0 }, rawget(_G, 'ImGuiChildFlags_Borders') or 1) then
            list(rows, you);
        end
        imgui.EndChild();
        imgui.SameLine(0, 0);
        bar();
        imgui.SameLine(0, 0);
        local fixed = bit.bor(ImGuiWindowFlags_NoScrollbar or 8, ImGuiWindowFlags_NoScrollWithMouse or 16);
        if imgui.BeginChild('##bb_side', { 0, 0 }, rawget(_G, 'ImGuiChildFlags_Borders') or 1, fixed) then
            -- the picked seller's area, else yours, else the first seller's
            local zone = pick and pick.zone or (you and #maps.floors(you.zone) > 0 and you.zone) or (rows[1] and rows[1].zone);
            if zone then map(zone, rows, pick, you); end
        end
        imgui.EndChild();
    end
    imgui.End();
end

esc.register('bazaarboard');

ashita.events.register('load', 'bazaarboard_load', function () say('/bb opens the Bazaar Board.'); end);

ashita.events.register('unload', 'bazaarboard_unload', function () maps.release(); settings.save(); end);
settings.register('settings', 'bazaarboard_settings', function (s) if s then cfg = s; end end);

ashita.events.register('d3d_present', 'bazaarboard_present', function ()
    esc.frame();
    if S.open[1] then
        draw();
    elseif maps.cached() > 0 then
        maps.release();     -- no map picture stays in memory while the window is closed
    end
end);

ashita.events.register('command', 'bazaarboard_command', function (e)
    local args = e.command:args();
    if #args == 0 or args[1]:lower() ~= '/bb' then return; end
    e.blocked = true;
    S.open[1] = not S.open[1];
    S.readAt, S.wantAt, S.openedAt = 0, 0, os.time();
end);
