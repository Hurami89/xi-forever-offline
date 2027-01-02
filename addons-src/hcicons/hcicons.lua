--[[
hcicons 1.9.1  (XI: Forever Offline, 2026-11-23; 1.6 2026-11-24: the game's own copy of "!hcicons" is hidden too;
1.8 2026-12-15: Era characters too: the game draws their hourglass shield in the link-dead mark's place)

1.9.1 (2026-12-19): the number of letters in the name font is two bytes in the game's memory. 1.9 read four, and the
two beside it are not always zero (0xFFFF on Hurami's PC: "4294901928 letters, not 168"), so the shields were switched
off although the font had every letter. Only the two bytes are compared now.

1.9 (2026-12-18): the shields get letters of their own. The marks beside a name are letters of the game's name font,
and the launcher now adds 22 letters to it (0xB2 to 0xC7), each drawing an empty cell of the game's icon sheet; the
six shields are painted in the first six. One routine of the game picks the letter for a character. When the server
says it no longer lends the game's own marks to the modes (its list starts "~own~"), this add-on puts five bytes at
the start of that routine that jump to a few instructions of its own: for a character in the list below, the mode's
letter is the name plate's second mark (the game's own rule leaves that one empty, so a bazaar bag and a shield show
together), and the one mark wherever the game shows a single mark and has none of its own. Everyone else, and
everything else, goes through the game's routine unchanged. It only does this when the routine is found by its
pattern, starts with the expected bytes, and the name font in the game's memory holds all the added letters;
otherwise nothing is touched and it says why once. Unloading the add-on puts the five bytes back.
"/hcicons marks" says whether the game is drawing the shields this way.
Since 1.5 the game itself draws the mode's shield beside the name (the launcher puts the shields in the game's own
icon sheet, and the server shows them like the bazaar mark), so this add-on no longer draws over names by default.
It keeps the party-list column below, and "/hcicons names plate" or "/hcicons names float" brings back its own
drawing (beside the name or floating over the head). The old text:
Shows the mode's icon beside the name of every Iron, Steel, Silver and Randomized character near you, where the
game's own bazaar and seeking-party icons sit, always on (the shields in this add-on's icons folder: iron.png,
steel.png, silver.png, random.png). The one you target gets a frame in its mode's colour; Random's shield slowly
shifts colour; past 35 yalms they fade out. "/hcicons style float" shows bigger glowing icons over the heads instead.
Without the pictures it falls back to a text badge.
The launcher switches it on once; a player who turns it off in OPTIONS > Addons keeps it off.

How it knows: when you arrive in an area it asks the server (the command !hcicons, which only this add-on sends), and the
server answers with one hidden line naming the hardcore characters there ("[HC-ICONS] Name=1,Other=3"). When a hardcore
character arrives later, the server sends another. Those lines are never shown in the chat log.

  /hcicons            on / off (for this session)
  /hcicons list       the hardcore characters this add-on knows about here
  /hcicons marks      (1.9) whether the game is drawing the shields from letters of their own, or why not
  /hcicons names off | plate | float    the add-on's own marks over names: none (default since 1.5), beside the name, or over the head
  /hcicons size N     the name-plate icon's size in px (default 18)
  /hcicons nudge N    move the name-plate icon up (negative) or down in px, to line it up with the name
  /hcicons height N   how far above the feet a Hume's name sits, in yalms (default 2.4; negative if it shows at the
                      feet). Other races are scaled from it (1.8: a Tarutaru's is 0.42 of it)

Party list (1.4): a small column of icons, one row per party member, that you put beside your party list (the game's
own or XIUI's; they sit in different places, so you place it once). It only shows when someone in the party has a mode.
  /hcicons party        on / off
  /hcicons party move   the column follows the mouse; click where it goes (it is kept)
  /hcicons party row N  the height of one party row in px (default 20), to match your party list
  /hcicons party size N the icons' size in px (default 16)
  /hcicons party flip   you at the bottom instead of the top (or back)

Nothing is sent anywhere but your own world's server.
]]

addon.name    = 'hcicons';
addon.author  = 'XI: Forever Offline';
addon.version = '1.9.1';
addon.desc    = 'Icons over the heads of Iron, Steel, Silver, Randomized and Era characters.';
addon.link    = 'https://xiforever.com';

require('common');
local ffi = require('ffi');

local imgui, d3d8;
do
    local ok, mod = pcall(require, 'imgui');
    if ok then imgui = mod; end
    ok, mod = pcall(require, 'd3d8');
    if ok then d3d8 = mod; end
end

