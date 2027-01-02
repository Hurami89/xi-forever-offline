--[[
gear_when.lua (servermenu 1.97, 2027-01-01): the list "When to wear" of a job (Squads > Gear > When to wear): which gear
sets the squad mates of that job wear, and when. One list per job, shared by every mate of that job.

The server keeps the list as short texts, one per row, and decides what fits (modules/custom/lua/squad_gearwhen.lua):
  <when>;<precast set>;<midcast set>;<condition>        the sets by number, 0 = no change, e.g.  sk33;0;5;   ma;0;7;night
  <when>;<precast set>;<midcast set>;<condition>;<mate> (1.98) only for the mate with that card id, over all the shared rows

This file holds what the server said, the unsaved copy the tab changes, and what Save sends. Nothing here draws or sends:
servermenu.lua does, and dev/squad-tests/test_gear_when_ui.lua runs both.
]]
local M = {};

M.MODES = { { 'midle', 'Out of a fight' }, { 'mfight', 'In a fight' }, { 'mrest', 'Resting (/heal)' } };
M.MODE_NAME = { midle = 'Out of a fight', mfight = 'In a fight', mrest = 'Resting (/heal)' };
M.LINE_CHANNEL, M.LINE_TYPED = 118, 100;   -- letters in one command: as the add-on channel packet, or typed in chat
M.ANSWER_WAIT = 10;                        -- seconds after the last line of a Save

-- ---------------------------------------------------------------- rows
local ALL = { ma = true, ja = true, ws = true, ra = true, pa = true };
local ONE = { sk = true, el = true, fa = true, sp = true, ja = true, ws = true, pa = true };
local function known(when)
    if M.MODE_NAME[when] or ALL[when] or when:find('^[jp]g%l+$') then return true; end
    local head = when:match('^(%l%l)%d+$');
    return head ~= nil and ONE[head] == true;
end
function M.parse(text)
    text = tostring(text or '');
    local when, pre, mid, cond = text:match('^(%w+);(%d+);(%d+);([%w%(%),]*)$');
    local who;
    if when == nil then when, pre, mid, cond, who = text:match('^(%w+);(%d+);(%d+);([%w%(%),]*);(%d+)$'); end
    if when == nil or not known(when) then return { text = text }; end   -- (a row of a later version: kept as it is)
    return { when = when, pre = tonumber(pre), mid = tonumber(mid), cond = cond ~= '' and cond or nil, who = who };
end

function M.write(row, who)
    if row.text then return row.text; end
    who = who or row.who;
    return string.format('%s;%d;%d;%s', row.when, row.pre or 0, row.mid or 0, row.cond or '') .. (who and (';' .. who) or '');
end

-- what kind of thing a "when" is: mode, ma (spells), ja, ws, ra, pa (Blood Pacts)
function M.kind(when)
    when = tostring(when or '');
    if M.MODE_NAME[when] then return 'mode'; end
    local head = when:sub(1, 2);
    if head == 'sk' or head == 'el' or head == 'fa' or head == 'sp' then return 'ma'; end
    if head == 'jg' then return 'ja'; end
    if head == 'pg' then return 'pa'; end
    return head;
end
-- may a condition ask how often it hits?
function M.strikes(when) local k = M.kind(when); return k == 'mode' or k == 'ws' or k == 'ja'; end
-- only a spell and a ranged attack have a Precast
function M.hasPrecast(when) local k = M.kind(when); return k == 'ma' or k == 'ra'; end

M.GROUPS = { { 'kinds', 'Spells by kind' }, { 'fa', 'Spell families' }, { 'sp', 'Spells' }, { 'ja', 'Abilities' }, { 'ws', 'Weapon skills' },
    { 'ra', 'Ranged' }, { 'pa', 'Blood Pacts' } };
function M.groupOf(code)
    local head = tostring(code):sub(1, 2);
    if head == 'ma' or head == 'sk' or head == 'el' then return 'kinds'; end
    if head == 'fa' or head == 'sp' then return head; end
    return M.kind(code);
end

