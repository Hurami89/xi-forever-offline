--[[
squadplan_parts.lua (servermenu 1.82e): Plan > Tactics, Plan > Marks and Plan > Camp. Drawn only with the server's plans1
word (squadplan.lua draws the Plan tab only then); without it nothing here draws or sends. Contract: PROTOCOL-plans1.md 4.3
(alt, alts, altu, alto, altw), 4.5 (alk, alkd, the camp lines), 5.4, 5.5; design DESIGN-plan-menu.md with the owner's
changes of 2026-12-16 (the chat words on Tactics, "On the orders bar", "Show the camp row on the orders bar").

Tactics: the list with ON / off on the left; the selected tactic on the right: its name, what it is for (sent after a pause
in typing, or on Enter), Turn on / off, the tick "On the orders bar", Delete; the orders it gives when it is turned on (the
rows editor of squadplan_rows.lua, with the happens-once orders); the chat words; the rules in play while it is on.
Marks: the marks of this area, where each is, who holds it (with Stop holding) or whose mark it is; Rename, Delete; a named
mark where you stand or at your target; the camp as "camp". (1.83b, F7) Position here is on the orders bar only.
Camp: (1.83b, F8) the camp words as buttons (Set camp here, Move camp here, Camp on / off, Start / Pause pulling, the puller,
Pull my target: the orders bar's Camp row's commands), the tick for the orders bar's camp row (kept in the plan), then the
pulling settings, drawn by the release's own controls (servermenu X.campSettings, X.restAtCamp, X.pullLevels).
(1.83b, F6) a tactic switched, a mark deleted, renamed or made, a camp word: shown in the frame of the click, put back with
the reason when the server says no.

Whether the orders bar's Camp row is wanted: plan.campRowShown() (squadplan.lua), read by this part and the bar.
]]

local M = { ABOUT_PAUSE = 1.5, LEFT_W = 170, NAME_MAX = 16 };

local plan, K = nil, nil;

local function lower(v) return tostring(v or ''):lower(); end

-- a text box at a width; -> the frame's buffer changed, Enter or leaving the box ended an edit
local function field(id, buf, w, max, tip)
    if not K.has('InputText') then return false, false; end
    local imgui = K.imgui;
    local pushed = K.has('PushItemWidth') and K.has('PopItemWidth');
    if pushed then imgui.PushItemWidth(K.px(w)); end
    local ok, changed = pcall(imgui.InputText, '##' .. id, buf, max or 17);
    local done = ok and K.has('IsItemDeactivatedAfterEdit') and K.X.imYes('IsItemDeactivatedAfterEdit');
    if pushed then imgui.PopItemWidth(); end
    if not ok then error(changed, 0); end
    if tip then K.tooltip(tip); end
    return changed == true, done == true;
end

-- a name as the server takes it: lower case letters and digits, at most 16
local function nameWord(text) return (tostring(text or ''):lower():gsub('[^a-z0-9]', ''):sub(1, M.NAME_MAX)); end

-- a tick: the ImGui check box, else a button that shows its state
local function tick(label, id, on)
    if K.has('Checkbox') then
        local box = { on == true };
        return K.imgui.Checkbox(label .. '##' .. id, box) and box[1] ~= on;
    end
    return K.button((on and '[x] ' or '[ ] ') .. label, id, 0, 0, on and 'selected' or nil);
end

