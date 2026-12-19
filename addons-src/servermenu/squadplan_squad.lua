--[[
squadplan_squad.lua (servermenu 1.82f; 1.83a one table): the Squad tab of the new Squads menu (plans1 only; see squadplan.lua
for the registration API). What the player owns of a squadmate: one full-width table of every squadmate (1.83a, the owner: "the
view on the plan page makes more sense": no cards, no pages), a row each with its name, its jobs (main / sub, a dropdown with the
Main job and Sub job pickers), Out / Calling... / Away and Call / Dismiss with the timers, Gear, Bag, Food, Profile, and for a
recruited one Merits and Release. A press on a name and a drag moves the squadmate in your order (as the release's cards; Arrange
lists the order with buttons). How they fight is on the Plan tab. Every button sends the release's command (servermenu.lua's
Squad tab and mate card); nothing here is new on the server.
Design: DESIGN-plan-menu.md "Squad tab", "The owner's changes of 2026-12-16" and F2; PROTOCOL-plans1.md 5.7.
]]

local M = {};
local plan, K = nil, nil;

M.HELP = 'Your squadmates, one line each: what is theirs. How they fight is on the Plan tab.';
M.UNLOCK_HINT = 'Unlock an item for the whole squad (Ex too): carry one and say  !squad unlock <item>';
M.RELEASE_TIP = 'It becomes an independent bot player again and stays on your Friends tab. Click twice.';

-- after a job change from the card: what the release's card does on the client (servermenu.lua changeMate): the gear shown
-- was for the job before, and the squad panel is asked again
local function jobChanged(mate, kind, value)
    local X = K.X;
    if kind == 'job' then mate.main = value; end
    if kind == 'sub' then mate.sub = (value == 'none') and '-' or value; end
    if X.dropGear then X.dropGear(mate.slot); end
    if kind == 'job' and X.draft then X.draft:undo(mate.slot, 'e'); end   -- (unsaved gear was for the job before)
    K.ask(1.5);
end

-- the job button and its pop-up: the shared control (squadplan.lua plan.jobButton), as on Plan > Members and the friend
function M.jobButton(mate)
    local slot = mate.slot;
    plan.jobButton({ name = mate.name, kind = 'm', job = mate.main, lvl = mate.mainLevel, sub = mate.sub, slvl = mate.subLevel, slot = slot },
        { button = 'sqjobs' .. slot, popup = 'sqjobs' .. slot, main = 'sqjob' .. slot, sub = 'sqsub' .. slot },
        { width = M.JOB_W, picked = function(kind, value) jobChanged(mate, kind, value); end });
end

-- the recruit record of a card (cap3 recrow: rec / recslot lines), or nil
function M.recruitOf(slot)
    local X = K.X;
    if not (X.recrowOn and X.recrowOn()) then return nil, nil; end
    local r = X.recruits;
    local at = r.slots and r.slots[slot];
    if not at then return nil, nil; end
    for _, one in ipairs(r.list) do if one.id == at.id then return one, at; end end
    return nil, at;
end

