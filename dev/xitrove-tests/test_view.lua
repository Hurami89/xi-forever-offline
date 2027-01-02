-- XITrove addon: view.lua (search, categories, order, equal plain stacks shown as one line). Pure Lua, no game.
local here = (arg and arg[0] or ''):match('^(.*)[/\\]') or '.'
local ADDON = os.getenv('XITROVE_ADDON_DIR') or (here .. '/../../addons-src/XITrove')
local V = dofile(ADDON .. '/view.lua')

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

local function stack(key, id, name, qty, cat, plain, order, more)
    local s = { key = key, id = id, name = name, qty = qty, cat = cat, plain = plain, order = order }
    for k, v in pairs(more or {}) do
        s[k] = v
    end

    return s
end

local function names(entries)
    local out = {}
    for _, e in ipairs(entries) do
        if e.kind == 'group' then
            out[#out + 1] = string.format('[%s x%d /%d]', e.name, e.qty, #e.members)
        elseif e.kind == 'member' then
            out[#out + 1] = string.format('(%s %d)', e.stack.key, e.stack.qty)
        else
            out[#out + 1] = string.format('%s x%d', e.stack.name, e.stack.qty)
        end
    end

    return table.concat(out, ' ; ')
end

-- An item resource as the GAME gives it: userdata whose fields are read through a metatable (Ashita's IItem), not a
-- Lua table. strict: reading a field it does not have is an error (as some bindings do) instead of nil.
-- Only LuaJIT - the Lua the game runs - can make userdata from Lua (newproxy); under another Lua this returns nil.
local function as_userdata(fields, strict)
    if type(newproxy) ~= 'function' then
        return nil
    end

    local u = newproxy(true)
    getmetatable(u).__index = function(_, k)
        if fields[k] == nil and strict then
            error('no such field: ' .. tostring(k))
        end

        return fields[k]
    end

    return u
end

section('the game\'s real item classifications (dev/xitrove-tests/real_items.lua, read from the client\'s item files)')
do
    local REAL = dofile(here .. '/real_items.lua')
    local EXPECT = {
        crystal = { 4096, 4097, 4098, 4099, 4103, 4238 },
        material = { 640, 698, 912, 1126 },
        usable = { 4148, 4112, 4116, 4376, 4509, 4401, 605, 1021 },
        scroll = { 4609, 4752 },
        weapon = { 16385, 16465, 16535, 17318, 17396 },
        armor = { 12440, 12568, 13446 },
        furnishing = { 3, 21, 92, 216, 572 },
        other = { 513 },
    }
    local covered = 0
    for cat, ids in pairs(EXPECT) do
        for _, id in ipairs(ids) do
            local res = REAL.items[id]
            covered = covered + 1
            check(res ~= nil and V.category(res) == cat, string.format('%s (%d) is %s: %s', res and res.name or '?', id, cat, tostring(res and V.category(res))))
            -- the same item as the game hands it out: userdata, not a table (this is what the playtest of 0.2.0 hit:
            -- every item was "Other", so "Crystals" showed nothing)
            if as_userdata({}) ~= nil and res ~= nil then
                check(V.category(as_userdata(res)) == cat, string.format('%s as userdata is %s: %s', res.name, cat, V.category(as_userdata(res))))
                check(V.category(as_userdata(res, true)) == cat, string.format('%s as strict userdata is %s', res.name, cat))
            end
        end
    end

    local n = 0
    for _ in pairs(REAL.items) do
        n = n + 1
    end

    check(covered == n, 'every item of the file has an expected category: ' .. covered .. ' of ' .. n)
    -- the mapping rests on these facts of the real files
    check(REAL.types[8] == 24, 'the game has its crystals as their own type (8): ' .. tostring(REAL.types[8]))
    check(REAL.scrollTypes[7] == 555 and REAL.scrollTypes[1] == nil, 'spell scrolls are usable items (7) with the Scroll flag')
    -- every category but "all" has a real item behind it
    local seen = {}
    for _, res in pairs(REAL.items) do
        seen[V.category(res)] = true
    end

    for _, cat in ipairs(V.CATEGORIES) do
        check(cat.key == 'all' or seen[cat.key] == true, 'a real item in ' .. cat.key)
    end

    -- a filtered list of real items, each given as the game gives it
    if as_userdata({}) ~= nil then
        local stacks, order = {}, 0
        for id, res in pairs(REAL.items) do
            order = order + 1
            stacks[#stacks + 1] = stack('t' .. id, id, res.name, 1, V.category(as_userdata(res)), true, order)
        end

        local crystals = V.build(stacks, { category = 'crystal', sort = 'name' })
        check(#crystals == 6 and crystals[1].stack.name == 'Dark Crystal', 'the Crystals category of a trove of real items: ' .. names(crystals))
        check(#V.build(stacks, { category = 'scroll' }) == 2 and #V.build(stacks, { category = 'weapon' }) == 5
            and #V.build(stacks, { category = 'armor' }) == 3 and #V.build(stacks, { category = 'usable' }) == 8
            and #V.build(stacks, { category = 'material' }) == 4 and #V.build(stacks, { category = 'furnishing' }) == 5
            and #V.build(stacks, { category = 'other' }) == 1, 'every category of that trove')
    else
        print('   (this Lua cannot make userdata: the userdata checks run under LuaJIT, the Lua of the game)')
    end
end

section('categories come from the game\'s own item type and flags')
do
    -- a resource whose fields cannot be read at all is "other", never an error
    if as_userdata({}) ~= nil then
        local broken = newproxy(true)
        getmetatable(broken).__index = function() error('gone') end
        check(V.category(broken) == 'other' and V.category(as_userdata({})) == 'other', 'an unreadable or empty userdata resource')
    end

    check(V.category({ Type = 4 }) == 'weapon' and V.category({ Type = 5 }) == 'armor' and V.category({ Type = 8 }) == 'crystal', 'weapon, armor, crystal')
    check(V.category({ Type = 7, Flags = 0x0200 }) == 'usable', 'a usable item is a consumable')
    check(V.category({ Type = 7, Flags = 0x0080 + 0x0200 }) == 'scroll' and V.category({ Type = 1, Flags = 0x0080 }) == 'scroll', 'the scroll flag makes a scroll')
    check(V.category({ Type = 1, Flags = 0 }) == 'material' and V.category({ Type = 3 }) == 'material', 'general items and fish are materials')
    check(V.category({ Type = 10 }) == 'furnishing' and V.category({ Type = 11 }) == 'furnishing' and V.category({ Type = 14 }) == 'furnishing', 'furnishings')
    check(V.category({ Type = 2 }) == 'other' and V.category({ Type = 9 }) == 'other' and V.category({ Type = 27 }) == 'other', 'everything else')
    check(V.category(nil) == 'other' and V.category({}) == 'other' and V.category('x') == 'other', 'no resource: other, never an error')
    check(V.CATEGORIES[1].key == 'all' and #V.CATEGORIES == 9, 'the category list')
    for _, cat in ipairs(V.CATEGORIES) do
        check(V.CATEGORY_LABEL[cat.key] == cat.label and V.CATEGORY_RANK[cat.key] ~= nil, 'label and rank of ' .. cat.key)
    end

    local keys = {}
    for _, sort in ipairs(V.SORTS) do
        keys[#keys + 1] = sort.key
    end

    check(table.concat(keys, ',') == 'order,name,name_desc,qty,category', 'the orders offered: ' .. table.concat(keys, ','))
end

local function sample()
    return {
        stack('a', 4381, 'Dhalmel Meat', 12, 'usable', true, 1),
        stack('b', 16535, 'Bronze Sword', 1, 'weapon', false, 2, { marked = true }),  -- augmented: its own data
        stack('c', 4381, 'Dhalmel Meat', 12, 'usable', true, 3),
        stack('d', 4096, 'Fire Crystal', 7, 'crystal', true, 4),
        stack('e', 16535, 'Bronze Sword', 1, 'weapon', true, 5),
        stack('f', 671, 'Silver Sheet', 4, 'material', false, 6),                      -- signed
        stack('g', 671, 'Silver Sheet', 6, 'material', true, 7),
        stack('h', 4381, 'Dhalmel Meat', 5, 'usable', true, 8),
    }
end

section('equal plain stacks are one line; everything with something of its own stays its own line')
do
    local entries, stats = V.build(sample(), {})
    check(names(entries) == '[Dhalmel Meat x29 /3] ; Bronze Sword x1 ; Fire Crystal x7 ; Bronze Sword x1 ; Silver Sheet x4 ; Silver Sheet x6',
        'grouped, in the order stored: ' .. names(entries))
    check(stats.total == 8 and stats.stacks == 8 and stats.groups == 1, 'counts')
    -- the two Dhalmel Meat stacks of 12 from the brief
    local two = V.build({ stack('a', 4381, 'Dhalmel Meat', 12, 'usable', true, 1), stack('b', 4381, 'Dhalmel Meat', 12, 'usable', true, 2) }, {})
    check(#two == 1 and two[1].kind == 'group' and two[1].qty == 24 and two[1].name == 'Dhalmel Meat', 'two stacks of 12 show as x24')
    check(two[1].members[1].qty == 12 and two[1].members[2].qty == 12 and two[1].members[1].key == 'a', 'the two stacks are still two stacks of 12')

    -- a signed or augmented stack is never inside a group, also not with a plain one of the same item
    local sword = V.build({ stack('p', 16535, 'Bronze Sword', 1, 'weapon', true, 1), stack('q', 16535, 'Bronze Sword', 1, 'weapon', false, 2),
                            stack('r', 16535, 'Bronze Sword', 1, 'weapon', false, 3) }, {})
    check(#sword == 3 and sword[1].kind == 'stack' and sword[2].kind == 'stack' and sword[3].kind == 'stack', 'own data is never grouped: ' .. names(sword))
    local mixed = V.build({ stack('p', 671, 'Silver Sheet', 3, 'material', true, 1), stack('q', 671, 'Silver Sheet', 3, 'material', true, 2),
                            stack('r', 671, 'Silver Sheet', 3, 'material', false, 3) }, {})
    check(names(mixed) == '[Silver Sheet x6 /2] ; Silver Sheet x3', 'two plain and one signed: ' .. names(mixed))

    -- different items are never one line, whatever their names
    local same = V.build({ stack('p', 1, 'Thing', 2, 'material', true, 1), stack('q', 2, 'Thing', 2, 'material', true, 2) }, {})
    check(#same == 2, 'two items with one name stay two lines')

    -- nothing is changed in what was given
    local given = sample()
    V.build(given, { sort = 'qty', search = 'meat', expanded = { g4381 = true } })
    check(#given == 8 and given[1].key == 'a' and given[1].qty == 12 and given[3].qty == 12 and given[8].order == 8, 'the stacks given are left as they were')
    local off = V.build(sample(), { group = false })
    check(#off == 8, 'grouping can be switched off')
end

section('an opened group is followed by its stacks')
do
    local entries = V.build(sample(), { expanded = { g4381 = true } })
    check(names(entries) == '[Dhalmel Meat x29 /3] ; (a 12) ; (c 12) ; (h 5) ; Bronze Sword x1 ; Fire Crystal x7 ; Bronze Sword x1 ; Silver Sheet x4 ; Silver Sheet x6',
        'opened: ' .. names(entries))
    check(entries[1].open == true and entries[2].group == entries[1] and entries[2].index == 1 and entries[4].index == 3, 'members know their group')
    check(V.group_of(entries, 'c') == entries[1] and V.group_of(entries, 'b') == nil and V.group_of(entries, 'zz') == nil and V.group_of(nil, 'a') == nil, 'group_of')
    local closed = V.build(sample(), {})
    check(closed[1].open == false and V.group_of(closed, 'h') == closed[1], 'a closed group still knows its stacks')
end

section('search: the whole list, by name, never a pattern')
do
    local entries, stats = V.build(sample(), { search = 'meat' })
    check(names(entries) == '[Dhalmel Meat x29 /3]' and stats.stacks == 3 and stats.total == 8, 'meat: ' .. names(entries))
    check(names((V.build(sample(), { search = '  SILVER ' }))) == 'Silver Sheet x4 ; Silver Sheet x6', 'case and spaces do not matter')
    check(#V.build(sample(), { search = 'zzz' }) == 0, 'nothing matches')
    check(#V.build(sample(), { search = '' }) == 6 and #V.build(sample(), { search = nil }) == 6, 'no search text: everything')
    local odd = { stack('a', 1, 'Scroll of Cure (50%)', 1, 'scroll', true, 1), stack('b', 2, 'Hi-Potion +1', 2, 'usable', true, 2), stack('c', 3, 'A.B', 1, 'other', true, 3) }
    check(#V.build(odd, { search = '%' }) == 1 and #V.build(odd, { search = '+1' }) == 1 and #V.build(odd, { search = '(50' }) == 1, 'characters that mean something in a pattern')
    check(#V.build(odd, { search = '.' }) == 1, 'a dot is a dot, not "any character"')
    check(V.needle('  Fire  ') == 'fire', 'needle')
end

section('filter by category')
do
    check(names((V.build(sample(), { category = 'weapon' }))) == 'Bronze Sword x1 ; Bronze Sword x1', 'weapons')
    check(names((V.build(sample(), { category = 'usable' }))) == '[Dhalmel Meat x29 /3]', 'consumables')
    check(#V.build(sample(), { category = 'armor' }) == 0, 'a category with nothing in it')
    check(#V.build(sample(), { category = 'all' }) == 6, 'all')
    check(names((V.build(sample(), { category = 'material', search = 'sheet' }))) == 'Silver Sheet x4 ; Silver Sheet x6', 'category and search together')
end

section('order')
do
    check(names((V.build(sample(), { sort = 'name' }))) == 'Bronze Sword x1 ; Bronze Sword x1 ; [Dhalmel Meat x29 /3] ; Fire Crystal x7 ; Silver Sheet x4 ; Silver Sheet x6',
        'name A-Z: ' .. names((V.build(sample(), { sort = 'name' }))))
    check(names((V.build(sample(), { sort = 'name_desc' }))) == 'Silver Sheet x4 ; Silver Sheet x6 ; Fire Crystal x7 ; [Dhalmel Meat x29 /3] ; Bronze Sword x1 ; Bronze Sword x1',
        'name Z-A: ' .. names((V.build(sample(), { sort = 'name_desc' }))))
    check(names((V.build(sample(), { sort = 'qty' }))) == '[Dhalmel Meat x29 /3] ; Fire Crystal x7 ; Silver Sheet x6 ; Silver Sheet x4 ; Bronze Sword x1 ; Bronze Sword x1',
        'quantity (a group counts with its sum): ' .. names((V.build(sample(), { sort = 'qty' }))))
    check(names((V.build(sample(), { sort = 'category' }))) == 'Bronze Sword x1 ; Bronze Sword x1 ; [Dhalmel Meat x29 /3] ; Fire Crystal x7 ; Silver Sheet x4 ; Silver Sheet x6',
        'category: ' .. names((V.build(sample(), { sort = 'category' }))))
    check(names((V.build(sample(), { sort = 'nonsense' }))) == names((V.build(sample(), {}))), 'an unknown order is the stored order')
    -- the same input always gives the same order (ties are settled by the stored order)
    local a, b = names((V.build(sample(), { sort = 'qty' }))), names((V.build(sample(), { sort = 'qty' })))
    check(a == b, 'stable')
    -- a group opened stays with its stacks in every order, the stacks in stored order
    local opened = names((V.build(sample(), { sort = 'name_desc', expanded = { g4381 = true } })))
    check(string.find(opened, '[Dhalmel Meat x29 /3] ; (a 12) ; (c 12) ; (h 5)', 1, true) ~= nil, 'opened group in another order: ' .. opened)
end

section('many stacks')
do
    local many = {}
    for i = 1, 1000 do
        many[i] = stack('t' .. i, 4000 + (i % 37), 'Item ' .. (i % 37), 1 + (i % 12), ({ 'material', 'usable', 'weapon' })[1 + i % 3], i % 5 ~= 0, i)
    end

    local started = os.clock()
    local entries, stats
    for _ = 1, 20 do
        entries, stats = V.build(many, { sort = 'name', search = 'item 1' })
    end

    local each = (os.clock() - started) / 20
    check(stats.total == 1000 and stats.stacks > 0 and #entries > 0, 'a full trove: ' .. stats.stacks .. ' of ' .. stats.total)
    check(each < 0.05, string.format('building a full trove\'s list takes %.4f s', each))
    local sum = 0
    for _, e in ipairs((V.build(many, {}))) do
        sum = sum + (e.kind == 'group' and #e.members or 1)
    end

    check(sum == 1000, 'every stack is in exactly one line: ' .. sum)
end

section('gear for a job, a level and a slot (2026-12-16)')
do
    -- THF = job 6, WAR = 1, WHM = 3. Slots: hands = bit 6, ears = 11/12, main = 0.
    local function res(kind, jobs, level, slots)
        return { Type = kind, Jobs = jobs, Level = level, Slots = slots }
    end

    local bit = function(n) return 2 ^ n end
    local thfWarGloves = V.gear(res(5, bit(6) + bit(1), 30, bit(6)))
    local whmGloves = V.gear(res(5, bit(3), 10, bit(6)))
    local thfHighDagger = V.gear(res(4, bit(6), 60, bit(0) + bit(1)))
    local anyEarring = V.gear(res(5, 0x7FFFFE, 1, bit(11) + bit(12)))
    check(thfWarGloves.jobs == bit(6) + bit(1) and thfWarGloves.level == 30 and thfWarGloves.slots == bit(6), 'gear read from a resource')
    check(V.gear(res(7, 0, 0, 0)) == nil and V.gear(res(1, 0, 0, 0)) == nil and V.gear(nil) == nil, 'only weapons and armor are gear')
    local ud = as_userdata({ Type = 4, Jobs = bit(6), Level = 5, Slots = 1 }, false)
    if ud ~= nil then
        local gu = V.gear(ud)
        check(gu ~= nil and gu.level == 5 and gu.jobs == bit(6), 'gear read from the game\'s userdata')
    end

    local stacks = {
        stack('a', 1, 'Gloves THF/WAR 30', 1, 'armor', false, 1, { gear = thfWarGloves }),
        stack('b', 2, 'Gloves WHM 10', 1, 'armor', false, 2, { gear = whmGloves }),
        stack('c', 3, 'Dagger THF 60', 1, 'weapon', false, 3, { gear = thfHighDagger }),
        stack('d', 4, 'Earring all 1', 1, 'armor', false, 4, { gear = anyEarring }),
        stack('e', 5, 'Potion', 3, 'usable', true, 5),
    }
    local function shown(opts)
        local out = {}
        for _, e in ipairs((V.build(stacks, opts))) do
            out[#out + 1] = e.stack.key
        end

        return table.concat(out)
    end

    check(shown({}) == 'abcde' and shown({ job = 'any', slot = 'all' }) == 'abcde', 'no gear filter: everything')
    check(shown({ job = 'THF' }) == 'acd', 'THF, any level: ' .. shown({ job = 'THF' }))
    check(shown({ job = 'mine', myJob = 6, myLevel = 37 }) == 'ad', 'my job THF 37 leaves out the level 60 dagger: ' .. shown({ job = 'mine', myJob = 6, myLevel = 37 }))
    check(shown({ job = 'mine', myJob = 6, myLevel = 75 }) == 'acd', 'THF 75 wears the dagger too')
    check(shown({ job = 'mine' }) == 'abcde', 'my job unknown: no filter rather than an empty list')
    check(shown({ slot = 'hands' }) == 'ab', 'hands: ' .. shown({ slot = 'hands' }))
    check(shown({ slot = 'ears' }) == 'd' and shown({ slot = 'weapons' }) == 'c' and shown({ slot = 'sub' }) == 'c', 'earrings, weapons, sub')
    check(shown({ job = 'WHM', slot = 'hands' }) == 'b', 'WHM hands')
    check(shown({ job = 'WAR', slot = 'hands', search = 'gloves' }) == 'a', 'with the search')
    check(shown({ job = 'nonsense', slot = 'nonsense' }) == 'abcde', 'an unknown choice filters nothing')

    -- a scroll goes by who can learn its spell (LevelRequired: job + 1, -1 = never)
    local function spell(levels)
        local required = {}
        for i = 1, 24 do
            required[i] = -1
        end

        for job, level in pairs(levels) do
            required[job + 1] = level
        end

        return { LevelRequired = required }
    end

    local scrolls = {
        stack('f', 6, 'Hojo: Ichi', 1, 'scroll', false, 1, { learn = V.learn(spell({ [13] = 23 })) }),
        stack('g', 7, 'Hojo: Ni', 1, 'scroll', false, 2, { learn = V.learn(spell({ [13] = 48 })) }),
        stack('h', 8, 'Cure', 1, 'scroll', false, 3, { learn = V.learn(spell({ [3] = 1, [5] = 3, [7] = 5 })) }),
        stack('i', 9, 'Ninja Die', 1, 'scroll', false, 4, { learn = V.learn(nil) }),
    }
    local function learnable(opts)
        opts.category = 'scroll'
        local names = {}
        for _, line in ipairs((V.build(scrolls, opts))) do
            names[#names + 1] = line.name
        end

        return table.concat(names, ',')
    end

    check(V.learn(nil) == nil and V.learn(spell({})) == nil, 'no spell, nobody learns it')
    check(learnable({}) == 'Hojo: Ichi,Hojo: Ni,Cure,Ninja Die', 'no job chosen: every scroll')
    check(learnable({ job = 'NIN' }) == 'Hojo: Ichi,Hojo: Ni', 'NIN: ' .. learnable({ job = 'NIN' }))
    check(learnable({ job = 'mine', myJob = 13, myLevel = 25 }) == 'Hojo: Ichi', 'my job NIN 25 leaves out the level 48 scroll')
    check(learnable({ job = 'NIN', slot = 'hands' }) == '', 'a scroll goes in no equipment slot')

    local options = V.job_options(6, 37)
    check(options[1].key == 'any' and options[2].key == 'mine' and options[2].label == 'My job (THF 37)' and options[3].key == 'WAR' and #options == 2 + #V.JOBS, 'job choices: ' .. options[2].label)
    check(#V.job_options(nil, nil) == 1 + #V.JOBS and #V.job_options(6, 0) == 1 + #V.JOBS, 'no "My job" while the job is unknown')
    check(V.SLOTS[1].key == 'all' and V.SLOT_BITS.rings[1] == 13 and V.SLOT_BITS.all == nil, 'slot choices')
end

section('(0.8.6) what an item is')
do
    local function text(res)
        local out = {}
        for _, one in ipairs(V.describe(res)) do
            out[#out + 1] = one.role .. '=' .. one.text
        end

        return table.concat(out, '|')
    end

    local ALL = 0x7FFFFE
    local hairpin = { Type = 5, Flags = 0x8800, Jobs = ALL, Level = 24, Slots = 16, Description = { 'DEF:3 HP-15 DEX+3 AGI+3\nEvasion+10' } }
    check(text(hairpin) == 'kind=Rare  Head|help=DEF:3 HP-15 DEX+3 AGI+3\nEvasion+10|wear=Lv24  All jobs', 'armor: ' .. text(hairpin))
    local club = { Type = 4, Flags = 0xC800, Jobs = 2 ^ 3 + 2 ^ 7, Level = 63, Slots = 3, Skill = 11, Description = { 'DMG:11 Delay:264' } }
    check(text(club) == 'kind=Rare  Ex  Club|help=DMG:11 Delay:264|wear=Lv63  WHM/PLD', 'a weapon: ' .. text(club))
    check(text({ Type = 5, Flags = 0, Jobs = 0, Level = 0, Slots = 0x1800 }) == 'kind=Earrings', 'earrings once, no help text, nobody')
    check(text({ Type = 4, Flags = 0, Jobs = 2, Level = 1, Slots = 3, Skill = 0 }) == 'kind=Main/Sub|wear=Lv1  WAR', 'an unknown skill: its slots')
    check(text({ Type = 1, Flags = 0, Description = { 'Ore containing copper.\0junk' } }) == 'help=Ore containing copper.', 'a material: ' .. text({ Type = 1, Description = { 'Ore containing copper.\0junk' } }))
    check(text({ Type = 5, Slots = 16, Jobs = 2, Level = 5, Description = { 'Haste+4% \239\031+4 \239\038+2 \r\nHP 10\129\09620 ' } })
        == 'kind=Head|help=Haste+4% Fire+4 Dark+2 \nHP 10~20|wear=Lv5  WAR', 'elements and a % as they are')
    check(text({ Type = 1, Description = { ' . ' } }) == '' and text({ Type = 1, Description = {} }) == '' and text({}) == '' and text(nil) == '' and text(7) == '', 'nothing to say')
    if type(newproxy) == 'function' then
        local u = as_userdata(hairpin)
        check(type(u) == 'userdata' and text(u) == text(hairpin), 'the same from what the game hands out: ' .. text(u))
        check(type(text(as_userdata({ Type = 5 }, true))) == 'string', 'fields that cannot be read are left out')
    end
end

print(string.format('view: %d checks, %d failures', checks, failures))
os.exit(failures == 0 and 0 or 1)
