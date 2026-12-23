/*
 * The Hub title's own flow on a PC: the menus, the SD card's files and the
 * backup code, with a pretend console, keyboard, camera and Hub. The code's
 * picture is read back from what was drawn, by the reader the 3DS uses.
 */
#include <assert.h>
#include <ctype.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <strings.h>

#include "fox_config.h"
#include "fox_core.h"
#include "fox_http.h"
#include "third_party/qrcodegen/qrcodegen.h"
#include "third_party/quirc/quirc.h"

typedef uint8_t u8;
typedef uint32_t u32;
typedef int32_t s32;
typedef uint64_t u64;
#define ARRAY_SIZE(a) (sizeof(a) / sizeof((a)[0]))
#define NET_DIR "card"
#define UI_W 320
#define UI_H 240
#define UI_TOP_W 400
#define UI_TOP 0
#define UI_BOTTOM 1
#define UI_WHITE 0xFFFFFFFFu
#define UI_GOLD 0xFFD870FFu
#define UI_GREY 0x888888FFu
#define PAGE_ROWS 8
#define CO_QR_MOST 10
#define XIFO_THEME 1
enum { TITLE_CREATE, TITLE_MENU };
enum { KEY_A = 1, KEY_B = 2, KEY_START = 8, KEY_DRIGHT = 16, KEY_DLEFT = 32,
       KEY_DUP = 64, KEY_DDOWN = 128, KEY_TOUCH = 1 << 20 };

/* ---- what the upstream client has around the title ---- */
struct row { char left[48], right[48]; u32 colour; };
struct xi_new_character { char name[17]; u8 race, face, hair, size, job, nation; };
struct net_settings { const char *server, *version; int loader[3]; };
struct person { u32 id; char name[17]; };
static struct { int server, ncharacters; struct person characters[4]; } g_login;
static struct { u8 unity_chat_on; } g_zone;
static int g_huffman, g_unity_chat, g_xifo_away, g_xifo, g_xifo_old, g_lost, g_pol;
static int g_title_page, g_touch_held, *g_top;
static char g_lost_why[80], g_title_said[80];
static struct xi_new_character g_new = { "", 1, 0, 0, 0, 1, 0 };
static const char *const g_new_job[] = { "WAR", "MNK", "WHM", "BLM", "RDM", "THF" };
static const char *const g_new_nation[] = { "San d'Oria", "Bastok", "Windurst" };

