--[[
squadplan_bar.lua (servermenu 1.82c): the plan bar at the top of the Plan tab, the plan list, Check, New, Save as, Rename
and Share. Registers with squadplan.lua (plans1 only: without the server's word nothing here is drawn or sent).
Contract: PROTOCOL-plans1.md 4.1 and 5.1, with S1's changes (S1-SEAMS.md) and the owner's changes of 2026-12-16
(DESIGN-plan-menu.md, last section): a plan keeps itself (no plain Save, no "changed" marks); New and Save as ask a name.

  Plan: <name> v       the plan list: each plan with Load, Rename, Share, Delete (not General); the plan in use marked;
                       Load asks one thing, "With its members" or "Keep who is out"; the release's party presets (Load,
                       Make it a plan); a share code from someone else (Import)
  kept as you change it
  Check N              what the plan lacks here, each line with a button that opens its part
  New                  asks a name: !squad plan new <name>
  Save as...           asks a name: !squad plan save <name> (a copy of the plan in use, which becomes the plan in use)
  Rename               asks a name: !squad plan rename <new> (not General)
  Share...             the share code of the plan in use: !squad plan export <name> ui

Names: lower-case letters and digits, 16 at most, not a word of the plan commands (S1). A typed name the server would
refuse is refused here first, with the reason, and nothing is sent.
]]

local B = {
    NAME_MAX = 16,
    -- (S1-SEAMS.md, contract change 1) words that are not plan names
    RESERVED = { rename = true, preset = true, copy = true, empty = true, keep = true, members = true, general = true },
    CODE_PART = 80,      -- characters of a share code in one line to the server (a line holds 120 bytes)
    MAX_CODE = 64000,
    -- the Plan parts a Check line can open (P 4.1 alck part words)
    PARTS = { members = 'Members', defaults = 'Defaults', tactics = 'Tactics', marks = 'Marks', roles = 'Roles', support = 'Support', camp = 'Camp' },
};

local plan, K = nil, nil;
local st = nil;   -- what the bar's pop-ups hold between frames

local function fresh()
    return { buf = { new = { '' }, saveas = { '' }, rename = { '' }, listRename = { '' }, code = { '' }, codeName = { '' } },
             why = {}, loading = nil, renaming = nil, shareOf = nil, codeBefore = nil, codeShown = nil, checkCount = nil,
             importing = nil, copied = nil };
end

-- ---------------------------------------------------------------- names
-- -> the name to send (lower case), or nil and the reason it is refused
function B.name(text, plans)
    local name = tostring(text or ''):gsub('^%s+', ''):gsub('%s+$', ''):lower();
    if name == '' then return nil, 'Type a name first.'; end
    if not name:match('^[a-z0-9]+$') then return nil, 'A plan name is letters and digits only: no blanks or other signs.'; end
    if #name > B.NAME_MAX then return nil, string.format('A plan name is %d letters and digits at most.', B.NAME_MAX); end
    if B.RESERVED[name] then return nil, string.format('"%s" is a word of the plan commands: choose another name.', name); end
    for _, p in ipairs(plans or {}) do
        if p.name == name then return nil, string.format('There is a plan called %s already.', name); end
    end
    return name;
end

local function planName()
    local D = plan.data;
    local stored = D.plan and D.plan.name or nil;
    return plan.value('plan', stored or '-', 'name', stored);   -- (1.82h: a rename is kept by the plan it renames)
end

local function isGeneral()
    local D = plan.data;
    return D.plan ~= nil and D.plan.general == true;
end

-- ---------------------------------------------------------------- small pieces
local function input(id, buf, w, hint)
    local imgui = K.imgui;
    if not K.has('InputText') then K.dimText(hint or ''); return false; end
    local pushed = K.has('PushItemWidth');
    if pushed then imgui.PushItemWidth(K.px(w)); end
    local flags = K.G('ImGuiInputTextFlags_EnterReturnsTrue') or 0;
    local ok, entered = pcall(imgui.InputText, '##' .. id, buf, 33, flags);
    if pushed and K.has('PopItemWidth') then imgui.PopItemWidth(); end
    if not ok then error(entered, 0); end
    return entered == true and flags ~= 0;
end

local function closePopup()
    if K.has('CloseCurrentPopup') then K.imgui.CloseCurrentPopup(); end
end

