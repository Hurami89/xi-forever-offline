--[[
squadplan_rows.lua (servermenu 1.83b; 1.82e): Plan > Defaults, and the one rows editor that Defaults and a tactic's orders share.
Drawn only with the server's plans1 word (squadplan.lua draws the Plan tab only then); without it nothing here draws or
sends. Contract: PROTOCOL-plans1.md 4.3 (aldw, aldf, alto), 5.3, 5.4, D11, and its block "Feedback round 1, server".

(1.83b, feedback round 1, F5) One rule for which row wins, the one Gambits has: rows are read from the top, and for each
member the first row that fits it decides; the rows for everyone (the base rows) come last. The editor says so above the
list. The player's own rows are numbered from 1 with up and down arrows and Remove; a new row goes to the top. The base rows
follow under "For everyone (read last)": who and kind as fixed text, only the value to choose (no dropdown when there is one
value). Every kind and value has a tooltip that says what it does (R.kindTip, R.valueTip: ORDER-TERMS.md, the server's own
behaviour). (F12) the who choices of a row are only those its order takes (aldw's who: all, member, none). (F6) a row added,
moved or removed shows in the frame of the click and goes back with the reason if the server refuses.

A row is Who / What / value, with the party chat line beside it. The orders, their kinds and their values come from the
server's catalogue (aldw, plan.data.orders): this file keeps no list of orders of its own, only the words that explain them.
One row per who and kind (the server refuses a second): a choice another row already sets for the same who is greyed with the
reason.

For the other files: plan.rows (set at init) = { editor, callOf, chatLine, whoList, entry, taken, valuesOf, kindTip,
valueTip, valueLabel, jobDefault, MEMBER_LABELS, MEMBER_TIPS }.
]]

local R = { ROW_W = { n = 18, who = 110, what = 140, value = 184 }, TACTIC_ROWS = 8 };

local plan, K = nil, nil;

local function lower(v) return tostring(v or ''):lower(); end

-- ================================================================ what each order and value does (ORDER-TERMS.md)
-- (said only what the server does; the words a player reads in a tooltip)
R.KIND_TIPS = {
    follow = 'Follow me: They leave their mark or stack and come to you. Stand back, Side, Front and Spread stay.',
    here = 'Position here: Puts a mark where you stand; they go to it and hold it. It does not stop their damage (that is Hold). With Join fights on, they leave for a fight within 60 yalms of it and come back.',
    tomarks = 'Back to marks: Each party goes back to its own mark in this area.',
    tomark = 'Go to mark: They go to that mark and hold it. With Join fights on, they leave for a fight within 60 yalms of it and come back. In the Defaults: in every area that has a mark of this name.',
    join = 'Join fights: when members start fighting your target.',
    defend = 'Defend the party: whether they fight what attacks the party while you are not fighting.',
    getup = 'After a Raise: when a raised member accepts the Raise or Reraise. A waiting member comes along when you are in another area. A member\'s own After a Raise (click its name) wins over this row of the Defaults.',
    rest = 'Rest between fights: members sit down to rest when no fight is on.',
    restfight = 'Rest in fights: members low on MP stop fighting and sit for a while.',
    hold = 'Hold: Stops some of their damage, never hate moves (Provoke, Flash ...). Rows add up. An attack order lifts it for that monster, then it is back.',
    position = 'Position: where a member stands in a fight. This wins over its own Position in Members, which comes back when this ends.',
    range = 'Range: how far from the monster a member stands. This wins over its own Range in Members, which comes back when this ends.',
    autoattack = 'Attack: whether a member makes normal attacks, never where it stands. This wins over its own Attack in Members, which comes back when this ends.',
    hold2hr = 'Hold two-hours: rules that use the job\'s two-hour ability do not fire (unless the rule carries "free two-hour").',
    standback = 'Stand back: in fights they stay at least that far from the monster. The main tank is left out; healers step in to cure. A member the monster attacks stands still and casts where it is. Wins over its own Position.',
    side = 'Side of the enemy: in fights they stand at the monster\'s side, 90 degrees from whoever it attacks, alternating left and right. Wins over their own Position.',
    front = 'Front of the enemy: in fights they stand on the side of whoever the monster attacks (where the tank stands), fanned out. Wins over their own Position.',
    spread = 'Spread out: in fights they stand 6 yalms apart on an arc behind the monster, at their usual distance. Wins over their own Position.',
    stack = 'Stack up: On the main tank. Members who stay back follow it at 1.5 yalms, in and out of fights. Wins over their own Position.',
    bring = 'Bring the enemy to: once the monster is on it, the main tank (or the members named) walks it to the mark.',
    support = 'Support a party: healers look at that party first with cures and buffs that reach the alliance (Cure, Haste, Protect, Shell, -na, Raise).',
    mb = 'Burst element: their magic bursts use only that element; if the skillchain does not allow it, they do not burst. Only for rules with the action Magic burst: a rule that names a spell is not changed.',
    -- (1.95, 2026-12-30, blitz) only from a server whose order list has it
    holdhate = 'Hold at hate: a member stops its damage (melee, magic, normal attacks) while its hate is that % of the tank\'s or more, and starts again 20 lower. Tanks are never held; cures, support and hate moves go on. With no tank, or before the tank has hate, nobody is held.',
    dodgespells = 'Run from area spells: when a monster they fight starts a wide area spell (King Behemoth\'s Meteor), they run clear of it, the main tank too, and come back after the cast. A member breaks its own spell to run. Auto: as far as the spell asks (Meteor 31 yalms: past 28.5 the cast fails for everyone). A number: that far from the monster; at 25 or less Meteor is not interrupted and may still hit. Run yourself: you are told when it starts.',
    attack = 'Attack my target: They fight it, also beyond the camp. Lifts their holds for it, not Hold two-hours. Ends when it dies, at Stop, Follow, Position here, or when you engage another.',
    stop = 'Stop: They stop and take no monster by themselves, until you order an attack or put your weapon away and engage again.',
    twohour = 'Two-hour now: the next member of the 2hr role whose two-hour is ready uses it; with nobody in the role, the first who can.',
    getupnow = 'Get up: members waiting after a Raise get up now.',
    tankswap = 'Swap tank: the next tank of the turn order becomes the main tank, or the member named takes over.',
    kill = 'Set primary target: Everyone fights it first once it is in the fight, damage spells too. It is never put to sleep. It starts no fight and lifts no hold: with a hold on the melee the mages cast on it and the melee stay. Attack my target, for everyone, sets it too.',
    keepasleep = 'Keep my target asleep: the sleepers\' sleep rules take only your target, until you cancel it, reset, or it dies.',
};
-- (1.83r; server: alliance_marks.lua MELEE_REACH 8, CAST_REACH 21; bots.lua allyFight, ORDER_LEASH 60) what they do at a mark
R.MARK_TIP = 'members who fight up close attack what comes within 8 yalms of it, members who stay back cast on what the group fights within 21 yalms. With Join fights on, they also leave for a fight of yours or of your party within 60 yalms of the mark, and come back after it.';
R.VALUE_TIPS = {
    follow = { normal = 'They follow you at 3 yalms.', close = 'They follow you at 2.1 yalms.', far = 'They follow you at 5.4 yalms.' },
    join = { engage = 'They attack your target as soon as you are engaged with it, after their own Wait.',
             first = 'They wait until the monster has hate on you (your first hit, spell or ability on it), then attack it. Also at a camp and at a mark.',
             order = 'They leave the monster you fight to you. With Defend the party on, they still fight what attacks a member.' },
    defend = { on = 'When you are not fighting, they attack a monster that is fighting the party within 25 yalms of you.',
               off = 'They do not fight a monster only because it attacks the party, also at a camp or a mark. When you have fallen they still fight.' },
    getup = { now = 'A raised member accepts the Raise or Reraise at once.',
              safe = 'It stays down until no monster fighting your party or alliance is within 30 yalms of where it lies.',
              call = 'It stays down until you say "get up" (the Get up order).' },
    rest = { on = 'Out of a fight, after you stand still 8 s, members low on HP or MP sit down. They get up when you move or a fight starts.',
             off = 'They sit only when you /heal, and get up when you do.' },
    hold = { all = 'Stops all damage: normal attacks, weapon skills, damage spells, ranged attacks. Keeps hate, cures, buffs, songs, enfeebles, Sleep and Stun.',
             melee = 'They stay engaged but stop normal attacks, melee weapon skills, Jump, Chi Blast and Steps; their pets stop too.',
             magic = 'Stops only ranged damage: damage spells, ranged attacks, Blood Pacts, Quick Draw. Cures, buffs, songs, enfeebles, Sleep and Stun go on.',
             off = 'Ends the melee and magic holds (not the two-hour hold).' },
    hold2hr = { on = 'Rules that use the two-hour ability do not fire.', off = 'Two-hours are allowed again.' },
    side = { on = 'They stand at the monster\'s side in fights.', off = 'Ends it: back to each member\'s own Position.' },
    front = { on = 'They stand on the tank\'s side of the monster in fights.', off = 'Ends it: back to each member\'s own Position.' },
    spread = { on = 'They spread out on an arc behind the monster in fights.', off = 'Ends it.' },
    stack = { on = 'On the main tank.', off = 'Ends it.' },
    support = { off = 'Healers look after their own party only.' },
    mb = { off = 'The element limit ends: they burst with any element.' },
    standback = { off = 'Ends it: they stand at their usual distance.' },
};

-- the member settings (Plan > Members) and the same calls in a tactic: position, range, autoattack
R.MEMBER_LABELS = {
    range = { melee = 'Melee', close = '6 yalms', near = '10 yalms', mid = '15 yalms', long = '18 yalms', far = '20 yalms' },
    attack = { on = 'On', off = 'Off' },
    pos = { normal = 'Normal', behind = 'Behind enemy', ta = 'For my Trick Attack', withyou = 'With you', tank = 'Behind tank', front = 'Front',
            side = 'Side' },
};
R.MEMBER_TIPS = {
    range = { auto = 'The job\'s own distance.', melee = 'At the monster.', close = '6 yalms from the monster.',
              near = '10 yalms from the monster.', mid = '15 yalms from the monster.', long = '18 yalms from the monster.', far = '20 yalms from the monster.' },
    attack = { auto = 'Normal attacks by job: Black Mage and Ranger do not, every other job does, when the monster is in reach: at a Range longer than Melee it stays too far away to swing.', on = 'Makes normal attacks, when the monster is in reach: at a Range longer than Melee it stays too far away to swing.',
               off = 'No normal attacks: it still joins fights and acts by its rules.' },
    pos = { normal = 'Melee members take a flank spot by party slot; members who stay back stand at their range on their own line to the monster.',
            behind = 'Melee members stand behind the monster, unless it attacks them. Not read for members who stay back.',
            ta = 'For your own Trick Attack: a melee member stands right behind the monster, in line with you, so your Trick Attack puts the hate on it.',
            withyou = 'Next to you (2.5 yalms) during fights, not by the monster. Not while it holds a mark.',
            tank = 'Behind whoever the monster attacks at the moment, tank or not. Not used when the monster attacks this member.',
            front = 'As the Front of the enemy order.', side = 'As the Side of the enemy order.' },
};
-- (1.83r; bots.lua) the two jobs a chosen place means something more for
R.RANGE_WHM = 'It stays at this distance. Members more than about 20 yalms from it are out of its Cure range.';
R.POS_THF = 'While it prepares no Sneak or Trick Attack.';
-- what a job adds to the tooltip of a chosen Range or Position
function R.jobNote(field, v, job)
    job = tostring(job or ''):upper();
    if job == 'WHM' and field == 'range' and not R.round3() and (v == 'long' or v == 'far') then return ' ' .. R.RANGE_WHM; end
    if job == 'THF' and field == 'pos' and v ~= 'normal' and v ~= 'any' then return ' ' .. R.POS_THF; end
    return '';
end
-- (1.84, round 3) a server with one row for Join fights and Defend the party, the Engage distance, Weakness and Wait for Raise: its
-- catalogue has the entry engagedist. What these orders do there, in place of the texts above (an older server keeps those)
function R.round3() return plan ~= nil and plan.data.orders.byId.engagedist ~= nil; end
R.KIND_TIPS3 = {
    here = 'Position here: Puts a mark where you stand and sends them there.',
    tomark = 'Go to mark: They go to that mark and fight from there, as far as the Engage distance. In the Defaults: in every area that has a mark of this name.',
    join = 'Join fights: When they fight by themselves.',
    engagedist = 'Engage distance: The furthest they go to fight, from their mark, the camp, else from you; when you have fallen, from where they stand. A monster that attacks a member within it counts too, up to 60 yalms away. A monster they fight is fought until it is dead. An attack order goes further, up to 60 yalms.',
    weakness = 'Weakness: After a Raise, until the weakness is over. Rest: it stays out of the fight and sits, at the recovery mark if there is one. Its cures and Raises go on. When you walk on it gets up, comes along, and rests again where you stop. Act normally: it fights on.',
    raisewait = 'Wait for Raise: With no Raise after this many minutes it goes to its Home Point, also when you have left the area. 0 = Don\'t wait: it goes to its Home Point at once. A Raise already on its way still holds it. In a battlefield or an instance you are in it stays down.',
    support = 'Support a party: Cures and buffs go to that party first, also for rules on the lowest HP.',
    holdhate = 'Hold at hate: A member stops its damage (melee, magic, normal attacks) while its hate is that % of the tank\'s or more, and starts again 20 lower. Tanks are never held; cures, support and hate moves go on. With no tank, or before the tank has hate, nobody is held.',
    dodgespells = 'Run from area spells: when a monster they fight starts a wide area spell (King Behemoth\'s Meteor), they run clear of it, the main tank too, and come back after the cast. A member breaks its own spell to run. Auto: as far as the spell asks (Meteor 31 yalms: past 28.5 the cast fails for everyone). A number: that far from the monster; at 25 or less Meteor is not interrupted and may still hit. Run yourself: you are told when it starts.',
    attack = 'Attack my target: Everyone fights it until it is dead, also beyond the Engage distance and when you turn to another one. Ends at Stop, Follow, Position here or a new attack. Lifts their holds for this monster, not Hold two-hours.',
};
R.VALUE_TIPS3 = {
    join = { defend = 'They join when you engage, and fight what attacks the party, also while you fight nothing.',
             me = 'They fight only while you do. What attacks them is ignored. When you have fallen they fight what is on the party.',
             order = 'They never start by themselves, also when you have fallen. Only an attack order sends them. Cures and Raises go on.' },
    weakness = { rest = 'Until the weakness is over it stays out of the fight and sits, at the recovery mark if there is one. Its cures and Raises go on. When you walk on it gets up, comes along, and rests again where you stop.',
                 act = 'It fights on.' },
    hold = { all = 'All damage, also the two-hour abilities that deal it. Cures, hate and enfeebles go on; Dia, Bio and Poison count as damage.' },
};
R.RANGE_NOTE3 = 'It stands at this distance. For a spell that does not reach it steps in, casts and goes back.';
R.MARK_TIP3 = 'they fight from there, as far as the Engage distance.';
function R.markTip() return R.round3() and R.MARK_TIP3 or R.MARK_TIP; end
function R.rangeNote()
    if plan.round4() then return R.RANGE_NOTE3 .. ' Counted from the edge of a large monster.'; end
    return R.round3() and R.RANGE_NOTE3 or R.RANGE_NOTE;
end
-- (1.86, round 4) where they stand in a fight: rows for the tank, for those up close and for the others, and the spacing
function R.round4() return plan ~= nil and plan.round4(); end
R.KIND_TIPS4 = {
    follow = 'Follow me: They leave their mark or their place at the tank and come to you. Stand back stays.',
    here = 'Position here: Puts a mark where you stand and sends them there. A mark wins over a Position, not over Stand back.',
    tomark = 'Go to mark: They go to that mark and fight from there, as far as the Engage distance. A mark wins over a Position, not over Stand back. In the Defaults: in every area that has a mark of this name.',
    tankpos = 'Tank position: Where the active tank holds the monster: in front of it where the fight is, or on a mark it takes it to. In a tank swap the new tank walks there first, then takes the hate. While you hold the monster yourself, you are the tank and this moves nobody.',
    meleepos = 'Melee position: For every member whose Range (Members tab) is Melee, whether they hit or not, tanks included. When there is no more room they stand in a second row, then further round, in front last.',
    rangedpos = 'Ranged position: For every member whose Range (Members tab) is anything other than Melee. They stand at that Range in this direction. A mark of their own or a camp goes first.',
    spacing = 'Ranged spacing: Yalms between those who stand back, also at a mark. 0: close together, in one place.',
    position = 'Position: In which direction of the monster a member stands, at its Range. It wins over the rows Melee position and Ranged position until it ends.',
    range = 'Range: How far from the monster a member stands, counted from the edge of a large monster. This wins over its own Range in Members, which comes back when this ends.',
    autoattack = 'Attack: What a member attacks with: it hits, it shoots, or neither. Weapon skills, abilities and spells go on. This wins over its own Attack in Members, which comes back when this ends.',
    stack = 'Gather on the tank: Everybody, the melee too; on you while you tank. Those who still reach the monster from there go on hitting.',
    stackme = 'Stack on me: Everybody stands on the very spot you stand on, also in fights, and follows when you move. Those who do not reach the monster from there stay anyway. In a fight the tank is left out unless you pick it by name. Those you gave a place of their own stay there.',
    stackhere = 'Stack here: Puts a mark where you stand; they all stand on that very spot, also in fights, and stay when you walk on. Give it again somewhere else and the mark moves. Those who do not reach the monster from there stay anyway. In a fight the tank is left out unless you pick it by name. Ends at Follow me, or at another order for where those members stand.',
    standback = 'Stand back: in fights they stay at least that far from the monster. The main tank is left out; healers step in to cure. An order or an active tactic row moves them off their mark; they return when it ends.',
    tankswap = 'Swap tank: The new tank goes to the old one first, then takes the monster.',
};
R.DIRECTION_TIPS = { any = 'The direction does not matter.', behind = 'Behind the monster.', side = 'At either side of the monster.', front = 'In front of the monster, where the tank stands.' };
-- (1.87) the places beside somebody say what they are
R.PLACE_TIPS = { ta = R.MEMBER_TIPS.pos.ta, withyou = R.MEMBER_TIPS.pos.withyou, tank = R.MEMBER_TIPS.pos.tank };
for k, v in pairs(R.DIRECTION_TIPS) do R.PLACE_TIPS[k] = v; end
R.VALUE_TIPS4 = {
    tankpos = { front = 'It holds the monster from the front, where the fight is.' },
    meleepos = R.PLACE_TIPS, rangedpos = R.PLACE_TIPS,
    hold = { all = 'All damage, shots too, also the two-hour abilities that deal it. Cures, hate and enfeebles go on; Dia, Bio and Poison count as damage.',
             melee = 'They stay engaged but stop normal attacks, melee weapon skills, Jump, Chi Blast and Steps; their pets stop too. Shots go on: they belong to Hold, magic.',
             magic = 'Stops what is done from a distance: damage spells, Blood Pacts, Quick Draw. Also stops shots and the weapon skills of a bow or a gun. Cures, buffs, songs, enfeebles, Sleep and Stun go on.' },
};
R.MEMBER_LABELS4 = {
    attack = { melee = 'Melee', ranged = 'Ranged', off = 'Off' },
    pos = { any = 'Any', normal = 'Any', behind = 'Behind', side = 'Side', front = 'Front', ta = 'Trick Attack partner', withyou = 'With me', tank = 'Behind whoever it attacks' },
};
R.MEMBER_TIPS4 = {
    attack = { auto = 'By job: Ranger and Corsair shoot; White Mage, Black Mage, Bard, Summoner, Scholar and Geomancer do neither; the others hit. By job never stops a Ranged attack rule.',
               melee = 'It hits, no shots.', ranged = 'It shoots, no hits, also without a rule for it in Gambits.',
               off = 'Neither hits nor shots. Weapon skills, abilities and spells go on.' },
    pos = R.PLACE_TIPS,
};
function R.memberLabel(field, v)
    local now = R.round4() and R.MEMBER_LABELS4[field];
    return (now and now[v]) or R.MEMBER_LABELS[field][v];
end
function R.memberTip(field, v)
    local now = R.round4() and R.MEMBER_TIPS4[field];
    return (now and now[v]) or R.MEMBER_TIPS[field][v];
end
function R.kindTipOf(id) return (R.round4() and R.KIND_TIPS4[id]) or (R.round3() and R.KIND_TIPS3[id]) or R.KIND_TIPS[id]; end
-- an order's sentence without its name in front: the bar's buttons, which have it on them
function R.kindText(id) return (tostring(R.kindTipOf(id) or ''):gsub('^[^:]*: ', '', 1)); end
R.RANGE_NOTE = 'A member that stays back holds its distance and moves when it drifts more than 4 yalms; cramped, it steps in by 3 yalms (never under 6). When the monster attacks it, it stands still and casts where it is.';
-- (ORDER-TERMS.md "Job defaults for Range and Attack") what auto is for a main job
-- rangeAs: the word that does exactly what auto does for that job (checked in the server: bots_party.lua P.stayBack / standOff,
-- bots.lua casterTurn); rangeOwn: no word does, so auto stays a choice of its own with this label. WHM and BLM stand at 15
-- yalms as the word "15 yalms" does, but cramped they step in to 8 (the word: 9), and a WHM also steps in to keep whoever it
-- cures in reach; RDM 9, BRD 14 and RNG 12 yalms are no word's distance. SMN (15, down to 9) and COR (10, down to 6) are words
R.JOB_DEFAULTS = {
    WHM = { range = '15 yalms', attack = 'on', rangeOwn = 'By job (15)', floor = 8 },
    BLM = { range = '15 yalms', attack = 'off', rangeOwn = 'By job (15)', floor = 8 },
    RDM = { range = '9 yalms', attack = 'on', rangeOwn = '9 yalms', floor = 6 },
    BRD = { range = '14 yalms', attack = 'on', rangeOwn = '14 yalms', floor = 8 },
    RNG = { range = '12 yalms', attack = 'off', rangeOwn = '12 yalms', floor = 7 },
    SMN = { range = '15 yalms', attack = 'on', rangeAs = 'mid' },
    COR = { range = '10 yalms', attack = 'on', rangeAs = 'near' },
    -- (2026-12-28) the optional jobs' casters: 14 yalms on the server (bots_party.lua NO_MELEE, bots.lua xi.bots.CASTER)
    SCH = { range = '14 yalms', attack = 'off', rangeOwn = '14 yalms', floor = 8 },
    GEO = { range = '14 yalms', attack = 'off', rangeOwn = '14 yalms', floor = 8 },
};
local function jobRow(job)
    job = tostring(job or ''):upper();
    if not job:match('^%u%u%u$') then return nil; end
    return R.JOB_DEFAULTS[job] or { range = 'Melee', attack = 'on', rangeAs = 'melee' }, job;
end
-- -> the word that is the same as auto for this job, or nil and the label auto has as a choice of its own (1.83p)
function R.autoWord(field, job)
    local d = jobRow(job);
    if d == nil then return nil, 'By job'; end
    if field == 'attack' then return d.attack, nil; end
    return d.rangeAs, d.rangeOwn;
end
-- what auto does for this job where no word does the same
function R.autoTip(field, job)
    local d, j = jobRow(job);
    if d == nil or field ~= 'range' then return R.memberTip(field, 'auto'); end
    return string.format('%s\'s own distance: %s from the monster. Cramped, it steps in to %d.%s', j, d.range, d.floor or 6,
        j == 'WHM' and ' It also steps in to keep whoever it cures in reach.' or '');
end
-- -> auto in a row of the Defaults or a tactic, which can cover several jobs: "By job", and for one job "By job (15 yalms)"
R.ATTACK4 = { RNG = 'ranged', COR = 'ranged', WHM = 'off', BLM = 'off', BRD = 'off', SMN = 'off', SCH = 'off', GEO = 'off' };   -- (round 4; every other job: melee)
function R.jobDefault(field, job)
    local d, j = jobRow(job);
    if d == nil then return 'By job'; end
    if field == 'attack' and R.round4() then return string.format('By job (%s)', R.memberLabel('attack', R.ATTACK4[j] or 'melee')); end
    return string.format('By job (%s)', field == 'range' and d.range or R.MEMBER_LABELS.attack[d.attack]);
end

local FIELD_OF = { position = 'pos', range = 'range', autoattack = 'attack' };

function R.kindTip(e)
    if e == nil then return 'An order this menu does not know.'; end
    return R.kindTipOf(e.id) or string.format('%s.', e.label or e.id);
end

-- the tooltip of value v of entry e (job: a member's main job, for "auto" of Range and Attack)
function R.valueTip(e, v, job)
    if e == nil then return ''; end
    v = tostring(v or '');
    local new, now = R.round3() and R.VALUE_TIPS3[e.id] or nil, R.round4() and R.VALUE_TIPS4[e.id] or nil;
    if e.id == 'tankpos' and R.round4() and v ~= 'front' then return string.format('It takes the monster to the mark %s and holds it there.', v); end
    local t = (now and now[v]) or (new and new[v]) or (R.VALUE_TIPS[e.id] and R.VALUE_TIPS[e.id][v]);
    if t then return t; end
    local field = FIELD_OF[e.id];
    if field then
        local tip = R.memberTip(field, v) or '';
        if v == 'auto' then tip = (job and (R.jobDefault(field, job) .. ': ') or '') .. R.memberTip(field, 'auto'); end
        if field == 'range' and v ~= 'melee' and not (v == 'auto' and R.round3()) then tip = tip .. ' ' .. R.rangeNote(); end
        return tip .. R.jobNote(field, v, job);
    end
    if e.id == 'rest' then return R.REST_TIP; end
    if e.id == 'restfight' and R.isPct(e) then return R.RESTFIGHT_TIP; end
    if e.id == 'restfight' then
        if v == 'off' then return 'They do not sit out a fight to rest (the default).'; end
        local n = tonumber(v) or 0;
        return string.format('Below %d%% MP it stops attacking and sits; it gets up when hit, when you move more than 10 yalms, at %d%% MP, when the fight ends, or for a "Wake to act" rule.',
            n, math.min(100, n + 20));
    end
    if e.id == 'standback' then return string.format('They keep at least %s yalms from the monster in fights.', v); end
    -- (1.95, 2026-12-31, the owner) Run from area spells: how far
    if e.id == 'dodgespells' and v == 'auto' then return 'As far as the spell asks: its radius and a little more (about 20 yalms for a 15 yalm spell). Meteor: 31 yalms, past the 28.5 at which the cast is interrupted for everyone.'; end
    if e.id == 'dodgespells' and v == 'off' then return 'Ends it: they stand where they are when a monster casts.'; end
    if e.id == 'dodgespells' and tonumber(v) then
        return string.format('They run %s yalms from the monster.%s', v, tonumber(v) <= 28 and ' That close Meteor is not interrupted, and it may still hit them: it reaches 25 yalms round the one it is cast on.' or '');
    end
    if e.id == 'support' then return string.format('Healers look at party %s first, then their own (pt2 and pt3 need a formed alliance).', v:sub(3)); end
    if e.id == 'mb' then return string.format('Their magic bursts use only %s; if the skillchain does not allow it, they do not burst.', v); end
    if e.id == 'tomark' then return string.format('They go to the mark %s and hold it: ' .. R.markTip(), v); end
    if e.id == 'bring' then return string.format('The main tank walks the monster to the mark %s; it gives up after 180 s.', v); end
    if v == 'on' then return R.kindTip(e); end
    if v == 'off' then return 'Ends it.'; end
    return R.kindTip(e);
end

-- a value as the player reads it (the catalogue writes a value with a blank with _)
R.VALUE_LABELS = {
    join = { engage = 'when I engage', first = 'after my first hit', order = 'only on my order' },
    getup = { safe = 'get up when safe', now = 'get up at once', call = 'wait for my order' },
    follow = { normal = 'normal distance' },
    hold = { all = 'all damage' },
};
-- (1.84, round 3: the owner's words, short on purpose)
R.VALUE_LABELS3 = {
    join = { defend = 'With me, or if attacked', me = 'With me only', order = 'On my order' },
    weakness = { rest = 'Rest', act = 'Act normally' },
};
function R.valueLabel(e, v, job)
    local id = e and e.id;
    v = tostring(v or '');
    if R.round4() and (id == 'meleepos' or id == 'rangedpos') then return R.MEMBER_LABELS4.pos[v] or v; end
    if id == 'tankpos' and v == 'front' then return 'In front'; end
    if id == 'spacing' and tonumber(v) then return v == '0' and 'close together' or string.format('%s yalms', v); end
    local new = id and R.round3() and R.VALUE_LABELS3[id] and R.VALUE_LABELS3[id][v];
    if new then return new; end
    if id == 'engagedist' and tonumber(v) then return string.format('%s yalms', v); end
    if id == 'raisewait' and tonumber(v) then return (tonumber(v) == 0 and 'Don\'t wait') or string.format('%s %s', v, v == '1' and 'minute' or 'minutes'); end
    local own = id and R.VALUE_LABELS[id] and R.VALUE_LABELS[id][v];
    if own then return own; end
    local field = id and FIELD_OF[id];
    if field then
        if v == 'auto' then return R.jobDefault(field, job); end
        return R.memberLabel(field, v) or v;
    end
    if id == 'restfight' and v ~= 'off' then return string.format('below %s%% MP', v); end
    if id == 'rest' and tonumber(v) then return string.format('below %s%%', v); end   -- (HP or MP)
    if id == 'standback' and v ~= 'off' then return string.format('%s yalms', v); end
    if id == 'dodgespells' and v == 'auto' then return 'Auto'; end
    if id == 'dodgespells' and tonumber(v) then return string.format('%s yalms', v); end
    return (v:gsub('_', ' '));
end

-- ---------------------------------------------------------------- the catalogue
function R.entry(id) return id and plan.data.orders.byId[id] or nil; end

-- the marks of this area, for a value list that says <marks>
local function marksHere()
    local out, seen = {}, {};
    for _, m in ipairs(plan.data.markd or {}) do if m.name and not seen[m.name] then seen[m.name] = true; out[#out + 1] = m.name; end end
    for _, name in ipairs(plan.data.marks or {}) do if not seen[name] then seen[name] = true; out[#out + 1] = name; end end
    return out;
end

-- (an entry without values that stands until changed is on or off: "side" / "side off"; a place is neither)
-- (1.86) a place beside somebody is for a person, a role or a party: the row Melee or Ranged position for everyone does not take it
R.PERSON_ONLY = { ta = true, withyou = true, tank = true };
function R.personOnly(e, v) return e ~= nil and (e.id == 'meleepos' or e.id == 'rangedpos') and R.PERSON_ONLY[v] == true; end
-- who: for whom (nil: not said, every value)
function R.valuesOf(e, who)
    local out = {};
    if who ~= nil and (who == '' or lower(who) == 'all') then
        for _, v in ipairs(R.valuesOf(e)) do if not R.personOnly(e, v) then out[#out + 1] = v; end end
        return out;
    end
    -- (the server says it, aldw's off field: 1 takes " off", 0 does not; an older server: the guess, a place takes no off)
    if e ~= nil and #(e.values or {}) == 0 then
        if e.off == true then return { 'on', 'off' }; end
        if e.off == nil and not e.once and e.kind ~= 'place' then return { 'on', 'off' }; end
        return out;
    end
    for _, v in ipairs(e and e.values or {}) do
        if v == '<marks>' then
            for _, m in ipairs(marksHere()) do out[#out + 1] = m; end
        else
            out[#out + 1] = v;
        end
    end
    return out;
end

-- the value an order gets when it is picked: its first, and for a number with a usual value that one (1.84)
function R.firstValue(e)
    local box = e and R.BOXES[e.id];
    return box and tostring(box.usual) or R.valuesOf(e)[1];
end

-- the call of an entry with a value, without the who: 'follow {v}' + far -> 'follow far'. A call with no {v} takes 'on' as
-- itself and 'off' after it ('side' / 'side off')
function R.callOf(e, value)
    if e == nil then return nil; end
    local call = e.call or '';
    local v = value and tostring(value):gsub('_', ' ') or nil;
    if call:find('{v}', 1, true) then
        return (call:gsub('{v}', function() return v or ''; end):gsub('%s+$', ''));
    end
    if v == 'off' then return call .. ' off'; end
    return call;
end

-- the who as a word in front of a call ('all' is nobody's word: everyone)
local function whoWord(who)
    local w = lower(who);
    if w == '' or w == 'all' or w == 'everyone' then return nil; end
    return w;
end

-- the party chat line of a row: '/p pt2 hold melee'
function R.chatLine(who, call)
    local w = whoWord(who);
    return string.format('/p %s%s', w and (w:gsub('_', ' ') .. ' ') or '', call or '');
end

-- ---------------------------------------------------------------- who
-- (1.83r; server: alliance.lua roleFrom, derived, A.AUTO; squad_party_role.h ByJob) the groups, one line each
R.WHO_TIP = 'Who it is for: everyone, a party, a role, a job or one member. A greyed choice is set for them by another row.\n\n'
    .. 'Where you named nobody in Plan > Roles:\n'
    .. 'Melee: by job everyone but Paladins, Rune Fencers, Rangers, Corsairs and the mages.\n'
    .. 'Tanks: Paladins, Rune Fencers and whoever you ticked as Tank. A list of tanks you made is used instead.\n'
    .. 'Mages: White, Black and Red Mages, Bards, Summoners, Blue Mages, Scholars and Geomancers.\n'
    .. 'Healers: White Mages, and whoever you ticked as Healer.\n'
    .. 'Sleepers: everyone whose Gambits rules have a sleep spell.';
-- (1.84, round 3) there every role word means the tick of Plan > Roles
R.WHO_TIP3 = 'Who it is for: everyone, a party, a role, a job or one member. A greyed choice is set for them by another row.\n\n'
    .. 'Tanks, Healers, Melee, Mages, Ranged: the ticks of Plan > Roles, nothing else.\n'
    .. 'Sleepers: everyone whose Gambits rules have a sleep spell, unless you named them in Plan > Roles.';
R.ROLES = { 'tanks', 'healers', 'melee', 'mages', 'ranged', 'sleepers', 'stunners' };
R.NEXT_TANK = 'Next tank (turn order)';

-- the members a row may name, as the server takes them (alliance_calls.lua C.rosterNames): the line-up of the plan, and the
-- squad roster at home too: the squadmates and recruits the members answer lists as addable (alav kinds mate and recruit; not
-- a bot player that is neither) and the squad panel's roster. { { name, job } }
local function members()
    local out, seen = {}, {};
    local function add(name, job)
        if name and name ~= '' and not seen[lower(name)] then seen[lower(name)] = true; out[#out + 1] = { name = name, job = job }; end
    end
    for _, m in ipairs(plan.data.members.list or {}) do if m.kind ~= 'y' then add(m.name, m.job); end end
    -- (the members out: in the line-up, alm)
    for _, m in ipairs(plan.data.live.members or {}) do add(m.name, m.job); end
    for _, a in ipairs(plan.data.avail or {}) do if a.kind == 'mate' or a.kind == 'recruit' then add(a.name, a.job); end end
    for _, m in ipairs((K and K.S and K.S.mates) or {}) do add(m.name, m.job); end
    return out;
end

-- the main job of a member named who, or nil
function R.jobOf(who)
    local w = lower(who);
    for _, m in ipairs(members()) do if lower(m.name) == w then return m.job; end end
    return nil;
end

function R.whoLabel(who)
    local w = lower(who):gsub('_', ' ');   -- (a who of several words comes with _: koten_and_mira)
    if w == '' or w == 'all' then return 'Everyone'; end
    if w:match('^pt%d$') then return w:upper(); end
    local party, place = w:match('^slot([123])([1-6])$');   -- (1.87) a place of a shared plan nobody has yet
    if party then return string.format('Party %s, place %s', party, place); end
    for _, role in ipairs(R.ROLES) do if role == w then return w:sub(1, 1):upper() .. w:sub(2); end end
    for _, m in ipairs(members()) do if lower(m.name) == w then return m.name; end end
    if #w == 3 then return w:upper(); end
    -- (1.86) several at once ("koten mira": the rows a plan of before brings for members with the same Position)
    if w:find(' ', 1, true) then
        local out = {};
        for x in w:gmatch('%S+') do if x ~= 'and' then out[#out + 1] = (R.whoLabel(x):gsub('^%l', string.upper)); end end
        return table.concat(out, ', ');
    end
    return w;
end

-- Everyone, the parties (pt2 and pt3 only with a second party), the roles, the jobs and the members. { key, label }. forms
-- (aldw's who): 'member' = the next tank or a member, 'none' = everyone only
function R.whoList(forms)
    local list = members();
    if forms == 'none' then return { { 'all', 'Everyone' } }; end
    if forms == 'member' then
        local out = { { 'all', R.NEXT_TANK } };
        for _, m in ipairs(list) do out[#out + 1] = { lower(m.name), m.name }; end
        return out;
    end
    local out = { { 'all', 'Everyone' } };
    local state = plan.data.plan and plan.data.plan.state or 'o';
    for n = 1, (state == 'o') and 1 or 3 do out[#out + 1] = { 'pt' .. n, 'PT' .. n }; end
    for _, role in ipairs(R.ROLES) do out[#out + 1] = { role, R.whoLabel(role) }; end
    local jobs, seenJob = {}, {};
    for _, m in ipairs(list) do
        if m.job and not seenJob[m.job] then seenJob[m.job] = true; jobs[#jobs + 1] = m.job; end
    end
    table.sort(jobs);
    for _, job in ipairs(jobs) do out[#out + 1] = { lower(job), job }; end
    for _, m in ipairs(list) do out[#out + 1] = { lower(m.name), m.name }; end
    return out;
end

-- the who a row of entry e can keep: a who the order does not take becomes everyone (the next tank)
local function fitWho(e, who)
    local forms = e and e.who or 'all';
    if forms == 'none' then return 'all'; end
    if forms == 'member' then
        for _, w in ipairs(R.whoList('member')) do if w[1] == lower(who) then return w[1]; end end
        return 'all';
    end
    return who;
end

-- ---------------------------------------------------------------- the rows as shown (a value being sent shows at once)
-- spec.what / spec.who(row) name the edit (plan.edit); a row = { n, base, who, kind, id, value, call, once }. The server's call
-- is the whole line, who included ("pt2 to ledge"): r.call is the order without the who (from the catalogue), r.line the whole
-- line for an order the catalogue does not know
local function shown(spec, row, cid)
    local key = spec.whoOf(cid);
    local r = { n = row.n, base = row.base, line = row.call, once = row.once, cid = cid };
    r.who = lower(plan.value(spec.what, key, 'who', row.who or 'all'));
    -- (the real server sends a happens-once row with kind / id / value '-': it is the catalogue's once entry with that call)
    local rowId = row.id;
    if rowId == nil then
        local call = tostring(row.call or '');
        for _, o in ipairs(plan.data.orders.list) do
            if o.once and (call == o.call or call:sub(-#o.call - 1) == ' ' .. o.call) then rowId = o.id; end
        end
    end
    r.id = plan.value(spec.what, key, 'id', rowId);
    r.value = plan.value(spec.what, key, 'value', row.value);
    local e = R.entry(r.id);
    r.call = R.callOf(e, r.value);
    if r.id ~= rowId then
        r.kind = e and e.kind or nil;
    else
        r.kind = row.kind or (e and e.kind) or nil;
    end
    if e and e.once then r.once = true; r.kind = nil; end
    -- (alto's standing field: 0 happens once, made in its place)
    if row.standing == false then r.once = true; end
    -- (aldf's last field, 1.83r) a row that does nothing, until it is given another order
    r.dead = row.dead == true and r.id == rowId;
    return r;
end

-- the row that sets kind for who already (not row i), or nil (one row per who and kind)
function R.taken(rows, i, who, kind)
    if kind == nil or kind == '-' then return nil; end
    for j, r in ipairs(rows) do
        if j ~= i and r.kind == kind and lower(r.who) == lower(who) then return r; end
    end
    return nil;
end

local function takenWhy(r, who, label)
    return string.format('Row %d sets %s for %s already: change that row.', r.n, label or 'that', R.whoLabel(who));
end

-- the entries the What list offers: no happens-once ones in the Defaults; none that may not be a Defaults row there
local function whatEntries(spec)
    local out = {};
    for _, e in ipairs(plan.data.orders.list or {}) do
        local fits = true;
        if e.once and not spec.once then fits = false; end
        if spec.defaults and e.row == false then fits = false; end   -- (aldw's row field: not a Defaults row)
        if fits then out[#out + 1] = e; end
    end
    return out;
end

-- the line of an edit: spec.prefix .. 'set 7 pt2 to_ledge' (a call goes as one word with _ for its blanks: P 5.3)
local function rowCall(who, call)
    local w = whoWord(who);
    return string.format('%s%s', w and (w .. ' ') or '', K.ally.oneWord(call));
end

local listOf, serverNumber, hold, stale;   -- (below)

-- (1.83c, review) a value edit is keyed by the row's own identity (cid) for as long as it lives, read and written under it; its
-- line names the row by the number the server has for it at the moment the line LEAVES the queue (the moves, adds and
-- removes that left before it counted); a row that is gone by then drops the line
local function setRow(spec, r, who, id, value)
    local e = R.entry(id);
    local call = R.callOf(e, value);
    if call == nil or call == '' then return; end
    who = fitWho(e, who);
    local cid = r.cid;
    local words = rowCall(who, call);
    local mark = stale(spec);
    local ok, why = plan.edit(spec.what, spec.whoOf(cid), string.format('%s:%s', spec.key, cid),
        string.format('%sset %d %s', spec.prefix, r.n, words), { who = who, id = id, value = value }, {
        make = function()
            if mark() then return false; end
            local n = serverNumber(spec, cid);
            if n == nil then return false; end
            return string.format('%sset %d %s', spec.prefix, n, words);
        end });
    if not ok then spec.problem = why; return; end
    hold(spec, string.format('%s:%s', spec.key, cid), spec.what, spec.whoOf(cid));
end

-- the first who and order no row has yet (base kinds and happens-once orders left out): what "+ Add an order" adds
local function free(spec, rows)
    for _, e in ipairs(whatEntries(spec)) do
        if not e.once and not e.base then
            for _, w in ipairs(R.whoList(e.who)) do
                if not R.taken(rows, 0, w[1], e.kind) then return w[1], e; end
            end
        end
    end
    return nil;
end

-- ---------------------------------------------------------------- a change of rows, shown at once (F6; 1.83c, review)
-- Every row has an identity of its own on the menu's side (cid) for as long as it lives. Per list:
--   answered  the cids in the server's order as of the last answered change (the server's own rows map onto them by place)
--   ops       the changes of rows (add, up, down, remove, reset) not answered yet, in click order, each naming its row by cid;
--             state 'sent' once its line has left the queue
-- The rows shown: answered with every op applied (shown in the frame of the click). The number a line names: answered with the
-- ops that have LEFT applied, read when the line leaves. An op answered (alok) is applied to answered; a refused (alno) or
-- dropped one is not, and its reason shows under the list.
local lists = {};
function listOf(spec)
    local L = lists[spec.key];
    if L == nil then L = { answered = nil, ops = {}, next = 0, data = {} }; lists[spec.key] = L; end
    return L;
end

local function newCid(L) L.next = L.next + 1; return 'r' .. L.next; end

local function indexOf(list, cid) for i, c in ipairs(list) do if c == cid then return i; end end return nil; end

-- apply one op to a list of cids (in place)
local function applyOp(list, op)
    if op.op == 'add' then table.insert(list, 1, op.cid); return; end
    if op.op == 'reset' then for j = #list, 1, -1 do list[j] = nil; end return; end
    local i = indexOf(list, op.cid);
    if i == nil then return; end
    if op.op == 'up' and i > 1 then list[i], list[i - 1] = list[i - 1], list[i];
    elseif op.op == 'down' and list[i + 1] then list[i], list[i + 1] = list[i + 1], list[i];
    elseif op.op == 'remove' then table.remove(list, i); end
end

local function copy(list) local out = {}; for i, c in ipairs(list or {}) do out[i] = c; end return out; end

-- the own rows as the server has them after the ops that have left (nil: not known yet)
local function sentOrder(spec)
    local L = listOf(spec);
    local list = copy(L.answered);
    for _, op in ipairs(L.ops) do if op.state == 'sent' then applyOp(list, op); end end
    return list;
end

-- the server's number of row cid now (own rows 1..k, base rows after them), or nil when it is gone
function serverNumber(spec, cid)
    local own = sentOrder(spec);
    local i = indexOf(own, cid);
    if i then return i; end
    local j = tostring(cid):match('^b(%d+)$');
    if j then return #own + tonumber(j); end
    return nil;
end

-- once a draw: the answered and refused ops, and the server's rows mapped onto the cids
local function sync(spec, ownRows)
    local L = listOf(spec);
    -- (review: the answered ones are applied in click order: moves do not commute)
    local keep = {};
    for _, op in ipairs(L.ops) do
        if plan.sending(spec.what, op.who) then
            keep[#keep + 1] = op;
        else
            local no = plan.refusal(spec.what, op.who);
            if no then L.note = { text = tostring(no.why), at = K.now() };
            elseif not op.dropped and L.answered then applyOp(L.answered, op); end
        end
    end
    L.ops = keep;
    -- the server's rows: by place onto answered; a list the menu cannot account for (changed in chat, or the first one) gets
    -- new identities, once no op is on its way
    local inFlight = #L.ops > 0;
    if L.answered == nil or (#L.answered ~= #ownRows and not inFlight) then
        L.answered = {};
        for _ = 1, #ownRows do L.answered[#L.answered + 1] = newCid(L); end
    end
    for i, cid in ipairs(L.answered) do if ownRows[i] then L.data[cid] = ownRows[i]; end end
end

function R.busy(spec) return #listOf(spec).ops > 0; end

-- (1.83d, review) the lines of one list leave one at a time, each after the answer to the one before: a line's row number (made
-- as it leaves) then never rests on a change that can still be refused, and a line about a row whose add was refused is dropped
-- (its row is gone). A line is queued held (at = never) and released in click order by R.pump, once a frame on every tab.
function hold(spec, key, what, who)
    local L = listOf(spec);
    L.spec = spec;
    for _, x in ipairs(L.lines or {}) do if x.key == key then return; end end   -- (a newer value of the same row: the same line)
    for _, item in ipairs(K.S.queue) do if item.key == key then item.at = math.huge; item.held = spec.key; end end
    L.lines = L.lines or {};
    L.lines[#L.lines + 1] = { key = key, what = what, who = who };
end

-- (final review) a held line goes only to what it was made for: stale(spec) at the click -> a function that says, as the line
-- leaves, whether it must be dropped: the plan in use changed since (its name), the list was dropped (R.drop), or the tactic is
-- gone. A dropped line sends nothing and what it showed goes back, with a note under the list
function stale(spec)
    local L = listOf(spec);
    local planName = plan.data.plan and plan.data.plan.name or nil;
    local gen = L.gen or 0;
    return function()
        local now = plan.data.plan and plan.data.plan.name or nil;
        local gone = (L.gen or 0) ~= gen or (planName ~= nil and now ~= nil and now ~= planName) or (spec.alive ~= nil and not spec.alive());
        if gone then L.note = { text = 'Not sent: the plan in use or this list changed before it could go.', at = K.now() }; end
        return gone;
    end;
end

-- (final review) the held lines of a list (nil: of every list) still to go
function R.waiting(key)
    for k, L in pairs(lists) do
        if (key == nil or k == key) and L.lines and #L.lines > 0 then return true; end
    end
    return false;
end

-- (final review) a click that changes what held lines are about waits behind them, in click order: fn() runs once no line of
-- that list (key; nil: of any list) is held. Plan load, new, save as, rename, delete; a tactic switched
R.afterQueue = {};
function R.after(key, fn)
    R.flushPct();
    if not R.waiting(key) and #R.afterQueue == 0 then fn(); return; end
    R.afterQueue[#R.afterQueue + 1] = { key = key, fn = fn };
end

-- (final review) a list whose lines must not go (its tactic is deleted): every held line is let go and dropped as it leaves,
-- nothing of them is sent
function R.drop(key)
    local L = lists[key];
    if L == nil then return; end
    L.gen = (L.gen or 0) + 1;
    for _, line in ipairs(L.lines or {}) do
        for _, it in ipairs(K.S.queue) do if it.key == line.key then it.at, it.held = K.now(), nil; line.released = true; end end
    end
end

local function release(L)
    local lines = L.lines or {};
    while lines[1] do
        local head = lines[1];
        local item = nil;
        for _, it in ipairs(K.S.queue) do if it.key == head.key then item = it; end end
        if item ~= nil and not head.released then
            item.at, item.held, head.released = K.now(), nil, true;
            return;
        elseif item ~= nil or plan.sending(head.what, head.who) then
            return;   -- (released and not yet gone, or gone and not yet answered)
        end
        table.remove(lines, 1);   -- (answered, refused or dropped: the next one may go)
    end
end

function R.pump()
    for _, L in pairs(lists) do
        if L.spec then
            local rows = L.spec.source and L.spec.source() or L.spec.rows or {};
            local own = {};
            for _, row in ipairs(rows) do if not row.base then own[#own + 1] = row; end end
            sync(L.spec, own);
            release(L);
        end
    end
    -- (the clicks that waited behind held lines, in click order)
    while R.afterQueue[1] and not R.waiting(R.afterQueue[1].key) do
        local w = table.remove(R.afterQueue, 1);
        pcall(w.fn);
    end
end

local seq = 0;
-- an op on row cid (nil for add / reset); row: the new row's fields (add)
local function oneOff(spec, op, cid, row)
    local L = listOf(spec);
    seq = seq + 1;
    local entry = { op = op, cid = cid, who = string.format('%s#%d', spec.whoOp(op), seq) };
    if op == 'add' then entry.cid = newCid(L); L.data[entry.cid] = row; end
    local line = (op == 'add' and string.format('%sadd %s', spec.prefix, row.words)) or (op == 'reset' and string.format('%sreset', spec.prefix))
        or string.format('%s%s 1', spec.prefix, op);
    local mark = stale(spec);
    local ok, why = plan.edit(spec.what, entry.who, string.format('%s:%s:%d', spec.key, op, seq), line, { list = seq }, {
        make = function()
            if mark() then entry.dropped = true; return false; end
            local made = nil;
            if op ~= 'add' and op ~= 'reset' then
                local own = sentOrder(spec);
                local i = indexOf(own, entry.cid);
                -- (gone, or a move that cannot be made any more: not sent)
                if i == nil or (op == 'up' and i == 1) or (op == 'down' and i == #own) then entry.dropped = true; return false; end
                made = string.format('%s%s %d', spec.prefix, op, i);
            end
            entry.state = 'sent';
            return made;
        end });
    if not ok then spec.problem = why; return; end
    L.ops[#L.ops + 1] = entry;
    hold(spec, string.format('%s:%s:%d', spec.key, op, seq), spec.what, entry.who);
end
R.oneOff = oneOff;

-- ---------------------------------------------------------------- the editor
R.RULE = 'Read from the top: for each member the first row that fits it decides. The rows for everyone come last. Hold rows add up.';
R.DEAD_ROW = 'Bringing the enemy is done once, for one fight: give it as an order or put it in a tactic.';
R.ONCE_TIP = 'Happens once when the tactic is switched; not undone when it ends.';
R.GREYED = 'A greyed choice is already set for those members by another row.';
R.BASE_TITLE = 'For everyone (read last)';
R.KIND_LABEL = { place = 'Where they are' };

-- the help of every choice of a list: { [item] = tip }
local function tipsOf(e, values, job)
    local out = {};
    for _, v in ipairs(values) do out[v] = R.valueTip(e, v, job); end
    return out;
end

-- (1.83q) the two rest rows, "Rest between fights" and "Rest in fights": Off, or below n % (10 to 100), one number box for both, in
-- the Defaults and in a tactic (Plan > Camp's box: squadplan_parts.lua M.pctBox). An older server's "rest on / off" has no
-- numbers: its list is drawn as before
R.REST_TIP = 'When HP or MP is below this, they sit down once you have stood still for 8 seconds (at a camp: at once), and stay down until both are full. '
    .. 'A fight, you moving off or a Gambits rule marked "Wake to act" gets them up. One whose MP is full gets up for its cures, Raises and buffs. '
    .. '100 means whenever they are not full.\n'
    .. 'A Summoner lets its avatar go before it sits, unless its rules keep one out between fights.';
R.RESTFIGHT_TIP = 'When MP is below this and nothing attacks them, they stop fighting and sit until they have 20 % more. '
    .. 'Only Gambits rules marked "Wake to act" run meanwhile; being hit gets them up.';
R.REST_IDS = { rest = true, restfight = true };
-- (1.84) and the Engage distance and Wait for Raise: the same box, with no Off. steps: what - and + go to
R.BOXES = {
    engagedist = { lo = 5, hi = 60, unit = 'yalms', usual = 20 },
    spacing = { lo = 0, hi = 20, unit = 'yalms', zero = 'close together', usual = 3, steps = { 0, 2, 3, 4, 5, 6, 8, 10, 15, 20 } },
    raisewait = { lo = 0, hi = 999, unit = 'min.', zero = 'Don\'t wait', usual = 3, steps = { 0, 1, 3, 5, 10, 30, 60 } },
};
function R.isPct(e)
    if e ~= nil and R.BOXES[e.id] then return true; end
    if e == nil or not R.REST_IDS[e.id] then return false; end
    for _, v in ipairs(e.values or {}) do if v == '100' then return true; end end
    return false;
end
local pctRows = {};   -- [box id] = the row as drawn last: what is typed in the box goes to the row as it is when it is sent
local function pctSpec(e)
    local box = R.BOXES[e.id];
    if box then return { lo = box.lo, hi = box.hi, steps = box.steps, word = tostring }; end
    return { lo = 0, hi = 100, min = 10, word = function(v) return v == 0 and 'off' or tostring(v); end };
end
local function pctValue(spec, r, e)
    local imgui, X = K.imgui, K.X;
    local id = string.format('%srest%s', spec.id, tostring(r.cid));
    -- ("rest on" of a plan from before is 100)
    local box = R.BOXES[e.id];
    local cur = r.value == 'on' and 100 or tonumber(r.value) or (box and box.usual) or 0;
    pctRows[id] = { spec = spec, row = r, key = spec.key };
    local tip = (box and R.kindTip(e)) or (e.id == 'rest' and R.REST_TIP) or R.RESTFIGHT_TIP;
    local x0 = X.cursorX();
    if not box then
        K.dimText('below');
        K.tooltip(tip);
        imgui.SameLine(0, 4);
    end
    local shown = plan.pctBox(id, pctSpec(e), cur, r.value or 'off', tip, function(c)
        local now = pctRows[id];
        if now == nil or now.row.id ~= e.id then return; end   -- (another order was picked in this row meanwhile)
        setRow(now.spec, now.row, now.row.who, e.id, c.word);
    end);
    imgui.SameLine(0, 4);
    X.plainText(K.C.dim, (box and ((shown == 0 and box.zero) or box.unit)) or (shown == 0 and 'Off') or (e.id == 'restfight' and '% MP' or '%'));   -- (a % never read as a format)
    K.tooltip(tip);
    -- (what follows on the line stands where it stands after a list)
    if x0 and K.has('Dummy') then
        local left = x0 + K.px(R.ROW_W.value) - (x0 + (box and X.textW((shown == 0 and box.zero) or box.unit) or (X.textW('below') + X.textW('% MP'))) + K.px(70) + X.sv(box and 14 or 20));
        if left > 0 then imgui.SameLine(0, 0); imgui.Dummy({ left, 1 }); end
    end
end
-- a number typed or stepped a moment ago goes now: before a plan is loaded, saved or left
function R.flushPct()
    local any = false;
    for id in pairs(pctRows) do
        local st = K.X.pct[id];
        if st and st.pending then st.due, st.editing, any = K.now(), false, true; end
    end
    if any then K.X.pctFlush(K.now()); end
end

-- (tests) the identity of the n-th of the player's own rows as shown
function R.cidAt(key, n)
    for _, one in pairs(pctRows) do if one.key == key and one.row.n == n and not one.row.base then return one.row.cid; end end
    return nil;
end

local function rowTail(spec, r)
    local imgui, C = K.imgui, K.C;
    -- (1.83p: in a narrow window it goes under the row's order, not past the window's edge)
    local X = K.X;
    local line = r.call and R.chatLine(r.who, r.call) or string.format('/p %s', tostring(r.line or ''));
    if r.dead then line = 'does nothing'; end   -- (aldf's last field)
    local indent = K.px(R.ROW_W.n);
    X.fitAt(X.textW(line), indent, 8);
    K.dimText(line);
    if r.dead then K.tooltip(R.DEAD_ROW); end
    if r.once then
        X.fitAt(X.textW(' once ') + X.sv(4), indent, 6);
        plan.tag('once', C.warn);
        K.tooltip(R.ONCE_TIP);
    end
    if plan.sending(spec.what, spec.whoOf(r.cid)) then imgui.SameLine(0, 6); K.dimText('sending'); end
    local refused = plan.refusal(spec.what, spec.whoOf(r.cid));
    if refused then K.colorText(C.warn or C.gold, '   ' .. tostring(refused.why)); end
end

-- (1.83r) a row of an older plan that does nothing: grey, why, and Remove
local function deadRow(spec, i, r, last)
    local imgui, W = K.imgui, R.ROW_W;
    local id = string.format('%s%d', spec.id, r.n);
    K.dimText(string.format('%d', r.n));
    imgui.SameLine(K.px(W.n), 0);
    plan.style.fixed(R.whoLabel(r.who), W.who, R.DEAD_ROW);
    imgui.SameLine(0, 4);
    local e = R.entry(r.id);
    plan.style.fixed(e and e.label or tostring(r.line or '?'), W.what, R.DEAD_ROW);
    imgui.SameLine(0, 4);
    plan.style.fixed(e and R.valueLabel(e, r.value) or tostring(r.value or ''), W.value, R.DEAD_ROW);
    imgui.SameLine(0, 4);
    if K.button('Remove', id .. 'rm', 60, 0) then oneOff(spec, 'remove', r.cid); end
    K.tooltip('Removes this row.');
    rowTail(spec, r);
end

-- one of the player's own rows: number, who, what, value, arrows, Remove
local function ownRow(spec, rows, i, r, last)
    if r.dead then deadRow(spec, i, r, last); return; end
    local imgui = K.imgui;
    local W = R.ROW_W;
    local id = string.format('%s%d', spec.id, r.n);
    local e = R.entry(r.id);
    K.colorText(K.C.gold, string.format('%d', r.n));
    imgui.SameLine(K.px(W.n), 0);
    -- Who: only the who the order takes (F12)
    local forms = e and e.who or 'all';
    if forms == 'none' then
        plan.style.fixed('Everyone', W.who, 'This order is for everyone: it takes no who.');
    else
        local whoItems, whoLabels, whoGrey = {}, {}, {};
        local listed = false;
        for _, w in ipairs(R.whoList(forms)) do
            whoItems[#whoItems + 1] = w[1]; whoLabels[w[1]] = w[2];
            if w[1] == r.who then listed = true; end
            local other = R.taken(rows, i, w[1], r.kind);
            if other then whoGrey[w[1]] = takenWhy(other, w[1], e and e.label); end
        end
        if not listed then whoItems[#whoItems + 1] = r.who; whoLabels[r.who] = R.whoLabel(r.who); end
        local pickWho = plan.combo(id .. 'who', r.who, whoItems, W.who, { labels = whoLabels, greyed = whoGrey });
        K.tooltip(forms == 'member' and 'Who takes over: the next tank of the turn order, or the member named.'
            or (R.round3() and R.WHO_TIP3 or R.WHO_TIP));
        if pickWho then setRow(spec, r, pickWho, r.id, (pickWho == 'all' and R.personOnly(e, r.value)) and 'any' or r.value); end
    end
    -- What
    imgui.SameLine(0, 4);
    local whatItems, whatLabels, whatGrey, whatHelp = {}, {}, {}, {};
    local known = false;
    for _, o in ipairs(whatEntries(spec)) do
        whatItems[#whatItems + 1] = o.id; whatLabels[o.id] = o.label; whatHelp[o.id] = R.kindTip(o);
        if o.id == r.id then known = true; end
        local other = R.taken(rows, i, fitWho(o, r.who), (not o.once) and o.kind or nil);
        if other then whatGrey[o.id] = takenWhy(other, r.who, o.label); end
    end
    local cur = r.id;
    if not known then cur = '?'; whatItems[#whatItems + 1] = '?'; whatLabels['?'] = r.line or '?'; whatHelp['?'] = 'An order this menu does not know.'; end
    local pickWhat = plan.combo(id .. 'what', cur, whatItems, W.what, { labels = whatLabels, greyed = whatGrey, help = whatHelp });
    if pickWhat and pickWhat ~= '?' then
        local o = R.entry(pickWhat);
        setRow(spec, r, r.who, pickWhat, R.firstValue(o));
    end
    -- value
    imgui.SameLine(0, 4);
    local values = R.valuesOf(e, r.who);
    local job = R.jobOf(r.who);
    if R.isPct(e) then
        pctValue(spec, r, e);
    elseif #values > 1 or (#values == 1 and r.value ~= nil and r.value ~= values[1]) then
        local items, labels, have = {}, {}, false;
        for _, v in ipairs(values) do items[#items + 1] = v; labels[v] = R.valueLabel(e, v, job); if v == r.value then have = true; end end
        if r.value and not have then items[#items + 1] = r.value; labels[r.value] = R.valueLabel(e, r.value, job); end
        local pickV = plan.combo(id .. 'val', r.value or values[1], items, W.value, { labels = labels, help = tipsOf(e, items, job) });
        if pickV then setRow(spec, r, r.who, r.id, pickV); end
    elseif #values == 1 then
        plan.style.fixed(R.valueLabel(e, values[1], job), W.value, R.valueTip(e, values[1], job));
    elseif K.has('Dummy') then
        imgui.Dummy({ K.px(W.value), 1 });
    end
    -- up, down, Remove
    imgui.SameLine(0, 3);
    if plan.style.arrow(id .. 'up', 'up', i > 1) then oneOff(spec, 'up', r.cid); end
    K.tooltip(i == 1 and 'It is the first row.' or 'Move up: it is read earlier.');
    imgui.SameLine(0, 2);
    if plan.style.arrow(id .. 'dn', 'down', i < last) then oneOff(spec, 'down', r.cid); end
    K.tooltip(i == last and 'It is the last of your rows.' or 'Move down: it is read later.');
    imgui.SameLine(0, 4);
    if K.button('Remove', id .. 'rm', 60, 0) then oneOff(spec, 'remove', r.cid); end
    K.tooltip('Removes this row.');
    rowTail(spec, r);
end

-- the value list of a base row: every value of every order of its kind ({ key = 'id:value', e, v }), so the row of where
-- they are offers Follow me (normal, close, far), Position here, Back to marks and Go to each mark
local function baseChoices(r)
    local out = {};
    for _, e in ipairs(plan.data.orders.list or {}) do
        if e.base and not e.once and e.kind == r.kind then
            local values = R.valuesOf(e, 'all');
            if #values == 0 then out[#out + 1] = { key = e.id, e = e, v = nil };
            elseif #(e.values or {}) == 0 then for _, v in ipairs(values) do out[#out + 1] = { key = e.id .. ':' .. v, e = e, v = v }; end
            else for _, v in ipairs(values) do out[#out + 1] = { key = e.id .. ':' .. v, e = e, v = v }; end end
        end
    end
    return out;
end

-- a base row: its number, who and kind as fixed text, the value to choose (none to choose: fixed too)
local function baseRow(spec, r)
    local imgui = K.imgui;
    local W = R.ROW_W;
    local id = string.format('%s%d', spec.id, r.n);
    local e = R.entry(r.id);
    K.dimText(string.format('%d', r.n));
    imgui.SameLine(K.px(W.n), 0);
    plan.style.fixed('Everyone', W.who, 'A row for everyone: it cannot be removed or aimed at fewer members. A member, a role or a party that differs gets a row of its own above.');
    imgui.SameLine(0, 4);
    local choices = baseChoices(r);
    local kindLabel = (#choices > 0 and choices[1].e.kind and R.KIND_LABEL[choices[1].e.kind]) or (e and e.label) or tostring(r.line or '?');
    plan.style.fixed(kindLabel, W.what, R.kindTip(e));
    imgui.SameLine(0, 4);
    local cur = (r.value ~= nil and e ~= nil and #(e.values or {}) > 0) and (tostring(r.id) .. ':' .. tostring(r.value)) or tostring(r.id);
    if e ~= nil and #(e.values or {}) == 0 and e.off == true then cur = string.format('%s:%s', r.id, r.value or 'on'); end
    local items, labels, help, have = {}, {}, {}, false;
    for _, c in ipairs(choices) do
        items[#items + 1] = c.key;
        local single = c.v == nil;
        labels[c.key] = single and c.e.label or ((R.KIND_LABEL[c.e.kind] and (c.e.label .. ': ') or '') .. R.valueLabel(c.e, c.v));
        help[c.key] = c.v and R.valueTip(c.e, c.v) or R.kindTip(c.e);
        if c.key == cur then have = true; end
    end
    if not have then
        items[#items + 1] = cur;
        labels[cur] = e and R.valueLabel(e, r.value) or tostring(r.line or '?');
        help[cur] = e and R.valueTip(e, r.value) or '';
    end
    if R.isPct(e) then
        pctValue(spec, r, e);
    elseif #items <= 1 then
        -- (one possible value: no dropdown, F5)
        plan.style.fixed(labels[cur], W.value, help[cur]);
    else
        local pick = plan.combo(id .. 'val', cur, items, W.value, { labels = labels, help = help });
        if pick then
            local pid, pv = pick:match('^([^:]+):?(.*)$');
            local pe = R.entry(pid);
            if pv == '' then pv = R.firstValue(pe); end
            setRow(spec, r, 'all', pid, pv);
        end
    end
    rowTail(spec, r);
end

-- spec = { id = 'def' (ids of the controls), what = 'default' | 'tactic', who = function(row) -> the edit's who (a row's key),
--          whoOp = function(op, n) -> the who of an add / up / down / remove, prefix = '/say !squad plan default ',
--          key = 'default' (queue keys), once = the happens-once orders are offered, max = most rows (nil: no limit),
--          rows = { aldf / alto rows } }
R.GROUP_OF = { place = 'Following and fighting', tankpos = 'Where they stand in a fight', raisewait = 'After a fall', rest = 'Resting' };
function R.editor(spec)
    local C = K.C;
    if #(plan.data.orders.list or {}) == 0 then
        K.dimText(plan.ordersGaveUp and 'The orders did not load. Open this tab again to retry.'
            or 'Loading...');
        return;
    end
    -- the server's rows, own and base; own rows get their identity (sync), base rows are b1..b7 by place
    local ownRows, baseRows = {}, {};
    listOf(spec).spec = spec;
    for _, row in ipairs((spec.source and spec.source()) or spec.rows or {}) do
        if row.base then baseRows[#baseRows + 1] = row; else ownRows[#ownRows + 1] = row; end
    end
    sync(spec, ownRows);
    local L = listOf(spec);
    local order = copy(L.answered);
    for _, op in ipairs(L.ops) do applyOp(order, op); end
    local own, base = {}, {};
    for i, cid in ipairs(order) do
        local row = L.data[cid];
        if row then local r = shown(spec, row, cid); r.n = i; own[#own + 1] = r; end
    end
    for i, row in ipairs(baseRows) do
        local r = shown(spec, row, 'b' .. i);
        r.n = #own + i;
        base[#base + 1] = r;
    end
    local all = {};
    for _, r in ipairs(own) do all[#all + 1] = r; end
    for _, r in ipairs(base) do all[#all + 1] = r; end
    -- the rule, then + Add an order (a new row goes to the top)
    plan.style.hint(R.RULE);
    local fw, fe = free(spec, all);
    local full = spec.max ~= nil and #all >= spec.max;
    local why = (full and string.format(spec.defaults and '%d rows at most, the ones for everyone included: remove one first' or '%d orders at most: remove one first', spec.max)) or (fe == nil and 'every order is set for everyone already') or nil;
    if K.button('+ Add an order', spec.id .. 'add', 120, 0, why and 'busy' or nil) and not why then
        local value = R.firstValue(fe);
        local call = R.callOf(fe, value);
        oneOff(spec, 'add', nil, { base = false, who = fw, id = fe.id, value = value, kind = fe.kind, call = call, once = fe.once,
            words = rowCall(fw, call) });
    end
    K.tooltip(why and ('Not now: ' .. why .. '.') or 'Adds a row at the top; then pick who, the order and its value.');
    K.X.fitAt(K.X.textW(R.GREYED), nil, 8);
    K.dimText(R.GREYED);
    if #all == 0 then K.dimText(spec.empty or 'No orders yet.'); end
    for i, r in ipairs(own) do ownRow(spec, all, i, r, #own); end
    if #base > 0 then
        K.gap(K.X.sv(3));
        K.colorText(C.dim, R.BASE_TITLE);
        for _, r in ipairs(base) do
            -- (1.86) twelve rows: a small heading where a new subject starts
            local group = #base >= 12 and R.GROUP_OF[r.kind or ''] or nil;
            if group then K.colorText(C.dim, group); end
            baseRow(spec, r);
        end
    end
    -- (a refusal of an add, a move or a removal: under the list)
    if L.note and K.now() - L.note.at < plan.REFUSED_SHOWN then K.colorText(C.warn or C.gold, L.note.text); end
end

-- ---------------------------------------------------------------- Plan > Defaults
R.DEFAULTS_HELP = 'How your members behave when no tactic is on. A change takes effect at once.';
R.HAND_HELP = 'A command you give stays until you cancel it under In force on the orders bar. /p reset all goes back to these rows.';
R.NOTHING_ELSE = 'Anything not in a row above is off: no holds, no primary target, no support, no burst element.';

local defaultsSpec = nil;
local function defaults()
    if defaultsSpec == nil then
        defaultsSpec = { id = 'k4def', what = 'default', key = 'default', prefix = '/say !squad plan default ', once = false, defaults = true,
                         whoOf = function(cid) return cid; end, whoOp = function(op) return op; end,
                         source = function() return plan.data.defaults.list; end };
    end
    K.wrapped(R.DEFAULTS_HELP, K.C.dim);
    K.wrapped(R.HAND_HELP, K.C.dim);
    K.gap(K.X.sv(3));
    defaultsSpec.rows = plan.data.defaults.list;
    defaultsSpec.max = (R.round4() and 30) or (R.round3() and 18) or 16;   -- (alliance_plans.lua plans.DEFAULT_CALLS)
    R.editor(defaultsSpec);
    K.gap(K.X.sv(3));
    K.wrapped(R.NOTHING_ELSE, K.C.dim);
    if plan.confirm('Back to a new plan\'s defaults', 'k4defreset', 200, 'Sure? Your own rows go') then oneOff(defaultsSpec, 'reset'); end
    K.tooltip('The rows for everyone as a new plan has them, and none of your own rows. Click twice.\nSends:  !squad plan default reset');
    if defaultsSpec.problem then K.colorText(K.C.warn or K.C.gold, tostring(defaultsSpec.problem)); defaultsSpec.problem = nil; end
end

function R.init(p)
    plan = p;
    K = p.K;
    p.rows = { after = R.after, drop = R.drop, waiting = R.waiting, editor = R.editor, callOf = R.callOf, chatLine = R.chatLine, whoList = R.whoList, entry = R.entry, taken = R.taken,
               valuesOf = R.valuesOf, kindTip = R.kindTip, valueTip = R.valueTip, valueLabel = R.valueLabel, jobDefault = R.jobDefault, autoWord = R.autoWord, autoTip = R.autoTip,
               MEMBER_LABELS = R.MEMBER_LABELS, MEMBER_TIPS = R.MEMBER_TIPS, R = R };
    p.registerPart('Defaults', defaults);
    p.registerBar(R.pump);
end

return { init = R.init, R = R };
