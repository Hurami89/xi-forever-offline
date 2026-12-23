"""Install the XIFO Hub overlay on a clean, pinned 3DS source checkout."""
import argparse
import base64
import hashlib
import ipaddress
import os
from pathlib import Path
import re
import subprocess
import gambits

UPSTREAM = "hasanzainul10/xi-on-3dswitch"
REVISION = "7ab333dee0f0237de29c8ef7bb45353bb48e1b91"
HERE = Path(__file__).resolve().parent
PORT = "platforms/3ds/"
ZONE = PORT + "zone_main.c"
LOBBY = PORT + "net/xinet_lobby.c"
ACCOUNT = PORT + "net/account.c"
BUILD = "tools/build_3ds.py"
BLOBS = {
    ZONE: "68bb149a7088c346415ff14e24dfbc411d92bdf8",
    BUILD: "83bf71059bb089e5fc5b5b894c1212ba3cf6573d",
    ACCOUNT: "039c2af0d13cd88bbeaf405b57b94c170adba3a1",
    LOBBY: "16ddc1ac5a4f5584e8cafb482c368c461abc76de",
}
ADD = ("fox_core.h", "fox_core.c", "fox_http.c", "fox_http.h",
       "fox_title.inc", "fox_orders.inc", "fox_crystal.inc", "fox_gambits.inc",
       "fox_field.inc", "fox_window.inc", "fox_badges.h")


def config(env):
    """Only public release configuration goes into the binary."""
    host = str(ipaddress.IPv4Address(env["FOXI_3DS_HOST"]))
    port = int(env.get("FOXI_3DS_PORT") or 54100)
    # Addresses the same Hub had before, so systems linked there still open.
    old = [str(ipaddress.IPv4Address(h)) for h in (env.get("FOXI_3DS_OLD_HOSTS") or "").split()]
    pin = env["FOXI_3DS_PIN"]
    tag = env.get("FOXI_3DS_VERSION") or "dev"
    version = env.get("FOXI_3DS_CLIENT") or "30261204_0"
    if not 1 <= port <= 65535 or not re.fullmatch(r"SHA256:[A-Za-z0-9+/]{43}", pin):
        raise ValueError("Expected a port and unpadded SHA256 SPKI pin")
    raw = base64.b64decode(pin[7:] + "=", validate=True)
    if len(raw) != 32 or base64.b64encode(raw).decode()[:-1] != pin[7:]:
        raise ValueError("Invalid public key pin")
    if not re.fullmatch(r"[A-Za-z0-9._+-]{1,28}", tag):
        raise ValueError("Invalid version")
    if not re.fullmatch(r"30[0-9]{6}_[0-9]", version):
        raise ValueError("Invalid game data version")
    return (f'#pragma once\n#define FOX_HOST "{host}"\n#define FOX_PORT {port}\n'
            f'#define FOX_PIN "{pin}"\n#define FOX_VERSION "{tag}"\n'
            f'#define FOX_CLIENT "{version}"\n'
            '#define FOX_OLD_HOSTS' + "".join(f' , "{h}"' for h in old) + "\n")


def replace(s, old, new):
    if s.count(old) != 1:
        raise ValueError(f"Source changed near {old[:50]!r}")
    return s.replace(old, new)


def block(s, begin, end, new):
    i = s.index(begin)
    j = s.index(end, i + len(begin))
    return s[:i] + new + s[j:]