-- Merits (where the release shows it) and Release (a recruited bot player only: rule 8, decision "Friends")
local function recruitButtons(mate, slot)
    local X = K.X;
    local rec, at = M.recruitOf(slot);
    if not rec then return; end
    local home = X.recHome and X.recHome(rec);
    -- (1.83a: in the table's last cell, Merits then Release on one line)
    local first = true;
    if X.recMeritsOn and X.recMeritsOn() and not home then
        first = false;
        local open = X.recMerits.open == rec.id;
        if K.button('Merits', 'sqmerits' .. slot, 60, 0, open and 'selected' or nil) then
            X.recMerits.open = (not open) and rec.id or nil;
            if not open then
                X.recMerits.sheets[rec.id] = nil;
                X.askRecMerits(rec);
            end
        end
        K.tooltip('Its own merit points and merits. It earns them as a player does, from level 75, and you spend them for it.');
    end
    if at.kind == 'r' then
        if not first then K.imgui.SameLine(0, 4); end
        if plan.confirm('Release', 'sqrelease' .. slot, 66, nil, rec.name) then
            plan.say(string.format('/say !recruit release %s', rec.name));
            K.ask(3);
        end
        K.tooltip(M.RELEASE_TIP);
    end
end

-- the table's columns (widths at the usual size; the menu opens 860 wide on this path)
-- (1.83p) each button column as wide as its button with the font in use; Bag only in a world with squad bags, Recruit only with a
-- recruit in the list, so the row stays short
M.COLUMNS = { { 'Squadmate', 118, min = 100 }, { 'Job', 124 }, { 'State', 116, min = 84 }, { '', 70, fit = { 'Dismiss' } }, { 'Gear', 44, fit = { 'Gear' } },
              { 'Bag', 40, fit = { 'Bag' }, when = function() return K.X.caps and K.X.caps.bags3; end }, { 'Food', 44, fit = { 'Food' } },
              { 'Profile', 56, fit = { 'Profile' } }, { 'Gambits', 56, fit = { 'Gambits' } },
              { 'Recruit', 60, fit = { 'Merits', 'Release' }, when = function() return M.anyRecruit; end } };
function M.columns(list)
    M.anyRecruit = false;
    local jobs = { 'WWW75 / WWW37' };
    for _, mate in ipairs(list) do
        local sub = (mate.sub and mate.sub ~= '-') and mate.sub or nil;
        jobs[#jobs + 1] = plan.jobText(mate.main, mate.mainLevel, sub, mate.subLevel);
        if M.recruitOf(mate.slot) then M.anyRecruit = true; end
    end
    local cols = {};
    for _, c in ipairs(M.COLUMNS) do if c.when == nil or c.when() then cols[#cols + 1] = c; end end
    cols[2] = { 'Job', math.max(100, plan.style.comboNeed(jobs) + 4) };
    M.JOB_W = cols[2][2] - 2;
    return cols;
end
M.JOB_W = 122;

-- Out / Calling... / Away (and the timers) in the State cell; Call / Dismiss in the next, as the release card has them
local function stateCell(mate, wait, calling)
    local C = K.C;
    if mate.out then
        K.colorText(C.good, 'Out');
        if wait > 0 then
            K.imgui.SameLine(0, 6);
            K.colorText(C.faint, string.format('recall in %d:%02d', math.floor(wait / 60), wait % 60));
        end
    elseif calling then
        K.colorText(C.warn, 'Calling...');
        K.tooltip('This squadmate was sent for and is not here yet. It changes to Out when it arrives.');
    else
        K.colorText(C.dim, 'Away');
        if wait > 0 then
            K.imgui.SameLine(0, 6);
            K.colorText(C.faint, string.format('ready in %d:%02d', math.floor(wait / 60), wait % 60));
            K.tooltip('Classic squad mates: it can be called again then, counted from its last call or its fall (no wait in towns). New squadmates have no such wait: they travel to you (the Call/death timer).');
        end
    end
end

local function callCell(mate, wait, calling)
    local X = K.X;
    local slot = mate.slot;
    if mate.out then
        if K.button('Dismiss', 'sqdismiss' .. slot, 66, 0) then
            K.enqueue('/say !squad dismiss ' .. slot); K.ask(1.5);
            if X.callAt then X.callAt[slot] = nil; end
        end
        K.tooltip('Sends only this squadmate home; the others stay.');
    elseif calling then
        K.button('Call', 'sqcall' .. slot, 66, 0, 'busy');
        K.tooltip('Already called: waiting for it to arrive.');
    elseif wait > 0 then
        K.button('Call', 'sqcall' .. slot, 66, 0, 'busy');
        K.tooltip('Classic squad mates: it can be called again then, counted from its last call or its fall (no wait in towns). New squadmates have no such wait: they travel to you (the Call/death timer).');
    elseif K.button('Call', 'sqcall' .. slot, 66, 0) then
        K.enqueue('/say !squad call ' .. slot); K.ask(3);
        X.markCalling(slot);
    end
end

-- one row: name, the job field, State, Call / Dismiss, Gear, Bag, Food, Profile, Merits / Release. -> the row's top on the screen
function M.row(T, mate)
    local S, X, C, imgui = K.S, K.X, K.C, K.imgui;
    local slot = mate.slot;
    T.row(); T.col();
    local top = X.imNumber('GetCursorScreenPos', 2);
    -- the name: a press and a drag moves it in your order (X.drag, as the release's cards)
    local name = X.clip and X.clip(mate.name, K.px(T.widths[1] - 6)) or mate.name;
    plan.rowSelect(name, 'sqname' .. slot, false);
    if X.canDrag() and X.drag == nil and X.imYes('IsItemClicked', 0) then
        X.drag = { slot = slot, name = mate.name, x = X.imNumber('GetMousePos', 1) or 0, y = X.imNumber('GetMousePos', 2) or 0, at = K.now(), need = 5 };
    end
    if plan.hovered() then
        K.tooltip(mate.name .. (X.canDrag() and '\nPress and drag: move it in your order (the order is also who Call all brings out first).' or ''));
    end
    T.col();
    M.jobButton(mate);
    local wait = S.readyAt and S.readyAt[slot] and (S.readyAt[slot] - os.time()) or 0;
    local calling = X.calling(mate, wait);
    T.col();
    stateCell(mate, wait, calling);
    T.col();
    callCell(mate, wait, calling);
    T.col();
    if K.button('Gear', 'sqgear' .. slot, 42, 0) then K.openSheet(slot, 'gear'); end
    K.tooltip('Its profile window on Gear: what it wears, change a piece, lockstyle.');
    if X.caps and X.caps.bags3 then
        T.col();
        if K.button('Bag', 'sqbag' .. slot, 38, 0) then
            local chat = K.chatManager();
            if chat then pcall(function() chat:QueueCommand(1, string.format('/trove bag %d', slot)); end); end
        end
        K.tooltip('Opens ' .. mate.name .. '\'s bag in the XITrove window (needs the XITrove addon).');
    end
    T.col();
    if X.caps and X.caps.food1 then
        if K.button('Food', 'sqfood' .. slot, 42, 0) then K.openSheet(slot, 'food'); end
        K.tooltip('Its profile window on Food: what it eats, what it ate last and how long it lasts.');
    else
        if K.button('Food', 'sqfood' .. slot, 42, 0) then K.enqueue('/say !squad food ' .. slot); end
        K.tooltip('Choose what it eats: the game opens a menu.');
    end
    T.col();
    if K.button('Profile', 'sqprofile' .. slot, 54, 0) then K.openSheet(slot, 'stats'); end
    K.tooltip('Its profile window: stats, skills, jobs and size.');
    -- (1.83p) the release card's Gambits button
    T.col();
    plan.gambitsButton('sqgambits' .. slot, mate.name, slot);
    if M.anyRecruit then
        T.col();
        recruitButtons(mate, slot);
    end
    return top;
end

-- the bar: Call all, Dismiss all, Refresh, "N squadmates", Ventures; Auto-equip, Idle emotes (the release's commands)
function M.bar()
    local S, X = K.S, K.X;
    if K.button('Call all', 'callall', 76, 0) then
        K.enqueue('/say !squad call all'); K.ask(3);
        local k, come = 0, X.comeWithAll();
        for _, m in ipairs(X.orderedMates()) do
            local w = S.readyAt and S.readyAt[m.slot] and (S.readyAt[m.slot] - os.time()) or 0;
            if come[m.slot] and w <= 0 then X.markCalling(m.slot, k * 1.5); k = k + 1; end
        end
    end
    K.tooltip('Brings your squadmates out, one after another: the first ones in your order (Arrange), as many as your party has room for.');
    X.fit(92);
    if K.button('Dismiss all', 'dismiss', 92, 0) then K.enqueue('/say !squad dismiss'); K.ask(1.5); X.callAt = nil; end
    X.fit(68);
    if K.button('Refresh', 'refresh', 68, 0) then K.ask(); X.dropGear(); end
    K.tooltip('Reload your squad.');
    X.fit(100, 10);
    K.dimText(#S.mates == 1 and '1 squadmate' or string.format('%d squadmates', #S.mates));
    -- (first open) the rows held are shown while a newer answer is on its way
    if #S.mates > 0 and S.panelAskedAt ~= nil and K.now() >= S.panelAskedAt then
        K.imgui.SameLine(0, 6);
        K.colorText(K.C.faint, 'Updating...');
        K.tooltip('Updating...');
    end
    if X.ventureThere() then
        X.fit(76, 10);
        local waiting = X.vtWant ~= nil;
        local shown = not waiting and X.ventureShown();
        if K.button('Ventures', 'ventures', 76, 0, waiting and 'busy' or (shown and 'selected' or nil)) then X.ventureClick(); end
        K.tooltip(shown and 'Shut the Ventures window. Squadmates that are away stay on their venture.'
            or 'Send squadmates off to level at an exp camp while you play. Opens the Ventures window.');
    end
    if S.autoEquip ~= nil then
        X.fit(124, 12);
        local on = S.autoEquip == true;
        if K.button(on and 'Auto-equip: on' or 'Auto-equip: off', 'autoequip', 124, 0, on and 'on' or nil) then
            K.enqueue('/say !squad autoequip ' .. (on and 'off' or 'on'));
            S.autoEquip = not on;
            K.ask(1.5);
        end
        K.tooltip(on and 'They wear the best gear the squad has and pick again each time they are called. Click: off (they keep what they wear).'
            or 'Off: they keep what they wear. Click: they put on the best gear the squad has for their job and level.');
    end
    X.fit(124);
    -- (1.83a) a dropdown field (the framework's combo); its list is the pop-out of the four two-way choices
    plan.style.dropdown('sqoptions', 'Squad options', 124, M.options,
        { title = 'Squad options', popW = 380, tip = 'New or Classic squadmates, idle emotes, towns, mounts and squad chatter.' });
end

-- one row of the options pop-out: a label and two choices; lit = the choice the server said (nil: not told, none lit)
local function choiceRow(label, id, a, b, lit, tip)
    local imgui = K.imgui;
    K.dimText(label); imgui.SameLine(K.px(110), 0);
    for i, c in ipairs({ a, b }) do
        if i > 1 then imgui.SameLine(0, 4); end
        if K.button(c[1], id .. i, 0, 0, (lit ~= nil and lit == c[3]) and 'on' or nil) then
            K.enqueue('/say ' .. c[2]);
            if c[4] then c[4](); end
        end
        K.tooltip(tip .. '\nIn a macro:  /say ' .. c[2]);
    end
end

-- the settings that are not for the bar (squad.lua: !squad idle, town, mount, chat); their states come with the panel answer
function M.options()
    local S, X = K.S, K.X;
    -- (1.83m) New or Classic (!recruit body): the release's Bodies row is not drawn with plans, so the way back is here. The
    -- server refuses while a squadmate is out and says why. With bodies1 the launcher decides for everyone: one line says where
    if X.caps and X.caps.bodymode and X.body then
        if X.caps.bodies1 then
            K.wrapped(X.bodySetLine(), K.C.dim);
        else
            local function again() K.ask(3); end
            choiceRow('Squadmates', 'sqbody', { 'New', '!recruit body new', 'new', again },
                { 'Classic', '!recruit body classic', 'classic', again }, X.body.mode,
                'New: each squadmate is a character of its own. Classic: each comes as a Trust and cannot join an alliance, and there is no Plan or Friends tab.\nDismiss your squad first.');
        end
    end
    if S.idle ~= nil then
        choiceRow('Idle emotes', 'sqidle', { 'On', '!squad idle on', true, function() S.idle = true; K.ask(1.5); end },
            { 'Off', '!squad idle off', false, function() S.idle = false; K.ask(1.5); end }, S.idle == true,
            'When idle out of a fight, they do an emote now and then and sit down. Looks only.');
    end
    -- (server glue) town / mount / chat states from the panel answer (plan.data.options); nil: an older server, none lit
    local o = plan.data.options or {};
    local function set(key, v) return function() o[key] = v; plan.data.options = o; end end
    choiceRow('In towns', 'sqtown', { 'Come in', '!squad town off', 0, set('town', 0) }, { 'Wait outside', '!squad town on', 1, set('town', 1) }, o.town,
        'Come in: your squad comes into towns with you. Wait outside: they wait outside a town and rejoin you when you leave.'
        .. (o.town == 2 and '\nNot chosen yet: New squadmates come in.' or ''));
    choiceRow('Mounts', 'sqmount', { 'Ride along', '!squad mount ride', 0, set('mount', 0) }, { 'Wait', '!squad mount wait', 1, set('mount', 1) }, o.mount,
        'Ride along: they ride chocobos with you at your pace. Wait: they wait while you ride and come back when you get off.');
    choiceRow('Squad chatter', 'sqchat', { 'On', '!squad chat on', 1, set('chat', 1) }, { 'Off', '!squad chat off', 0, set('chat', 0) }, o.chat,
        'On: they talk and answer you in party chat. Off: they still fight, they just do not talk.');
    K.dimText('Each choice is confirmed in chat.');
end

-- the second line: the sentence and Arrange (the order is also who Call all brings first). (1.83a) No pages: every squadmate is
-- in the table
function M.listHead()
    local S, X = K.S, K.X;
    K.dimText(M.HELP);
    if #S.mates < 2 then S.arrange = false; return; end
    if S.adv then
        X.fit(72, 12);
        if K.button(S.arrange and 'Done' or 'Arrange', 'smarrange', 72, 0, S.arrange and 'selected' or nil) then S.arrange = not S.arrange; end
        K.tooltip(S.arrange and 'Back to the list'
            or 'Move your squadmates in your order. The order of the list is also who Call all brings out first.\nOr press on a name and drag it to its new place.');
        if S.arrange then
            X.fit(80);
            if K.button('Slot order', 'smarrreset', 80, 0) then X.sendOrder(nil); end
            K.tooltip('Back to the order of their slots');
        end
    else
        S.arrange = false;
    end
end

-- the open Merits page of a recruit (under the table: it is as wide as the window)
local function meritsPages(list)
    local X = K.X;
    if not X.recruitCardPage then return; end
    for _, mate in ipairs(list) do X.recruitCardPage(mate.slot); end
end

function M.draw()
    local S, X, imgui = K.S, K.X, K.imgui;
    M.bar();
    M.listHead();
    K.gap(2);
    if #S.mates == 0 then
        K.gap(20);
        K.dimText(K.now() < (S.waitUntil or 0) and '   Loading...' or '   No squadmates yet (or no answer yet). Press Refresh.');
        K.dimText('   Make one in chat:  !squad new Bob WAR');
    elseif S.arrange and #S.mates > 1 then
        X.arrangeList();
    else
        local list = X.orderedMates();
        local meritsOpen = X.recMerits ~= nil and X.recMerits.open ~= nil;
        -- (the table as high as its rows, the rest of the window when that is less; with a Merits page open, at most half of it)
        local rowH = (K.has('GetFrameHeight') and X.imNumber('GetFrameHeight', 1) or K.px(20)) + X.sv(4);
        local _, left = K.U.avail(imgui);
        local want = rowH * (#list + 1) + X.sv(8);
        local h = left and left > 0 and math.min(want, (meritsOpen and left / 2 or left) - K.px(24)) or want;
        local rows = {};
        plan.table('sqmates', M.columns(list), { height = math.max(rowH * 3, h), freeze = 1 }, function(T)
            for _, mate in ipairs(list) do
                local top = M.row(T, mate);
                if top then rows[#rows + 1] = { mate.slot, top, top + rowH }; end
            end
        end);
        if #rows > 0 and X.drag then X.dragCards(rows, 1); end
        meritsPages(list);
    end
    K.wrapped(M.UNLOCK_HINT, K.C.dim);
end

function M.init(p)
    plan, K = p, p.K;
    p.registerTab('Squad', M.draw);
end

return M;
