-- =============================================================================
--  XI: Forever Offline phone server: settings and status for the XIFO Server app
--  Run with LuaJIT:  luajit xifoctl.lua <server folder> <command> [args...]
--
--  files                          the editable settings files (JSON)
--  settings <file> [from] [count] the settings in one file, defaults and your values (JSON)
--  set <file> <KEY> <value>       change one setting (written to settings/<file>.lua)
--  reset <file> <KEY>             back to the default
--  world                          bot, crowd, squad and EXP options (JSON)
--  world-set <section> key=value...
--  status                         server status (JSON; process state comes in environment variables)
--
--  Every answer is one JSON object on stdout. Errors: {"ok":false,"error":"..."} and exit code 1.
-- =============================================================================

local SRV = arg[1]
local CMD = arg[2]

-- Files the app may edit. network.lua holds the database login and ports, test.lua is for the test runner.
local EDITABLE = { 'main', 'map', 'login', 'search', 'logging' }
local EDITABLE_SET = {}
for _, f in ipairs(EDITABLE) do EDITABLE_SET[f] = true end

-- Options the Windows launcher writes into modules/custom/lua/*_config.lua. Defaults match what the
-- server's own Lua assumes when the file is missing (bots_life.lua, crowds.lua, squad.lua, era_exp.lua).
-- tab: which app tab shows the section (world or bots). desc: a line under the option. labels: what a choice shows.
local LIVE_CHOICES = { 'on', 'watch', 'off' }
local LIVE_LABELS = { 'On', 'Watch (log only)', 'Off' }
local function live(key, label, desc)
    return { key = key, type = 'choice', default = 'on', choices = LIVE_CHOICES, labels = LIVE_LABELS, label = label, desc = desc }
end

local WORLD =
{
    -- ---- Bots tab ----
    {
        id = 'bots', tab = 'bots', file = 'bots_config', title = 'Bot players',
        note = 'Characters with no player that log in, hunt, craft, trade, chat and party with you. Fewer online means less heat and battery use on the phone.',
        items =
        {
            { key = 'enabled',    type = 'bool',   default = true, label = 'Bot players on' },
            { key = 'online',     type = 'int',    default = 50,  min = 0, max = 1500, label = 'Bots online at a time',
              desc = 'The PC launcher allows up to 550 on a strong PC. A phone does best with 20 to 50.' },
            { key = 'roster',     type = 'int',    default = 100, min = 0, max = 2000, label = 'Bot roster (how many exist)' },
            { key = 'growth',     type = 'choice', default = 'realistic', choices = { 'off', 'realistic', 'fast' },
              labels = { 'Live (only by playing)', 'Realistic', 'Fast' }, label = 'Bots grow while you are away',
              desc = 'Live: bots progress only by really playing while the server runs. Realistic or Fast: they also gain levels, crafts and gil while it is off.' },
            { key = 'pass_loot',  type = 'bool',   default = true, label = 'Bots pass all loot',
              desc = 'Bot players in your party pass every drop at once, so it comes to you.' },
            { key = 'head_start', type = 'bool',   default = false, label = 'Bot head start (one time)',
              desc = 'The starting bots get a few months of history: levels 1-75 (most 10-30), subjobs, crafts, gil and gear, as if the server had been running a while. Used at the next start; the server remembers it was done. Skipped under Live.' },
        },
    },
    {
        id = 'bot_extras', tab = 'bots', file = 'extras_config', title = 'Bot behaviour',
        note = 'In game: !extras shows these too.',
        items =
        {
            { key = 'bot_social', type = 'bool', default = true, label = 'Bot emotes',
              desc = 'Bots cheer level ups, bow when they join you, wave goodbye, panic when badly hurt, and trade emotes with each other in town.' },
            { key = 'bot_memory', type = 'bool', default = true, label = 'Bots remember where they died',
              desc = 'After dying twice in an area a bot hunts somewhere else for a while, and keeps away from the camp it died at.' },
            { key = 'bot_story',  type = 'bool', default = true, label = 'Bot life stories',
              desc = 'Each bot keeps its milestones between play sessions (!bots story Name), so in a chat it still knows what it did yesterday.' },
            { key = 'bot_gates',  type = 'bool', default = true, label = 'Bots use the town gates',
              desc = 'A bot going hunting runs to the gate first, and one coming home arrives at the gate and walks in. Off: they leave from and return to their spot.' },
            { key = 'bot_signet', type = 'bool', default = true, label = 'Bots get Signet',
              desc = 'Bots always have Signet, and they influence Conquest while you play.' },
        },
    },
    {
        id = 'bot_chat', tab = 'bots', file = 'crowds_config', title = 'Bot chat',
        note = 'Bots answer tells and party chat with their own written lines, which know their name, job, level, personality and what they are doing.',
        items =
        {
            { key = 'chat_ai', type = 'bool', default = false, label = 'AI chatter',
              desc = 'An AI model writes the replies and small talk instead. It needs the AI helper (Ollama), which the phone server does not have yet: with it on, every bot reply waits 25 seconds before falling back to a written line. Keep it off.' },
        },
    },
    {
        id = 'bot_live', tab = 'bots', file = 'bots_features_config', title = 'Bot habits (advanced)',
        note = 'The "Live" features of the bot players, all On as Hurami ships them. Watch changes nothing and only logs what a feature would do ([bots-live] in the map log). Some act only when growth is Live.',
        items =
        {
            live('headstart', 'Skip the head start under Live', 'Under Live, bots do not get the one-time head start.'),
            live('quests', 'Quest checks', 'Checks jobs for artifact quests, and holds back gated quests under Live.'),
            live('keep', 'Keep gear for their jobs', 'Bots keep the gear for the jobs they play (and their favourite jobs).'),
            live('crate', 'Wait for the treasure', 'After a bot-only battlefield win, bots wait for the treasure pool.'),
            live('ninjatools', 'Ninja tools', 'Ninja bots keep a stack of Shihei.'),
            live('ammo', 'Ammunition', 'Bots with a bow, crossbow or gun keep a stack of ammo that fits it.'),
            live('jobtools', 'Job tools', 'A few of each ninja tool they can use, and Corsair cards for Quick Draw.'),
            live('market', 'Buy real gear', 'Bots buy gear from real auction listings or NPC shops instead of getting it from nowhere (Live only).'),
            live('startgil', 'No free starting gil', 'New bots start without free gil (Live only).'),
            live('favorites', 'Favourite jobs', 'Each bot has 1-4 favourite jobs by personality (friends may add up to 8); gear, lotting and what it plays follow them.'),
            live('jobtalk', 'Job talk', 'Ask a bot by tell or party chat to change jobs; it may run to town and shop for it.'),
            live('inventory', 'Tidy bags', 'Bots keep bag room: stacking, gear to wardrobes, selling surplus in town.'),
            live('loot', 'Bots lot', 'Bots lot on drops; a real player always wins, and bot-only pools pay out at once.'),
            live('turnins', 'Town quest turn-ins', "Bots keep the items their nation's repeatable town quests want, and turn them in."),
        },
    },
    -- ---- World tab ----
    {
        id = 'crowds', tab = 'world', file = 'crowds_config', title = 'Ambient crowds',
        note = 'Town crowds and field parties. Smaller crowds are lighter on the phone.',
        items =
        {
            { key = 'enabled',       type = 'bool',   default = true,     label = 'Town crowds on' },
            { key = 'per_zone',      type = 'int',    default = 30, min = 0, max = 40, label = 'Crowd size per area' },
            { key = 'chat',          type = 'bool',   default = true,     label = 'Crowd chatter' },
            { key = 'chat_amount',   type = 'choice', default = 'normal', choices = { 'quiet', 'normal', 'busy' },
              labels = { 'Quiet', 'Normal', 'Busy' }, label = 'How much chatter' },
            { key = 'field',         type = 'bool',   default = true,     label = 'Field parties',
              desc = 'Adventurer parties camping and fighting monsters out in the field.' },
            { key = 'field_parties', type = 'int',    default = 1,  min = 0, max = 3,  label = 'Field parties per area' },
            { key = 'emote_text',    type = 'bool',   default = false,    label = 'Emotes also print a chat line' },
        },
    },
    {
        id = 'crowd_extras', tab = 'world', file = 'extras_config', title = 'Crowd behaviour',
        items =
        {
            { key = 'crowd_gates', type = 'bool', default = true, label = 'Crowds use the gates',
              desc = 'Newcomers walk in from the zone lines and Mog House doors, and people leaving walk out or warp from the Home Point. Off: they appear and fade by the Home Point.' },
            { key = 'crowd_meet',  type = 'bool', default = true, label = 'Crowds stop for each other',
              desc = 'Two adventurers walking past each other may stop, turn and wave.' },
        },
    },
    -- (squad mates and the era experience table are on the Rules tab now: xifo_rules.py, the launcher's own code)
}

-----------------------------------
-- JSON out
-----------------------------------
local json

local function jstr(s)
    s = tostring(s)
    s = s:gsub('[%c"\\]', function(c)
        if c == '"' then return '\\"' end
        if c == '\\' then return '\\\\' end
        if c == '\n' then return '\\n' end
        if c == '\r' then return '\\r' end
        if c == '\t' then return '\\t' end
        return string.format('\\u%04x', c:byte())
    end)
    return '"' .. s .. '"'
end

local function isArray(t)
    local n = 0
    for k in pairs(t) do
        if k ~= '__array' then n = n + 1 end
    end
    for i = 1, n do
        if t[i] == nil then return false end
    end
    return true, n
end

json = function(v)
    local tv = type(v)
    if tv == 'nil' then return 'null' end
    if tv == 'boolean' then return v and 'true' or 'false' end
    if tv == 'number' then
        if v ~= v or v == math.huge or v == -math.huge then return 'null' end
        if v == math.floor(v) and math.abs(v) < 1e15 then return string.format('%d', v) end
        return string.format('%.14g', v)
    end
    if tv == 'string' then return jstr(v) end
    if tv == 'table' then
        local arr, n = isArray(v)
        local parts = {}
        if arr and (n > 0 or v.__array) then
            for i = 1, n do parts[#parts + 1] = json(v[i]) end
            return '[' .. table.concat(parts, ',') .. ']'
        end
        local keys = {}
        for k in pairs(v) do
            if k ~= '__array' then keys[#keys + 1] = tostring(k) end
        end
        table.sort(keys)
        if #keys == 0 then return v.__array and '[]' or '{}' end
        for _, k in ipairs(keys) do
            local val = v[k]
            if val == nil then val = v[tonumber(k)] end
            parts[#parts + 1] = jstr(k) .. ':' .. json(val)
        end
        return '{' .. table.concat(parts, ',') .. '}'
    end
    return jstr(tostring(v))
end

local function out(t)
    io.write(json(t), '\n')
end

local function fail(msg)
    out({ ok = false, error = msg })
    os.exit(1)
end

-----------------------------------
-- Lua values out (for the files the server reads)
-----------------------------------
local function luaNumber(n)
    if n == math.floor(n) and math.abs(n) < 1e15 then
        return string.format('%d', n)
    end
    local s = string.format('%.17g', n)
    -- shortest form that reads back the same
    for p = 1, 17 do
        local t = string.format('%.' .. p .. 'g', n)
        if tonumber(t) == n then s = t break end
    end
    return s
end

local function isIdent(k)
    return type(k) == 'string' and k:match('^[%a_][%w_]*$') ~= nil
end

local function luaValue(v, indent)
    indent = indent or ''
    local tv = type(v)
    if tv == 'string' then return string.format('%q', v):gsub('\\\n', '\\n') end
    if tv == 'number' then return luaNumber(v) end
    if tv == 'boolean' then return tostring(v) end
    if tv == 'table' then
        local inner = indent .. '    '
        local lines = {}
        local arr, n = isArray(v)
        if arr and n > 0 then
            for i = 1, n do lines[#lines + 1] = inner .. luaValue(v[i], inner) .. ',' end
        else
            local keys = {}
            for k in pairs(v) do keys[#keys + 1] = k end
            table.sort(keys, function(a, b) return tostring(a) < tostring(b) end)
            for _, k in ipairs(keys) do
                local key = isIdent(k) and k or ('[' .. luaValue(k) .. ']')
                lines[#lines + 1] = inner .. key .. ' = ' .. luaValue(v[k], inner) .. ','
            end
        end
        if #lines == 0 then return '{}' end
        return '{\n' .. table.concat(lines, '\n') .. '\n' .. indent .. '}'
    end
    return 'nil'
end

local function deepEqual(a, b)
    if type(a) ~= type(b) then return false end
    if type(a) ~= 'table' then return a == b end
    for k, v in pairs(a) do
        if not deepEqual(v, b[k]) then return false end
    end
    for k in pairs(b) do
        if a[k] == nil then return false end
    end
    return true
end

local function deepCopy(v)
    if type(v) ~= 'table' then return v end
    local c = {}
    for k, x in pairs(v) do c[k] = deepCopy(x) end
    return c
end

local function readAll(path)
    local f = io.open(path, 'r')
    if not f then return nil end
    local s = f:read('*a')
    f:close()
    return s
end

local function writeAtomic(path, text)
    local tmp = path .. '.tmp'
    local f, err = io.open(tmp, 'w')
    if not f then fail('cannot write ' .. path .. ': ' .. tostring(err)) end
    f:write(text)
    f:close()
    local ok, rerr = os.rename(tmp, path)
    if not ok then fail('cannot write ' .. path .. ': ' .. tostring(rerr)) end
end

-- Run a Lua file in its own environment (it can read the standard library, its globals stay in env).
local function runIn(path, env)
    local chunk, err = loadfile(path)
    if not chunk then return nil, err end
    setfenv(chunk, env)
    local ok, res = pcall(chunk)
    if not ok then return nil, res end
    return true, res
end

local function sandbox()
    return setmetatable({}, { __index = _G })
end

-----------------------------------
-- Core settings (settings/default/<file>.lua and your settings/<file>.lua)
-----------------------------------
local function defaultsPath(file) return SRV .. '/settings/default/' .. file .. '.lua' end
-- settings/<file>.lua is the Rules tab's (the launcher's code writes it); the Config tab's changes go in
-- settings/xifo_app_<file>.lua, which the server reads after it, so they win.
local function basePath(file) return SRV .. '/settings/' .. file .. '.lua' end
local function userPath(file) return SRV .. '/settings/xifo_app_' .. file .. '.lua' end

-- Settings only the phone has (its own server modules read them), shown in the Config tab after the one named in "after".
local PHONE_EXTRA =
{
    main =
    {
        {
            key = 'SERVER_MESSAGE_IN_CHAT', value = true, after = 'SERVER_MESSAGE',
            desc = 'Also show the server message in the chat log at every login (the game only pops its message box ' ..
                   'up when it thinks the message is new). Phone server only.',
        },
    },
}

local function loadDefaults(file)
    local env = sandbox()
    local ok, err = runIn(defaultsPath(file), env)
    if not ok then fail('cannot read default ' .. file .. '.lua: ' .. tostring(err)) end
    local t = env.xi and env.xi.settings and env.xi.settings[file]
    if type(t) ~= 'table' then fail('default ' .. file .. '.lua has no xi.settings.' .. file) end
    for _, extra in ipairs(PHONE_EXTRA[file] or {}) do
        if t[extra.key] == nil then t[extra.key] = extra.value end
    end
    return t
end

-- What the server ends up with: the defaults, then the files run on top (each may replace the table or set keys).
local function loadOver(file, start, paths)
    local env = sandbox()
    env.xi = { settings = { [file] = deepCopy(start) } }
    for _, path in ipairs(paths) do
        if readAll(path) ~= nil then
            local ok, err = runIn(path, env)
            if not ok then fail('settings/' .. path:match('[^/]+$') .. ' has an error: ' .. tostring(err)) end
        end
    end
    local t = env.xi and env.xi.settings and env.xi.settings[file]
    if type(t) ~= 'table' then t = {} end
    -- the server fills keys the files left out with the defaults
    for k, v in pairs(start) do
        if t[k] == nil then t[k] = deepCopy(v) end
    end
    return t
end

-- Before the Config tab: the defaults and the Rules tab's file.
local function loadBase(file, defaults)
    return loadOver(file, defaults, { basePath(file) })
end

local function loadEffective(file, defaults)
    return loadOver(file, defaults, { basePath(file), userPath(file) })
end

-- Order and comments, read from the default file's text (top-level keys of the settings table only).
local function describe(file)
    local text = readAll(defaultsPath(file)) or ''
    local order, desc = {}, {}
    local depth = 0
    local block = {}        -- comment lines right above the current line
    local groupDesc = nil   -- comment above the first key of a run of keys with no blank line
    local lastWasKey = false

    local function strip(line)
        -- drop strings, so braces inside them are not counted
        return (line:gsub("'[^']*'", "''"):gsub('"[^"]*"', '""'))
    end

    for line in (text .. '\n'):gmatch('(.-)\r?\n') do
        local code = strip(line)
        local comment = code:match('^%s*%-%-(.*)$')
        if depth == 1 and comment then
            if not comment:match('^%-%-') then
                block[#block + 1] = (comment:gsub('^%s+', ''):gsub('%s+$', ''))
            end
            lastWasKey = false
        elseif depth == 1 and line:match('^%s*$') then
            block, groupDesc, lastWasKey = {}, nil, false
        elseif depth == 1 then
            local key = line:match('^%s*([%w_]+)%s*=')
            if key then
                local trailing = code:match('%-%-%s*(.-)%s*$')
                local own = table.concat(block, ' ')
                if own ~= '' then
                    groupDesc = own
                elseif not lastWasKey then
                    groupDesc = nil
                end
                local base = own ~= '' and own or (groupDesc or '')
                local d = base
                if trailing and trailing ~= '' then
                    if base == '' then
                        d = trailing
                    elseif own == '' then
                        d = trailing .. ' (' .. base .. ')'
                    else
                        d = base .. ' ' .. trailing
                    end
                end
                if desc[key] == nil then
                    order[#order + 1] = key
                    desc[key] = d
                end
                block = {}
                lastWasKey = true
            else
                block = {}
            end
        end
        local noComment = code:gsub('%-%-.*$', '')
        for c in noComment:gmatch('[{}]') do
            depth = depth + (c == '{' and 1 or -1)
        end
    end
    for _, extra in ipairs(PHONE_EXTRA[file] or {}) do
        if not desc[extra.key] then
            local at = #order + 1
            for n, k in ipairs(order) do
                if k == extra.after then at = n + 1 end
            end
            table.insert(order, at, extra.key)
            desc[extra.key] = extra.desc
        end
    end
    return order, desc
end

local function valueType(v)
    local t = type(v)
    if t == 'boolean' then return 'bool' end
    if t == 'number' then return 'number' end
    if t == 'string' then return 'string' end
    return 'table'
end

local function shown(v)
    if type(v) == 'table' then
        local s = luaValue(v):gsub('%s+', ' ')
        return s
    end
    if type(v) == 'number' then return luaNumber(v) end
    return tostring(v)
end

-- Write settings/xifo_app_<file>.lua with only what differs from the Rules tab's values (or the defaults).
local function writeUser(file, base, effective)
    local keys = {}
    for k, v in pairs(effective) do
        if not deepEqual(v, base[k]) then keys[#keys + 1] = k end
    end
    local path = userPath(file)
    if #keys == 0 then
        if readAll(path) ~= nil then os.remove(path) end
        return
    end
    table.sort(keys, function(a, b) return tostring(a) < tostring(b) end)
    local lines =
    {
        '-- Written by the XIFO Server app: only the settings you changed in the Config tab.',
        '-- Everything else comes from settings/' .. file .. '.lua (the Rules tab) and settings/default/' .. file .. '.lua.',
        'xi = xi or {}',
        'xi.settings = xi.settings or {}',
        'xi.settings.' .. file .. ' = xi.settings.' .. file .. ' or {}',
        '',
    }
    for _, k in ipairs(keys) do
        local key = isIdent(k) and ('.' .. k) or ('[' .. luaValue(k) .. ']')
        lines[#lines + 1] = 'xi.settings.' .. file .. key .. ' = ' .. luaValue(effective[k]) .. ''
    end
    writeAtomic(path, table.concat(lines, '\n') .. '\n')
end

local function needFile(file)
    if not EDITABLE_SET[file or ''] then fail('not an editable settings file: ' .. tostring(file)) end
end

local function parseValue(kind, raw)
    if kind == 'bool' then
        local r = tostring(raw):lower()
        if r == 'true' or r == '1' or r == 'on' then return true end
        if r == 'false' or r == '0' or r == 'off' then return false end
        fail('expected true or false')
    elseif kind == 'number' or kind == 'int' then
        local n = tonumber(raw)
        if n == nil then fail('expected a number') end
        return n
    elseif kind == 'string' or kind == 'choice' then
        return tostring(raw)
    end
    fail('this setting is a table; edit settings/ files by hand for it')
end

-----------------------------------
-- Launcher options (modules/custom/lua/*_config.lua)
-----------------------------------
local function configPath(name) return SRV .. '/modules/custom/lua/' .. name .. '.lua' end

local function loadConfig(name)
    local path = configPath(name)
    if readAll(path) == nil then return {} end
    local ok, res = runIn(path, sandbox())
    if ok and type(res) == 'table' then return res end
    return {}
end

local function effectiveWorld(item, cfg)
    local v = cfg[item.key]
    if item.type == 'bool' then
        if item.default == true then return v ~= false end
        return v == true
    elseif item.type == 'int' then
        local n = tonumber(v)
        if n == nil then return item.default end
        n = math.floor(n)
        return math.max(item.min, math.min(item.max, n))
    elseif item.type == 'choice' then
        for _, c in ipairs(item.choices) do
            if v == c then return v end
        end
        return item.default
    end
    return v
end

-----------------------------------
-- commands
-----------------------------------
if not SRV or not CMD then
    fail('usage: xifoctl.lua <server folder> <command> [args]')
end

if CMD == 'files' then
    local files = {}
    for _, f in ipairs(EDITABLE) do
        local d = loadDefaults(f)
        local e = loadEffective(f, d)
        local total, changed = 0, 0
        for k, v in pairs(d) do
            total = total + 1
            if not deepEqual(v, e[k]) then changed = changed + 1 end
        end
        files[#files + 1] = { name = f, total = total, changed = changed }
    end
    out({ ok = true, files = files })

elseif CMD == 'settings' then
    local file = arg[3]
    needFile(file)
    local from = math.max(1, tonumber(arg[4]) or 1)
    local count = math.max(1, tonumber(arg[5]) or 100000)
    local d = loadDefaults(file)
    local b = loadBase(file, d)
    local e = loadEffective(file, d)
    local order, desc = describe(file)
    -- keys the text scan missed still show, after the rest
    local seen = {}
    for _, k in ipairs(order) do seen[k] = true end
    local extra = {}
    for k in pairs(d) do
        if not seen[k] then extra[#extra + 1] = k end
    end
    table.sort(extra)
    for _, k in ipairs(extra) do order[#order + 1] = k end

    local items = { __array = true }
    for i = from, math.min(#order, from + count - 1) do
        local k = order[i]
        if d[k] ~= nil then
            local text = desc[k] or ''
            if #text > 600 then text = text:sub(1, 597) .. '...' end
            items[#items + 1] =
            {
                key = k,
                type = valueType(d[k]),
                value = shown(e[k]),
                default = shown(d[k]),
                rules = shown(b[k]),
                changed = not deepEqual(d[k], e[k]),
                mine = not deepEqual(b[k], e[k]),     -- set in this (Config) tab, over the Rules tab's value
                desc = text,
            }
        end
    end
    out({ ok = true, file = file, total = #order, from = from, items = items })

elseif CMD == 'set' or CMD == 'reset' then
    local file, key = arg[3], arg[4]
    needFile(file)
    local d = loadDefaults(file)
    if key == nil or d[key] == nil then fail('no setting ' .. tostring(key) .. ' in ' .. file) end
    local b = loadBase(file, d)
    local e = loadEffective(file, d)
    if CMD == 'reset' then
        e[key] = deepCopy(b[key])     -- back to the Rules tab's value (or the default)
    else
        if arg[5] == nil then fail('no value given') end
        e[key] = parseValue(valueType(d[key]), arg[5])
    end
    writeUser(file, b, e)
    out({ ok = true, key = key, value = shown(e[key]), changed = not deepEqual(d[key], e[key]) })

elseif CMD == 'world' then
    local want = arg[3]
    local sections = { __array = true }
    for _, s in ipairs(WORLD) do
      if want == nil or want == s.tab then
        local cfg = loadConfig(s.file)
        local items = { __array = true }
        for _, it in ipairs(s.items) do
            items[#items + 1] =
            {
                key = it.key, type = it.type, label = it.label, default = it.default,
                min = it.min, max = it.max, choices = it.choices, labels = it.labels, desc = it.desc,
                value = effectiveWorld(it, cfg),
            }
        end
        sections[#sections + 1] = { id = s.id, title = s.title, note = s.note, items = items }
      end
    end
    out({ ok = true, sections = sections })

elseif CMD == 'world-set' then
    local id = arg[3]
    local section
    for _, s in ipairs(WORLD) do
        if s.id == id then section = s end
    end
    if not section then fail('no option section ' .. tostring(id)) end
    local cfg = loadConfig(section.file)
    local byKey = {}
    for _, it in ipairs(section.items) do byKey[it.key] = it end
    local n = 0
    for i = 4, #arg do
        local k, v = arg[i]:match('^([%w_]+)=(.*)$')
        local it = k and byKey[k]
        if not it then fail('unknown option ' .. tostring(arg[i])) end
        local val = parseValue(it.type, v)
        if it.type == 'int' then
            val = math.floor(val)
            if val < it.min or val > it.max then
                fail(string.format('%s must be %d to %d', it.label, it.min, it.max))
            end
        elseif it.type == 'choice' then
            local okc = false
            for _, c in ipairs(it.choices) do
                if c == val then okc = true end
            end
            if not okc then fail(it.label .. ': not one of the choices') end
        end
        cfg[k] = val
        n = n + 1
    end
    local text = '-- Written by the XIFO Server app (the Windows launcher writes this file on a PC).\nreturn ' ..
        luaValue(cfg) .. '\n'
    writeAtomic(configPath(section.file), text)
    out({ ok = true, changed = n })

elseif CMD == 'phone-defaults' then
    local cfg = loadConfig('crowds_config')
    local changed = false
    if cfg.chat_ai == nil or arg[3] == 'import' then
        changed = cfg.chat_ai ~= false
        cfg.chat_ai = false
    end
    if changed then
        writeAtomic(configPath('crowds_config'), '-- Written by the XIFO Server app (the Windows launcher writes this file on a PC).\nreturn ' ..
            luaValue(cfg) .. '\n')
    end
    out({ ok = true, changed = changed })

elseif CMD == 'status' then
    local procs = {}
    local all, any = true, false
    for pair in (os.getenv('XIFO_PROCS') or ''):gmatch('%S+') do
        local name, up = pair:match('^([%w_]+)=(%d)$')
        if name then
            procs[name] = up == '1'
            all = all and up == '1'
            any = any or up == '1'
        end
    end
    local probe = io.open(SRV .. '/xi_map', 'rb')
    local built = probe ~= nil
    if probe then probe:close() end
    out(
    {
        ok = true,
        built = built,
        state = (all and any) and 'running' or (any and 'partial' or 'stopped'),
        procs = procs,
        db = os.getenv('XIFO_DB') == '1',
        ip = os.getenv('XIFO_IP') or '',
        ipMode = os.getenv('XIFO_IPMODE') or 'auto',
        detected = os.getenv('XIFO_DETECTED') or '',
        tailscale = os.getenv('XIFO_TAILSCALE') or '',
        fingerprint = os.getenv('XIFO_FINGERPRINT') or '',
        zoneip = os.getenv('XIFO_ZONEIP') or '',
        serverName = shown(loadEffective('main', loadDefaults('main')).SERVER_NAME or ''),
        accountCreation = loadEffective('login', loadDefaults('login')).ACCOUNT_CREATION ~= false,
    })

else
    fail('unknown command ' .. tostring(CMD))
end