def zone(s):
    """Keep the upstream renderer, lobby, touch menus and battle systems."""
    s = replace(s, '#include "net/account.h"', '''#include "net/account.h"
#include "net/xinet_sock.h"
#include "fox_config.h"
#include "fox_core.h"
#ifdef XI_LOCAL_SERVER
#error "The XIFO Hub client cannot embed a local world."
#endif''')
    # A New 3DS gives an app 124 MB. Upstream asks for 60 here and for 94 plus
    # 27 of code with its offline server, which this client never carries.
    s = replace(s, "u32 __ctru_heap_size = 20u << 20;\nu32 __ctru_linear_heap_size = 40u << 20;",
                "u32 __ctru_heap_size = 28u << 20;\nu32 __ctru_linear_heap_size = 60u << 20;")
    # Restrict both the title path and the otherwise independent reconnect.
    s = block(s, "/* signs in again with the profile and character last used */",
              "/*\n * The zone's pack,", "static int net_start(void);\n\n")
    s = replace(s, "static int title_pages(void);",
                '#include "fox_title.inc"\n\nstatic int title_pages(void);')
    s = replace(s, "r = title_pages();", "r = fox_title();")
    s = replace(s, "g_net = g_ui ? title_screen() : net_start();",
                "g_net = g_ui ? title_screen() : -1;")
    s = replace(s, "\tif (geared) {\n\t\t/* the title",
                "\tif (!geared) {\n\t\tprintf(\"Missing gear data.\\n\");\n"
                "\t\tgoto out;\n\t}\n\tif (geared) {\n\t\t/* the title")
    s = replace(s, "static int g_logout_title;", "static int g_logout_title = 1;")
    s = replace(s, '\ttitle_draw("");\n\tgear_clear();',
                '\tfox_transition();\n\tgear_clear();')
    s = replace(s, "\tescape();\n\tif (g_net)\n\t\txi_zone_stop",
                "\tescape();\n\tg_xq_first = g_xq_end;\n\tg_npm = 0;\n"
                "\tif (g_net)\n\t\txi_zone_stop")
    # Redirect the fourth in-game extension button and any pinned copy.
    s = replace(s, '"Help",\t       "Co-op",', '"Help",\t       "Orders",')
    s = replace(s, '"Help",   "Co-op",', '"Help",   "Orders",')
    s = replace(s, "static int xifo_rows(void)",
                '#include "fox_orders.inc"\n\nstatic int xifo_rows(void)')
    s = replace(s, "return xcoop_rows();", "return (int)ARRAY_SIZE(fox_orders);")
    s = block(s, '\t\tpage_list("Co-op", g_co_world,', "\t} else if (g_main == MAIN_XQR)",
              '\t\tpage_list("Orders", "Squad", ARRAY_SIZE(fox_orders),\n'
              '\t\t\t  g_main_at, g_main_top, fox_order_row, "",\n'
              '\t\t\t  "A: issue order  B: back  X: close");\n')
    s = block(s, "\tif (page == MAIN_XCOOP && g_xifo_away)",
              '\t\txq_send("!squad panel");\n\t}',
              "\tif (page != MAIN_XCOOP && page != MAIN_XHELP) {\n")
    s = replace(s, "\t\txcoop_pad(down);", "\t\tif (down & KEY_A)\n\t\t\tfox_order_send();")
    s = replace(s, "\t\t\t\thotbar_page(g_main)\t? hotbar_rows() :",
                "\t\t\t\txifo_page(g_main)\t? xifo_rows() :\n"
                "\t\t\t\thotbar_page(g_main)\t? hotbar_rows() :")
    s = replace(s, "g_main == MAIN_PICK || g_main >= MAIN_QUESTS) {",
                "g_main == MAIN_PICK || xifo_page(g_main) || g_main >= MAIN_QUESTS) {")
    return lacquer(theme(gambits.customize(squad(s))))


def lacquer(s):
    """Decorate the title menus without changing their hit tests."""
    tag = 'static void backdrop(const char *title, const char *corner)'
    s = replace(s, tag, '#include "fox_window.inc"\n\n' + tag)
    s = block(s, '\t\tpol_gradient(0, 0, UI_W, UI_H, POL_DEEP, POL_LOW);',
              '\t\tui_print(12, 4, title, UI_WHITE);',
              '''		pol_gradient(0, 0, UI_W, UI_H, 0x0B1741FFu, 0x060F27FFu);
		pol_gradient(0, 0, UI_W, POL_BAR_H, 0x425F9DFFu, 0x13275BFFu);
		ui_fill(0, 1, UI_W, 2, 0xB8C8E2FFu);
		ui_fill(0, POL_BAR_H - 1, UI_W, POL_BAR_H, 0xC89D5BFFu);
		ui_fill(12, POL_BAR_H - 2, 58, POL_BAR_H - 1, 0xFFE0A3FFu);
		pol_gradient(0, POL_KEYS_Y, UI_W, UI_H, 0x1F3464FFu, 0x07112BFFu);
		ui_fill(0, POL_KEYS_Y, UI_W, POL_KEYS_Y + 1, 0x697EA7FFu);
		ui_print(13, 5, title, 0x06102CFFu);
''')
    s = block(s, '\t\tui_fill(LIST_X, LIST_Y, LIST_X + LIST_W,',
              '\t} else {\n\t\tui_frame(LIST_X, LIST_Y, LIST_W,',
              '''		int height = PAGE_ROWS * ROW_H + 8;
		pol_gradient(LIST_X + 1, LIST_Y + 1, LIST_X + LIST_W - 1,
			     LIST_Y + height - 1, 0x1D346DFFu, 0x050C29FFu);
		fox_bezel(LIST_X, LIST_Y, LIST_W, height, 0);
		fox_crest(159, LIST_Y + 6 + (n < PAGE_ROWS ? n : PAGE_ROWS) * ROW_H, LIST_Y + height - 6);
		for (int i = 1; i < n && i < PAGE_ROWS; i++) {
			int yy = LIST_Y + 3 + i * ROW_H;
			ui_fill(LIST_X + 12, yy, LIST_X + LIST_W - 12, yy + 1, 0x7B99D933u);
		}
''')
    return block(s, '\t\tif (k == at && g_pol) {', '\t\t} else if (k == at) {',
                 '\t\tif (k == at && g_pol) {\n'
                 '\t\t\tfox_band(LIST_X + 4, (int)y, LIST_W - 14, ROW_H);\n'
                 '\t\t\tc = 0xFFF1C0FFu;\n')