local function openPopup(id)
    if K.has('OpenPopup') then K.imgui.OpenPopup('##' .. id); end
end

local function warn(text) K.wrapped(text, K.C.warn or K.C.gold); end

-- a name field with its button: -> the name once it is accepted (Enter or the button), else nil; a refused one says why
local function nameField(kind, buttonLabel, hint, plans)
    local imgui = K.imgui;
    K.dimText('Name');
    imgui.SameLine(0, 6);
    local entered = input('k2name' .. kind, st.buf[kind], 150, hint);
    K.tooltip('Lower-case letters and digits, ' .. B.NAME_MAX .. ' at most.');
    imgui.SameLine(0, 6);
    local clicked = K.button(buttonLabel, 'k2go' .. kind, 0, 0, 'go');
    local out = nil;
    if entered or clicked then
        local name, why = B.name(st.buf[kind][1], plans);
        st.why[kind] = why;
        out = name;
    end
    if st.why[kind] then warn(st.why[kind]); end
    return out;
end

-- ---------------------------------------------------------------- New, Save as, Rename
local function newBody()
    K.colorText(K.C.gold, 'New plan');
    local name = nameField('new', 'New', 'e.g. dynamis', plan.data.plans.list);
    K.wrapped('A fresh plan: a new plan\'s defaults, no tactics or marks. Whoever is out stays out and is in it. Tactics turn off and your active commands are cancelled.', K.C.dim);
    if name then
        -- (final review) a change of the plan in use waits behind the rows still to go (squadplan_rows.lua R.after)
        local after = plan.rows and plan.rows.after or function(_, fn) fn(); end;
        after(nil, function() plan.say('/say !squad plan new ' .. name); end);
        st.buf.new[1], st.why.new = '', nil;
        closePopup();
    end
end

local function saveAsBody()
    local current = planName() or 'this plan';
    K.colorText(K.C.gold, 'Save as');
    local name = nameField('saveas', 'Save as', 'e.g. kirin2', plan.data.plans.list);
    K.wrapped(string.format('Makes a copy of %s as it is now, and you carry on in the copy. %s stays as it is from here on. Nothing changes in play.', current, current), K.C.dim);
    if name then
        local after = plan.rows and plan.rows.after or function(_, fn) fn(); end;
        after(nil, function() plan.say('/say !squad plan save ' .. name); end);
        st.buf.saveas[1], st.why.saveas = '', nil;
        closePopup();
    end
end

local function renameBody()
    local current = planName() or 'this plan';
    K.colorText(K.C.gold, 'Rename ' .. current);
    local name = nameField('rename', 'Rename', 'a new name', plan.data.plans.list);
    if name then
        -- (one key and one pending record per plan being renamed)
        local old = (plan.data.plan and plan.data.plan.name) or '-';
        local after = plan.rows and plan.rows.after or function(_, fn) fn(); end;
        after(nil, function() plan.edit('plan', old, 'plan:rename:' .. old, '/say !squad plan rename ' .. name, { name = name }); end);
        st.buf.rename[1], st.why.rename = '', nil;
        closePopup();
    end
end

-- ---------------------------------------------------------------- Share
local function askCode(name)
    st.shareOf, st.codeBefore, st.codeShown, st.copied = name, plan.data.code, nil, nil;
    plan.ask(string.format('/say !squad plan export %s ui', name));
end

