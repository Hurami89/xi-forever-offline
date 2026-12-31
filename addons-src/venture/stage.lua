-- Ventures camp playback on the companion app's 240 x 126 grid.
-- Match xifo-app/src/ventures/{motion,timeline,Stage}. The hub supplies real outcomes.
-- The animation clock (time) can pause independently of elapsed plan time (sec).
return function(gfx, ART, ASSETS)
    local S = {};

    local SCENE_W, SCENE_H = 240, 126;
    S.W, S.H = SCENE_W, SCENE_H;
    -- (2026-12-28) the optional jobs (19-22) have their names; there are pictures for the era's 18 jobs only, so a mate on
    -- one is drawn as the era job nearest to it (LOOKS_AS) and acts as that job does
    local JOBS = { 'WAR', 'MNK', 'WHM', 'BLM', 'RDM', 'THF', 'PLD', 'DRK', 'BST', 'BRD', 'RNG', 'SAM', 'NIN', 'DRG', 'SMN', 'BLU', 'COR', 'PUP',
        'DNC', 'SCH', 'GEO', 'RUN' };
    local LOOKS_AS = { DNC = 'THF', SCH = 'BLM', GEO = 'BLM', RUN = 'PLD' };
    local function drawnJob(id)
        local job = JOBS[id or 1] or 'WAR';
        return LOOKS_AS[job] or job;
    end
    S.JOBS = JOBS;
    S.LOOKS_AS = LOOKS_AS;
    local function set(list) local t = {}; for _, v in ipairs(list) do t[v] = true; end return t; end
    local CASTERS = set({ 'WHM', 'BLM', 'RDM', 'SMN', 'BRD', 'SCH', 'GEO' });
    local THRUST = set({ 'MNK', 'DRG', 'PUP', 'BST' });
    local SHOOT = set({ 'RNG', 'COR' });
    -- feet positions (grid x centre, y), front of the party first
    local SPOTS = { { 128, 104 }, { 105, 118 }, { 84, 94 }, { 62, 113 }, { 43, 92 }, { 21, 115 } };
    local EX, EY = 184, 108;
    -- the light of the Vana'diel hour outdoors; caves, towers and halls keep their own light
    local INDOOR = set({ 'korroloka', 'gusgen', 'oztroja', 'ssg', 'crawlers', 'garlaige', 'gustav', 'onzozo', 'kuftal', 'krt', 'boyahda',
        'ifrits', 'den', 'aydeewa' });
    local TINT = {
        dawn = { 'rgba(120,70,160,0.22)', 'rgba(255,150,90,0.18)' },
        dusk = { 'rgba(110,40,120,0.28)', 'rgba(255,110,60,0.22)' },
        night = { 'rgba(6,10,40,0.38)', 'rgba(10,20,64,0.26)' },
    };
    local MOB_SCALE, MOBT_SCALE = 1.35, 1.1;
    -- the old 10 poses (the party's sprites have exactly these frames)
    local FRAME = { idle0 = 0, idle1 = 1, walk0 = 2, walk1 = 3, atk0 = 4, atk1 = 5, cast = 6, hurt = 7, sit = 8, win = 9 };
    -- a squad mate's 22 frames (the app's MATE_POSE) and the 12 of its sheet (GEN_POSE)
    local MATE_POSE = { idle = { 0, 1, 2 }, walk = { 3, 4, 5 }, swing = { 6, 7, 8 }, thrust = { 9, 10, 11 }, shoot = { 12, 13, 14 },
        cast = { 15, 16 }, hurt = { 17 }, evade = { 18 }, sit = { 19 }, win = { 20, 21 } };
    local GEN_POSE = { idle = { 0, 1, 2 }, walk = { 3, 4, 5 }, attack = { 6, 7, 8 }, ability = { 9, 10 }, hurt = { 11 } };
    -- race number -> how tall that race stands next to a Hume (the app's RACE_LOOK)
    local RACE_SIZE = { 1.0, 1.0, 1.07, 1.07, 0.78, 0.78, 0.97, 1.15 };
    local GEN = ART.gen;
    local GEN_SCALE = 31 / GEN.TALL;          -- a Hume stands 31 grid pixels tall

    -- for each of the 22 mate frames: { the sheet's frame, squash, steps back }
    local GEN_OF = {};
    do
        local function put(from, to, squash, back)
            for k, f in ipairs(from) do GEN_OF[f] = { to[math.min(k, #to)], squash or 1, back or 0 }; end
        end
        put(MATE_POSE.idle, GEN_POSE.idle);
        put(MATE_POSE.walk, GEN_POSE.walk);
        put(MATE_POSE.swing, GEN_POSE.attack);
        put(MATE_POSE.thrust, GEN_POSE.attack);
        put(MATE_POSE.shoot, GEN_POSE.attack);
        put(MATE_POSE.cast, GEN_POSE.ability);                  -- a mage's attack is its spell
        put(MATE_POSE.win, GEN_POSE.ability);
        put(MATE_POSE.hurt, GEN_POSE.hurt);
        put(MATE_POSE.evade, { GEN_POSE.idle[1] }, 1, 5);       -- the sheets have no dodge: a step back
        put(MATE_POSE.sit, { GEN_POSE.idle[2] }, 0.82);         -- nor a seat: hunkered down
    end

    local function hasSheet(job) return ART.jobs[job] == true; end

    -----------------------------------------------------------------------
    -- Vana'diel time, worked out the way the server does: 25 Vana'diel minutes to an Earth minute
    -----------------------------------------------------------------------
    local function vanaMinutes(unix)
        return math.floor(((unix - 1009810800) / 60) * 25) + 886 * 518400;
    end
    local function vanaHour(unix)
        return math.floor((vanaMinutes(unix) % 1440) / 60);
    end
    local function timeOfDay(hour)
        if hour >= 4 and hour < 6 then return 'dawn'; end
        if hour >= 6 and hour < 17 then return 'day'; end
        if hour >= 17 and hour < 20 then return 'dusk'; end
        return 'night';
    end
    S.vanaHour, S.timeOfDay = vanaHour, timeOfDay;

    -----------------------------------------------------------------------
    -- the venture's timeline
    -----------------------------------------------------------------------
    local function clamp(x) return math.max(0, math.min(1, x)); end
    local function smooth(x) x = clamp(x); return x * x * (3 - 2 * x); end

    -- The plan is chronological. A move or rest breaks the current encounter.
    -- Only the next opponent and its approximate HP can be inferred between kills.
    function S.stateAt(events, sec, over)
        local camp, arrive, join = '', 0, nil;
        for _, e in ipairs(events) do
            if e.k == 'arrive' then camp, arrive = e.camp or '', e.t or 0;
            elseif e.k == 'party' then join = e.t; break;
            elseif e.k == 'kill' then break; end
        end
        local last, target;
        local kills, exp, latest, start, restUntil = 0, 0, 0, arrive, 0;
        for i, e in ipairs(events) do
            if e.t > sec then
                if e.k ~= 'party' then
                    if e.k == 'kill' and (not e.c or e.c == camp) then target = e; end
                    break;
                end
            elseif e.k == 'home' then break;
            elseif e.k ~= 'leave' then
                latest = i;
                if e.k == 'arrive' or e.k == 'move' then camp, start = e.camp or camp, e.t;
                elseif e.k == 'rest' then restUntil = e.t + (e.d or 0);
                elseif e.k == 'kill' then
                    last, start, kills, exp = e, e.t, kills + 1, exp + (e.x or 0);
                end
            end
        end
        local phase = over and 'home' or (sec < arrive and 'road' or (sec < restUntil and 'rest' or 'fight'));
        if phase ~= 'fight' then target = nil; end
        local hp = 1;
        if target then
            local duration = math.max(1, target.t - math.max(start, restUntil));
            hp = math.max(0.03, math.min(1, (target.t - sec) / duration));
        end
        return { phase = phase, camp = camp, fighting = target, last = last, hp = hp,
            roadT = arrive > 0 and clamp(sec / arrive) or 1, joined = sec >= (join or arrive),
            kills = kills, exp = exp, latest = latest };
    end

    -- who stands in the scene: the mates first, then the party's other adventurers (six at most)
    function S.membersOf(mates, party)
        local out = {};
        for _, m in ipairs(mates or {}) do
            out[#out + 1] = { kind = 'mate', race = m.race or 1, job = drawnJob(m.job), face = m.face or 0, weapon = m.weapon or 0 };
        end
        for i, p in ipairs(party or {}) do
            local h = 0;
            local name = tostring(p.name or '');
            for k = 1, #name do h = (h * 31 + name:byte(k)) % 4294967296; end
            -- (2026-11-27, Hurami) the adventurers a venture recruits: the same job sprites as the mates, in their own race
            if hasSheet(p.job) then
                local race = tonumber(p.race) or 0;
                if race < 1 or race > 8 then race = 1 + (h % 8); end
                out[#out + 1] = { kind = 'mate', race = race, job = p.job, face = h % 16, weapon = 0 };
            else
                out[#out + 1] = { kind = 'party', idx = (h + (i - 1)) % math.max(1, ART.party_count), job = p.job };
            end
        end
        while #out > 6 do out[#out] = nil; end
        return out;
    end

    -- The mate frame for one of the old 10 poses. A job with a sheet is played more slowly: its frames are whole
    -- drawings, not in-betweens, and flicker when rushed.
    local CYCLE = { 0, 1, 2, 1 };
    local function mateFrame(old, job, step, gen)
        local P = MATE_POSE;
        local attack = CASTERS[job] and P.cast or (THRUST[job] and P.thrust or (SHOOT[job] and P.shoot or P.swing));
        if old == FRAME.idle0 or old == FRAME.idle1 then return P.idle[CYCLE[math.floor(step / (gen and 3 or 1)) % 4 + 1] + 1]; end
        if old == FRAME.walk0 or old == FRAME.walk1 then return P.walk[CYCLE[math.floor(step / (gen and 2 or 1)) % 4 + 1] + 1]; end
        if old == FRAME.atk0 then return attack[1]; end
        if old == FRAME.atk1 then return attack[#attack]; end
        if old == FRAME.cast then return P.cast[math.floor(step / (gen and 3 or 1)) % 2 + 1]; end
        if old == FRAME.hurt then return P.hurt[1]; end
        if old == FRAME.sit then return P.sit[1]; end
        if old == FRAME.win then return P.win[math.floor(step / (gen and 3 or 1)) % 2 + 1]; end
        return P.idle[1];
    end
    S.mateFrame = mateFrame;

    -----------------------------------------------------------------------
    -- pictures
    -----------------------------------------------------------------------
    local function file(kind, name) return ASSETS .. kind .. '\\' .. name .. '.png'; end

    -- The picker uses the very same idle frame and landscape as the full preview.
    function S.portrait(x, y, size, m)
        if gfx.dry then return; end
        local race = math.max(1, math.min(8, math.floor(m.race or 1)));
        local job = drawnJob(m.job);
        local tex = gfx.tex(file('gm', job .. '_' .. race));
        if not tex then return; end
        local scale = size / 40 * GEN_SCALE * RACE_SIZE[race];
        local left = x + size * 0.45 - GEN.CX * scale;
        local top = y + size * 0.92 - GEN.FOOT * scale;
        gfx.clip(x + 1, y + 1, x + size - 1, y + size - 1);
        gfx.sprite(tex, GEN, 0, left, top, left + GEN.FW * scale, top + GEN.FH * scale);
        gfx.clip(nil);
        return true;
    end

    function S.landscape(x, y, w, h, scene)
        if gfx.dry or not ART.scenes[scene] then return; end
        local sc = ART.scene;
        local u = math.max(0, (sc.pw - sc.ph * w / h) / 2);
        gfx.image(gfx.tex(file('bg', scene)), x, y, x + w, y + h, u / sc.w, 0, (sc.pw - u) / sc.w, sc.ph / sc.h);
    end

    -- Kaza's pixelled monster for this camp monster by name, else the drawn look
    local function mobArt(mob, scene)
        local own = tostring(mob.name or ''):gsub('[^A-Za-z0-9]', '_');
        if scene == 'ssg' and own == 'Robber_Crab' and ART.named.Robber_Crab_SSG then own = 'Robber_Crab_SSG'; end
        -- Wingrats are a flock of bats. Their namesake sheet shows a rabbit.
        if scene == 'garlaige' and own == 'Wingrats' then own = 'Citadel_Bats'; end
        if ART.named[own] then
            return file('mt', own), ART.mobt, MOBT_SCALE;
        end
        local look = ART.mobs[mob.look or ''] and mob.look or 'slime';
        return file('m', look), ART.mob, MOB_SCALE;
    end

    -----------------------------------------------------------------------
    -- Animation cues. Preserve the plan's zero-based mate index through both sorts.
    -----------------------------------------------------------------------
    local RANK = { PLD = 0, NIN = 0, WAR = 0, RNG = 2, COR = 2, BLM = 3, SMN = 3, BRD = 3, RDM = 3, WHM = 3 };
    local FLYING = set({ 'bee', 'bird', 'fly', 'pugil', 'bat', 'bomb', 'puk', 'ghost', 'weapon', 'eye', 'manta' });
    local SPELL = { '#FF8E42', '#99EBFF', '#DBAAFF' };
    local COLORS = { heal = '#95FFCA', song = '#FFE57A', shot = '#FFBE5C', jump = '#8EEFFF' };
    local CHAINS = {
        Fragmentation = { '#BC9CFF', '#7AFFDB' }, Distortion = { '#A8FAFF', '#5477FF' },
        Fusion = { '#FF692E', '#FFF8B0' }, Gravitation = { '#AC6BE6', '#EDBB63' },
        Scission = { '#EE9137', '#FFE393' }, Liquefaction = { '#FF4B29', '#FFD77A' },
        Detonation = { '#3BEA9D', '#CDFFB7' }, Impaction = { '#B781FF', '#FFF1FF' },
        Reverberation = { '#486CFF', '#83EBFF' }, Induration = { '#65DCFF', '#DDFFFF' },
        Compression = { '#7437BC', '#E09DFF' }, Transfixion = { '#FFC864', '#FFFFF2' },
        Light = { '#FFCF58', '#FFFFED' }, Darkness = { '#6E45DC', '#F39BFF' },
    };

    -- item_weapon.skill, falling back to the job for guests and unequipped mates.
    local function actionFor(m, turn, solo)
        local j, w = m.job, m.weapon or 0;
        if j == 'WHM' and not solo and turn % 3 ~= 2 then return 'heal'; end
        if j == 'BRD' and not solo and turn % 2 == 0 then return 'song'; end
        if j == 'BLM' or j == 'SMN' or j == 'WHM' or j == 'BRD'
            or ((j == 'RDM' or j == 'BLU') and turn % 2 == 0) then return 'magic'; end
        if j == 'DRG' and turn % 3 == 0 then return 'jump'; end
        if w == 26 or (w == 0 and j == 'COR') then return 'shot'; end
        if w == 25 or w == 27 or (w == 0 and j == 'RNG') then return 'arrow'; end
        if w == 1 or j == 'NIN' or (w == 0 and (j == 'MNK' or j == 'PUP')) then return 'double'; end
        if w == 2 or w == 8 or (w == 0 and (j == 'THF' or j == 'DRG')) then return 'pierce'; end
        return 'slash';
    end

    local function position(slot, count, phase, road)
        local center, odd = slot - (count - 1) / 2, slot % 2 == 1;
        if phase == 'road' then return 87 + 59 * road - center * 26, odd and 113 or 98; end
        if phase == 'home' then return 116 - center * 33, odd and 115 or 99; end
        if phase == 'rest' then
            return 120 + (odd and 1 or -1) * (28 + math.floor(slot / 2) * 28), slot < 2 and 103 or (slot < 4 and 114 or 94);
        end
        return SPOTS[slot + 1][1], SPOTS[slot + 1][2];
    end

    -- One enemy turn after each group of at most three. Use signed time to
    -- contact so a windup crosses a cycle boundary without a jump.
    local function beat(seconds, slot, step, cycle)
        local offset = seconds - (slot + math.floor(slot / 3)) * step;
        local turn = math.floor(offset / cycle + 0.5);
        return offset - turn * cycle, turn;
    end
    local function counterAt(seconds, count, step, cycle)
        local a = beat(seconds - step, math.min(3, count) - 1, step, cycle);
        local b = beat(seconds - step, count - 1, step, cycle);
        return math.abs(a) < math.abs(b) and a or b;
    end

    local function pose(m, phase, time, counter)
        local dt, action = m.dt, m.action;
        local step = math.floor(time * 8) + m.index * 3;
        local walk = step % 4 < 2 and FRAME.walk0 or FRAME.walk1;
        local frame, pick = math.floor(step / 3) % 2 == 1 and FRAME.idle1 or FRAME.idle0, nil;
        if phase == 'road' then frame = walk;
        elseif phase == 'rest' then frame = FRAME.sit;
        elseif phase == 'home' then frame = (step + m.index) % 21 < 13 and FRAME.win or FRAME.idle0;
        elseif m.slot == 0 and counter >= 0 and counter < 0.39 then
            local dodge = m.job == 'NIN';
            m.x = m.x - math.sin(math.pi * counter / 0.39) * (dodge and 3 or 4);
            frame, pick = FRAME.hurt, dodge and MATE_POSE.evade[1] or MATE_POSE.hurt[1];
        elseif m.cast and dt >= -0.96 and dt < 0.21 then
            frame, pick = FRAME.cast, MATE_POSE.cast[dt < -0.43 and 1 or 2];
        elseif not m.cast and dt >= -0.55 and dt < 0.48 then
            local poses = m.shot and MATE_POSE.shoot or (action == 'slash' and MATE_POSE.swing or MATE_POSE.thrust);
            local release = m.shot and (action == 'shot' and -0.21 or -0.36) or -0.07;
            if not m.shot and (dt < -0.27 or dt > 0.32) and m.slot > 0 and action ~= 'jump' then
                frame = walk;
            else
                frame = dt < release and FRAME.atk0 or FRAME.atk1;
                pick = poses[dt < release and 1 or ((dt < 0.11 or (action == 'double' and dt < 0.26)) and 2 or 3)];
            end
        end
        m.frame, m.pose = frame, pick or mateFrame(frame, m.job, step, true);
    end

    local function byRole(a, b)
        local ra, rb = RANK[a.job] or 1, RANK[b.job] or 1;
        if ra == rb then return a.index < b.index; end
        return ra < rb;
    end
    local function byDepth(a, b)
        if a.depth == b.depth then return a.slot < b.slot; end
        return a.depth < b.depth;
    end
    local function choreograph(team, phase, road, time, fight)
        local n, hit = #team, false;
        for i, m in ipairs(team) do m.index = i - 1; end
        table.sort(team, byRole);
        local front = team[1];
        local step = n == 1 and 1.65 or (n < 4 and 1.25 or 1.04);
        local cycle = (n + math.ceil(n / 3)) * step;
        local counter = fight and n > 0 and counterAt(time, n, step, cycle) or math.huge;
        for i, m in ipairs(team) do
            m.slot = i - 1;
            local dt, turn = beat(time, m.slot, step, cycle);
            if not fight then dt = math.huge; end
            local a = actionFor(m, turn, n == 1);
            m.action, m.dt = a, dt;
            m.support, m.shot = a == 'heal' or a == 'song', a == 'arrow' or a == 'shot';
            m.cast = a == 'magic' or m.support;
            m.color = COLORS[a] or '#FFDF8C';
            if a == 'magic' then
                m.color = m.job == 'WHM' and '#FFF3B4' or (m.job == 'BLU' and '#83EAFF' or SPELL[math.abs(turn) % 3 + 1]);
            end
            m.x, m.y = position(m.slot, n, phase, road);
            m.depth, m.ground = m.y, m.y;
            if not m.cast and not m.shot and dt > -0.59 and dt < 0.66 then
                local reach = smooth((dt + 0.56) / 0.5) * (1 - smooth((dt - 0.14) / 0.52));
                local lift = math.sin(math.pi * clamp((dt + 0.59) / 0.62)) * (a == 'jump' and 36 or 2);
                m.x = m.x + (EX - (a == 'pierce' and 34 or 29) - m.x) * reach;
                m.ground = m.y + (EY - m.y) * reach;
                m.y, m.depth = m.ground - lift, 130;
            end
            pose(m, phase, time, counter);
            if not m.support and ((dt >= 0 and dt < 0.15) or (a == 'double' and dt >= 0.2 and dt < 0.33)) then hit = true; end
        end
        table.sort(team, byDepth);
        return front, hit, counter;
    end


    -----------------------------------------------------------------------
    -- Effects use the same batched draw list as the sprites. Coordinates are
    -- grid units, with a one-screen-pixel floor for glints on smaller cards.
    -----------------------------------------------------------------------
    local TAU = math.pi * 2;
    local function dot(d, x, y, w, h, color, alpha, round)
        if alpha and alpha <= 0 then return; end
        local px, py = d.x + x * d.p, d.y + y * d.p;
        local dx, dy = math.max(1, w * d.p) / 2, math.max(1, h * d.p) / 2;
        gfx.rect(px - dx, py - dy, px + dx, py + dy, gfx.col(color, alpha), round and dy or 0);
    end
    local function star(d, x, y, size, color, alpha)
        dot(d, x, y, size * 0.68, 1, color, alpha);
        dot(d, x, y, 1, size, color, alpha);
        dot(d, x, y, 1.7, 1.7, '#FFFFFF', alpha);
    end
    local function ring(d, x, y, rx, ry, color, alpha, spin, count)
        if alpha <= 0 then return; end
        local c = gfx.col(color, alpha);
        for k = 0, count - 1 do
            local angle = spin + k * TAU / count;
            local px = d.x + (x + rx * math.cos(angle)) * d.p;
            local py = d.y + (y + ry * math.sin(angle)) * d.p;
            local s = (k % 3 == 0 and 0.85 or 0.55) * d.p;
            gfx.rect(px - s, py - s, px + s, py + s, c);
        end
    end
    local function air(d, scene, inside, night, t)
        if scene == 'uleguerand' then
            for k = 1, 16 do
                local x = (k * 71 - t * 5 + 3 * math.sin(k + t)) % 240;
                dot(d, x, (k * 29 + t * (9 + k % 4)) % 126, 1.2, 1.5, '#FFFFFF', 0.65);
            end
        elseif night or inside then
            for k = 1, 7 do
                local f = t * 1.5 + k * 2.1;
                dot(d, (k * 71 + 7 * math.sin(f * 0.4)) % 240, 52 + k * 41 % 52 + 5 * math.cos(f),
                    1.4, 1.4, inside and '#97E6FF' or '#FFEC84', 0.52 + 0.4 * math.sin(f));
            end
        elseif scene == 'valkurm' or scene == 'buburimu' or scene == 'bibiki' then
            for k = 1, 5 do
                local a = math.sin(k * 2 + t * 2.4);
                if a > 0 then star(d, k * 43, 56 + k * 29 % 13, 3.5, '#FFF7C0', a * 0.8); end
            end
        end
    end
    local function fire(d, t)
        dot(d, 120, 112, 40, 10, '#FF992E', 0.21, true);
        dot(d, 120, 113, 23, 4, '#3A2323', nil, true);
        for k = -2, 2 do
            local h = 13 - 3 * math.abs(k) + 2.2 * math.sin(t * 10 + k * 3);
            dot(d, 120 + k * 3, 112 - h / 2, 4, h, '#FF6E26', nil, true);
            dot(d, 120 + k * 2.6, 112 - h * 0.3, 3, h * 0.6, '#FFE584', nil, true);
            local f = (t * 0.8 + k * 0.39) % 1;
            dot(d, 120 + k * 2 + 3 * math.sin(f * 8), 103 - 17 * f, 1, 2, '#FFCE66', 1 - f);
        end
    end
    local function charge(d, m)
        local progress = clamp((m.dt + 0.95) / 0.73);
        ring(d, m.x, m.y, 15, 4, m.color, 0.9, progress * 2, 18);
        for k = 0, 6 do
            local a = TAU * k / 7 + progress * 4;
            local r = 15 * (1 - progress);
            dot(d, m.x + 8 * progress + r * math.cos(a), m.y - 21 * progress + r * 0.32 * math.sin(a),
                1.6, 2.6, m.color, 0.9);
        end
        star(d, m.x + 8, m.y - 21, 3 + 9 * progress, m.color, progress);
    end
    local function strike(d, m, front, enemyY)
        local dt, color, a = m.dt, m.color, m.action;
        local x, y = EX - 10, enemyY - 21;
        if m.support then x, y = front.x, front.y - 19; end
        if dt < 0 then
            if m.cast or m.shot then
                local duration = a == 'shot' and 0.21 or (m.shot and 0.36 or 0.28);
                if dt < -duration then return; end
                local startX, startY = m.x + 8, m.y - 21;
                for k = 5, 0, -1 do
                    local f = math.max(0, 1 + dt / duration - k * 0.034);
                    local px = startX + (x - startX) * f;
                    local py = startY + (y - startY) * f - math.sin(f * math.pi) * (m.cast and 19 or (a == 'arrow' and 7 or 0));
                    if m.cast and k == 0 then star(d, px, py, 10, color, 1);
                    else dot(d, px, py, 4, m.shot and 1.4 or 3, k == 0 and '#FFFFFF' or color, 1 - k * 0.14); end
                end
            end
            return;
        end
        if a == 'double' and dt >= 0.2 then dt, x = dt - 0.2, x + 6; end
        local f = dt / (m.cast and 0.55 or 0.32);
        if f >= 1 then return; end
        if m.cast then
            ring(d, x, y, 5 + f * 17, 5 + f * 17, color, 1 - f, f * 2, 15);
            if m.support then
                for k = -1, 1 do star(d, x + k * 8, y - f * 22 + k * 4, 7, color, 1 - f); end
            end
        elseif not m.shot then
            -- Stepped blade trails keep the same pixel edges as the job sheets.
            for k = -5, 5 do
                local dx = k * (a == 'pierce' and 3 or (a == 'jump' and 0.7 or 1.8));
                local dy = a == 'pierce' and 0 or k * (a == 'jump' and 3.2 or -2.1);
                if a == 'double' and m.dt >= 0.2 then dy = -dy; end
                dot(d, x + dx + f * 5, y + dy, 3.2, 3, color, (1 - f) * (1 - math.abs(k) / 7));
            end
        end
        star(d, x, y, 19 - 13 * f, '#FFFFFF', 1 - f);
        for k = 0, 5 do
            local angle = k * TAU / 6 + 0.4;
            local r = (k % 2 == 0 and 17 or 12) * math.sqrt(f);
            dot(d, x + r * math.cos(angle), y + r * math.sin(angle), 2, 2, color, 1 - f);
        end
    end
    local function burst(d, name, age)
        local colors = CHAINS[name] or CHAINS.Light;
        local f, x, y = age / 1.5, EX, EY - 24;
        local alpha = 1 - smooth((f - 0.35) / 0.65);
        for i = 1, 2 do
            local r = (i == 1 and 33 or 24) * smooth(f * 2.1);
            ring(d, x, y, r, r * (i == 1 and 0.68 or 1.15), colors[i], alpha, i == 1 and f * 3 or -f * 4, 21);
        end
        for k = 0, 7 do
            local angle = k * TAU / 8 + f * 1.6;
            local r = (k % 2 == 0 and 40 or 27) * math.sqrt(f);
            star(d, x + r * math.cos(angle), y + r * math.sin(angle), 10 - f * 6, colors[k % 2 + 1], alpha);
        end
        local s = 29 * (1 - f);
        dot(d, x, y, s, s, colors[1], 0.35 * alpha, true);
        star(d, x, y, 1.6 * s, colors[2], alpha);
    end


    -----------------------------------------------------------------------
    -- Vana'diel clock, location and target. Reserve the level's width before
    -- fitting a long name, and suppress the HP estimate in the camp picker.
    -----------------------------------------------------------------------
    local DAYS = { 'Firesday', 'Earthsday', 'Watersday', 'Windsday', 'Iceday', 'Lightningday', 'Lightsday', 'Darksday' };
    local GEMS = { '#FF7A5A', '#E8C34A', '#6AAEFF', '#6FD87A', '#A8ECFF', '#C88AFF', '#FFFFFF', '#9A9AB8' };
    local GLASS = { '#233B84', '#0C1845', '#050D2C' };
    local HEALTH = { '#FFF0D4', '#FF9476', '#E34D48', '#9F2228' };
    local function panel(x, y, w, h)
        gfx.rect(x + 1, y + 2, x + w + 1, y + h + 2, gfx.col('rgba(4,8,26,0.64)'));
        gfx.vgrad(x, y, x + w, y + h, GLASS, 0.94, 9);
        gfx.frame(x, y, x + w, y + h, gfx.col('#C8D3EB'), 1);
        gfx.frame(x + 1, y + 1, x + w - 1, y + h - 1, gfx.col('#596798'), 1);
    end
    local function title(x, y, str, size, color)
        gfx.shadowed(x, y, gfx.col(color), gfx.col('#071022'), str, size, true);
    end
    -- A dark edge keeps floating labels legible over bright sand and snow.
    local function floating(x, y, str, size, color)
        local edge, r = gfx.col('#06102A'), math.max(1, math.floor(size / 13 + 0.5));
        gfx.text(x - r, y, edge, str, size, true);
        gfx.text(x + r, y, edge, str, size, true);
        gfx.text(x, y - r, edge, str, size, true);
        gfx.text(x, y + r, edge, str, size, true);
        gfx.text(x, y, gfx.col(color), str, size, true);
    end
    local function hud(d, o, st, mins, mob)
        local p, x, y = d.p, d.x + 5 * d.p, d.y + 5 * d.p;
        local font = math.max(7 * p, o.minFont or 0);
        local tiny = math.max(5.8 * p, o.minFont or 0);
        local pad, line = 3 * p + 1, tiny * 1.2;
        local day = math.floor(mins / 1440) % 8 + 1;
        local clock = string.format('%s  %02d:%02d', DAYS[day], math.floor((mins % 1440) / 60), mins % 60);
        local room = (mob and 104 or 195) * p - pad * 2;
        local label = gfx.fit(o.label or '', font, room, true);
        local gem = tiny * 0.72;
        clock = gfx.fit(clock, tiny, room - gem * 1.7, true);
        local w = math.max(gfx.width(clock, tiny, true) + gem * 1.7, gfx.width(label, font, true)) + 2 * pad;
        panel(x, y, w, 2 * pad + line + (label ~= '' and font * 1.2 or 0));
        gfx.rect(x + pad, y + pad + tiny * 0.18, x + pad + gem, y + pad + tiny * 0.18 + gem, gfx.col(GEMS[day]), gem / 2);
        title(x + pad + gem * 1.7, y + pad, clock, tiny, '#FFF1BA');
        if label ~= '' then title(x + pad, y + pad + line, label, font, '#FFFFFF'); end
        if not mob then return; end
        local level = st.fighting and st.fighting.lv;
        local lv = level and ('Lv.' .. level) or '';
        local reserve = level and (gfx.width(lv, font, true) + 5 * p) or 0;
        local name = gfx.fit(tostring(mob.name or 'Target'), font, 121 * p - pad * 2 - reserve, true);
        w = math.max(80 * p, gfx.width(name, font, true) + reserve + pad * 2);
        x = d.x + 235 * p - w;
        local bar = math.max(5, 3.2 * p);
        local row = font * 1.3;
        panel(x, y, w, 2 * pad + row + (o.preview and line or bar));
        title(x + pad, y + pad, name, font, '#FFFFFF');
        if level then title(x + w - pad - reserve + 5 * p, y + pad, lv, font, '#FFECAD'); end
        local y0 = y + pad + row;
        if o.preview then
            title(x + pad, y0, 'Camp preview', tiny, '#C2E3FF');
        else
            gfx.rect(x + pad - 1, y0 - 1, x + w - pad + 1, y0 + bar + 1, gfx.col('#030618'));
            gfx.vgrad(x + pad, y0, x + pad + (w - 2 * pad) * st.hp, y0 + bar, HEALTH, nil, 4);
        end
    end
    local function notice(o, st, camp, recent, age)
        if recent then
            local up = recent.up;
            if recent.sc and age < 2 then return 'Skillchain: ' .. recent.sc, '#C3F5FF'; end
            if up and #up > 1 then return #up .. ' squad mates leveled up!'; end
            if up and up[1] then
                local mate = o.mates and o.mates[up[1][1] + 1];
                return (mate and mate.name or 'Level up') .. '  Lv.' .. up[1][2];
            end
            if recent.close and age < 2 then return 'Close call!'; end
            if recent.link and age < 2 then return 'Link defeated!'; end
        end
        local e = o.events and o.events[st.latest];
        if e and not o.preview and st.phase ~= 'home' and (o.sec or 0) - e.t < 3 then
            if e.k == 'party' then return 'Joined a party'; end
            if e.k == 'arrive' or e.k == 'move' then return camp and camp.title; end
        end
    end
    local function toast(d, o, text, color)
        if not text or text == '' then return; end
        local size = math.max(7.2 * d.p, o.minFont or 0);
        local line = gfx.fit(text, size, 184 * d.p, true);
        local w, h = gfx.width(line, size, true) + 10 * d.p, size * 1.35 + 4 * d.p;
        local x, y = d.x + 120 * d.p - w / 2, d.y + math.max(31 * d.p, 10 * d.p + size * 2.55);
        panel(x, y, w, h);
        title(x + 5 * d.p, y + 2 * d.p, line, size, color or '#FFE8A4');
    end


    local function opponent(e, camps, camp)
        if not e then return; end
        if e.c then camp = camps[e.c]; end
        return camp and camp.mobs and camp.mobs[(e.m or 0) + 1];
    end

    function S.draw(X, Y, P, o)
        local W, H = SCENE_W * P, SCENE_H * P;
        if gfx.dry or P <= 0 then return W, H; end
        local camps, sec = o.camps or {}, o.sec or 0;
        local st = o.state or S.stateAt(o.events or {}, sec, o.over);
        local phase = o.still or st.phase;
        local camp = camps[st.camp] or o.anyCamp;
        local sceneName = (camp and ART.scenes[camp.scene or '']) and camp.scene or 'ronfaure';
        local mins = vanaMinutes(o.unix or os.time());
        local inside = INDOOR[sceneName];
        local tod = inside and 'day' or timeOfDay(math.floor((mins % 1440) / 60));
        local time = o.still and 0 or math.floor((o.time or (o.tick or 0) * 0.12) * 15) / 15;
        local age = st.last and sec - st.last.t or math.huge;
        if o.still and age == 0 then age = 0.47; end
        local recent = phase ~= 'road' and phase ~= 'home' and age >= 0 and age < 4.8 and st.last;
        local ending = recent and age < 1.85;
        local fallen = ending and opponent(recent, camps, camp);
        local mob = phase == 'fight' and not ending and opponent(st.fighting, camps, camp);
        local teamPhase = phase == 'fight' and not mob and not ending and 'rest' or phase;
        local team = S.membersOf(o.mates, st.joined and o.party or nil);
        local front, hit, counter = choreograph(team, teamPhase, st.roadT, time, mob);
        local d = { x = X, y = Y, p = P };
        local ox, oy = X, Y;
        gfx.clip(X, Y, X + W, Y + H);
        gfx.rect(X, Y, X + W, Y + H, gfx.col('#101828'));
        local SC = ART.scene;

        local function full(kind)
            local tex = gfx.tex(file(kind, sceneName));
            gfx.image(tex, ox, oy, ox + W, oy + H, 0, 0, SC.pw / SC.w, SC.ph / SC.h);
        end

        -- one frame of a sheet whose frames are `grid` pixels square, feet at x, y
        local function sheet(path, L, frame, x, y, scale, alpha, flip)
            if alpha ~= nil and alpha <= 0 then return; end
            local w, h = L.grid * scale * P, L.grid * scale * P;
            local left = math.floor((x - (L.grid * scale) / 2) * P + 0.5);
            local top = math.floor((y - L.grid * scale) * P + 0.5);
            gfx.sprite(gfx.tex(path), L, frame, ox + left, oy + top, ox + left + w, oy + top + h,
                (alpha ~= nil and alpha < 1) and gfx.col('#FFFFFF', alpha) or nil, flip);
        end

        -- a squad mate from its job's sheet: the file of its race look, sized by its race
        local function mate(m, frame, x, y, flip)
            local race = math.max(1, math.min(8, math.floor(m.race or 1)));
            local job = hasSheet(m.job) and m.job or 'WAR';
            local g = GEN_OF[frame] or GEN_OF[0];
            local sx = GEN_SCALE * RACE_SIZE[race] * P;          -- screen pixels for one of the frame's pixels
            local sy = sx * g[2];
            local left = math.floor((x - g[3]) * P - (flip and (GEN.FW - GEN.CX) or GEN.CX) * sx + 0.5);
            local top = math.floor(y * P - GEN.FOOT * sy + 0.5);
            gfx.sprite(gfx.tex(file('gm', job .. '_' .. race)), GEN, g[1], ox + left, oy + top, ox + left + GEN.FW * sx, oy + top + GEN.FH * sy, nil, flip);
        end

        full('bg');
        if TINT[tod] then gfx.vgrad(X, Y, X + W, Y + H, TINT[tod], nil, 20); end
        air(d, sceneName, inside, tod == 'night', time);

        local enemyY = EY;
        if fallen then
            local path, layout, scale = mobArt(fallen, sceneName);
            local fade = 1 - smooth(age / 1.05);
            sheet(path, layout, age < 0.25 and 3 or 0, EX + 4 * smooth(age), EY + 7 * smooth(age), scale, fade);
            if recent.link then sheet(path, layout, 3, 218, 99, scale, fade * 0.75); end
        elseif mob then
            local path, layout, scale = mobArt(mob, sceneName);
            local rush = smooth((counter + 0.4) / 0.38) * (1 - smooth((counter - 0.06) / 0.42));
            local fly = FLYING[mob.look] and 6 + 2 * math.sin(time * 3.1) or 0;
            local x = EX - 26 * rush + (hit and 2 or 0);
            enemyY = EY - fly - 3 * math.sin(rush * math.pi);
            dot(d, x, EY, 34, 6, 'rgba(18,12,34,0.31)', nil, true);
            ring(d, x, EY, 21, 4, '#FFE3AE', 0.74, time * 0.4, 24);
            local frame = hit and 3 or (rush > 0.52 and 2 or math.floor(time * 2.6) % 2);
            sheet(path, layout, frame, x, enemyY, scale, smooth((age - 1.85) / 0.38));
            if not o.still then
                local tx, ty = X + x * P, Y + (enemyY - 52 + math.sin(time * 4)) * P;
                if gfx.triangle(tx - 5 * P, ty, tx + 5 * P, ty, tx, ty + 6 * P, gfx.col('#61330D')) then
                    gfx.triangle(tx - 4 * P, ty, tx + 4 * P, ty, tx, ty + 4.8 * P, gfx.col('#FFF095'));
                else
                    for i = 0, 3 do dot(d, x, enemyY - 52 + i, 8 - 2 * i, 1, '#FFF095'); end
                end
            end
        end

        for _, m in ipairs(team) do
            local flip = teamPhase == 'rest' and m.slot % 2 == 1;
            local small = m.race == 5 or m.race == 6;
            dot(d, m.x, m.ground, small and 14 or 19, 3.9, 'rgba(17,12,30,0.29)', nil, true);
            if m.cast and m.dt >= -0.95 and m.dt <= -0.22 then charge(d, m); end
            if phase == 'road' then
                local dust = (time * 2 + m.slot * 0.3) % 1;
                dot(d, m.x - 7 - dust * 8, m.y - 1 - dust * 3, 3, 2, '#EFD49A', 0.65 * (1 - dust));
            end
            if m.kind == 'mate' then mate(m, m.pose, m.x, m.y, flip);
            else sheet(file('p', 'k' .. (m.idx + 1)), ART.party, m.frame, m.x, m.y, 1, nil, flip); end
        end
        full('fg');
        if teamPhase == 'rest' then fire(d, time); end
        if phase == 'home' then
            for k = 1, 9 do
                local f = (time * 0.55 + k * 0.71) % 1;
                star(d, 14 + k * 71 % 208, 72 - 33 * f, 7, '#FFDF87', math.sin(math.pi * f));
            end
        end

        local lead;
        for _, m in ipairs(team) do
            if m.dt > -0.53 and m.dt < 0.4 then lead = m; end
            if m.dt >= -0.36 and m.dt <= 0.55 then strike(d, m, front, enemyY); end
            if recent and recent.up then
                for _, gain in ipairs(recent.up) do
                    if gain[1] == m.index then
                        for k = 0, 4 do
                            local f = (age * 0.73 + k * 0.36) % 1;
                            star(d, m.x + k * 5 - 10, m.y - 46 * f, 8, '#FFEE78', math.sin(f * math.pi));
                        end
                    end
                end
            end
        end
        if front and counter >= 0 and counter < 0.39 then
            local f = counter / 0.39;
            ring(d, front.x + 11, front.y - 19, 4 + f * 6, 10 + f * 9, '#A5E7FF', 1 - f, f, 16);
            star(d, front.x + 15, front.y - 19, 13, '#FFFFFF', 1 - f);
        end
        if recent and recent.sc and age < 1.5 then burst(d, recent.sc, age); end
        if recent and recent.close and front and age < 1 then
            ring(d, front.x, front.y - 32 * age, 14, 4, '#A2FFD0', 1 - age, age * 2, 16);
        end

        if not o.still then
            if lead then
                local n = lead.index + 1;
                local source = o.mates and o.mates[n] or (o.party and o.party[n - #(o.mates or {})]);
                if source and source.name then
                    local font = math.max(5.8 * P, o.minFont or 0);
                    local name = gfx.fit(source.name, font, 63 * P, true);
                    local width = gfx.width(name, font, true);
                    local x = math.min(W - width - 2 * P, math.max(2 * P, lead.x * P - width / 2));
                    local y = (lead.y - 32 * (RACE_SIZE[lead.race] or 1) - 2) * P - font;
                    floating(X + x, Y + math.max(30 * P, y), name, font, '#B9F5FF');
                end
            end
            if recent and recent.x and age < 2.8 then
                local str, font = '+' .. recent.x .. ' EXP', math.max(8 * P, o.minFont or 0);
                floating(X + W - 6 * P - gfx.width(str, font, true), Y + (64 - age * 3) * P, str, font, '#FFF2A7');
            end
            hud(d, o, st, mins, mob);
            toast(d, o, notice(o, st, camp, recent, age));
        end
        gfx.frame(X, Y, X + W, Y + H, gfx.col('#A8B4CF'), 1);
        gfx.clip(nil);
        return W, H;
    end

    return S;
end
