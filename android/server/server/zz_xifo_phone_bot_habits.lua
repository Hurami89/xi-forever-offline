-----------------------------------
-- XIFO Server app (phone server), not part of Hurami's server code: the "Bot habits" switches.
-- The bot players' Live features are set in modules/custom/lua/bots_live.lua (xi.botsLive.FEATURES, all 'on' as
-- shipped). The app saves your choices in modules/custom/lua/bots_features_config.lua; this file (loaded last, from
-- custom/late) applies them. Only known features and the modes 'on', 'watch' and 'off' are taken.
-- Without the config file nothing changes. Installed by xifo-phone-setup.sh.
-----------------------------------
local chunk = loadfile('modules/custom/lua/bots_features_config.lua')
if chunk then
    local ok, cfg = pcall(chunk)
    local live = xi and xi.botsLive
    if ok and type(cfg) == 'table' and type(live) == 'table' and type(live.FEATURES) == 'table' then
        local set = {}
        for feature, mode in pairs(cfg) do
            if live.FEATURES[feature] ~= nil and (mode == 'on' or mode == 'watch' or mode == 'off') then
                if live.FEATURES[feature] ~= mode then
                    set[#set + 1] = feature .. '=' .. mode
                end
                live.FEATURES[feature] = mode
            end
        end
        if #set > 0 then
            table.sort(set)
            print('[xifo-phone] bot habits from the XIFO Server app: ' .. table.concat(set, ', '))
        end
    end
end
