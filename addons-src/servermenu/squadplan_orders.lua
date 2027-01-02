--[[
squadplan_orders.lua (servermenu 1.82c): the orders bar, its own small window (plans1 only: without the server's word
nothing here is drawn or sent). Design: DESIGN-plan-menu.md, the owner's changes of 2026-12-16 ("as small as it can be").

  Orders v   always there. Its label opens every other order (the server's catalogue, aldw) and the choice of which
             orders are buttons on the row (kept in the add-on's settings, orders_row; a new character starts with (1.83h):
             Attack my target, Stop, Position here, Follow)
  For        All, PT1, PT2, PT3: only when the plan has a second party. An order goes to the party chosen here
  Tactics    only while a tactic is pinned: the pinned ones, lit while on; a click turns it on or off
  Camp       only when the plan shows the camp row: Camp here, Camp: on / off, Pulls: on / off / wait, Pull target, Puller; the
             camp's state is in the Pulls button's tooltip
  In force   only while something differs from the Defaults: a chip per tactic that is on and per order given by hand
             (a click removes just that one, by who and kind), then Reset all

The launcher and tab row toggle the same window. It can also open with the first member if Show automatically is on.
The bar has its own close button. Plan > Orders bar has "Show automatically" and "Say my orders in
party chat" (feedback round 1, F13: its key orders_in_chat; off, the default, sends every order as the direct command !p
through squadplan.lua plan.order and writes its chat words into the log; on types the /p line).
]]