local function codeBlock()
    if st.shareOf == nil then return; end
    local imgui, C = K.imgui, K.C;
    local code = plan.data.code;
    if code == nil or code == st.codeBefore then K.dimText('Getting the share code of ' .. st.shareOf .. '...'); return; end
    K.colorText(C.gold, 'Share code of ' .. st.shareOf);
    if code.why then warn('No share code: ' .. code.why); return; end
    imgui.SameLine(0, 10);
    K.dimText(#code.text .. ' characters');
    imgui.SameLine(0, 10);
    local copied = st.copied and K.now() - st.copied < 2;
    if K.button(copied and 'Copied' or 'Copy', 'k2copy', 64, 0, 'go') then
        local ok = K.has('SetClipboardText') and pcall(imgui.SetClipboardText, code.text);
        st.copied = ok and K.now() or nil;
    end
    K.tooltip('Copies the code. Paste it into Discord or a message; the other player pastes it under "From someone else" in the plan list.');
    if st.codeShown ~= code then st.codeShown, st.codeBuf = code, { code.text }; end
    if K.has('InputTextMultiline') then
        pcall(imgui.InputTextMultiline, '##k2code', st.codeBuf, #code.text + 1, { K.px(420), K.px(48) }, K.G('ImGuiInputTextFlags_ReadOnly') or 0);
    else
        K.wrapped(code.text:sub(1, 300) .. (#code.text > 300 and ' ...' or ''), C.dim);
    end
end

local function shareBody()
    K.colorText(K.C.gold, 'Share');
    K.wrapped('The plan as a share code to paste in Discord: its places with the jobs they need, roles, marks and tactics. Your line-up is left out.', K.C.dim);
    codeBlock();
end

-- ---------------------------------------------------------------- the plan list
-- (1.82h) a share code goes in parts of 80 characters, 2.2 s apart: a long one takes minutes. The parts are fed to the queue
-- one at a time, only when nothing else waits there, so the player's other clicks go first; the plan list shows how far it
-- is and offers Cancel (nothing more is sent; the server keeps nothing of a code until its end line, and a new import starts
-- afresh)
local function sendCode(code, name)
    local lines = {};
    local parts = math.ceil(#code / B.CODE_PART);
    lines[1] = string.format('/say !squad plan code begin %d', parts);
    for i = 1, parts do
        lines[#lines + 1] = string.format('/say !squad plan code part %d %s', i, code:sub((i - 1) * B.CODE_PART + 1, i * B.CODE_PART));
    end
    lines[#lines + 1] = '/say !squad plan code end ' .. name;
    st.importing = { parts = parts, lines = lines, next = 1, at = K.now(), before = plan.data.imported, name = name };
end

-- once a frame: the next line of an import, when the queue is empty
function B.feedImport()
    local im = st and st.importing;
    if im == nil or im.lines == nil or im.next > #im.lines then return; end
    if #K.S.queue > 0 then return; end
    plan.say(im.lines[im.next]);
    im.next = im.next + 1;
    im.at = K.now();
end

function B.cancelImport()
    st.importing = nil;
    -- (a part already waiting in the queue goes too)
    for i = #K.S.queue, 1, -1 do
        if tostring(K.S.queue[i].command):find('^/say !squad plan code ') then table.remove(K.S.queue, i); end
    end
end

local function importBlock()
    local imgui, C = K.imgui, K.C;
    K.colorText(C.gold, 'From someone else');
    if K.has('InputTextMultiline') then
        pcall(imgui.InputTextMultiline, '##k2import', st.buf.code, B.MAX_CODE + 1, { K.px(300), K.px(36) });
    elseif K.has('InputText') then
        pcall(imgui.InputText, '##k2import', st.buf.code, B.MAX_CODE + 1);
    end
    K.tooltip('Paste a share code here (Ctrl+V).');
    imgui.SameLine(0, 6);
    local entered = input('k2importname', st.buf.codeName, 100, 'name');
    K.tooltip('The name the plan gets here: lower-case letters and digits, ' .. B.NAME_MAX .. ' at most.');
    imgui.SameLine(0, 6);
    local im = st.importing;
    local busy = im ~= nil and (im.next <= #im.lines or (K.now() - im.at < 20 and plan.data.imported == im.before));
    if busy and im.next <= #im.lines then
        K.dimText(string.format('importing %d of %d', im.next - 1, #im.lines));
        imgui.SameLine(0, 6);
        if K.button('Cancel', 'k2importcancel', 0, 0) then
            B.cancelImport();
            st.why.import = 'Import cancelled: nothing is saved from an unfinished code.';
            busy = false;
        end
        K.tooltip('Stops sending the code. Your other clicks go ahead of it meanwhile.');
        imgui.SameLine(0, 6);
    end
    if (K.button(busy and 'Sending...' or 'Import', 'k2importgo', 0, 0, busy and 'busy' or 'go') or entered) and not busy then
        local code = tostring(st.buf.code[1] or ''):gsub('%s+', '');
        local name, why = B.name(st.buf.codeName[1], plan.data.plans.list);
        if code == '' then why = 'Paste a share code first.';
        elseif not code:match('^AP%d[1-9A-HJ-NP-Za-km-z]+$') or #code > B.MAX_CODE then why = 'This is not a plan share code (one starts with AP1).'; end
        st.why.import = why;
        if why == nil then
            sendCode(code, name);
            st.buf.code[1], st.buf.codeName[1] = '', '';
        end
    end
    K.tooltip('Saves the plan from the code to your plans under this name.\nSends:  !squad plan code begin, its parts, end <name>');
    if st.why.import then warn(st.why.import); end
    local got = plan.data.imported;
    if got and K.now() - got.at < 20 and (st.importing == nil or got ~= st.importing.before) then
        if got.name then K.colorText(C.good or C.gold, 'Imported as ' .. got.name .. '.');
        else warn('Not imported: the reason is in the chat log.'); end
    end
end

local function slotsText(p)
    local n = (p.slots[1] or 0) + (p.slots[2] or 0) + (p.slots[3] or 0);
    if (p.slots[2] or 0) + (p.slots[3] or 0) > 0 then return string.format('alliance, %d places', n); end
    return string.format('one party, %d places', n);
end

local function loadQuestion(name)
    local imgui = K.imgui;
    K.dimText('Load ' .. name .. ':');
    imgui.SameLine(0, 6);
    if K.button('With its members (calls them; sends the others home)', 'k2loadmembers', 0, 0, 'go') then
        local after = plan.rows and plan.rows.after or function(_, fn) fn(); end;
        after(nil, function() plan.say(string.format('/say !squad plan load %s members', name)); end);
        st.loading = nil;
        closePopup();
    end
    K.tooltip('Calls its members and sends home who is out and not in it; everything else of the plan too. Who could not come stays in the plan (the chat says why).\nSends:  !squad plan load ' .. name .. ' members');
    imgui.SameLine(0, 4);
    if K.button('Keep who is out (they join party 1; nobody is called or sent home)', 'k2loadkeep', 0, 0) then
        local after = plan.rows and plan.rows.after or function(_, fn) fn(); end;
        after(nil, function() plan.say(string.format('/say !squad plan load %s keep', name)); end);
        st.loading = nil;
        closePopup();
    end
    K.tooltip('Everything of the plan but who is out: nobody is called or sent home.\nSends:  !squad plan load ' .. name .. ' keep');
    imgui.SameLine(0, 4);
    if K.button('Cancel', 'k2loadcancel', 0, 0) then st.loading = nil; end
    -- (server fix round: Load and New turn every tactic off and end orders given by hand; Save as changes nothing in play)
    K.dimText('Tactics turn off and your active commands are cancelled.');
end

local function renameRow(old)
    local imgui = K.imgui;
    K.dimText('New name for ' .. old);
    imgui.SameLine(0, 6);
    local entered = input('k2listrename', st.buf.listRename, 130, 'a new name');
    imgui.SameLine(0, 6);
    local clicked = K.button('Rename', 'k2listrenamego', 0, 0, 'go');
    imgui.SameLine(0, 4);
    if K.button('Cancel', 'k2listrenamecancel', 0, 0) then st.renaming, st.why.listRename = nil, nil; return; end
    if entered or clicked then
        local name, why = B.name(st.buf.listRename[1], plan.data.plans.list);
        st.why.listRename = why;
        if name then
            local after = plan.rows and plan.rows.after or function(_, fn) fn(); end;
            after(nil, function() plan.edit('plan', old, 'plan:rename:' .. old, string.format('/say !squad plan rename %s %s', old, name), { name = name }); end);
            st.renaming, st.buf.listRename[1] = nil, '';
        end
    end
    if st.why.listRename then warn(st.why.listRename); end
end

local function listBody()
    local imgui, C = K.imgui, K.C;
    local P = plan.data.plans;
    if P.at == nil then K.dimText('Loading...'); end
    for _, p in ipairs(P.list) do
        local shown = plan.value('plan', p.name, 'name', p.name);
        K.colorText(p.inUse and C.gold or C.text, shown);
        imgui.SameLine(K.px(140), 0);
        K.dimText((p.inUse and 'in use - ' or '') .. (p.general and 'General - ' or '') .. slotsText(p) .. (p.shared and ' - shared with you' or ''));
        imgui.SameLine(K.px(330), 0);
        if not p.inUse then
            if K.button('Load', 'k2load' .. p.name, 52, 0, st.loading == p.name and 'selected' or 'go') then
                st.loading = (st.loading ~= p.name) and p.name or nil;
            end
            K.tooltip('Makes ' .. p.name .. ' the plan in use: it asks whether its members come too.');
            imgui.SameLine(0, 4);
        end
        if not p.general then
            if K.button('Rename', 'k2rename' .. p.name, 60, 0, st.renaming == p.name and 'selected' or nil) then
                st.renaming = (st.renaming ~= p.name) and p.name or nil;
                st.buf.listRename[1], st.why.listRename = '', nil;
            end
            K.tooltip('Gives ' .. p.name .. ' another name.  !squad plan rename ' .. p.name .. ' <new>');
            imgui.SameLine(0, 4);
        end
        if K.button('Share', 'k2share' .. p.name, 52, 0, st.shareOf == p.name and 'selected' or nil) then askCode(p.name); end
        K.tooltip('Its share code, to paste in Discord.  !squad plan export ' .. p.name .. ' ui');
        if not p.general then
            imgui.SameLine(0, 4);
            if plan.confirm('Delete', 'k2del' .. p.name, 56) then
                local after = plan.rows and plan.rows.after or function(_, fn) fn(); end;
                after(nil, function() plan.say('/say !squad plan delete ' .. p.name); end);
            end
            K.tooltip('Deletes ' .. p.name .. (p.inUse and ' (General becomes the plan in use)' or '') .. '. Click twice.\nSends:  !squad plan delete ' .. p.name);
        end
        if st.loading == p.name then loadQuestion(p.name); end
        if st.renaming == p.name then renameRow(p.name); end
    end
    if #P.presets > 0 then
        K.gap(K.X.sv(4));
        K.colorText(C.gold, 'Party presets from before');
        imgui.SameLine(0, 8);
        K.dimText('(members, jobs and Rule Sets)');
        for _, pr in ipairs(P.presets) do
            K.colorText(C.text, pr.name or ('preset ' .. tostring(pr.n)));
            imgui.SameLine(K.px(140), 0);
            K.dimText(table.concat(pr.names or {}, ', '));
            imgui.SameLine(K.px(330), 0);
            if K.button('Load', 'k2preset' .. tostring(pr.n), 52, 0) then
                plan.say(string.format('/say !squad preset call %d', pr.n));
                closePopup();
            end
            K.tooltip('Calls the preset\'s members with their jobs, as before.\nSends:  !squad preset call ' .. tostring(pr.n));
            imgui.SameLine(0, 4);
            if plan.confirm('Delete', 'k2presetdel' .. tostring(pr.n), 0, nil, pr.n) then plan.say(string.format('/say !squad preset delete %d', pr.n)); plan.ask('/say !squad plan ui plans'); end
            K.tooltip('Deletes the preset. Your squadmates and plans are not changed. Click twice.\nSends:  !squad preset delete ' .. tostring(pr.n));
            imgui.SameLine(0, 4);
            if K.button('Make it a plan', 'k2presetplan' .. tostring(pr.n), 0, 0) then
                plan.say(string.format('/say !squad plan preset %d', pr.n));
            end
            K.tooltip('Makes a plan with the preset\'s members, their main and sub jobs and each one\'s Rule Set. A member who is out on that job also brings its settings (Range, Attack, ' .. (plan.round4() and '' or 'Position, ') .. 'Wait, roles, After a Raise). Food stays with the preset.\nSends:  !squad plan preset ' .. tostring(pr.n));
        end
    end
    K.gap(K.X.sv(4));
    importBlock();
    codeBlock();
end

-- ---------------------------------------------------------------- Check
local function checkBody()
    local imgui, C = K.imgui, K.C;
    local D = plan.data;
    -- (P 3: asked again when al's count changes while it is open)
    local count = D.plan and D.plan.checks or nil;
    if count ~= nil and st.checkCount ~= nil and count ~= st.checkCount then plan.ask('/say !squad plan check ui'); end
    st.checkCount = count;
    K.colorText(C.gold, 'Check');
    imgui.SameLine(0, 8);
    K.dimText('what this plan lacks here; nothing is changed by looking');
    if D.check.at == nil then K.dimText('Loading...'); return; end
    if #D.check.lines == 0 then K.colorText(C.good or C.gold, 'Nothing is missing.'); end
    for i, l in ipairs(D.check.lines) do
        -- (1.85a) the server cuts a long line into parts, each further one starting with "... ": they go on under the first, with no
        -- mark and no button of their own
        local more = i > 1 and l.text:match('^%.%.%. (.*)$') or nil;
        if more and K.has('Dummy') then imgui.Dummy({ K.X.textW('!'), 1 }); else K.colorText(C.warn or C.gold, more and ' ' or '!'); end
        imgui.SameLine(0, 6);
        K.colorText(C.text, more or l.text);
        local part = not more and l.part and B.PARTS[l.part];
        if part then
            imgui.SameLine(0, 8);
            if K.button(part, 'k2checkjump' .. i, 0, 0) then
                plan.setPart(part);
                closePopup();
            end
            K.tooltip('Opens ' .. part .. (l.who and (' (' .. l.who .. ')') or '') .. '.');
        end
    end
end

-- ---------------------------------------------------------------- the bar
local function draw()
    local imgui, C = K.imgui, K.C;
    local D = plan.data;
    local name = planName();
    if K.has('AlignTextToFramePadding') then imgui.AlignTextToFramePadding(); end
    K.dimText('Plan:');
    imgui.SameLine(0, 6);
    -- (1.83a) the plan's name is a dropdown field (the framework's combo); its list is the plans pop-out (each plan has its
    -- own Load / Rename / Share / Delete, so it is a pop-out, not a list of words). Opened: the list is asked for
    plan.style.dropdown('k2plan', name or '...', nil, function(opened)
        if opened then
            st.loading, st.renaming = nil, nil;
            plan.ask('/say !squad plan ui plans');
        end
        listBody();
    end, { title = 'Your plans', sub = 'load, rename, share, delete, import', popW = 580,
           tip = 'Your plans: load another, rename, share, delete, import a share code.' });
    imgui.SameLine(0, 8);
    K.dimText('Changes autosave');
    K.tooltip('Every change is saved at once. Save as makes a copy and switches to it.');
    local checks = D.plan and D.plan.checks or 0;
    K.X.right(330);
    if K.button(checks > 0 and string.format('Check %d', checks) or 'Check', 'k2check', 0, 0, checks > 0 and 'on' or nil) then
        st.checkCount = nil;
        plan.ask('/say !squad plan check ui');
        openPopup('k2checkpop');
    end
    K.tooltip('What this plan lacks here, each with a button to its part.');
    plan.popup('k2checkpop', checkBody);
    imgui.SameLine(0, 4);
    if K.button('New', 'k2new', 0, 0) then st.why.new = nil; openPopup('k2newpop'); end
    K.tooltip('A fresh plan with a new plan\'s defaults.  !squad plan new <name>');
    plan.popup('k2newpop', newBody);
    imgui.SameLine(0, 4);
    if K.button('Save as...', 'k2saveas', 0, 0) then st.why.saveas = nil; openPopup('k2saveaspop'); end
    K.tooltip('A copy of this plan under a new name, which becomes the plan in use.  !squad plan save <name>');
    plan.popup('k2saveaspop', saveAsBody);
    imgui.SameLine(0, 4);
    local general = isGeneral();
    if K.button('Rename', 'k2renamebar', 0, 0, general and 'busy' or nil) then st.why.rename = nil; openPopup('k2renamepop'); end
    K.tooltip(general and 'General cannot be renamed: Save as makes a copy with a name of yours.' or 'Gives this plan another name.  !squad plan rename <name>');
    plan.popup('k2renamepop', renameBody);
    imgui.SameLine(0, 4);
    if K.button('Share...', 'k2sharebar', 0, 0) then
        if name then askCode(name); end
        openPopup('k2sharepop');
    end
    K.tooltip('This plan as a share code.  !squad plan export <name> ui');
    plan.popup('k2sharepop', shareBody);
    -- a plan command the server refused (alno|plan): its reason for 5 s
    local r = plan.refusal('plan', (plan.data.plan and plan.data.plan.name) or '-') or plan.refusal('plan', '-') or plan.refusal('plan', nil);
    if r then warn(r.why); end
end

local function guarded()
    if not plan.on() then return; end
    draw();
end

function B.init(p)
    plan, K = p, p.K;
    st = fresh();
    B.state = function() return st; end
    p.registerPlanBar(guarded);
    p.registerBar(B.feedImport);   -- (also with the plan list closed: an import goes on)
    -- (fix round 2) another character logged in: an import of the last one's stops
    p.onAnswer(function(what) if what == 'reset' then B.cancelImport(); end end)
end

return B;