local MARK = '[HC-ICONS]';
local MODES = {
    [1] = { text = 'IRON',   fill = { 0.42, 0.44, 0.50, 0.92 }, edge = { 0.86, 0.88, 0.92, 1.0 } },
    [2] = { text = 'STEEL',  fill = { 0.16, 0.30, 0.52, 0.92 }, edge = { 0.60, 0.76, 0.96, 1.0 } },
    [3] = { text = 'SILVER', fill = { 0.46, 0.06, 0.08, 0.92 }, edge = { 0.94, 0.94, 0.98, 1.0 } },
    [4] = { text = 'RANDOM', fill = { 0.30, 0.16, 0.56, 0.92 }, edge = { 0.86, 0.76, 1.00, 1.0 } },
    -- (1.9) 5: Randomized with permadeath, once the server lists it apart; the party column shows Randomized's shield
    [5] = { text = 'RANDOM', fill = { 0.30, 0.16, 0.56, 0.92 }, edge = { 0.86, 0.76, 1.00, 1.0 } },
    [6] = { text = 'ERA',    fill = { 0.36, 0.20, 0.08, 0.92 }, edge = { 0.98, 0.82, 0.48, 1.0 } },
    -- (2026-12-18, Hurami) 7: Era+, an Era character at 2x rates (the server lists it apart; its own shield, icons\\era_plus.png)
    [7] = { text = 'ERA+',   fill = { 0.40, 0.24, 0.06, 0.92 }, edge = { 1.00, 0.90, 0.56, 1.0 } },
};
local FILES = { [1] = 'iron', [2] = 'steel', [3] = 'silver', [4] = 'random', [5] = 'random', [6] = 'era', [7] = 'era_plus' };
-- (1.8, 2026-12-15) how high the name sits for each race, against a Hume's (S.height): a Tarutaru's shield floated
-- far above its name. Measured on a Tarutaru (0.42); the others from the races' heights.
-- 1 Hume m, 2 Hume f, 3 Elvaan m, 4 Elvaan f, 5 Tarutaru m, 6 Tarutaru f, 7 Mithra, 8 Galka
local RACE_HEIGHT = { [1] = 1.0, [2] = 0.94, [3] = 1.12, [4] = 1.06, [5] = 0.42, [6] = 0.42, [7] = 0.9, [8] = 1.15 };                                       -- the server's [HC]Mode for Era (5 is not a mode of its own)
local ICON_SIZE = 34;

local S = { on = true, known = {}, ask_at = 0, height = 2.4, warned = false, range = 45,
            own = false,          -- (1.9) the server no longer lends the game's marks: the shields are letters of their own
            names = 'off',        -- the add-on's own marks over names (1.5: the game draws the mode's mark itself)
                                  -- 'plate': a small icon beside the name; 'float': a bigger glowing icon over the head
            plate = 18,           -- the icon's size in plate style (px)
            charw = 7.0,          -- about how wide one letter of the name plate is (px), to find the name's left edge
            plate_dy = 0,         -- move the plate icon up (-) or down (+) in px
            party = 1, party_x = -1, party_y = -1, party_row = 20, party_size = 16, party_up = 0,
            party_moving = false };

local function mem() return AshitaCore:GetMemoryManager(); end

-- your placement (style, size, nudge, height) is kept in config/addons/hcicons/settings.txt
local KEEP = { 'names', 'plate', 'plate_dy', 'height', 'charw', 'party', 'party_x', 'party_y', 'party_row', 'party_size', 'party_up' };
local function settings_path()
    return AshitaCore:GetInstallPath() .. '\\config\\addons\\hcicons\\settings.txt';
end
local function load_settings()
    pcall(function()
        local handle = io.open(settings_path(), 'r');
        if handle == nil then return; end
        for line in handle:lines() do
            local k, v = line:match('^(%w+)=(.+)$');
            for _, key in ipairs(KEEP) do
                if k == key then S[key] = tonumber(v) or v; end
            end
        end
        handle:close();
    end);
end
local function save_settings()
    pcall(function()
        ashita.fs.create_directory(AshitaCore:GetInstallPath() .. '\\config\\addons\\hcicons');
        local handle = io.open(settings_path(), 'w');
        if handle == nil then return; end
        for _, key in ipairs(KEEP) do handle:write(key .. '=' .. tostring(S[key]) .. '\n'); end
        handle:close();
    end);
end

local function say(text)
    print('\31\200[hcicons]\31\130 ' .. text);
end

local function ask_soon(seconds)
    S.ask_at = os.clock() + (seconds or 4);
end

