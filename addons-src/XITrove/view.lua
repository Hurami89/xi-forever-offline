--[[
XITrove view: what a list shows, made from the stacks it was given. Pure Lua (no game, no ImGui, no server): searching,
filtering by category, sorting, and showing equal plain stacks as one line with the sum of their quantities.

Nothing here changes a stack, joins stacks in the game or in the trove, or takes part in a transfer: a group is a way
of DISPLAYING its member stacks, and every member stays its own stack with its own row or slot.

  stack = { key = unique text, id = item id, name = text, qty = number, cat = category key, plain = bool,
            order = number (bag slot or trove row id), ... (whatever else the caller keeps on it) }
  plain: the stack has nothing of its own beside item and quantity - no signature, no augments or other own data, not
         unknown or damaged, not in use. Only plain stacks of the same item are ever shown as one line.

  V.category(resource)                 -> category key of an item resource (the game's own item type and flags)
  V.gear(resource)                     -> { jobs, level, slots } of a weapon or armor, else nil (stack.gear)
  V.describe(resource)                 -> { { role, text }, ... } what an item is, for its tooltip (0.8.6)
  V.job_options(myJob, myLevel)        -> the job drop-down: Any job, My job (WAR 37), WAR, MNK, ...
  V.build(stacks, { search, category, sort, group, expanded = { [group key] = true },
                    job = 'any' | 'mine' | 'THF', myJob, myLevel, slot = key of V.SLOTS })
        -> entries, stats
     entry = { kind = 'stack', stack = s }                                    one stack
           | { kind = 'group', key, id, name, cat, qty (sum), members = { s, ... }, open = bool }   equal plain stacks
           | { kind = 'member', stack = s, group = entry, index = n }         a stack of an opened group (after it)
     stats = { stacks = shown stacks, total = stacks given, groups = number of groups }
]]

local V = {}

-- The game's own item types (Ashita SDK, ffxi/enums.h, ItemType) and the item flags used here (ItemFlags).
V.TYPE = { ITEM = 1, QUEST = 2, FISH = 3, WEAPON = 4, ARMOR = 5, LINKSHELL = 6, USABLE = 7, CRYSTAL = 8, CURRENCY = 9, FURNISHING = 10,
           PLANT = 11, FLOWERPOT = 12, PUPPET = 13, MANNEQUIN = 14, BOOK = 15 }
V.FLAG_SCROLL = 0x0080

V.CATEGORIES = {
    { key = 'all', label = 'All items' },
    { key = 'weapon', label = 'Weapons' },
    { key = 'armor', label = 'Armor' },
    { key = 'usable', label = 'Consumables' },
    { key = 'scroll', label = 'Scrolls' },
    { key = 'crystal', label = 'Crystals' },
    { key = 'material', label = 'Materials' },
    { key = 'furnishing', label = 'Furnishings' },
    { key = 'other', label = 'Other' },
}

V.CATEGORY_RANK, V.CATEGORY_LABEL = {}, {}
for i, cat in ipairs(V.CATEGORIES) do
    V.CATEGORY_RANK[cat.key], V.CATEGORY_LABEL[cat.key] = i, cat.label
end

V.SORTS = {
    { key = 'order', label = 'As stored' },
    { key = 'name', label = 'Name A-Z' },
    { key = 'name_desc', label = 'Name Z-A' },
    { key = 'qty', label = 'Quantity' },
    { key = 'category', label = 'Category' },
}

local function has_flag(flags, bit)
    flags = tonumber(flags) or 0
    return math.floor(flags / bit) % 2 == 1
end

-- (2026-12-16, Ryusajin's suggestion) gear for a job, a level and a slot. The game's own item data: Jobs has bit n set
-- for job n (WAR = 1), Slots bit n for equipment slot n (as squadtrade and squad.lua number them), Level is the level
-- the item needs. Only weapons and armor have them; while any of these filters is set, nothing else is shown.
V.JOBS = { 'WAR', 'MNK', 'WHM', 'BLM', 'RDM', 'THF', 'PLD', 'DRK', 'BST', 'BRD', 'RNG', 'SAM', 'NIN', 'DRG', 'SMN', 'BLU', 'COR', 'PUP',
           'DNC', 'SCH', 'GEO', 'RUN' } -- (2026-12-26) the optional jobs, for a world that has them switched on

V.JOB_ID = {}
for i, name in ipairs(V.JOBS) do
    V.JOB_ID[name] = i
end

V.SLOTS = {
    { key = 'all', label = 'All slots' },
    { key = 'weapons', label = 'Weapons', bits = { 0, 1, 2, 3 } },
    { key = 'main', label = 'Main', bits = { 0 } },
    { key = 'sub', label = 'Sub', bits = { 1 } },
    { key = 'ranged', label = 'Ranged', bits = { 2 } },
    { key = 'ammo', label = 'Ammo', bits = { 3 } },
    { key = 'head', label = 'Head', bits = { 4 } },
    { key = 'body', label = 'Body', bits = { 5 } },
    { key = 'hands', label = 'Hands', bits = { 6 } },
    { key = 'legs', label = 'Legs', bits = { 7 } },
    { key = 'feet', label = 'Feet', bits = { 8 } },
    { key = 'neck', label = 'Neck', bits = { 9 } },
    { key = 'waist', label = 'Waist', bits = { 10 } },
    { key = 'ears', label = 'Earrings', bits = { 11, 12 } },
    { key = 'rings', label = 'Rings', bits = { 13, 14 } },
    { key = 'back', label = 'Back', bits = { 15 } },
}

V.SLOT_BITS = {}
for _, o in ipairs(V.SLOTS) do
    V.SLOT_BITS[o.key] = o.bits
end

local function has_bit(mask, n)
    return math.floor((tonumber(mask) or 0) / (2 ^ n)) % 2 == 1
end

-- the job choices of a list: anyone, "my job" (main job and level, as `job` and `level` are given; left out when
-- unknown), then every job by name
function V.job_options(job, level)
    local options = { { key = 'any', label = 'Any job' } }
    job, level = tonumber(job), tonumber(level)
    if job ~= nil and job >= 1 and level ~= nil and level >= 1 then
        options[#options + 1] = { key = 'mine', label = string.format('My job (%s %d)', V.JOBS[job] or ('job ' .. job), level) }
    end

    for i, name in ipairs(V.JOBS) do
        options[#options + 1] = { key = name, label = name }
    end

    return options
end

-- weapon / armor / usable / scroll / crystal / material / furnishing / other, from the item resource of the game
-- a numeric field of an item resource. The game gives its resources as userdata (Ashita's IItem), tests and other
-- callers may give a table: both are read the same way, and whatever cannot be read is simply not there.
local function field(res, name)
    local ok, value = pcall(function() return res[name] end)
    return ok and tonumber(value) or nil
end

function V.category(res)
    local holds = type(res)
    if holds ~= 'table' and holds ~= 'userdata' and holds ~= 'cdata' then
        return 'other'
    end

    local kind = field(res, 'Type') or 0
    local flags = field(res, 'Flags') or 0
    local T = V.TYPE
    if kind == T.WEAPON then
        return 'weapon'
    elseif kind == T.ARMOR then
        return 'armor'
    elseif kind == T.CRYSTAL then
        return 'crystal'
    elseif kind == T.USABLE then
        return has_flag(flags, V.FLAG_SCROLL) and 'scroll' or 'usable'
    elseif kind == T.FURNISHING or kind == T.PLANT or kind == T.FLOWERPOT or kind == T.MANNEQUIN then
        return 'furnishing'
    elseif kind == T.ITEM or kind == T.FISH then
        return has_flag(flags, V.FLAG_SCROLL) and 'scroll' or 'material'
    end

    return 'other'
end

-- { jobs, level, slots } of a weapon or a piece of armor, from its item resource; nil for anything else
function V.gear(res)
    local holds = type(res)
    if holds ~= 'table' and holds ~= 'userdata' and holds ~= 'cdata' then
        return nil
    end

    local kind = field(res, 'Type') or 0
    if kind ~= V.TYPE.WEAPON and kind ~= V.TYPE.ARMOR then
        return nil
    end

    return { jobs = field(res, 'Jobs') or 0, level = field(res, 'Level') or 0, slots = field(res, 'Slots') or 0 }
end

-- (0.8.6, DanosaurusRexx on Discord) what an item is, for its tooltip: its kind, what the game's own help text says (the
-- stats), then its level and jobs. All of it is the game's own item data; what cannot be read is left out.
V.FLAG_EX, V.FLAG_RARE = 0x4000, 0x8000
V.SKILLS = { [1] = 'Hand-to-Hand', [2] = 'Dagger', [3] = 'Sword', [4] = 'Great Sword', [5] = 'Axe', [6] = 'Great Axe', [7] = 'Scythe', [8] = 'Polearm',
             [9] = 'Katana', [10] = 'Great Katana', [11] = 'Club', [12] = 'Staff', [25] = 'Archery', [26] = 'Marksmanship', [27] = 'Throwing' }
V.ELEMENTS = { [0x1F] = 'Fire', [0x20] = 'Ice', [0x21] = 'Wind', [0x22] = 'Earth', [0x23] = 'Lightning', [0x24] = 'Water', [0x25] = 'Light', [0x26] = 'Dark' }

-- the game's help text as this font can show it: an element's symbol becomes its name ("Fire+4"). nil: there is none
-- ("." is what the files hold for an item they do not describe).
function V.help_text(res)
    local ok, text = pcall(function() return res.Description[1] end)
    if not ok or type(text) ~= 'string' or string.match(text, '^[%.%s]*$') then
        return nil
    end

    text = string.gsub(text, '\239([\031-\038])', function(ch) return V.ELEMENTS[string.byte(ch)] end)
    text = string.gsub(text, '\129\096', '~')
    text = string.gsub(string.gsub(text, '\r\n?', '\n'), '%z.*$', '')
    return (string.gsub(text, '%s+$', ''))
end

local function jobs_text(mask)
    local names = {}
    for i, name in ipairs(V.JOBS) do
        if has_bit(mask, i) then
            names[#names + 1] = name
        end
    end

    return #names == #V.JOBS and 'All jobs' or table.concat(names, '/')
end

local function slots_text(mask)
    local names = {}
    for _, o in ipairs(V.SLOTS) do
        if o.bits ~= nil and o.key ~= 'weapons' then
            for _, n in ipairs(o.bits) do
                if has_bit(mask, n) then
                    names[#names + 1] = o.label
                    break
                end
            end
        end
    end

    return table.concat(names, '/')
end

function V.describe(res)
    local lines = {}
    local holds = type(res)
    if holds ~= 'table' and holds ~= 'userdata' and holds ~= 'cdata' then
        return lines
    end

    local flags = field(res, 'Flags') or 0
    local gear = V.gear(res)
    local kind = {}
    if has_flag(flags, V.FLAG_RARE) then
        kind[#kind + 1] = 'Rare'
    end

    if has_flag(flags, V.FLAG_EX) then
        kind[#kind + 1] = 'Ex'
    end

    if gear ~= nil then
        local slot = slots_text(gear.slots)
        local skill = field(res, 'Type') == V.TYPE.WEAPON and V.SKILLS[field(res, 'Skill') or 0] or nil
        kind[#kind + 1] = skill or (slot ~= '' and slot or nil)
    end

    if #kind > 0 then
        lines[#lines + 1] = { role = 'kind', text = table.concat(kind, '  ') }
    end

    local help = V.help_text(res)
    if help ~= nil then
        lines[#lines + 1] = { role = 'help', text = help }
    end

    if gear ~= nil then
        local jobs = jobs_text(gear.jobs)
        local wear = (gear.level > 0 and 'Lv' .. gear.level or '') .. (gear.level > 0 and jobs ~= '' and '  ' or '') .. jobs
        if wear ~= '' then
            lines[#lines + 1] = { role = 'wear', text = wear }
        end
    end

    return lines
end

-- the gear part of a list's options: { job = job number or nil, level = highest level or nil, bits = slot bits or nil }
-- (nil: no gear filter). opts.job: 'any' / nil, 'mine' (with opts.myJob, opts.myLevel) or a job's name ('THF'); opts.slot: a key
-- of V.SLOTS.
local function gear_filter(opts)
    local job, level = nil, nil
    if opts.job == 'mine' then
        job, level = tonumber(opts.myJob), tonumber(opts.myLevel)
        if job == nil or level == nil then
            job, level = nil, nil -- (the character's job is not known yet: no filter rather than an empty list)
        end
    elseif V.JOB_ID[opts.job] ~= nil then
        job = V.JOB_ID[opts.job]
    end

    local bits = V.SLOT_BITS[opts.slot or 'all']
    if job == nil and bits == nil then
        return nil
    end

    return { job = job, level = level, bits = bits }
end

-- { levels = { [job] = level } } of a spell scroll, from the game's spell record; nil: no spell
function V.learn(spell)
    local levels, any = {}, false
    local ok = pcall(function()
        for job = 1, #V.JOBS do
            local level = tonumber(spell.LevelRequired[job + 1])
            if level ~= nil and level > 0 then
                levels[job], any = level, true
            end
        end
    end)
    return ok and any and { levels = levels } or nil
end

local function fits(gear, want)
    if gear == nil then
        return false
    end

    if gear.levels ~= nil then -- a scroll: who can learn it; it goes in no equipment slot
        local level = want.job ~= nil and gear.levels[want.job] or nil
        return want.bits == nil and level ~= nil and (want.level == nil or level <= want.level)
    end

    if want.job ~= nil and not has_bit(gear.jobs, want.job) then
        return false
    end

    if want.level ~= nil and (gear.level or 0) > want.level then
        return false
    end

    if want.bits ~= nil then
        for _, n in ipairs(want.bits) do
            if has_bit(gear.slots, n) then
                return true
            end
        end

        return false
    end

    return true
end

local function lower(text)
    return string.lower(tostring(text or ''))
end

-- the text typed into a search field, as it is compared (no pattern characters: a plain "contains")
function V.needle(text)
    text = lower(text):gsub('^%s+', ''):gsub('%s+$', '')
    return text
end

local function by_order(a, b)
    return (a.order or 0) < (b.order or 0)
end

local COMPARE = {
    order = function(a, b)
        return (a.order or 0) < (b.order or 0)
    end,
    name = function(a, b)
        if a.lname ~= b.lname then
            return a.lname < b.lname
        end

        return (a.order or 0) < (b.order or 0)
    end,
    name_desc = function(a, b)
        if a.lname ~= b.lname then
            return a.lname > b.lname
        end

        return (a.order or 0) < (b.order or 0)
    end,
    qty = function(a, b)
        if a.qty ~= b.qty then
            return a.qty > b.qty
        end

        if a.lname ~= b.lname then
            return a.lname < b.lname
        end

        return (a.order or 0) < (b.order or 0)
    end,
    category = function(a, b)
        local ra, rb = V.CATEGORY_RANK[a.cat] or 99, V.CATEGORY_RANK[b.cat] or 99
        if ra ~= rb then
            return ra < rb
        end

        if a.lname ~= b.lname then
            return a.lname < b.lname
        end

        return (a.order or 0) < (b.order or 0)
    end,
}

function V.build(stacks, opts)
    opts = opts or {}
    local needle = V.needle(opts.search)
    local category = (opts.category ~= nil and opts.category ~= 'all') and opts.category or nil
    local want = gear_filter(opts)
    local stats = { stacks = 0, total = #(stacks or {}), groups = 0 }

    -- 1. what passes the search, the category and the gear filter (s.gear: V.gear of the stack's item)
    local shown = {}
    for _, s in ipairs(stacks or {}) do
        if (category == nil or s.cat == category) and (needle == '' or string.find(lower(s.name), needle, 1, true) ~= nil)
            and (want == nil or fits(s.gear or s.learn, want)) then
            shown[#shown + 1] = s
        end
    end

    stats.stacks = #shown

    -- 2. equal plain stacks become one line (two or more of them); everything else stays a line of its own
    local lines, groups = {}, {}
    for _, s in ipairs(shown) do
        local line
        if opts.group ~= false and s.plain == true and s.id ~= nil then
            local g = groups[s.id]
            if g == nil then
                g = { kind = 'group', key = 'g' .. tostring(s.id), id = s.id, name = s.name, cat = s.cat, qty = 0, members = {}, order = s.order }
                groups[s.id] = g
                lines[#lines + 1] = g
            end

            g.members[#g.members + 1] = s
            g.qty = g.qty + (tonumber(s.qty) or 0)
            g.order = math.min(g.order or s.order or 0, s.order or 0)
        else
            line = { kind = 'stack', stack = s, name = s.name, cat = s.cat, qty = tonumber(s.qty) or 0, order = s.order }
            lines[#lines + 1] = line
        end
    end

    for i, line in ipairs(lines) do
        if line.kind == 'group' then
            if #line.members == 1 then
                local s = line.members[1]
                lines[i] = { kind = 'stack', stack = s, name = s.name, cat = s.cat, qty = tonumber(s.qty) or 0, order = s.order }
            else
                table.sort(line.members, by_order)
                stats.groups = stats.groups + 1
            end
        end
    end

    -- 3. the order
    for _, line in ipairs(lines) do
        line.lname = lower(line.name)
    end

    table.sort(lines, COMPARE[opts.sort] or COMPARE.order)

    -- 4. an opened group is followed by its stacks
    local entries = {}
    local expanded = opts.expanded or {}
    for _, line in ipairs(lines) do
        entries[#entries + 1] = line
        if line.kind == 'group' then
            line.open = expanded[line.key] == true
            if line.open then
                for index, s in ipairs(line.members) do
                    entries[#entries + 1] = { kind = 'member', stack = s, group = line, index = index }
                end
            end
        end
    end

    return entries, stats
end

-- the group line that holds the stack with this key (nil: none, or the stack is a line of its own)
function V.group_of(entries, key)
    for _, e in ipairs(entries or {}) do
        if e.kind == 'group' then
            for _, s in ipairs(e.members) do
                if s.key == key then
                    return e
                end
            end
        end
    end

    return nil
end

return V
