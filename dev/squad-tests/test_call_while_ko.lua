-- Start from the kit root with a scratch folder that contains config/addons/servermenu.
-- These checks stop at the client's outgoing command and addon packet queues.
local here = arg[0]:match('^(.*)[/\\]') or '.'
local scratch = assert(arg[1], 'expected a scratch folder')
SQUAD_MENU_UI_LIB = true
local ui = dofile(here .. '/test_squad_menu_ui.lua')
os.execute = function() return true end
local count = 0
for _, plans in ipairs({ true, false }) do
    for _, transport in ipairs({ 'channel', 'chat', 'missing', 'error' }) do
        local channel = transport ~= 'chat'
        local fallback = transport == 'missing' or transport == 'error'
        for _, target in ipairs({ '1', 'all' }) do
            local W = ui.world({ dir = scratch })
            local mm = AshitaCore:GetMemoryManager()
            local player = mm:GetPlayer()
            player.GetHP = function() return 0 end
            player.GetIsDead = function() return true end
            mm.GetPlayer = function() return player end
            mm.GetParty().GetMemberHP = function() return 0 end
            mm.GetParty().GetMemberZone = function() return 100 end
            AshitaCore.GetMemoryManager = function() return mm end
            local packets = {}
            AshitaCore.GetPacketManager = function()
                if transport == 'missing' then return nil end
                return { AddOutgoingPacket = function(_, id, bytes)
                    if transport == 'error' then error('packet manager unavailable') end
                    assert(id == 0x1F0)
                    packets[#packets + 1] = string.char(unpack(bytes, 9)):match('^[^%z]+')
                    return true
                end }
            end
            W.command('/menu squad')
            W.frame()
            ui.feed(W, { cap = plans and 'plans1,campmove' or 'campmove', away = { true }, cd = 0,
                         extra = { 'squadpanel:chan|' .. (channel and '1' or '0') } })
            W.frame()
            local key = target == 'all' and 'Call all##callall' or (plans and 'Call##sqcall1' or 'Call##call1')
            assert(W.button(key), 'missing button ' .. key)
            local expected = '!squad call ' .. target
            if fallback then
                -- Even if the server advertised the channel, switching to /say
                -- must respect a line just sent by this player or another addon.
                W.frame(3)
                W.command('/say previous line')
                W.clicks[key] = true
                for _ = 1, 21 do W.frame(0.1) end
                assert(W.said('/say ' .. expected) == 0, 'fallback skipped chat wait for ' .. expected)
                for _ = 1, 20 do W.frame(0.2) end
            else
                W.click(key, 4)
            end
            local n = 0
            for _, text in ipairs(packets) do if text == expected then n = n + 1 end end
            local packet = channel and not fallback
            assert(n == (packet and 1 or 0), 'wrong packet count for ' .. expected)
            assert(W.said('/say ' .. expected) == (packet and 0 or 1), 'wrong chat count for ' .. expected)
            count = count + 1
        end
    end
end
assert(STRICT_DONE() == 0)
print(count .. ' KO owner menu command paths passed')
