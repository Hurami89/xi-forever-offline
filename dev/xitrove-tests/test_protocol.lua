-- XITrove addon: protocol.lua on its own (no game, no server). Runs under LuaJIT and Lua 5.4.
local here = (arg and arg[0] or ''):match('^(.*)[/\\]') or '.'
local ADDON = os.getenv('XITROVE_ADDON_DIR') or (here .. '/../../addons-src/XITrove')
local P = dofile(ADDON .. '/protocol.lua')

local failures, checks = 0, 0
local function check(cond, what)
    checks = checks + 1
    if not cond then
        failures = failures + 1
        print('  FAIL: ' .. tostring(what))
    end
end

local function section(name)
    print('== ' .. name)
end

local function answer(tag, bodies)
    local lines = {}
    for i, b in ipairs(bodies) do
        lines[#lines + 1] = P.parse('XT1|' .. tag .. '|' .. i .. '|' .. b)
    end

    return lines
end

section('request lines')
do
    check(P.body('abcd1', 'info', {}) == '2 abcd1 info', 'info body')
    check(P.body('abcd1', 'put', { 'xabc-1', 3, 4098, 12, '0123456789abcdef' }, 'fedcba9876543210') == '2 abcd1 put fedcba9876543210 xabc-1 3 4098 12 0123456789abcdef', 'put body')
    -- protocol 2: a request that must carry the scope is not built without a well-formed one
    for _, op in ipairs({ 'put', 'take', 'stat', 'void' }) do
        check(P.body('abcd1', op, { 'xabc-1' }) == nil and P.body('abcd1', op, { 'xabc-1' }, '') == nil and P.body('abcd1', op, { 'xabc-1' }, 'FEDCBA9876543210') == nil
            and P.body('abcd1', op, { 'xabc-1' }, 'fedcba987654321') == nil and P.body('abcd1', op, { 'xabc-1' }, 'fedcba9876543210 x') == nil, op .. ' without a scope')
    end

    check(P.body('abcd1', 'stat', { 'xabc-1' }, 'fedcba9876543210') == '2 abcd1 stat fedcba9876543210 xabc-1', 'stat body')
    check(P.body('abcd1', 'void', { 'xabc-1' }, 'fedcba9876543210') == '2 abcd1 void fedcba9876543210 xabc-1', 'void body')
    check(P.body('abcd1', 'take', { 'xabc-1', 7, 4098, 2 }, 'fedcba9876543210') == '2 abcd1 take fedcba9876543210 xabc-1 7 4098 2', 'take body')
    check(P.body('abcd1', 'page', { 0, 20 }, 'fedcba9876543210') == '2 abcd1 page 0 20', 'a reading request carries no scope')
    check(#P.body('abcdefghi1', 'put', { string.rep('a', 32), 80, 65534, 4294967295, '0123456789abcdef' }, 'fedcba9876543210') <= P.MAX_LINE, 'the longest put fits the line limit')
    check(P.message('epoch') ~= P.message('nosuchcode') and P.VERSION == 2, 'epoch has its own message; version 2')
    check(P.line('2 abcd1 info') == '/say !trove 2 abcd1 info', 'chat line')
    check(P.body('ab', 'info', {}) == nil, 'short tag')
    check(P.body('ABCD1', 'info', {}) == nil, 'upper-case tag')
    check(P.body('abcd1', 'in fo', {}) == nil, 'op with a space')
    check(P.body('abcd1', 'page', { 1.5, 2 }) == nil, 'fraction')
    check(P.body('abcd1', 'page', { -1, 2 }) == nil, 'negative')
    check(P.body('abcd1', 'stat', { 'a b' }, 'fedcba9876543210') == nil, 'argument with a space')
    check(P.body('abcd1', 'stat', { 'a|b' }, 'fedcba9876543210') == nil, 'argument with a bar')
    check(P.body('abcd1', 'stat', { 'a\nb' }, 'fedcba9876543210') == nil, 'argument with a newline')
    check(P.body('abcd1', 'stat', { string.rep('a', 120) }, 'fedcba9876543210') == nil, 'too long')
    check(P.body('abcd1', 'page', { 4294967295, 20 }) == '2 abcd1 page 4294967295 20', 'large number written in full')
    check(P.valid_reqid('x1-ab_C') and not P.valid_reqid('') and not P.valid_reqid(string.rep('a', 33)) and not P.valid_reqid('a b'), 'request ids')
end

section('what is a protocol line')
do
    check(P.parse('Bob : XT1|abcd1|end|1') == nil, 'say of another player')
    check(P.parse('(Bob) XT1|abcd1|end|1') == nil, 'party chat')
    check(P.parse('Bob>> XT1|abcd1|end|1') == nil, 'tell')
    check(P.parse(' XT1|abcd1|end|1') == nil, 'leading space (parse gets cleaned text)')
    check(P.parse('XT2|abcd1|end|1') == nil, 'another version prefix')
    check(P.parse(nil) == nil and P.parse(42) == nil, 'not text')
    check(P.parse('XT1|ab|end|1') == false, 'bad tag')
    check(P.parse('XT1|abcd1|end|x') == false, 'bad count')
    check(P.parse('XT1|abcd1|end|1|2') == false, 'end with extra fields')
    check(P.parse('XT1|abcd1|0|info') == false, 'line 0')
    check(P.parse('XT1|abcd1|65|info') == false, 'line above the limit')
    check(P.parse('XT1|abcd1|1|INFO|x') == false, 'bad kind')
    check(P.parse('XT1|abcd1|1|info|a\tb') == false, 'control character')
    check(P.parse('XT1|abcd1|1|info|' .. string.rep('a', 200)) == false, 'oversize line')
    local p = P.parse('XT1|abcd1|2|row|5|4096|12|-')
    check(p and p.tag == 'abcd1' and p.n == 2 and p.kind == 'row' and #p.fields == 4 and p.fields[4] == '-', 'a row line')
    local e = P.parse('XT1|abcd1|end|3')
    check(e and e.last and e.count == 3, 'an end line')
    check(P.plain('\30\81[22:41:16]\30\1 XT1|abcd1|end|1  ') == 'XT1|abcd1|end|1', 'colour codes and a timestamp are removed')
    check(P.plain('\0XT1|a') == 'XT1|a', 'NUL removed')
end

section('assembling an answer')
do
    local function run(lines)
        local a = P.assembler('abcd1')
        local v
        for _, l in ipairs(lines) do
            v = a.add(P.parse(l))
        end

        return v, a
    end

    local v, a = run({ 'XT1|abcd1|1|row|1|2|3|-', 'XT1|abcd1|2|pg|1|0|4|0', 'XT1|abcd1|end|2' })
    check(v == 'done' and #a.result() == 2, 'complete')
    check(run({ 'XT1|abcd1|1|row|1|2|3|-', 'XT1|abcd1|end|2' }) == 'bad', 'a line is missing')
    check(run({ 'XT1|abcd1|1|row|1|2|3|-', 'XT1|abcd1|1|row|1|2|3|-', 'XT1|abcd1|end|1' }) == 'done', 'a repeated identical line')
    check(run({ 'XT1|abcd1|1|row|1|2|3|-', 'XT1|abcd1|1|row|1|2|9|-', 'XT1|abcd1|end|1' }) == 'bad', 'two different lines under one number')
    check(run({ 'XT1|abcd1|end|1', 'XT1|abcd1|1|row|1|2|3|-' }) == 'bad', 'the end line before its lines')
    check(run({ 'XT1|abcd1|1|row|1|2|3|-', 'XT1|abcd1|3|row|1|2|3|-', 'XT1|abcd1|end|2' }) == 'bad', 'a line beyond the count')
    check(run({ 'XT1|abcd1|1|row|1|2|3|-', 'XT1|other1|end|1' }) == 'more', 'another tag is not this answer')
    check(run({ 'XT1|abcd1|end|0' }) == 'done', 'an empty answer assembles (and decodes to nothing)')
    check(P.decode('info', {}) == nil, 'an empty answer is no answer')
end

section('decoding')
do
    local r = P.decode('info', answer('abcd1', { 'info|3|1000|17|1|-|-|20|00000000000000a1' }))
    check(r and r.ok and r.used == 3 and r.capacity == 1000 and r.rev == 17 and r.canTransfer == true and r.block == '' and r.locked == '' and r.maxPage == 20, 'info')
    r = P.decode('info', answer('abcd1', { 'info|3|1000|17|0|combat|restored|20|00000000000000a1' }))
    check(r and r.canTransfer == false and r.block == 'combat' and r.locked == 'restored', 'info blocked and locked')
    check(P.decode('info', answer('abcd1', { 'info|3|1000|17|2|-|-|20|00000000000000a1' })) == nil, 'info with a bad bit')
    check(P.decode('info', answer('abcd1', { 'info|3|1000|17|1|-|-' })) == nil, 'info with a field missing')
    check(P.decode('info', answer('abcd1', { 'info|3|1000|17|1|-|-|20|00000000000000a1' })).scope == '00000000000000a1', 'info scope')
    -- (2026-12-03 evening) the ninth field: does this world have squad bags (level 3)?
    check(P.decode('info', answer('abcd1', { 'info|3|1000|17|1|-|-|20|00000000000000a1' })).bags == nil, 'info without the bags field: unknown')
    check(P.decode('info', answer('abcd1', { 'info|3|1000|17|1|-|-|20|00000000000000a1|1' })).bags == true, 'info: bags in this world')
    check(P.decode('info', answer('abcd1', { 'info|3|1000|17|1|-|-|20|00000000000000a1|0' })).bags == false, 'info: no bags in this world')
    check(P.decode('info', answer('abcd1', { 'info|3|1000|17|1|-|-|20|00000000000000a1|2' })) == nil, 'info with a bad bags bit')
    check(P.decode('info', answer('abcd1', { 'info|3|1000|17|1|-|-|20|00000000000000a1|1|1' })) == nil, 'info with ten fields')
    check(P.decode('info', answer('abcd1', { 'info|3|1000|17|1|-|-|20' })) == nil, 'info without a scope is not an answer')
    check(P.decode('info', answer('abcd1', { 'info|3|1000|17|1|-|-|20|-' })) == nil, 'info with an empty scope')
    check(P.decode('info', answer('abcd1', { 'info|3|1000|17|1|-|-|20|00000000000000A1' })) == nil, 'info with an upper-case scope')
    check(P.decode('info', answer('abcd1', { 'info|3|1000|17|1|-|-|20|../../x' })) == nil, 'info with a scope that is not hex')
    local v = P.decode('void', answer('abcd1', { 'void|xabc-1|1' }))
    check(v and v.ok and v.voided == true and v.reqid == 'xabc-1', 'void: cancelled')
    v = P.decode('void', answer('abcd1', { 'void|xabc-1|0' }))
    check(v and v.ok and v.voided == false, 'void: was carried out')
    check(P.decode('void', answer('abcd1', { 'void|xabc-1|2' })) == nil and P.decode('void', answer('abcd1', { 'void|x y|1' })) == nil, 'void: bad fields')
    check(P.decode('void', answer('abcd1', { 'stat|xabc-1|0|-|0|0|0|0|45' })) == nil, 'a stat answer is not a void answer')
    check(P.decode('info', answer('abcd1', { 'info|-3|1000|17|1|-|-|20|00000000000000a1' })) == nil, 'info with a negative number')
    check(P.decode('info', answer('abcd1', { 'info|3|1000|17|1|<b>|-|20|00000000000000a1' })) == nil, 'info with a bad block word')

    r = P.decode('page', answer('abcd1', { 'row|5|4096|12|-', 'row|9|16535|1|sx', 'row|11|60000|1|uc', 'pg|3|1|44|0' }))
    check(r and r.ok and #r.rows == 3 and r.more == true and r.rev == 44, 'page')
    check(r and r.rows[2].signed and r.rows[2].extra and not r.rows[2].corrupt and r.rows[3].unknown and r.rows[3].corrupt, 'row flags')
    check(P.decode('page', answer('abcd1', { 'pg|0|0|44|0' })).count == 0, 'an empty page')
    check(P.decode('page', answer('abcd1', { 'row|5|4096|12|-', 'pg|2|0|44|0' })) == nil, 'row count does not match')
    check(P.decode('page', answer('abcd1', { 'row|9|4096|12|-', 'row|5|4096|12|-', 'pg|2|0|44|0' })) == nil, 'rows out of order')
    check(P.decode('page', answer('abcd1', { 'row|5|4096|12|-', 'pg|1|0|44|5' })) == nil, 'a row at or before the page start')
    check(P.decode('page', answer('abcd1', { 'row|5|70000|12|-', 'pg|1|0|44|0' })) == nil, 'item id out of range')
    check(P.decode('page', answer('abcd1', { 'row|5|4096|12|z', 'pg|1|0|44|0' })) == nil, 'unknown flag')

    local extra = string.rep('0a', 24)
    r = P.decode('item', answer('abcd1', { 'item|9|16535|1|1|-|re|0123456789abcdef', 'itemx|546573746572|' .. extra }))
    check(r and r.ok and r.id == 9 and r.stack == 1 and r.rare and r.ex and r.signature == 'Tester' and r.extra == extra and r.fp == '0123456789abcdef', 'item')
    r = P.decode('item', answer('abcd1', { 'item|9|60000|1|-|-|uc|-', 'itemx|-|-' }))
    check(r and r.unknown and r.corrupt and r.stack == nil and r.extra == nil and r.signature == '' and r.fp == nil, 'an unknown, damaged item')
    check(P.decode('item', answer('abcd1', { 'item|9|16535|1|1|-|re|0123456789abcdef', 'itemx|-|0a0b' })) == nil, 'extra of the wrong length')
    check(P.decode('item', answer('abcd1', { 'item|9|16535|1|1|-|re|0123456789abcdef', 'itemx|zz|-' })) == nil, 'signature that is not hex')
    check(P.decode('item', answer('abcd1', { 'item|9|16535|1|1|-|re|0123456789abcdef' })) == nil, 'item without its second line')

    r = P.decode('inv', answer('abcd1', { 'inv|3|4098|12|12|-|1|0123456789abcdef', 'invx|-|' .. extra }))
    check(r and r.ok and r.slot == 3 and r.qty == 12 and r.canSplit == true and r.policy == '' and r.extra == extra, 'inv')
    r = P.decode('inv', answer('abcd1', { 'inv|3|4237|1|1|script|0|0123456789abcdef', 'invx|-|' .. extra }))
    check(r and r.policy == 'script' and r.canSplit == false, 'inv with a refusal reason')
    check(P.decode('inv', answer('abcd1', { 'inv|3|4098|12|12|-|1|0123', 'invx|-|' .. extra })) == nil, 'short fingerprint')
    check(P.decode('inv', answer('abcd1', { 'inv|81|4098|12|12|-|1|0123456789abcdef', 'invx|-|' .. extra })) == nil, 'slot out of range')

    r = P.decode('put', answer('abcd1', { 'ok|put|xabc-1|7|3|5|7|45|0' }))
    check(r and r.ok and r.op == 'put' and r.reqid == 'xabc-1' and r.row == 7 and r.slot == 3 and r.qty == 5 and r.left == 7 and r.rev == 45 and r.replay == false, 'put')
    r = P.decode('take', answer('abcd1', { 'ok|take|xabc-2|7|4|5|0|46|1' }))
    check(r and r.op == 'take' and r.replay == true, 'take (a replay)')
    check(P.decode('put', answer('abcd1', { 'ok|give|xabc-1|7|3|5|7|45|0' })) == nil, 'unknown operation')
    check(P.decode('put', answer('abcd1', { 'ok|put|x y|7|3|5|7|45|0' })) == nil, 'bad request id')
    check(P.decode('put', answer('abcd1', { 'info|3|1000|17|1|-|-|20|00000000000000a1' })) == nil, 'an info answer is not a put answer')

    r = P.decode('stat', answer('abcd1', { 'stat|xabc-1|1|put|7|3|5|7|45' }))
    check(r and r.ok and r.found and r.op == 'put' and r.qty == 5, 'stat found')
    r = P.decode('stat', answer('abcd1', { 'stat|xabc-1|0|-|0|0|0|0|45' }))
    check(r and r.ok and r.found == false, 'stat not found')
    check(P.decode('stat', answer('abcd1', { 'stat|xabc-1|1|-|0|0|0|0|45' })) == nil, 'stat found without an operation')

    r = P.decode('put', answer('abcd1', { 'err|full|-' }))
    check(r and r.ok == false and r.code == 'full' and r.detail == nil, 'a refusal')
    r = P.decode('info', answer('abcd1', { 'err|account|bot' }))
    check(r and r.code == 'account' and r.detail == 'bot', 'a refusal with detail')
    check(P.decode('info', answer('abcd1', { 'err|FULL|-' })) == nil, 'a refusal with a bad code')
    check(P.decode('nosuchop', answer('abcd1', { 'err|full|-' })) == nil, 'an unknown request')
end

section('messages')
do
    local codes = { 'disabled', 'halted', 'account', 'visitor', 'busy', 'owner', 'restored', 'foreign', 'combat', 'state', 'badreq', 'stale',
                    'qty', 'empty', 'gone', 'gil', 'linkshell', 'furnishing', 'slip', 'script', 'ex', 'nodelivery', 'exdata', 'trial', 'split',
                    'unknown', 'corrupt', 'full', 'invfull', 'stack', 'rare', 'sync', 'reqid', 'db', 'generation', 'internal', 'cancelled' }
    for _, code in ipairs(codes) do
        check(P.MESSAGES[code] ~= nil and #P.MESSAGES[code] > 10, 'no message for the server code "' .. code .. '"')
    end

    for code, text in pairs(P.MESSAGES) do
        check(not string.find(text, 'XiTrove', 1, true) and not string.find(text, 'SQL', 1, true) and not string.find(text, 'errno', 1, true),
            'message for ' .. code .. ' shows internals')
    end

    check(P.message('visitor') == 'Your trove stays in your home world while you are visiting.', 'the visitor text')
    check(P.message('combat') == 'You cannot transfer items while in combat.', 'the combat text')
    check(P.message('full') == 'Your Trove is full.', 'full')
    check(P.message('invfull') == 'Your inventory is full.', 'invfull')
-- (0.8.2) a called squad mate's own bags: its own state, not "dismiss it first"
check(string.find(P.message('rcombat'), 'fighting', 1, true) ~= nil and string.find(P.message('rbusy'), 'busy', 1, true) ~= nil,
    'a called squad mate that fights or is busy has its own text')
check(string.find(P.message('out'), 'Dismiss', 1, true) == nil, 'out no longer tells to dismiss the mate')
    check(P.message('rare') == 'You already carry that Rare item.', 'rare')
    check(P.message('ex') == 'Exclusive items cannot be stored.', 'ex')
    check(P.message('corrupt') == 'This stored item cannot be withdrawn because its data is invalid.', 'corrupt')
    check(P.message('stale') == 'The selected item has changed. Please select it again.', 'stale')
    check(string.find(P.message('zzz'), 'zzz', 1, true) ~= nil and P.message(nil) ~= nil, 'an unknown code still gives a text')
end

section('fuzz: no input makes the parser or the decoders fail')
do
    local seed = 20261122
    local function rnd(n)
        seed = (seed * 1103515245 + 12345) % 2147483648
        return (math.floor(seed / 65536) % n) + 1 -- (the low bits of this generator repeat quickly)
    end

    local words = { 'XT1', 'XT1|', '|', '||', 'abcd1', 'end', '1', '2', '0', '-1', '65', '999999999999999999999', 'info', 'row', 'pg', 'item', 'itemx',
                    'inv', 'invx', 'ok', 'stat', 'err', 'put', 'take', '-', 'sxuc', '0123456789abcdef', string.rep('0a', 24), 'x1-a', ' ', '\t', '\n',
                    '\0', '%s', '%', '..', 'nil', string.rep('a', 70), '\255', 'full', '4096' }
    local ops = { 'info', 'page', 'item', 'inv', 'put', 'take', 'stat', 'void', 'nosuch' }
    local crashed, parsed = 0, 0
    for _ = 1, 20000 do
        local parts = {}
        for i = 1, rnd(12) do
            parts[i] = words[rnd(#words)]
        end

        local text = table.concat(parts, rnd(3) == 1 and '' or '|')
        local shape = rnd(4)
        if shape == 1 then
            text = 'XT1|abcd1|' .. text
        elseif shape == 2 then -- well-framed lines with random fields: these reach the decoders
            text = 'XT1|abcd1|' .. rnd(3) .. '|' .. ({ 'info', 'row', 'pg', 'item', 'itemx', 'inv', 'invx', 'ok', 'stat', 'err' })[rnd(10)] .. '|' .. text
        end

        local ok, p = pcall(P.parse, P.plain(text))
        if not ok then
            crashed = crashed + 1
        elseif p then
            parsed = parsed + 1
            local a = P.assembler('abcd1')
            local ok2 = pcall(function()
                a.add(p)
                a.add(P.parse('XT1|abcd1|end|1'))
                for _, op in ipairs(ops) do
                    P.decode(op, a.result())
                    P.decode(op, { p })
                end
            end)
            if not ok2 then
                crashed = crashed + 1
            end
        end
    end

    check(crashed == 0, crashed .. ' inputs made the protocol code fail')
    check(parsed > 500, 'the fuzz inputs hardly ever parsed (' .. parsed .. '): the test is too weak')
end

section('(1.2) "rows": many stacks to a request, several to a line')
do
    -- the lines of one answer, as they come out of P.parse
    local function rows_answer(...)
        local out = {}
        for i, body in ipairs({ ... }) do
            out[i] = P.parse('XT1|abcd1|' .. i .. '|' .. body)
            assert(out[i], 'fixture: ' .. body)
        end

        return out
    end

    check(P.SCOPED.rows == true and P.body('abcd1', 'rows', { 0, 200 }) == nil, 'a reading of the whole trove is never asked for without the scope')
    check(P.body('abcd1', 'rows', { 0, 200 }, '00000000000000a1') == '2 abcd1 rows 00000000000000a1 0 200', 'the request')

    local r = P.decode('rows', rows_answer('rs|5,360,c|1,361,1,s|2,2s0,1z141z3,sxuc', 'rs|a,1,0', 'rp|4|1|17|100|118'))
    check(r ~= nil and r.ok and #r.rows == 4 and r.more == true and r.rev == 17 and r.after == 100 and r.count == 4, 'a well formed answer')
    check(r ~= nil and r.rows[1].id == 105 and r.rows[1].itemId == 4104 and r.rows[1].qty == 12 and r.rows[1].flags == '' and not r.rows[1].signed,
        'the first row: base 36, id = the one before + step')
    check(r ~= nil and r.rows[2].id == 106 and r.rows[2].signed and not r.rows[2].extra, 'a signed stack')
    check(r ~= nil and r.rows[3].id == 108 and r.rows[3].itemId == 3600 and r.rows[3].qty == 4294967295 and r.rows[3].signed and r.rows[3].extra
        and r.rows[3].unknown and r.rows[3].corrupt, 'the largest quantity, every mark')
    check(r ~= nil and r.rows[4].id == 118 and r.rows[4].qty == 0, 'a row on the next line continues the ids')

    r = P.decode('rows', rows_answer('rp|0|0|3|0|0'))
    check(r ~= nil and r.ok and #r.rows == 0 and r.more == false and r.rev == 3, 'an empty trove')
    r = P.decode('rows', rows_answer('err|epoch|-'))
    check(r ~= nil and r.ok == false and r.code == 'epoch', 'a refusal')
    r = P.decode('rows', rows_answer('err|badreq|-'))
    check(r ~= nil and r.ok == false and r.code == 'badreq', 'an older server')

    local BAD = {
        ['no closing line'] = { 'rs|1,1,1' },
        ['a page answer'] = { 'row|1|4096|12|-', 'pg|1|0|3|0' },
        ['one row less than said'] = { 'rs|1,1,1', 'rp|2|0|3|0|1' },
        ['one row more than said'] = { 'rs|1,1,1|1,1,1', 'rp|1|0|3|0|2' },
        ['another last id'] = { 'rs|1,1,1', 'rp|1|0|3|0|2' },
        ['a step of nothing (the same id twice)'] = { 'rs|1,1,1|0,1,1', 'rp|2|0|3|0|1' },
        ['two parts'] = { 'rs|1,1', 'rp|1|0|3|0|1' },
        ['five parts'] = { 'rs|1,1,1,s,x', 'rp|1|0|3|0|1' },
        ['an empty part'] = { 'rs|1,,1', 'rp|1|0|3|0|1' },
        ['an empty mark'] = { 'rs|1,1,1,', 'rp|1|0|3|0|1' },
        ['an unknown mark'] = { 'rs|1,1,1,q', 'rp|1|0|3|0|1' },
        ['marks in another order'] = { 'rs|1,1,1,xs', 'rp|1|0|3|0|1' },
        ['a capital letter'] = { 'rs|1,2S,1', 'rp|1|0|3|0|1' },
        ['a sign'] = { 'rs|-1,1,1', 'rp|1|0|3|0|1' },
        ['item 0'] = { 'rs|1,0,1', 'rp|1|0|3|0|1' },
        ['an item above 65535'] = { 'rs|1,1ekg,1', 'rp|1|0|3|0|1' },
        ['a quantity above 32 bits'] = { 'rs|1,1,1z141z4', 'rp|1|0|3|0|1' },
        ['a number of nine characters'] = { 'rs|100000000,1,1', 'rp|1|0|3|0|2821109907456' },
        ['a line of rows without rows'] = { 'rs', 'rp|0|0|3|0|0' },
        ['more to come but nothing given'] = { 'rp|0|1|3|0|0' },
        ['more rows than a request may carry'] = { 'rs|1,1,1', 'rp|201|0|3|0|1' },
        ['a closing line with four fields'] = { 'rs|1,1,1', 'rp|1|0|3|0' },
        ['a closing line in the middle'] = { 'rp|0|0|3|0|0', 'rs|1,1,1' },
        ['another kind of line among the rows'] = { 'rs|1,1,1', 'row|2|4096|12|-', 'rp|1|0|3|0|1' },
    }
    for name, lines in pairs(BAD) do
        local ok, got = pcall(function() return P.decode('rows', rows_answer((unpack or table.unpack)(lines))) end)
        check(ok and got == nil, name .. ' is not an answer')
    end

    -- two hundred rows, twelve to a line: the size the addon asks for
    local lines, fields = {}, {}
    for i = 1, 200 do
        fields[#fields + 1] = '1,' .. ((i % 2 == 0) and '360' or '361') .. ',c'
        if #fields == 12 or i == 200 then
            lines[#lines + 1] = 'rs|' .. table.concat(fields, '|')
            fields = {}
        end
    end

    lines[#lines + 1] = 'rp|200|1|9|1000|1200'
    r = P.decode('rows', rows_answer((unpack or table.unpack)(lines)))
    check(r ~= nil and #r.rows == 200 and r.rows[200].id == 1200 and #lines == 18 and #lines <= P.MAX_LINES, 'two hundred rows in ' .. #lines .. ' lines')
end

section('(responsiveness) the fingerprint of a stack is the server\'s')
do
    -- dev/xitrove-tests/fingerprint_vectors.lua: values made by the SERVER's own function (xitrove.cpp, through the
    -- server test file xitrove_fpvectors.lua). The addon's calculation must give the same for every one of them, under
    -- every Lua - a deposit sent without asking the server first carries this value.
    local VECTORS = dofile(here .. '/fingerprint_vectors.lua')
    check(#VECTORS >= 90, 'the vectors: ' .. #VECTORS)
    local plain, signed, own, wrong = 0, 0, 0, 0
    for i, v in ipairs(VECTORS) do
        local mine = P.fingerprint(v[1], v[2], v[3], v[4])
        if mine ~= v[5] then
            wrong = wrong + 1
            check(false, string.format('vector %d (item %d, quantity %d, signature "%s", data %s): the server says %s, the addon %s', i, v[1], v[2], v[3], v[4],
                v[5], tostring(mine)))
        end

        plain = plain + ((v[3] == '' and v[4] == string.rep('0', 48)) and 1 or 0)
        signed = signed + (v[3] ~= '' and 1 or 0)
        own = own + (v[4] ~= string.rep('0', 48) and 1 or 0)
    end

    check(wrong == 0, wrong .. ' of ' .. #VECTORS .. ' fingerprints differ from the server\'s')
    check(plain >= 40 and signed >= 30 and own >= 30, string.format('the vectors cover plain stacks (%d), signatures (%d) and own data (%d)', plain, signed, own))

    -- every part of the stack counts
    local zero = string.rep('0', 48)
    local base = P.fingerprint(4096, 12, '', zero)
    check(#base == 16 and string.match(base, '^[0-9a-f]+$') ~= nil, 'sixteen hex characters: ' .. tostring(base))
    check(P.fingerprint(4097, 12, '', zero) ~= base and P.fingerprint(4096, 11, '', zero) ~= base and P.fingerprint(4096, 12, 'A', zero) ~= base
        and P.fingerprint(4096, 12, '', '01' .. string.rep('0', 46)) ~= base and P.fingerprint(4096, 12, '', string.rep('0', 46) .. '01') ~= base,
        'another item, quantity, signature or byte of own data is another fingerprint')
    check(P.fingerprint(4096, 12, '', zero) == base, 'the same stack, the same fingerprint')
    -- the largest values (all 32 bits of the quantity, all 16 of the id, every byte 255) - where a calculation with
    -- ordinary Lua numbers would first go wrong
    check(P.fingerprint(65535, 4294967295, 'Twentycharacterslong', string.rep('ff', 24)) ~= nil, 'the largest stack has a fingerprint')
    -- what the server could never hold gives no fingerprint at all (nothing is guessed)
    local BAD = {
        ['a fraction of an item'] = { 4096.5, 12, '', zero },
        ['an item above 65535'] = { 65536, 12, '', zero },
        ['a negative quantity'] = { 4096, -1, '', zero },
        ['a quantity above 32 bits'] = { 4096, 4294967296, '', zero },
        ['half a quantity'] = { 4096, 1.5, '', zero },
        ['no signature value'] = { 4096, 12, nil, zero },
        ['a signature of 21 characters'] = { 4096, 12, string.rep('a', 21), zero },
        ['23 bytes of data'] = { 4096, 12, '', string.rep('0', 46) },
        ['25 bytes of data'] = { 4096, 12, '', string.rep('0', 50) },
        ['data in capitals'] = { 4096, 12, '', string.rep('0', 46) .. 'FF' },
        ['data that is not hex'] = { 4096, 12, '', string.rep('0', 46) .. 'zz' },
        ['no data'] = { 4096, 12, '', nil },
        ['the item as text'] = { '4096', 12, '', zero },
    }
    for name, a in pairs(BAD) do
        local ok, got = pcall(P.fingerprint, a[1], a[2], a[3], a[4])
        check(ok and got == nil, name .. ': no fingerprint')
    end
end

section('(merge) the merge request and its answers')
do
    local function lines_of(...)
        local out = {}
        for i, body in ipairs({ ... }) do
            out[i] = P.parse('XT1|abcd1|' .. i .. '|' .. body)
            assert(out[i], 'fixture: ' .. body)
        end

        return out
    end

    check(P.SCOPED.merge == true and P.body('abcd1', 'merge', { 'x1-ab-1' }) == nil, 'a merge is never asked for without the scope')
    check(P.body('abcd1', 'merge', { 'x1-ab-1' }, '00000000000000a1') == '2 abcd1 merge 00000000000000a1 x1-ab-1', 'the request')

    local r = P.decode('merge', lines_of('merge|x1-ab-1|2|2|7|5|18|0'))
    check(r ~= nil and r.ok and r.op == 'merge' and r.reqid == 'x1-ab-1' and r.freed == 2 and r.items == 2 and r.before == 7 and r.after == 5 and r.rev == 18
        and r.replay == false, 'the answer')
    r = P.decode('merge', lines_of('merge|x1-ab-1|2|2|7|5|18|1'))
    check(r ~= nil and r.replay == true, 'a replayed answer')
    for _, code in ipairs({ 'nothing', 'nomerge', 'badreq', 'epoch', 'cancelled', 'combat' }) do
        r = P.decode('merge', lines_of('err|' .. code .. '|-'))
        check(r ~= nil and r.ok == false and r.code == code, 'refused: ' .. code)
    end

    check(P.MESSAGES.nothing ~= nil and P.MESSAGES.nomerge ~= nil and not P.UNCERTAIN.nothing and not P.UNCERTAIN.nomerge and not P.UNCERTAIN.badreq,
        'the refusals of a merge are certain: nothing happened')

    local BAD = {
        ['a transfer answer'] = 'ok|merge|x1-ab-1|0|0|2|5|18|0',
        ['six fields'] = 'merge|x1-ab-1|2|2|7|5|18',
        ['eight fields'] = 'merge|x1-ab-1|2|2|7|5|18|0|0',
        ['nothing freed'] = 'merge|x1-ab-1|0|1|7|7|18|0',
        ['stacks that do not add up'] = 'merge|x1-ab-1|2|2|7|6|18|0',
        ['no stack left'] = 'merge|x1-ab-1|2|1|2|0|18|0',
        ['more kinds of item than stacks'] = 'merge|x1-ab-1|1|3|3|2|18|0',
        ['a negative number'] = 'merge|x1-ab-1|-2|2|7|5|18|0',
        ['a bad request id'] = 'merge|x1 ab|2|2|7|5|18|0',
        ['no replay mark'] = 'merge|x1-ab-1|2|2|7|5|18|x',
    }
    for name, body in pairs(BAD) do
        local ok, got = pcall(function() return P.decode('merge', lines_of(body)) end)
        check(ok and got == nil, name .. ' is not an answer')
    end

    -- status: a merge is reported with row 0, slot 0, the slots freed and the stacks left
    r = P.decode('stat', lines_of('stat|x1-ab-1|1|merge|0|0|2|5|18'))
    check(r ~= nil and r.ok and r.found == true and r.op == 'merge' and r.qty == 2 and r.left == 5 and r.rev == 18, 'status of a merge')
    for name, body in pairs({ ['a row'] = 'stat|x1-ab-1|1|merge|4|0|2|5|18', ['a slot'] = 'stat|x1-ab-1|1|merge|0|3|2|5|18',
                              ['nothing freed'] = 'stat|x1-ab-1|1|merge|0|0|0|5|18', ['no stack left'] = 'stat|x1-ab-1|1|merge|0|0|2|0|18',
                              ['an unknown kind'] = 'stat|x1-ab-1|1|join|0|0|2|5|18' }) do
        check(P.decode('stat', lines_of(body)) == nil, 'a status of a merge with ' .. name .. ' is not an answer')
    end

    -- the transfers' own statuses are read as before
    r = P.decode('stat', lines_of('stat|x1-ab-1|1|take|7|3|2|5|18'))
    check(r ~= nil and r.op == 'take' and r.row == 7, 'status of a withdrawal, unchanged')
end

section('(2026-12-21) "names": what the server calls items the game files do not name')
do
    check(P.body('abcd1', 'names', { 23031, 23032 }) == '2 abcd1 names 23031 23032' and not P.SCOPED.names, 'the request: no scope')
    local ids = {}
    for i = 1, P.NAMES_MAX do
        ids[i] = 65534
    end

    check(P.body('abcd1234', 'names', ids) ~= nil, 'NAMES_MAX five-digit ids fit in a request')
    local p = P.decode('prices', answer('abcd1', { 'pr|4096|90|900|12', 'pr|700|0|1200|12', 'pr|999|0|0|1' }))
    check(p ~= nil and p.ok and p.prices[1].each == 90 and p.prices[2].each == 100 and p.prices[3].each == 0, 'prices: what one is worth')
    check(P.decode('prices', answer('abcd1', { 'pr|4096|90|900|0' })) == nil and P.decode('prices', answer('abcd1', { 'pr|4096|90|900' })) == nil, 'not a price answer')
    local r = P.decode('names', answer('abcd1', { 'nm|23032|weapon|Ferrywake', 'nm|999|other|-' }))
    check(r ~= nil and r.ok and #r.names == 2 and r.names[1].itemId == 23032 and r.names[1].cat == 'weapon' and r.names[1].name == 'Ferrywake',
        'two names')
    check(r ~= nil and r.names[2].name == nil and r.names[2].cat == 'other', 'no name: nil')
    r = P.decode('names', answer('abcd1', { 'err|badreq|-' }))
    check(r ~= nil and r.ok == false and r.code == 'badreq', 'an older server: badreq')
    for _, body in ipairs({ 'nm', 'nm|23032|weapon', 'nm|23032|sword|Ferrywake', 'nm|0|weapon|X', 'nm|65535|weapon|X', 'nm|x|weapon|X',
                            'nm|1|weapon|X|Y', 'chan|1' }) do
        check(P.decode('names', answer('abcd1', { body })) == nil, body .. ' is not an answer')
    end
end

section('(0.5.9) the add-on channel: the "chan" answer and the packet')
do
    check(P.body('abcd1', 'chan', {}) == '2 abcd1 chan' and not P.SCOPED.chan, 'the request: no scope')
    local r = P.decode('chan', answer('abcd1', { 'chan|1' }))
    check(r ~= nil and r.ok and r.version == 1, 'chan|1')
    r = P.decode('chan', answer('abcd1', { 'chan|0' }))
    check(r ~= nil and r.ok and r.version == 0, 'chan|0')
    r = P.decode('chan', answer('abcd1', { 'err|badreq|-' }))
    check(r ~= nil and r.ok == false and r.code == 'badreq', 'an older server: badreq')
    for _, body in ipairs({ 'chan', 'chan|', 'chan|x', 'chan|1|1', 'chan|-1', 'chan|256', 'srcs|5' }) do
        check(P.decode('chan', answer('abcd1', { body })) == nil, body .. ' is not an answer')
    end

    check(P.decode('chan', answer('abcd1', { 'chan|1', 'chan|1' })) == nil, 'two lines are not an answer')

    -- the packet: the same bytes the Squads menu sends (servermenu.lua channelBytes)
    local text = '!trove 2 abcd1 info'
    local b = P.channel_bytes(text)
    local size = math.ceil((8 + #text + 1) / 4) * 4
    check(b ~= nil and #b == size and size % 4 == 0, 'whole dwords: ' .. tostring(b and #b))
    check(b[1] == 0xF0 and b[2] == 1 + (size / 4) * 2 and b[3] == 0 and b[4] == 0, 'id 0x1F0 and the size in the header')
    check(b[5] == 1 and b[6] == 0 and b[7] == 0 and b[8] == 0, 'version 1, three reserved bytes')
    local back = {}
    for i = 9, #b do
        if b[i] == 0 then
            break
        end

        back[#back + 1] = string.char(b[i])
    end

    check(table.concat(back) == text and b[9 + #text] == 0, 'the text, then NUL')
    check(P.channel_bytes(string.rep('a', P.CHANNEL_MAX)) ~= nil and P.channel_bytes(string.rep('a', P.CHANNEL_MAX + 1)) == nil, 'at most CHANNEL_MAX characters')
    check(P.channel_bytes('') == nil and P.channel_bytes(nil) == nil and P.channel_bytes('a\nb') == nil and P.channel_bytes('a\0b') == nil, 'nothing, or a control character: no packet')
    -- the longest request the addon builds (MAX_LINE after "!trove ") does not fit: it is typed instead
    check(P.channel_bytes('!trove ' .. string.rep('a', P.MAX_LINE)) == nil, 'a line past CHANNEL_MAX goes as chat')
end

section('(0.6.2) several stacks in one request: putm / takem / statm / voidm')
do
    local function ok(i, op)
        return string.format('ok|%s|mab12-%d|%d|%d|12|0|%d|0', op or 'put', i, 100 + i, i, 40 + i)
    end
    local r = P.decode('putm', answer('abcd1', { ok(1), ok(2), ok(3), 'mdone|3|3' }))
    check(r and r.ok and #r.done == 3 and r.count == 3 and r.stop == nil and r.done[2].reqid == 'mab12-2' and r.done[3].row == 103, 'all three')
    r = P.decode('putm', answer('abcd1', { ok(1), 'mstop|2|stale|-', 'mdone|1|3' }))
    check(r and #r.done == 1 and r.stop and r.stop.at == 2 and r.stop.code == 'stale', 'stopped at the second')
    r = P.decode('putm', answer('abcd1', { 'mstop|1|full|-', 'mdone|0|2' }))
    check(r and #r.done == 0 and r.stop.code == 'full', 'the first refused')
    check(P.decode('putm', answer('abcd1', { 'err|badreq|-' })).code == 'badreq', 'refused whole (an older server)')
    for _, bad in ipairs({
        { ok(1), ok(2), 'mdone|3|3' },            -- fewer lines than it says
        { ok(1), 'mdone|1|3' },                   -- stopped without saying where
        { ok(1), 'mstop|3|stale|-', 'mdone|1|3' }, -- the stop is not the next stack
        { ok(1, 'take'), 'mdone|1|1' },           -- a withdrawal in a deposit's answer
        { ok(1), 'mdone|2|1' },                   -- more carried out than asked
        { ok(1), 'mdone|1|13' },                  -- more than MULTI_MAX
        { ok(1) },                                -- no mdone
    }) do
        check(P.decode('putm', answer('abcd1', bad)) == nil, 'not an answer: ' .. table.concat(bad, ' ; '))
    end
    check(P.decode('takem', answer('abcd1', { ok(1, 'take'), 'mdone|1|1' })).done[1].op == 'take', 'takem')
    r = P.decode('statm', answer('abcd1', { 'stat|mab12-1|1|put|5|1|12|0|9', 'stat|mab12-2|0|-|0|0|0|0|9' }))
    check(r and #r.list == 2 and r.list[1].found == true and r.list[2].found == false, 'statm')
    r = P.decode('voidm', answer('abcd1', { 'void|mab12-1|0', 'void|mab12-2|1' }))
    check(r and r.list[1].voided == false and r.list[2].voided == true, 'voidm')
    check(P.decode('statm', answer('abcd1', { 'void|mab12-1|0' })) == nil, 'a void line is no stat')
    check(P.SCOPED.putm and P.SCOPED.takem and P.SCOPED.statm and P.SCOPED.voidm, 'all four carry the scope')
    check(P.body('abcd1', 'putm', { 'mab12', 0, '3x4096x12' }, '00000000000000a1') == '2 abcd1 putm 00000000000000a1 mab12 0 3x4096x12', 'the words')
end

-- (0.8.5) a refusal in words about where the stack was going
do
    local move = { op = 'move', from = 4, to = 3, bag = 4 }
    check(string.find(P.refusal(move, 'full'), 'squad mate\'s bag is full', 1, true) ~= nil, 'a full mate\'s bag')
    check(string.find(P.refusal(move, 'rare'), 'squad mate already has', 1, true) ~= nil, 'a Rare item the mate has')
    check(string.find(P.refusal(move, 'badreq'), 'to the Trove first', 1, true) ~= nil, 'an older server: the way by the trove')
    check(P.refusal(move, 'rcombat') == P.message('rcombat'), 'other refusals keep their text')
    check(string.find(P.refusal({ op = 'put', bag = 3 }, 'full'), 'squad mate\'s bag', 1, true) ~= nil, 'a deposit into a full mate\'s bag')
    check(P.refusal({ op = 'move', from = 4, to = 0, bag = 4 }, 'full') == P.message('full'), 'to the trove: your storage')
    check(P.refusal({ op = 'move', from = 0, to = 3, bag = 0 }, 'badreq') == P.message('badreq'), 'from the trove: a plain badreq')
    check(P.refusal({ op = 'put', bag = P.CRAFT }, 'full') == P.message('full'), 'the craft storage is no mate')
    check(P.refusal({ op = 'take', bag = 4 }, 'rare') == P.message('rare'), 'a withdrawal: you carry it')
    check(P.refusal(nil, 'busy') == P.message('busy'), 'no transfer known')
end
print(string.format('protocol: %d checks, %d failures', checks, failures))
os.exit(failures == 0 and 0 or 1)