local O = {
    -- ================================================================ every word the bar sends or shows, in one place
    WORDS = {
        -- (an order's line is made by squadplan.lua plan.orderLine: "!p [who ]words", or "/p [who ]words" with the option on)
        tacticOn = 'tactic %s',
        tacticOff = 'tactic %s off',
        resetAll = 'reset all',
        inforceOff = '/say !squad plan inforce off %s %s',   -- who, kind (P 5.6, D15)
        -- the camp row (the server's words, S3's contract change)
        campHere = '/say !squad camp here',     -- no camp yet: set where you stand
        campMove = '/say !squad camp move',     -- a camp is on: moved where you stand
        campOn = '/say !squad camp on',         -- at the plan's spot of this area (none: where you stand)
        campOff = '/say !squad camp off',
        pullOn = '/say !squad camp start',
        pullOff = '/say !squad camp pause',
        pullTarget = '/say !squad camp pull',  -- (the owner, 2026-12-16) one pull of your current target, also with Pulling off
        pullMe = '/say !squad pull me',
        pullSlot = '/say !squad pull %d',
        pullName = '/say !squad pull %s',
        -- the camp's state as the server says it (campst), in the bar's words
        noCamp = 'No camp',
        waiting = 'Waiting at camp',
        paused = 'Paused',
        ready = 'Ready, %d pulls',
        readyOne = 'Ready, 1 pull',
        pulling = 'Pulling',
        fighting = 'Fighting',
        -- catalogue values that are an order of their own (P 4.3: follow "here" is "stay", "to_marks" is "to marks")
        value = { here = 'stay', to_marks = 'to marks' },
    },
    -- the orders of the row (keys: these, or 'c:<catalogue id>:<value>'); words without the who
    FIXED = {
        { key = 'attack', label = 'Attack my target', words = 'attack' },
        { key = 'stop', label = 'Stop', words = 'stop' },
        { key = 'here', label = 'Position here', words = 'stay' },
        { key = 'follow', label = 'Follow', words = 'follow' },
        { key = 'tomarks', label = 'To marks', words = 'to marks' },
        { key = 'holdmelee', label = 'Hold melee', words = 'hold melee', tip = 'They stay in the fight but do not swing. Cures and hate go on.',
          tip4 = 'They stay in the fight but do not swing. Cures and hate go on. Shots go on: they belong to Hold, magic.' },
        { key = 'holdmagic', label = 'Hold magic', words = 'hold magic', tip = 'No damage spells. Cures and support go on.', tip4 = 'No damage spells and no shots. Cures and support go on.' },
        { key = 'swap', label = 'Swap tank', words = 'tank swap', everyone = true, tip = 'The next tank takes over.', tip4 = 'The new tank goes to the old one first, then takes the monster.' },
    },
    -- (1.83h, the owner) a new player starts small: the four basic orders. Only a start: a saved row is never replaced
    DEFAULT_ROW = 'attack,stop,here,follow',
    -- the start row before 1.83h: a shared orders_row that still holds exactly this was never the player's choice
    OLD_DEFAULT_ROW = 'attack,stop,here,follow,tomarks,holdmelee,holdmagic,swap',
    ROW_MAX = 15,
};

local plan, K = nil, nil;
O.sel = 0;          -- For: 0 everyone, 1-3 a party
O.prevOut = nil;    -- members out at the last look (the bar comes up when it goes from none to some)

-- ---------------------------------------------------------------- settings
local function cfg(key) return K.S.cfg[key]; end
function O.autoOn() return cfg('orders_bar_auto') == 'true'; end

-- ---------------------------------------------------------------- (1.83c, F14) the bar as this character keeps it
-- One small file per character (config/addons/xiforever/<Name_id>/orders_bar.cfg, beside the theme's ui.cfg): the order of
-- the Orders row (row=, catalogue keys and the character's own buttons u:<n>), the order of the pinned tactics on the bar
-- (tactics=) and the character's own buttons (custom=<n>|<who>|<order id>|<value>|<label>|<line>). Another character never
-- gets them. A character with no file of its own starts from the settings' orders_row (the row as it was before 1.83c,
-- for every character; 1.83j: only read, never written); the file, once written, always holds the character's row.
-- The tactics' pins and the camp row stay in the plan (the server: !squad plan tactic <name> pin, !squad plan camprow).
O.FILE = 'orders_bar.cfg';
O.GRID_W = 280;   -- px: one order not on the bar (its name and Pin) in the header's columns
O.CUSTOM_MAX = 12;
O.LABEL_MAX = 20;
O.LINE_MAX = 90;
local store = nil;   -- { id = identity, row = { keys } or nil, tactics = { names }, custom = { buttons }, next = n }

local function identity()
    local U = K.U;
    if U and U.current_identity then return U.current_identity(); end
    return nil;
end

local function storeDir(id)
    local ok, base = pcall(function() return AshitaCore:GetInstallPath(); end);
    if not ok or type(base) ~= 'string' or id == nil then return nil; end
    if not base:match('[/\\]$') then base = base .. '/'; end
    return base .. 'config/addons/xiforever/' .. id .. '/';
end

-- a field of the file: no | and no line breaks ('-' for nothing)
local function field(v)
    v = tostring(v or ''):gsub('[|\r\n]', ' ');
    if v == '' then return '-'; end
    return v;
end
local function unfield(v) if v == nil or v == '-' or v == '' then return nil; end return v; end

local function readStore(id)
    local st = { id = id, row = nil, tactics = {}, custom = {}, next = 1 };
    local dir = storeDir(id);
    local f = dir and io.open(dir .. O.FILE, 'r');
    if not f then return st; end
    st.fromFile = true;   -- (1.83j: a file without a row line still means "no row chosen yet": see O.rowKeys)
    for line in f:lines() do
        local k, v = line:match('^%s*([%a]+)%s*=%s*(.-)%s*$');
        if k == 'row' then
            st.row = {};
            if v ~= 'none' then for key in v:gmatch('[^,]+') do st.row[#st.row + 1] = key; end end
        elseif k == 'tactics' then
            for name in v:gmatch('[^,]+') do st.tactics[#st.tactics + 1] = name; end
        elseif k == 'next' then
            st.next = tonumber(v) or st.next;
        elseif k == 'custom' then
            local f2 = {};
            for x in (v .. '|'):gmatch('([^|]*)|') do f2[#f2 + 1] = x; end
            local n = tonumber(f2[1]);
            if n and #st.custom < O.CUSTOM_MAX then
                -- (1.83d) and what the server's check said: standing 1/0, its kind
                local standing = (f2[7] == '1' and true) or (f2[7] == '0' and false) or nil;
                st.custom[#st.custom + 1] = { id = n, who = unfield(f2[2]) or 'all', order = unfield(f2[3]), value = unfield(f2[4]),
                                              label = unfield(f2[5]), line = unfield(f2[6]), standing = standing, kind = unfield(f2[8]) };
                if n >= st.next then st.next = n + 1; end
            end
        end
    end
    f:close();
    return st;
end

function O.saveStore()
    if store == nil or store.id == nil then return false; end
    local dir = storeDir(store.id);
    if dir == nil then return false; end
    pcall(function() ashita.fs.create_directory(dir); end);
    -- (1.83j) a file always holds the row the character has now: before its first row line, the row shown (the old shared
    -- row, else the four) is written, so writing the file for anything else never changes the row
    if store.row == nil then store.row = O.rowKeys(); end
    local f = io.open(dir .. O.FILE, 'w');
    if not f then return false; end
    if store.row then f:write('row=' .. (#store.row > 0 and table.concat(store.row, ',') or 'none') .. '\n'); end
    if #store.tactics > 0 then f:write('tactics=' .. table.concat(store.tactics, ',') .. '\n'); end
    f:write('next=' .. tostring(store.next) .. '\n');
    for _, c in ipairs(store.custom) do
        f:write(string.format('custom=%d|%s|%s|%s|%s|%s|%s|%s\n', c.id, field(c.who), field(c.order), field(c.value), field(c.label), field(c.line),
            c.standing == true and '1' or (c.standing == false and '0' or '-'), field(c.kind)));
    end
    f:close();
    store.fromFile = true;
    return true;
end

-- the store of the character logged in (read again at a change of character); nil at the title screen
local storeAt = -1000;
function O.store()
    local t = K.now();
    if store ~= nil and t - storeAt < 1 then return store; end
    storeAt = t;
    local id = identity();
    if id == nil then return store; end
    if store == nil or store.id ~= id then store = readStore(id); end
    return store;
end
-- (tests) read the file again, as after a restart
function O.reloadStore() store, storeAt = nil, -1000; return O.store(); end

function O.rowKeys()
    local st = O.store();
    if st and st.row then
        local list = {};
        local seen = {};
        for _, key in ipairs(st.row) do
            -- (1.84) a catalogue order that is another one on this server, once
            local order, value = key:match('^c:(%a+):(%a+)$');
            if order == nil then order = key:match('^c:(%a+)$'); end
            local now, to = order, value;
            if order then now, to = O.moved(order, value); end
            if order and (now ~= order or to ~= value) then key = string.format('c:%s:%s', now, to); end
            if #list < O.ROW_MAX and not seen[key] then seen[key] = true; list[#list + 1] = key; end
        end
        return list;
    end
    -- no row chosen yet (no file, or a file without a row line): (1.83h) a row the player made before per-character files
    -- (the shared orders_row, only read, 1.83j) is kept; empty or the old start row unchanged: the four
    local own = tostring(cfg('orders_row') or '');
    if own == '' or own == O.OLD_DEFAULT_ROW then own = O.DEFAULT_ROW; end
    local list = {};
    if own == 'none' then return list; end
    for key in own:gmatch('[^,]+') do if #list < O.ROW_MAX and not key:find('^u:') then list[#list + 1] = key; end end
    return list;
end

local function setRow(list)
    local st = O.store();
    -- (1.83j) only this character's file: the shared orders_row is a legacy start, read and never written, so characters
    -- cannot change each other's row
    if st then st.row = list; O.saveStore(); end
end
O.setRow = setRow;

-- the usual row again (the Orders menu's "Back to the usual row", the tab's Restore): (review) written into this character's
-- own file, so another character's later edits of the shared start row do not reach it
function O.defaultRow()
    local st = O.store();
    if st then
        st.row = {};
        for key in O.DEFAULT_ROW:gmatch('[^,]+') do st.row[#st.row + 1] = key; end
        O.saveStore();
    end
end

-- ---------------------------------------------------------------- what is there
local function hasSecondParty()
    local D = plan.data;
    if D.plan and (D.plan.state == 'l' or D.plan.state == 'f' or (D.plan.lined or 0) > 0) then return true; end
    if D.parties[2] or D.parties[3] then return true; end
    for _, m in ipairs(D.members.list) do if (m.party or 1) > 1 then return true; end end
    return false;
end

-- members out now: what the plan said (al), the squad list, the client's party; nil when nothing is known yet
local function othersInParty()
    local ok, n = pcall(function ()
        local party = AshitaCore:GetMemoryManager():GetParty();
        local count = 0;
        for i = 1, 17 do
            local active = party:GetMemberIsActive(i);
            if active == true or active == 1 then count = count + 1; end
        end
        return count;
    end);
    return (ok and type(n) == 'number') and n or nil;
end

-- (1.82h) the client's party, read at most once a second (the bar is drawn every frame)
local partyAt, partyN = -1000, nil;
local function partyCount()
    local t = K.now();
    if t - partyAt >= 1 then partyAt, partyN = t, othersInParty(); end
    return partyN;
end

function O.outNow()
    local n = nil;
    local D = plan.data;
    if D.plan and D.plan.out then n = D.plan.out; end
    if K.S.mates and #K.S.mates > 0 then
        local m = 0;
        for _, mate in ipairs(K.S.mates) do if mate.out then m = m + 1; end end
        n = math.max(n or 0, m);
    end
    local party = partyCount();
    if party then n = math.max(n or 0, party); end
    return n;
end

-- (feedback round 1, F6) as shown: a switch on its way shows at once (squadplan.lua plan.tacticOn)
local function tacticIsOn(t) return plan.tacticOn(t); end

-- (the plan's tick "Show the camp row on the orders bar": squadplan.lua's one reader of al's camprow)
local function campRowShown() return plan.campRowShown(); end

-- the chips of In force: tactics that are on, then the orders given by hand (alin; a tactic's own alin is not repeated)
-- (1.82h) the chips and the order entries change only with a server line, an edit or a setting: built once for each
local cache = {};
local function cached(name, key, build)
    local c = cache[name];
    if c ~= nil and c.key == key then return c.value; end
    local value = build();
    cache[name] = { key = key, value = value };
    return value;
end

function O.chips()
    return cached('chips', plan.version or 0, O.buildChips);
end

function O.buildChips()
    local out = {};
    for _, t in ipairs(plan.data.tactics.list) do
        if tacticIsOn(t) then out[#out + 1] = { tactic = t.name, text = 'tactic ' .. t.name }; end
    end
    for _, c in ipairs(plan.data.chips) do
        local isTactic = c.kind == 'tactic' or tostring(c.ends or ''):match('^tactic ') ~= nil;
        local key = string.format('%s:%s', tostring(c.who), tostring(c.kind));
        if not isTactic and not plan.value('inforce', key, 'gone', nil) then out[#out + 1] = c; end
    end
    return out;
end

-- ---------------------------------------------------------------- sending
-- (feedback round 1, F13) an order of the bar: who ('pt2' with For, nil for everyone) and words go through the plan's one
-- order function (squadplan.lua P.order: the direct command !p, the chat words written into the log); O.line is the party chat
-- line it stands for (the tooltips show it)
function O.who(everyone)
    if everyone or O.sel == 0 then return nil; end
    return string.format('pt%d', O.sel);
end
function O.line(words, everyone)
    local _, chat = plan.orderLine(words, O.who(everyone));
    return chat;
end

local function sent(ok, why)
    if not ok then O.notice = { text = 'Not sent: ' .. tostring(why) .. '.', at = K.now() }; return; end
    if plan.barOrdered then plan.barOrdered(); end   -- (the plan asked once after it: the chips it made)
end
-- an order (words without the who)
function O.send(words, everyone)
    sent(plan.order(words, O.who(everyone)));
end
-- a command of its own ('/say !squad camp ...')
local function send(line)
    sent(plan.say(line));
end

-- ---------------------------------------------------------------- the orders: the fixed ones and the catalogue
function O.entries()
    local st = O.store();
    return cached('entries', string.format('%d:%s', plan.version or 0, tostring(st and st.ver or 0)), O.buildEntries);
end

function O.buildEntries()
    local out, seen = {}, {};
    for _, e in ipairs(O.FIXED) do out[#out + 1] = e; seen[e.words] = true; end
    -- (1.83c, F14b) the character's own buttons
    local st = O.store();
    for _, c in ipairs(st and st.custom or {}) do out[#out + 1] = O.customEntry(c); end
    -- (1.87) Attack "on" pinned before round 4: no value of the list any more, sent as it was
    if plan.round4() then
        for _, key in ipairs(st and st.row or {}) do
            if key == 'c:autoattack:on' and not seen[key] then seen[key] = true; out[#out + 1] = { key = key, label = 'Attack: on', words = 'autoattack on', group = 'Attack', tip = 'They hit; a Ranger and a Corsair shoot.' }; end
        end
    end
    for _, o in ipairs(plan.data.orders.list) do
        if o.once or #o.values == 0 then
            if not seen[o.call] then
                seen[o.call] = true;
                out[#out + 1] = { key = 'c:' .. o.id, label = o.label, words = o.call, group = o.label, twice = o.id == 'twohour' };
            end
        else
            -- (1.83c, F15) an order whose value is a mark of this area ("Go to mark", "Bring the enemy to"): one entry with a
            -- dropdown of the marks on the bar, greyed with no marks here
            for _, v in ipairs(o.values) do
                if v == '<marks>' and not seen['pick:' .. o.id] then
                    seen['pick:' .. o.id] = true;
                    out[#out + 1] = { key = 'c:' .. o.id, label = o.label, group = o.label, picker = o };
                end
            end
            -- (the server's catalogue writes the marks of the area as the placeholder <marks>: this area's marks, from alk)
            local values = {};
            for _, v in ipairs(o.values) do
                if v == '<marks>' then
                    for _, m in ipairs(plan.data.marks or {}) do values[#values + 1] = m; end
                else
                    values[#values + 1] = v;
                end
            end
            for _, v in ipairs(values) do if not (plan.rows and plan.rows.R.personOnly(o, v)) then
                -- (1.85) what is sent is the value as the server writes it; the player's words are for the label only
                local said = v:gsub('_', ' ');
                local shown = said;
                local R = plan.rows and plan.rows.R;
                if R and R.round3() and (R.VALUE_LABELS3[o.id] or R.BOXES[o.id] or (R.round4() and (o.id == 'tankpos' or o.id == 'meleepos' or o.id == 'rangedpos' or o.id == 'position' or o.id == 'autoattack'))) then shown = R.valueLabel(o, v); end
                local words = (o.id == 'follow' and O.WORDS.value[v]) or o.call:gsub('{v}', said);
                if not seen[words] then
                    seen[words] = true;
                    out[#out + 1] = { key = string.format('c:%s:%s', o.id, v), label = string.format('%s: %s', o.label, shown), words = words, group = o.label };
                end
            end end
        end
    end
    return out;
end

-- (1.83c, F15) the marks of this area, for a picker
function O.marksHere()
    local out, seen = {}, {};
    for _, m in ipairs(plan.data.markd or {}) do if m.name and not seen[m.name] then seen[m.name] = true; out[#out + 1] = m.name; end end
    for _, name in ipairs(plan.data.marks or {}) do if not seen[name] then seen[name] = true; out[#out + 1] = name; end end
    return out;
end
O.NO_MARKS = 'No marks in this area. Make one on Plan > Marks.';

-- a picker on the bar: the order's name as a dropdown field, its list the marks of this area; a pick gives the order for the
-- bar's For
local function pickerButton(e, id)
    local o = e.picker;
    local marks = O.marksHere();
    local tip = (plan.rows and plan.rows.kindTip(o)) or o.label;
    if #marks == 0 then
        K.button(o.label, id, 0, 0, 'busy');
        K.tooltip(O.NO_MARKS);
        return false;
    end
    local picked = nil;
    plan.style.dropdown(id, o.label, nil, function()
        for _, m in ipairs(marks) do
            local words = o.call:gsub('{v}', m);
            if K.button(m, id .. 'm' .. m, 0, 0) then picked = words; if K.has('CloseCurrentPopup') then K.imgui.CloseCurrentPopup(); end end
            K.tooltip(((plan.rows and plan.rows.valueTip(o, m)) or '') .. '\n' .. O.line(words));
        end
    end, { title = o.label, sub = O.sel > 0 and ('for PT' .. O.sel) or 'for everyone', popW = 260, tip = tip });
    if picked then O.send(picked); end
    return picked ~= nil;
end

local function orderButton(e, id)
    if e.custom then return O.customButton(e, id); end
    if e.picker then return pickerButton(e, id); end
    local line = O.line(e.words, e.everyone);
    local clicked;
    if e.twice then clicked = plan.confirm(e.label, id, 0, nil, e.key);
    else clicked = K.button(e.label, id, 0, 0); end
    if clicked then O.send(e.words, e.everyone); end
    local tip = (plan.round4() and e.tip4) or e.tip or O.tipOf(e);
    K.tooltip((tip and (tip .. '\n') or '') .. line);
    return clicked;
end

local function ordersPopup()
    local imgui, C = K.imgui, K.C;
    local row = O.rowKeys();
    local at = {};
    for i, key in ipairs(row) do at[key] = i; end
    local group = nil;
    for i, e in ipairs(O.entries()) do
        if e.group ~= group and e.group then K.colorText(C.gold, e.group); end
        group = e.group;
        if orderButton(e, 'k2o' .. i) and K.has('CloseCurrentPopup') then imgui.CloseCurrentPopup(); end
        imgui.SameLine(0, 6);
        local on = at[e.key] ~= nil;
        local full = not on and #row >= O.ROW_MAX;
        if K.button(on and 'On the row' or 'Not on the row', 'k2orow' .. i, 0, 0, (on and 'on') or (full and 'busy') or nil) then
            if on then table.remove(row, at[e.key]); else row[#row + 1] = e.key; end
            setRow(row);
            row, at = O.rowKeys(), {};
            for j, key in ipairs(row) do at[key] = j; end
        end
        K.tooltip(on and 'Click to take it off the bar.' or (full and string.format('The bar holds %d buttons. Take one off first.', O.ROW_MAX) or 'Click to add it to the bar.'));
    end
    if K.button('Back to the usual row', 'k2orowdefault', 0, 0) then O.defaultRow(); end
    K.tooltip('Back to Attack my target, Stop, Position here and Follow. Your own buttons stay saved, off the bar.');
end

-- ---------------------------------------------------------------- the rows
local function caption(text)
    K.colorText(K.C.gold, text);
    K.imgui.SameLine(K.px(64), 0);
end

local function forRow()
    if not hasSecondParty() then O.sel = 0; return; end
    caption('For');
    for i = 0, 3 do
        if i > 0 then K.imgui.SameLine(0, 4); end
        if K.button(i == 0 and 'All' or ('PT' .. i), 'k2for' .. i, 0, 0, O.sel == i and 'selected' or nil) then O.sel = i; end
        K.tooltip(i == 0 and 'Orders go to everyone.' or string.format('Orders go to party %d only.', i));
    end
end

local function ordersRow()
    local imgui = K.imgui;
    -- (1.83a) a dropdown field (the framework's combo) whose list is the orders pop-out (buttons that send, and the ticks of
    -- which are on this row: a pop-out, not a list of words)
    plan.style.dropdown('k2orders', 'Orders', 60, function(opened)
        if opened and plan.askOrders then plan.askOrders(); end   -- (fix round 3: the pop-up needs the catalogue)
        ordersPopup();
    end, { title = 'Orders', sub = 'click to send; On the row adds it to the bar', popW = 460, tip = 'Every order, and which ones are on the bar.' });
    imgui.SameLine(K.px(64), 0);
    local byKey = {};
    for _, e in ipairs(O.entries()) do byKey[e.key] = e; end
    local first = true;
    for i, key in ipairs(O.rowKeys()) do
        local e = byKey[key];
        if e then
            if not first then imgui.SameLine(0, 4); end
            first = false;
            orderButton(e, 'k2row' .. i);
        end
    end
    if first then K.dimText('No buttons: add some in Orders'); end
end

local function tacticsRow()
    local pinned = {};
    for _, t in ipairs(O.tacticOrder()) do if plan.value('tacticpin', t.name, 'pinned', t.pinned) == true then pinned[#pinned + 1] = t; end end
    if #pinned == 0 then return; end
    caption('Tactics');
    for i, t in ipairs(pinned) do
        if i > 1 then K.imgui.SameLine(0, 4); end
        local on = tacticIsOn(t);
        local line = O.line(string.format(on and O.WORDS.tacticOff or O.WORDS.tacticOn, t.name), true);
        if K.button(t.name, 'k2tac' .. t.name, 0, 0, on and 'on' or nil) then plan.rows.after('tactic:' .. t.name, function() sent(plan.toggleTactic(t)); end); end
        K.tooltip((t.about ~= '' and (t.about .. '\n') or '') .. (on and 'On. Click to turn it off.' or 'Click to turn it on.') .. '\n' .. line);
    end
    -- (1.83c, review) a refused switch: the server's reason, here where the click was made
    for _, t in ipairs(pinned) do
        local no = plan.refusal('tacticstate', t.name);
        if no then K.colorText(K.C.warn or K.C.gold, string.format('%s: %s', t.name, tostring(no.why))); end
    end
end

-- the camp's state in the bar's words (campst: on, paused, state, pulls)
function O.campText(camp)
    local W = O.WORDS;
    if not (camp and camp.on) then return W.noCamp; end
    if camp.paused then return (camp.pulls or 0) == 0 and W.waiting or W.paused; end
    if camp.state == 'pulling' then return W.pulling; end
    if camp.state == 'fighting' then return W.fighting; end
    if (camp.pulls or 0) == 1 then return W.readyOne; end
    return string.format(W.ready, camp.pulls or 0);
end

-- (1.83p, the owner: the Camp row was the bar's longest) the state, in the Pulls button's tooltip: nothing that the buttons beside it say already
-- ("Camp: off", "Pulls: off" with no pulls), else one word; the sentence is its tooltip. -> text, tooltip
function O.campShort(camp)
    if not (camp and camp.on) then return '', nil; end
    local n = camp.pulls or 0;
    local count = n == 1 and '1 pull' or string.format('%d pulls', n);
    if camp.paused then
        if n == 0 then return '', nil; end
        return count, string.format('Pulls are off. %s so far at this camp.', count);
    end
    if camp.state == 'pulling' then return O.WORDS.pulling, string.format('The puller is out for the next monster. %s so far.', count); end
    if camp.state == 'fighting' then return O.WORDS.fighting, string.format('They fight at the camp. %s so far.', count); end
    -- (what the puller waits for, the server's campwait line, as the release's Camp row says it)
    if K.X.campWait then
        return 'Waiting', string.format('%s. The puller goes on by itself when this changes. %s so far.', (tostring(K.X.campWait):gsub('^%l', string.upper):gsub('%.$', '')), count);
    end
    return 'Ready', string.format('Ready for the next pull. %s so far.', count);
end

local function campSay(line)
    send(line);
    if K.ask then K.ask(1.5); end
end

local function campRow()
    if not campRowShown() then return; end
    local imgui, W = K.imgui, O.WORDS;
    local S = K.S;
    local camp = S.camp or { on = false, puller = 0 };
    -- (the camp's state comes with the squad panel: with the menu closed, ask once in a while, as the release's camp bar)
    if not S.open[1] and K.now() - (S.lastAsk or 0) > 600 and K.ask then K.ask(0); end
    caption('Camp');
    local here = camp.on and W.campMove or W.campHere;
    if K.button('Camp here', 'k2camphere', 0, 0) then campSay(here); end
    K.tooltip((camp.on and 'Moves the camp to where you stand.' or 'Sets the camp where you stand.') .. '\nSends:  ' .. here);
    imgui.SameLine(0, 4);
    local onOff = camp.on and W.campOff or W.campOn;
    -- (1.83p: as wide as with "off", so nothing beside it moves when it is switched)
    if K.button(camp.on and 'Camp: on' or 'Camp: off', 'k2campon', plan.buttonNeed('Camp: off'), 0, camp.on and 'on' or nil) then campSay(onOff); end
    K.tooltip((camp.on and 'Lifts the camp (its spot stays in the plan).' or 'Camps at this plan\'s spot here (none yet: where you stand).') .. '\nSends:  ' .. onOff);
    imgui.SameLine(0, 4);
    local pulling = camp.on and not camp.paused;
    local pullLine = pulling and W.pullOff or W.pullOn;
    -- (1.83s) what the puller does now is in this button's tooltip; that it waits, which nobody can see in the game, is on the
    -- button. As wide as its longest word, so the row (the bar's longest) keeps its width
    local state, stateTip = O.campShort(camp);
    local pullWord = (not pulling and 'Pulls: off') or (state == 'Waiting' and 'Pulls: wait') or 'Pulls: on';
    if K.button(pullWord, 'k2pull', plan.buttonNeed('Pulls: wait'), 0, (not camp.on and 'busy') or (pulling and 'on') or nil) and camp.on then
        campSay(pullLine);
    end
    K.tooltip(not camp.on and 'No camp: Camp: on first.' or ((stateTip and (stateTip .. '\n') or '')
        .. (pulling and 'Click: the puller stops pulling (the squad still holds camp).' or 'Click: the puller pulls.') .. '\nSends:  ' .. pullLine));
    imgui.SameLine(0, 4);
    -- Pull target: the plan's puller (not you) pulls your current target once, to the camp (no camp: to you)
    local someone = (camp.puller or 0) ~= 0 or camp.botPuller ~= nil;
    if K.button('Pull target', 'k2pulltarget', 0, 0, (not someone) and 'busy' or nil) and someone then campSay(W.pullTarget); end
    K.tooltip(someone and ('The puller pulls your current target once and brings it back. Works with Pulls: off.  !squad camp pull')
        or 'You are the puller: set a puller first.');
    imgui.SameLine(0, 4);
    K.dimText('Puller');
    imgui.SameLine(0, 4);
    local names, current = { 'You' }, 'You';
    local bySlot, bots = {}, {};
    for _, mate in ipairs(S.mates or {}) do
        if mate.out then
            names[#names + 1] = mate.name;
            bySlot[mate.name] = mate.slot;
            if mate.slot == camp.puller then current = mate.name; end
        end
    end
    for _, b in ipairs(camp.bots or {}) do
        names[#names + 1] = b; bots[b] = true;
        if camp.botPuller == b then current = b; end
    end
    -- (a long name is cut in the field; whole in the tooltip and in the open list, which is as wide as its longest name)
    -- (room for four letters and the arrow)
    local pick = plan.combo('k2puller', current, names, math.min(90, plan.style.comboNeed({ 'Mmmm' })), { exact = true });
    K.tooltip(current == 'You' and 'You pull. Pick who pulls.' or (current .. ' pulls. Pick who pulls.'));
    if pick and pick ~= current then
        if pick == 'You' then campSay(W.pullMe);
        elseif bots[pick] then campSay(string.format(W.pullName, pick));
        elseif bySlot[pick] then campSay(string.format(W.pullSlot, bySlot[pick])); end
    end
end

-- (1.83q) a command in force as the bar names it: the server sends it as typed ("mira rest 80"), the two rest values in words
function O.chipText(text)
    text = tostring(text or '');
    text = text:gsub('%f[%w]restfight (%d+)%f[^%w]', 'rest in fights below %1%%');
    -- (1.84) the words of round 3, and "stay"
    text = text:gsub('%f[%w]engagedist (%d+)%f[^%w]', 'engage distance %1'):gsub('%f[%w]raisewait 0+%f[^%w]', 'don\'t wait for a Raise'):gsub('%f[%w]raisewait (%d+)%f[^%w]', 'wait for Raise %1 min.');
    text = text:gsub('%f[%w]join defend%f[^%w]', 'join with me, or if attacked'):gsub('%f[%w]join me%f[^%w]', 'join with me only'):gsub('%f[%w]join order%f[^%w]', 'join on my order');
    if plan.round4() then
        text = text:gsub('%f[%w]meleepos (%a+)', 'melee position %1'):gsub('%f[%w]rangedpos (%a+)', 'ranged position %1'):gsub('%f[%w]tankpos (%w+)', 'tank position %1');
        text = text:gsub('%f[%w]spacing (%d+)', 'ranged spacing %1'):gsub('%f[%w]autoattack (%a+)', 'attack %1'):gsub('%f[%w]stack$', 'gather on the tank');   -- ("stack on me", "stack on <mark>": as they are)
    end
    text = text:gsub('^stay$', 'position here'):gsub('(%s)stay$', '%1position here');
    return (text:gsub('%f[%w]rest (%d+)%f[^%w]', 'rest below %1%%'));
end

-- (1.87) an order in plain words: "Party 1: Melee position, With me". who as the server writes it (nil, all: everyone, no name in
-- front), call as typed after /p without it; nil when the catalogue has no such order
function O.plain(who, call)
    local R = plan.rows and plan.rows.R;
    if R == nil or call == nil then return nil; end
    call = O.callNow((tostring(call):lower():gsub('_', ' '):gsub('%s+', ' '):gsub('^ ', ''):gsub(' $', '')));
    local e, len = nil, -1;
    for _, one in ipairs(plan.data.orders.list or {}) do
        local head = (one.call or ''):gsub('%s*{v}.*$', '');
        if #head > len and head ~= '' and (call == head or call:sub(1, #head + 1) == head .. ' ') then e, len = one, #head; end
    end
    local ends = call:match('^(%a+) off$');
    if plan.round4() and ends and O.ENDS[ends] then e, len = R.entry(O.ENDS[ends]), #ends; end
    if e == nil then return nil; end
    local value = call:sub(len + 2);
    if value == '' then value = (e.id == 'hold' and 'all') or nil; end
    local said = e.label;
    if e.id == 'attack' then said = value and ('Attack ' .. tostring(value):gsub('^%l', string.upper)) or e.label;
    elseif value then said = string.format('%s, %s', e.label, value == 'off' and 'off' or R.valueLabel(e, (value:gsub(' ', '_')))); end
    local whose = (who ~= nil and who ~= 'all') and R.whoLabel(who):gsub('PT(%d)', 'Party %1') or nil;
    return whose and string.format('%s: %s', whose, said) or said;
end
-- a chip of In force: its text is the chat line that made it (several with ; between), its who a field of its own
function O.chipPlain(c)
    if c.kind == nil or c.kind == 'kill' then return nil; end
    local whoSet = { ['and'] = true, party = true };
    for x in tostring(c.who or ''):lower():gmatch('[^_%s]+') do whoSet[x] = true; whoSet[(x:gsub('^pt', ''))] = true; end
    local out = {};
    for part in (tostring(c.text or '') .. ';'):gmatch('([^;]*);') do
        local toks = {};
        for x in part:lower():gsub('_', ' '):gmatch('%S+') do toks[#toks + 1] = x; end
        local i = 1;
        while toks[i] and whoSet[toks[i]] and toks[i + 1] do i = i + 1; end
        if #toks > 0 then
            local said = O.plain(#out == 0 and c.who or nil, table.concat(toks, ' ', i));
            if said == nil then return nil; end
            out[#out + 1] = said;
        end
    end
    return #out > 0 and table.concat(out, '; ') or nil;
end

-- (1.83r) the basic orders say the same here as in the rows of the Defaults and the tactics (squadplan_rows.lua KIND_TIPS)
function O.tipOf(e)
    local R = plan.rows and plan.rows.R;
    local t = R and R.kindTipOf(e.key) and R.kindText(e.key) or '';
    return t ~= '' and t or nil;
end

-- the chip's words. (1.83s) "Stopped: until ..." names its members in its who field only: they go in front, unless they are many
function O.chipLabel(c)
    local said = (c.kind ~= 'stop' and c.kind ~= 'lift') and O.chipPlain(c) or nil;
    if said then return said; end
    local text = O.chipText(c.text);
    if (c.kind ~= 'stop' and c.kind ~= 'lift') or c.who == nil or c.who == 'all' then return text; end
    local who = O.chipWho(c);
    who = #who <= 12 and who or 'Some';
    -- (1.83t) "Holds lifted for the attack on Ouryu": shorter with the members in front, the tooltip says the rest
    if c.kind == 'lift' then return string.format('%s: %s', who, (text:gsub('^H', 'h'):gsub('for the attack on ', 'for ', 1))); end
    return string.format('%s stopped%s', who, (text:gsub('^[Ss]topped', '')));
end
function O.chipWho(c)
    local out = {};
    for w in tostring(c.who or ''):gmatch('[^_%s,]+') do
        if w ~= 'and' then out[#out + 1] = w:match('^pt%d$') and w:upper() or (w:sub(1, 1):upper() .. w:sub(2)); end
    end
    return table.concat(out, ', ');
end

local function inForceRow()
    local chips = O.chips();
    if #chips == 0 then return; end
    local imgui = K.imgui;
    caption('In force');
    for i, c in ipairs(chips) do
        if i > 1 then K.X.fitAt(K.X.textW(O.chipLabel(c)) + K.X.sv(24), K.px(64), 4); end
        if c.tactic then
            local line = O.line(string.format(O.WORDS.tacticOff, c.tactic), true);
            if K.button(c.text .. ' x', 'k2chipt' .. c.tactic, 0, 0, 'on') then
                local t = plan.data.tactics.byName[c.tactic];
                if t and plan.tacticOn(t) then sent(plan.toggleTactic(t)); else O.send(string.format(O.WORDS.tacticOff, c.tactic), true); end
            end
            K.tooltip('Click to turn the tactic off.\n' .. line);
        else
            local line, key;
            if c.who and c.kind then
                key = string.format('%s:%s', c.who, c.kind);
                line = string.format(O.WORDS.inforceOff, c.who, c.kind);
            else
                line = O.line(tostring(c.ends or ''), true);   -- (a server without who and kind: the call that ends it)
            end
            if K.button(O.chipLabel(c) .. ' x', 'k2chip' .. i, 0, 0, 'on') then
                if key then plan.edit('inforce', key, 'inforce:' .. key, line, { gone = true }); else O.send(tostring(c.ends or ''), true); end
            end
            -- (the real server's text of a hand order is its chat line, who included: "mira hold magic"; an older text without
            -- the who gets it put in front)
            local made = tostring(c.text):gsub('^[^:]*: ', '');
            local who = (c.who and c.who ~= 'all') and c.who or nil;
            if who and made:lower():sub(1, #who + 1) ~= who:lower() .. ' ' then made = who .. ' ' .. made; end
            if c.kind == 'stop' then
                local R = plan.rows and plan.rows.R;
                K.tooltip(string.format('%s.\nClick to end it: they fight again as Join fights %s.',
                    (who == nil and 'Everyone' or O.chipWho(c)) .. ' was told to stop', R and R.round3() and 'says' or 'and Defend the party say'));
            elseif c.kind == 'lift' then
                K.tooltip(string.format('Attacking in spite of a hold: %s. They hold again when the attack order ends.\nClick: they hold again now, the attack goes on.',
                    who == nil and 'everyone told to hold' or O.chipWho(c)));
            elseif c.kind == 'attack' and c.both then
                -- (1.95, 2026-12-30, Discord Jaymz) the attack order and the primary target on one monster: one chip
                K.tooltip(string.format('/p %s\nIt is the primary target too: everyone fights it first, and it is never put to sleep.\nClick to cancel both.', made));
            else
                K.tooltip(string.format('/p %s\nClick to cancel it.', made));
            end
        end
    end
    imgui.SameLine(0, 8);
    local reset = O.line(O.WORDS.resetAll, true);
    if K.button('Reset all', 'k2resetall', 0, 0) then O.send(O.WORDS.resetAll, true); end
    K.tooltip('Reset: cancels every active command and turns every tactic off.\n' .. reset);
end

-- ---------------------------------------------------------------- the window
local function window()
    local imgui, G, U, X = K.imgui, K.G, K.U, K.X;
    local flags = 0;
    for _, name in ipairs({ 'ImGuiWindowFlags_NoResize', 'ImGuiWindowFlags_NoScrollbar', 'ImGuiWindowFlags_NoCollapse',
                            'ImGuiWindowFlags_AlwaysAutoResize', 'ImGuiWindowFlags_NoFocusOnAppearing' }) do
        flags = flags + (G(name) or 0);
    end
    local x, y = tonumber(cfg('orders_bar_x')), tonumber(cfg('orders_bar_y'));
    -- (1.83c) Reset its position (the Orders bar tab): put back once where a first use puts it
    if K.has('SetNextWindowPos') then
        if O.resetPos then imgui.SetNextWindowPos({ 260, 320 }, G('ImGuiCond_Always') or 1); O.resetPos = nil; x, y = nil, nil;
        else imgui.SetNextWindowPos({ x or 260, y or 320 }, G('ImGuiCond_FirstUseEver') or 4); end
    end
    local token = U.push(imgui, X.menu.window, X.vars());
    local open = { true };
    local fontPushed = X.pushFont();
    local began = imgui.Begin('Orders bar###sm_ordersbar', open, flags);
    local ok, err = pcall(function ()
        if not began then return; end
        K.scaleWindow();
        forRow();
        ordersRow();
        tacticsRow();
        campRow();
        inForceRow();
        if O.notice and K.now() - O.notice.at < 8 then K.wrapped(O.notice.text, K.C.warn or K.C.gold); end
        if K.has('GetWindowPos') then
            local wx, wy = X.imNumber('GetWindowPos', 1), X.imNumber('GetWindowPos', 2);
            if wx and wy and (x == nil or y == nil or math.abs(wx - x) >= 1 or math.abs(wy - y) >= 1) then
                K.setCfg('orders_bar_x', math.floor(wx));
                K.setCfg('orders_bar_y', math.floor(wy));
            end
        end
    end);
    K.S.scaledNow = false;
    imgui.End();
    X.popFont(fontPushed);
    U.pop(imgui, token);
    if not open[1] then plan.setBarOpen(false); end
    if not ok then error(err, 0); end
end

-- once a frame with plans1: the bar comes up by itself when the first member is out, and is drawn while shown
local function bar()
    if not plan.on() then return; end
    local out = O.outNow();
    if out ~= nil then
        if O.prevOut ~= nil and O.prevOut == 0 and out > 0 and O.autoOn() and not plan.barOpen() then plan.setBarOpen(true); end
        O.prevOut = out;
    end
    local shown = plan.barOpen() and K.X.inWorld();
    -- (the plan in use, its tactics and chips: asked once when the bar comes up; squadplan.lua keeps it current after that)
    if shown and not O.wasShown then plan.ask('/say !squad plan ui'); end
    O.wasShown = shown;
    if not shown then return; end
    window();
end

-- (1.83c, F14) the bar's options moved to Plan > Orders bar: a pointer here
local function options()
    if K.button('Orders bar options...', 'k2optbar', 0, 0) then plan.open('Plan', 'Orders bar'); end
    K.tooltip('Opens Plan > Orders bar.');
end

-- K3: a party heading's click makes that party the bar's For
function O.setFor(n)
    n = tonumber(n) or 0;
    if n < 0 or n > 3 then n = 0; end
    O.sel = n;
end

-- ================================================================ (1.83c, F14b) the character's own buttons
-- A button is a saved order by hand: who + an order of the catalogue + its value (the rows editor's choices: only the who the
-- order takes), with a short label; or (Advanced) a line as typed. An order with a standing value is a toggle: lit exactly
-- while its In force chip (alin, same who and kind) is there; a click gives it (plan.order: !p), a second click ends it with
-- the chip's own end (!squad plan inforce off <who> <kind>), so the button and the chip always agree. An order that happens
-- once is a press. An Advanced line is a press: a '!' command goes as a command, anything else as an order.

local function lower(v) return tostring(v or ''):lower(); end

-- what the button gives: { e (catalogue entry), call, toggle, who }
-- (1.84) a button saved before round 3 whose order is another one there: Defend the party is a value of Join fights, and so is
-- "after my first hit" (the server reads the old words alike: alliance_calls.lua C.JOIN_OLD, CALL.defend)
O.MOVED = { defend = { on = 'defend', off = 'me' }, join = { engage = 'defend', first = 'defend' }, assist = { on = 'defend', off = 'order' } };
-- (1.86) and the ones round 4 says in other words: Side, Front and Spread out are a Position and the Ranged spacing
-- (1.87) not "off" of these: it gives the value back, which no value says; it is sent as it was (O.ENDS). Nor Attack "on": the game
-- reads it by the member's job (a Ranger shoots)
O.MOVED4 = { side = { on = { 'position', 'side' } }, front = { on = { 'position', 'front' } }, spread = { on = { 'spacing', '6' } },
             position = { normal = { 'position', 'any' } }, autoattack = { job = { 'autoattack', 'auto' } } };
O.ENDS = { side = 'position', front = 'position', spread = 'spacing' };   -- [order of before] = the entry its "off" ends
function O.moved(order, value)
    local R = plan.rows and plan.rows.R;
    local now = plan.round4() and O.MOVED4[order] and O.MOVED4[order][value or 'on'];
    if now then return now[1], now[2]; end
    local to = R and R.round3() and O.MOVED[order] and O.MOVED[order][value or 'on'];
    if to then return 'join', to; end
    return order, value;
end

-- (1.85) a typed order in the words of now ("defend off" is "join me"), and the kind it has there
function O.callNow(call)
    local R = plan.rows and plan.rows.R;
    if not (R and R.round3()) then return call; end
    if plan.round4() then
        call = call:gsub('^spread (%d+)$', 'spacing %1'):gsub('^tank position ', 'tankpos '):gsub('^tankpos on ', 'tankpos '):gsub('^tankpos to ', 'tankpos '):gsub('^away (%d+)$', 'stand back %1');
    end
    local was, v = call:match('^(%a+) (%a+)$');
    if was == nil then was = call:match('^%a+$'); end
    if was then
        local now, to = O.moved(was, v);
        if now ~= was or to ~= v then return now .. ' ' .. to; end
    end
    if call == 'position here' then return 'stay'; end
    return (call:gsub('^engage distance ', 'engagedist '));
end
-- the kind of a typed order as the catalogue has it (the entry whose command it starts with), else the one that was saved
function O.kindNow(kind, call)
    local R = plan.rows and plan.rows.R;
    if not (R and R.round3()) then return kind; end
    local best, len = nil, -1;
    for _, e in ipairs(call and plan.data.orders.list or {}) do
        local head = (e.call or ''):gsub('%s*{v}.*$', '');
        if #head > len and e.kind and (call == head or call:sub(1, #head + 1) == head .. ' ') then best, len = e.kind, #head; end
    end
    return best or (kind == 'defend' and 'join') or kind;
end

function O.customOrder(c)
    local R = plan.rows;
    if c.line or R == nil then return nil; end
    if plan.round4() and O.ENDS[c.order] and c.value == 'off' then
        local ended = R.entry(O.ENDS[c.order]);
        return ended and { e = ended, call = c.order .. ' off', toggle = false, who = (c.who and c.who ~= 'all') and c.who or nil, kind = ended.kind, ends = true } or nil;
    end
    local order, value = O.moved(c.order, c.value);
    local e = R.entry(order);
    if e == nil then return nil; end
    local call = R.callOf(e, value);
    local toggle = not e.once and e.id ~= 'kill' and e.kind ~= nil and e.kind ~= '-';
    -- (1.83d) the server's check says it when the button was made: a standing order is a toggle, else a press
    if c.standing ~= nil then toggle = c.standing; end
    return { e = e, call = call, toggle = toggle, who = (c.who and c.who ~= 'all') and c.who or nil, kind = O.kindNow((order == c.order and c.kind) or e.kind) };
end

function O.customLabel(c)
    if c.label then return c.label; end
    if c.line then return c.line; end
    local o = O.customOrder(c);
    if o == nil then return tostring(c.order or '?'); end
    return O.plain(o.who, o.call) or string.format('%s%s', o.who and (o.who:gsub('_', ' ') .. ' ') or '', o.call);
end

-- (1.83h) what a button does, in one line: "Toggle: sends /p pt2 hold magic and turns off with a second click." / "Press: sends
-- /p koten tank swap once." / "Press: sends !squad camp pull once."
function O.describe(c)
    if c.line and c.line:find('^%s*!') then return string.format('Press: sends %s once.', (c.line:gsub('^%s+', ''))); end
    local text = O.orderText(c) or '?';
    local toggle = (c.line and O.lineToggle(c) ~= nil) or (not c.line and O.customOrder(c) ~= nil and O.customOrder(c).toggle);
    if toggle then return string.format('Toggle: sends /p %s and turns off with a second click.', text); end
    return string.format('Press: sends /p %s once.', text);
end

function O.customEntry(c)
    return { key = 'u:' .. c.id, label = O.customLabel(c), custom = c, group = 'Your buttons' };
end

-- why the button cannot be used now, or nil: a member who is not in the plan in use, a mark this area does not have
function O.customWhy(c)
    local who = lower(c.who);
    if who ~= '' and who ~= 'all' and not who:match('^pt%d$') then
        local known = false;
        for _, role in ipairs((plan.rows and plan.rows.R.ROLES) or {}) do if role == who then known = true; end end
        -- (2026-12-28) the jobs this world has (an optional job with its switch on is one), not the era's fixed 18
        for _, j in ipairs((plan.jobsNow and plan.jobsNow()) or plan.JOBS or {}) do if j:lower() == who then known = true; end end
        if not known then
            local inPlan = false;
            for _, m in ipairs(plan.data.members.list or {}) do if lower(m.name) == who then inPlan = true; end end
            -- (1.88) who is out now; and while the members of the plan have not been read (the bar is up from the log in, they are
            -- asked for when Plan > Members is first opened) nobody is called a stranger: the game answers then
            for _, m in ipairs(plan.data.live.members or {}) do if lower(m.name) == who then inPlan = true; end end
            inPlan = inPlan or #(plan.data.members.list or {}) == 0;
            if not inPlan then return string.format('%s is not in this plan.', c.who:sub(1, 1):upper() .. c.who:sub(2)); end
        end
    end
    local o = O.customOrder(c);
    if o and o.e.values and #o.e.values > 0 and o.e.values[1] == '<marks>' then
        local here = false;
        for _, m in ipairs(O.marksHere()) do if lower(m) == lower(c.value) then here = true; end end
        if not here then return string.format('No mark named %s in this area.', tostring(c.value)); end
    end
    if not c.line and o == nil then return 'This command is not available right now.'; end
    return nil;
end

-- (1.83d) a who in the server's canonical spelling, as alin says it: lower case, the who-words sorted with _ between them
-- ("and" left out), pt<n> for a party, all for everyone ("mira and wabu" and "wabu and mira" are both mira_wabu)
function O.canonWho(who)
    local w = lower(who):gsub('party%s*(%d)', 'pt%1');
    local words = {};
    for x in w:gmatch('[^%s_,]+') do if x ~= 'and' then words[#words + 1] = x; end end
    if #words == 0 or (#words == 1 and (words[1] == 'all' or words[1] == 'everyone')) then return 'all'; end
    table.sort(words);
    return table.concat(words, '_');
end

-- the chip of a toggle: an order by hand of that who and kind in force (alin), or nil. An Advanced line: the chip whose text is
-- the line
-- (final review) an Advanced line's who and order: the leading who-words (everyone, a party, a role, a job, a member of the plan or
-- the roster, "and") and the rest. -> canonical who, the order words; nil when no order is left
function O.parseLine(line)
    local whoWords = { ['and'] = true, all = true, everyone = true, party = true };
    for p = 1, 3 do for place = 1, 6 do whoWords[string.format('slot%d%d', p, place)] = true; end end   -- (a shared plan's empty places)
    for _, w in ipairs((plan.rows and plan.rows.whoList('all')) or {}) do whoWords[lower(w[1])] = true; end
    local toks = {};
    for x in lower(line):gsub('^/p%s+', ''):gsub('^/party%s+', ''):gmatch('%S+') do toks[#toks + 1] = x; end
    local i = 1;
    while toks[i] and toks[i + 1] and (whoWords[toks[i]] or (toks[i - 1] == 'party' and toks[i]:match('^%d$'))) do i = i + 1; end
    -- (only who-words: no order to read)
    if toks[i] == nil or (i == #toks and whoWords[toks[i]]) then return nil; end
    local whoText = table.concat(toks, ' ', 1, i - 1);
    return O.canonWho(whoText), table.concat(toks, ' ', i);
end

-- an Advanced line is a toggle when the server's check said it stands and its who and order can be read; else a press
function O.lineToggle(c)
    if not c.line or c.standing ~= true or c.kind == nil then return nil; end
    local who, call = O.parseLine(c.line);
    if who == nil then return nil; end
    return { who = who, call = call };
end

function O.customChip(c)
    if c.line then
        local t = O.lineToggle(c);
        if t == nil then return nil; end
        for _, chip in ipairs(O.chips()) do
            if not chip.tactic and chip.kind == O.kindNow(c.kind, O.callNow(t.call)) and O.canonWho(chip.who) == t.who and O.chipSays(chip, t.call) then return chip; end
        end
        return nil;
    end
    local o = O.customOrder(c);
    if o == nil or not o.toggle then return nil; end
    local who = O.canonWho(o.who or 'all');
    for _, chip in ipairs(O.chips()) do
        if not chip.tactic and chip.kind == o.kind and O.canonWho(chip.who) == who and O.chipSays(chip, o.call) then return chip; end
    end
    return nil;
end

-- (1.83d, review) does this chip say THIS order? Its text is the chat line(s) that made it ("pt2 to wall"; two holds that add
-- up: "pt2 hold melee; pt2 hold magic"): each part without its who-words is compared with the button's order. A hold of all
-- of it ("hold", "hold all", or melee and magic together) covers hold melee and hold magic too.
local function words(text) return (lower(text):gsub('_', ' '):gsub('%s+', ' '):gsub('^ ', ''):gsub(' $', '')); end
function O.chipSays(chip, call)
    local whoSet = { ['and'] = true };
    for x in lower(chip.who):gmatch('[^_%s]+') do whoSet[x] = true; end
    local said = {};
    for part in (tostring(chip.text or '') .. ';'):gmatch('([^;]*);') do
        local toks = {};
        for x in words(part):gmatch('%S+') do toks[#toks + 1] = x; end
        local i = 1;
        while toks[i] and whoSet[toks[i]] and toks[i + 1] do i = i + 1; end
        said[O.callNow(table.concat(toks, ' ', i))] = true;
    end
    call = O.callNow(words(call));   -- (1.84, 1.85: typed in the words of before, the button's line or the order in force)
    if said[call] then return true; end
    -- (F17) keep asleep: one monster at a time per who, and the chip may name it: any keep asleep chip is this order's
    if chip.kind == 'keepasleep' and call:find('^keep asleep') then return true; end
    local allHeld = said['hold'] or said['hold all'] or (said['hold melee'] and said['hold magic']);
    if call == 'hold' or call == 'hold all' then return allHeld == true; end
    if call == 'hold melee' or call == 'hold magic' then return allHeld == true; end
    return false;
end

function O.customButton(e, id)
    local c = e.custom;
    local why = O.customWhy(c);
    if why then
        K.button(e.label, id, 0, 0, 'busy');
        K.tooltip(why);
        return false;
    end
    if c.line then
        local chip = O.customChip(c);
        local clicked = K.button(e.label, id, 0, 0, chip and 'on' or nil);
        if clicked then
            if chip then
                local key = string.format('%s:%s', chip.who, chip.kind);
                plan.edit('inforce', key, 'inforce:' .. key, string.format(O.WORDS.inforceOff, chip.who, chip.kind), { gone = true });
            else
                O.sendLine(c.line);
            end
        end
        K.tooltip((chip and 'On. Click to turn it off.\n' or '') .. O.describe(c));
        return clicked;
    end
    local o = O.customOrder(c);
    local chip = O.customChip(c);
    local clicked;
    if o.e.id == 'twohour' then clicked = plan.confirm(e.label, id, 0, nil, e.key);
    else clicked = K.button(e.label, id, 0, 0, chip and 'on' or nil); end
    if clicked then
        if chip then
            local key = string.format('%s:%s', chip.who, chip.kind);
            plan.edit('inforce', key, 'inforce:' .. key, string.format(O.WORDS.inforceOff, chip.who, chip.kind), { gone = true });
        else
            sent(plan.order(o.call, o.who));
        end
    end
    local R = plan.rows;
    K.tooltip(string.format('%s%s\n%s', chip and 'On. Click to turn it off.\n' or '', O.describe(c),
        R and R.valueTip(o.e, c.value, R.R.jobOf and R.R.jobOf(c.who)) or o.call));
    return clicked;
end

-- an Advanced line: a '!' command as a command, anything else (with or without "/p ") as an order
function O.sendLine(text)
    text = tostring(text or ''):gsub('^%s+', ''):gsub('%s+$', '');
    if text:find('^!') then sent(plan.say('/say ' .. text)); return; end
    sent(plan.order((text:gsub('^/p%s+', ''):gsub('^/party%s+', '')), nil));
end

-- the pinned tactics in the bar's order (the character's order first, then the rest as the plan lists them)
function O.tacticOrder()
    local st = O.store();
    local out, seen = {}, {};
    for _, name in ipairs(st and st.tactics or {}) do
        local t = plan.data.tactics.byName[name];
        if t and not seen[name] then seen[name] = true; out[#out + 1] = t; end
    end
    for _, t in ipairs(plan.data.tactics.list) do if not seen[t.name] then seen[t.name] = true; out[#out + 1] = t; end end
    return out;
end

local function moveIn(list, i, d)
    local j = i + d;
    if list[i] == nil or list[j] == nil then return false; end
    list[i], list[j] = list[j], list[i];
    return true;
end

local function changed()
    local st = O.store();
    if st then st.ver = (st.ver or 0) + 1; end
end

-- ================================================================ Plan > Orders bar (1.83c, F14)
O.form = { who = 'all', order = nil, value = nil, label = { '' }, line = { '' }, adv = false, editing = nil };

local function textBox(id, buf, w, max, tip)
    if not K.has('InputText') then return; end
    local imgui = K.imgui;
    local pushed = K.has('PushItemWidth') and K.has('PopItemWidth');
    if pushed then imgui.PushItemWidth(K.px(w)); end
    local ok, err = pcall(imgui.InputText, '##' .. id, buf, max);
    if pushed then imgui.PopItemWidth(); end
    if not ok then error(err, 0); end
    if tip then K.tooltip(tip); end
end

local function tickButton(label, id, on, tip)
    local clicked = K.button(string.format('%s: %s', label, on and 'on' or 'off'), id, 0, 0, on and 'on' or nil);
    if tip then K.tooltip(tip); end
    return clicked;
end

local function barOptions()
    local imgui = K.imgui;
    plan.style.section('The bar');
    local open = plan.barOpen();
    if K.button(open and 'Hide the bar' or 'Show the bar', 'k6show', 0, 0, open and 'on' or nil) then plan.setBarOpen(not open); end
    K.tooltip(open and 'Hides the orders bar.' or 'Shows the orders bar.');
    imgui.SameLine(0, 6);
    if tickButton('Show automatically', 'k2optauto', O.autoOn(), 'On opens the bar with your first member. With this off, click Orders to open it.') then
        K.setCfg('orders_bar_auto', O.autoOn() and 'false' or 'true');
    end
    imgui.SameLine(0, 6);
    if K.button('Reset its position', 'k6pos', 0, 0) then
        K.setCfg('orders_bar_x', ''); K.setCfg('orders_bar_y', ''); O.resetPos = true;
    end
    K.tooltip('Moves the bar back to its first place.');
    local shortcut = cfg('launcher_orders') ~= 'false';
    if tickButton('Show Orders shortcut', 'k6shortcut', shortcut, 'Show Orders next to the other launcher buttons. You can also right-click the launcher to change this.') then
        K.setCfg('launcher_orders', shortcut and 'false' or 'true');
    end
    local typed = plan.ordersInChat();
    if tickButton('Say my orders in party chat', 'k2optsilent', typed,
        'On: your commands are said in party chat (other players see them; slower). Off: they are sent directly and shown only in your chat log.') then
        K.setCfg(plan.ORDERS_IN_CHAT, typed and 'false' or 'true');
    end
    imgui.SameLine(0, 6);
    if plan.confirm('Restore the default bar', 'k6restore', 0, 'Sure? Restore') then
        O.defaultRow();
        local st = O.store();
        if st then st.tactics = {}; O.saveStore(); end
        changed();
    end
    K.tooltip('Back to Attack my target, Stop, Position here and Follow me. Your own buttons stay saved, off the bar. Click twice.');
end

-- an entry of the Orders list: arrows (pinned), its name, Pin / Unpin, and for an own button Edit and Remove
local function orderLine(e, i, shownRow, at, grid)
    local imgui = K.imgui;
    -- (a change goes into a copy: the list drawn this frame stays as it was, so no entry is drawn twice)
    local row = {};
    for j, key in ipairs(shownRow) do row[j] = key; end
    local pinned = at[e.key] ~= nil;
    local id = 'k6o' .. e.key;
    if pinned then
        if plan.style.arrow(id .. 'up', 'up', at[e.key] > 1) then moveIn(row, at[e.key], -1); setRow(row); changed(); end
        K.tooltip('Move left on the bar.');
        imgui.SameLine(0, 2);
        if plan.style.arrow(id .. 'dn', 'down', at[e.key] < #row) then moveIn(row, at[e.key], 1); setRow(row); changed(); end
        K.tooltip('Move right on the bar.');
        imgui.SameLine(0, 6);
    elseif K.has('Dummy') and not grid then
        imgui.Dummy({ K.px(44), 1 }); imgui.SameLine(0, 6);
    end
    plan.style.fixed(e.label, 200, e.tip or O.tipOf(e) or (e.picker and ('A dropdown of this area\'s marks on the bar. ' .. ((plan.rows and plan.rows.kindTip(e.picker)) or '')))
        or (e.custom and (O.customWhy(e.custom) or O.describe(e.custom))) or nil);
    imgui.SameLine(0, 6);
    local full = not pinned and #row >= O.ROW_MAX;
    if K.button(pinned and 'Unpin' or 'Pin', id .. 'pin', 56, 0, (pinned and 'on') or (full and 'busy') or nil) and not full then
        if pinned then table.remove(row, at[e.key]); else row[#row + 1] = e.key; end
        setRow(row); changed();
    end
    K.tooltip(pinned and 'Click to take it off the bar.' or (full and string.format('The bar holds %d buttons. Unpin one first.', O.ROW_MAX)) or 'Click to add it at the end of the bar.');
    if e.custom then
        imgui.SameLine(0, 4);
        if K.button('Edit', id .. 'edit', 44, 0) then
            local c = e.custom;
            local order, value = O.moved(c.order, c.value);   -- (1.85: an order of before opens as the one it is now)
            -- (1.87) "side off" has no entry any more: it opens as the command it sends
            local ends = not c.line and (O.customOrder(c) or {}).ends;
            if ends then c = { id = c.id, who = 'all', label = c.label, line = O.orderText(c) }; order, value = nil, nil; end
            O.form = { who = c.who or 'all', order = order, value = value, label = { c.label or '' }, line = { c.line or '' }, adv = c.line ~= nil, editing = c.id };
        end
        imgui.SameLine(0, 4);
        if plan.confirm('Remove', id .. 'rm', 60, 'Sure?', e.key) then
            local st = O.store();
            for j = #st.custom, 1, -1 do if st.custom[j].id == e.custom.id then table.remove(st.custom, j); end end
            if at[e.key] then table.remove(row, at[e.key]); setRow(row); end
            O.saveStore(); changed();
        end
        K.tooltip('Removes this button. Click twice.');
    end
end

-- the form of a button of your own: who + order + value (the rows editor's choices), a label; or Advanced: a line
local function customForm()
    local imgui, C = K.imgui, K.C;
    local R = plan.rows;
    local f = O.form;
    local st = O.store();
    plan.style.section(f.editing and 'Change your button' or 'Add a button');
    if st == nil then K.dimText('Log in to add buttons: they are saved for each character.'); return; end
    if tickButton('Any command', 'k6adv', f.adv, 'Type a /p command or a ! command. It is sent as typed.') then f.adv = not f.adv; end
    local ready, why = false, nil;
    if f.adv then
        K.dimText('Command');
        imgui.SameLine(0, 6);
        textBox('k6line', f.line, 300, O.LINE_MAX + 1, 'Type a /p command or a ! command. It is sent as typed.');
        local text = tostring(f.line[1] or ''):gsub('[|\r\n]', ' '):gsub('^%s+', ''):gsub('%s+$', '');
        ready = text ~= '';
        why = (not ready) and 'type a command' or nil;
    elseif R and #(plan.data.orders.list or {}) > 0 then
        -- the order (every order of the catalogue, with what it does)
        local items, labels, help = {}, {}, {};
        for _, e in ipairs(plan.data.orders.list) do items[#items + 1] = e.id; labels[e.id] = e.label; help[e.id] = R.kindTip(e); end
        f.order = f.order or items[1];
        local e = R.entry(f.order);
        K.dimText('For');
        imgui.SameLine(K.px(50), 0);
        local forms = e and e.who or 'all';
        if forms == 'none' then
            f.who = 'all';
            plan.style.fixed('Everyone', 150, 'This order is for everyone: it takes no who.');
        else
            local wItems, wLabels, listed = {}, {}, false;
            for _, w in ipairs(R.whoList(forms)) do wItems[#wItems + 1] = w[1]; wLabels[w[1]] = w[2]; if w[1] == f.who then listed = true; end end
            if not listed then f.who = 'all'; end
            local pw = plan.combo('k6who', f.who, wItems, 150, { labels = wLabels });
            if pw then f.who = pw; end
        end
        imgui.SameLine(0, 8);
        K.dimText('Order');
        imgui.SameLine(0, 6);
        local po = plan.combo('k6order', f.order, items, 170, { labels = labels, help = help });
        if po then f.order = po; f.value = R.R.firstValue(R.entry(po)); e = R.entry(po); end
        local values = R.valuesOf(e, f.who);
        if f.value ~= nil and R.R.personOnly(e, f.value) and f.who == 'all' then f.value = nil; end
        if #values > 0 then
            if f.value == nil then f.value = values[1]; end
            imgui.SameLine(0, 8);
            local vLabels, vHelp = {}, {};
            for _, v in ipairs(values) do vLabels[v] = R.valueLabel(e, v, R.R.jobOf(f.who)); vHelp[v] = R.valueTip(e, v, R.R.jobOf(f.who)); end
            local pv = plan.combo('k6value', f.value, values, 150, { labels = vLabels, help = vHelp });
            if pv then f.value = pv; end
        elseif e and e.values and e.values[1] == '<marks>' then
            imgui.SameLine(0, 8);
            K.colorText(C.warn or C.gold, O.NO_MARKS);
        else
            f.value = nil;
        end
        ready = e ~= nil and (#values > 0 or not (e.values and e.values[1] == '<marks>'));
        why = (not ready) and 'pick an order (Go to mark needs a mark in this area)' or nil;
    else
        K.dimText('Loading...');
        why = 'still loading';
    end
    K.dimText('Label');
    imgui.SameLine(K.px(50), 0);
    textBox('k6label', f.label, 150, O.LABEL_MAX + 1, 'The button\'s name on the bar (empty: the command itself).');
    imgui.SameLine(0, 8);
    local full = not f.editing and #st.custom >= O.CUSTOM_MAX;
    why = why or (full and string.format('%d buttons at most', O.CUSTOM_MAX)) or nil;
    -- (final review) one check at a time: Add waits while a check is on its way (also one whose answer is late)
    local checking = f.checking ~= nil or plan.sending('call', 'check');
    if K.button(f.editing and 'Save the button' or 'Add the button', 'k6add', 0, 0, (why or checking) and 'busy' or 'go') and not why and not checking then
        local label = tostring(f.label[1] or ''):gsub('[|\r\n,]', ' '):gsub('^%s+', ''):gsub('%s+$', ''):sub(1, O.LABEL_MAX);
        local c = { id = f.editing or st.next, who = f.adv and 'all' or f.who, order = (not f.adv) and f.order or nil,
                    value = (not f.adv) and f.value or nil, label = label ~= '' and label or nil,
                    line = f.adv and (tostring(f.line[1]):gsub('[|\r\n]', ' '):gsub('^%s+', ''):gsub('%s+$', ''):sub(1, O.LINE_MAX)) or nil };
        O.checkButton(c);
    end
    K.tooltip((why and ('Not now: ' .. why .. '.\n') or '') .. 'Adds the button at the end of the bar.');
    -- (1.83d) the check: under way, refused, or "not an order" (offered as an Advanced line)
    O.checkAnswer();
    if f.checking then
        imgui.SameLine(0, 6);
        K.dimText('Checking...');
    end
    if f.done and K.now() - f.done.at < 10 then K.colorText(K.C.good or K.C.gold, 'Added. ' .. f.done.text); end
    if f.refused then
        K.colorText(K.C.warn or K.C.gold, 'Not added: ' .. tostring(f.refused.why));
        if f.refused.asLine then
            imgui.SameLine(0, 6);
            if K.button('Add it anyway', 'k6asline', 0, 0) then
                local c = f.refused.c;
                c.line = c.line or f.refused.text;
                c.order, c.value, c.who, c.standing, c.kind = nil, nil, 'all', false, nil;
                O.saveCustom(c);
            end
            K.tooltip('Adds it as typed: a press that sends it once.');
        end
    end
    if f.editing then
        imgui.SameLine(0, 6);
        if K.button('Cancel', 'k6cancel', 0, 0) then O.form = { who = 'all', order = nil, value = nil, label = { '' }, line = { '' }, adv = false, editing = nil }; end
    end
end

-- ================================================================ (1.83d) the check of a button before it is saved
-- !squad plan check call <order as typed after /p> answers alok|call|1|<standing>|<kind> (the order would be taken: a standing
-- one is a toggle, else a press) or alno|call|-|-|<why>. A "!" command, "not an order", and the orders only you may call (a
-- tactic may not: release, the ready check, reset all) are offered as an Advanced line, a press with no check.
O.CHECK_WAIT = 10;
O.KEEP_AS_LINE = { '^not an order$', 'call it yourself', 'is yours to call' };

function O.saveCustom(c)
    local st = O.store();
    if st == nil then return; end
    local f = O.form;
    if f.editing then
        for j, old in ipairs(st.custom) do if old.id == f.editing then c.id = f.editing; st.custom[j] = c; end end
    else
        c.id = st.next;
        st.custom[#st.custom + 1] = c;
        st.next = st.next + 1;
        local row = O.rowKeys();
        if #row < O.ROW_MAX then row[#row + 1] = 'u:' .. c.id; setRow(row); end
    end
    O.saveStore(); changed();
    O.form = { who = 'all', order = nil, value = nil, label = { '' }, line = { '' }, adv = false, editing = nil, done = { text = O.describe(c), at = K.now() } };
end

-- the order a button gives, as typed after /p ('' for a "!" command line)
function O.orderText(c)
    if c.line then
        local t = c.line:gsub('^/p%s+', ''):gsub('^/party%s+', '');
        return t;
    end
    local o = O.customOrder(c);
    if o == nil then return nil; end
    return string.format('%s%s', o.who and (o.who:gsub('_', ' ') .. ' ') or '', o.call);
end

function O.checkButton(c)
    local f = O.form;
    f.refused = nil;
    local text = O.orderText(c);
    -- (an Advanced "!" command is no order: kept as a line at once)
    if c.line and c.line:find('^!') then c.standing = false; O.saveCustom(c); return; end
    if text == nil or text == '' then f.refused = { why = 'pick an order', c = c }; return; end
    local line = '/say !squad plan check call ' .. K.ally.oneWord(text);
    local ck = { c = c, text = text, at = K.now() };
    if not plan.edit('call', 'check', 'call:check', line, { check = true }, { leave = function() ck.sent = K.now(); end }) then
        f.refused = { why = 'the command is too long', c = c }; return;
    end
    f.checking = ck;
end

function O.checkAnswer()
    local f = O.form;
    local ck = f.checking;
    if ck == nil then return; end
    local a = plan.data.callCheck;
    -- (final review) one check at a time (Add waits while one is on its way): the answer that came after this check left is its
    if a ~= nil and ck.sent ~= nil and a.at >= ck.sent then
        f.checking = nil;
        if a.ok then
            ck.c.standing, ck.c.kind = a.standing, a.kind;
            O.saveCustom(ck.c);
        else
            local asLine = false;
            for _, p in ipairs(O.KEEP_AS_LINE) do if tostring(a.why):find(p) then asLine = true; end end
            -- (final review) a line typed in Advanced is sent as typed, no promise it is valid: every refusal offers to keep it,
            -- with the reason as a warning; not "sleep adds" (no order any more). A button of the who / order / value editor: refused
            if ck.c.line and not tostring(a.why):find('Sleep adds is no switch', 1, true) then asLine = true; end
            f.refused = { why = a.why, c = ck.c, text = ck.text, asLine = asLine, warn = ck.c.line ~= nil };
        end
    elseif K.now() - ck.at > O.CHECK_WAIT then
        f.checking = nil;
        f.refused = { why = 'no answer from the game', c = ck.c, text = ck.text, asLine = true };
    end
end

local function tacticsList()
    local imgui = K.imgui;
    plan.style.section('Tactics');
    local list = O.tacticOrder();
    if #list == 0 then K.dimText('No tactics in this plan: make one on Plan > Tactics.'); return; end
    local names = {};
    for _, t in ipairs(list) do names[#names + 1] = t.name; end
    for i, t in ipairs(list) do
        local pinned = plan.value('tacticpin', t.name, 'pinned', t.pinned) == true;
        local id = 'k6t' .. t.name;
        if plan.style.arrow(id .. 'up', 'up', i > 1) then
            moveIn(names, i, -1);
            local st = O.store(); if st then st.tactics = names; O.saveStore(); end
        end
        K.tooltip('Move left on the bar.');
        imgui.SameLine(0, 2);
        if plan.style.arrow(id .. 'dn', 'down', i < #list) then
            moveIn(names, i, 1);
            local st = O.store(); if st then st.tactics = names; O.saveStore(); end
        end
        K.tooltip('Move right on the bar.');
        imgui.SameLine(0, 6);
        plan.style.fixed(t.name, 200, t.about ~= '' and t.about or nil);
        imgui.SameLine(0, 6);
        -- (the same pin as on the tactic's own row: kept in the plan)
        if K.button(pinned and 'Unpin' or 'Pin', id .. 'pin', 56, 0, pinned and 'on' or nil) then
            plan.edit('tacticpin', t.name, string.format('tacticpin:%s', t.name), string.format('/say !squad plan tactic %s %s', t.name, pinned and 'unpin' or 'pin'),
                { pinned = not pinned });
        end
        K.tooltip(pinned and 'Click to take it off the bar.' or 'Click to add it to the bar.');
        local no = plan.refusal('tacticpin', t.name);
        if no then imgui.SameLine(0, 6); K.colorText(K.C.warn or K.C.gold, tostring(no.why)); end
    end
end

local function barPart()
    K.wrapped('Pin what you want on the bar. The arrows change the order.', K.C.dim);
    barOptions();
    -- Orders: pinned first (the bar's order), then the others
    plan.style.section('Orders');
    local row = O.rowKeys();
    local at = {};
    for i, key in ipairs(row) do at[key] = i; end
    local byKey = {};
    for _, e in ipairs(O.entries()) do byKey[e.key] = e; end
    local i = 0;
    for _, key in ipairs(row) do
        local e = byKey[key];
        if e then i = i + 1; orderLine(e, i, row, at); end
    end
    if i == 0 then K.dimText('Nothing pinned.'); end
    -- (1.83g, review) the orders not on the bar in a header, closed by default (about 30 of them); in two or three columns when
    -- the width allows (a name and Pin: O.GRID_W); your own buttons (with Edit and Remove) each on a line of their own
    local more = {};
    for _, e in ipairs(O.entries()) do if at[e.key] == nil then more[#more + 1] = e; end end
    local title = string.format('Not on the bar (%d)##k6more', #more);
    local open;
    if K.has('CollapsingHeader') then
        local ok, r = pcall(K.imgui.CollapsingHeader, title);
        open = ok and r == true;
    else
        K.colorText(K.C.dim, 'Not on the bar:');
        open = true;
    end
    if open then
        for _, e in ipairs(more) do if e.custom then i = i + 1; orderLine(e, i, row, at); end end
        local x0 = K.X.cursorX() or 0;
        local avail = K.U.avail(K.imgui) or K.px(O.GRID_W);
        local cols = math.max(1, math.min(3, math.floor(avail / K.px(O.GRID_W))));
        local col = 0;
        for _, e in ipairs(more) do
            if not e.custom then
                if col > 0 then K.imgui.SameLine(x0 + col * K.px(O.GRID_W), 0); end
                i = i + 1;
                orderLine(e, i, row, at, true);
                col = (col + 1) % cols;
            end
        end
    end
    customForm();
    tacticsList();
    -- the Camp row (the plan's tick, as on Plan > Camp)
    plan.style.section('Camp');
    local shown = plan.campRowShown();
    if tickButton('Show the camp row on the bar', 'k6camprow', shown, 'The camp\'s buttons on the bar: Camp here, Camp on / off, Pulls on / off, Pull target and Puller.') then
        plan.edit('plan', 'camprow', 'plan:camprow', string.format('/say !squad plan camprow %s', shown and 'off' or 'on'), { on = not shown });
    end
    plan.style.section('For');
    plan.style.hint('Shows with a second party: All, PT1, PT2, PT3 choose who your commands go to.');
end

function O.init(p)
    plan, K = p, p.K;
    local c = K.S and K.S.cfg;
    if c then
        for key, value in pairs({ launcher_orders = 'true', orders_bar_auto = 'false', orders_row = '', orders_bar_x = '', orders_bar_y = '' }) do
            if c[key] == nil then c[key] = value; end
            if K.S.cfgCapKeys and K.S.cfgCapKeys[key] == nil then K.S.cfgCapKeys[key] = 'plans1'; end
        end
    end
    p.orders = O;
    p.setOrdersFor = O.setFor;
    p.registerBar(bar);
    p.OPTIONS_W = 150;   -- (what options() takes, at the usual size: X.optionsRow)
    p.registerOptions(options);
    p.registerPart('Orders bar', barPart);
end

return O;
