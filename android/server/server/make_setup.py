import sys, pathlib
here = pathlib.Path(__file__).parent
tpl = (here / 'setup.template.sh').read_text()
lua = (here / 'xifoctl.lua').read_text().rstrip('\n')
acc = (here / 'xifo_accounts.py').read_text().rstrip('\n')
habits = (here / 'zz_xifo_phone_bot_habits.lua').read_text().rstrip('\n')
rules = (here / 'xifo_rules.py').read_text().rstrip('\n')
coop = (here / 'xifo_coop.py').read_text().rstrip('\n')
chars = (here / 'xifo_chars.py').read_text().rstrip('\n')
autosave = (here / 'xifo_autosave.py').read_text().rstrip('\n')
ah_py = (here / 'xifo_ah_sim.py').read_text().rstrip('\n')
ah_npc = (here / 'ah_npc_prices.json').read_text().rstrip('\n')
ah_famous = (here / 'ah_famous_prices.json').read_text().rstrip('\n')
ah_craft = (here / 'ah_craft_prices.json').read_text().rstrip('\n')
relay = (here / 'relay.sh').read_text().rstrip('\n')
bridge6 = (here / 'launcher_bridge6.py').read_text().rstrip('\n')
servmes = (here / 'xifo_server_message.lua').read_text().rstrip('\n')
gm_py = (here / 'xifo_gm.py').read_text().rstrip('\n')
perf = (here / 'xifo_perf.py').read_text().rstrip('\n')
assert 'XIFO_PERF_EOF' not in perf and tpl.count('@@XIFO_PERF_PY@@') == 1
gm_lua = (here / 'xifo_gm_queue.lua').read_text().rstrip('\n')
assert 'XIFO_GM_PY_EOF' not in gm_py and 'XIFO_GM_LUA_EOF' not in gm_lua
assert tpl.count('@@XIFO_GM_PY@@') == 1 and tpl.count('@@XIFO_GM_LUA@@') == 1
assert 'XIFO_SERVMES_EOF' not in servmes and tpl.count('@@XIFO_SERVMES_LUA@@') == 1
assert 'XIFO_BRIDGE6_EOF' not in bridge6 and tpl.count('@@XIFO_BRIDGE6_PY@@') == 1
assert 'XIFO_RELAY_EOF' not in relay and tpl.count('@@XIFO_RELAY_SH@@') == 1
assert 'XIFO_CHARS_EOF' not in chars and tpl.count('@@XIFO_CHARS_PY@@') == 1
assert 'XIFO_AUTOSAVE_EOF' not in autosave and tpl.count('@@XIFO_AUTOSAVE_PY@@') == 1
assert 'XIFO_AH_EOF' not in ah_py and tpl.count('@@XIFO_AH_PY@@') == 1
for _name, _text in (('NPC', ah_npc), ('FAMOUS', ah_famous), ('CRAFT', ah_craft)):
    assert ('XIFO_AH_%s_EOF' % _name) not in _text and tpl.count('@@XIFO_AH_%s_JSON@@' % _name) == 1
assert 'XIFO_COOP_EOF' not in coop and tpl.count('@@XIFO_COOP_PY@@') == 1
assert 'XIFO_RULES_EOF' not in rules and tpl.count('@@XIFO_RULES_PY@@') == 1
assert 'XIFO_BOT_HABITS_EOF' not in habits and tpl.count('@@BOT_HABITS_LUA@@') == 1
assert 'XIFOCTL_LUA_EOF' not in lua and tpl.count('@@XIFOCTL_LUA@@') == 1
assert 'XIFO_ACCOUNTS_EOF' not in acc and tpl.count('@@XIFO_ACCOUNTS_PY@@') == 1
import re
manifest = (here.parent / 'app' / 'AndroidManifest.xml').read_text()
app_version = re.search(r'android:versionCode="(\d+)"', manifest).group(1)
assert tpl.count('@@XIFO_TOOLS_VERSION@@') == 1
tpl = tpl.replace('@@XIFO_TOOLS_VERSION@@', app_version)
out = pathlib.Path(sys.argv[1])
out.write_text(tpl.replace('@@XIFOCTL_LUA@@', lua).replace('@@XIFO_ACCOUNTS_PY@@', acc).replace('@@BOT_HABITS_LUA@@', habits)
                .replace('@@XIFO_RULES_PY@@', rules)
                .replace('@@XIFO_COOP_PY@@', coop)
                .replace('@@XIFO_CHARS_PY@@', chars)
                .replace('@@XIFO_AUTOSAVE_PY@@', autosave)
                .replace('@@XIFO_AH_PY@@', ah_py)
                .replace('@@XIFO_AH_NPC_JSON@@', ah_npc)
                .replace('@@XIFO_AH_FAMOUS_JSON@@', ah_famous)
                .replace('@@XIFO_AH_CRAFT_JSON@@', ah_craft)
                .replace('@@XIFO_RELAY_SH@@', relay)
                .replace('@@XIFO_BRIDGE6_PY@@', bridge6)
                .replace('@@XIFO_SERVMES_LUA@@', servmes)
                .replace('@@XIFO_GM_PY@@', gm_py)
                .replace('@@XIFO_PERF_PY@@', perf)
                .replace('@@XIFO_GM_LUA@@', gm_lua))
out.chmod(0o755)
print('wrote', out, len(out.read_text()), 'bytes')
