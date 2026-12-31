--[[
squadplan_roles.lua (servermenu 1.82d): Plan > Roles, drawn only with the server's word plans1 (squadplan.lua loads it and
calls init; without plans1 nothing here is drawn or sent).

  party roles   what Tank, Melee, Mage, Ranged and Healer mean in a rule's target, per member (kept in the plan per member
                and per job). Read from the members' almb lines (proles: chosen / by job); changed with
                !squad plan role <Name> <tank,melee,mage,ranged,healer | auto> (P 5.5, D17). (The Gambits window's own prl / prs
                lines travel on the Gambits add-on's channel, which this menu does not read; the server writes both into
                the same store.) "By job" ticked = nothing chosen: the role is read from the main job
  turn orders   Tanks, Sleepers, Stunners, Raisers, Two-hours, Dispellers (1.95): who goes first where one member should act at a time. Read from
                alr (named by the player) or alrl (read from jobs and spells); changed with !squad role <role> <names in
                turn order> | <role> off (squadally.lua M.turnNames / M.setTurn, the same the members' click menu uses)
]]

local M = {
    COLUMNS = { { 'Member', 112 }, { 'Job', 110, min = 84 }, { 'Tank', 46 }, { 'Melee', 46 }, { 'Mage', 46 }, { 'Ranged', 50 }, { 'Healer', 50 },
                { 'By job', 50 } },
    LETTERS = { 'T', 'M', 'C', 'R', 'H' },
    WORDS = { T = 'tank', M = 'melee', C = 'mage', R = 'ranged', H = 'healer' },
    ORDERS = { { 'tanks', 'Tanks', 'the first is the main tank; Swap tank rotates' },
               { 'sleepers', 'Sleepers', 'take turns on adds' },
               { 'stunners', 'Stunners', 'take turns on area moves' },
               { 'raisers', 'Raisers', 'one per fallen member' },
               { '2hr', 'Two-hours', 'the order "/p 2hr" calls them in' },
               -- (1.95, 2026-12-30) only from a server with the word allydispel1: rules marked "in turn" that cast Dispel, Magic
               -- Finale, Blank Gaze or Geist Wall go by this order (before, by the stunners')
               { 'dispellers', 'Dispellers', 'take turns on Dispel and Finale', cap = 'allydispel1' } },
};

local plan, K = nil, nil;

local function has(letters, l) return tostring(letters or ''):find(l, 1, true) ~= nil; end

-- the letters shown for a member: chosen (A = none chosen: by job), the by-job letters, a change on its way shown at once
function M.shown(r)
    local chosen = plan.value('role', r.name, 'proles', r.proles or 'A') or 'A';
    return chosen, r.roleBy or '';
end

-- a role ticked or unticked: from the by-job letters when nothing was chosen; nothing left = by job again
function M.toggle(r, letter)
    local chosen, byJob = M.shown(r);
    local from = (chosen == 'A') and byJob or chosen;
    local out = {};
    for _, l in ipairs(M.LETTERS) do
        local on = has(from, l);
        if l == letter then on = not on; end
        if on then out[#out + 1] = l; end
    end
    M.set(r, #out > 0 and table.concat(out) or 'A');
end

function M.set(r, letters)
    local words = {};
    for l in letters:gmatch('[TMCRH]') do words[#words + 1] = M.WORDS[l]; end
    -- (your own row: !squad plan role me ...)
    local line = string.format('/say !squad plan role %s %s', r.kind == 'y' and 'me' or r.name, #words > 0 and table.concat(words, ',') or 'auto');
    local ok, why = plan.edit('role', r.name, 'role:' .. r.name, line, { proles = letters });
    if not ok then M.notice = { text = 'Not sent: ' .. tostring(why), at = K.now() }; end
end

-- a tick box (a button where the binding has no Checkbox) -> clicked
local function tick(id, on, tip)
    local clicked = false;
    if K.has('Checkbox') then
        local box = { on };
        clicked = K.imgui.Checkbox('##' .. id, box) == true and box[1] ~= on;
    else
        clicked = K.button(on and 'X' or '-', id, 22, 0, on and 'on' or nil);
    end
    K.tooltip(tip);
    return clicked;
end

local function partyRoles()
    local imgui, C = K.imgui, K.C;
    K.colorText(C.gold, 'Party roles');
    K.wrapped('What "Tank", "Healer", "Mage" mean in a rule\'s target. Until you tick one, it is read from the job.', C.dim);
    local list = plan.data.members.list;
    local rows = #list;
    -- (your own row first, as in the members' list: your party roles count for the rules of everyone else)
    plan.table('k3roles', M.COLUMNS, { height = math.min(rows + 1, 10) * K.px(24) + K.px(6), freeze = 1 }, function(T)
        for _, r in ipairs(list) do
            local who = r.kind == 'y' and 'me' or r.name;
            do
                T.row(); T.col();
                K.colorText(r.kind == 'y' and C.gold or (C.text or C.gold), r.name);
                if r.kind == 'y' then K.tooltip('You. A rule of a member that targets a "Tank" or a "Healer" counts you by these.'); end
                if plan.sending('role', r.name) then imgui.SameLine(0, 4); K.dimText('...'); end
                local refused = plan.refusal('role', r.name);
                if refused then imgui.SameLine(0, 4); plan.tag('!', C.warn); K.tooltip(tostring(refused.why)); end
                T.col();
                K.colorText(C.gold, plan.jobText(r.job, r.lvl, r.sub, r.slvl));
                local chosen, byJob = M.shown(r);
                local auto = chosen == 'A';
                for _, l in ipairs(M.LETTERS) do
                    T.col();
                    local on = has(auto and byJob or chosen, l);
                    if tick('k3pr' .. l .. r.name, on, string.format('%s as %s%s.\nChat: !squad plan role %s <tank,melee,mage,ranged,healer | auto>',
                        r.name, M.WORDS[l], auto and ' (read from its job: a tick makes it yours)' or '', who)) then
                        M.toggle(r, l);
                    end
                end
                T.col();
                if tick('k3prA' .. r.name, auto, auto and string.format('%s\'s roles are read from its main job.', r.name)
                    or string.format('Click: %s\'s roles are read from its main job again.\nChat: !squad plan role %s auto', r.name, who)) and not auto then
                    M.set(r, 'A');
                end
            end
        end
    end);
    if M.notice and K.now() - M.notice.at < plan.REFUSED_SHOWN then K.colorText(C.warn or C.gold, M.notice.text); end
end

-- ---------------------------------------------------------------- turn orders
local function changeBody(role, label)
    local imgui, C, ally = K.imgui, K.C, K.ally;
    local names = ally.turnNames(plan, role);
    K.colorText(C.gold, label);
    imgui.SameLine(0, 6);
    K.dimText('in turn order');
    for i, name in ipairs(names) do
        K.dimText(string.format('%d %s', i, name));
        imgui.SameLine(K.px(130), 0);
        -- (1.83b, F8) up and down arrows, not "Earlier"
        for _, d in ipairs({ { 'up', -1, 'k3turnup' }, { 'down', 1, 'k3turndn' } }) do
            local to = i + d[2];
            if plan.style.arrow(d[3] .. role .. name, d[1], to >= 1 and to <= #names) then
                local out = {};
                for j, other in ipairs(names) do out[j] = other; end
                out[i], out[to] = out[to], out[i];
                ally.setTurn(plan, role, out);
            end
            K.tooltip(d[1] == 'up' and 'Move up: it takes its turn earlier.' or 'Move down: it takes its turn later.');
            imgui.SameLine(0, 2);
        end
        imgui.SameLine(0, 4);
        if K.button('Remove', 'k3turnrm' .. role .. name, 60, 0) then
            local out = {};
            for _, other in ipairs(names) do if other ~= name then out[#out + 1] = other; end end
            ally.setTurn(plan, role, out);
        end
    end
    -- add: the members of the plan not in it yet
    local inIt = {};
    for _, name in ipairs(names) do inIt[name:lower()] = true; end
    local items = {};
    for _, r in ipairs(plan.data.members.list) do
        if r.kind ~= 'y' and not inIt[r.name:lower()] then items[#items + 1] = r.name; end
    end
    if #items > 0 then
        local p = plan.combo('k3turnadd' .. role, 'Add...', items, 140);
        if p then
            local out = {};
            for j, other in ipairs(names) do out[j] = other; end
            out[#out + 1] = p;
            ally.setTurn(plan, role, out);
        end
        K.tooltip('Adds a member at the end of the turn order.');
    end
    imgui.SameLine(0, 8);
    if K.button('By job', 'k3turnoff' .. role, 0, 0) then ally.setTurn(plan, role, {}); end
    K.tooltip(string.format('Nobody named: read from jobs and spells again.\nChat: !squad role %s off', role));
    if ally.turnWhy and K.now() - ally.turnWhy.at < plan.REFUSED_SHOWN then K.colorText(C.warn or C.gold, 'Not sent: ' .. tostring(ally.turnWhy.text)); end
    K.dimText(string.format('Chat: !squad role %s <names in turn order>', role));
end

local function turnOrders()
    local imgui, C, ally = K.imgui, K.C, K.ally;
    K.colorText(C.gold, 'Turn orders');
    imgui.SameLine(0, 8);
    K.dimText('who goes first where one member should act at a time');
    plan.table('k3turns', { { 'Order', 80 }, { 'Members, in order', 300, min = 130, grow = true }, { '', 230, min = 200 }, { '', 80, fit = { 'Change...' } } }, { height = 0, freeze = 1 }, function(T)
        for _, o in ipairs(M.ORDERS) do if o.cap == nil or (K.X.caps ~= nil and K.X.caps[o.cap] == true) then
            local role, label, note = o[1], o[2], o[3];
            local names, byJob = ally.turnNames(plan, role);
            T.row(); T.col();
            K.colorText(C.text or C.gold, label);
            T.col();
            if #names == 0 then
                K.dimText(byJob and 'by job' or 'nobody named');
            else
                local shown = {};
                for i, name in ipairs(names) do shown[i] = string.format('%d %s', i, name); end
                K.colorText(C.text or C.gold, table.concat(shown, ' - '));
                K.tooltip(table.concat(shown, ' - '));
            end
            T.col();
            K.dimText(note .. (byJob and #names > 0 and '; by job' or ''));
            K.tooltip(note);
            T.col();
            if K.button('Change...', 'k3turn' .. role, 0, 0) and K.has('OpenPopup') then imgui.OpenPopup('##k3turnpop' .. role); end
            plan.popup('k3turnpop' .. role, function() changeBody(role, label); end);
        end end
    end);
end

function M.draw()
    if not plan.on() then return; end
    if #plan.data.members.list == 0 then plan.placeholder('Loading the plan...'); return; end
    partyRoles();
    K.gap(K.X.sv(6));
    turnOrders();
end

function M.init(p)
    plan, K = p, p.K;
    p.registerPart('Roles', M.draw);
    p.roles = M;   -- (tests)
end

return M;