-- (1.83a) plain: no border and no ground of its own (the detail beside a list, as the mockup's .detail)
local function child(id, w, body, plain)
    local imgui = K.imgui;
    local began = K.has('BeginChild') and K.has('EndChild');
    local open = true;
    if began then
        local flags = plain and 0 or (K.G('ImGuiChildFlags_Borders') or K.G('ImGuiChildFlags_Border') or true);
        local token = plain and K.U.push(imgui, { { 'ImGuiCol_ChildBg', { 0, 0, 0, 0 } } }) or nil;
        local okB, r = pcall(imgui.BeginChild, '##' .. id, { w, 0 }, flags);
        if token then K.U.pop(imgui, token); end
        if not okB then error(r, 0); end
        open = r;
    end
    plan.within(function() if open then body(); end end, function() if began then imgui.EndChild(); end end);
end

-- ---------------------------------------------------------------- Tactics
local sel, newOpen, newBuf, about, made = nil, false, { '' }, { name = nil }, nil;
M.MAKING = 15;   -- s a tactic just made stays selected while its answer comes

-- is it on (for anyone)? alts state, else the older mask; (1.83b, F6) a switch on its way shows at once (plan.tacticOn)
local function isOn(t) return plan.tacticOn(t); end

local function orders(t)
    local rows = {};
    for n, r in pairs(t.on or {}) do
        -- (1.83b) alto's standing field says it (0: happens once); an older server: altw
        local once = (t.once or {})[n] == 1;
        if r.standing ~= nil then once = not r.standing; end
        local row = { n = n, who = r.who, kind = r.kind, id = r.id, value = r.value, call = r.call, once = once, standing = r.standing };
        rows[#rows + 1] = row;
    end
    table.sort(rows, function(a, b) return a.n < b.n; end);
    return rows;
end

-- does it order a two-hour? (Turn on then asks twice)
local function twoHour(t)
    for _, r in ipairs(orders(t)) do
        -- (the real server sends a happens-once row with id '-': its call says it, "2hr" or "<who> 2hr", not "hold 2hr")
        local call = tostring(r.call or '');
        if r.id == 'twohour' or (r.id == nil and call:find('2hr$') ~= nil and call:find('hold 2hr$') == nil) then return true; end
    end
    return false;
end

local function tacticEdit(t, what, line, fields)
    return plan.edit('tactic', t.name, string.format('tactic:%s:%s', t.name, what), line, fields or {});
end

local function tacticsLeft()
    local imgui, C = K.imgui, K.C;
    local list = plan.data.tactics.list or {};
    if #list == 0 then K.dimText('No tactics yet.'); end
    -- (1.83a) a list as the mockup's: each tactic a line with its state at the end, the one shown tinted with a gold line
    -- (squadstyle.lua Y.listItem; until 1.82j a column of buttons, which the owner found unlike the other tabs)
    for _, t in ipairs(list) do
        local on = isOn(t);
        if plan.style.listItem(t.name, 'k4tac' .. t.name, sel == t.name, on and 'ON' or 'off', on and (C.good or C.gold) or C.dim) then sel = t.name; end
        K.tooltip(t.about ~= '' and t.about or 'Click: show it on the right.');
    end
    K.gap(K.X.sv(3));
    if K.button('+ New tactic', 'k4tacnew', 120, 0, newOpen and 'selected' or nil) then newOpen = not newOpen; end
    K.tooltip('Asks its name, then makes it: it gives no orders and is off until you turn it on.');
    if newOpen then
        field('k4tacnewname', newBuf, 110, M.NAME_MAX + 1, 'Its name: one word of letters and digits, at most 16 (the word its Gambits rules are labelled with).');
        local name = nameWord(newBuf[1]);
        local why = (name == '' and 'type its name') or (plan.data.tactics.byName[name] and 'the plan has a tactic of that name') or nil;
        if K.button('Make it', 'k4tacnewgo', 70, 0, why and 'busy' or 'go') and not why then
            plan.edit('tactic', name, string.format('tactic:%s:new', name), string.format('/say !squad plan tactic %s', name), {});
            sel, newOpen, newBuf[1] = name, false, '';
            made = { name = name, at = K.now() };
        end
        K.tooltip((why and ('Not now: ' .. why .. '.\n') or '') .. 'Sends:  !squad plan tactic ' .. (name ~= '' and name or '<name>'));
    end
end

-- what it is for: shown as the server has it; what the player types goes after a pause in typing, on Enter, on leaving the
-- box, and (1.82g) when the player picks another tactic or leaves the Tactics part or the Plan tab: nothing typed is lost
-- (1.82h) how many characters fit for this tactic: the server keeps 80, and the whole line ("/say !squad plan tactic <name>
-- about <text>") is at most 120 bytes
function M.aboutRoom(name)
    return math.max(0, math.min(K.ally.TAC_ABOUT, plan.SEND_MAX - #string.format('/say !squad plan tactic %s about ', tostring(name))));
end

-- the text as the server takes it: letters, digits, blanks and . , : - (what else was typed is named in a note, never dropped
-- silently); -> text, and a note when something was left out
local function aboutText(buf, room)
    local typed = tostring(buf or '');
    local kept = typed:gsub('[^%w %.,:%-]', ''):gsub('%s+', ' '):gsub('^ ', ''):gsub(' $', '');
    local note = nil;
    if #kept < #(typed:gsub('%s+', ' '):gsub('^ ', ''):gsub(' $', '')) then note = 'Only letters, digits, blanks and . , : - are saved.'; end
    if #kept > room then kept = kept:sub(1, room); note = string.format('Cut to %d characters (what fits for this name).', room); end
    return kept, note;
end

-- the typed text still waiting for its pause: sent now (its tactic may no longer be drawn)
function M.flushAbout()
    if about.name == nil or about.typedAt == nil then return; end
    about.typedAt = nil;
    local t = plan.data.tactics.byName[about.name];
    if t == nil then return; end
    local text, note = aboutText(about.buf[1], M.aboutRoom(t.name));
    about.note = note;
    if text ~= plan.value('tactic', t.name, 'about', t.about or '') then
        local line = string.format('/say !squad plan tactic %s about', t.name);
        if text ~= '' then line = string.format('%s %s', line, K.ally.oneWord(text)); end
        local ok, why = tacticEdit(t, 'about', line, { about = text });
        if not ok then about.note = string.format('Not sent, still in the box: %s.', tostring(why)); about.kept = about.buf[1];
        else about.kept = nil; end
    end
end

local function aboutLine(t)
    if about.name ~= t.name then M.flushAbout(); end
    local shown = plan.value('tactic', t.name, 'about', t.about or '');
    if about.name ~= t.name then about = { name = t.name, buf = { about.kept or shown }, seen = shown, typedAt = nil }; end
    local room = M.aboutRoom(t.name);
    local _, done = field('k4tacabout', about.buf, 330, room + 1, string.format('What it is for, in one line (%d characters for this name). '
        .. 'Saved a moment after you stop typing, on Enter, or when you leave the box.', room));
    local now = K.now();
    if about.buf[1] ~= about.seen then about.seen, about.typedAt = about.buf[1], now; end
    K.imgui.SameLine(0, 4);
    K.dimText(string.format('%d left', math.max(0, room - #tostring(about.buf[1] or ''))));
    if done or (about.typedAt ~= nil and now - about.typedAt >= M.ABOUT_PAUSE) then
        about.typedAt = about.typedAt or now;
        M.flushAbout();
    elseif about.typedAt == nil and about.buf[1] ~= shown and not plan.sending('tactic', t.name, 'about') and about.kept == nil then
        about.buf[1], about.seen = shown, shown;   -- (changed elsewhere: the server's text)
    end
    if about.note then K.colorText(K.C.warn or K.C.gold, about.note); end
end

M.TACTIC_TIP = 'Turning it off goes back to the Defaults.';
M.HAND_TIP = 'A command you give while it is on stays until you cancel it under In force on the orders bar. /p reset all turns every tactic off.';

local function tacticsRight(t)
    local imgui, X, C = K.imgui, K.X, K.C;
    if t == nil and made and made.name == sel then
        K.dimText(string.format('Making %s... (if the name is refused, the reason is in the chat log)', tostring(sel)));
        return;
    elseif t == nil then
        K.wrapped('Pick a tactic on the left, or make a new one. A tactic is a phase of a fight you turn on with one press: it gives '
            .. 'its orders, and the Gambits rules labelled with it are in play until you turn it off.', C.dim);
        return;
    end
    -- name, what it is for, Turn on / off, On the orders bar, Delete
    K.colorText(C.gold, t.name);
    imgui.SameLine(0, 8);
    aboutLine(t);
    local on = isOn(t);
    local onLine = string.format('/p tactic %s%s', t.name, on and ' off' or '');
    local clicked;
    if on or not twoHour(t) then
        clicked = K.button(on and 'On: turn off' or 'Turn on', 'k4tacturn' .. t.name, 100, 0, on and 'on' or 'go');
    else
        clicked = plan.confirm('Turn on', 'k4tacturn' .. t.name, 100, 'Sure? 2hr', t.name);
    end
    -- (1.83b, F6) the switch shows in the frame of the click; the server's alts says it at once, a refusal puts it back
    if clicked then
        -- (final review) the switch waits behind this tactic's rows still to go
        plan.rows.after('tactic:' .. t.name, function()
            local ok, why = plan.toggleTactic(t);
            if not ok then M.notice = { text = 'Not sent: ' .. tostring(why), at = K.now() }; end
        end);
    end
    K.tooltip((on and 'Turns it off for everyone: what it changed goes back to the Defaults.' or 'Turns it on for everyone: it gives its orders.')
        .. (not on and twoHour(t) and ' It orders a two-hour: click twice.' or '') .. '\nSends:  ' .. onLine);
    imgui.SameLine(0, 6);
    local pinned = plan.value('tacticpin', t.name, 'pinned', t.pinned) == true;
    if tick('On the orders bar', 'k4tacpin', pinned) then
        -- (1.83d, review) a pin is an edit of its own (tacticpin): its answer or refusal reaches only it
        plan.edit('tacticpin', t.name, string.format('tacticpin:%s', t.name), string.format('/say !squad plan tactic %s %s', t.name, pinned and 'unpin' or 'pin'),
            { pinned = not pinned });
    end
    K.tooltip('Shows this tactic as a button on the orders bar. The bar has a Tactics row only while a tactic is pinned.\nSends:  !squad plan tactic '
        .. t.name .. (pinned and ' unpin' or ' pin'));
    imgui.SameLine(0, 6);
    if plan.confirm('Delete', 'k4tacdel' .. t.name, 64, nil, t.name) then
        -- (final review) its rows still to go are dropped, nothing of them is sent: the tactic goes
        plan.rows.drop('tactic:' .. t.name);
        tacticEdit(t, 'delete', string.format('/say !squad plan tactic %s delete', t.name));
        sel = nil;
    end
    K.tooltip('Deletes the tactic from the plan (Gambits rules labelled with it keep the label). Click twice.\nSends:  !squad plan tactic ' .. t.name .. ' delete');
    local refused = plan.refusal('tactic', t.name) or plan.refusal('tacticstate', t.name);
    if refused then K.colorText(C.warn or C.gold, tostring(refused.why)); end
    if M.notice and K.now() - M.notice.at < plan.REFUSED_SHOWN then K.colorText(C.warn or C.gold, M.notice.text); end
    -- the orders it gives
    X.group();
    K.colorText(C.gold, 'When it is turned on, it gives these orders:');
    K.tooltip('They win over the Defaults while the tactic is on. When two tactics that are on say different things to the same member, the one turned on later wins.');
    plan.rows.editor({ id = 'k4tac' .. t.name, what = 'tactic', key = 'tactic:' .. t.name,
        prefix = string.format('/say !squad plan tactic %s ', t.name), once = true, max = K.ally.TAC_CALLS, rows = orders(t),
        source = function() local now = plan.data.tactics.byName[t.name]; return now and orders(now) or {}; end,
        alive = function() return plan.data.tactics.byName[t.name] ~= nil; end,
        empty = 'It gives no orders yet.',
        whoOf = function(cid) return string.format('%s:%s', t.name, cid); end,
        whoOp = function(op) return string.format('%s:%s', t.name, op); end });
    -- the chat words
    X.group();
    K.wrapped(M.TACTIC_TIP .. string.format(' Macro: /p tactic %s to turn it on, /p tactic %s off to turn it off.', t.name, t.name), C.dim);
    K.wrapped(M.HAND_TIP, C.dim);
    -- the rules in play while it is on
    X.group();
    K.dimText('Rules in play only while it is on:');
    imgui.SameLine(0, 6);
    local u = t.use;
    if u and u.inRows then
        K.colorText(C.text, u.inRows == 0 and 'no rule rows'
            or string.format('%d row%s on %d member%s', u.inRows, u.inRows == 1 and '' or 's', u.members or 0, (u.members or 0) == 1 and '' or 's'));
    else
        K.dimText('not known now (read while members are out)');
    end
    X.fitAt(K.px(120), nil, 10);
    if K.button('Open in Gambits', 'k4tacgambits', 120, 0) then X.openGambits(nil); end
    K.tooltip('Opens the Gambits window. A rule is labelled with this tactic there (rule > With others > Tactics).');
end

local function tactics()
    M.tacticsDrawn = true;
    local list = plan.data.tactics.list or {};
    local making = made ~= nil and made.name == sel and K.now() - made.at < M.MAKING;
    if sel == nil or (plan.data.tactics.byName[sel] == nil and not making) then
        sel = list[1] and list[1].name or nil;
    end
    child('k4tacleft', K.px(M.LEFT_W), tacticsLeft);
    K.imgui.SameLine(0, K.X.sv(6));
    child('k4tacright', 0, function() tacticsRight(sel and plan.data.tactics.byName[sel] or nil); end, true);
end

-- ---------------------------------------------------------------- Marks
local markBuf, renaming, renameBuf = { '' }, nil, { '' };

-- (1.83b, F6) a mark edit shows in the frame of the click: deleted, renamed or made, until the plan answer that came after its
-- line was sent; a mark the server kept (or did not make) comes back with a note. pendingMarks = { { op, name, new, cmd, sent } }
M.pendingMarks = {};
-- (1.83b, F7) Stop holding: the party shown as following at once, until the next plan answer after its order left
M.released = {};

local function inQueue(cmd)
    for _, item in ipairs(K.S.queue) do if item.command == cmd then return true; end end
    return false;
end

-- once a frame: an edit whose line has left the queue is on its way; (1.83c) one the server refused (alno|mark) goes back at
-- once with the server's reason; one it did (alok|mark) stays shown until the next plan answer lists the marks
local function watchMarks(t)
    for i = #M.pendingMarks, 1, -1 do
        local p = M.pendingMarks[i];
        if p.sent == nil and not inQueue(p.cmd) then p.sent = t; end
        if p.sent ~= nil and not p.done and not plan.sending('mark', p.name) then
            local no = plan.refusal('mark', p.name);
            if no then
                table.remove(M.pendingMarks, i);
                M.markNote = { text = tostring(no.why), at = t };
            else
                p.done = true;
            end
        end
    end
    for _, r in pairs(M.released) do if r.sent == nil and not inQueue(r.cmd) then r.sent = t; end end
end

-- a plan answer is in: the edits sent before it are settled (the server's list shows them, or not)
function M.markAnswer()
    local t = K.now();
    local have = {};
    for _, m in ipairs(plan.data.markd or {}) do have[m.name] = true; end
    for _, name in ipairs(plan.data.marks or {}) do have[name] = true; end
    for i = #M.pendingMarks, 1, -1 do
        local p = M.pendingMarks[i];
        local no = plan.refusal('mark', p.name);
        if p.sent ~= nil and not plan.sending('mark', p.name) and no then
            table.remove(M.pendingMarks, i);
            M.markNote = { text = tostring(no.why), at = t };
        elseif p.sent ~= nil and not plan.sending('mark', p.name) and (plan.answerAsked or -1) > p.sent then
            table.remove(M.pendingMarks, i);
            if p.op == 'delete' and have[p.name] then
                M.markNote = { text = string.format('%s was not deleted (the reason is in the chat log).', p.name), at = t };
            elseif p.op == 'rename' and have[p.name] and not have[p.new] then
                M.markNote = { text = string.format('%s was not renamed (the reason is in the chat log).', p.name), at = t };
            elseif p.op == 'add' and not have[p.name] then
                M.markNote = { text = string.format('Mark %s was not created (the reason is in the chat log).', p.name), at = t };
            end
        end
    end
    for n, r in pairs(M.released) do
        if r.sent ~= nil and (plan.answerAsked or -1) > r.sent then M.released[n] = nil; end
    end
end
-- (1.83c, review) a plan answer settles an edit only when its ask left after the edit's line (plan.answerAsked): an answer to an
-- ask sent before the click is not the edit's
M.NOTE_SHOWN = 8;

-- who holds a mark (F7): a party with a member standing at it (alpm's held field, or alas: a party sent to it), with Stop
-- holding; a party's own mark it does not hold is only named ("Party 2's mark"). -> { { n, held } }
function M.holders(name)
    local out = {};
    for n = 1, 3 do
        local p = (plan.data.parties or {})[n];
        if p ~= nil then
            local held = M.released[n] == nil and ((p.mark == name and p.held == true) or (p.place == name));
            if held then out[#out + 1] = { n = n, held = true };
            elseif p.mark == name then out[#out + 1] = { n = n, held = false }; end
        end
    end
    return out;
end

local function markList()
    local list, seen = {}, {};
    local gone, renamed, added = {}, {}, {};
    for _, p in ipairs(M.pendingMarks) do
        if p.op == 'delete' then gone[p.name] = true;
        elseif p.op == 'rename' then renamed[p.name] = p.new;
        elseif p.op == 'add' then added[#added + 1] = p.name; end
    end
    local function add(m)
        local name = m.name;
        if seen[name] or gone[name] then return; end
        seen[name] = true;
        if renamed[name] then m = { name = renamed[name], d = m.d, dir = m.dir, was = name }; seen[m.name] = true; end
        list[#list + 1] = m;
    end
    for _, m in ipairs(plan.data.markd or {}) do add(m); end
    for _, name in ipairs(plan.data.marks or {}) do add({ name = name }); end
    for _, name in ipairs(added) do if not seen[name] then seen[name] = true; list[#list + 1] = { name = name, sending = true }; end end
    return list;
end

M.RECOVERY_HINT = 'A mark named "recovery" is where raised members rest before they rejoin; without one they stay where they fell.';

-- (1.83c) a mark edit is an edit of the plan path: the server answers alok|mark|<marks here> or alno|mark|<name>|-|<why>
local markSeq = 0;
local function markCommand(words, op, name, new)
    local cmd = '/say !squad ' .. words;
    markSeq = markSeq + 1;
    if not plan.edit('mark', name, string.format('mark:%s:%d', op, markSeq), cmd, { op = op }) then return; end
    M.pendingMarks[#M.pendingMarks + 1] = { op = op, name = name, new = new, cmd = cmd };
    plan.ask('/say !squad plan ui');
end

-- (1.83c, F15) the orders by hand in force that send someone to this mark: alin chips of kind place whose call is "to <mark>"
function M.handTo(name)
    local out = {};
    for i, c in ipairs(plan.data.chips or {}) do
        local text = tostring(c.text or ''):lower();
        local gone = c.who and c.kind and plan.value('inforce', string.format('%s:%s', c.who, c.kind), 'gone', nil);
        if c.kind == 'place' and not gone and (text == 'to ' .. name:lower() or text:sub(-(#name + 4)) == ' to ' .. name:lower()) then
            out[#out + 1] = { chip = c, i = i };
        end
    end
    return out;
end

-- (1.83c, F15) Send here: who goes to the mark (!p <who> to <mark>), shown at once until its chip comes (SENT_SHOWN s at most)
M.sentTo = {};   -- [mark] = { { who, label, at } }
M.SENT_SHOWN = 10;
local function sendHere(mark, who, label)
    local w = (who ~= 'all') and who or nil;
    if plan.order('to ' .. mark, w) then
        M.sentTo[mark] = M.sentTo[mark] or {};
        table.insert(M.sentTo[mark], { who = who, label = label, at = K.now() });
    end
end

local function stopHolding(n)
    local line = plan.orderLine('follow', 'pt' .. n);
    if plan.order('follow', 'pt' .. n) then M.released[n] = { cmd = line }; end
end

local function marks()
    local imgui, X, C = K.imgui, K.X, K.C;
    watchMarks(K.now());
    -- (1.83b, F7) Position here is on the orders bar, with Follow next to it: not repeated here
    K.wrapped('Marks of this area. A mark is a spot a party can hold: Position here on the orders bar makes one where you stand. '
        .. 'Marks of other areas are saved with the plan and show when you are there.', C.dim);
    K.wrapped(M.RECOVERY_HINT, C.dim);
    K.dimText('A mark named');
    imgui.SameLine(0, 4);
    field('k4markname', markBuf, 100, M.NAME_MAX + 1, 'One word of letters and digits (not an order word, a job or a member\'s name).');
    local name = nameWord(markBuf[1]);
    local why = name == '' and 'type a name first' or nil;
    imgui.SameLine(0, 4);
    if K.button('Mark where I stand', 'k4markhere', 140, 0, why and 'busy' or nil) and not why then markCommand('mark ' .. name, 'add', name); markBuf[1] = ''; end
    K.tooltip((why and ('Not now: ' .. why .. '.\n') or '') .. 'Sends:  !squad mark ' .. (name ~= '' and name or '<name>'));
    imgui.SameLine(0, 4);
    if K.button('Mark at my target', 'k4marktarget', 130, 0, why and 'busy' or nil) and not why then markCommand('mark ' .. name .. ' <t>', 'add', name); markBuf[1] = ''; end
    K.tooltip((why and ('Not now: ' .. why .. '.\n') or '') .. 'Where your target stands.\nSends:  !squad mark ' .. (name ~= '' and name or '<name>') .. ' <t>');
    if M.markNote and K.now() - M.markNote.at < M.NOTE_SHOWN then K.colorText(C.warn or C.gold, M.markNote.text); end
    K.gap(X.sv(3));
    local function whoText(who) return (plan.rows and plan.rows.R.whoLabel(who)) or tostring(who); end
    local list = markList();
    if #list == 0 then K.dimText('No marks here yet.'); return; end
    plan.table('k4marks', { { 'Mark', 90 }, { 'Where', 110, min = 92 }, { 'Who is there', 250, min = 110, grow = true },
        { '', plan.style.comboNeed({ 'Send here' }) + 12 + plan.lineNeed({ 'Rename', 'Delete' }) } }, { height = 0 }, function(T)
        for _, m in ipairs(list) do
            T.row();
            T.col();
            K.colorText(C.text, m.name);
            if m.sending or m.was then imgui.SameLine(0, 4); K.dimText('sending'); end
            T.col();
            K.dimText(m.d == nil and '' or (m.dir == 'here' and 'here' or string.format('%d yalms %s', m.d, tostring(m.dir or ''))));
            T.col();
            if m.name == 'camp' then
                K.dimText('the camp spot (pulling is set in Camp)');
            elseif m.name == 'recovery' then
                K.dimText('the recovery spot (raised members rest here)');
                K.tooltip('Raised members rest here.');
            else
                local who = M.holders(m.was or m.name);
                local hand = M.handTo(m.was or m.name);
                -- (what was just sent and has no chip yet)
                local sentList = {};
                for _, x in ipairs(M.sentTo[m.name] or {}) do
                    local has = false;
                    for _, h in ipairs(hand) do if tostring(h.chip.who):lower() == tostring(x.who):lower() then has = true; end end
                    if not has and K.now() - x.at < M.SENT_SHOWN then sentList[#sentList + 1] = x; end
                end
                if #who == 0 and #hand == 0 and #sentList == 0 then K.dimText('nobody'); end
                local any = false;
                for _, h in ipairs(hand) do
                    if any then X.fitAt(X.textW(whoText(h.chip.who)) + K.px(plan.buttonNeed('End')) + X.sv(4), nil, 8); end
                    any = true;
                    local c = h.chip;
                    local key = string.format('%s:%s', c.who, c.kind);
                    K.colorText(C.text, whoText(c.who));
                    imgui.SameLine(0, 4);
                    if K.button('End', 'k4markend' .. h.i .. m.name, 0, 0) then
                        plan.edit('inforce', key, 'inforce:' .. key, string.format('/say !squad plan inforce off %s %s', c.who, c.kind), { gone = true });
                    end
                    K.tooltip(string.format('/p %s\nClick to cancel it.', tostring(c.text)));
                end
                for _, x in ipairs(sentList) do
                    if any then imgui.SameLine(0, 8); end
                    any = true;
                    K.colorText(C.text, x.label);
                    imgui.SameLine(0, 4);
                    K.dimText('sending');
                end
                for i, h in ipairs(who) do
                    if any or i > 1 then
                        X.fitAt(X.textW('Party ' .. h.n) + X.sv(4) + (h.held and K.px(plan.buttonNeed('Stop holding')) or X.textW('\'s mark')), nil, 8);
                    end
                    if h.held then
                        K.colorText(C.text, 'Party ' .. h.n);
                        X.fitAt(K.px(plan.buttonNeed('Stop holding')), nil, 4);
                        if K.button('Stop holding', 'k4markstop' .. h.n .. m.name, 0, 0) then stopHolding(h.n); end
                        K.tooltip(string.format('Party %d follows you again; the mark stays its mark (To marks sends it back).\nIn chat:  %s', h.n,
                            select(2, plan.orderLine('follow', 'pt' .. h.n))));
                    else
                        K.dimText(string.format('Party %d\'s mark', h.n));
                        K.tooltip(string.format('Where To marks sends party %d. Nobody of it stands there now.', h.n));
                    end
                end
            end
            T.col();
            -- (1.83c, F15) Send here: a dropdown of who goes there
            if not (m.sending or m.was) then
                local R = plan.rows;
                plan.style.dropdown('k4marksend' .. m.name, 'Send here', nil, function()
                    for _, w in ipairs(R and R.whoList('all') or { { 'all', 'Everyone' } }) do
                        if K.button(w[2], 'k4marksendto' .. m.name .. w[1], 0, 0) then
                            sendHere(m.name, w[1], w[2]);
                            if K.has('CloseCurrentPopup') then imgui.CloseCurrentPopup(); end
                        end
                        K.tooltip(string.format('%s go to %s.\nIn chat:  %s', w[2], m.name, select(2, plan.orderLine('to ' .. m.name, w[1] ~= 'all' and w[1] or nil))));
                    end
                end, { title = 'Send to ' .. m.name, sub = 'who goes there', popW = 240,
                       tip = 'They go to that mark and hold it: ' .. plan.rows.R.markTip() });
                imgui.SameLine(0, 4);
            end
            if m.sending or m.was then
                K.dimText('');
            elseif m.name == 'camp' then
                if K.button('Camp', 'k4markcamp', 60, 0) then plan.setPart('Camp'); end
                K.tooltip('The camp\'s settings (Plan > Camp).');
            elseif renaming == m.name then
                field('k4markrename', renameBuf, 90, M.NAME_MAX + 1, 'The new name: one word of letters and digits.');
                local new = nameWord(renameBuf[1]);
                imgui.SameLine(0, 4);
                if K.button('OK', 'k4markrenok' .. m.name, 34, 0, new == '' and 'busy' or 'go') and new ~= '' then
                    markCommand(string.format('mark rename %s %s', m.name, new), 'rename', m.name, new);
                    renaming, renameBuf[1] = nil, '';
                end
                K.tooltip('Sends:  !squad mark rename ' .. m.name .. ' ' .. (new ~= '' and new or '<new>'));
            else
                local fixed = m.name == 'recovery';
                if K.button('Rename', 'k4markren' .. m.name, 0, 0, fixed and 'busy' or nil) and not fixed then renaming, renameBuf[1] = m.name, ''; end
                K.tooltip(fixed and 'Not now: its name is what makes it the recovery spot. Delete it, or mark another spot "recovery".'
                    or 'Gives it a name of yours. A party holding it keeps it.');
                imgui.SameLine(0, 4);
                if plan.confirm('Delete', 'k4markdel' .. m.name, 0, nil, m.name) then markCommand('mark delete ' .. m.name, 'delete', m.name); end
                K.tooltip('Deletes the mark. A party holding it comes back to you. Click twice.\nSends:  !squad mark delete ' .. m.name);
            end
        end
    end);
end

-- ---------------------------------------------------------------- Camp
-- (whether the orders bar's Camp row is wanted: plan.campRowShown() in squadplan.lua, the one reader of al's camprow)
local function campRowShown() return plan.campRowShown(); end

M.CAMP_HELP = 'Hunt from one spot: someone pulls, the rest wait at the camp. Saved with the plan.';
M.CAMP_WAIT_LABEL = { off = 'No wait', on = 'Wait while I rest or am low on MP' };
M.CAMP_WAIT_HELP = { off = 'The puller keeps pulling while you rest; it waits only while you are on your feet and hurt, or a mate needs HP or MP (the default).',
                     on = 'The puller waits while you rest or are low on HP or MP.' };
M.CAMP_ROW_HAS = 'Camp here, Camp on / off, Pulls on / off, Pull target, Puller';

-- (1.83b, F8) the camp words in the Camp part too, as buttons: the same commands as the orders bar's Camp row (its row stays
-- an option). A click shows at once: the camp shown on or off, pulling or paused, until the squad panel says so or CAMP_SHOWN s
M.CAMP_SHOWN = 4;
M.CAMP_TIPS = {
    here = 'Sets a camp where you stand. The squad holds it and fights what comes within 20 yalms. Keeps the puller; paused until Start.',
    move = 'Moves the camp to where you stand, keeping the puller, the settings and Start / Pause.',
    on = 'Turns the camp on at the plan\'s camp mark in this area, or where you stand if there is none. Paused until Start; the plan\'s puller is set again.',
    off = 'Lifts the camp. The squad follows you again; the plan\'s camp spot stays saved.',
    start = 'Pulling starts: the puller pulls monsters within the pull range, one at a time when everyone is ready.',
    pause = 'Pulls stop. The squad still holds the camp.',
    pull = 'The camp\'s puller (a squadmate or a bot player) pulls your targeted monster once, to the camp, or to you if there is no camp. Works while paused.',
    me = 'You are the puller: the squad joins in when you bring monsters within 20 yalms of the camp. Sets a camp here if there is none.',
    member = 'That member becomes the puller and pulls monsters within the pull range, one at a time when everyone is ready. Sets a camp here if there is none.',
};
M.campShown = nil;   -- { on, paused, puller, at }: what a click changed, shown until the panel says it

-- the camp as shown: the squad panel's, with a click's change on top for a moment
function M.camp()
    local camp = K.S.camp or { on = false, puller = 0 };
    local o = M.campShown;
    if o == nil then return camp; end
    local same = (o.on == nil or o.on == camp.on) and (o.paused == nil or o.paused == camp.paused) and (o.puller == nil or o.puller == M.pullerOf(camp));
    if same or K.now() - o.at > M.CAMP_SHOWN then M.campShown = nil; return camp; end
    local out = {};
    for k, v in pairs(camp) do out[k] = v; end
    if o.on ~= nil then out.on = o.on; end
    if o.paused ~= nil then out.paused = o.paused; end
    if o.puller ~= nil then out.shownPuller = o.puller; end
    return out;
end

-- the puller's name as the list shows it ('You' when nobody of the squad pulls)
function M.pullerOf(camp)
    if camp.shownPuller then return camp.shownPuller; end
    for _, mate in ipairs(K.S.mates or {}) do if mate.slot == camp.puller and (camp.puller or 0) ~= 0 then return mate.name; end end
    if camp.botPuller then return camp.botPuller; end
    return 'You';
end

local function campSay(line, change)
    if not plan.say(line) then return; end
    if K.X.clicked then K.X.clicked(); end
    if change then
        -- (a second click while the first is shown adds to it)
        local was = M.campShown ~= nil and K.now() - M.campShown.at <= M.CAMP_SHOWN and M.campShown or {};
        for k, v in pairs(was) do if change[k] == nil then change[k] = v; end end
        change.at = K.now();
        M.campShown = change;
    end
    if K.ask then K.ask(1.5); end
end

function M.campWords()
    local imgui, C, S = K.imgui, K.C, K.S;
    local O = plan.orders;
    local W = O and O.WORDS or {};
    local camp = M.camp();
    plan.style.section('Camp');
    if K.button('Set camp here', 'k4campset', 0, 0) then campSay(W.campHere or '/say !squad camp here', { on = true, paused = true }); end
    K.tooltip(M.CAMP_TIPS.here .. '\nSends:  !squad camp here');
    imgui.SameLine(0, 4);
    if K.button('Move camp here', 'k4campmove', 0, 0, (not camp.on) and 'busy' or nil) and camp.on then campSay(W.campMove or '/say !squad camp move'); end
    K.tooltip((camp.on and '' or 'Not now: no camp is on.\n') .. M.CAMP_TIPS.move .. '\nSends:  !squad camp move');
    imgui.SameLine(0, 4);
    local onLine = camp.on and (W.campOff or '/say !squad camp off') or (W.campOn or '/say !squad camp on');
    if K.button(camp.on and 'Camp: on' or 'Camp: off', 'k4campon', 0, 0, camp.on and 'on' or nil) then
        campSay(onLine, { on = not camp.on, paused = (not camp.on) and true or nil });
    end
    K.tooltip((camp.on and M.CAMP_TIPS.off or M.CAMP_TIPS.on) .. '\nSends:  ' .. onLine:gsub('^/say ', ''));
    imgui.SameLine(0, 4);
    local pulling = camp.on and not camp.paused;
    local pullLine = pulling and (W.pullOff or '/say !squad camp pause') or (W.pullOn or '/say !squad camp start');
    if K.button(pulling and 'Pause pulling' or 'Start pulling', 'k4camppull', 0, 0, (not camp.on and 'busy') or (pulling and 'on') or nil) and camp.on then
        campSay(pullLine, { paused = pulling });
    end
    K.tooltip((not camp.on and 'Not now: no camp is on.\n' or '') .. (pulling and M.CAMP_TIPS.pause or M.CAMP_TIPS.start) .. '\nSends:  ' .. pullLine:gsub('^/say ', ''));
    -- the puller: you or a member out
    M.label('Puller');
    local names, help = { 'You' }, { You = M.CAMP_TIPS.me };
    local bySlot, bots = {}, {};
    for _, mate in ipairs(S.mates or {}) do
        if mate.out then names[#names + 1] = mate.name; bySlot[mate.name] = mate.slot; help[mate.name] = M.CAMP_TIPS.member; end
    end
    for _, b in ipairs(camp.bots or {}) do names[#names + 1] = b; bots[b] = true; help[b] = M.CAMP_TIPS.member; end
    local current = M.pullerOf(camp);
    local pick = plan.combo('k4camppuller', current, names, 120, { help = help });
    if pick and pick ~= current then
        if pick == 'You' then campSay(W.pullMe or '/say !squad pull me', { puller = pick });
        elseif bots[pick] then campSay(string.format(W.pullName or '/say !squad pull %s', pick), { puller = pick });
        elseif bySlot[pick] then campSay(string.format(W.pullSlot or '/say !squad pull %d', bySlot[pick]), { puller = pick }); end
    end
    K.tooltip('Who pulls.\nSends:  !squad pull me | !squad pull <member>');
    imgui.SameLine(0, 6);
    local someone = current ~= 'You';
    if K.button('Pull my target', 'k4camppulltarget', 0, 0, (not someone) and 'busy' or nil) and someone then campSay(W.pullTarget or '/say !squad camp pull'); end
    K.tooltip(someone and (M.CAMP_TIPS.pull .. '\nSends:  !squad camp pull') or 'You are the puller: pick a member as the puller first.');
    imgui.SameLine(0, 8);
    K.colorText(camp.on and (C.good or C.gold) or C.dim, O and O.campText(camp) or (camp.on and 'Camp on' or 'No camp'));
end

-- ================================================================ (1.83c+, F16) the camp's pulling settings on the plans path
-- The release draws them with X.campSettings (its Camp row stays as it is); here they are drawn from the release's own value
-- lists and helpers (X.PCT_SPEC, X.pctClamp, X.pctStepValue, X.pctPick, X.PULL_RANGES ...), read, not copied, in two
-- labelled groups with plain words, a number box each and no list of special values, then the rest as the release has it.
-- The commands are the release's (!squad camp pullat | healermp | othersmp | readyhp | opener | range | fight | avoidlinks).
local function campSay(words)
    if not plan.say('/say !squad ' .. words) then return; end
    if K.ask then K.ask(1.5); end
end

-- a number line: label, - [value] +, '%', and zeroText beside it at 0. The step, typing and clamping are the release's
-- (X.pctStepValue, X.pctClamp; a choice is sent X.PCT_SETTLE s after the last click, at once on Enter: X.pctPick / X.pctFlush)
function M.pctLine(id, label, spec, cur, curWord, zeroText, tip, commit)
    M.label(label, M.PCT_LABELS);
    local shown = M.pctBox(id, spec, cur, curWord, tip, commit);
    K.imgui.SameLine(0, 4);
    K.X.plainText(K.C.dim, (shown == 0 and zeroText) and ('%  ' .. zeroText) or '%');
    K.tooltip(tip);
end
-- the box itself, - [value] + (1.83q: also the rest rows of the Defaults and the tactics, squadplan_rows.lua) -> the value shown
function M.pctBox(id, spec, cur, curWord, tip, commit)
    local imgui, X = K.imgui, K.X;
    local st = X.pct[id];
    if st == nil then st = { buf = { cur } }; X.pct[id] = st; end
    st.seenAt = K.now();
    local shown = st.pending and st.pending.v or cur;
    if not st.editing then st.buf[1] = shown; if st.text then st.text[1] = tostring(shown); end end
    local function step(dir)
        if spec.steps == nil then return X.pctStepValue(spec, shown, dir); end
        local to = shown;
        for i = (dir > 0 and 1 or #spec.steps), (dir > 0 and #spec.steps or 1), dir do
            if (spec.steps[i] - shown) * dir > 0 then to = spec.steps[i]; break; end
        end
        return to;
    end
    if K.button('-', id .. 'dn', 18, 0) then X.pctPick(id, spec, { v = step(-1) }, X.PCT_SETTLE, curWord, commit); end
    K.tooltip(tip);
    imgui.SameLine(0, 2);
    if K.has('PushItemWidth') then imgui.PushItemWidth(K.px(34)); end
    local changed;
    if K.has('InputInt') then
        changed = imgui.InputInt('##' .. id .. 'v', st.buf, 0, 0);
    else
        st.text = st.text or { tostring(st.buf[1]) };
        changed = imgui.InputText('##' .. id .. 'v', st.text, 8);
        if changed then st.buf[1] = tonumber(tostring(st.text[1]):match('%-?%d+')) or st.buf[1]; end
    end
    if K.has('PopItemWidth') then imgui.PopItemWidth(); end
    local active = K.has('IsItemActive') and imgui.IsItemActive() == true;
    local done = K.has('IsItemDeactivatedAfterEdit') and imgui.IsItemDeactivatedAfterEdit() == true;
    K.tooltip(tip);
    if changed == true or done then
        local raw, rawText = st.buf[1], st.text and st.text[1];
        local v = X.pctClamp(spec, raw);
        st.editing = active and not done;
        X.pctPick(id, spec, { v = v }, done and 0 or X.PCT_SETTLE, curWord, commit);
        if st.editing then st.buf[1] = raw; if st.text then st.text[1] = rawText; end end
    else
        st.editing = active;
    end
    imgui.SameLine(0, 2);
    if K.button('+', id .. 'up', 18, 0) then X.pctPick(id, spec, { v = step(1) }, X.PCT_SETTLE, curWord, commit); end
    K.tooltip(tip);
    return st.pending and st.pending.v or cur;
end

-- (1.83g, review) one label column on Plan > Camp: each control starts the same distance from its label's start (the longest
-- label and a gap, at least 90 px); the percent lines have a column of their own (their labels are longer)
M.CAMP_LABELS = { 'Puller', 'Opener', 'Pull range', 'Fight radius', 'Avoid links', 'You', 'What', 'Pull levels' };
M.PCT_LABELS = { 'when this enemy\'s HP is below', 'Healers\' MP is at least', 'Others\' MP is at least', 'Everyone\'s HP is at least' };
function M.labelW(list)
    local w = K.px(90);
    for _, l in ipairs(list or M.CAMP_LABELS) do w = math.max(w, K.X.textW(l) + K.X.sv(10)); end
    return w;
end
-- a label in the column: its control follows at the column's x on the same line
function M.label(text, list)
    local x0 = K.X.cursorX() or 0;
    K.dimText(text);
    K.imgui.SameLine(x0 + M.labelW(list), 0);
end

M.CAMP_PCT_TIPS = {
    pullat = 'The puller leaves for the next enemy when the one you are fighting drops below this HP, so the next one arrives as this one dies. 0 = Off: it waits until the fight is over.\nChat: !squad camp pullat <10-90 | off>',
    healermp = 'The healers (you when your main job is White Mage, the members with the Healer role, else the White Mages) need this much MP before the next pull, resting or not. 0 = the same as the others.\nChat: !squad camp healermp <0-100 | default>',
    othersmp = 'Everyone else with MP (not the healers) needs this much MP before the next pull. 0 = no wait.\nChat: !squad camp othersmp <0-100 | default>',
    readyhp = 'Everyone in the party needs this much HP before the next pull; while it waits, a healer squadmate cures whoever is short. A player who rests is not waited for. 0 = no wait.\nChat: !squad camp readyhp <0-100 | default>',
};

function M.campSettings(camp, someonePulls)
    local imgui, X = K.imgui, K.X;
    if not camp.on or camp.pullAt == nil then return; end   -- (an older server: no campst, nothing to show)
    local caps = X.caps or {};
    if someonePulls then
        plan.style.section('Pull the next enemy early');
        local sp = X.PCT_SPEC.pullat;
        local v = camp.pullAt or 0;
        M.pctLine('k4camppullat', 'when this enemy\'s HP is below', sp, v, sp.word(v), 'Off', M.CAMP_PCT_TIPS.pullat,
            function(c) campSay('camp pullat ' .. c.word); camp.pullAt = c.v; end);
        plan.style.section('Before each pull, wait until');
        sp, v = X.PCT_SPEC.healermp, camp.healerMp or 0;
        M.pctLine('k4camphealermp', 'Healers\' MP is at least', sp, v, sp.word(v), 'same as the others', M.CAMP_PCT_TIPS.healermp,
            function(c) campSay('camp healermp ' .. c.word); camp.healerMp = c.v; end);
        if caps.othersmp and X.campOthersMp ~= nil then
            sp, v = X.PCT_SPEC.othersmp, X.campOthersMp;
            M.pctLine('k4campothersmp', 'Others\' MP is at least', sp, v, X.campOthersOwn and sp.word(v) or 'default', 'no wait', M.CAMP_PCT_TIPS.othersmp,
                function(c) campSay('camp othersmp ' .. c.word); X.campOthersMp = c.v; X.campOthersOwn = true; end);
        end
        if caps.readyhp and X.campReadyHp ~= nil then
            sp, v = X.PCT_SPEC.readyhp, X.campReadyHp;
            M.pctLine('k4campreadyhp', 'Everyone\'s HP is at least', sp, v, X.campReadyOwn and sp.word(v) or 'default', 'no wait', M.CAMP_PCT_TIPS.readyhp,
                function(c) campSay('camp readyhp ' .. c.word); X.campReadyHp = c.v; X.campReadyOwn = true; end);
        end
        if plan.confirm('Reset to defaults', 'k4campreset', 0, 'Sure? Reset') then
            for _, w in ipairs({ 'camp pullat off', 'camp healermp default', 'camp othersmp default', 'camp readyhp default' }) do campSay(w); end
            camp.pullAt, camp.healerMp = 0, 0;
            X.campOthersMp, X.campOthersOwn = X.OTHERS_MP_DEFAULT, false;
            X.campReadyHp, X.campReadyOwn = X.READY_HP_DEFAULT, false;
            for _, id in ipairs({ 'k4camppullat', 'k4camphealermp', 'k4campothersmp', 'k4campreadyhp' }) do X.pct[id] = nil; end
        end
        K.tooltip(string.format('Back to the defaults: no early pull, healers as the others, others %d%% MP, everyone %d%% HP. Click twice.',
            X.OTHERS_MP_DEFAULT or 30, X.READY_HP_DEFAULT or 60));
        plan.style.section('Pulling');
    end
    -- the rest as the release has it: Opener (and its spell), Pull range, Fight radius, Avoid links
    if someonePulls and (camp.puller or 0) ~= 0 and caps.pullopener then
        local cur = tostring(camp.opener or 0);
        M.label('Opener');
        local pickO = plan.combo('campopener', cur, X.openerList and X.openerList(camp) or X.OPENERS, 84, { labels = X.OPENER_LABEL, help = X.OPENER_HELP });   -- (1.95: with Pet for a pet job)
        if pickO and pickO ~= cur then campSay('camp opener ' .. X.OPENER_WORD[pickO]); camp.opener = tonumber(pickO); end
        K.tooltip('How the puller opens on the monster it goes for. Saved for this squadmate.');
        if (camp.opener or 0) == 2 and caps.pullspell then
            local curS = tostring(X.pullSpell or 0);
            local keys, labels, help = X.pullSpellChoices(curS);
            imgui.SameLine(0, 10);
            K.dimText('Spell'); imgui.SameLine(0, 6);
            local pickS = plan.combo('camppullspell', curS, keys, 130, { labels = labels, help = help });
            if pickS and pickS ~= curS then
                campSay('camp opener spell ' .. (pickS == '0' and 'auto' or X.pullSpellWord[pickS] or ('#' .. pickS)));
                X.pullSpell = tonumber(pickS);
            end
            K.tooltip('The spell the puller opens with, when it is ready. Saved for this squadmate.');
        end
    end
    local range = camp.range or (X.lastRange and X.lastRange.range);
    if someonePulls and range ~= nil then
        local cur = tostring(range);
        local labels = {};
        for k, l in pairs(X.PULL_RANGE_LABEL) do labels[k] = l; end
        if labels[cur] == nil then labels[cur] = cur .. ' yalms'; end
        local list, listed = {}, false;
        for _, r in ipairs(X.PULL_RANGES) do list[#list + 1] = r; listed = listed or r == cur; end
        if not listed then list[#list + 1] = cur; end
        M.label('Pull range');
        local pickR = plan.combo('camprange', cur, list, 96, { labels = labels, help = X.PULL_RANGE_HELP });
        if pickR and pickR ~= cur then campSay('camp range ' .. pickR); camp.range = tonumber(pickR); end
        K.tooltip('How far from the camp the puller looks for a monster to pull (flat from the camp). The squad still fights only what comes within ' .. (plan.rows.R.round3() and 'the Engage distance' or 'the fight radius') .. '. 60 is the default.');
    end
    if X.campFight ~= nil and plan.rows.R.round3() then
        -- (1.84) the number is a row of the Defaults, for everyone: shown here, changed there
        local tip = plan.rows.R.kindTipOf('engagedist');
        M.label('Engage dist.');
        K.colorText(K.C.text or K.C.gold, string.format('%s yalms', tostring(X.campFight)));
        K.tooltip(tip);
        K.imgui.SameLine(0, 8);
        if K.button('Change in Defaults', 'k4campengage', 0, 0) then plan.setPart('Defaults'); end
        K.tooltip('Opens Plan > Defaults: the row Engage distance.');
    elseif X.campFight ~= nil then
        local cur = tostring(X.campFight);
        local labels = {};
        for k, l in pairs(X.FIGHT_RADIUS_LABEL) do labels[k] = l; end
        if labels[cur] == nil then labels[cur] = cur .. ' yalms'; end
        local list, listed = {}, false;
        for _, r in ipairs(X.FIGHT_RADII) do list[#list + 1] = r; listed = listed or r == cur; end
        if not listed then list[#list + 1] = cur; end
        -- (1.83g, review) on a line of its own, wide enough for "20 yalms (default)"
        M.label('Fight radius');
        local pickF = plan.combo('campfight', cur, list, 140, { labels = labels, help = X.FIGHT_RADIUS_HELP });
        if pickF and pickF ~= cur then campSay('camp fight ' .. pickF); X.campFight = tonumber(pickF); end
        K.tooltip('Monsters this close to the camp are fought. One that attacks a member is fought up to twice this far, and a pulled one that stops short up to 20 yalms. 20 is the default.');
    end
    if someonePulls and caps.avoidlinks and X.campLinks ~= nil then
        local cur = tostring(X.campLinks);
        local labels = {};
        for k, l in pairs(X.LINKS_LABEL) do labels[k] = l; end
        if labels[cur] == nil then labels[cur] = cur .. ' yalms'; end
        M.label('Avoid links');
        local pickL = plan.combo('camplinks', cur, X.LINKS, 96, { labels = labels, help = X.LINKS_HELP });
        if pickL and pickL ~= cur then campSay('camp avoidlinks ' .. (pickL == '0' and 'off' or pickL)); X.campLinks = tonumber(pickL); end
        K.tooltip('Off: the puller prefers a monster on its own, but takes one with others near it when nothing else is close.\nA distance: it never pulls a monster with another one that close. Fewer monsters qualify, so pulls can come slower.');
    end
end

local function campPart()
    local imgui, X, C, S = K.imgui, K.X, K.C, K.S;
    K.wrapped(M.CAMP_HELP, C.dim);
    M.campWords();
    K.gap(X.sv(4));
    local shown = campRowShown();
    if tick('Show the camp row on the orders bar', 'k4camprow', shown) then
        plan.edit('plan', 'camprow', 'plan:camprow', string.format('/say !squad plan camprow %s', shown and 'off' or 'on'), { on = not shown });
    end
    K.tooltip('Saved in the plan.\nSends:  !squad plan camprow ' .. (shown and 'off' or 'on'));
    K.dimText('    ' .. M.CAMP_ROW_HAS);
    local refused = plan.refusal('plan', 'camprow');
    if refused then K.colorText(C.warn or C.gold, tostring(refused.why)); end
    K.gap(X.sv(4));
    local camp = S.camp;
    if camp == nil or not camp.on then
        K.wrapped('No camp is set here. "Set camp here" (above, or on the orders bar) sets one where you stand; then its pulling settings show here.', C.dim);
    else
        local someonePulls = (camp.puller or 0) ~= 0 or camp.botPuller ~= nil;
        if not someonePulls then K.dimText('Nobody pulls yet: pick the Puller above.'); end
        -- (1.83p) what the puller waits for, as the release's Camp row says it under its state
        if someonePulls and X.campWait and not camp.paused and camp.state ~= 'pulling' and camp.state ~= 'fighting' then
            K.wrapped((tostring(X.campWait):gsub('^%l', string.upper)), C.warn or C.gold);
            K.tooltip('The puller starts again by itself when this changes.');
        end
        M.campSettings(camp, someonePulls);
        if someonePulls then
            -- (Pull when) the fourth choice, about you: the release's !squad camp wait on | off. The server says it as campprio's
            -- third field (servermenu: camp.prio.wait); a server without it: what was chosen last here, else the default
            -- (1.83g, review) no X.lineAt(0): x 0 is left of the window's padding and clipped the label to "ou"
            M.label('You');
            local told = camp.prio and camp.prio.wait;
            local cur = (told == true and 'on') or (told == false and 'off') or M.campWait or 'off';
            local pick = plan.combo('k4campwait', cur, { 'off', 'on' }, 240, { labels = M.CAMP_WAIT_LABEL, help = M.CAMP_WAIT_HELP });
            if pick then
                K.enqueue('/say !squad camp wait ' .. pick);
                K.ask(1.5);
                M.campWait = pick;
                if camp.prio then camp.prio.wait = pick == 'on'; end
            end
            K.tooltip('Whether the puller waits for you.\nSends:  !squad camp wait on | off');
            X.campPullKinds(camp, nil, 'What', M.labelW());
        end
    end
    local adv = S.adv;
    if adv ~= nil then
        X.group();
        if adv.pull then X.pullLevels(adv, M.labelW()); end
        X.restAtCamp(adv);
    end
end

function M.init(p)
    plan = p;
    K = p.K;
    p.registerPart('Tactics', tactics);
    p.pctBox = M.pctBox;
    -- (once a frame, after the menu is drawn: the Tactics part was not drawn this frame, so a text typed there goes now)
    p.registerBar(function()
        if not M.tacticsDrawn then M.flushAbout(); end
        M.tacticsDrawn = false;
        watchMarks(K.now());
    end);
    p.onAnswer(function(what) if what == 'ui' then M.markAnswer(); end end);
    p.registerPart('Marks', marks);
    p.registerPart('Camp', campPart);
end

return { init = M.init, M = M };
