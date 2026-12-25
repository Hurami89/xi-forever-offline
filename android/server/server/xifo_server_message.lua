-----------------------------------
-- Written by the XIFO Server app (copied into modules/custom/late at every start).
-- The server message (Config > SERVER_MESSAGE) in the chat log at every login, as system lines. The game only pops its
-- own message box up when it thinks the message is new; this way every player sees it each time they log in.
-- Config > SERVER_MESSAGE_IN_CHAT switches it off (on unless set to false).
-----------------------------------
require('modules/module_utils')
local m = Module:new('xifo_server_message')

local function lines(text)
    local out = {}
    for line in (text .. '\n'):gmatch('(.-)\r?\n') do
        if line:match('%S') then
            out[#out + 1] = line
        end
    end
    return out
end

local function show(player)
    local main = xi.settings and xi.settings.main or {}
    if main.SERVER_MESSAGE_IN_CHAT == false then
        return
    end

    if not player or player:getObjType() ~= xi.objType.PC then
        return
    end

    if BotIsBot and BotIsBot(player:getID()) then
        return
    end

    local text = nil
    if xi.server and xi.server.getServerMessage and xi.language then
        text = xi.server.getServerMessage(xi.language.ENGLISH)      -- with the event notices the server adds to it
    end

    if type(text) ~= 'string' or text == '' then
        text = main.SERVER_MESSAGE
    end

    if type(text) ~= 'string' then
        return
    end

    for _, line in ipairs(lines(text)) do
        player:printToPlayer(line, xi.msg.channel.SYSTEM_3)
    end
end

m:addOverride('xi.player.onGameIn', function(player, firstLogin, zoning)
    super(player, firstLogin, zoning)
    if not zoning then                                              -- at login, not at every zone change
        local ok, err = pcall(show, player)
        if not ok then
            print('[xifo_server_message] ' .. tostring(err))
        end
    end
end)

return m