-- ---------------------------------------------------------------- conditions: one word a rule here; the server knows more
-- { key, label, needs a number, the numbers offered, unit }
M.CONDS = {
    { 'hrb', 'Hit rate below', num = 85, values = { 50, 60, 70, 75, 80, 85, 90 }, strikes = true,
        help = 'How often the mate would hit its target, as the server works it out from its accuracy and the enemy\'s evasion, in its gear without the extra rules. For a fight, weapon skills and abilities.' },
    { 'mrb', 'Magic hit rate below', num = 70, values = { 20, 30, 40, 50, 60, 70, 75, 80, 90 }, casts = true,
        help = 'How often this spell would land unresisted on its target, as the server works it out from the mate\'s magic accuracy and the enemy\'s magic evasion and level, in the gear it casts in without this rule. Only for spells on an enemy.' },
    { 'lva', 'Enemy above its level by', num = 3, unit = '', values = { 1, 2, 3, 4, 5, 6, 8, 10 }, help = 'The enemy is at least that many levels above the mate. For spells too.' },
    { 'hate', 'An enemy is attacking it', help = 'A monster has this mate as its target.' },
    { 'pet', 'Its pet is out', help = 'An avatar, a jug pet or a charmed one, a wyvern, an automaton.' },
    { 'sj', 'Support job is', num = 13, job = true, help = 'The support job the mate has now.' },
    { 'wd', 'Weather or day fits', help = 'The weather or the day is of the spell\'s element. Only for spells.' },
    { 'night', 'It is night', help = 'From 18:00 to 6:00.' },
    { 'day', 'It is day', help = 'From 6:00 to 18:00.' },
    { 'mpb', 'MP below', num = 50 }, { 'mpa', 'MP at least', num = 50 },
    { 'hpb', 'HP below', num = 50 }, { 'hpa', 'HP at least', num = 50 },
    { 'tpb', 'TP below', num = 1000, tp = true }, { 'tpa', 'TP at least', num = 1000, tp = true },
    { 'st', 'Has the status', status = true },
    { 'nm', 'Target is an NM', help = 'The mate\'s target is a notorious monster.' },
};
M.COND = {};
for _, c in ipairs(M.CONDS) do M.COND[c[1]] = c; end
M.PERCENTS = { 10, 20, 25, 30, 40, 50, 60, 70, 75, 80, 90 };
M.TPS = { 500, 1000, 1500, 2000, 2500, 3000 };
M.JOBS = { 'WAR', 'MNK', 'WHM', 'BLM', 'RDM', 'THF', 'PLD', 'DRK', 'BST', 'BRD', 'RNG', 'SAM', 'NIN', 'DRG', 'SMN', 'BLU', 'COR', 'PUP', 'DNC', 'SCH', 'GEO', 'RUN' };
-- the numbers offered for a condition, and a number of it in words
function M.values(c)
    if c.values then return c.values; end
    if c.job then
        local out = {};
        for i = 1, #M.JOBS do out[i] = i; end
        return out;
    end
    return c.tp and M.TPS or M.PERCENTS;
end
function M.valueName(c, v)
    if c.job then return M.JOBS[v] or tostring(v); end
    return tostring(v) .. (c.unit or (c.tp and '' or '%'));
end

-- -> key, number | nil (several conditions together, made with the command: shown as they are)
function M.condParts(cond)
    local key, v = tostring(cond or ''):match('^(%l+)(%d*)$');
    if key == nil or M.COND[key] == nil then return nil; end
    return key, tonumber(v);
end