def theme(s):
    """Enlarge just the Hub commands and keep touch geometry in sync."""
    s = replace(s, "int main(void)\n{",
                '#include "fox_field.inc"\n\nint main(void)\n{')
    s = replace(s, "\tgfxInitDefault();",
                "\tgfxInitDefault();\n\tif (!fox_field()) {\n"
                "\t\tgfxExit();\n\t\treturn 0;\n\t}")
    s = replace(s, "static void cmd_place(int i, int *x, int *y)",
                '#include "fox_crystal.inc"\n\nstatic void cmd_place(int i, int *x, int *y)')
    s = replace(s, "*y = CMD_Y + (i / CMD_COLS) * CMD_STEP_Y;",
                "*y = g_cmd_page ? 32 + (i / CMD_COLS) * 60 :\n"
                "\t     CMD_Y + (i / CMD_COLS) * CMD_STEP_Y;")
    s = replace(s, "py < y + CMD_H)", "py < y + (g_cmd_page ? FOX_TILE_H : CMD_H))")
    s = replace(s, "ui_frame(x, y, CMD_W, CMD_H, 1.0f, on);",
                '''if (g_cmd_page) {
			fox_tile(x, y, cmd_id(i), on);
			continue;
		}
		ui_frame(x, y, CMD_W, CMD_H, 1.0f, on);''')
    return replace(s, 'backdrop(g_cmd_page ? "Forever Offline" : "Main Menu", jobs);',
                   'backdrop(g_cmd_page ? "Forever Offline" : "Main Menu", jobs);\n'
                   '\tif (g_cmd_page && cmd_count() == 5)\n\t\tfox_scroll(164, 152);')


def squad(s):
    """Support the kit's 18 slots, including users with no PC-made roster."""
    s = replace(s, "#define MATES 9", "#define MATES 18")
    s = replace(s, "XS_AUTO, XS_REFRESH, XS_ROWS };",
                "XS_AUTO, XS_REFRESH, XS_NEW, XS_ROWS };\n"
                "static int fox_mate_job = 1;")
    s = replace(s, '"Refresh" };\n\tconst struct mate *m = &g_pm[k];',
                '"Refresh", "New mate" };\n'
                '\tconst struct mate *m = k < g_npm ? &g_pm[k] : NULL;')
    s = replace(s, "if (k - g_npm == XS_AUTO)",
                'if (k - g_npm == XS_NEW)\n'
                '\t\t\tsnprintf(r->right, sizeof(r->right), "< %s >",\n'
                '\t\t\t\t job_name((u8)fox_mate_job));\n'
                '\t\tif (k - g_npm == XS_AUTO)')
    s = replace(s, 'else if (!strcmp(f[0], "camp") && n >= 5)',
                '''else if (!strcmp(f[0], "end") && g_pm_fresh) {
		g_npm = g_pm_fresh = g_xc_puller = 0;
	} else if (!strcmp(f[0], "camp") && n >= 5)''')
    s = replace(s, "if (g_main == MAIN_XMATE)\n\t\txmate_again();",
                '''if (g_main == MAIN_XSQUAD && g_main_at >= g_npm + XS_ROWS)
		g_main_at = g_main_top = 0;
	if (g_main == MAIN_XMATE)
		xmate_again();''')
    s = replace(s, "if (!(down & KEY_A) || g_main == MAIN_XTEXT",
                '''if (g_main == MAIN_XSQUAD && g_main_at - g_npm == XS_NEW) {
		if (down & (KEY_DLEFT | KEY_DRIGHT))
			fox_mate_job = 1 + (fox_mate_job +
				(down & KEY_DLEFT ? 4 : 6)) % 6;
		else if (down & KEY_A)
			fox_add_mate();
		return;
	}
	if (!(down & KEY_A) || g_main == MAIN_XTEXT''')
    return s