static uint8_t screen[UI_H][UI_W];
static int which;
static void ui_screen(int s) { which = s; }
static char drawn[4096];
static void ui_clear(void)
{
	if (which == UI_BOTTOM)
		memset(screen, 0, sizeof(screen));
	else
		drawn[0] = 0;
}
static void ui_fill(float x0, float y0, float x1, float y1, u32 c)
{
	if (which != UI_BOTTOM)
		return;
	assert(x0 >= 0 && y0 >= 0 && x1 <= UI_W && y1 <= UI_H);
	for (int y = (int)y0; y < (int)y1; y++)
		for (int x = (int)x0; x < (int)x1; x++)
			screen[y][x] = (uint8_t)(c >> 24);
}
static float ui_print(float x, float y, const char *s, u32 c)
{
	(void)y; (void)c;
	assert(x + 8 * strlen(s) <= UI_W);
	strcat(strcat(drawn, s), "\n");
	return x;
}
static float ui_print_small(float x, float y, const char *s, u32 c)
{ (void)y; (void)c; strcat(strcat(drawn, s), "\n"); return x; }
static float ui_small_width(const char *s) { return 6.0f * (float)strlen(s); }
static void ui_print_spaced(float x, float y, const char *s, float a, float b, u32 c)
{ (void)x; (void)y; (void)s; (void)a; (void)b; (void)c; }
static void fit_small(char *s, size_t n, float w)
{ (void)n; if (ui_small_width(s) > w) s[(int)(w / 6)] = 0; }
static void ui_show(int on) { (void)on; }
static void ui_render(void) {}
static void ui_render_top(int *t) { (void)t; }
static void backdrop(const char *t, const char *c) { (void)t; (void)c; ui_screen(UI_BOTTOM); ui_clear(); }
static void pol_gradient(int a, int b, int c, int d, u32 e, u32 f)
{ (void)a; (void)b; (void)c; (void)d; (void)e; (void)f; }
static void pol_frame(int a, int b, int c, int d) { (void)a; (void)b; (void)c; (void)d; }
static void fox_seal(int m) { (void)m; }
static void fox_star(int a, int b, int c, u32 d) { (void)a; (void)b; (void)c; (void)d; }
static void title_pose(void) {}
static void title_scene(void) {}
static void audio_music(int m) { (void)m; }
static void new_row(int i, struct row *r) { (void)i; (void)r; }
static void new_change(int i, int by) { (void)i; (void)by; }
static int type_name(char *s, size_t n) { (void)s; (void)n; return 0; }
static int type_text(const char *h, char *s, size_t n) { (void)h; (void)s; (void)n; return 0; }
static const char *job_name(u8 j) { (void)j; return "WAR"; }
static void log_line(const char *f, ...) { (void)f; }
static void lost(const char *why) { (void)why; }
static int net_ready(void) { return 1; }
static int net_server(int *s, const struct net_settings *n) { (void)s; (void)n; return 0; }
static void xi_tls_pin(const char *p) { (void)p; }
static int xi_signin(void *l, const char *u, const char *p, char *e, size_t n)
{ (void)l; (void)u; (void)p; (void)e; (void)n; return 0; }
static int net_enter(void *l, void *z, void *h, int k, char *e, size_t n)
{ (void)l; (void)z; (void)h; (void)k; (void)e; (void)n; return 0; }
#define C3D_FRAME_SYNCDRAW 0
#define C3D_CLEAR_ALL 0
#define C3D_FrameBegin(f) ((void)0)
#define C3D_RenderTargetClear(t, a, b, c) ((void)(t))
#define C3D_FrameEnd(f) ((void)0)
typedef int Thread;
#define CUR_THREAD_HANDLE 0
#define U64_MAX UINT64_MAX
#define R_FAILED(r) ((r) < 0)
#define svcGetThreadPriority(p, h) ((void)(p))
#define threadCreate(f, a, s, p, c, d) ((f)(a), 1)
#define threadJoin(t, w) ((void)(t))
#define threadFree(t) ((void)(t))
#define gspWaitForVBlank() ((void)0)
static int PS_GenerateRandomBytes(void *p, size_t n) { memset(p, 1, n); return 0; }
typedef struct { u32 px, py; } touchPosition;
static void hidTouchRead(touchPosition *t) { t->px = t->py = 0; }
static int page_row_at(u32 x, u32 y, int n, int top) { (void)x; (void)y; (void)n; (void)top; return -1; }

/* ---- the console: its files open on no other one ---- */
static char console = 'A';
static int card_full;
static int account_save(const char *path, const char *user, const char *password)
{
	FILE *f = card_full ? NULL : fopen(path, "wb");
	return f && fprintf(f, "%c %s %s", console, user, password) > 0 && !fclose(f);
}
static int account_load(const char *path, char *user, size_t un, char *password, size_t pn)
{
	char by = 0, u[128] = "", p[128] = "";
	FILE *f = fopen(path, "rb");
	int n = f ? fscanf(f, "%c %127s %127s", &by, u, p) : 0;
	if (f)
		fclose(f);
	if (n != 3 || by != console)
		return 0;
	snprintf(user, un, "%s", u);
	snprintf(password, pn, "%s", p);
	return 1;
}