-- (1.98) the one or two conditions of a row: { { key, number } ... }, or nil (more, or "or": made with the command)
function M.conds(cond)
    local one, two = tostring(cond or ''):match('^and%((%w+),(%w+)%)$');
    local out = {};
    for _, word in ipairs(one and { one, two } or { cond or '' }) do
        local key, v = M.condParts(word);
        if key == nil then return nil; end
        out[#out + 1] = { key, v };
    end
    return out;
end
function M.joinConds(list)
    local words = {};
    for i, c in ipairs(list) do words[i] = c[1] .. tostring(c[2] or ''); end
    return #words == 2 and ('and(' .. words[1] .. ',' .. words[2] .. ')') or words[1];
end

-- ---------------------------------------------------------------- a list, in the tab's three parts
-- modes: { [code] = set }, acts: { { when, pre, mid } }, extras: { { when, pre, mid, cond } or { text } }
-- own (1.98): { [card id] = the same three parts, for that mate only }
local function empty() return { modes = {}, acts = {}, extras = {} }; end
function M.split(texts)
    local d = empty();
    d.own = {};
    for _, text in ipairs(texts or {}) do
        local row = M.parse(text);
        local p = d;
        if row.who then
            p = d.own[row.who] or empty();
            d.own[row.who] = p;
        end
        if row.text or row.cond then p.extras[#p.extras + 1] = row;
        elseif M.MODE_NAME[row.when] and p.modes[row.when] == nil then p.modes[row.when] = row.mid;
        else p.acts[#p.acts + 1] = row; end
    end
    return d;
end

-- the rows of one mate only (card: its id, as text)
function M.ownOf(d, card)
    if d.own[card] == nil then d.own[card] = empty(); end
    return d.own[card];
end

-- a draft's parts: { { part, card id or nil } ... }, the shared one first
function M.parts(d)
    local out, cards = { { d } }, {};
    for card in pairs(d.own or {}) do cards[#cards + 1] = card; end
    table.sort(cards, function(a, b) return tonumber(a) < tonumber(b); end);
    for _, card in ipairs(cards) do out[#out + 1] = { d.own[card], card }; end
    return out;
end

-- how many rows a part has
function M.count(part)
    local n = #part.acts + #part.extras;
    for _, no in pairs(part.modes) do if no > 0 then n = n + 1; end end
    return n;
end

-- the whole list again, as the server keeps it (a mode at "No change" needs no row)
function M.join(d)
    local out = {};
    for _, p in ipairs(M.parts(d)) do
        local part, card = p[1], p[2];
        for _, mode in ipairs(M.MODES) do
            if (part.modes[mode[1]] or 0) > 0 then out[#out + 1] = M.write({ when = mode[1], mid = part.modes[mode[1]] }, card); end
        end
        for _, list in ipairs({ part.acts, part.extras }) do
            for _, row in ipairs(list) do out[#out + 1] = (row.text or row.when) and M.write(row, card) or '?'; end   -- ('?': not filled in yet)
        end
    end
    return out;
end

-- can it be saved? -> nil, or what is missing
function M.check(d, max)
    for _, p in ipairs(M.parts(d)) do
        local part = p[1];
        local function no(text, ...) return (p[2] and 'Rows for one mate: ' or '') .. string.format(text, ...); end
        for i, row in ipairs(part.acts) do
            if row.when == nil then return no('Actions, row %d: choose when.', i); end
        end
        for i, row in ipairs(part.extras) do
            if row.text == nil then
                if row.when == nil then return no('Extra rules, row %d: choose when.', i); end
                if (row.mid or 0) == 0 and (row.pre or 0) == 0 then return no('Extra rules, row %d: choose what to wear.', i); end
                for _, c in ipairs(M.conds(row.cond) or {}) do
                    local kind = M.kind(row.when);
                    if c[1] == 'wd' and kind ~= 'ma' then return no('Extra rules, row %d: only a spell can fit the weather or the day.', i); end
                    if M.COND[c[1]].strikes and not M.strikes(row.when) then return no('Extra rules, row %d: the hit rate is only for a fight, a weapon skill or an ability.', i); end
                    if M.COND[c[1]].casts and kind ~= 'ma' then return no('Extra rules, row %d: the magic hit rate is only for spells.', i); end
                    if c[1] == 'st' and c[2] == nil then return no('Extra rules, row %d: choose the status.', i); end
                end
            end
        end
    end
    if #M.join(d) > (max or 60) then return string.format('A job has at most %d rows.', max or 60); end
    return nil;
end

-- ---------------------------------------------------------------- the lists of every job
local B = {};
B.__index = B;
function M.new() return setmetatable({ jobs = {}, incoming = {}, names = {}, asked = {}, cards = {} }, B); end

-- what is known of a job's list: { server = { text ... } or nil, draft, max, slot, sent, err }
function B:job(job)
    local j = self.jobs[job];
    if j == nil then j = {}; self.jobs[job] = j; end
    return j;
end

-- the copy to show and change
function B:view(job)
    local j = self:job(job);
    if j.draft == nil then j.draft = M.split(j.server); end
    return j.draft;
end

local function same(a, b)
    return table.concat(a, '/') == table.concat(b, '/');
end

function B:changed(job)
    local j = self.jobs[job];
    if j == nil or j.draft == nil or j.server == nil then return false; end
    return not same(M.join(j.draft), M.join(M.split(j.server)));
end

-- the jobs with unsaved changes
function B:unsaved()
    local out = {};
    for job in pairs(self.jobs) do if self:changed(job) then out[#out + 1] = job; end end
    table.sort(out);
    return out;
end

function B:undo(job)
    for name, j in pairs(self.jobs) do
        if job == nil or job == name then j.draft, j.err, j.sent = nil, nil, nil; end
    end
end

-- the commands of a Save (after "!squad "), or nil, why. channel: they go as the add-on channel packet
function B:lines(job, slot, channel)
    local j = self:job(job);
    local d = self:view(job);
    local why = M.check(d, j.max);
    if why then return nil, why; end
    local rows = M.join(d);
    if #rows == 0 then return { string.format('gearwhen %d save 0 0 - %s', slot, job) }; end
    local most = (channel and M.LINE_CHANNEL or M.LINE_TYPED) - #'!squad ';
    local out, at = {}, 1;
    while at <= #rows do
        local head = string.format('gearwhen %d save %d %d ', slot, at, #rows);
        local text, n = rows[at], 1;
        while rows[at + n] and #head + #text + 1 + #rows[at + n] + 1 + #job <= most do
            text = text .. '/' .. rows[at + n];
            n = n + 1;
        end
        out[#out + 1] = head .. text .. ' ' .. job;
        at = at + n;
    end
    return out;
end

-- the lines are on their way: t = when the last one can be out
function B:saving(job, t)
    local j = self:job(job);
    j.sent, j.err = { rows = M.join(self:view(job)), untilAt = t + M.ANSWER_WAIT }, nil;
end

-- is a Save on its way? -> true; or false, true the first time its answer has not come
function B:waiting(job, t)
    local j = self.jobs[job];
    if j == nil or j.sent == nil then return false; end
    if t <= j.sent.untilAt then return true; end
    j.sent = nil;
    j.err = 'No answer from the server to the last Save. Your changes are still here: press Save again.';
    return false, true;
end

-- ---------------------------------------------------------------- the server's lines (without "squadpanel:")
-- -> nil (not one of ours) | 'row' | 'card' | 'name' | 'names' | 'list', job, what it was ('saved', 'refused' or nil)
function B:line(payload)
    local slot, _, text = payload:match('^gw|(%d+)|(%d+)|(.*)$');
    if slot then
        slot = tonumber(slot);
        self.incoming[slot] = self.incoming[slot] or {};
        table.insert(self.incoming[slot], text);
        return 'row';
    end
    local card;
    slot, card = payload:match('^gwm|(%d+)|(%d+)$');
    if slot then self.cards[tonumber(slot)] = card; return 'card'; end
    local names;
    slot, names = payload:match('^gwn|(%d+)|(.*)$');
    if slot then
        slot = tonumber(slot);
        self.incomingNames = self.incomingNames or {};
        local list = self.incomingNames[slot] or {};
        self.incomingNames[slot] = list;
        for entry in names:gmatch('[^~]+') do
            local code, name = entry:match('^(%w+)=(.+)$');
            if code then list[#list + 1] = { code, name }; end
        end
        return 'name';
    end
    local job, count, out;
    slot, job, count, out = payload:match('^gwne|(%d+)|([^|]*)|(%d+)|([01])$');
    if slot then
        slot = tonumber(slot);
        local list = (self.incomingNames or {})[slot] or {};
        if self.incomingNames then self.incomingNames[slot] = nil; end
        local n = { job = job, whole = #list == tonumber(count), out = out == '1', whens = {}, statuses = {}, name = {} };
        for _, e in ipairs(list) do
            n.name[e[1]] = e[2];
            local into = e[1]:match('^st%d+$') and n.statuses or n.whens;
            into[#into + 1] = e;
        end
        self.names[slot] = n;
        return 'names', job;
    end
    local max, note;
    slot, count, max, job, note = payload:match('^gwe|(%d+)|(%d+)|(%d+)|([^|]*)|(.*)$');
    if slot == nil then return nil; end
    slot = tonumber(slot);
    local rows = self.incoming[slot] or {};
    self.incoming[slot] = nil;
    note = note ~= '-' and note or nil;
    local j = self:job(job);
    if #rows ~= tonumber(count) then
        j.broken = true;   -- (a line was lost: what was known stays; the tab asks again)
        return 'list', job;
    end
    local was = self:changed(job);
    j.broken, j.max = nil, tonumber(max) > 0 and tonumber(max) or 60;
    if tonumber(max) == 0 then   -- (no list on this map server)
        j.off, j.server, j.sent = note, j.server or {}, nil;
        return 'list', job;
    end
    j.off, j.server = nil, rows;
    if note then
        -- (a refused Save is answered under the job the mate has now: it is the Save that is on its way all the same)
        for name, other in pairs(self.jobs) do
            if other.sent and other.slot == slot then
                other.sent, other.err = nil, note;
                return 'list', name, 'refused';
            end
        end
        j.err = note;
        return 'list', job, 'refused';
    end
    if j.sent and same(M.join(M.split(rows)), M.join(M.split(j.sent.rows))) then
        local now = M.join(self:view(job));
        local edited = not same(now, j.sent.rows);   -- (changed again while the Save was on its way: that stays)
        j.sent, j.err = nil, nil;
        if not edited then j.draft = nil; end
        return 'list', job, 'saved';
    end
    if not was and j.sent == nil then j.draft = nil; end
    return 'list', job;
end

-- the name of a "when": from the server's lists, else its code
function B:whenName(slot, when)
    if when == nil then return 'Choose...'; end
    local n = self.names[slot];
    return M.MODE_NAME[when] or (n and n.name[when]) or when;
end

-- the "When" list: { { code, name, group } ... } whose name has the letters, in the groups' order; modes: with the modes
function B:choices(slot, needle, modes)
    needle = tostring(needle or ''):lower():gsub('^%s+', ''):gsub('%s+$', '');
    local by, out = {}, {};
    local function put(group, code, name)
        if needle == '' or name:lower():find(needle, 1, true) then
            by[group] = by[group] or {};
            table.insert(by[group], { code, name });
        end
    end
    if modes then for _, m in ipairs(M.MODES) do put('mode', m[1], m[2]); end end
    local n = self.names[slot];
    for _, e in ipairs(n and n.whens or {}) do put(M.groupOf(e[1]), e[1], e[2]); end
    local groups = { { 'mode', 'Modes' } };
    for _, g in ipairs(M.GROUPS) do groups[#groups + 1] = g; end
    for _, g in ipairs(groups) do
        for i, e in ipairs(by[g[1]] or {}) do out[#out + 1] = { e[1], e[2], i == 1 and g[2] or nil }; end
    end
    return out;
end

-- a condition in words
function B:condName(slot, cond)
    local parts = M.conds(cond);
    if parts == nil then return (tostring(cond or ''):gsub(',', ', ')); end
    local words = {};
    for i, p in ipairs(parts) do
        local c, v = M.COND[p[1]], p[2];
        local n = self.names[slot];
        if c.status then words[i] = c[2] .. ' ' .. ((v and n and n.name['st' .. v]) or tostring(v or '?'));
        else words[i] = c[2] .. (c.num and (' ' .. M.valueName(c, v)) or ''); end
    end
    return table.concat(words, ' and ');
end

return M;