-----------------------------------------------------------------------
-- the server's hidden lines
-----------------------------------------------------------------------
local function read_line(text)
    local start = text:find(MARK, 1, true);
    if not start then return false; end
    local body = text:sub(start + #MARK):gsub('^%s+', '');
    local reset = body:sub(1, 1) == '!';            -- "!..." = the whole list for this area
    if reset then
        S.known = {};
        body = body:sub(2);
        S.own = body:sub(1, 5) == '~own~';          -- (1.9) a server that leaves the game's own marks alone says so
    end
    for name, mode in body:gmatch('([A-Za-z]+)=(%d)') do
        mode = tonumber(mode);
        S.known[name:lower()] = mode and MODES[mode] ~= nil and mode or nil;
    end
    S.list_changed = true;                          -- (1.9) the letters follow at the next frame
    return true;
end

ashita.events.register('text_in', 'hcicons_text_in', function(e)
    local text = e.message_modified or e.message or '';
    if text:find(MARK, 1, true) then
        pcall(read_line, text);
        e.blocked = true;
    elseif text:find('!hcicons', 1, true) then
        -- (1.6, Rysan and others 2026-11-24) the game prints its own copy of what this add-on says ("Name : !hcicons");
        -- the server answers it fine, so that copy is only noise
        e.blocked = true;
    end
end);

ashita.events.register('packet_in', 'hcicons_packet_in', function(e)
    if e.id == 0x00A then                           -- arrived in an area: ask what hardcore characters are here
        -- (1.9) with letters of their own the list is what shows the shields, so it stays until the new area's list
        -- arrives a few seconds later (which replaces it): your own shield and your party's are there at once
        if not S.own then S.known = {}; end
        ask_soon(5);
    end
end);

ashita.events.register('load', 'hcicons_load', function()
    load_settings();
    ask_soon(3);
end);

ashita.events.register('unload', 'hcicons_unload', function()
    if S.native_remove then pcall(S.native_remove); end    -- (1.9) the game's mark routine as it was
end);

-----------------------------------------------------------------------
-- 1.9: the shields as letters of their own, drawn by the game
-----------------------------------------------------------------------
pcall(ffi.cdef, 'void* VirtualAlloc(void* addr, uint32_t size, uint32_t kind, uint32_t protect);');
pcall(ffi.cdef, 'int VirtualProtect(void* addr, uint32_t size, uint32_t protect, uint32_t* old);');

local LETTERS = { [1] = 0xB2, [2] = 0xB3, [3] = 0xB4, [4] = 0xB5, [5] = 0xB6, [6] = 0xB7, [7] = 0xB8 };   -- mode -> its letter (7: Era+, 2026-12-18)
local PICKER_PATTERN = '8B4424045685C00F85????????8BB124010000F7C600000004';   -- the routine that picks a mark
local PICKER_START   = { 0x8B, 0x44, 0x24, 0x04, 0x56 };                        -- mov eax,[esp+4] / push esi
local PLATE_PATTERN  = '8A4434108BCD5056E8????????84C08807';                    -- the name plate asking for its marks
local FONT_PATTERN   = '8B44240485C07C0D83F8127D088B0485';                      -- the routine that hands out the fonts
local FONT_LETTERS   = 0x92 + 22;                   -- the game's own letters and the launcher's 22
local LIST_AT, LIST_SIZE = 0x100, 0x900;            -- one byte per character index, after the instructions

local N = { ok = false, never = false, why = 'the server shows the shields the old way', picker = 0, cave = 0,
            next_try = 0, tick = 0, dirty = true, filled = false, force = false, told = false };

--BUILD-BEGIN
local function le32(value)
    value = value % 4294967296;
    local b0 = value % 256; value = (value - b0) / 256;
    local b1 = value % 256; value = (value - b1) / 256;
    local b2 = value % 256; value = (value - b2) / 256;
    return string.char(b0, b1, b2, value % 256);
end

-- The instructions the game's mark routine jumps to, and the five bytes that make it jump.
--   cave: where they go; list: the byte-per-character list; picker: the game's routine;
--   plate: where the routine returns to when the name plate asks for its first mark.
local function build(cave, list, picker, plate)
    local code = string.char(
        0x8B, 0x44, 0x24, 0x04,                 -- 00 mov eax,[esp+4]      which mark is asked for
        0x83, 0xF8, 0x01,                       -- 04 cmp eax,1
        0x74, 0x37,                             -- 07 je second            the name plate's second mark: ours
        0x85, 0xC0,                             -- 09 test eax,eax
        0x75, 0x4B,                             -- 0B jne game
        0x81, 0x3C, 0x24) .. le32(plate) ..     -- 0D cmp [esp],plate      the name plate's first mark:
        string.char(
        0x74, 0x42,                             -- 14 je game              the game's own
        0x51,                                   -- 16 push ecx             anywhere else one mark is shown:
        0xFF, 0x74, 0x24, 0x0C,                 -- 17 push [esp+0xC]       the game's own first
        0x6A, 0x00,                             -- 1B push 0
        0xE8, 0x36, 0x00, 0x00, 0x00,           -- 1D call game
        0x59,                                   -- 22 pop ecx
        0x84, 0xC0,                             -- 23 test al,al
        0x75, 0x11,                             -- 25 jne done
        0x8B, 0x41, 0x74,                       -- 27 mov eax,[ecx+0x74]   and ours when it has none
        0x3D, 0x00, 0x09, 0x00, 0x00,           -- 2A cmp eax,0x900
        0x73, 0x0A,                             -- 2F jae none
        0x0F, 0xB6, 0x80) .. le32(list) ..      -- 31 movzx eax,byte [eax+list]
        string.char(
        0xC2, 0x08, 0x00,                       -- 38 done: ret 8
        0x33, 0xC0,                             -- 3B none: xor eax,eax
        0xC2, 0x08, 0x00,                       -- 3D ret 8
        0x8B, 0x41, 0x74,                       -- 40 second: mov eax,[ecx+0x74]
        0x3D, 0x00, 0x09, 0x00, 0x00,           -- 43 cmp eax,0x900
        0x73, 0x0E,                             -- 48 jae game
        0x0F, 0xB6, 0x80) .. le32(list) ..      -- 4A movzx eax,byte [eax+list]
        string.char(
        0x84, 0xC0,                             -- 51 test al,al
        0x74, 0x03,                             -- 53 je game
        0xC2, 0x08, 0x00,                       -- 55 ret 8
        0x8B, 0x44, 0x24, 0x04,                 -- 58 game: the two instructions the jump replaced
        0x56,
        0xE9) .. le32((picker + 5) - (cave + 0x62));   -- 5D jmp back into the game's routine
    local hook = string.char(0xE9) .. le32(cave - (picker + 5));
    return code, hook;
end
--BUILD-END

local function write_code(address, bytes)
    local old = ffi.new('uint32_t[1]');
    ffi.C.VirtualProtect(ffi.cast('void*', address), #bytes, 0x40, old);
    ffi.copy(ffi.cast('uint8_t*', address), bytes, #bytes);
    ffi.C.VirtualProtect(ffi.cast('void*', address), #bytes, old[0], old);
end

local function list_ptr()
    return ffi.cast('uint8_t*', N.cave + LIST_AT);
end

-- 'ok', 'later' (the game is still starting) or 'never' (not this game: N.why says what)
local function native_install()
    local hit = ashita.memory.find('FFXiMain.dll', 0, FONT_PATTERN, 0x10, 0);
    if hit == nil or hit == 0 then N.why = 'this game version hands out its fonts another way'; return 'never'; end
    local fonts = ashita.memory.read_uint32(hit);
    local font = fonts ~= 0 and ashita.memory.read_uint32(fonts) or 0;
    if font == nil or font == 0 then N.why = 'the game has not loaded its name font yet'; return 'later'; end
    if ashita.memory.read_uint32(font + 4) ~= 0x746E6F66 then N.why = 'the name font is not where it is expected'; return 'never'; end
    local letters = ashita.memory.read_uint32(font + 0x1C) % 0x10000;   -- (1.9.1) the count is the low two bytes
    if letters ~= FONT_LETTERS then
        N.why = string.format('the name font has %d letters, not %d (the launcher adds the missing ones at PLAY)', letters, FONT_LETTERS);
        return 'never';
    end
    local picker = ashita.memory.find('FFXiMain.dll', 0, PICKER_PATTERN, 0, 0);
    if picker == nil or picker == 0 then N.why = 'the routine that picks a mark was not found in this game version'; return 'never'; end
    for i = 1, #PICKER_START do
        if ashita.memory.read_uint8(picker + i - 1) ~= PICKER_START[i] then
            N.why = 'the routine that picks a mark does not start as expected';
            return 'never';
        end
    end
    local plate = ashita.memory.find('FFXiMain.dll', 0, PLATE_PATTERN, 13, 0);
    if plate == nil or plate == 0 then N.why = 'the name plate was not found in this game version'; return 'never'; end
    local memory = ffi.C.VirtualAlloc(nil, 0x2000, 0x3000, 0x40);
    if memory == nil then N.why = 'no memory for the patch'; return 'never'; end
    N.cave = tonumber(ffi.cast('uintptr_t', memory));
    N.picker = picker;
    local code, hook = build(N.cave, N.cave + LIST_AT, picker, plate);
    if #code > LIST_AT or #hook ~= #PICKER_START then N.why = 'the patch is not the expected size'; return 'never'; end
    ffi.copy(ffi.cast('uint8_t*', N.cave), code, #code);
    write_code(picker, hook);
    N.why = '';
    return 'ok';
end

local function native_remove()
    if not N.ok then return; end
    local bytes = '';
    for i = 1, #PICKER_START do bytes = bytes .. string.char(PICKER_START[i]); end
    write_code(N.picker, bytes);
    N.ok = false;
end

-- Called every frame: keeps the list in step with who is here. Cheap: the walk over the characters runs when the
-- server's list changed, and otherwise every tenth frame (people coming into view).
local function native_frame()
    local want = S.on and (S.own or N.force);
    if want and not N.ok and not N.never and os.clock() >= N.next_try then
        local done, result = pcall(native_install);
        if not done then N.why = tostring(result); result = 'never'; end
        N.ok, N.never = result == 'ok', result == 'never';
        N.next_try = os.clock() + 2;
        N.dirty = true;
        if N.never and not N.told then
            N.told = true;
            say('The shields beside names are off: ' .. N.why .. '.');
        end
    end
    if not N.ok then return; end
    if not want then
        if N.filled then ffi.fill(list_ptr(), LIST_SIZE, 0); N.filled = false; end
        return;
    end
    N.tick = N.tick + 1;
    if not N.dirty and N.tick % 10 ~= 0 then return; end
    N.dirty = false;
    local ent = mem():GetEntity();
    local list = list_ptr();
    local any = false;
    for index = 0x400, 0x6FF do                     -- the player characters
        local letter = 0;
        if ent:GetRenderFlags0(index) ~= 0 then
            local name = ent:GetName(index);
            local mode = name ~= nil and name ~= '' and S.known[name:lower()] or nil;
            letter = mode ~= nil and LETTERS[mode] or 0;
        end
        list[index] = letter;
        if letter ~= 0 then any = true; end
    end
    N.filled = any;
end
S.native_remove = native_remove;

-----------------------------------------------------------------------
-- where a point of the world is on the screen
-----------------------------------------------------------------------
local device;
local function get_device()
    if device == nil and d3d8 ~= nil and type(d3d8.get_device) == 'function' then
        local ok, value = pcall(d3d8.get_device);
        if ok then device = value; end
    end
    return device;
end

local function pick(a, b)                           -- (hr, value) or (value) from a d3d8 call
    if type(a) == 'number' and b ~= nil then return b; end
    return a;
end

local function project(x, y, z)
    local dev = get_device();
    if dev == nil then return nil; end
    local view = pick(dev:GetTransform(ffi.C.D3DTS_VIEW));
    local proj = pick(dev:GetTransform(ffi.C.D3DTS_PROJECTION));
    local vp = pick(dev:GetViewport());
    if view == nil or proj == nil or vp == nil then return nil; end
    -- world -> view
    local vx = x * view._11 + y * view._21 + z * view._31 + view._41;
    local vy = x * view._12 + y * view._22 + z * view._32 + view._42;
    local vz = x * view._13 + y * view._23 + z * view._33 + view._43;
    -- view -> clip
    local cx = vx * proj._11 + vy * proj._21 + vz * proj._31 + proj._41;
    local cy = vx * proj._12 + vy * proj._22 + vz * proj._32 + proj._42;
    local cw = vx * proj._14 + vy * proj._24 + vz * proj._34 + proj._44;
    if cw <= 0.1 then return nil; end               -- behind the camera
    local sx = vp.X + (cx / cw + 1) * 0.5 * vp.Width;
    local sy = vp.Y + (1 - cy / cw) * 0.5 * vp.Height;
    return sx, sy;
end

-----------------------------------------------------------------------
-- the icons (pictures in the icons folder, loaded once)
-----------------------------------------------------------------------
local textures, tried = {}, {};

local function texture(mode)
    if textures[mode] ~= nil or tried[mode] then return textures[mode]; end
    tried[mode] = true;
    local ok, value = pcall(function()
        local path = string.format('%s\\icons\\%s.png', addon.path, FILES[mode]);
        local handle = io.open(path, 'rb');
        if handle == nil then return nil; end
        local data = handle:read('*a');
        handle:close();
        local dev = get_device() or AshitaCore:GetDirect3DDevice();
        if dev == nil or data == nil or #data == 0 then return nil; end
        local raw = ffi.new('IDirect3DTexture8*[1]');
        local result = ffi.C.D3DXCreateTextureFromFileInMemoryEx(ffi.cast('IDirect3DDevice8*', dev), data, #data,
            0xFFFFFFFF, 0xFFFFFFFF, 1, 0, ffi.C.D3DFMT_A8R8G8B8, ffi.C.D3DPOOL_MANAGED,
            ffi.C.D3DX_DEFAULT, ffi.C.D3DX_DEFAULT, 0x00000000, nil, nil, raw);
        if result ~= 0 or raw[0] == nil then return nil; end
        local image = d3d8.gc_safe_release(ffi.cast('IDirect3DTexture8*', raw[0]));
        return { image = image, ptr = tonumber(ffi.cast('uint32_t', image)) };
    end);
    textures[mode] = ok and value or nil;
    return textures[mode];
end

-----------------------------------------------------------------------
-- drawing
-----------------------------------------------------------------------
local function colour(c)
    return imgui.GetColorU32(c);
end

-- Random's icon slowly shifts colour, the way its die would roll
local function random_tint()
    local t = os.clock() * 0.8;
    return { 0.80 + 0.20 * math.sin(t), 0.80 + 0.20 * math.sin(t + 2.1), 0.80 + 0.20 * math.sin(t + 4.2), 1.0 };
end

-- the icon: a soft glow in the mode's colour, a shadow, the shield, a slow float. Closer = bigger; far away it fades.
local GLOW = { [1] = { 0.80, 0.82, 0.88 }, [2] = { 0.45, 0.70, 1.00 }, [3] = { 1.00, 0.30, 0.32 }, [4] = { 0.85, 0.60, 1.00 },
               [5] = { 0.85, 0.60, 1.00 }, [6] = { 0.98, 0.80, 0.42 }, [7] = { 1.00, 0.88, 0.50 } };

local function icon(list, x, y, mode, size, alpha, targeted)
    local tex = texture(mode);
    if tex == nil then return false; end
    local bob = math.sin(os.clock() * 2.0 + x * 0.01) * 2;
    local half = size / 2;
    local top = y - size + bob;
    local g = GLOW[mode];
    local glow = (targeted and 0.55 or 0.30) * alpha;
    list:AddCircleFilled({ x, top + half }, half * (targeted and 1.15 or 0.95), colour({ g[1], g[2], g[3], glow * 0.5 }), 24);
    list:AddCircleFilled({ x, top + half }, half * 0.70, colour({ g[1], g[2], g[3], glow }), 24);
    list:AddImage(tex.ptr, { x - half + 2, top + 3 }, { x + half + 2, top + size + 3 }, { 0, 0 }, { 1, 1 }, colour({ 0, 0, 0, 0.55 * alpha }));
    local tint = mode == 4 and random_tint() or { 1, 1, 1, 1 };
    tint[4] = alpha;
    list:AddImage(tex.ptr, { x - half, top }, { x + half, top + size }, { 0, 0 }, { 1, 1 }, colour(tint));
    if targeted then                                 -- the one you target: its mode's name under the icon
        local text = MODES[mode].text;
        local tw = imgui.CalcTextSize(text);
        list:AddText({ x - tw / 2 + 1, top + size + 3 }, colour({ 0, 0, 0, 0.8 * alpha }), text);
        list:AddText({ x - tw / 2, top + size + 2 }, colour({ g[1], g[2], g[3], alpha }), text);
    end
    return true;
end

local function badge(list, x, y, mode)
    local m = MODES[mode];
    local tw = imgui.CalcTextSize(m.text);
    local w, h = tw + 12, 18;
    local x1, y1 = x - w / 2, y - h;
    list:AddRectFilled({ x1, y1 }, { x1 + w, y1 + h }, colour(m.fill), 3);
    list:AddRect({ x1, y1 }, { x1 + w, y1 + h }, colour(m.edge), 3, 0, 1.5);
    list:AddText({ x1 + 6, y1 + 2 }, colour({ 1, 1, 1, 1 }), m.text);
end

-- plate style: like the game's own name-plate icons (bazaar, seeking party): small, steady, just left of the name
local function plate_icon(list, x, y, mode, alpha, name, targeted)
    local tex = texture(mode);
    if tex == nil then return false; end
    local size = S.plate;
    local nameHalf = #name * S.charw / 2;
    local x2 = x - nameHalf - 3;                     -- right edge of the icon, a little left of the name
    local top = y - size / 2 + S.plate_dy;
    list:AddImage(tex.ptr, { x2 - size + 1, top + 1 }, { x2 + 1, top + size + 1 }, { 0, 0 }, { 1, 1 }, colour({ 0, 0, 0, 0.6 * alpha }));
    local tint = mode == 4 and random_tint() or { 1, 1, 1, 1 };
    tint[4] = alpha;
    list:AddImage(tex.ptr, { x2 - size, top }, { x2, top + size }, { 0, 0 }, { 1, 1 }, colour(tint));
    if targeted then
        local g = GLOW[mode];
        list:AddRect({ x2 - size - 2, top - 2 }, { x2 + 2, top + size + 2 }, colour({ g[1], g[2], g[3], 0.9 * alpha }), 3, 0, 1.5);
    end
    return true;
end

local function my_index()
    local ok, index = pcall(function() return mem():GetParty():GetMemberTargetIndex(0); end);
    return ok and index or nil;
end

local function target_index()
    local ok, index = pcall(function()
        local tgt = mem():GetTarget();
        return tgt:GetIsSubTargetActive() == 1 and tgt:GetTargetIndex(1) or tgt:GetTargetIndex(0);
    end);
    return ok and index or nil;
end

-----------------------------------------------------------------------
-- party list column (1.4)
-----------------------------------------------------------------------
local function party_rows()
    local rows, any = {}, false;
    local party = mem():GetParty();
    for i = 0, 5 do
        if party:GetMemberIsActive(i) == 1 then
            local name = party:GetMemberName(i) or '';
            local mode = S.known[name:lower()] or 0;
            if mode > 0 then any = true; end
            rows[#rows + 1] = mode;
        end
    end
    return rows, any;
end

local function screen_size()
    local ok, w, h = pcall(function()
        local io = imgui.GetIO();
        return io.DisplaySize.x, io.DisplaySize.y;
    end);
    if ok and w and h and w > 0 then return w, h; end
    return 1280, 720;
end

local function draw_party(list)
    if S.party == 0 then return; end
    local rows, any = party_rows();
    if not any and not S.party_moving then return; end
    if #rows == 0 then rows = { 0 }; end
    local W, H = screen_size();
    local row, size = S.party_row, S.party_size;
    local x, y = S.party_x, S.party_y;
    if S.party_moving then
        local mx, my = 0, 0;
        pcall(function()
            local pos = imgui.GetMousePos();
            if type(pos) == 'table' then mx, my = pos[1] or pos.x, pos[2] or pos.y; else mx, my = imgui.GetMousePos(); end
        end);
        x, y = mx - size / 2, my - row / 2;
        if imgui.IsMouseClicked(0) then
            S.party_x, S.party_y, S.party_moving = math.floor(x), math.floor(y), false;
            save_settings();
            say('The party column stays here. /hcicons party row N lines the rows up with your party list.');
        end
    end
    if x < 0 or y < 0 then                           -- not placed yet: beside the right edge, above the chat corner
        x = W - 200;
        y = H - 60 - #rows * row;
    end
    for n = 1, #rows do
        local mode = rows[S.party_up == 1 and (#rows - n + 1) or n];
        local top = y + (n - 1) * row + (row - size) / 2;
        if mode > 0 then
            local tex = texture(mode);
            if tex ~= nil then
                local tint = mode == 4 and random_tint() or { 1, 1, 1, 1 };
                list:AddImage(tex.ptr, { x + 1, top + 1 }, { x + size + 1, top + size + 1 }, { 0, 0 }, { 1, 1 }, colour({ 0, 0, 0, 0.6 }));
                list:AddImage(tex.ptr, { x, top }, { x + size, top + size }, { 0, 0 }, { 1, 1 }, colour(tint));
            else
                list:AddText({ x, top }, colour(MODES[mode].edge), MODES[mode].text:sub(1, 2));
            end
        end
        if S.party_moving then
            list:AddRect({ x - 2, y + (n - 1) * row }, { x + size + 2, y + n * row }, colour({ 1, 1, 1, 0.6 }), 2, 0, 1);
        end
    end
    if S.party_moving then
        list:AddText({ x + size + 6, y }, colour({ 1, 1, 1, 1 }), 'click to place');
    end
end

ashita.events.register('d3d_present', 'hcicons_present', function()
    -- (1.9) the letters of their own: before anything else, also with nobody in a mode here (the list empties)
    if S.list_changed then S.list_changed = false; N.dirty = true; end
    local nativeOk, nativeProblem = pcall(native_frame);
    if not nativeOk and not N.told then
        N.told = true;
        say('Could not keep the shields beside names up to date (' .. tostring(nativeProblem) .. ').');
    end
    if S.ask_at > 0 and os.clock() >= S.ask_at then
        S.ask_at = 0;
        -- (1.7, 2026-11-30, Meli) said, not typed into the chat mode that was last used: from party chat with no
        -- party it brought "There are no party members." at every zone
        AshitaCore:GetChatManager():QueueCommand(1, '/say !hcicons');
    end
    if not S.on or imgui == nil or (next(S.known) == nil and not S.party_moving) then return; end
    local drawNames = S.names == 'plate' or S.names == 'float';
    local ok, problem = pcall(function()
        local ent = mem():GetEntity();
        local list = imgui.GetForegroundDrawList and imgui.GetForegroundDrawList() or imgui.GetBackgroundDrawList();
        local partyOk, partyProblem = pcall(draw_party, list);
        if not partyOk and not S.party_warned then
            S.party_warned = true;
            say('Could not draw the party column (' .. tostring(partyProblem) .. ').');
        end
        local me = my_index();
        local mx, my = 0, 0;
        if me then mx, my = ent:GetLocalPositionX(me), ent:GetLocalPositionY(me); end
        local target = target_index();
        for index = 0x400, drawNames and 0x6FF or 0x3FF do
            local name = ent:GetName(index);
            if name ~= nil and name ~= '' then
                local mode = S.known[name:lower()];
                if mode ~= nil and ent:GetRenderFlags0(index) ~= 0 then
                    -- FFXI's world: x, height (negative is up), y
                    local x = ent:GetLocalPositionX(index);
                    local y = ent:GetLocalPositionY(index);
                    local z = ent:GetLocalPositionZ(index);
                    local dist = math.sqrt((x - mx) ^ 2 + (y - my) ^ 2);
                    if dist <= S.range then
                        local size = math.floor(44 - math.min(dist, 30) * 0.7);           -- 44 px close, 23 px at 30 yalms
                        local alpha = dist <= S.range - 10 and 1.0 or math.max(0.15, (S.range - dist) / 10);
                        local okR, race = pcall(function() return ent:GetRace(index); end);
                        local sx, sy = project(x, z - S.height * (RACE_HEIGHT[okR and race or 0] or 1.0), y);
                        if sx ~= nil then
                            local drawn = false;
                            local done, result;
                            if S.names == 'plate' then
                                done, result = pcall(plate_icon, list, sx, sy, mode, alpha, name, index == target);
                            else
                                done, result = pcall(icon, list, sx, sy, mode, size, alpha, index == target);
                            end
                            drawn = done and result;
                            if not drawn then badge(list, sx, sy, mode); end
                        end
                    end
                end
            end
        end
    end);
    if not ok and not S.warned then
        S.warned = true;
        say('Could not draw the icons here (' .. tostring(problem) .. '). /hcicons list still shows who is hardcore.');
    end
end);

ashita.events.register('command', 'hcicons_command', function(e)
    local args = e.command:args();
    if #args == 0 or args[1]:lower() ~= '/hcicons' then return; end
    e.blocked = true;
    local what = (args[2] or ''):lower();
    if what == 'list' then
        local names = {};
        for name, mode in pairs(S.known) do names[#names + 1] = name .. ' (' .. MODES[mode].text .. ')'; end
        say(#names > 0 and table.concat(names, ', ') or 'No hardcore characters here.');
    elseif (what == 'names' or what == 'style') and (args[3] == 'plate' or args[3] == 'float' or args[3] == 'off') then
        S.names = args[3];
        say(S.names == 'off' and 'The game shows the marks beside names; the add-on draws none.' or
            (S.names == 'plate' and 'The add-on also draws icons beside the name.' or 'The add-on also draws icons over the head.'));
        save_settings();
    elseif what == 'marks' then
        -- (1.9) how the shields beside names are shown here
        if (args[3] or ''):lower() == 'force' then      -- for testing: letters of their own on a server that lends marks
            N.force = not N.force;
            N.dirty = true;
            say(N.force and 'Testing: the shields are shown as letters of their own here too.' or 'Testing off.');
        elseif N.ok and (S.own or N.force) then
            say('The game draws the shields from letters of their own (the game\'s own marks are left alone).');
        elseif S.own or N.force then
            say('The shields beside names are off: ' .. N.why .. '.');
        else
            say('This server shows the shields the old way, in place of some of the game\'s own marks.');
        end
    elseif what == 'size' and tonumber(args[3]) then
        S.plate = math.max(10, math.min(40, tonumber(args[3])));
        say('Name-plate icons are now ' .. S.plate .. ' px.');
        save_settings();
    elseif what == 'nudge' and tonumber(args[3]) then
        S.plate_dy = tonumber(args[3]);
        say('Name-plate icons moved ' .. S.plate_dy .. ' px.');
        save_settings();
    elseif what == 'party' then
        local sub = (args[3] or ''):lower();
        if sub == 'move' then
            S.party, S.party_moving = 1, true;
            say('Move the mouse to where the party column goes and click.');
        elseif sub == 'row' and tonumber(args[4]) then
            S.party_row = math.max(8, math.min(60, tonumber(args[4])));
            say('Party rows are now ' .. S.party_row .. ' px apart.');
        elseif sub == 'size' and tonumber(args[4]) then
            S.party_size = math.max(8, math.min(40, tonumber(args[4])));
            say('Party icons are now ' .. S.party_size .. ' px.');
        elseif sub == 'flip' then
            S.party_up = S.party_up == 1 and 0 or 1;
            say(S.party_up == 1 and 'You are now the bottom row.' or 'You are now the top row.');
        else
            S.party = S.party == 1 and 0 or 1;
            say(S.party == 1 and 'Party column on.' or 'Party column off.');
        end
        save_settings();
    elseif what == 'height' and tonumber(args[3]) then
        S.height = tonumber(args[3]);
        say('The name plate is now taken as ' .. S.height .. ' yalms above the feet.');
        save_settings();
    else
        S.on = not S.on;
        N.dirty = true;
        say(S.on and 'Badges on.' or 'Badges off.');
        if S.on then ask_soon(0.5); end
    end
end);
