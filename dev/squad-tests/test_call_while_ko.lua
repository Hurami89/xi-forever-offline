-- Start from the kit root with a scratch folder that contains config/addons/servermenu.
-- These checks stop at the client's outgoing command and addon packet queues.
local here = arg[0]:match('^(.*)[/\\]') or '.'
local scratch = assert(arg[1], 'expected a scratch folder')
SQUAD_MENU_UI_LIB = true
local ui = dofile(here .. '/test_squad_menu_ui.lua')
os.execute = function() return true end
local count = 0
for _, plans in ipairs({ true, false }) do
    for _, channel in ipairs({ true, false }) do
        for _, target in ipairs({ '1', 'all' }) do
            local W = ui.world({ dir = scratch })
            local mm = AshitaCore:GetMemoryManager()
            local player = mm:GetPlayer()
            player.GetHP = function() return 0 end
            player.GetIsDead = function() return true end
            mm.GetPlayer = function() return player end
            mm.GetParty().GetMemberHP = function() return 0 end
            AshitaCore.GetMemoryManager = function() return mm end
            local packets = {}
            AshitaCore.GetPacketManager = function()
                return { AddOutgoingPacket = function(_, id, bytes)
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
            W.click(key, 4)
            local expected = '!squad call ' .. target
            local n = 0
            for _, text in ipairs(packets) do if text == expected then n = n + 1 end end
            assert(n == (channel and 1 or 0), 'wrong packet count for ' .. expected)
            assert(W.said('/say ' .. expected) == (channel and 0 or 1), 'wrong chat count for ' .. expected)
            count = count + 1
        end
    end
end
assert(STRICT_DONE() == 0)
print(count .. ' KO owner menu command paths passed')
