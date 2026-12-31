--[[
stinkshell 3.4  (XI: Forever Offline, 2026-12-30)
One linkshell for every XI: Forever Offline world. Your screen name is your character's name (the first player to use a
name keeps it; anyone else gets Name2). Off by default; it needs the internet and the launcher running, which carries
the lines to chat.xiforever.com and back (launcher_stinkshell.py).

The server gives you a green Stinkshell linkpearl at login. Equip it in Linkshell 1 or 2 to join the public room
shared with Discord, the app and the website. Use /l or /l2 for the slot you chose. Removing it leaves the room.

  /stink pearl        request a replacement or retry after making space
  /sl <text>          say something on the Stinkshell (like /l)
  /sl                 open or close the shell panel
  /stink              open or close the shell panel
  /stink who          who is on the shell
  /stink log on|off   Stinkshell lines in your chat log (default on)
  /stink joins on|off "has entered / has left" lines in your chat log too (default off)
  /stink color <name> panel accent: green, aqua, gold, rose, purple, coral
  Alt+L               quick talk (2.2, like the game's Ctrl+L): the game's own chat line opens with "/sl " already
                      typed; finish the line and press Enter
  /stink talk         the same, for your own key or macro
  /stink key <key>    the quick talk key in Ashita's /bind form: !l = Alt+L (default), ^k = Ctrl+K, +l = Shift+L;
                      /stink key off for none
  /cm sl              (2.3, Frost) Stinkshell chat mode, like /cm l for a linkshell: every line you type without a
                      slash goes to the Stinkshell until you pick another mode (/cm s, /cm p, /cm l ...) or /cm sl
                      again. /stink mode on|off does the same. Your /commands still work as normal.
  /stink ignore Name  (2.4, Tetsu) your own ignore list, like the game's /blist: that player's lines (and their joins
                      and leaves) no longer reach your chat log or the panel. /stink unignore Name takes them off,
                      /stink ignore alone lists them. /stink blist add|delete Name does the same. The list is yours
                      only (kept in settings.txt); nobody is told. (3.1, Darkroot) People on the website, the app and
                      Discord too: /stink ignore website: Name (or mobile: Name, discord: Name). Just the Name does
                      when the only one of that name on the shell is there.
Moderators: /sl /mute Name [minutes], /sl /unmute, /sl /kick, /sl /ban, /sl /unban; /sl /login CODE once.

It talks to the launcher through three files in config/addons/stinkshell: out.txt (what you say), in.txt (what the shell
says) and people.txt (who is on). Your choices are kept in settings.txt there. Nothing from the shell is ever run as a
command.
]]

addon.name    = 'stinkshell';
addon.author  = 'XI: Forever Offline';
addon.version = '3.4';   -- (3.4, 2026-12-30) a replay of a relay row is shown only once
                         -- (3.3, 2026-12-28) a pearl worn from the Mog Satchel counts too
                         -- (3.2, 2026-12-24) the panel never reads a line as a printf format: a '%' in it could end the game
                         -- (3.1, 2026-12-23, Darkroot) the ignore list takes website, app and Discord names
addon.desc    = 'Equip the green Stinkshell pearl in LS1 or LS2 for public chat with Discord, the app and the web.';
addon.link    = 'https://xiforever.com';

require('common');

local imgui;
do
    local ok, mod = pcall(require, 'imgui');
    if ok then imgui = mod; end
end