/* ---- the player: keys in order, then START ---- */
static const char *keys, *typed, *photo;
static char photo_taken[128];
typedef int SwkbdState;
enum { SWKBD_TYPE_NORMAL, SWKBD_BUTTON_CONFIRM };
#define swkbdInit(k, t, b, n) ((void)(k), most = (n))
#define swkbdSetHintText(k, h) ((void)(k))
static int most;
static int swkbdInputText(SwkbdState *k, char *out, size_t n)
{
	(void)k;
	if (!typed)
		return -1;
	assert((int)strlen(typed) <= most && strlen(typed) < n);
	strcpy(out, typed);
	return SWKBD_BUTTON_CONFIRM;
}
static int qr_scan(char *out, size_t n)
{
	if (!photo)
		return 0;
	snprintf(out, n, "%s", photo);
	return 1;
}
static void take_photo(void);
static u32 key(void)
{
	switch (*keys ? *keys++ : 'S') {
	case 'A': return KEY_A;
	case 'B': return KEY_B;
	case 'd': return KEY_DDOWN;
	case 'P': take_photo(); return 0;
	default: return KEY_START;
	}
}
static int aptMainLoop(void) { return 1; }
static void hidScanInput(void) {}
static u32 hidKeysDown(void) { return key(); }
static u32 keys_down(void) { return key(); }
static void list_move(u32 down, int n, int rows, int *at, int *top)
{ (void)rows; (void)top; if (down & KEY_DDOWN) *at = (*at + 1) % n; }

static char list_text[1024];
static void page_list(const char *title, const char *corner, int n, int at, int top,
		      void (*fill)(int, struct row *), const char *said, const char *hint)
{
	(void)corner; (void)at; (void)top; (void)said; (void)hint;
	assert(n >= 1 && n <= 17);
	snprintf(list_text, sizeof(list_text), "[%s]\n", title);
	for (int i = 0; i < n; i++) {
		struct row r = { "", "", UI_WHITE };
		fill(i, &r);
		assert(strlen(r.left) + strlen(r.right) < 36);
		strcat(strcat(list_text, r.left), "\n");
	}
}

/* ---- the Hub ---- */
#define OLD "abcdef0123456789abcdef0123456789abcdef0123456789abcdef0123456789"
#define NEW "00000000000000000000000000000000000000000000000000000000000000ff"
static int offline, registered, asked_version;
int fox_post(const char *path, const char *token, const char *body, char *reply,
	     size_t cap, char *err, size_t errn)
{
	const char *answer = "";
	(void)body;
	if (offline) {
		snprintf(err, errn, "No answer from the Hub");
		return 0;
	}
	if (strstr(path, "version")) {
		asked_version++;
		answer = "{\"ok\":true,\"kit\":\"v0.5.7\"}";
	} else if (strstr(path, "register")) {
		registered++;
		answer = "{\"ok\":true,\"token\":\"" NEW "\"}";
	} else if (token && !strcmp(token, OLD)) {
		answer = "{\"ok\":true,\"characters\":[{\"charid\":12,\"name\":\"Fiore\",\"mode\":0,"
			 "\"race\":8,\"face\":15,\"size\":2,\"job\":6,\"nation\":2,\"dead\":false}]}";
	} else if (token && !strcmp(token, NEW)) {
		answer = "{\"ok\":true,\"characters\":[]}";
	} else {
		snprintf(err, errn, "device_unknown");
		return 0;
	}
	snprintf(reply, cap, "%s", answer);
	return 1;
}

#include "fox_title.inc"

static void take_photo(void)
{
	struct quirc *q = quirc_new();
	struct quirc_code code;
	struct quirc_data data;
	uint8_t *px;
	int w, h;

	assert(q && !quirc_resize(q, UI_W, UI_H));
	px = quirc_begin(q, &w, &h);
	memcpy(px, screen, sizeof(screen));
	quirc_end(q);
	assert(quirc_count(q) == 1);
	quirc_extract(q, 0, &code);
	assert(!quirc_decode(&code, &data));
	snprintf(photo_taken, sizeof(photo_taken), "%s", (char *)data.payload);
	quirc_destroy(q);
}

static void start(const char *k)
{
	memset(&fox, 0, sizeof(fox));
	keys = k;
	assert(fox_title() == -1);
}

static int on_card(const char *path, const char *part)
{
	char text[256] = "";
	FILE *f = fopen(path, "rb");
	if (!f)
		return 0;
	text[fread(text, 1, sizeof(text) - 1, f)] = 0;
	fclose(f);
	return strstr(text, part) != NULL;
}

