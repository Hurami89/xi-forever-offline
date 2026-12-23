/*
 * XIFO's native Hub-only title. Included after the upstream drawing,
 * keyboard and character preview helpers. No profile or account chooser.
 */
#include <errno.h>

#define FOX_DEVICE NET_DIR "/xifo-device.bin"
#define FOX_TRIP NET_DIR "/xifo-visit.bin"
#define FOX_SNAPSHOT NET_DIR "/xifo-roster.txt"
#define FOX_ACCENT 0x96EBDBFFu
#define FOX_LIGHT 0xBDD9FAFFu

enum fox_page {
	FO_SETUP, FO_HOME, FO_ROSTER, FO_MODE, FO_EDIT, FO_CONFIRM, FO_LINK,
	FO_TRIP, FO_RETURN, FO_CARD, FO_SQUAD, FO_INFO, FO_LOCKED
};
enum fox_action {
	FO_REGISTER, FO_LIST, FO_CREATE, FO_CLAIM, FO_REFRESH, FO_END,
	FO_PREVIEW, FO_TICKET
};

static struct fox_state fox;
static struct fox_character fox_pick, fox_draft;
static struct fox_game fox_ticket;
static char fox_request[33], fox_code[13], fox_note[120];
static int fox_page, fox_at, fox_top, fox_visitor, fox_confirmed;
static int fox_linked;
static const int fox_modes[] = { 0, 1, 2, 3, 4, 6 };
static const char *const fox_mode_names[] = {
	"Normal", "Iron", "Steel", "Silver", "Randomized", "", "Era"
};
static const char *const fox_rules[] = {
	"Standard Hub rules and progression.",
	"Hardcore. No auction house or trade.",
	"KO resets your current job to level 1.",
	"Permadeath. Deleted 7 days after KO.",
	"The Hub rolls your look, home and job.",
	"",
	"Era rules. Normal deaths, limited trade."
};
static const char *const fox_head[] = {
	"Welcome", "The Hub", "Characters", "Choose a mode", "Create character",
	"Review", "Play on another device", "Hub visit", "Send home",
	"Character", "Squad", "Controls", "Cannot connect"
};

static void fox_say(const char *s)
{
	snprintf(fox_note, sizeof(fox_note), "%.*s", (int)sizeof(fox_note) - 1, s);
}

static void fox_go(int page)
{
	fox_at = fox_top = fox_confirmed = 0;
	fox_page = page;
	fox_say("");
}

static const char *fox_mode(const struct fox_character *c)
{
	if (c->mode == 4 && c->option)
		return "Randomized - Perma";
	if (c->mode == 6 && c->option)
		return "Era+";
	return fox_mode_names[c->mode];
}

/* The Hub's address when this system was linked. A build for a moved Hub
 * lists the earlier ones (FOXI_3DS_OLD_HOSTS), or every linked system
 * would be locked out. The pinned key still decides who gets the token.
 */
static int fox_known_host(const char *host)
{
	static const char *const known[] = { FOX_HOST FOX_OLD_HOSTS };

	for (size_t i = 0; i < ARRAY_SIZE(known); i++)
		if (!strcmp(host, known[i]))
			return 1;
	return 0;
}

/* Never turn an unreadable enrollment into a second account. */
static int fox_load(const char *file, char *key, size_t n)
{
	char host[128];
	FILE *fp = fopen(file, "rb");

	if (!fp)
		return errno == ENOENT ? 0 : -1;
	fclose(fp);
	if (!account_load(file, host, sizeof(host), key, n) ||
	    !fox_known_host(host) || !fox_hex(key, n - 1)) {
		fox_clear(key, n);
		return -1;
	}
	return 1;
}

static int fox_keep(const char *path, const char *key)
{
	char temp[128], verify[65] = { 0 };
	int ok;

	snprintf(temp, sizeof(temp), "%s.new", path);
	ok = account_save(temp, FOX_HOST, key) &&
	     fox_load(temp, verify, strlen(key) + 1) == 1 &&
	     !strcmp(key, verify) && rename(temp, path) == 0;
	fox_clear(verify, sizeof(verify));
	if (!ok)
		remove(temp);
	return ok;
}

