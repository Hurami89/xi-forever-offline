--[[
Trove for squadtrade: reads the account's Trove (!trove rows) and takes one piece out of it, so !squad give can have it.
put() stores a piece squadtrade took out again, when the squad did not use it up.
trove_protocol.lua is an identical copy of XITrove's protocol.lua (so squadtrade still loads without XITrove).
No game or ImGui code. The caller sends what next() returns (a "!trove ..." command) and hands every chat line to line().

A take or a put that gets no answer is never sent twice: the server is asked to cancel it ("void"). Cancelled: nothing moved.
Too late to cancel: it was carried out.
]]

local REPLY_WAIT = 10;
local PAGE = 200;

local M = {};

function M.new(P, seed)
    local T = { rows = {}, status = 'idle', message = nil, count = 0 };
    local scope, cur, read, take = nil, nil, nil, nil;
    local serial, base = 0, string.format('%x', math.floor(tonumber(seed) or 0) % 2176782336);

    local function newTag() serial = serial + 1; return string.format('sq%06x', serial % 16777216); end

    local function failRead(text)
        read = nil;
        T.status, T.message = 'error', text;
    end

    local function endTake(ok, text, slot)
        local job = take;
        take = nil;
        if job then job.done(ok, text, slot); end
    end

    function T.reset()
        scope, cur, read, take = nil, nil, nil, nil;
        T.rows, T.status, T.message, T.count = {}, 'idle', nil, 0;
    end

    -- read the whole Trove (again); what was read before stays listed until the new list is complete
    function T.refresh()
        if read then return; end
        read = { rows = {}, after = 0, rev = nil, restarts = 0, tries = 0 };
        scope = nil;
        T.status, T.message, T.count = 'reading', nil, 0;
    end

    -- take `qty` of a stored row into the inventory; done(ok, text) is called once
    local function begin(kind, job)
        if take then return false; end
        serial = serial + 1;
        job.kind, job.reqid, job.voids, job.stage = kind, string.format('sqt-%s-%d', base, serial), 0, kind;
        take = job;
        return true;
    end

    -- done(ok, text, slot): slot is the inventory slot it arrived in, when the server's answer named it
    function T.take(row, qty, done)
        return begin('take', { row = row, qty = qty or 1, done = done });
    end

    -- store one of inventory slot `slot` again; row: the stored row it came out of. done(ok, text)
    function T.put(slot, row, done)
        if not begin('put', { slot = slot, row = row, qty = 1, done = done }) then return false; end
        take.stage = 'inv';   -- (the server names the stack by a fingerprint: asked first)
        return true;
    end

    -- the next command to send, or nil. allowRead: false while something else should go first (a take never waits).
    function T.next(t, allowRead)
        if cur then return nil; end
        local op, args;
        if take then
            if scope == nil then op, args = 'info', {};
            elseif take.row.scope and take.row.scope ~= scope then
                endTake(false, 'The world or character changed. Refresh and check your inventory.');
                return nil;
            elseif take.stage == 'void' then op, args = 'void', { take.reqid };
            elseif take.stage == 'inv' then op, args = 'inv', { take.slot };
            elseif take.stage == 'put' then op, args = 'put', { take.reqid, take.slot, take.row.itemId, take.qty, take.fp };
            else op, args = 'take', { take.reqid, take.row.id, take.row.itemId, take.qty };
            end
        elseif read and allowRead then
            if scope == nil then op, args = 'info', {};
            else op, args = 'rows', { read.after, PAGE };
            end
        else
            return nil;
        end
        local tag = newTag();
        local body = P.body(tag, op, args, scope);
        if body == nil then
            if take then endTake(false, 'The Trove request could not be made.'); else failRead('The Trove request could not be made.'); end
            return nil;
        end
        cur = { op = op, tag = tag, asm = P.assembler(tag), deadline = t + REPLY_WAIT, forTake = take ~= nil };
        return P.COMMAND .. ' ' .. body;
    end

    local function noAnswer()
        local was = cur;
        cur = nil;
        if was.forTake and take then
            if was.op == 'take' or was.op == 'put' then
                take.stage = 'void';
            elseif was.op == 'void' and take.voids < 2 then
                take.voids = take.voids + 1;
            elseif was.op == 'void' then
                endTake(false, 'No answer from the server. Check /trove and your inventory before trying again.');
            else
                endTake(false, 'No answer from the Trove. Nothing was moved.');
            end
        elseif read then
            read.tries = read.tries + 1;
            if read.tries > 2 then failRead('No answer from the Trove. Press Refresh to try again.'); end
        end
    end

    local function onResult(was, r)
        if not r.ok then
            if was.forTake and take then
                if r.code == 'epoch' then
                    -- A row or request id from one character must never be replayed under another scope.
                    scope, T.rows = nil, {};
                    failRead(P.message(r.code));
                    endTake(false, T.message);
                elseif (was.op == 'take' or was.op == 'put') and P.UNCERTAIN[r.code] then
                    take.stage = 'void';
                else
                    endTake(false, P.message(r.code));
                end
            elseif read then
                if r.code == 'epoch' or r.code == 'busy' then
                    read.restarts, scope = read.restarts + 1, nil;
                    read.rows, read.after, read.rev = {}, 0, nil;
                    if read.restarts > 3 then failRead(P.message(r.code)); end
                else
                    if P.UNAVAILABLE[r.code] then T.rows = {}; end
                    failRead(P.message(r.code));
                end
            end
            return;
        end
        if was.op == 'info' then
            scope = r.scope;
        elseif was.op == 'take' then
            endTake(true, nil, r.slot);
        elseif was.op == 'inv' and take then
            if r.slot ~= take.slot or r.itemId ~= take.row.itemId then endTake(false, 'Another item is in that inventory slot now. Nothing was moved.');
            else take.fp, take.stage = r.fp, 'put';
            end
        elseif was.op == 'put' and take then
            T.stored(r.row, take.row);
            endTake(true);
        elseif was.op == 'void' then
            if r.voided then
                endTake(false, string.format('The Trove did not answer in time, so the %s was cancelled. Nothing was moved.',
                    take.kind == 'put' and 'deposit' or 'withdrawal'));
            else
                -- it was carried out after all (a deposit's new row is not known: read the list again)
                local stored = take.kind == 'put';
                endTake(true);
                if stored then T.refresh(); end
            end
        elseif was.op == 'rows' and read then
            if read.rev ~= nil and r.rev ~= read.rev then
                -- the Trove changed between two pages: start over
                read.restarts = read.restarts + 1;
                read.rows, read.after, read.rev = {}, 0, nil;
                if read.restarts > 3 then failRead('The Trove kept changing while it was read. Press Refresh.'); end
                return;
            end
            read.rev, read.tries = r.rev, 0;
            for _, row in ipairs(r.rows) do
                row.scope = scope;
                read.rows[#read.rows + 1] = row;
            end
            T.count = #read.rows;
            if r.more then
                read.after = r.last;
            else
                T.rows, T.status, T.message = read.rows, 'ready', nil;
                read = nil;
            end
        end
    end

    -- a chat line, colour codes and timestamp allowed. true: it answers one of our requests (hide it).
    function T.line(message, t)
        local p, ptag = P.parse(P.plain(message));
        if p == nil then return false; end
        local tag = (p and p.tag) or ptag;
        if tag == nil or tag:sub(1, 2) ~= 'sq' then return false; end
        if cur == nil or tag ~= cur.tag then return true; end   -- (a late answer of ours)
        cur.deadline = t + REPLY_WAIT;
        local verdict = p == false and 'bad' or cur.asm.add(p);
        if verdict == 'bad' then
            noAnswer();
        elseif verdict == 'done' then
            local was = cur;
            local result = P.decode(was.op, was.asm.result());
            -- The protocol decoder accepts several kinds of transfer. Match this exact operation.
            if result and result.ok and take and was.forTake then
                if was.op == 'take' or was.op == 'put' then
                    if result.reqid ~= take.reqid or result.op ~= was.op or result.qty ~= take.qty
                        or (was.op == 'take' and result.row ~= take.row.id)
                        or (was.op == 'put' and result.slot ~= take.slot) then
                        result = nil;
                    end
                elseif was.op == 'void' and result.reqid ~= take.reqid then
                    result = nil;
                end
            end
            if result == nil then
                noAnswer();
            else
                cur = nil;
                onResult(was, result);
            end
        end
        return true;
    end

    function T.tick(t)
        if cur and t > cur.deadline then noAnswer(); end
    end

    -- the listed row after a put
    function T.stored(rowId, from)
        local found = false;
        for _, row in ipairs(T.rows) do
            if row.id == rowId then row.qty, found = row.qty + 1, true; break; end
        end
        if not found then
            T.rows[#T.rows + 1] = { id = rowId, itemId = from.itemId, qty = 1, extra = from.extra, signed = from.signed, scope = from.scope };
        end
        if read then read.rows, read.after, read.rev = {}, 0, nil; end
    end

    -- the listed row after a take (the next Refresh reads the server's own numbers)
    function T.used(rowId, qty)
        for i, row in ipairs(T.rows) do
            if row.id == rowId then
                row.qty = row.qty - qty;
                if row.qty <= 0 then table.remove(T.rows, i); end
                break;
            end
        end
        -- a read under way may hold the old numbers: begin it again
        if read then read.rows, read.after, read.rev = {}, 0, nil; end
    end

    return T;
end

return M;