local MAX_LINES  = 200;     -- kept for the panel
local LOG_BURST  = 6;       -- at most this many lines go to the chat log from one read (a login brings the room's history)
local MOTD       = 'Public chat with Discord, the app and the website.';

-- Pearl colours: the chat log colour (Ashita colour table 1) and the same colour for the panel
local PEARLS = {
    { name = 'green',  code = 80, rgb = { 0.60, 0.98, 0.60, 1 } },   -- PaleGreen, the linkshell look
    { name = 'aqua',   code = 92, rgb = { 0.75, 1.00, 1.00, 1 } },   -- LightCyan
    { name = 'gold',   code = 78, rgb = { 0.93, 0.91, 0.67, 1 } },   -- PaleGoldenRod
    { name = 'rose',   code = 77, rgb = { 1.00, 0.85, 0.84, 1 } },   -- MistyRose
    { name = 'purple', code = 89, rgb = { 0.72, 0.60, 0.95, 1 } },   -- MediumPurple
    { name = 'coral',  code = 8,  rgb = { 1.00, 0.55, 0.38, 1 } },   -- Coral
};

local S = {
    mode = false,           -- (2.3) Stinkshell chat mode: lines without a slash go to the shell
    open = { false },
    input = { '' },
    lines = {},             -- { kind, screen, text }
    people = {},
    me = nil,               -- my screen name (from people.txt)
    name = nil,             -- my character's name
    offset = 0,             -- how far into in.txt we have read
    lastRead = -1000,
    scroll = false,
    slots = {},             -- server-confirmed { bag, index } for each LS slot
    echoes = {},            -- native lines the game already displayed locally
    seen = {}, recent = {}, nextRow = 1, -- bounded replay filter for this character
    waiting = false,        -- the launcher has not answered yet
    startedAt = os.clock(),
    options = false,        -- the panel's options row
    settings = { log = true, joins = false, members = true, color = 'green', key = '!l' },
    quick = false,          -- (2.1) the panel was opened by quick talk: it closes again after Enter
    focus = false,          -- put the cursor in the Say box on the next frame
    bound = nil,            -- the key we bound
    loaded = false,
};

local function now() return os.clock(); end

local function dir()
    local ok, base = pcall(function() return AshitaCore:GetInstallPath(); end);
    if not ok or type(base) ~= 'string' then return nil; end
    return base .. 'config/addons/stinkshell/';
end

local function myName()
    local ok, name = pcall(function()
        local memory = AshitaCore:GetMemoryManager();
        local player = memory:GetPlayer();
        if player:GetLoginStatus() ~= 2 then return nil; end
        if player.GetIsZoning then
            local zoning = player:GetIsZoning();
            if zoning == true or (type(zoning) == 'number' and zoning ~= 0) then return nil; end
        end
        return memory:GetParty():GetMemberName(0);
    end);
    if ok and type(name) == 'string' and name:match('^%a+$') then return name; end
    return nil;
end

-- Plain printable text only, and no '|' (the field separator)
local function clean(text, limit)
    text = tostring(text or ''):gsub('[%z\1-\31\127-\255|]', ''):gsub('%s+', ' ');
    text = text:match('^%s*(.-)%s*$') or '';
    return text:sub(1, limit or 200);
end

local function pearl()
    for _, p in ipairs(PEARLS) do
        if p.name == S.settings.color then return p; end
    end
    return PEARLS[1];
end

-- ---------------------------------------------------------------- settings (settings.txt, key=value)
local function loadSettings()
    S.loaded = true;
    local d = dir();
    local f = d and io.open(d .. 'settings.txt', 'r');
    if not f then return; end
    for line in f:lines() do
        local k, v = line:match('^(%a+)=(%S*)');
        if k == 'color' then S.settings.color = v;
        elseif k == 'key' then S.settings.key = v;
        elseif k == 'log' or k == 'joins' or k == 'members' then S.settings[k] = (v == '1');
        elseif k == 'ignore' then
            S.ignore = {};
            for name in v:gmatch('[^,]+') do S.ignore[name:lower()] = name; end
        end
    end
    f:close();
end

local function saveSettings()
    local d = dir();
    if not d then return; end
    if ashita and ashita.fs and ashita.fs.create_directory then pcall(ashita.fs.create_directory, d); end
    local f = io.open(d .. 'settings.txt', 'w');
    if not f then return; end
    local b = function(x) return x and '1' or '0'; end
    f:write('color=' .. pearl().name .. '\nlog=' .. b(S.settings.log) .. '\njoins=' .. b(S.settings.joins) ..
            '\nmembers=' .. b(S.settings.members) .. '\nkey=' .. (S.settings.key or '') .. '\n');
    local names = {};
    for _, name in pairs(S.ignore or {}) do table.insert(names, name); end
    table.sort(names);
    f:write('ignore=' .. table.concat(names, ',') .. '\n');
    f:close();
end

-- ---------------------------------------------------------------- the ignore list (2.4)
-- Yours only: a name on it is skipped when the shell's lines are read, so nothing of theirs reaches the chat log or the
-- panel. A character is its name (Name2 for a second player of the same name); someone who is not in the game has where
-- they talk from in front, as the shell shows them: "website: Name", "mobile: Name", "discord: Name". The list keeps
-- those without the space (settings.txt holds no spaces), so names are compared without spaces.
local PLACES = { website = 'website', web = 'website', site = 'website', mobile = 'mobile', app = 'mobile', phone = 'mobile', discord = 'discord' };

local function ignoreKey(screen) return (screen:lower():gsub('%s+', '')); end

local function ignored(screen)
    return type(screen) == 'string' and S.ignore ~= nil and S.ignore[ignoreKey(screen)] ~= nil;
end

-- What was typed after /stink ignore -> the name as the shell knows it, or nil when it can't be one.
-- "website: Bob", "website:Bob" and "web Bob" are the same visitor. A bare name is a character's, unless nobody in the
-- game has it here and exactly one visitor does.
local function ignoreName(args, first)
    local typed = {};
    for i = first, #args do table.insert(typed, args[i]); end
    local text = table.concat(typed, ' '):gsub('[<>]', ''):gsub('^%s+', ''):gsub('%s+$', '');
    local place, rest = text:match('^(%a+)%s*:%s*(.+)$');
    if place == nil and #typed > 1 then place, rest = text:match('^(%a+)%s+(.+)$'); end
    if place ~= nil then
        place = PLACES[place:lower()];
        rest = rest:gsub('%s+', '');
        if place == nil or not rest:match('^[%w_%-]+$') then return nil; end
        return place .. ':' .. rest;
    end
    if not text:match('^[%w_%-]+$') then return nil; end

    local want, found, many = text:lower(), nil, false;
    local function look(screen)
        if type(screen) ~= 'string' then return false; end
        local key = ignoreKey(screen);
        if key == want then return true; end          -- a character of that name is here
        local from, name = key:match('^(%a+):(.+)$');
        if from and name == want then
            if found ~= nil and found ~= key then many = true; end
            found = key;
        end
        return false;
    end
    for _, screen in ipairs(S.people or {}) do if look(screen) then return text; end end
    for _, line in ipairs(S.lines or {}) do if look(line.screen) then return text; end end
    if found ~= nil and not many and S.ignore[want] == nil then return found; end
    if not text:match('^%a[%a%d]*$') then return nil; end
    return text;
end

local function ignoreNames()
    local names = {};
    for _, name in pairs(S.ignore or {}) do table.insert(names, name); end
    table.sort(names);
    return names;
end

-- ---------------------------------------------------------------- the chat log
local function c1(n, text) return '\30' .. string.char(n) .. text .. '\30\01'; end

local function tell(text)
    print(c1(pearl().code, '[Stinkshell]') .. ' ' .. c1(67, text));
end

-- The server confirms the world-local group. Check the actual item again for every send,
-- including the service mark, colour, rank and packed linkshell name (Exdata::Linkshell).
local STINK_MARK = string.char(0x54, 0x53, 0xF0, 0xF0, 3, 0xB5, 0x42, 0x4E, 0x2D, 0x32, 0x05, 0x30, 0xCF);
local function worn(slot)
    if not slot or slot.index < 1 or slot.index > 80 then return false; end
    local item = AshitaCore:GetMemoryManager():GetInventory():GetContainerItem(slot.bag, slot.index);
    if not item or item.Id ~= 515 or item.Flags ~= 0x13 then return false; end
    local extra = item.Extra;
    if type(extra) ~= 'string' or extra:sub(5, 17) ~= STINK_MARK then return false; end
    local a, b, c, d = extra:byte(1, 4);
    return a + b * 256 + c * 65536 + d * 16777216 == S.group;
end

local function equipped()
    if not S.group or S.group == 0 or not S.name or S.name ~= myName() or S.zoning then return nil; end
    local ok1, one = pcall(worn, S.slots[1]);
    local ok2, two = pcall(worn, S.slots[2]);
    if not ok1 or not ok2 or one == two then return nil; end
    return one and 1 or 2;
end

local function needPearl()
    if equipped() then return true; end
    tell('Equip the green Stinkshell pearl in LS1 or LS2 first. Use /stink pearl if you need one.');
    return false;
end

local function nativeEcho(line)
    local t = now();
    for i = #S.echoes, 1, -1 do
        local sent = S.echoes[i];
        if t - sent.at > 30 then
            table.remove(S.echoes, i);
        elseif line.screen == (sent.screen or S.me) and line.text == sent.text then
            table.remove(S.echoes, i);
            return true;
        end
    end
    return false;
end

local function logLine(line, slot)
    if not S.settings.log then return false; end
    local p = pearl().code;
    if line.kind == 'say' then
        if nativeEcho(line) then return false; end
        -- Ashita log modes differ from the wire kinds (5 and 27). Never queue received text as a command.
        AshitaCore:GetChatManager():AddChatMessage(slot == 1 and 14 or 214, false,
            '<' .. line.screen .. '> ' .. line.text);
    elseif line.kind == 'enter' or line.kind == 'leave' then
        if not S.settings.joins then return false; end
        print(c1(p, '[Stinkshell]') .. ' ' .. c1(65, line.text));
    elseif line.kind == 'hardcore' then
        print(c1(p, '[Stinkshell]') .. ' ' .. c1(78, line.text));
    else
        print(c1(p, '[Stinkshell]') .. ' ' .. c1(67, line.text));
    end
    return true;
end

local function addLine(kind, screen, text)
    local line = { kind = kind, screen = screen, text = text };
    table.insert(S.lines, line);
    while #S.lines > MAX_LINES do table.remove(S.lines, 1); end
    S.scroll = true;
    return line;
end

local function write(kind, name, text)
    local d = dir();
    if not (d and name) then return false; end
    if ashita and ashita.fs and ashita.fs.create_directory then pcall(ashita.fs.create_directory, d); end
    local f = io.open(d .. 'out.txt', 'a');
    if not f then return false; end
    local keep = kind == 'say' and ('keep|' .. name .. '|\n') or '';
    local ok = f:write(keep .. kind .. '|' .. name .. '|' .. clean(text) .. '\n');
    return f:close() and ok ~= nil;
end

local function leave()
    if S.joined then write('leave', S.joined); end
    S.joined, S.me, S.talk, S.active = nil, nil, nil, nil;
    S.open[1], S.input[1], S.mode = false, '', false;
    S.lines, S.people, S.echoes = {}, {}, {};
end

local function join()
    if S.joined == S.name then return true; end
    if S.joined then leave(); end
    -- A second game window can have filled this file while the pearl was off.
    local d = dir();
    local f = d and io.open(d .. 'in.txt', 'rb');
    S.offset = f and f:seek('end') or 0;
    if f then f:close(); end
    if not write('keep', S.name) then return false; end
    if S.seenName ~= S.name then
        S.seenName, S.seen, S.recent, S.nextRow = S.name, {}, {}, 1;
    end
    S.joined, S.startedAt, S.lastKeep, S.waiting = S.name, now(), now(), true;
    return true;
end

local function say(text, native)
    if not needPearl() then return; end
    text = clean(text);
    if text == '' then return; end
    if native and text:match('^[/!#]') then
        tell('Use /sl for Stinkshell commands.');
        return;
    end
    if not join() or not write('say', S.name, text) then
        tell('Could not write to the launcher. Check that it is running.');
    elseif native then
        table.insert(S.echoes, { at = now(), screen = S.me, text = text });
        if #S.echoes > 32 then table.remove(S.echoes, 1); end
    end
end

-- ---------------------------------------------------------------- reading what the launcher wrote
local function replay(row, seq)
    -- Keep one relay history. Include the timestamp and payload because a
    -- restarted relay can reuse sequence numbers. Local notices have ID zero.
    if (tonumber(seq) or 0) <= 0 then return false; end
    if S.seen[row] then return true; end
    local old = S.recent[S.nextRow];
    if old then S.seen[old] = nil; end
    S.seen[row], S.recent[S.nextRow] = true, row;
    S.nextRow = S.nextRow % 300 + 1;
    return false;
end

local function readIn(slot)
    local d = dir();
    if not d then return; end
    local p = io.open(d .. 'people.txt', 'r');
    if p then
        local people = {};
        for line in p:lines() do
            local me = line:match('^#me|(.*)$');
            if me then
                if me:match('^' .. S.name .. '%d*$') then S.me = me; end
            elseif line ~= '' then table.insert(people, line); end
        end
        p:close();
        S.people = people;
        S.waiting = false;
    end
    local f = io.open(d .. 'in.txt', 'rb');
    if f then
        local size = f:seek('end') or 0;
        if size < S.offset then S.offset = 0; end          -- the launcher started over
        if size > S.offset then
            f:seek('set', S.offset);
            local chunk = f:read('*a') or '';
            local last = chunk:match('^.*()\n');             -- only whole lines; the rest is read next time
            if last then
                S.offset = S.offset + last;
                local fresh = {};
                for row in chunk:sub(1, last):gmatch('[^\n]+') do
                    local seq, kind, screen, text = row:match('^(%d*)|([^|]*)|([^|]*)|([^|]*)');
                    if kind and not replay(row:gsub('\r$', ''), seq) then
                        S.waiting = false;
                        if not ((kind == 'say' or kind == 'enter' or kind == 'leave') and ignored(screen)) then
                            table.insert(fresh, addLine(kind, screen, text));
                        end
                    end
                end
                -- To the chat log, newest last; a big batch (the room's history at login) only shows its end
                local skipped = 0;
                local start = math.max(1, #fresh - LOG_BURST + 1);
                for i = 1, start - 1 do
                    if fresh[i].kind == 'say' then skipped = skipped + 1; end
                end
                if skipped > 0 and S.settings.log then
                    tell(skipped .. ' earlier line(s) on the shell: /stink to read them.');
                end
                for i = start, #fresh do
                    logLine(fresh[i], slot);
                end
            end
        end
        f:close();
    end
end

-- ---------------------------------------------------------------- the shell panel (the game's own menu look)
local NAVY    = { 0.05, 0.08, 0.22, 0.92 };
local NAVY_IN = { 0.02, 0.04, 0.13, 0.85 };
local SILVER  = { 0.70, 0.73, 0.80, 1 };
local EDGE    = { 0.55, 0.58, 0.68, 0.9 };
local GOLD    = { 0.95, 0.82, 0.45, 1 };
local WHITE   = { 1, 1, 1, 1 };
local DIM     = { 0.55, 0.58, 0.66, 1 };
local SOFT    = { 0.78, 0.80, 0.86, 1 };

local function pushColors(list)
    if not (imgui and imgui.PushStyleColor) then return 0; end
    local pushed = 0;
    for _, item in ipairs(list) do
        local id = rawget(_G, item[1]);
        if id ~= nil and pcall(imgui.PushStyleColor, id, item[2]) then pushed = pushed + 1; end
    end
    return pushed;
end

local function pushVars(list)
    if not (imgui and imgui.PushStyleVar) then return 0; end
    local pushed = 0;
    for _, item in ipairs(list) do
        local id = rawget(_G, item[1]);
        if id ~= nil and pcall(imgui.PushStyleVar, id, item[2]) then pushed = pushed + 1; end
    end
    return pushed;
end

-- (3.2, 2026-12-24) Ashita's Text and TextWrapped read their text as a printf format, and what the panel draws is what
-- people typed: a '%' in a line ("100% sure", "%s") is then a conversion with nothing behind it, on which the C runtime can
-- end the game (0xC0000409) for everyone who has the panel open. TextUnformatted never formats, and PushTextWrapPos(0)
-- around it is what TextWrapped does (as xifo_ui.lua draws the Squads menu). A binding without them gets every '%' doubled,
-- which prints one '%'.
local function plain(text)
    return (tostring(text or ''):gsub('%%', '%%%%'));
end

local function colored(rgba, text, wrap)
    text = tostring(text or '');
    local n = pushColors({ { 'ImGuiCol_Text', rgba } });
    local canWrap = imgui.PushTextWrapPos ~= nil and imgui.PopTextWrapPos ~= nil;
    if imgui.TextUnformatted and (not wrap or canWrap) then
        if wrap then imgui.PushTextWrapPos(0); end
        pcall(imgui.TextUnformatted, text);
        if wrap then imgui.PopTextWrapPos(); end
    else
        pcall(wrap and imgui.TextWrapped or imgui.Text, plain(text));
    end
    if n > 0 then imgui.PopStyleColor(n); end
end

local function sameLine(spacing)
    if imgui.SameLine then imgui.SameLine(0, spacing or 0); end
end

local function flags(...)
    local total = 0;
    for _, name in ipairs({ ... }) do
        local v = rawget(_G, name);
        if type(v) == 'number' then total = bit and bit.bor and bit.bor(total, v) or total + v; end
    end
    return total;
end

local function avail(w, h)
    if imgui.GetContentRegionAvail then
        local ok, a, b = pcall(imgui.GetContentRegionAvail);
        if ok then
            if type(a) == 'table' then return a[1] or a.x or w, a[2] or a.y or h; end
            return a or w, b or h;
        end
    end
    return w, h;
end

-- The little pearl in the heading, in the shell's colour
local function pearlDot(rgba)
    if imgui.ColorButton then
        local ok = pcall(imgui.ColorButton, '##stinkpearl', rgba,
            flags('ImGuiColorEditFlags_NoTooltip', 'ImGuiColorEditFlags_NoPicker', 'ImGuiColorEditFlags_NoDragDrop'), { 12, 12 });
        if ok then return; end
    end
    colored(rgba, 'o');
end

local function chatPane(width, height)
    imgui.BeginChild('stinkshell_chat', { width, height }, rawget(_G, 'ImGuiChildFlags_Borders') or 1);
    local p = pearl().rgb;
    for _, line in ipairs(S.lines) do
        if line.kind == 'say' then
            local mine = S.me ~= nil and line.screen == S.me;
            colored(mine and WHITE or p, '<' .. line.screen .. '>');
            sameLine(5);
            colored(p, line.text, true);
        elseif line.kind == 'enter' or line.kind == 'leave' then
            colored(DIM, line.text, true);
        elseif line.kind == 'hardcore' then
            colored(GOLD, line.text, true);
        else
            colored(SOFT, line.text, true);
        end
    end
    if S.scroll and imgui.SetScrollHereY then
        imgui.SetScrollHereY(1.0);
        S.scroll = false;
    end
    imgui.EndChild();
end

local function membersPane(width, height)
    imgui.BeginChild('stinkshell_people', { width, height }, rawget(_G, 'ImGuiChildFlags_Borders') or 1);
    colored(GOLD, 'Members');
    if imgui.Separator then imgui.Separator(); end
    for _, name in ipairs(S.people) do
        colored(name == S.me and WHITE or SOFT, name);
    end
    imgui.EndChild();
end

local function optionsRow()
    local changed = false;
    local box = function(label, key)
        local v = { S.settings[key] };
        if imgui.Checkbox and imgui.Checkbox(label, v) then S.settings[key] = v[1]; changed = true; end
    end
    box('In chat log##ssl', 'log');
    sameLine(10);
    box('Joins too##ssj', 'joins');
    sameLine(10);
    box('Members##ssm', 'members');
    colored(SOFT, 'Panel colour');
    for _, p in ipairs(PEARLS) do
        sameLine(6);
        local picked = (p.name == pearl().name);
        local n = pushColors({ { 'ImGuiCol_Button', p.rgb }, { 'ImGuiCol_ButtonHovered', p.rgb }, { 'ImGuiCol_ButtonActive', p.rgb },
                               { 'ImGuiCol_Text', NAVY } });
        if imgui.Button((picked and '*' or ' ') .. '##pearl_' .. p.name, { 18, 16 }) then
            S.settings.color = p.name;
            changed = true;
        end
        if n > 0 then imgui.PopStyleColor(n); end
    end
    if changed then saveSettings(); end
end

local function render(slot)
    if not (imgui and imgui.Begin) or not S.open[1] then return; end
    if imgui.SetNextWindowSize then
        imgui.SetNextWindowSize({ 440, 250 }, rawget(_G, 'ImGuiCond_FirstUseEver') or 4);
    end
    local p = pearl().rgb;
    local colors = pushColors({
        { 'ImGuiCol_WindowBg', NAVY }, { 'ImGuiCol_ChildBg', NAVY_IN }, { 'ImGuiCol_Border', EDGE },
        { 'ImGuiCol_Text', SILVER }, { 'ImGuiCol_FrameBg', NAVY_IN }, { 'ImGuiCol_FrameBgHovered', { 0.08, 0.12, 0.30, 0.95 } },
        { 'ImGuiCol_FrameBgActive', { 0.10, 0.15, 0.36, 1 } }, { 'ImGuiCol_Button', { 0.16, 0.22, 0.45, 1 } },
        { 'ImGuiCol_ButtonHovered', { 0.24, 0.32, 0.60, 1 } }, { 'ImGuiCol_ButtonActive', { 0.30, 0.40, 0.72, 1 } },
        { 'ImGuiCol_ScrollbarBg', { 0, 0, 0, 0 } }, { 'ImGuiCol_ScrollbarGrab', { 0.35, 0.40, 0.55, 0.8 } },
        { 'ImGuiCol_ScrollbarGrabHovered', SILVER }, { 'ImGuiCol_ScrollbarGrabActive', SILVER },
        { 'ImGuiCol_Separator', EDGE }, { 'ImGuiCol_CheckMark', p }, { 'ImGuiCol_ResizeGrip', { 0, 0, 0, 0 } },
        { 'ImGuiCol_ResizeGripHovered', EDGE }, { 'ImGuiCol_ResizeGripActive', SILVER },
        { 'ImGuiCol_TextSelectedBg', { 0.30, 0.40, 0.72, 0.6 } },
    });
    local vars = pushVars({
        { 'ImGuiStyleVar_WindowRounding', 6 }, { 'ImGuiStyleVar_ChildRounding', 4 }, { 'ImGuiStyleVar_FrameRounding', 3 },
        { 'ImGuiStyleVar_ScrollbarRounding', 3 }, { 'ImGuiStyleVar_WindowBorderSize', 1 }, { 'ImGuiStyleVar_FrameBorderSize', 0 },
        { 'ImGuiStyleVar_ChildBorderSize', 1 }, { 'ImGuiStyleVar_ScrollbarSize', 8 },
    });
    if imgui.Begin('Stinkshell###stinkshell', S.open, flags('ImGuiWindowFlags_NoTitleBar', 'ImGuiWindowFlags_NoCollapse')) then
        local w, h = avail(420, 230);
        -- heading: pearl, name, online count, buttons
        pearlDot(PEARLS[1].rgb);
        sameLine(6);
        colored(GOLD, 'Stinkshell  LS' .. slot);
        sameLine(8);
        colored(DIM, #S.people .. ' online');
        if S.waiting and now() - S.startedAt > 8 then
            sameLine(8);
            colored({ 1, 0.55, 0.45, 1 }, '(waiting for the launcher)');
        end
        if imgui.SetCursorPosX and imgui.GetWindowWidth then
            local ok, ww = pcall(imgui.GetWindowWidth);
            if ok and type(ww) == 'number' then
                sameLine(0);
                imgui.SetCursorPosX(ww - 76);
            else
                sameLine(10);
            end
        else
            sameLine(10);
        end
        if imgui.SmallButton then
            if imgui.SmallButton('...##ssopt') then S.options = not S.options; end
            sameLine(4);
            if imgui.SmallButton(' x ##ssclose') then S.open[1] = false; end
        end
        colored(DIM, MOTD, true);
        if S.options then optionsRow(); end
        if imgui.Separator then imgui.Separator(); end
        local _, left = avail(w, h);
        local paneH = math.max(60, left - 30);
        if S.settings.members then
            local side = 110;
            chatPane(math.max(150, w - side - 6), paneH);
            sameLine(6);
            membersPane(side, paneH);
        else
            chatPane(math.max(150, w), paneH);
        end
        colored(p, '/sl');
        sameLine(6);
        if imgui.PushItemWidth then imgui.PushItemWidth(math.max(100, w - 80)); end
        local enter = rawget(_G, 'ImGuiInputTextFlags_EnterReturnsTrue') or 32;
        if S.focus and imgui.SetKeyboardFocusHere then
            pcall(imgui.SetKeyboardFocusHere, 0);
            S.focus = false;
        end
        local pressed = imgui.InputText('##stinkshell_say', S.input, 200, enter);
        if imgui.PopItemWidth then imgui.PopItemWidth(); end
        sameLine(6);
        if imgui.Button('Say', { 44, 0 }) then pressed = true; end
        if pressed then
            say(S.input[1]);
            S.input[1] = '';
            if S.quick then
                S.open[1] = false;          -- (2.1) quick talk: back to the game after Enter
                S.quick = false;
            elseif imgui.SetKeyboardFocusHere then
                imgui.SetKeyboardFocusHere(-1);
            end
        end
    end
    imgui.End();
    if vars > 0 then imgui.PopStyleVar(vars); end
    if colors > 0 then imgui.PopStyleColor(colors); end
end

-- ---------------------------------------------------------------- the quick talk key (2.1)
local function queue(command)
    pcall(function() AshitaCore:GetChatManager():QueueCommand(-1, command); end);
end

local function bindKey()
    if S.bound then queue('/unbind ' .. S.bound); S.bound = nil; end
    local key = S.settings.key or '';
    if key ~= '' and key ~= 'off' and key:match('^[%^!@#+]*[%w]+$') then
        queue('/bind ' .. key .. ' /stink talk');
        S.bound = key;
    end
end

-- (2.2, the user: "just /sl like ctrl l does", not the panel) Alt+L opens the game's own chat line with "/sl " in it.
-- Ashita can't open the chat line itself, so once the Alt key is let go the add-on presses Space for you (the key
-- that opens the chat line), then puts "/sl " in it. keybd_event is the same way AutoBot turns the character.
local user32;
do
    local ok, ffi = pcall(require, 'ffi');
    if ok then
        pcall(function()
            ffi.cdef[[
                void __stdcall keybd_event(unsigned char bVk, unsigned char bScan, unsigned long dwFlags, uintptr_t dwExtraInfo);
                short __stdcall GetAsyncKeyState(int vKey);
            ]];
        end);
        local ok2, lib = pcall(ffi.load, 'user32');
        if ok2 then user32 = lib; end
    end
end

local VK_SPACE, SCAN_SPACE, VK_ALT, VK_CTRL, VK_SHIFT = 0x20, 0x39, 0x12, 0x11, 0x10;

local function chat() return AshitaCore:GetChatManager(); end

local function inputOpen()
    local ok, open = pcall(function() return chat():IsInputOpen(); end);
    return ok and open ~= nil and open ~= 0 and open ~= false;
end

local function held(vk)
    if not user32 then return false; end
    local ok, v = pcall(function() return user32.GetAsyncKeyState(vk); end);
    return ok and v ~= nil and v < 0;
end

local function prefill()
    return pcall(function() chat():SetInputText('/sl '); end);
end

local function quickTalk()
    if not needPearl() then return; end
    if inputOpen() then
        prefill();
        return;
    end
    S.talk = { at = now(), pressed = false };
end

-- Called every frame while a quick talk is under way
local function talkTick()
    local t = S.talk;
    if not t then return; end
    if now() - t.at > 1.5 then                         -- the chat line never opened: say how to do it by hand
        S.talk = nil;
        tell('Press Space and type /sl to talk on the shell.');
        return;
    end
    if inputOpen() then
        S.talk = nil;
        prefill();
        return;
    end
    if not t.pressed then
        if held(VK_ALT) or held(VK_CTRL) or held(VK_SHIFT) then return; end   -- Alt+Space would open the window menu
        if not user32 then
            S.talk = nil;
            tell('Press Space and type /sl to talk on the shell.');
            return;
        end
        t.pressed = true;
        pcall(function()
            user32.keybd_event(VK_SPACE, SCAN_SPACE, 0, 0);
            user32.keybd_event(VK_SPACE, SCAN_SPACE, 2, 0);
        end);
    end
end

-- ---------------------------------------------------------------- events
local function resetSlots()
    leave();
    S.slots, S.group, S.name, S.readyAt, S.pending, S.attempts = {}, nil, nil, nil, nil, 0;
end

-- Same private addon channel as Squads. Only these local requests can go to the server.
local function request(action)
    local text = '!stinkshell ' .. action;
    local size = math.ceil((8 + #text + 1) / 4) * 4;
    local bytes = { 0xF0, 1 + size / 2, 0, 0, 1, 0, 0, 0 };
    for i = 9, size do bytes[i] = text:byte(i - 8) or 0; end
    local ok, pm = pcall(function() return AshitaCore:GetPacketManager(); end);
    if ok and pm then
        if pcall(pm.AddOutgoingPacket, pm, 0x1F0, bytes) then return; end
        if pcall(pm.AddOutgoingPacket, pm, 0x1F0, size, bytes) then return; end
    end
    queue('/say ' .. text);
end

-- 0x0E0 confirms the bag and position of each worn linkshell (a pearl can be worn from the Mog Satchel).
-- The private server response also restores the right slot if this addon loaded after the inventory arrived.
ashita.events.register('packet_in', 'stinkshell_packet_in', function(e)
    if e.blocked or e.injected or type(e.data) ~= 'string' then return; end
    local data = e.data;
    if e.id == 0x00B or e.id == 0x00A then
        resetSlots();
        S.zoning = e.id == 0x00B;
        if S.zoning and data:byte(5) ~= 2 then S.login = nil; end
    elseif e.id == 0x0E0 then
        local link, index, bag = data:byte(5, 7);
        if link == 1 or link == 2 then
            if link == S.pending then S.pending = nil; end
            S.slots[link] = index and { bag = bag or 0, index = index } or nil;
        end
    elseif e.id == 0x017 and data:byte(5) == 6 then
        local body = data:sub(24):match('^[^%z]*');
        -- The server names the bag only when it is not the inventory.
        local link, index, id, bag = body:match('^stinkslot:([012])|(%d+)|(%d+)|?(%d*)$');
        if not link then return; end
        e.blocked = true;
        local sender = data:sub(9, 23):match('^[^%z]*');
        if not S.name or sender ~= S.name or S.zoning then return; end
        S.login, S.readyAt, S.attempts = S.name, nil, 0;
        S.group = tonumber(id);
        S.slots = {};
        if link ~= '0' and tonumber(link) ~= S.pending then S.slots[tonumber(link)] = { bag = tonumber(bag) or 0, index = tonumber(index) }; end
    end
end);

-- Consume just this player's native Stinkshell speech before the local server
-- can duplicate it to co-op partners. Ordinary linkshells never enter out.txt.
ashita.events.register('packet_out', 'stinkshell_packet_out', function(e)
    if e.blocked or type(e.data) ~= 'string' then return; end
    if e.id == 0x0C4 then
        local target = e.data:byte(28);
        if target == S.active or target == equipped() then
            S.pending, S.checkAt = target, now() + 3;
            leave();
        end
        if target == 1 or target == 2 then S.slots[target] = nil; else S.slots = {}; end
        return;
    end
    if e.injected or e.id ~= 0x0B5 then return; end
    local kind = e.data:byte(5);
    local link = kind == 5 and 1 or kind == 27 and 2;
    if not link or link ~= equipped() then return; end
    local data = e.data_modified or e.data;
    if type(data) ~= 'string' or data:byte(5) ~= kind then return; end
    local line = data:sub(7, 134):match('^[^%z]*');
    if line:match('^%s*[!#]') then return; end
    e.blocked = true;
    say(line, true);
end);

ashita.events.register('load', 'stinkshell_load', function ()
    pcall(loadSettings);
    bindKey();
end);

ashita.events.register('unload', 'stinkshell_unload', function ()
    leave();
    if S.bound then queue('/unbind ' .. S.bound); S.bound = nil; end
end);

ashita.events.register('d3d_present', 'stinkshell_present', function ()
    if S.zoning then return; end
    local t = now();
    if t - S.lastRead >= 0.5 then
        S.lastRead = t;
        local name = myName();
        if name ~= S.name then
            if S.name then resetSlots(); end
            S.name, S.readyAt, S.attempts = name, t + 2, 0;
        end
        if S.pending and t >= S.checkAt then
            -- Rejected equipment changes can leave the original pearl in place without an update.
            S.pending, S.readyAt, S.attempts = nil, t, 0;
        end
        if name and S.readyAt and t >= S.readyAt then
            if S.attempts < 3 then
                S.attempts, S.readyAt = S.attempts + 1, t + 5;
                request(S.login == name and 'sync' or 'login');
            else
                S.readyAt = nil;
                tell('No reply from the server. Check for updates and try /stink pearl.');
            end
        end
        local slot = equipped();
        if slot and join() then
            if S.active ~= slot then
                tell('LS' .. slot .. ' is public across worlds, Discord, the app and the website.');
            end
            S.active = slot;
            if t - S.lastKeep >= 15 and write('keep', S.name) then S.lastKeep = t; end
            pcall(readIn, slot);
        elseif S.joined then
            leave();
        end
    end
    if S.talk or S.open[1] then
        local slot = equipped();
        if not slot then leave(); return; end
        pcall(talkTick);
        render(slot);
    end
end);

local function onOff(word)
    word = (word or ''):lower();
    if word == 'on' then return true; elseif word == 'off' then return false; end
    return nil;
end

-- (2.3, Frost: "/sl into /cm so one wouldn't have to type the slash command before every single line")
local function setMode(on)
    if on and not needPearl() then return; end
    S.mode = on and true or false;
    tell(S.mode and 'Chat mode: Stinkshell. Lines you type go to the shell; /cm s (or any other /cm) switches back.'
                 or 'Chat mode: back to the game\'s own.');
end

-- a line typed in Stinkshell chat mode: anything that is not a /command goes to the shell
local function modeLine(text)
    if not S.mode or type(text) ~= 'string' then return false; end
    local line = text:gsub('^%s+', '');
    if line == '' or line:match('^[/!#]') then return false; end
    say(line);
    return true;
end

ashita.events.register('text_out', 'stinkshell_text_out', function (e)
    if e.blocked or e.injected then return; end
    if e.message_modified and e.message_modified ~= e.message then return; end
    if modeLine(e.message) then e.blocked = true; end
end);

ashita.events.register('command', 'stinkshell_command', function (e)
    if e.blocked then return; end
    if not e.injected and modeLine(e.command) then
        e.blocked = true;
        return;
    end
    local args = e.command:args();
    if #args == 0 then return; end
    local cmd = args[1]:lower();
    if cmd == '/cm' or cmd == '/chatmode' then
        local want = (args[2] or ''):lower();
        if want == 'sl' or want == 'stink' or want == 'stinkshell' then
            e.blocked = true;
            setMode(not S.mode);
        elseif S.mode then
            S.mode = false;     -- another chat mode: the game takes it from here
        end
        return;
    end
    if cmd == '/sl' then
        e.blocked = true;
        if not needPearl() then return; end
        local text = e.command:match('^%S+%s+(.+)$');
        if text then say(text); else S.open[1] = not S.open[1]; S.quick = false; end
    elseif cmd == '/stink' or cmd == '/stinkshell' then
        e.blocked = true;
        local sub = (args[2] or ''):lower();
        if sub == 'pearl' then
            if not myName() then tell('Log in to a character first.'); return; end
            request('pearl');
        elseif sub == 'who' then
            say('/who');
        elseif sub == 'mode' then
            local v = onOff(args[3]);
            if v == nil then v = not S.mode; end
            setMode(v);
        elseif sub == 'talk' then
            quickTalk();
        elseif sub == 'key' then
            local want = (args[3] or ''):lower();
            if want == '' then
                tell('Quick talk key: ' .. ((S.settings.key or '') ~= '' and S.settings.key ~= 'off' and S.settings.key or 'none') ..
                     '. /stink key !l (Alt+L), ^k (Ctrl+K), +l (Shift+L) or off.');
            elseif want == 'off' or want:match('^[%^!@#+]*[%w]+$') then
                S.settings.key = want;
                saveSettings();
                bindKey();
                tell(want == 'off' and 'Quick talk key: none.' or ('Quick talk key: ' .. want .. '.'));
            else
                tell('That is not a key Ashita knows. Try !l (Alt+L) or ^k (Ctrl+K).');
            end
        elseif sub == 'ignore' or sub == 'unignore' or sub == 'blist' then
            -- (2.4, Tetsu: "a way to blist add players or some type of ignore list")
            local name, first = args[3], 3;
            local add = (sub == 'ignore');
            if sub == 'blist' then
                local what = (args[3] or ''):lower();
                add = (what == 'add');
                name = (what == 'add' or what == 'delete' or what == 'del' or what == 'remove') and args[4] or nil;
                first = 4;
            end
            S.ignore = S.ignore or {};
            local typed = name;
            if name ~= nil and name ~= '' then name = ignoreName(args, first); end
            if typed == nil or typed == '' then
                local names = ignoreNames();
                tell(#names > 0 and ('Ignored on the shell: ' .. table.concat(names, ', ') .. '. /stink unignore Name takes one off.')
                    or 'Nobody is on your ignore list. /stink ignore Name puts a player on it.');
            elseif name == nil then
                tell('That is not a shell name. Use the name as it shows between < >, for example website: Name.');
            elseif add then
                if S.me ~= nil and name:lower() == tostring(S.me):lower() then
                    tell('That is you.');
                else
                    S.ignore[ignoreKey(name)] = name;
                    saveSettings();
                    tell(name .. ' is on your ignore list: their lines no longer reach you. /stink unignore ' .. name .. ' takes them off.');
                end
            elseif S.ignore[ignoreKey(name)] ~= nil then
                S.ignore[ignoreKey(name)] = nil;
                saveSettings();
                tell(name .. ' is off your ignore list.');
            else
                tell(name .. ' is not on your ignore list.');
            end
        elseif sub == 'log' or sub == 'joins' then
            local v = onOff(args[3]);
            if v == nil then v = not S.settings[sub]; end
            S.settings[sub] = v;
            saveSettings();
            tell((sub == 'log' and 'Shell lines in your chat log: ' or 'Joins and leaves in your chat log: ') .. (v and 'on' or 'off') .. '.');
        elseif sub == 'color' or sub == 'colour' then
            local want = (args[3] or ''):lower();
            local found = false;
            for _, p in ipairs(PEARLS) do
                if p.name == want then found = true; end
            end
            if found then
                S.settings.color = want;
                saveSettings();
                tell('Panel colour: ' .. want .. '.');
            else
                local names = {};
                for _, p in ipairs(PEARLS) do table.insert(names, p.name); end
                tell('Colours: ' .. table.concat(names, ', ') .. '.');
            end
        else
            if needPearl() then S.open[1] = not S.open[1]; end
        end
    end
end);