/* Only the worker touches the active request and response during a call. */
struct fox_task {
	int action;
	int ok;
};

static void fox_work(void *arg)
{
	struct fox_task *t = arg;

	switch (t->action) {
	case FO_REGISTER:
		t->ok = fox_register(&fox);
		break;
	case FO_LIST:
		t->ok = fox_list(&fox);
		break;
	case FO_CREATE:
		t->ok = fox_create(&fox, &fox_draft, fox_request);
		break;
	case FO_CLAIM:
		t->ok = fox_link(&fox, fox_code);
		break;
	case FO_REFRESH:
	case FO_END:
		t->ok = fox_status(&fox, t->action == FO_END);
		break;
	case FO_PREVIEW:
		t->ok = fox_squad(&fox, fox_pick.id);
		break;
	case FO_TICKET:
		t->ok = fox_play(&fox, fox_pick.id, fox_visitor, &fox_ticket);
		break;
	}
}

static void fox_transition(void)
{
	ui_screen(UI_TOP);
	ui_clear();
	pol_gradient(0, 0, UI_TOP_W, UI_H, 0x071630FFu, 0x195585FFu);
	pol_frame(10, 10, 380, 220);
	ui_print_spaced(36, 91, "XI FOREVER OFFLINE", 1.4f, 1.1f, UI_WHITE);
	ui_print_small(37, 127, "THE HUB     /     Connecting...", FOX_ACCENT);
	backdrop("The Hub", "Please wait");
	ui_print(18, 102, "Checking your session...", UI_WHITE);
	ui_show(1);
	C3D_FrameBegin(C3D_FRAME_SYNCDRAW);
	C3D_RenderTargetClear(g_top, C3D_CLEAR_ALL, 0x000000FF, 0);
	ui_render_top(g_top);
	ui_render();
	C3D_FrameEnd(0);
}

static int fox_run(int action)
{
	struct fox_task task = { action, 0 };
	s32 priority = 0x30;
	Thread worker;

	if (g_pol)
		fox_transition();
	svcGetThreadPriority(&priority, CUR_THREAD_HANDLE);
	worker = threadCreate(fox_work, &task, 96 * 1024, priority, -2, false);
	if (!worker) {
		fox_say("Low memory. Restart the app.");
		return 0;
	}
	threadJoin(worker, U64_MAX);
	threadFree(worker);
	if (!task.ok)
		fox_say(fox.error[0] ? fox.error : "The Hub did not answer.");
	return task.ok;
}

/* Fresh ticket for initial entry and each reconnect. The address, port
 * and server identity are fixed at build time. Never fall back to slot 0.
 */
static int net_start(void)
{
	struct net_settings settings = { .server = FOX_HOST,
					 .version = FOX_CLIENT,
					 .loader = { 3, 0, 0 } };
	char err[180] = { 0 };
	int ok;

	if (!fox_run(FO_TICKET))
		goto fail;
	memset(&g_login, 0, sizeof(g_login));
	xi_tls_pin(FOX_PIN);
	ok = net_server(&g_login.server, &settings) &&
	     xi_signin(&g_login, fox_ticket.login, fox_ticket.password, err,
		       sizeof(err));
	fox_clear(&fox_ticket, sizeof(fox_ticket));
	if (!ok) {
		log_line("hub sign-in: %s\n", err[0] ? err : "no reason given");
		fox_say(err[0] ? err : "Hub sign-in failed. Check your Wi-Fi.");
		goto fail;
	}
	for (int k = 0; k < g_login.ncharacters; k++) {
		if (g_login.characters[k].id != fox_pick.id ||
		    strcasecmp(g_login.characters[k].name, fox_pick.name))
			continue;
		if (!net_enter(&g_login, &g_zone, &g_huffman, k, err, sizeof(err))) {
			log_line("hub zone: %s\n", err[0] ? err : "no reason given");
			fox_say(err[0] ? err : "Cannot enter the zone. Retry shortly.");
			goto fail;
		}
		g_zone.unity_chat_on = (u8)g_unity_chat;
		g_xifo_away = 1;
		g_xifo = g_xifo_old = g_lost = 0;
		return 1;
	}
	fox_say("Roster changed. Refresh before playing.");
fail:
	if (!g_pol)
		lost(fox_note);
	return 0;
}

