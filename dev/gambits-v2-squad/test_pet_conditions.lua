-- From the kit root, run luajit dev/gambits-v2-squad/test_pet_conditions.lua
local editor = dofile('addons-src/Gambits/squad_editor.lua')
editor._S.server = { caps = { pet1 = true } }
local function contains(values, key)
    for _, value in ipairs(values) do
        if value == key then return true end
    end
    return false
end
for _, cond in ipairs({ 'HAS_PET', 'NOT_HAS_PET', 'PET_FIGHTS_ENEMY', 'NOT_PET_FIGHTS_ENEMY', 'PET_FAR_FROM_ENEMY' }) do
    local subject = editor.SUBJECT_OF[cond].subj
    assert(not contains(editor.subject_order(nil, cond), 'PET'), 'pet of pet offered for ' .. cond)
    assert(contains(editor.subject_order('PET', cond), 'PET'), 'a saved selection disappeared')
    assert(editor.subject_misfit(subject, 'SELF', 'PET'), 'missing warning for ' .. cond)
    assert(not editor.subject_misfit(subject, 'SELF', nil), 'wrong warning on Self')
    assert(not editor.subject_misfit(subject, 'TARGET', 'SELF'), 'wrong warning on This mate')
end
assert(contains(editor.subject_order(nil, 'HPP_LT'), 'PET'), 'pet health target unavailable')
assert(not editor.subject_misfit(editor.SUBJECT_OF.HPP_LT.subj, 'SELF', 'PET'))
assert(editor.pet_supply_note('BST', 'REWARD', { slot = 99 }):find('Pet Food', 1, true))
assert(editor.pet_supply_note('BST', 'CALL', { slot = 99 }):find('jug', 1, true))
assert(editor.pet_supply_note('PUP', 'REPAIR', { slot = 99 }):find('Oil', 1, true))
assert(not editor.pet_supply_note('BST', 'REWARD', { slot = 1 }))
assert(not editor.pet_supply_note('DRG', 'CALL', { slot = 99 }))
assert(not editor.pet_supply_note('BST', 'FIGHT', { slot = 99 }))
print('33 pet subject and supply checks passed')
