-----------------------------------
-- Written by the XIFO Server app (copied into modules/custom/late at every start).
-- The app's GM page: a GM command for a player who is online, run the way the server runs one typed in chat (the same
-- argument rules as command_handler.cpp), as that player. The app writes lines "<id> TAB <player> TAB <command>" to
-- /root/xifo-state/gm/queue.txt; each tick (2.4 seconds) the file is moved aside, and on the next tick (so a line being
-- written is finished) its commands run and "<id> TAB ok|fail TAB <words>" goes to results.txt for the app.
-----------------------------------
require('modules/module_utils')
local m = Module:new('xifo_gm_queue')

local DIR     = '/root/xifo-state/gm/'
local QUEUE   = DIR .. 'queue.txt'
local WORK    = DIR .. 'queue.work'
local RESULTS = DIR .. 'results.txt'

local function args(parameters, commandline, rest)
    local out, n = {}, 0
    local view = rest
    for i = 1, #parameters do
        local kind = parameters:sub(i, i)
        if kind == 'b' then
            n = n + 1
            out[n] = commandline
        else
            view = view:gsub('^[ \t]+', '')
            if view == '' then
                break
            end

            local token, after = view:match('^([^ \t]+)[ \t]?(.*)$')
            if kind == 's' then
                n = n + 1
                if #parameters == 1 then
                    out[n], view = view, ''
                else
                    out[n], view = token, after
                end
            elseif kind == 'i' then
                n = n + 1
                out[n], view = math.floor(tonumber(token:match('^[-+]?%d+') or '0') or 0), after
            elseif kind == 'd' then
                n = n + 1
                out[n], view = tonumber(token:match('^[-+]?%d*%.?%d+') or '0') or 0, after
            end
        end
    end

    return out, n
end

local function run(name, commandline)
    local player = GetPlayerByName(name)
    if player == nil then
        return false, name .. ' is not online (or is in another area being loaded).'
    end

    commandline = commandline:gsub('^[ \t!]+', '')
    local cmdName, rest = commandline:match('^([^ \t]+)[ \t]*(.*)$')
    local command = cmdName and xi.commands and xi.commands[cmdName]
    if type(command) ~= 'table' or type(command.onTrigger) ~= 'function' then
        return false, 'There is no command !' .. tostring(cmdName) .. '.'
    end

    local props = command.cmdprops or {}
    local list, n = args(tostring(props.parameters or ''), commandline, rest or '')
    local ok, err = pcall(command.onTrigger, player, unpack(list, 1, n))
    if not ok then
        return false, '!' .. cmdName .. ' stopped with an error: ' .. tostring(err)
    end

    print(string.format('[xifo_gm_queue] the app ran !%s as %s', commandline, name))
    return true, 'Ran !' .. commandline .. ' as ' .. name .. '. What it says shows in their chat.'
end

local function tick()
    local work = io.open(WORK, 'r')
    if work then
        local lines = {}
        for line in work:lines() do
            lines[#lines + 1] = line
        end

        work:close()
        os.remove(WORK)
        local results = io.open(RESULTS, 'a')
        for _, line in ipairs(lines) do
            local id, name, commandline = line:match('^(%x+)\t([^\t]+)\t(.+)$')
            if id then
                local okRun, ok, words = pcall(run, name, commandline)
                if not okRun then
                    ok, words = false, tostring(ok)
                end

                if results then
                    results:write(id .. '\t' .. (ok and 'ok' or 'fail') .. '\t' .. tostring(words):gsub('[\t\r\n]', ' ') .. '\n')
                end
            end
        end

        if results then
            results:close()
        end
    end

    os.rename(QUEUE, WORK)      -- (nothing waiting: no file, nothing happens) run on the next tick
end

-- Freed from jail in the app while offline (xifo_chars.py free): to the home point at login, as !pardon does online.
m:addOverride('xi.player.onGameIn', function(player, firstLogin, zoning)
    super(player, firstLogin, zoning)
    local ok, err = pcall(function()
        if not zoning and player:getCharVar('[XIFO]FreedFromJail') > 0 then
            player:setCharVar('[XIFO]FreedFromJail', 0)
            player:setCharVar('inJail', 0)
            player:printToPlayer('You have been let out of jail.', xi.msg.channel.SYSTEM_3)
            player:warp()
        end
    end)
    if not ok then
        print('[xifo_gm_queue] ' .. tostring(err))
    end
end)

m:addOverride('xi.server.onTimeServerTick', function()
    super()
    local ok, err = pcall(tick)
    if not ok then
        print('[xifo_gm_queue] ' .. tostring(err))
    end
end)

return m