static int fox_rows(void)
{
	switch (fox_page) {
	case FO_SETUP: return 3;
	case FO_HOME: return 4;
	case FO_ROSTER: return fox.count + 1;
	case FO_MODE: return (int)ARRAY_SIZE(fox_modes);
	case FO_EDIT: return fox_draft.mode == 4 ? 3 : fox_draft.mode == 6 ? 8 : 7;
	case FO_TRIP: return !strcmp(fox.state, "active") ? 4 : 2;
	case FO_CONFIRM:
	case FO_CARD:
	case FO_RETURN: return 2;
	case FO_SQUAD: return fox.nmates + (fox_visitor ? 1 : 2);
	case FO_INFO: return 5;
	default: return 1;
	}
}

static void fox_row(int i, struct row *r)
{
	static const char *const home[] = {
		"Play", "Create character", "Play on another device", "Controls"
	};
	static const char *const controls[] = {
		"Main Menu", "Squad and Camp", "Orders / Gambits", "Pin a shortcut", "Back"
	};
	static const char *const shortcut[] = {
		"Forever Offline", "L / R", "Tap twice", "Y or hold", "B"
	};
	const char *left = "Back", *right = "";
	char text[32];

	switch (fox_page) {
	case FO_SETUP:
		left = i == 0 ? "Preview a character" : i == 1 ? "Controls" :
		       "Register this system";
		right = i == 0 ? "6 modes" : i == 1 ? "3DS" : "The Hub";
		break;
	case FO_HOME:
		left = home[i];
		right = i == 2 ? (fox.visit[0] ? "Visit" : "Link") :
			i == 1 ? "6 modes" : i == 0 ? "Roster" : "3DS";
		break;
	case FO_ROSTER:
		if (i == fox.count) {
			left = "Create character";
			r->colour = FOX_ACCENT;
		} else {
			left = fox.roster[i].name;
			right = fox.roster[i].dead ? "Fallen" : fox_mode(&fox.roster[i]);
		}
		break;
	case FO_MODE:
		left = fox_mode_names[fox_modes[i]];
		right = i >= 1 && i <= 3 ? "Hardcore" :
			i == 4 ? "Roll" : i == 5 ? "Era+ available" : "";
		break;
	case FO_EDIT:
		if (i + 1 == fox_rows()) {
			left = "Review character";
			r->colour = FOX_ACCENT;
		} else if ((fox_draft.mode == 4 && i == 1) || i == 6) {
			left = i == 1 ? "Permadeath" : "Era+";
			right = fox_draft.option ? "On" : "Off";
		} else {
			new_row(i, r);
			return;
		}
		break;
	case FO_CARD:
		left = i ? "View squad" : fox_pick.dead ? "Fallen" : "Enter the Hub";
		right = i ? "" : fox_pick.name;
		break;
	case FO_LINK:
		left = "Enter a visit code";
		right = "12 chars";
		break;
	case FO_TRIP:
		if (i == 0)
			left = "Refresh status";
		else if (strcmp(fox.state, "active"))
			left = "Clear finished visit";
		else
			left = i == 1 ? "Enter the Hub" : i == 2 ? "View squad" :
								 "Send home";
		right = i == 0 ? (fox.online ? "Online" : fox.state) : "";
		break;
	case FO_CONFIRM:
	case FO_RETURN:
		left = i == 0 ? "Go back" : fox_page == FO_RETURN ?
		       "Send home" : fox_linked ? "Create on the Hub" : "Finish preview";
		if (i && fox_linked)
			right = fox_confirmed ? "A again" : "Confirm";
		break;
	case FO_SQUAD:
		if (i < fox.nmates) {
			const struct fox_mate *m = &fox.mates[i];

			left = m->name;
			snprintf(text, sizeof(text), "%s  Lv.%d", job_name((u8)m->job),
				 m->level);
			right = text;
		} else if (i == fox.nmates && !fox_visitor) {
			left = "Save for XIFO";
			right = fox_confirmed ? "A again" : "This SD";
		}
		break;
	case FO_INFO:
		left = controls[i];
		right = shortcut[i];
		break;
	case FO_LOCKED:
		left = "Quit";
		break;
	}
	snprintf(r->left, sizeof(r->left), "%s", left);
	snprintf(r->right, sizeof(r->right), "%s", right);
}