int main(void)
{
	char code[FOX_BACKUP], own[128];

	/* a linked console: the picture and the text are the same code */
	assert(account_save(FOX_DEVICE, FOX_HOST, OLD));
	start("dddd" "A" "d" "A" "P" "B");
	assert(fox_backup(OLD, code, sizeof(code)));
	assert(!strncmp(photo_taken, FOX_BACKUP_QR, strlen(FOX_BACKUP_QR)));
	assert(fox_restore(photo_taken, own, sizeof(own)) && !strcmp(own, OLD));
	assert(fox_page == FO_HOME && on_card(FOX_DEVICE, OLD));

	/* a new console and an empty card, by camera */
	assert(!remove(FOX_DEVICE));
	console = 'B';
	photo = photo_taken;
	start("ddd" "A" "A");
	assert(fox_page == FO_ROSTER && fox.count == 1 && on_card(FOX_DEVICE, "B " FOX_HOST " " OLD));
	assert(!registered);
	start("");
	assert(fox_page == FO_HOME && fox_linked);

	/* the card moved to another console: the old files are set aside */
	console = 'C';
	assert(account_save(FOX_TRIP ".x", FOX_HOST, "abcdef0123456789abcdef01"));
	console = 'D';
	assert(!rename(FOX_TRIP ".x", FOX_TRIP));
	start("");
	assert(fox_page == FO_LOCKED && fox_unreadable && strstr(list_text, "Restore characters"));
	typed = code;
	start("d" "A" "d" "A");
	assert(fox_page == FO_ROSTER && fox_linked && on_card(FOX_DEVICE, "D " FOX_HOST " " OLD));
	assert(on_card(FOX_DEVICE ".old", "B ") && on_card(FOX_TRIP ".old", "C "));
	start("");
	assert(fox_page == FO_HOME);

	/* nothing on the card changes for a wrong code, a quiet Hub or a full card */
	console = 'E';
	typed = "AAAA-BBBB";
	start("d" "A" "d" "A");
	assert(fox_page == FO_RESTORE && !fox.token[0] && on_card(FOX_DEVICE, "D "));
	typed = code;
	offline = 1;
	start("d" "A" "d" "A");
	assert(fox_page == FO_RESTORE && strstr(fox_note, "Not restored: No answer") && on_card(FOX_DEVICE, "D "));
	offline = 0;
	{
		char unknown[FOX_BACKUP];
		assert(fox_backup("11" NEW, unknown, sizeof(unknown)) == 0);
		memcpy(own, OLD, sizeof(OLD));
		own[0] = 'b';
		assert(fox_backup(own, unknown, sizeof(unknown)));
		typed = unknown;
		start("d" "A" "d" "A");
		assert(strstr(fox_note, "device_unknown") && on_card(FOX_DEVICE, "D ") && !fox.token[0]);
	}
	typed = code;
	card_full = 1;
	start("d" "A" "d" "A" "B" "B");
	assert(!fox_linked && !fox.token[0]);
	assert(on_card(FOX_DEVICE, "D "));
	card_full = 0;

	/* registering still makes one new profile, and says to back it up */
	remove(FOX_DEVICE);
	remove(FOX_TRIP);
	start("dd" "A");
	assert(registered == 1 && fox_page == FO_HOME && strstr(fox_note, "Back up"));
	assert(on_card(FOX_DEVICE, NEW));

	/* the update is said once, and stays by the version */
	fox_told = fox_asked = asked_version = 0;
	start("A" "B");
	assert(asked_version == 1 && fox_page == FO_HOME);
	start("A");
	assert(asked_version == 1 && fox_page == FO_ROSTER && !fox_note[0]);
	fox_told = fox_asked = 0;
	start("A");
	assert(strstr(fox_note, "Update ready: v0.5.7"));
	assert(strstr(drawn, "v0.5.6   Update: v0.5.7"));
	printf("Hub title passed: backup, restore, damaged card, wrong code, no Hub, full card, update notice.\n");
	return 0;
}
