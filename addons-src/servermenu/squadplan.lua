--[[
squadplan.lua (servermenu 1.82b): the core of the new Squads menu. Drawn only when the server says the cap word plans1
(sent with the launcher option "Alliances and plans" on and New squadmates); without it servermenu.lua is the release's
menu and nothing here draws, sends or keeps anything. Contract: PROTOCOL-plans1.md (handoffs/alliances-build).

What is here: the capability words, ONE reader for every panel line of the protocol and a store keyed by row, the send
helpers (a value shown at once, queued edits of one member merged into one command, alok / alno, the 120-byte limit), the
tab row (Squad | Friends | Plan | Dualbox | Auto, the Orders bar button, Options), the Plan tab's part switch (Members |
Defaults | Tactics | Marks | Roles | Support | Camp), the polls, and the shared widgets. The screens themselves are drawn by other
files that register with this one.

================================================================ THE REGISTRATION API (read this, not the code below)
Files. After its own start this file loads each of these beside servermenu.lua when it is there (a missing file is
skipped; one that fails is skipped and named in plan.loadErrors):
    squadplan_bar.lua  squadplan_orders.lua  squadplan_members.lua  squadplan_roles.lua
    squadplan_support.lua  squadplan_rows.lua  squadplan_parts.lua  squadplan_squad.lua  squadplan_friends.lua
Each returns a table with init(plan); plan is this module. init registers drawers; it must not draw or send.

Registering (call from init; a later call for the same name replaces the earlier one):
    plan.registerTab(name, fn)      name: 'Squad' | 'Friends' (also 'Plan', 'Dualbox', 'Auto'). fn() draws the tab body.
                                    Not registered: Squad, Dualbox, Auto draw the release's tab; Friends a one-line
                                    placeholder ("not on this server" without friends1).
    plan.registerPart(name, fn)     name: 'Members' | 'Defaults' | 'Tactics' | 'Marks' | 'Roles' | 'Support' | 'Camp'. fn() draws
                                    the part under the plan bar and the part switch. Not registered: a one-line placeholder.
    plan.registerPlanBar(fn)        fn() draws the plan bar at the top of the Plan tab (above the part switch).
    plan.registerBar(fn)            fn() is called once a frame while plans1 is on (menu open or not): it draws the orders
                                    bar's own window when plan.barOpen(). The tab row's "Orders bar" button toggles
                                    plan.barOpen(); the bar may open itself with plan.setBarOpen(true).
    plan.registerOptions(fn)        fn() draws its lines under the release's Options row.
    plan.onAnswer(fn)               fn(what, n) after an answer is in: 'ui' (alend), 'members', 'orders', 'plans', 'check',
                                    'friends' (frend), or an edit's alok what ('member', 'default', ...); fn('no', what)
                                    after an alno.

Reading (never write into these; they are replaced as lines come):
    plan.on(), plan.friendsOn()     the words plans1 / friends1 (with plans1 also alliance1-7 are there: D2)
    plan.data                       the store, see "THE STORE" below
    plan.tab(), plan.part()         the tab shown, the Plan part shown; plan.setPart(name), plan.open(tab [, part])
    plan.barOpen(), plan.setBarOpen(on)
    plan.K                          servermenu's helpers: S, X, C, U, imgui, enqueue, ask (the squad panel), now, say,
                                    button, tooltip, dimText, colorText, wrapped, px, has, gap, G, setCfg, combo,
                                    pushColors, scaleWindow, openSheet(slot, 'gear' | 'stats' | 'food'), chatManager(),
                                    ally (squadally.lua). X has X.tab, X.fit, X.right, X.rowLabel, X.card / X.cardEnd,
                                    X.campSettings(camp, someonePulls, contentX), X.campPullKinds(camp, contentX, word)
                                    (what the puller pulls, with In list order / Page first), X.restAtCamp(adv), X.pullLevels(adv),
                                    X.campSetOrMove(camp), X.sendOrder(list), X.arrangeList(), X.listHead(),
                                    X.orderedMates(), X.recruitCardButtons(mate, slot), X.markCalling(slot), X.calling(mate),
                                    and X.openGambits(gid) ("/gambits show <gid>": a member's gid from almb). The squad
                                    panel's data: S.mates, S.camp, S.adv (S.adv.pull: Pull levels), X.caps.

Sending (each returns true, or false and the reason; nothing longer than 120 bytes is ever queued):
    plan.say(line [, key])          any command line as typed ('/say !squad alliance form', '/p pt2 stay', '/say !bots
                                    invite Name'); key: replaces a still-waiting line with the same key in its place
    plan.order(words [, who])       (1.83b, F13) an order: the direct command '!p [who ]words' (the addon packet with chan|1),
                                    its party chat line written into the log; '/p [who ]words' typed with the option "Say my
                                    orders in party chat" (orders_in_chat) (who: 'pt2', a Name, nil = everyone).
                                    plan.orderLine(words, who) -> the line, the /p chat line, direct
    plan.toggleTactic(t), plan.tacticOn(t)   (1.83b, F6) a tactic on / off, shown at once: answered by the server's alts at
                                    once, put back with a note after TACTIC_ANSWER s without it; a second click while the first
                                    still waits and goes back to the server's state sends neither
    plan.member(name, field, word)  a Members row edit: shown at once (plan.value), merged with this member's other edits
                                    still in the queue into '!squad plan member <Name> <field>=<word> ...' (split in two
                                    over 7 tokens or 120 bytes); dropped back to the server's value on alno. Fields and
                                    words: P 5.2.
    plan.edit(what, who, key, line, fields [, opts])   any other keyed edit (opts: { lost = s, lostWhy = fn }) with values shown at once: what = the alok word
                                    ('default', 'tactic', 'plan', 'role', 'inforce', 'fr', 'lineup'), who = the row's key
                                    (a row number, a tactic name, '-'), fields = { field = value shown until the answer }
    plan.ask(line)                  a read request (its answer is a refresh: it waits behind clicks)
    plan.every(id, seconds, line)   asks line when id was last asked more than seconds ago and nothing is queued (for a
                                    drawer that polls while it is shown, e.g. the Friends pages); -> whether it asked
    plan.value(what, who, field, stored)   the value to show: the one being sent, else stored
    plan.sending(what, who [, field])      a value of it is on its way (draw "sending")
    plan.refusal(what, who)         { why, field } of an alno in the last 5 s, else nil
    plan.word(field, stored), plan.stored(field, word)   almb numbers <-> command words (range, attack, pos, rest,
                                    wait, getup, gambit)

Widgets (all draw in the current window; ids must be unique in it):
    plan.tag(text [, color])        a small framed word ("bot", "down", "always")
    plan.rowSelect(label, id, selected)   a row's first cell that selects the whole row (a table row); -> clicked
    plan.table(id, columns, opts, body)   columns = { { 'Member', 90 }, ... } (widths at the usual size); opts =
                                    { height = 0 (the rest of the window), freeze = 1 (columns kept in view), scrollX }.
                                    body(T): T.row() starts a row, T.col() moves to the next cell (the first T.col()
                                    after T.row() is column 1). A fixed heading row; scrolls. Fallback without tables.
    plan.combo(id, current, items, width [, opts])   opts = { labels = { [item] = text }, help = { [item] = tip },
                                    greyed = { [item] = true or why } }: a greyed item is listed muted with its reason and
                                    cannot be picked; -> the item picked, or nil
    plan.confirm(label, id, width [, sure])   two clicks within 4 s ("Sure?" or sure on the second); -> true on the second
    plan.popupOn(id)                after a control: a click on it opens the pop-up id (anchored there)
    plan.popup(id, fn)              draws the pop-up id's body fn() while it is open
    plan.placeholder(text)          one muted line
================================================================

THE STORE (plan.data; numbers as numbers, text as text, '-' fields as nil unless said)
    plan        al: { formed, name, changed, names = { pt1, pt2, pt3 }, zone, calls, general, state ('o' one party, 'l'
                lined up, 'f' formed), out, lined, checks, camprow (true / false / nil: field 14) }   sum: alsum (the first
                eight). plan.campRowShown() (squadplan_parts.lua) is the one reader of camprow for the part and the bar
    plans       alp / alps / alpend: { list = { { name, shared, slots = {3}, saved, general, inUse } }, presets =
                { { n, name, names } }, count }   (replaced at alpend)
    code        alcode: { name, text } or { why };   imported: alimp { name or nil, at }
    check       alck / alckend: { lines = { { text, part, who } }, count }
    members     almb: byName[Name] = row, list (party, place order); row = { party, place, name, kind ('y' 'm' 'b'), gid,
                state, job, lvl, sub, slvl, gambit, range, attack, pos, rest, wait, getup, proles, roleBy, roles, flags }
                (settings as the line's raw text: plan.word(field, row[field]) gives the command word)
    sets        algs: [JOB] = { { num, name } }
    avail       alav: { { name, job, lvl, state, kind } }
    orders      aldw: list = { { id, label, kind, once, call, values = {...}, base } }, byId
    defaults    aldf: list (by n) = { { n, base, call, who, kind, id, value } }
    tactics     alt (+ alts altu altw alto): list = { { name, mask, about, pinned, state, who, use, on = { [n] = row },
                once = { [n] = 0/1 } } } with on rows as aldf's; byName
    chips       alin: { { ends, text, who, kind } }
    st, pt      alst, alpt (state for the orders bar; not drawn by the menu: rule 10)
    heal, healTank, music, supportNotes   (1.96) alhl: { { n, job, sub, whm, rdm, other, regen } } as the menu's words ('any', '55',
                '0' the Gambit's own, 'on'); alhn: { name, job, sub }; almu, almx: [party] = { song1-4, roll1-4 }; alsw: { { party, text } }
    performers  almp: [party] = { song = { name, name }, roll = { .. } }: its Bards and Corsairs ('*' after one that is not out)
    roles, rl   alr: { { role, who } };  alrl: [role] = { byJob, names }
    parties     [n] = { assist, place (alas), mark (alpm) }
    marks, markd, layouts, mates   alk, alkd ({ name, d, dir }), all, alx
    fill, getUp, getUpChosen, getUpOwn   alfill, algu, alge
    live        alm / alo / ald: { members, open, detail } (the release's live lines; the new menu draws none of it)
    friends     fr / frp / frk / frend: { list, byName, party, know, counts = { friends, party, know, requests }, page,
                pages, at }
]]

local P = {
    TABS = { 'Squad', 'Friends', 'Plan', 'Dualbox', 'Auto' },
    -- (1.96) Support: squadplan_support.lua, from a server with the word allysupport1 only (P.partsNow)
    PARTS = { 'Members', 'Defaults', 'Tactics', 'Marks', 'Roles', 'Support', 'Camp', 'Orders bar' },   -- (1.83c, F14: Orders bar, squadplan_orders.lua)
    PART_CAPS = { Support = 'allysupport1' },
    FILES = { 'squadplan_bar', 'squadplan_orders', 'squadplan_members', 'squadplan_roles', 'squadplan_support', 'squadplan_rows',
              'squadplan_parts', 'squadplan_squad', 'squadplan_friends' },
    -- the window on this path: first use 860 x 600; one minimum for every tab (1.83p, the owner: Members forced the window wider).
    -- 640 is the narrowest where nothing of any tab is cut off (test_squad_plan_width.lua); a wider table scrolls sideways
    SIZE = { 860, 600 },
    MIN_W = 640,
    BAR_BUTTON_W = 86,
    SEND_MAX = 120,      -- the longest line the client sends (P 1)
    EVERY_UI = 9,        -- s between asks for the plan while it is shown (P 3)
    UI_SLOWER = 2,       -- (1.83e) up to this many times longer while the plan's answers come back the same (open; closed: 1)
    EVERY_MEMBERS = 30,  -- s between asks for the members while Members or Roles is shown
    MEMBERS_AFTER_CLICK = 6, -- (1.89b, the owner's client test) one ask this long after a click: called members show Remove
                         -- soon, not up to 30 s later (only once: every answer is many chat lines, which delay combat)
    AFTER_CLICK = 60,    -- s after a click the orders bar keeps the plan current with nothing formed and nothing in force
    REFUSED_SHOWN = 5,   -- s a refusal is shown under its row
    INFLIGHT_LOST = 15,  -- s after which an edit that got no answer stops showing "sending"
    CONFIRM = 4,         -- s between the two clicks of plan.confirm
    EVERY_UI_CLOSED = 30,-- s between asks for the plan by the orders bar alone, with the menu closed
    ORDERS_AGAIN = 6,    -- s after which the catalogue of orders is asked again while it is still missing
};

local K = nil;
local tabs, parts, planBar, bars, options, listeners = {}, {}, nil, {}, {}, {};
P.loadErrors = {};

-- ---------------------------------------------------------------- the words
function P.on()
    return K ~= nil and K.X.caps ~= nil and K.X.caps.plans1 == true;
end

function P.friendsOn()
    return P.on() and K.X.caps.friends1 == true;
end

-- ---------------------------------------------------------------- the store
local function fresh()
    return { plan = nil, sum = nil, plans = { list = {}, presets = {}, count = 0 }, code = nil, imported = nil,
             check = { lines = {}, count = 0 }, members = { byName = {}, list = {} }, sets = {}, avail = {},
             orders = { list = {}, byId = {} }, defaults = { list = {} }, tactics = { list = {}, byName = {} },
             chips = {}, st = nil, pt = {}, roles = {}, rl = {}, parties = {}, marks = {}, markd = {}, layouts = {},
             heal = {}, healTank = nil, music = {}, performers = {}, supportNotes = {},
             mates = {}, fill = nil, getUp = nil, getUpChosen = nil, getUpOwn = {},
             live = { members = {}, open = {}, detail = {} },
             friends = { list = {}, byName = {}, party = {}, know = {}, counts = {}, page = 0, pages = 0, at = nil },
             options = {} };
end
P.data = fresh();

-- what arrived since the last end of each answer: a whole answer replaces (rows it did not name go), single rows merge
local seen, incoming = {}, {};
local function mark(family, key)
    seen[family] = seen[family] or {};
    seen[family][key] = true;
end
local function sweep(family)
    local got = seen[family] or {};
    seen[family] = {};
    return got;
end
-- a list that comes as one line or as continuations of the same name: the first line after the end of its answer starts it
local function listLine(name, rest)
    if incoming[name] == nil then incoming[name] = {}; P.data[name] = incoming[name]; end
    for item in rest:gmatch('[^,]+') do incoming[name][#incoming[name] + 1] = item; end
end

local function split(text)
    local f = {};
    for field in (text .. '|'):gmatch('([^|]*)|') do f[#f + 1] = field; end
    return f;
end

local function num(v) return tonumber(v); end
local function dash(v)
    if v == nil or v == '-' or v == '' then return nil; end
    return v;
end

local function sortMembers()
    local list = {};
    for _, row in pairs(P.data.members.byName) do list[#list + 1] = row; end
    table.sort(list, function(a, b)
        if a.party ~= b.party then return a.party < b.party; end
        if a.place ~= b.place then return a.place < b.place; end
        return a.name < b.name;
    end);
    P.data.members.list = list;
end

local function sortDefaults()
    local list = {};
    for _, row in pairs(P.data.defaults.byN or {}) do list[#list + 1] = row; end
    table.sort(list, function(a, b) return a.n < b.n; end);
    P.data.defaults.list = list;
end

local function tacticNamed(name)
    local T = P.data.tactics;
    local t = T.byName[name];
    if t == nil then
        t = { name = name, mask = 0, about = '', pinned = false, on = {}, once = {} };
        T.byName[name] = t;
        T.list[#T.list + 1] = t;
    end
    mark('tactics', name);
    return t;
end

-- -> the place it had in the list, or nil
local function dropTactic(name)
    local T = P.data.tactics;
    local place = nil;
    T.byName[name] = nil;
    for i = #T.list, 1, -1 do if T.list[i].name == name then table.remove(T.list, i); place = i; end end
    return place;
end

-- a row of aldf / alto: the call and, from plans1 on, who / kind / id / value at the end
local function orderRow(n, f, at)
    return { n = n, call = f[at] or '', who = dash(f[at + 1]), kind = dash(f[at + 2]), id = dash(f[at + 3]), value = dash(f[at + 4]) };
end

local function summary(f)
    local s = { formed = f[1] == '1', name = dash(f[2]), changed = f[3] == '1', names = { f[4], f[5], f[6] }, zone = num(f[7]),
                calls = (f[8] or ''):find('c', 1, true) ~= nil };
    s.general = f[9] == '1';
    s.state = dash(f[10]);
    s.out, s.lined, s.checks = num(f[11]), num(f[12]), num(f[13]);
    -- (S4) field 14, the plan's tick "Show the camp row on the orders bar": 1 / 0, '-' or absent = the plan never said
    if f[14] == '1' then s.camprow = true; elseif f[14] == '0' then s.camprow = false; end
    return s;
end

local function told(what, n)
    for _, fn in ipairs(listeners) do pcall(fn, what, n); end
end

-- the lists a whole plan ui answer replaces, and where each is kept: a list the answer had no line for is empty after it
local UI_LISTS = { 'chips', 'roles', 'avail', 'marks', 'markd', 'layouts', 'mates', 'rl', 'parties', 'getUpOwn', 'pt',
                   'liveMembers', 'liveOpen', 'detail', 'heal', 'music', 'performers', 'supportNotes' };
local SUPPORT_LISTS = { 'heal', 'music', 'performers', 'supportNotes' };   -- (1.96: a support edit's answer says all of them again)
local function place(name, list)
    local D = P.data;
    if name == 'liveMembers' then D.live.members = list;
    elseif name == 'liveOpen' then D.live.open = list;
    elseif name == 'detail' then D.live.detail = list;
    else D[name] = list; end
end

-- rows of a list that a whole answer replaces: the first row after the end of the last answer starts it afresh
local function row(name, value)
    if incoming[name] == nil then incoming[name] = {}; place(name, incoming[name]); end
    local list = incoming[name];
    list[#list + 1] = value;
end

-- the same, keyed (a party's heading, a member's detail): the entry for key, made when new
local function keyed(name, key)
    if incoming[name] == nil then incoming[name] = {}; place(name, incoming[name]); end
    incoming[name][key] = incoming[name][key] or {};
    return incoming[name][key];
end

-- the end of a whole plan ui answer: rows the answer did not name go
local function endUi()
    local D = P.data;
    local got = sweep('defaults');
    for n in pairs(D.defaults.byN or {}) do if not got[n] then D.defaults.byN[n] = nil; end end
    sortDefaults();
    got = sweep('tactics');
    for i = #D.tactics.list, 1, -1 do
        local name = D.tactics.list[i].name;
        if not got[name] then dropTactic(name); end
    end
    for _, name in ipairs(UI_LISTS) do
        if incoming[name] == nil then place(name, {}); end
        incoming[name] = nil;
    end
    if not incoming.st then D.st = nil; end
    incoming.st = nil;
    if not incoming.healTank then D.healTank = nil; end
    incoming.healTank = nil;
end

-- ---------------------------------------------------------------- edits on their way (shown at once, P 7)
-- pending[what][who][field] = { value, at }; queued[key] = { what, who, fieldSet, list } while its line waits in the queue;
-- inflight = the edits sent, oldest first, until their alok / alno
local pending, queued, inflight, refusals = {}, {}, {}, {};

local function setPending(what, who, field, value)
    pending[what] = pending[what] or {};
    pending[what][who] = pending[what][who] or {};
    pending[what][who][field] = { value = value, at = K.now() };
end

-- (a field changed again while the first change was on its way keeps showing the newer value: its edit still waits)
local function clearPending(what, who, fields)
    local p = pending[what] and pending[what][who];
    if p == nil then return; end
    local waiting = {};
    for _, q in pairs(queued) do
        if q.what == what and q.who == who then for field in pairs(q.fieldSet) do waiting[field] = true; end end
    end
    for field in pairs(fields or p) do if not waiting[field] then p[field] = nil; end end
    if next(p) == nil then pending[what][who] = nil; end
end

local function inQueue(key)
    for _, item in ipairs(K.S.queue) do if item.key == key then return true; end end
    return false;
end

-- once a frame: an edit whose line has left the queue is on its way; one that got no answer for long is forgotten
local function watchSent(t)
    -- (a split member edit's first line before its second: the answers come in that order)
    for pass = 1, 2 do
        for key, q in pairs(queued) do
            if (pass == 1) == (not q.isExtra) and not inQueue(key) then
                queued[key] = nil;
                inflight[#inflight + 1] = { what = q.what, who = q.who, fields = q.fieldSet, line = q.line, at = t, lost = q.lost,
                                            lostWhy = q.lostWhy };
            end
        end
    end
    -- (feedback round 1) an edit may wait less for its answer (lost: a tactic switched, answered at once by alts); lostWhy(e)
    -- says why it was not done, shown as a refusal
    for i = #inflight, 1, -1 do
        local e = inflight[i];
        if e.lost ~= nil and t - e.at > e.lost then
            table.remove(inflight, i);
            local why = e.lostWhy and e.lostWhy(e) or nil;
            clearPending(e.what, e.who, e.fields);
            if why then refusals[e.what .. ':' .. tostring(e.who)] = { why = why, at = K.now() }; end
            P.version = (P.version or 0) + 1;
            P.uiDue = true;
        end
    end
    while #inflight > 0 and t - inflight[1].at > P.INFLIGHT_LOST do
        local e = table.remove(inflight, 1);
        clearPending(e.what, e.who, e.fields);
        -- (fix round 2) what the lost edit showed is drawn again from the store, and the plan is asked once
        P.version = (P.version or 0) + 1;
        P.uiDue = true;
    end
end

-- the edit an answer is for: the one the line names (its row or member, and for a member the field), else the oldest of
-- that kind (a line that names nothing)
local function sameWho(a, b) return tostring(a):lower() == tostring(b):lower(); end
local function answered(what, who, field)
    if who ~= nil then
        for pass = 1, 2 do
            for i, e in ipairs(inflight) do
                if e.what == what and sameWho(e.who, who) and (pass == 2 or field == nil or (e.fields and e.fields[field])) then
                    table.remove(inflight, i);
                    return e;
                end
            end
        end
        return nil;
    end
    for i, e in ipairs(inflight) do
        if e.what == what then
            table.remove(inflight, i);
            return e;
        end
    end
    return nil;
end

function P.value(what, who, field, stored)
    local p = pending[what] and pending[what][who] and pending[what][who][field];
    if p then return p.value; end
    return stored;
end

function P.sending(what, who, field)
    local p = pending[what] and pending[what][who];
    if p == nil then return false; end
    if field then return p[field] ~= nil; end
    return next(p) ~= nil;
end

function P.refusal(what, who)
    local r = refusals[what .. ':' .. tostring(who)];
    if r and K.now() - r.at < P.REFUSED_SHOWN then return r; end
    return nil;
end

-- ---------------------------------------------------------------- the lines
local H = {};

H.al = function(f)
    P.data.plan = summary(f);
    P.answerAsked = table.remove(P.uiAsks, 1);
    -- (a ui answer that was cut off, no alend: its lists must not run on into this one)
    for _, name in ipairs(UI_LISTS) do incoming[name] = nil; end
    incoming.st, incoming.healTank = nil, nil;
    -- (a plan ui answer starts with it: what its rows name is counted from here; the server says a command's lines together)
    seen.defaults, seen.tactics = {}, {};
    return 'plan';
end
H.alsum = function(f) P.data.sum = summary(f); end
H.alp = function(f)
    local row = { name = f[1], shared = f[2] == '1', slots = { num(f[3]) or 0, num(f[4]) or 0, num(f[5]) or 0 },
                  saved = num(f[6]), general = f[7] == '1', inUse = f[8] == '1' };
    -- (the server ends every list with alpend, also after a plan bar edit; an ask of the list starts it afresh)
    incoming.plans = incoming.plans or {};
    incoming.plans[#incoming.plans + 1] = row;
end
H.alps = function(f)
    incoming.presets = incoming.presets or {};
    local names = {};
    for name in (f[3] or ''):gmatch('[^,]+') do names[#names + 1] = name; end
    incoming.presets[#incoming.presets + 1] = { n = num(f[1]), name = f[2], names = names };
end
H.alpend = function(f)
    local D = P.data;
    D.plans = { list = incoming.plans or {}, presets = incoming.presets or {}, count = num(f[1]) or 0, at = K.now() };
    incoming.plans, incoming.presets = nil, nil;
    return 'plans', D.plans.count;
end
H.alcode = function(f, rest)
    local i, n, text = rest:match('^(%d+)|(%d+)|(.*)$');
    i, n = num(i), num(n);
    if not i then return; end
    if n == 0 then P.data.code = { why = text ~= '' and text or 'no share code' }; return 'code'; end
    if i == 1 or incoming.code == nil then incoming.code = { parts = {}, total = n }; end
    incoming.code.parts[i] = text;
    if i == n then
        local whole = {};
        for at = 1, n do whole[#whole + 1] = incoming.code.parts[at] or ''; end
        P.data.code = { text = table.concat(whole) };
        incoming.code = nil;
        return 'code';
    end
end
H.alimp = function(f) P.data.imported = { name = dash(f[1]), at = K.now() }; return 'import'; end
H.alck = function(f)
    incoming.check = incoming.check or {};
    incoming.check[#incoming.check + 1] = { text = f[1] or '', part = dash(f[2]), who = dash(f[3]) };
end
H.alckend = function(f)
    P.data.check = { lines = incoming.check or {}, count = num(f[1]) or 0, at = K.now() };
    incoming.check = nil;
    return 'check', P.data.check.count;
end

H.almb = function(f)
    if #f < 20 then return; end
    local name = f[3];
    local chosen, byJob = (f[18] or ''):match('^([^/]*)/?(.*)$');
    local r = { party = num(f[1]) or 1, place = num(f[2]) or 0, name = name, kind = f[4], gid = num(f[5]), state = f[6],
                job = dash(f[7]), lvl = num(f[8]) or 0, sub = dash(f[9]), slvl = num(f[10]) or 0, gambit = dash(f[11]),
                range = dash(f[12]), attack = dash(f[13]), pos = dash(f[14]), rest = dash(f[15]), wait = dash(f[16]),
                getup = f[17], proles = dash(chosen), roleBy = dash(byJob), roles = dash(f[19]), flags = dash(f[20]),
                -- (server fix round) the last field: where it is: out, leaving, coming, wait-mount / -town / -venture, home,
                -- cannot:<why>; an older server: nil
                where = dash(f[21]) };
    P.data.members.byName[name] = r;
    -- (1.86, round 4) a member's Position is a row of the Defaults there: its field is always "-"
    if r.attack ~= nil and r.kind ~= 'y' then P.data.noPos = r.pos == nil; end
    -- (fix round 3) a row of a FULL members answer (opened by almbs, or by the menu's own ask on a server without almbs) goes
    -- into it; a single pushed row only updates in place
    if incoming.members then incoming.members[name] = true; end
    P.lastNamed = name;   -- (the setter answers the member's almb, then alok|member: the alok is this member's)
    sortMembers();
end
-- a bot player's own jobs with levels ("WAR75,WHM40" or "WAR:75,WHM:40"; continuation lines of the same name add to it):
-- the job pop-up offers only these (P.botJobs); a server that does not send them leaves every job offered
function P.readBotJobs(name, text, more)
    if not name or name == '' then return; end
    P.data.botJobs = P.data.botJobs or {};
    local list = (more and P.data.botJobs[name]) or {};
    local at = {};
    for i, j in ipairs(list) do at[j.job] = i; end
    for job, lvl in tostring(text or ''):gmatch('(%u%u%u):?(%d+)') do
        if at[job] then list[at[job]].lvl = tonumber(lvl);
        else list[#list + 1] = { job = job, lvl = tonumber(lvl) }; at[job] = #list; end
    end
    P.data.botJobs[name] = list;
end
-- (servermenu 1.82g, server glue) almj|<Name>|<sub jobs unlocked 1/0>|<part>/<parts>|<JOB><lvl>,... (highest first, at most 9 a line): a bot player's own
-- jobs, sent after its almb row while it is out; part 1 starts the list afresh
H.almj = function(f)
    local name = f[1];
    if not name or name == '' then return; end
    local part = tonumber((f[3] or ''):match('^(%d+)/')) or 1;
    P.readBotJobs(name, f[4], part > 1);
    P.data.botSubs = P.data.botSubs or {};
    P.data.botSubs[name] = f[2] ~= '0';
end

H.algs = function(f)
    local job = f[1];
    if not job then return; end
    incoming.sets = incoming.sets or {};
    incoming.sets[job] = incoming.sets[job] or {};
    local list = incoming.sets[job];
    list[#list + 1] = { num = num(f[2]), name = f[3] or '' };
    P.data.sets[job] = list;
end
H.alav = function(f)
    row('avail', { name = f[1], job = dash(f[2]), lvl = num(f[3]) or 0, state = num(f[4]) or 0, kind = f[5] });
end

H.aldw = function(f)
    incoming.orders = incoming.orders or { list = {}, byId = {} };
    local values = {};
    for v in (f[6] or ''):gmatch('[^,]+') do if v ~= '-' then values[#values + 1] = v; end end
    local o = { id = f[1], label = f[2], kind = dash(f[3]), once = f[4] == '1', call = f[5] or '', values = values, base = f[7] == '1' };
    -- (server fix round) |<off>|<row>: off 1 = the call takes " off", 0 = it does not, - = it has values; row 1 = may be a
    -- Defaults row, 0 = tactic rows and orders only. An older server: nil (the menu's own guess)
    if f[8] == '1' then o.off = true; elseif f[8] == '0' then o.off = false; end
    if f[9] == '1' then o.row = true; elseif f[9] == '0' then o.row = false; end
    -- (feedback round 1, F12) |<who>: the who the order takes: all (everyone, a party, a role, a job, a member), member (a
    -- member's name, or none), none (no who). An older server: all
    o.who = (f[10] == 'member' or f[10] == 'none') and f[10] or 'all';
    if o.id == 'here' then o.label = 'Position here'; end   -- (1.84: one name, also where an older server says Hold here)
    incoming.orders.list[#incoming.orders.list + 1] = o;
    incoming.orders.byId[o.id] = o;
end
H.aldf = function(f)
    local n = num(f[1]);
    if not n then return; end
    local r = orderRow(n, f, 3);
    r.base = f[2] == '1';
    r.dead = f[8] == '1';   -- (1.83r) the row does nothing (a bring row of an older plan)
    P.data.defaults.byN = P.data.defaults.byN or {};
    P.data.defaults.byN[n] = r;
    mark('defaults', n);
    sortDefaults();
end
H.alt = function(f)
    local name = f[1];
    if not name or name == '' then return; end
    local place = dropTactic(name);   -- (its other lines follow: a tactic is whole after its lines)
    local t = tacticNamed(name);
    -- (2026-12-17, the owner: the bar's tactic buttons swapped places now and then) heard again, it keeps its place: it went to
    -- the end of the list at every refresh
    local list = P.data.tactics.list;
    if place and place < #list then table.insert(list, place, table.remove(list)); end
    t.mask, t.about, t.pinned = num(f[2]) or 0, f[3] or '', f[4] == '1';
end
H.alts = function(f)
    local t = tacticNamed(f[1] or '');
    t.state, t.who = f[2], dash(f[3]);
    -- (feedback round 1, F6) the server says a tactic's new state at once: the menu's switch of it is answered when the state is
    -- the one it showed (an alts of an older ask, with the state before, answers nothing)
    local p = pending.tacticstate and pending.tacticstate[t.name] and pending.tacticstate[t.name].state;
    if p and (p.value == 'off') == (t.state == 'off') then
        local e = answered('tacticstate', t.name);
        if e then clearPending(e.what, e.who, e.fields); end
    end
end
H.altu = function(f)
    tacticNamed(f[1] or '').use = { inRows = num(f[2]), notRows = num(f[3]), members = num(f[4]) };
end
H.alto = function(f)
    local n = num(f[3]);
    if not n or f[2] ~= 'on' then return; end
    local r = orderRow(n, f, 4);
    -- (feedback round 1, F5) the last field: 1 a standing value, 0 happens once (made in its place); an older server: nil
    if f[9] == '1' then r.standing = true; elseif f[9] == '0' then r.standing = false; end
    tacticNamed(f[1] or '').on[n] = r;
end
H.altw = function(f)
    local n = num(f[2]);
    if n then tacticNamed(f[1] or '').once[n] = num(f[3]); end
end
H.alin = function(f)
    -- (servermenu 1.95) a fifth field "kill": an attack order on the primary target, one chip for the two (its end ends both)
    row('chips', { ends = f[1], text = f[2] or '', who = dash(f[3]), kind = dash(f[4]), both = f[5] == 'kill' or nil });
end
H.alst = function(f)
    incoming.st = true;
    P.data.st = { main = dash(f[1]), alive = num(f[2]), tanks = num(f[3]), adds = num(f[4]), kill = dash(f[5]) };
end
H.alpt = function(f)
    local n = num(f[1]);
    if not (n and n >= 1 and n <= 3 and #f >= 12) then return; end
    local pt = keyed('pt', n);
    for k, v in pairs({ out = num(f[2]) or 0, down = num(f[3]) or 0, low = num(f[4]) or 100, mp = num(f[5]), melee = num(f[6]) or 0,
                     magic = num(f[7]) or 0, sleepers = num(f[8]) or 0, asleep = num(f[9]) or 0, placed = num(f[10]) or 0,
                     light = f[11], ready = table.concat(f, '|', 12) }) do pt[k] = v; end
end
-- (1.96, alliance_support.lua) Plan > Support
H.alhl = function(f)
    local n = num(f[1]);
    if not n or #f < 7 then return; end
    row('heal', { n = n, job = dash(f[2]) or 'any', sub = dash(f[3]) or 'any', whm = tostring(num(f[4]) or 0), rdm = tostring(num(f[5]) or 0),
                  other = tostring(num(f[6]) or 0), regen = f[7] == '1' and 'on' or 'off' });
end
H.alhn = function(f)
    incoming.healTank = true;
    P.data.healTank = { name = f[1] or '?', job = dash(f[2]), sub = dash(f[3]) };
end
H.almu = function(f)
    local n = num(f[1]);
    if not (n and n >= 1 and n <= 3) then return; end
    local m = keyed('music', n);
    m.song1, m.song2, m.roll1, m.roll2 = dash(f[2]), dash(f[3]), dash(f[4]), dash(f[5]);
end
H.almx = function(f)
    local n = num(f[1]);
    if not (n and n >= 1 and n <= 3) then return; end
    local m = keyed('music', n);
    m.song3, m.song4, m.roll3, m.roll4 = dash(f[2]), dash(f[3]), dash(f[4]), dash(f[5]);
end
H.almp = function(f)
    local n = num(f[1]);
    if not (n and n >= 1 and n <= 3 and (f[2] == 'song' or f[2] == 'roll')) then return; end
    keyed('performers', n)[f[2]] = { dash(f[3]), dash(f[4]) };
end
H.alsw = function(f) row('supportNotes', { party = num(f[1]) or 0, text = f[2] or '' }); end
H.alr = function(f) row('roles', { role = f[1], who = f[2] or '' }); end
H.alrl = function(f, rest)
    local role, by, more, who = rest:match('^(%a+)|([jn])(%+?)|(.*)$');
    if not role then return; end
    local r = keyed('rl', role);
    if more == '' then r.byJob, r.names = by == 'j', {}; end
    r.names = r.names or {};
    for name in who:gmatch('[^,]+') do r.names[#r.names + 1] = name; end
end
H.alas = function(f)
    local n = num(f[1]);
    if not (n and n >= 1 and n <= 3) then return; end
    local pt = keyed('parties', n);
    pt.assist, pt.place = f[2], dash(f[3]);
end
H.alpm = function(f)
    local n = num(f[1]);
    if not (n and n >= 1 and n <= 3) then return; end
    local pt = keyed('parties', n);
    pt.mark = dash(f[2]);
    -- (feedback round 1, F7) 1 while a member of the party stands at it (a hold), 0 when the party follows you
    pt.held = f[3] == '1';
end
H.alk = function(f, rest) listLine('marks', rest); end
H.all = function(f, rest) listLine('layouts', rest); end
H.alx = function(f, rest) listLine('mates', rest); end
H.alkd = function(f, rest)
    for name, d, dir in rest:gmatch('([^:,]+):(%d+):([^,]*)') do row('markd', { name = name, d = num(d), dir = dir }); end
end
H.alfill = function(f) P.data.fill = f[1]; end
H.algu = function(f) P.data.getUp, P.data.getUpChosen = f[1], (f[2] == nil and nil) or f[2] == '1'; end
H.alge = function(f, rest)
    if incoming.getUpOwn == nil then incoming.getUpOwn = {}; place('getUpOwn', incoming.getUpOwn); end
    for name, mode in rest:gmatch('([^:,]+):(%a+)') do incoming.getUpOwn[name] = mode; end
end
H.alm = function(f)
    row('liveMembers', { party = num(f[1]), place = num(f[2]), name = f[3], job = dash(f[4]), lvl = num(f[5]), sub = dash(f[6]),
                         state = num(f[7]), hpp = num(f[8]), mpp = num(f[9]), tp = num(f[10]), need = dash(f[11]) });
end
H.alo = function(f) row('liveOpen', { party = num(f[1]), place = num(f[2]), need = f[3] }); end
H.ald = function(f)
    local d = keyed('detail', f[1]);
    d.roles, d.tactics, d.calls = f[2], f[3], f[4];
end
H.alend = function(f)
    endUi();
    return 'ui', num(f[1]);
end

-- almbs|<n>: a full members answer begins (the answer to ui members, or the server's push after a line-up edit); one left
-- open before (cut off) is thrown away, never merged
H.almbs = function(f) incoming.members = {}; end

-- alok|<what>|<lines>: the edit (or a NEW request's rows) is done
H.alok = function(f)
    local what, n = f[1], num(f[2]) or 0;
    local D = P.data;
    -- (1.83d) the answer of !squad plan check call: alok|call|1|<standing 1/0>|<kind or ->
    if what == 'call' then D.callCheck = { ok = true, standing = f[3] == '1', kind = dash(f[4]), at = K.now() }; end
    -- (1.83d, review) alok|tactic answers a pin (tacticpin) as well as another edit of a tactic: the oldest of the two on its way
    if what == 'tactic' then
        for _, e in ipairs(inflight) do
            if e.what == 'tactic' or e.what == 'tacticpin' then what = e.what; break; end
        end
    end
    if what == 'members' then
        -- (a members answer with no collection open: nothing to replace by; its rows updated in place)
        local got = incoming.members;
        if got then for name in pairs(D.members.byName) do if not got[name] then D.members.byName[name] = nil; end end end
        sortMembers();
        if incoming.sets then D.sets = incoming.sets; end
        incoming.sets = nil;
        if incoming.avail then incoming.avail = nil; else D.avail = {}; end
    elseif what == 'orders' then
        if incoming.orders then D.orders = incoming.orders; end
        incoming.orders = nil;
    elseif what == 'default' then
        local got = sweep('defaults');
        for k in pairs(D.defaults.byN or {}) do if not got[k] then D.defaults.byN[k] = nil; end end
        sortDefaults();
    elseif what == 'turn' then
        -- (server glue) a turn-order edit answers every alr and alrl line, then alok|turn: they are the whole lists
        if incoming.roles == nil then D.roles = {}; end
        if incoming.rl == nil then D.rl = {}; end
        incoming.roles, incoming.rl = nil, nil;
    elseif what == 'support' then
        -- (1.96) its answer names every row, party and note again
        for _, name in ipairs(SUPPORT_LISTS) do
            if incoming[name] == nil then place(name, {}); end
            incoming[name] = nil;
        end
        if not incoming.healTank then D.healTank = nil; end
        incoming.healTank = nil;
    elseif what == 'inforce' then
        if incoming.chips == nil then D.chips = {}; end
        incoming.chips = nil;
    end
    if what == 'members' then incoming.members = nil; end
    local e = nil;
    local named = (what == 'member' or what == 'role') and P.lastNamed or nil;
    P.lastNamed = nil;
    -- (named: that member's edit, or none: fix round 3, an answer naming a member with nothing in flight (typed in chat, or
    -- after the timeout) changes no pending state; the oldest only when it names no member at all)
    if named ~= nil then e = answered(what, named); else e = answered(what, nil); end
    -- (alok|tactic|0 answers a delete; fix round 2: a tactic is dropped only when the edit this answers IS its delete; another
    -- 0, from a delete typed in chat or a lost answer, asks the plan again and drops nothing by guess)
    if what == 'tactic' and n == 0 then
        local del = e and e.line and tostring(e.line):match('^/say !squad plan tactic (%S+) delete$');
        if del and sameWho(del, e.who) then dropTactic(e.who); else P.uiDue = true; end
    end
    if e then clearPending(e.what, e.who, e.fields); end
    return what, n;
end

-- alno|<what>|<member or ->|<field or ->|<why>: refused; the value shown goes back to the server's
H.alno = function(f)
    local what, who, field, why = f[1], dash(f[2]), dash(f[3]), f[4] or '';
    -- (1.83c) a refused tactic switch is answered alno|tactic|<name>|-|<why>, as a refused edit of the tactic is: it is the
    -- answer of the oldest of the two on its way for that tactic
    local looseTactic = false;
    if what == 'tactic' and field == 'pin' then
        -- (1.83d, review) a refused pin: alno|tactic|-|pin|<why>, the oldest pin on its way
        what = 'tacticpin';
    elseif what == 'tactic' and who ~= nil then
        -- (review) a switch of that tactic on its way takes it; else another edit of the tactic; else nothing ends (a note)
        local found = nil;
        for _, e in ipairs(inflight) do
            if e.what == 'tacticstate' and sameWho(e.who, who) then found = 'tacticstate'; break; end
        end
        if found == nil then
            for _, e in ipairs(inflight) do if e.what == 'tactic' and sameWho(e.who, who) then found = 'tactic'; break; end end
        end
        if found then what = found; else looseTactic = true; end
    end
    if looseTactic then
        refusals['tacticstate:' .. tostring(who)] = { why = why, at = K.now() };
        for _, fn in ipairs(listeners) do pcall(fn, 'no', 'tactic'); end
        return;
    end
    -- (a member edit refused for one field of several: that field goes back; the edit waits for its alok, which follows
    -- when another field was done)
    if (what == 'member' or what == 'role') and who ~= nil and field ~= nil then
        for _, e in ipairs(inflight) do
            if e.what == what and sameWho(e.who, who) and e.fields and e.fields[field] then
                local others = false;
                for k in pairs(e.fields) do if k ~= field then others = true; end end
                if others then
                    clearPending(what, e.who, { [field] = true });
                    e.fields[field] = nil;
                    refusals[what .. ':' .. tostring(e.who)] = { why = why, field = field, at = K.now() };
                    P.lastNamed = e.who;
                    for _, fn in ipairs(listeners) do pcall(fn, 'no', what); end
                    return;
                end
            end
        end
    end
    if what == 'call' then P.data.callCheck = { ok = false, why = why, at = K.now() }; end   -- (1.83d: the check of an order)
    local e = answered(what, who, field);   -- (fix round 3: naming a member with nothing in flight, no other edit ends)
    if e then
        clearPending(e.what, e.who, e.fields);
        who = who or e.who;
    elseif who then
        clearPending(what, who, nil);
    end
    refusals[what .. ':' .. tostring(who)] = { why = why, field = field, at = K.now() };
    if what == 'member' or what == 'role' then P.lastNamed = who; end
    for _, fn in ipairs(listeners) do pcall(fn, 'no', what); end
end

-- (server glue) the Squad options' states, in the !squad panel answer and after their own commands: town|<0 come in, 1 wait
-- outside, 2 never chosen>, mount|<0 ride along, 1 wait>, chat|<0 off, 1 on>; town, mount: 3 no choice (realistic travel)
H.town = function(f) P.data.options.town = num(f[1]); end
H.mount = function(f) P.data.options.mount = num(f[1]); end
H.chat = function(f) P.data.options.chat = num(f[1]); end
-- frset|<invites 1/0>|<supplies free|stocked|default>|<loot lot|pass|timer>|<supplies in force free|stocked>: the Friends
-- tab's switches, with page 1 of the friends panel and after !bots invites / !bots supplies / !botloot
H.frset = function(f)
    P.data.friends.set = { invites = f[1] == '1', supplies = dash(f[2]), loot = dash(f[3]), suppliesNow = dash(f[4]) };
end

-- friends (P 4.6)
H.fr = function(f)
    incoming.friends = incoming.friends or {};
    local r = { id = num(f[1]), name = f[2], job = dash(f[3]), lvl = num(f[4]) or 0, sub = dash(f[5]), slvl = num(f[6]) or 0,
                zone = num(f[7]), doing = f[8], doingText = f[9] or '', points = num(f[10]) or 0, word = f[11], state = f[12],
                -- (feedback round 1, F3) the party of yours it stands in, 1-3, 0 none (an older server: nil)
                party = num(f[13]) };
    incoming.friends[#incoming.friends + 1] = r;
end
H.frp = function(f)
    incoming.frParty = incoming.frParty or {};
    incoming.frParty[#incoming.frParty + 1] = { id = num(f[1]), name = f[2], job = dash(f[3]), lvl = num(f[4]) or 0, sub = dash(f[5]),
                                                slvl = num(f[6]) or 0, party = num(f[7]) or 1 };
end
H.frk = function(f)
    incoming.frKnow = incoming.frKnow or {};
    incoming.frKnow[#incoming.frKnow + 1] = { id = num(f[1]), name = f[2], job = dash(f[3]), lvl = num(f[4]) or 0, points = num(f[5]) or 0 };
end
H.frend = function(f)
    local F = P.data.friends;
    local page = num(f[5]) or 1;
    local rows = incoming.friends or {};
    if page <= 1 then
        F.list, F.byName = {}, {};
        F.party, F.know = incoming.frParty or {}, incoming.frKnow or {};
    end
    for _, r in ipairs(rows) do
        if F.byName[r.name] == nil then F.list[#F.list + 1] = r; end
        F.byName[r.name] = r;
    end
    F.counts = { friends = num(f[1]) or 0, party = num(f[2]) or 0, know = num(f[3]) or 0, requests = num(f[4]) or 0 };
    F.page, F.pages, F.at = page, num(f[6]) or 1, K.now();
    incoming.friends, incoming.frParty, incoming.frKnow = nil, nil, nil;
    return 'friends', #rows;
end

-- every protocol line goes through here first (servermenu onLine). -> true when it was one of the plan's. Without plans1
-- nothing is read or kept.
-- (1.83e) the plan's answers, compared whole: the same answer again means nothing changed since, and the next ask can wait
-- longer (P.uiQuiet: how many came back the same in a row; a click, a zone change or a different answer starts again)
local uiSig, uiLastSig = nil, nil;
P.uiQuiet = 0;
local function watchUi(key, payload)
    if key == 'al' then uiSig = {}; end
    if uiSig == nil then return; end
    uiSig[#uiSig + 1] = payload;
    if key == 'alend' then
        local sig = table.concat(uiSig, '\n');
        P.uiQuiet = (sig == uiLastSig) and (P.uiQuiet + 1) or 0;
        uiLastSig, uiSig = sig, nil;
    end
end

function P.line(payload)
    if not P.on() then return false; end
    local key, rest = payload:match('^(%l+)|(.*)$');
    if key then watchUi(key, payload); end
    local h = key and H[key];
    if h == nil then return false; end
    local f = split(rest);
    P.version = (P.version or 0) + 1;   -- (what is drawn from the store may be cached until this changes)
    local ok, what, n = pcall(h, f, rest);
    if not ok then P.lineError = { line = payload, err = tostring(what) }; return true; end   -- (kept for a look; the menu goes on)
    if what then told(what, n); end
    return true;
end

-- ---------------------------------------------------------------- sending
local function fits(line)
    if #line > P.SEND_MAX then
        return false, string.format('the command is %d bytes, more than one chat line holds (%d)', #line, P.SEND_MAX);
    end
    return true;
end

function P.say(line, key)
    local ok, why = fits(line);
    if not ok then return false, why; end
    K.enqueue(line, 0, nil, key);
    P.lastClick = K.now();
    return true;
end

-- (feedback round 1, F13) every order the menu and the orders bar give goes through here. It leaves as the direct command
-- "!p [who ]words" (the addon packet once the server said chan|1; typed as /say !p before that), and the party chat line it
-- stands for is written into the chat log here, so the chat words are still seen. The option "Say my orders in party chat"
-- (orders_in_chat) types the /p line instead. -> the line to queue, the /p chat line, and whether it is the direct form
P.ORDERS_IN_CHAT = 'orders_in_chat';
function P.ordersInChat() return K.S.cfg[P.ORDERS_IN_CHAT] == 'true'; end
function P.orderLine(words, who)
    words = tostring(words or '');
    local lead = (who and who ~= '') and (tostring(who) .. ' ') or '';
    local chat = string.format('/p %s%s', lead, words);
    -- (1.83c) the server's !p takes "2hr" as /p does (one party and an alliance, with and without a who): no exception
    if P.ordersInChat() then return chat, chat, false; end
    return string.format('/say !p %s%s', lead, words), chat, true;
end
function P.echo(chat)
    if K.say then K.say('(order) ' .. tostring(chat)); end
end
-- (1.83c) fn(item) runs when the queued line leaves (squadplan's lines only): the queue item of key, else the last one queued
-- with this command
function P.onLeave(key, command, fn)
    for i = #K.S.queue, 1, -1 do
        local item = K.S.queue[i];
        if (key ~= nil and item.key == key) or (key == nil and item.command == command) then
            local before = item.onLeave;
            item.onLeave = function(it)
                if before then local r = before(it); if r ~= nil then return r; end end
                return fn(it);
            end;
            return true;
        end
    end
    return false;
end
-- (1.83c, review) the chat words are written into the log when the order leaves, not when it is queued (a click taken back
-- before it left writes nothing)
function P.order(words, who, key)
    local line, chat, direct = P.orderLine(words, who);
    local ok, why = P.say(line, key);
    if ok and direct then P.onLeave(key, line, function() P.echo(chat); end); end
    return ok, why;
end

-- ---------------------------------------------------------------- a tactic on or off (feedback round 1, F6)
-- shown at once: the state being sent until the server's alts says it (at once), else back after TACTIC_ANSWER s with a note.
-- A second click while the first still waits in the queue and that goes back to the server's state sends neither.
P.TACTIC_ANSWER = 5;
function P.tacticOn(t)
    if t == nil then return false; end
    local st = P.value('tacticstate', t.name, 'state', t.state);
    if st ~= nil then return st ~= 'off'; end
    return (t.mask or 0) > 0;
end
local function storedOn(t)
    if t.state ~= nil then return t.state ~= 'off'; end
    return (t.mask or 0) > 0;
end
function P.unqueue(key)
    for i = #K.S.queue, 1, -1 do if K.S.queue[i].key == key then table.remove(K.S.queue, i); end end
    queued[key] = nil;
end
-- -> true when sent (or a waiting click taken back), false and why
function P.toggleTactic(t)
    local on = not P.tacticOn(t);
    local key = 'tacticstate:' .. t.name;
    watchSent(K.now());
    if queued[key] ~= nil and inQueue(key) and on == storedOn(t) then
        if K.X.clicked then K.X.clicked(); end
        P.unqueue(key);
        clearPending('tacticstate', t.name, nil);
        P.version = (P.version or 0) + 1;
        return true;
    end
    local line, chat, direct = P.orderLine(string.format(on and 'tactic %s' or 'tactic %s off', t.name), nil);
    local ok, why = P.edit('tacticstate', t.name, key, line, { state = on and 'all' or 'off' }, {
        leave = direct and function() P.echo(chat); end or nil,
        lost = P.TACTIC_ANSWER,
        lostWhy = function()
            local now = P.data.tactics.byName[t.name];
            if now ~= nil and storedOn(now) == on then return nil; end
            return string.format('Could not turn it %s (the reason is in the chat log).', on and 'on' or 'off');
        end });
    return ok, why;
end

-- (1.83c, review) when each plan ask left, oldest first: an answer (al ...) is the answer of the oldest one; P.answerAsked is when
-- the ask of the last answer that came left (nil: not one of the menu's asks)
P.uiAsks = {};
function P.ask(line)
    local ok, why = fits(line);
    if not ok then return false, why; end
    -- (a whole answer is coming: what earlier single lines named does not count in it)
    -- (a server without almbs: the menu's own ask opens the collection; almbs, when it comes, opens it afresh)
    if line == '/say !squad plan ui members' then incoming.members = {}; end
    if line == '/say !squad plan ui plans' then incoming.plans, incoming.presets = {}, {}; end
    K.enqueue(line, 0);
    if line == '/say !squad plan ui' then
        -- (2026-12-18) asked as "ui same <n>": the parts that are the same as in the answer the menu holds come as one line
        -- (P.expand); a server without it reads "same" as no word and gives the whole answer
        P.onLeave(nil, line, function()
            P.uiAsks[#P.uiAsks + 1] = K.now();
            return string.format('/say !squad plan ui same %d', P.uiHeld.n);
        end);
    end
    return true;
end

-- (2026-12-18) the plan's answer in parts (the server's alliance_plans.lua plans.UI.same). An 18-member alliance's answer was
-- about 80 chat lines, and the game sends them one packet at a time: fights and moves waited seconds behind each answer.
--   alseq|<n>               an answer in parts begins
--   alpart|<part>           the part's lines follow (read as always, and kept)
--   alsame|<part>,...       these parts as in the answer held: read again from it, in this order
--   alsend|<n>|<lines>      complete; it is held only when every line is there
-- P.expand(payload) -> nil: an ordinary line, read it as always; {...}: read these lines instead (none for a marker)
P.uiHeld = { n = 0, parts = {} };
local coming = nil;
-- an answer that could not be rebuilt is asked again at once, at most once in 10 s (lines lost on a busy line: the next poll
-- asks for everything anyway)
function P.uiAgain()
    if K.now() - (P.uiAgainAt or -1000) < 10 then return; end
    P.uiAgainAt = K.now();
    P.uiDue = true;
end
function P.expand(payload)
    local n = payload:match('^alseq|(%d+)$');
    if n then coming = { n = tonumber(n), parts = {}, count = 0 }; return {}; end
    if coming == nil then
        if not (payload:find('^alpart|') or payload:find('^alsame|') or payload:find('^alsend|')) then return nil; end
        -- (review: the alseq line was lost) the answer cannot be rebuilt: nothing of it is read, and it is asked again whole
        P.uiHeld = { n = 0, parts = {} };
        P.uiAgain();
        return {};
    end
    local part = payload:match('^alpart|(.+)$');
    if part then coming.part = part; coming.parts[part] = {}; return {}; end
    local same = payload:match('^alsame|(.+)$');
    if same then
        local out = {};
        for name in same:gmatch('[^,]+') do
            local lines = P.uiHeld.parts[name];
            if lines == nil then coming.broken = true; else
                coming.parts[name] = lines;
                for _, l in ipairs(lines) do out[#out + 1] = l; end
            end
        end
        coming.part = nil;
        coming.count = coming.count + #out;
        return out;
    end
    local id, total = payload:match('^alsend|(%d+)|(%d+)$');
    if id then
        local whole = not coming.broken and tonumber(id) == coming.n and tonumber(total) == coming.count;
        P.uiHeld = whole and { n = coming.n, parts = coming.parts } or { n = 0, parts = {} };
        coming = nil;
        -- (a part was missing or a line lost: asked again, for everything)
        if not whole then P.uiAgain(); end
        return {};
    end
    if coming.part then
        local lines = coming.parts[coming.part];
        lines[#lines + 1] = payload;
        coming.count = coming.count + 1;
    end
    return nil;
end

local asked = {};
function P.every(id, seconds, line)
    local t = K.now();
    if #K.S.queue > 0 then return false; end
    if asked[id] and t - asked[id] < seconds then return false; end
    asked[id] = t;
    P.ask(line);
    return true;
end

-- a keyed edit: fields shown at once; a waiting line with the same key is replaced in its place (keeps its turn)
-- opts (feedback round 1) = { lost = s to wait for the answer, lostWhy = function(edit) -> why it was not done, or nil }
function P.edit(what, who, key, line, fields, opts)
    local ok, why = fits(line);
    if not ok then return false, why; end
    watchSent(K.now());   -- (an edit whose line left the queue in this frame is on its way: never overwritten)
    if K.X.clicked then K.X.clicked(); end   -- (1.83a: an edit is the player's, also one ended with Enter in a text box)
    local q = queued[key];
    if q == nil or not inQueue(key) then
        q = { what = what, who = who, fieldSet = {} };
        queued[key] = q;
    end
    q.line = line;
    q.lost, q.lostWhy = opts and opts.lost, opts and opts.lostWhy;
    for field, value in pairs(fields or {}) do
        setPending(what, who, field, value);
        q.fieldSet[field] = true;
    end
    P.version = (P.version or 0) + 1;
    if what == 'tactic' then
        P.lastTactic = who;
    end
    K.enqueue(line, 0, nil, key);
    -- (1.83c) opts.make(item) -> the line as it leaves (nil: as queued, false: dropped); opts.leave() runs as it leaves
    if opts and (opts.make or opts.leave) then
        local make, leave = opts.make, opts.leave;
        for i = #K.S.queue, 1, -1 do
            local item = K.S.queue[i];
            if item.key == key then
                item.onLeave = function(it)
                    local r = nil;
                    if make then r = make(it); end
                    if r ~= false and leave then leave(); end
                    if r == false then
                        -- (dropped: the edit is not on its way; what it showed goes)
                        queued[key] = nil;
                        clearPending(what, who, nil);
                    end
                    return r;
                end;
                break;
            end
        end
    end
    P.lastClick = K.now();
    return true;
end

-- the member edit's line(s): its fields in the order they were first changed, each one token field=value (the server's
-- !squad takes ten words: "plan member <Name>" and at most 7 tokens); over 7 tokens or 120 bytes the rest goes in a second line
P.MEMBER_TOKENS = 7;
local function memberLines(name, list)
    local lines, sets, cur, set, n = {}, {}, string.format('/say !squad plan member %s', name), {}, 0;
    for _, fv in ipairs(list) do
        local piece = string.format(' %s=%s', fv[1], fv[2]);
        if n > 0 and (#cur + #piece > P.SEND_MAX or n >= P.MEMBER_TOKENS) then
            lines[#lines + 1], sets[#sets + 1] = cur, set;
            cur, set, n = string.format('/say !squad plan member %s', name), {}, 0;
        end
        cur = cur .. piece;
        set[fv[1]] = true;
        n = n + 1;
    end
    lines[#lines + 1], sets[#sets + 1] = cur, set;
    return lines, sets;
end

function P.member(name, field, value)
    name, field, value = tostring(name or ''), tostring(field or ''), tostring(value or '');
    if not name:match('^[%w_]+$') or not field:match('^%a+$') or not value:match('^[%w_]+$') then
        return false, 'not a valid member or value';
    end
    watchSent(K.now());   -- (as P.edit)
    if K.X.clicked then K.X.clicked(); end   -- (1.83a: as P.edit)
    local key = 'member:' .. name;
    local q = queued[key];
    local extraKey = key .. ':2';
    if q == nil or not inQueue(key) then
        q = { what = 'member', who = name, fieldSet = {}, list = {} };
        queued[key] = q;
        -- (fix round 3) the first line has gone and the second still waits: its fields join the new list, so a new second
        -- line never replaces it with fields lost
        local waiting = queued[extraKey];
        if waiting ~= nil and inQueue(extraKey) then
            for _, fv in ipairs(waiting.pairs or {}) do q.list[#q.list + 1] = { fv[1], fv[2] }; end
            q.extra = extraKey;
        end
    end
    local found = false;
    for _, fv in ipairs(q.list) do if fv[1] == field then fv[2] = value; found = true; end end
    if not found then q.list[#q.list + 1] = { field, value }; end
    q.fieldSet[field] = true;
    setPending('member', name, field, value);
    local lines, sets = memberLines(name, q.list);
    -- (fix round 2) each line owns its own fields: the first line's answer never ends the second line's
    q.fieldSet, q.line = sets[1], lines[1];
    K.enqueue(lines[1], 0, nil, key);
    if lines[2] then
        K.enqueue(lines[2], 0, nil, extraKey);
        q.extra = extraKey;
        local pairsOf = {};
        for _, fv in ipairs(q.list) do if sets[2][fv[1]] then pairsOf[#pairsOf + 1] = { fv[1], fv[2] }; end end
        queued[extraKey] = { what = 'member', who = name, fieldSet = sets[2], line = lines[2], isExtra = true, pairs = pairsOf };
    elseif q.extra then
        for i = #K.S.queue, 1, -1 do if K.S.queue[i].key == extraKey then table.remove(K.S.queue, i); end end
        queued[extraKey], q.extra = nil, nil;
    end
    P.lastClick = K.now();
    return true;
end

-- almb numbers and command words (P 4.2, 5.2)
P.WORDS = {
    range = { ['0'] = 'auto', ['1'] = 'melee', ['4'] = 'close', ['5'] = 'near', ['2'] = 'mid', ['6'] = 'long', ['3'] = 'far' },
    attack = { ['0'] = 'auto', ['1'] = 'on', ['2'] = 'off', ['3'] = 'melee', ['4'] = 'ranged', ['5'] = 'off' },   -- (3 to 5: round 4)
    pos = { ['0'] = 'normal', ['1'] = 'behind', ['2'] = 'ta', ['3'] = 'withyou', ['4'] = 'tank', ['5'] = 'front', ['6'] = 'side' },
    gambit = { s = 'auto', a = 'alliance' },
    getup = { ['-'] = 'default' },
};
P.ORDER = {
    range = { 'auto', 'melee', 'close', 'near', 'mid', 'long', 'far' },
    attack = { 'auto', 'on', 'off' },
    pos = { 'normal', 'behind', 'ta', 'withyou', 'tank', 'front', 'side' },
    rest = { 'off', '20', '40', '60', '80', '100' },
    getup = { 'default', 'safe', 'now', 'call' },
};
-- (1.86, round 4) a server whose Defaults say where they stand in a fight (Tank, Melee and Ranged position, Ranged spacing) and
-- whose Attack is By job, Melee, Ranged or Off: its catalogue has meleepos, and no member has a Position of its own
function P.round4() return P.data.orders.byId.meleepos ~= nil or P.data.noPos == true; end
P.ATTACK4 = { 'auto', 'melee', 'ranged', 'off' };
function P.choicesOf(field) return (field == 'attack' and P.round4()) and P.ATTACK4 or P.ORDER[field]; end

function P.word(field, stored)
    if stored == nil then return nil; end
    stored = tostring(stored);
    if field == 'rest' then return (stored == '0' and 'off') or stored; end
    if field == 'wait' then return (stored == 'j' and 'job') or stored; end
    if field == 'pos' and (tonumber(stored) or 0) >= 100 then return 'away' .. (tonumber(stored) - 100); end
    local map = P.WORDS[field];
    return (map and map[stored]) or stored;
end
function P.stored(field, word)
    if word == nil then return nil; end
    word = tostring(word);
    if field == 'rest' then return (word == 'off' and '0') or word; end
    if field == 'wait' then return (word == 'job' and 'j') or word; end
    if field == 'attack' and word == 'off' then return P.round4() and '5' or '2'; end
    for k, v in pairs(P.WORDS[field] or {}) do if v == word then return k; end end
    return word;
end

-- ---------------------------------------------------------------- registration
function P.registerTab(name, fn) tabs[name] = fn; end
function P.registerPart(name, fn) parts[name] = fn; end
function P.registerPlanBar(fn) planBar = fn; end
function P.registerBar(fn) bars[#bars + 1] = fn; end
function P.registerOptions(fn) options[#options + 1] = fn; end
function P.onAnswer(fn) listeners[#listeners + 1] = fn; end

function P.isTab(name)
    for _, t in ipairs(P.TABS) do if t == name then return true; end end
    return false;
end

function P.tab() return K.S.tab; end

-- (1.96) the parts this server has
function P.partsNow()
    local out = {};
    for _, name in ipairs(P.PARTS) do
        local cap = P.PART_CAPS[name];
        if cap == nil or (K.X.caps ~= nil and K.X.caps[cap] == true) then out[#out + 1] = name; end
    end
    return out;
end

function P.part()
    local p = K.S.cfg.plan_part;
    for _, name in ipairs(P.partsNow()) do if name == p then return p; end end
    return P.PARTS[1];
end

function P.setPart(name)
    for _, p in ipairs(P.partsNow()) do
        if p == name then K.setCfg('plan_part', name); return true; end
    end
    return false;
end

-- shows a tab (and a part of the Plan tab); the window is opened by the caller
function P.open(tab, part)
    if not P.isTab(tab) then return false; end
    K.S.tab = tab;
    K.setCfg('tab', tab);
    if part then P.setPart(part); end
    return true;
end

-- the plan has a camp here: the mark "camp" of this area, or a camp set now
function P.hasCamp()
    for _, name in ipairs(P.data.marks or {}) do if name == 'camp' then return true; end end
    for _, m in ipairs(P.data.markd or {}) do if m.name == 'camp' then return true; end end
    return K.S.camp ~= nil and K.S.camp.on == true;
end

-- is the orders bar's Camp row wanted? The plan's tick (al field 14, camprow); (1.83h, the owner) a plan that never said: on
-- (the server sends '-' then; a player's off is kept by the server). The one reader: Plan > Camp's tick and the orders bar both ask this (a tick being sent shows at once)
function P.campRowShown()
    if not P.on() then return false; end
    -- (1.83j) before the plan is known: nothing of the plan's rows (no flash); known and never chose: on
    if P.data.plan == nil then return false; end
    local stored = P.data.plan.camprow;
    if stored == nil then stored = true; end
    return P.value('plan', 'camprow', 'on', stored) == true;
end

-- the narrowest the window may be, at the usual size: the same on every tab (1.83p), so changing tabs never changes its size
function P.minWidth() return P.MIN_W; end

function P.barOpen() return K.S.cfg.orders_bar == 'true'; end
function P.setBarOpen(on) K.setCfg('orders_bar', on and 'true' or 'false'); end

-- ---------------------------------------------------------------- widgets
function P.placeholder(text) K.dimText(text); end

function P.tag(text, color)
    local imgui = K.imgui;
    K.colorText(color or K.C.dim, ' ' .. tostring(text) .. ' ');
    K.U.outline_item(imgui, color or K.C.dim);
end

-- the first cell of a table row as a selectable spanning the row (click: the row is chosen)
function P.rowSelect(label, id, selected)
    local imgui, G = K.imgui, K.G;
    if not K.has('Selectable') then return K.button(label, id, 0, 0, selected and 'selected' or nil); end
    local st = K.U.states(K.X.menu.palette);
    local n = K.pushColors({ { 'ImGuiCol_Header', st.rowFill }, { 'ImGuiCol_HeaderHovered', st.hover }, { 'ImGuiCol_HeaderActive', st.rowFill } });
    local flags = (G('ImGuiSelectableFlags_SpanAllColumns') or 0) + (G('ImGuiSelectableFlags_AllowOverlap') or G('ImGuiSelectableFlags_AllowItemOverlap') or 0);
    local ok, clicked = pcall(imgui.Selectable, tostring(label) .. '##' .. id, selected == true, flags);
    if n > 0 then imgui.PopStyleColor(n); end
    if not ok then error(clicked, 0); end
    return clicked == true;
end

local function within(body, finish)
    local ok, err = pcall(body);
    finish();
    if not ok then error(err, 0); end
end
P.within = within;

-- (1.83p) the widths of a table's columns in the window as it is now, at the usual size -> { widths }, what they take together.
-- A column: { label, width, fit = { the labels of the buttons that stand side by side in it }, min = the width it may shrink to,
-- grow = true: the room that is left }. fit is measured with the font in use (P.buttonNeed), so a button is never past its cell.
-- In a narrow window the columns with a min give, in their order; what still does not fit scrolls sideways.
P.SCROLLBAR = 14;
function P.columns(columns, opts)
    local pad = 2 * ((opts and opts.cellPadding and opts.cellPadding[1]) or 4);
    local w, total = {}, 0;
    for i, c in ipairs(columns) do
        w[i] = c[2] or 60;
        if c.fit then w[i] = math.max(w[i], P.lineNeed(c.fit)); end
        total = total + w[i] + pad;
    end
    local scale = K.px(1000) / 1000;
    local avail = K.U.avail(K.imgui);
    avail = avail and math.floor((avail - math.max(P.SCROLLBAR, K.px(P.SCROLLBAR))) / scale) or total;
    for i, c in ipairs(columns) do
        if c.min and total > avail then
            local give = math.min(total - avail, math.max(0, w[i] - c.min));
            w[i], total = w[i] - give, total - give;
        end
    end
    for i, c in ipairs(columns) do
        if c.grow and total < avail then w[i] = w[i] + avail - total; total = avail; end
    end
    return w, total;
end
-- what a button needs for its label with the font in use, at the usual size: the text and the frame's padding; and several on a line
function P.buttonNeed(label)
    return math.ceil((K.X.textW(tostring(label)) + 2 * K.X.sv(4) + 2) / (K.px(1000) / 1000));
end
function P.lineNeed(labels)
    local w = 0;
    for i, label in ipairs(labels) do w = w + P.buttonNeed(label) + (i > 1 and 4 or 0); end
    return w;
end

-- a table with a fixed heading row that scrolls (and keeps its first columns in view when it scrolls sideways)
function P.table(id, columns, opts, body)
    local imgui, G, px = K.imgui, K.G, K.px;
    opts = opts or {};
    local widths = P.columns(columns, opts);
    local T = {};
    if K.has('BeginTable') and K.has('EndTable') and K.has('TableSetupColumn') and K.has('TableNextRow') and K.has('TableNextColumn') then
        local flags = (G('ImGuiTableFlags_RowBg') or 0) + (G('ImGuiTableFlags_BordersInnerH') or 0) + (G('ImGuiTableFlags_ScrollY') or 0)
            + (G('ImGuiTableFlags_SizingFixedFit') or 0) + (opts.scrollX ~= false and (G('ImGuiTableFlags_ScrollX') or 0) or 0);
        -- (1.83g, review) opts.cellPadding = { x, y } at the usual size: more air in the cells (read when the table begins)
        local padToken = opts.cellPadding and K.has('PushStyleVar') and rawget(_G, 'ImGuiStyleVar_CellPadding') ~= nil
            and K.U.push(imgui, nil, { { 'ImGuiStyleVar_CellPadding', { px(opts.cellPadding[1]), px(opts.cellPadding[2]) } } }) or nil;
        local began = imgui.BeginTable('##' .. id, #columns, flags, { 0, opts.height or 0 });
        if not began then if padToken then K.U.pop(imgui, padToken); end return false; end
        within(function()
            if K.has('TableSetupScrollFreeze') then imgui.TableSetupScrollFreeze(opts.freeze or 1, 1); end
            local fixed = G('ImGuiTableColumnFlags_WidthFixed') or 0;
            for i, c in ipairs(columns) do imgui.TableSetupColumn(c[1], fixed, px(widths[i])); end
            T.widths = widths;
            if K.has('TableHeadersRow') then imgui.TableHeadersRow(); end
            T.row = function() imgui.TableNextRow(); end;
            T.col = function() imgui.TableNextColumn(); end;
            body(T);
        end, function() imgui.EndTable(); if padToken then K.U.pop(imgui, padToken); end end);
        return true;
    end
    -- (an ImGui without tables: the columns at fixed places on a line, as the gear list does)
    local xs, x = {}, 0;
    for i, c in ipairs(columns) do xs[i] = x; x = x + px(widths[i]) + K.X.sv(8); end
    T.widths = widths;
    local col = 0;
    for i, c in ipairs(columns) do
        if i > 1 then imgui.SameLine(xs[i], 0); end
        K.colorText(K.C.gold, c[1]);
    end
    T.row = function() col = 0; end;
    T.col = function()
        col = col + 1;
        if col > 1 then imgui.SameLine(xs[col] or 0, 0); end
    end;
    body(T);
    return true;
end

-- (1.83a) with the pop-out look on its list (squadstyle.lua)
function P.combo(id, current, items, width, opts)
    return P.style.combo(id, current, items, width, opts);
end

-- (1.82h) the id names what the click acts on (a tactic, a friend, a row); subject, when given, is that thing too: armed for
-- one subject, the button is not armed for another. A button not drawn in a frame (its subject left the screen) disarms.
local armed = nil;
function P.confirm(label, id, width, sure, subject)
    local t, frame = K.now(), P.frameNo or 0;
    local isArmed = armed ~= nil and armed.id == id and t - armed.at < P.CONFIRM and armed.subject == subject
        and armed.drawn >= frame - 1;
    if armed ~= nil and armed.id == id then armed.drawn = frame; end
    if K.button(isArmed and (sure or 'Sure?') or label, id, width, 0, isArmed and 'go' or nil) then
        if isArmed then armed = nil; return true; end
        armed = { id = id, at = t, subject = subject, drawn = frame };
    end
    return false;
end

-- the control drawn last is under the mouse (build its tooltip only then)
function P.hovered() return K.X.imYes('IsItemHovered') == true; end

-- (1.83p, the owner) the way from a member to ITS Gambits, the same on Plan > Members, the Squad tab, Friends and a member's
-- click menu: the Gambits window opens on it (Gambits: "/gambits show <id> <name>"). why: greyed, with the reason
P.GAMBITS = 'Gambits';
function P.gambitsButton(id, name, gid, why)
    if why or gid == nil then
        K.button(P.GAMBITS, id, 0, 0, 'busy');
        K.tooltip(why or 'Not known yet.');
        return false;
    end
    local clicked = K.button(P.GAMBITS, id, 0, 0);
    if clicked then K.X.openGambits(gid, name); end
    K.tooltip(string.format('Opens the Gambits window on %s.', name));
    return clicked;
end
P.GAMBITS_AWAY = 'Invite it first: its Gambits can be edited while it is with you.';

function P.popupOn(id)
    if K.X.imYes('IsItemClicked', 0) and K.has('OpenPopup') then K.imgui.OpenPopup('##' .. id); end
end

-- (1.83a) a layer above the window, at its width from the first frame, with Close (squadstyle.lua Y.popup); opts = { title,
-- sub, width, close }
function P.popup(id, fn, opts)
    P.style.popup(id, fn, opts);
end

-- ---------------------------------------------------------------- the job button (one control wherever a job is shown)
P.JOBS = { 'WAR', 'MNK', 'WHM', 'BLM', 'RDM', 'THF', 'PLD', 'DRK', 'BST', 'BRD', 'RNG', 'SAM', 'NIN', 'DRG', 'SMN', 'BLU', 'COR', 'PUP' };
-- (optional jobs, 2026-12-26) with the pairs the server has switched on (servermenu.lua X.jobsNow)
function P.jobsNow()
    return (K ~= nil and K.X.jobsNow ~= nil) and K.X.jobsNow() or P.JOBS;
end
P.BOT_JOBS_TEXT = 'A bot player has only the jobs it levelled itself. It keeps the job you ask for while it is with you, then goes back to its own.';
P.ASKED_SHOWN = 30;   -- s a bot player's job request is shown in its pop-up

-- "WHM75 / BLM37" (design rule 7: main / sub wherever a job is shown)
function P.jobText(job, lvl, sub, slvl)
    local main = (job and job ~= '-') and (job .. ((tonumber(lvl) or 0) > 0 and tostring(lvl) or '')) or '?';
    if not sub or sub == '-' or sub == '' or sub == 'none' then return main; end
    return string.format('%s / %s%s', main, sub, (tonumber(slvl) or 0) > 0 and tostring(slvl) or '');
end

-- a bot player's own jobs with levels, when the server sent them (P.data.botJobs[Name] = { { job, lvl }, ... }); else nil
function P.botJobs(name)
    local list = P.data.botJobs and P.data.botJobs[name];
    if list == nil or #list == 0 then return nil; end
    return list;
end

local jobAsked = {};   -- [Name] = { text, at }: a bot player asked to change job
-- The job field "WHM75 / BLM37" (1.83a: a dropdown) and its pop-out with the Main job and Sub job pickers: the same control on Plan > Members,
-- the Squad card and the selected friend (the owner's changes of 2026-12-16). who = { name, kind ('m' a squadmate, 'b' a bot
-- player), job, lvl, sub, slvl, slot (a squadmate's squad slot: its job levels and fated jobs from the squad panel), waits
-- (its job change waits: '*') }. A squadmate's change is the plan's setter (!squad plan member <Name> job=<JOB> | sub=<JOB|none>),
-- shown at once and put back on a refusal: the release's !squad job / sub reach the same server function. A bot player is asked
-- with !botjob <Name> <JOB>/<SUB>: its own jobs when the server sent them (P.botJobs), else every job. ids = { button, popup,
-- main, sub } (ids unique in the window); opts.width; opts.picked(field, value) after a squadmate's change was queued.
function P.jobButton(who, ids, opts)
    opts = opts or {};
    local imgui, C = K.imgui, K.C;
    local name, bot = who.name, who.kind == 'b';
    local job = bot and who.job or P.value('member', name, 'job', who.job);
    local sub = bot and who.sub or P.value('member', name, 'sub', who.sub);
    if sub == 'none' then sub = nil; end
    local jl = (not bot and who.slot and K.S.jobLevels and K.S.jobLevels[who.slot]) or {};
    local own = bot and P.botJobs(name) or nil;
    if own then for _, j in ipairs(own) do jl[j.job] = j.lvl; end end
    local function levelOf(j, stored, lvl) if j == stored then return lvl; end return jl[j] or 0; end
    -- (1.83a) a dropdown field (the framework's combo with its arrow, no "v" any more) whose list is the pop-out with the Main job
    -- and Sub job pickers (two choices and their notes: more than one list of words, so a pop-out, not one combo)
    local label = P.jobText(job, levelOf(job, who.job, who.lvl), sub, levelOf(sub, who.sub, who.slvl)) .. (who.waits and ' *' or '');
    local tip = (bot and 'Ask it to change to another of its own jobs. It keeps that job while it is with you.' or 'Change its main job and sub job.')
        .. (who.waits and '\n*: its job change waits until the fight is over.' or '') .. (who.note and ('\n' .. who.note) or '');
    P.style.dropdown(ids.button, label, opts.width, function()
        local list, labels = P.jobsNow(), {};
        if own then
            list = {};
            for _, j in ipairs(own) do list[#list + 1] = j.job; end
        elseif not bot then
            list = (who.slot and K.S.fatedJobs and K.S.fatedJobs[who.slot]) or P.jobsNow();
        end
        for j, l in pairs(jl) do labels[j] = string.format('%s %d', j, l); end
        K.dimText('Main job');
        imgui.SameLine(K.px(70), 0);
        local pickJob = P.combo(ids.main, job or '?', list, 110, { labels = labels });
        local subs = bot and {} or { 'none' };
        for _, j in ipairs(list) do if j ~= (pickJob or job) then subs[#subs + 1] = j; end end
        -- (almj: a bot player that has not unlocked sub jobs gets no Sub job picker)
        local noSubs = bot and own ~= nil and P.data.botSubs and P.data.botSubs[name] == false;
        local pickSub = nil;
        if noSubs then
            K.dimText('No sub job: it has not unlocked sub jobs yet.');
        else
            K.dimText('Sub job');
            imgui.SameLine(K.px(70), 0);
            pickSub = P.combo(ids.sub, sub or 'none', subs, 110, { labels = labels });
        end
        if bot then
            if pickJob or pickSub then
                local j, s = pickJob or job, pickSub or sub;
                if s == j or s == 'none' or noSubs then s = nil; end
                local line = string.format('/say !botjob %s %s%s', name, j, s and ('/' .. s) or '');
                if P.say(line) then jobAsked[name] = { text = s and (j .. ' / ' .. s) or j, at = K.now() }; end
            end
            K.wrapped(P.BOT_JOBS_TEXT .. (own and '' or ' (Which ones is known while it is out with you: every job is listed here.)'), C.dim);
            local a = jobAsked[name];
            if a and K.now() - a.at < P.ASKED_SHOWN then K.colorText(C.gold, string.format('Asked for %s: it answers in a tell.', a.text)); end
            K.dimText(string.format('Chat: !botjob %s %s/%s', name, job or 'JOB', sub or 'SUB'));
        else
            if pickJob then P.member(name, 'job', pickJob); if opts.picked then opts.picked('job', pickJob); end end
            if pickSub then P.member(name, 'sub', pickSub); if opts.picked then opts.picked('sub', pickSub); end end
            K.wrapped('Its gambit and settings follow the job: each job has its own in this plan.', C.dim);
            if who.waits then K.colorText(C.warn or C.gold, 'Its job change waits until the fight is over.'); end
            if who.slot and K.S.fatedJobs and K.S.fatedJobs[who.slot] then K.dimText('A random squadmate can only be the jobs fate gave it.'); end
            K.dimText(string.format('Chat: !squad plan member %s job %s sub %s', name, job or 'JOB', sub or 'none'));
        end
        local r = P.refusal('member', name);
        if r and (r.field == 'job' or r.field == 'sub') then K.colorText(C.warn or C.gold, tostring(r.why)); end
    end, { title = name, sub = bot and 'ask it to change job' or 'its jobs', popW = 330, tip = tip });
end

-- ---------------------------------------------------------------- the menu's pieces (servermenu calls these, plans1 only)
-- the tab row's Orders bar button: (2026-12-18, the owner) shows or hides the bar, lit while it is shown (1.83c, F14 opened Plan >
-- Orders bar instead; that tab is still where what is on the bar is chosen)
P.BAR_TIP = 'Shows or hides the orders bar. What is on it and in which order: Plan > Orders bar.';
function P.openBarTab() P.open('Plan', 'Orders bar'); end
function P.toggleBar() P.setBarOpen(not P.barOpen()); end
function P.barButton()
    local open = P.barOpen();
    if K.button('Orders bar', 'ordersbar', P.BAR_BUTTON_W, K.U.SIZE.tab, open and 'on' or nil) then P.toggleBar(); end
    K.tooltip(P.BAR_TIP);
end

function P.options()
    for _, fn in ipairs(options) do fn(); end
end

-- (1.83a) the parts as real tabs (squadstyle.lua Y.tabs)
local function partSwitch()
    local pick = P.style.tabs('planpart', P.partsNow(), P.part(), { compact = true });
    if pick then P.setPart(pick); end
    K.gap(K.X.sv(3));
end

local function planTab()
    -- (1.83a) the plan bar is one band of its own above the parts (the owner: "the header section is visually indistinct")
    P.style.band('k2band', function()
        if planBar then planBar(); else K.colorText(K.C.gold, 'Plan: ' .. tostring(P.data.plan and P.data.plan.name or '...')); end
    end);
    K.gap(K.X.sv(3));
    partSwitch();
    local part = P.part();
    if parts[part] then parts[part](); else P.placeholder(part .. ': this part is not in this kit yet.'); end
end

local function friendsTab()
    if not P.friendsOn() then P.placeholder('Friends: not on this server.'); return; end
    P.placeholder('Friends: this tab is not in this kit yet.');
end

-- the drawer of a tab on this path: a registered one, else the core's (Plan, Friends), else nil (the release's tab)
function P.drawer(name)
    if name == 'Bots' then
        K.S.tab = 'Friends';   -- (the Friends tab took the Bots tab's place)
        name = 'Friends';
    elseif not P.isTab(name) then
        return nil;            -- (a tab of the release this menu does not change, as Diagnostics: the release draws it)
    end
    if tabs[name] then return tabs[name]; end
    if name == 'Plan' then return planTab; end
    if name == 'Friends' then return friendsTab; end
    return nil;
end

function P.render()
    P.frameNo = (P.frameNo or 0) + 1;   -- (one a frame: plans1 on)
    for _, fn in ipairs(bars) do
        local ok, err = pcall(fn);
        if not ok then error(err, 0); end
    end
end

-- /menu plan [<part>], /menu friends (and /menu bots: the Friends tab took its place). -> true when handled
function P.command(sub, args)
    if sub == 'plan' then
        local want = tostring(args and args[3] or ''):lower();
        local part = nil;
        for _, name in ipairs(P.partsNow()) do
            local short = name:lower():gsub(' ', '');
            if name:lower() == want or short == want or (want ~= '' and short:sub(1, #want) == want and #want >= 5) then part = name; end
        end
        return P.open('Plan', part);
    elseif sub == 'friends' or sub == 'bots' then
        return P.open('Friends');
    end
    return false;
end

-- ---------------------------------------------------------------- keeping it current
local lastPart, uiAsked, membersAsked, ordersAsked, zone = nil, -1000, -1000, nil, nil;
local ordersTries = 0;
P.ORDERS_BACKOFF = { 6, 12, 30 };   -- s between asks while the catalogue stays missing; then only when a part needs it
local who, whoAt, barOrderAt = nil, -1000, nil;

-- the character logged in (Ashita's party slot 0), or nil
local function character()
    local ok, name = pcall(function() return AshitaCore:GetMemoryManager():GetParty():GetMemberName(0); end);
    name = ok and tostring(name or ''):match('^%s*(.-)%s*$') or '';
    if name == '' then return nil; end
    return name;
end

-- the orders bar's "Orders v" opened: the catalogue asked once more when it is missing (the back-off may have given up)
function P.askOrders()
    if #P.data.orders.list > 0 then return; end
    ordersAsked, ordersTries = K.now(), 1;
    P.ask('/say !squad plan ui orders');
end

-- the commands of the plans path (cleared from the queue at a change of character)
P.PLANS_WORDS = { '^/say !squad plan ', '^/say !squad alliance ', '^/say !squad role ', '^/say !squad mark ', '^/say !bots ',
                  '^/say !recruit ', '^/say !botjob ', '^/p ', '^/say !p ' };

-- an order the orders bar sent: the plan is asked once more right after it (the menu closed polls slowly)
function P.barOrdered() barOrderAt = K.now(); end

local function askUi(t)
    P.ask('/say !squad plan ui');
    uiAsked = t;
end

function P.tick(t)
    if not P.on() then return; end
    watchSent(t);
    -- (another character logged in: nothing of the last one's plan is kept)
    if t - whoAt >= 2 then
        whoAt = t;
        local now = character();
        if now ~= nil and who ~= nil and now ~= who then
            P.reset();
            lastPart, uiAsked, membersAsked, ordersAsked, barOrderAt, ordersTries = nil, -1000, -1000, nil, nil, 0;
            -- (fix round 2) nothing the plans path queued for the last character runs for this one
            for i = #K.S.queue, 1, -1 do
                local c = tostring(K.S.queue[i].command or '');
                for _, p in ipairs(P.PLANS_WORDS) do
                    if c:find(p) then table.remove(K.S.queue, i); break; end
                end
            end
            told('reset', nil);
        end
        who = now or who;
    end
    local S = K.S;
    local planShown = S.open[1] and S.tab == 'Plan';
    local barNeeds = P.barOpen() and (
        (P.data.plan ~= nil and P.data.plan.formed) or #P.data.chips > 0 or t - (P.lastClick or -1000) < P.AFTER_CLICK);
    -- the catalogue of orders: once, and again while it is missing (a lost answer) and when a part that needs it is opened
    local needsOrders = planShown and (P.part() == 'Defaults' or P.part() == 'Tactics');
    local missing = #P.data.orders.list == 0;
    if not missing then ordersTries = 0; end
    local gap = P.ORDERS_BACKOFF[ordersTries];
    local opened = needsOrders and lastPart ~= P.part() and (ordersAsked == nil or t - ordersAsked >= 3);
    if (planShown or P.barOpen()) and (ordersAsked == nil or (missing and ((gap ~= nil and t - ordersAsked >= gap) or opened))) then
        ordersAsked = t;
        ordersTries = opened and 1 or (ordersTries + 1);
        P.ask('/say !squad plan ui orders');
    end
    P.ordersGaveUp = missing and ordersTries > #P.ORDERS_BACKOFF;
    if P.uiDue and #S.queue == 0 then P.uiDue = nil; askUi(t); return; end
    local here = K.X.rest and K.X.rest.zone or nil;
    if here ~= nil and here ~= zone then
        if zone ~= nil then uiAsked = math.min(uiAsked, t - P.EVERY_UI + 2); P.uiQuiet = 0; end
        zone = here;
    end
    -- (1.83e) the plan asked less often while its answers come back the same (9, 18, 27 s on the Plan tab; 30, 60 s for the orders
    -- bar with the menu closed); within a minute of a click, at the usual pace
    if planShown and not P.planWasShown then P.uiQuiet = 0; end   -- (the Plan tab opened: at the usual pace again)
    P.planWasShown = planShown;
    local recent = t - (P.lastClick or -1000) < P.AFTER_CLICK;
    local slower = recent and 1 or (1 + math.min(P.uiQuiet, P.UI_SLOWER));
    local slowerClosed = recent and 1 or (1 + math.min(P.uiQuiet, 1));
    if #S.queue > 0 then return; end
    local part = planShown and P.part() or nil;
    -- (after a line-up edit the server sends the members itself: they are not asked again)
    -- (1.83c) also Orders bar: its buttons' who list and the members of the plan in use
    local clickedSince = P.lastClick ~= nil and P.lastClick > membersAsked and t - P.lastClick >= P.MEMBERS_AFTER_CLICK
    if (part == 'Members' or part == 'Roles' or part == 'Orders bar') and (part ~= lastPart or clickedSince or t - membersAsked >= P.EVERY_MEMBERS) then
        P.ask('/say !squad plan ui members');
        membersAsked = t;
        lastPart = part;
        return;
    end
    lastPart = part;
    if planShown and t - uiAsked >= P.EVERY_UI * slower then askUi(t); return; end
    -- (the orders bar alone: every 9 s while the menu is open, every 30 s while it is closed, and once after an order it sent)
    if barNeeds and t - uiAsked >= (S.open[1] and P.EVERY_UI * slower or P.EVERY_UI_CLOSED * slowerClosed) then askUi(t); return; end
    if barOrderAt ~= nil and P.barOpen() and barOrderAt > uiAsked and t - barOrderAt >= 2 then askUi(t); end
end

-- ---------------------------------------------------------------- start
-- k: servermenu's helpers (see plan.K above); dir: the add-on's folder, where the files that register are
function P.init(k)
    K = k;
    P.K = k;
    -- (1.83p) a button given a width is never narrower than its label with the font in use (a fixed width cut "Edit" and "Profile")
    local button = k.button;
    k.button = function(label, id, w, h, look)
        if w and w > 0 then w = math.max(w, P.buttonNeed(label)); end
        return button(label, id, w, h, look);
    end
    -- (1.83a) the look of this path (squadstyle.lua, beside this file): loaded before the files that draw with it
    local okY, style = pcall(dofile, (k.dir or '') .. 'squadstyle.lua');
    if not (okY and type(style) == 'table') then
        okY, style = pcall(require, 'squadstyle');
    end
    if okY and type(style) == 'table' then
        P.style = style;
        style.init(P);
    else
        P.loadErrors[#P.loadErrors + 1] = 'squadstyle: ' .. tostring(style);
    end
    local cfg = K.S and K.S.cfg;
    if cfg then
        for key, value in pairs({ plan_part = 'Members', orders_bar = 'false', orders_in_chat = 'false' }) do
            if cfg[key] == nil then cfg[key] = value; end
            -- (saved only once the server has said plans1: without it the release's settings file)
            if K.S.cfgCapKeys then K.S.cfgCapKeys[key] = 'plans1'; end
        end
    end
    for _, name in ipairs(P.FILES) do
        local path = (k.dir or '') .. name .. '.lua';
        local f = io.open(path, 'r');
        if f then
            f:close();
            local ok, mod = pcall(dofile, path);
            if ok and type(mod) == 'table' and type(mod.init) == 'function' then
                local inited, err = pcall(mod.init, P);
                if not inited then P.loadErrors[#P.loadErrors + 1] = name .. ': ' .. tostring(err); end
            else
                P.loadErrors[#P.loadErrors + 1] = name .. ': ' .. tostring(ok and 'returns no init(plan)' or mod);
            end
        end
    end
end

-- (tests) the store and the queue state back to nothing
function P.reset()
    P.data = fresh();
    seen, incoming, pending, queued, inflight, refusals, asked = {}, {}, {}, {}, {}, {}, {};
end

return P;