static void fox_show(void)
{
	const char *title = fox_head[fox_page], *hint = "A: choose  B: back  START: quit";
	const char *info = "Play here, or bring a character from your PC.";
	const char *detail = "Hub only    /    New Nintendo 3DS";
	char line[96] = "", note[120] = "";
	int model = 0;
	struct xi_new_character saved = g_new;

	if (fox_page == FO_SETUP) {
		info = fox_at == 0 ? "Try the character creator." : fox_at == 1 ?
		       "Learn the two-screen controls." : "Make a private system profile.";
		detail = fox_at == 2 ? "Keep the SD card with this console." :
		         "No sign-in or Hub changes.";
	} else if (fox_page == FO_MODE) {
		info = fox_rules[fox_modes[fox_at]];
		detail = "Review the rules before creating a character.";
	} else if (fox_page == FO_EDIT || fox_page == FO_CONFIRM) {
		model = fox_draft.mode != 4;
		info = fox_draft.mode == 4 && fox_draft.option ?
		       "Permadeath. Deleted 7 days after KO." : fox_rules[fox_draft.mode];
		if (model)
			snprintf(line, sizeof(line), "%s   /   %s   /   %s",
				 g_new.name, g_new_job[g_new.job - 1],
				 g_new_nation[g_new.nation]);
		else
			snprintf(line, sizeof(line), "%s   /   %s", g_new.name,
				 fox_mode(&fox_draft));
		detail = line;
		title = fox_mode(&fox_draft);
		hint = fox_page == FO_EDIT ? "Left/Right: change  A: choose  B: back" :
		        fox_linked ? "Press A twice to create  B: back" :
		                     "Preview only  B: edit  A: choose";
	} else if (fox_page == FO_CARD ||
		   (fox_page == FO_ROSTER && fox_at < fox.count)) {
		const struct fox_character *c = fox_page == FO_CARD ?
			&fox_pick : &fox.roster[fox_at];

		g_new.race = (u8)c->race;
		g_new.face = (u8)(c->face / 2);
		g_new.hair = (u8)(c->face % 2);
		model = 1;
		snprintf(line, sizeof(line), "%s   /   %s   /   %s", c->name,
			 job_name((u8)c->job), fox_mode(c));
		info = line;
		detail = c->dead ? "Fallen. Entry is disabled." :
			 g_new_nation[c->nation];
	} else if (fox_page == FO_ROSTER && !fox.count) {
		info = "Your first adventure starts here.";
		detail = "Create a character without a desktop account.";
	} else if (fox_page == FO_LINK) {
		info = "On PC, visit the Hub, then get a 3DS code.";
		detail = "Your home save stays locked during the visit.";
	} else if (fox_page == FO_TRIP || fox_page == FO_RETURN) {
		info = !strcmp(fox.state, "left") ? "Pick up your return on your home PC." :
		       !strcmp(fox.state, "gone") ? "This visit has ended." :
		       fox_page == FO_RETURN ? "End this visit and return progress to PC?" :
					       "Your home character is visiting the Hub.";
		detail = fox.guest.name;
	} else if (fox_page == FO_SQUAD) {
		info = fox.nmates ? "Manage your mates in the in-game Squad menu." :
				    "No squad mates yet.";
		detail = fox_pick.name;
		if (!fox_visitor && fox_at == fox.nmates) {
			info = "Replace the XIFO snapshot on this SD card?";
			detail = "Names and stats are readable by anyone with the card.";
		}
	} else if (fox_page == FO_INFO) {
		info = "Tap a row to select. Tap again to open.";
		detail = "Use Orders for battle and Gambits for rules.";
	}
	g_title_page = model ? TITLE_CREATE : TITLE_MENU;
	title_pose();
	g_new = saved;
	ui_screen(UI_TOP);
	ui_clear();
	fox_seal(model);
	fox_star(29, 33, 3, FOX_ACCENT);
	ui_print_spaced(40, 26, "THE HUB", 0.95f, 2.1f, FOX_ACCENT);
	ui_print_small(370 - ui_small_width(FOX_VERSION), 24, FOX_VERSION, FOX_LIGHT);
	ui_print_spaced(26, 53, "XI FOREVER", 1.85f, 1.9f, 0x020F2FFFu);
	ui_print_spaced(25, 51, "XI FOREVER", 1.85f, 1.9f, UI_WHITE);
	ui_print_spaced(26, 82, "OFFLINE", 1.85f, 3.0f, 0x020F2FFFu);
	ui_print_spaced(25, 80, "OFFLINE", 1.85f, 3.0f, 0xFFE19FFFu);
	snprintf(note, sizeof(note), "%s", info);
	fit_small(note, sizeof(note), model ? 255 : 238);
	ui_print_small(24, 137, note, UI_WHITE);
	snprintf(note, sizeof(note), "%s", detail);
	fit_small(note, sizeof(note), model ? 255 : 270);
	ui_print_small(24, 159, note, FOX_LIGHT);
	snprintf(note, sizeof(note), "%s", !fox_note[0] && !fox_linked &&
		 (fox_page == FO_EDIT || fox_page == FO_CONFIRM) ?
		 "Preview only. Nothing saved." : fox_note);
	fit_small(note, sizeof(note), model ? 255 : 348);
	if (note[0]) {
		int end = model ? 284 : 382;
		ui_fill(18, 189, end, 212, 0x06112CEE);
		ui_fill(18, 189, end, 190, 0xD4B176FFu);
		ui_fill(18, 211, end, 212, 0x7B6081FFu);
		ui_print_small(24, 194, note, UI_GOLD);
	}
	page_list(title, fox_head[fox_page] == title ? "XIFO" : fox_head[fox_page],
		  fox_rows(), fox_at, fox_top, fox_row, "", hint);
	C3D_FrameBegin(C3D_FRAME_SYNCDRAW);
	C3D_RenderTargetClear(g_top, C3D_CLEAR_ALL, 0x000000FF, 0);
	ui_render_top(g_top);
	title_scene();
	ui_render();
	C3D_FrameEnd(0);
}