def prepare(repo, env):
    """Check every input before writing files. Windows CRLF is normalized."""
    original = {}
    header = config(env)
    for path, expected in BLOBS.items():
        data = (repo / path).read_bytes().replace(b"\r\n", b"\n")
        blob = b"blob %d\0" % len(data) + data
        if hashlib.sha1(blob).hexdigest() != expected:
            raise ValueError(f"Use a fresh {REVISION} checkout. Mismatch in {path}")
        original[path] = data.decode("utf-8")
    out = {ZONE: zone(original[ZONE]), PORT + "fox_config.h": header}
    # Keep the existing console-bound account API. Reject its optional
    # emulator-only cleartext save/load fallback for the device credential.
    account = block(original[ACCOUNT], "/* the name and the password unsealed",
                    "int account_save(", "")
    account = account.replace("ok = save_plain(path, secret);", "ok = 0;")
    out[ACCOUNT] = block(account, "\tif (n >= 8 + SECRET && !memcmp(in, PLAIN, 8))",
                         "\tif (n != sizeof(in)", "").replace("split:\n", "")
    lobby = replace(original[LOBBY], "\t\t\tmemcpy(s->loader, want, sizeof(want));",
                    '\t\t\tif (want[0] < 3) {\n'
                    '\t\t\t\tsnprintf(err, errn, "Hub requires TLS loader 3");\n'
                    '\t\t\t\treturn 0;\n\t\t\t}\n'
                    '\t\t\tmemcpy(s->loader, want, sizeof(want));')
    out[LOBBY] = lobby
    build = replace(original[BUILD], "('platforms/3ds/zone_main.c',",
                    "('platforms/3ds/fox_core.c', net_flags),\n"
                    "                            ('platforms/3ds/fox_http.c', net_flags),\n"
                    "                            ('platforms/3ds/zone_main.c',")
    build = replace(build, "ARCH + ['-D__3DS__', '-ffunction-sections',",
                    "ARCH + ['-D__3DS__', '-fno-pie', '-ffunction-sections',")
    out[BUILD] = replace(build, "FO['title'] if offline == 'fo' else 'XI on Anything',",
                         "'XI Forever Offline - Hub',")
    for name in ADD:
        out[PORT + name] = (HERE / name).read_text(encoding="utf-8")
    for path in out:
        dest = repo / path
        if dest.is_symlink() or not dest.resolve().is_relative_to(repo.resolve()):
            raise ValueError(f"Invalid checkout path {path}")
        if path not in BLOBS and dest.exists():
            raise ValueError(f"Refusing to overwrite {path}")
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repo", type=Path)
    args = parser.parse_args()
    rev = subprocess.check_output(["git", "-C", str(args.repo), "rev-parse", "HEAD"],
                                  text=True).strip()
    if rev != REVISION:
        raise SystemExit(f"Expected {REVISION} in the separate 3DS checkout")
    # Limit the worktree check to files we write. Other upstream paths
    # may have checkout filters. prepare also checks their exact blob IDs.
    if subprocess.check_output(["git", "-C", str(args.repo), "status",
                                "--porcelain", "--untracked-files=no", "--", *BLOBS]):
        raise SystemExit("Use a clean copy of the four 3DS overlay inputs")
    changes = prepare(args.repo, os.environ)
    for path, contents in changes.items():
        (args.repo / path).write_bytes(contents.encode("utf-8"))
    print(f"XIFO Hub overlay applied to {rev}")


if __name__ == "__main__":
    main()