static void fox_back(void)
{
	switch (fox_page) {
	case FO_EDIT: fox_go(FO_MODE); break;
	case FO_CONFIRM: fox_go(FO_EDIT); break;
	case FO_CARD: fox_go(FO_ROSTER); break;
	case FO_RETURN: fox_go(FO_TRIP); break;
	case FO_SQUAD: fox_go(fox_visitor ? FO_TRIP : FO_CARD); break;
	case FO_LOCKED:
	case FO_SETUP:
	case FO_HOME: break;
	default: fox_go(fox_linked ? FO_HOME : FO_SETUP);
	}
}

static void fox_review(void)
{
	uint8_t nonce[16];

	if (!g_new.name[0]) {
		fox_say("Choose a name first.");
		return;
	}
	if (fox_linked && R_FAILED(PS_GenerateRandomBytes(nonce, sizeof(nonce)))) {
		fox_say("Cannot start a request.");
		return;
	}
	for (int i = 0; fox_linked && i < 16; i++)
		snprintf(fox_request + 2 * i, 3, "%02x", nonce[i]);
	snprintf(fox_draft.name, sizeof(fox_draft.name), "%s", g_new.name);
	fox_draft.race = g_new.race;
	fox_draft.face = 2 * g_new.face + g_new.hair;
	fox_draft.job = g_new.job;
	fox_draft.size = g_new.size;
	fox_draft.nation = g_new.nation;
	fox_go(FO_CONFIRM);
}

static void fox_edit(u32 down)
{
	if (fox_at == 0) {
		g_title_said[0] = 0;
		if (down & KEY_A && !type_name(g_new.name, sizeof(g_new.name)))
			fox_say(g_title_said);
	} else if (fox_at == fox_rows() - 1) {
		if (down & KEY_A)
			fox_review();
	} else if (fox_draft.mode == 4 || fox_at == 6) {
		fox_draft.option ^= 1;
	} else {
		new_change(fox_at, down & KEY_DLEFT ? -1 : 1);
	}
}

static void fox_trip(void)
{
	if (!fox_at) {
		if (fox_run(FO_REFRESH))
			fox_go(FO_TRIP);
	} else if (strcmp(fox.state, "active")) {
		if (remove(FOX_TRIP) && errno != ENOENT) {
			fox_say("Cannot clear visit. Check your SD card.");
			return;
		}
		fox.visit[0] = fox.state[0] = 0;
		fox_go(FO_HOME);
	} else if (fox_at == 3) {
		if (fox.online)
			fox_say("Log out and refresh first.");
		else
			fox_go(FO_RETURN);
	} else if (fox_at == 2) {
		fox_pick = fox.guest;
		fox_visitor = 1;
		if (fox_run(FO_PREVIEW))
			fox_go(FO_SQUAD);
	}
}

static void fox_welcome(void)
{
	if (!fox.token[0] && !fox_run(FO_REGISTER))
		return;
	if (!fox_keep(FOX_DEVICE, fox.token)) {
		fox_say("Cannot seal profile. Check system and SD.");
		return;
	}
	fox_linked = 1;
	fox_go(FO_HOME);
	fox_say("Your system is linked.");
}

static void fox_link_code(void)
{
	fox_clear(fox_code, sizeof(fox_code));
	if (!type_text("Enter the 12-character visit code", fox_code,
		       sizeof(fox_code)))
		return;
	for (char *p = fox_code; *p; p++)
		*p = (char)toupper((unsigned char)*p);
	if (fox_run(FO_CLAIM)) {
		fox_go(FO_TRIP);
		if (!fox_keep(FOX_TRIP, fox.visit))
			fox_say("Visit unsaved. Return before quitting.");
	}
	fox_clear(fox_code, sizeof(fox_code));
}

static void fox_export(void)
{
	char snapshot[768];
	int n = fox_snapshot(&fox, &fox_pick, snapshot, sizeof(snapshot));
	FILE *fp;
	int ok;

	if (!n || !(fp = fopen(FOX_SNAPSHOT ".new", "wb"))) {
		fox_say("Cannot prepare XIFO snapshot.");
		return;
	}
	ok = fwrite(snapshot, 1, (size_t)n, fp) == (size_t)n;
	if (fclose(fp) || !ok)
		goto failed;
	/* FAT may refuse a rename over an existing file. */
	if (rename(FOX_SNAPSHOT ".new", FOX_SNAPSHOT)) {
		if (rename(FOX_SNAPSHOT, FOX_SNAPSHOT ".old"))
			goto failed;
		if (rename(FOX_SNAPSHOT ".new", FOX_SNAPSHOT)) {
			rename(FOX_SNAPSHOT ".old", FOX_SNAPSHOT);
			goto failed;
		}
		remove(FOX_SNAPSHOT ".old");
	}
	fox_say("Saved. Open Me in XIFO and choose SD.");
	return;
failed:
	remove(FOX_SNAPSHOT ".new");
	fox_say("Could not save. Check the SD card.");
}

static int fox_choose(void)
{
	fox_say("");
	switch (fox_page) {
	case FO_LOCKED:
		return -1;
	case FO_SETUP:
		if (fox_at == 0)
			fox_go(FO_MODE);
		else if (fox_at == 1)
			fox_go(FO_INFO);
		else
			fox_welcome();
		break;
	case FO_HOME:
		if (fox_at == 0) {
			if (fox_run(FO_LIST))
				fox_go(FO_ROSTER);
		} else if (fox_at == 1) {
			fox_go(FO_MODE);
		} else if (fox_at == 2) {
			if (!fox.visit[0])
				fox_go(FO_LINK);
			else if (fox_run(FO_REFRESH))
				fox_go(FO_TRIP);
		} else {
			fox_go(FO_INFO);
		}
		break;
	case FO_ROSTER:
		if (fox_at == fox.count) {
			fox_go(FO_MODE);
		} else {
			fox_pick = fox.roster[fox_at];
			fox_visitor = 0;
			fox_go(FO_CARD);
		}
		break;
	case FO_MODE:
		fox_draft.mode = fox_modes[fox_at];
		fox_draft.option = 0;
		fox_go(FO_EDIT);
		break;
	case FO_CONFIRM:
	case FO_RETURN:
		if (!fox_at) {
			fox_back();
		} else if (!fox_linked) {
			fox_go(FO_SETUP);
			fox_say("Preview closed. Nothing saved.");
		} else if (!fox_confirmed) {
			fox_confirmed = 1;
			fox_say("Press A again to confirm.");
		} else if (fox_page == FO_CONFIRM) {
			fox_confirmed = 0;
			if (fox_run(FO_CREATE)) {
				g_new.name[0] = 0;
				fox_go(FO_HOME);
				if (fox_run(FO_LIST)) {
					fox_go(FO_ROSTER);
					fox_say("Character created.");
				} else {
					fox_say("Created. Open Play to refresh.");
				}
			}
		} else {
			fox_confirmed = 0;
			if (fox_run(FO_END))
				fox_go(FO_TRIP);
		}
		break;
	case FO_LINK:
		fox_link_code();
		break;
	case FO_TRIP:
		if (fox_at == 1 && !strcmp(fox.state, "active")) {
			if (fox.online) {
				fox_say("Already online. Log out and refresh.");
				break;
			}
			fox_pick = fox.guest;
			fox_visitor = 1;
			return net_start();
		}
		fox_trip();
		break;
	case FO_CARD:
		if (fox_at) {
			if (fox_run(FO_PREVIEW))
				fox_go(FO_SQUAD);
		} else if (!fox_pick.dead) {
			return net_start();
		} else {
			fox_say("Fallen characters cannot enter.");
		}
		break;
	case FO_SQUAD:
		if (fox_at == fox.nmates && !fox_visitor) {
			if (!fox_confirmed) {
				fox_confirmed = 1;
				fox_say("Press A again to save.");
			} else {
				fox_confirmed = 0;
				fox_export();
			}
		} else if (fox_at + 1 == fox_rows()) {
			fox_back();
		}
		break;
	case FO_INFO:
		if (fox_at + 1 == fox_rows())
			fox_back();
		break;
	}
	return 0;
}

static int fox_title(void)
{
	int linked, trip;

	fox_go(FO_LOCKED);
	fox_linked = 0;
	if (!net_ready()) {
		fox_say(g_lost_why);
		g_lost = 0;
	} else {
		linked = fox_load(FOX_DEVICE, fox.token, sizeof(fox.token));
		trip = fox_load(FOX_TRIP, fox.visit, sizeof(fox.visit));
		if (linked < 0 || trip < 0 || (!linked && trip))
			fox_say("Profile unreadable. Keep your SD files.");
		else {
			fox_linked = linked;
			fox_go(linked ? FO_HOME : FO_SETUP);
		}
	}
	audio_music(XIFO_THEME);
	while (aptMainLoop()) {
		u32 down;
		int before = fox_at, result = 0;

		fox_show();
		hidScanInput();
		down = keys_down();
		if (down & KEY_START)
			return -1;
		if (down & KEY_B) {
			fox_back();
			continue;
		}
		list_move(down, fox_rows(), PAGE_ROWS, &fox_at, &fox_top);
		if (down & KEY_TOUCH) {
			touchPosition t;
			int k;

			hidTouchRead(&t);
			k = page_row_at(t.px, t.py, fox_rows(), fox_top);
			if (k >= 0 && k == fox_at)
				down |= KEY_A;
			else if (k >= 0)
				fox_at = k;
		}
		if (before != fox_at) {
			fox_confirmed = 0;
			fox_say("");
			continue;
		}
		if (fox_page == FO_EDIT) {
			if (down & (KEY_A | KEY_DLEFT | KEY_DRIGHT)) {
				fox_say("");
				fox_edit(down);
			}
		} else if (down & KEY_A) {
			result = fox_choose();
		}
		if (result)
			return result;
	}
	return -1;
}
