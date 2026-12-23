/*
 * The Hub returns compact JSON. Its game ticket is used once in memory.
 * This module is single-owner, called from the title or reconnect worker.
 */
#include <stdio.h>
#include <ctype.h>
#include <string.h>
#include "fox_config.h"
#include "fox_core.h"
#include "fox_http.h"
#include "net/json.h"

#define ROUTE "/3ds/v1/"
#define LETTERS "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"
#define NUMBERS "0123456789"
static char reply[FOX_HTTP_MAX_REPLY + 1];

void fox_clear(void *p, size_t size)
{
	volatile unsigned char *s = p;

	while (size--)
		*s++ = 0;
}

int fox_hex(const char *s, size_t length)
{
	return strlen(s) == length && strspn(s, NUMBERS "abcdef") == length;
}

static int fail(struct fox_state *f, const char *why)
{
	snprintf(f->error, sizeof(f->error), "%s", why);
	return 0;
}

static int complete(const char *s)
{
	char stack[12];
	size_t depth = 0;
	int quoted = 0;

	if (*s != '{')
		return 0;
	for (; *s; s++) {
		if (quoted && *s == '\\' && s[1]) {
			s++;
		} else if (*s == '"') {
			quoted = !quoted;
		} else if (!quoted && (*s == '{' || *s == '[')) {
			if (depth == sizeof(stack))
				return 0;
			stack[depth++] = *s == '{' ? '}' : ']';
		} else if (!quoted && (*s == '}' || *s == ']')) {
			if (!depth || stack[--depth] != *s)
				return 0;
			if (!depth)
				return !s[1];
		}
	}
	return 0;
}

static int same_name(const char *a, const char *b)
{
	while (*a && *b)
		if (tolower((unsigned char)*a++) != tolower((unsigned char)*b++))
			return 0;
	return !*a && !*b;
}

static int ask(struct fox_state *f, const char *route, const char *body)
{
	int first = !strcmp(route, ROUTE "device/register") ||
		    !strcmp(route, ROUTE "version");

	if (!first && !fox_hex(f->token, 64))
		return fail(f, "Set up this system first.");
	f->error[0] = 0;
	if (!fox_post(route, first ? NULL : f->token, body, reply,
		      sizeof(reply), f->error, sizeof(f->error)))
		return 0;
	if (!complete(reply) || !json_true(reply, "ok"))
		return fail(f, "Hub request failed.");
	return 1;
}

/* Never accept a truncated identifier, redirect, or escaped credential. */
static int field(const char *j, const char *key, char *dst, size_t cap)
{
	const char *s = json_find(j, key), *end;
	size_t n;

	if (!s || *s++ != '"' || !(end = strchr(s, '"')))
		return 0;
	n = (size_t)(end - s);
	if (n >= cap || memchr(s, '\\', n))
		return 0;
	memcpy(dst, s, n);
	dst[n] = 0;
	return 1;
}

static int number(const char *j, const char *key, int min, int max)
{
	long long v;

	if (!json_int(j, key, &v) || v < min || v > max)
		return -1;
	return (int)v;
}

static int valid_name(const char *name)
{
	size_t n = strlen(name);

	return n >= 3 && n <= 15 && strspn(name, LETTERS) == n;
}

static int valid_mode(int mode)
{
	return mode >= 0 && mode <= 6 && mode != 5;
}

static int choices(const struct fox_character *c)
{
	return c->job >= 1 && c->job <= 6 && c->race >= 1 && c->race <= 8 &&
	       c->face >= 0 && c->face <= 15 && c->size >= 0 && c->size <= 2 &&
	       c->nation >= 0 && c->nation <= 2;
}

static int parse_character(const char *j, struct fox_character *c)
{
	int id = number(j, "charid", 1, 2147483647);

	if (id < 1 || !field(j, "name", c->name, sizeof(c->name)) ||
	    !valid_name(c->name))
		return 0;
	c->id = (uint32_t)id;
	c->mode = number(j, "mode", 0, 6);
	c->option = (c->mode == 4 && json_true(j, "perma")) ||
		    (c->mode == 6 && json_true(j, "plus"));
	c->dead = json_true(j, "dead");
	c->job = number(j, "job", 1, 255);
	c->race = number(j, "race", 1, 8);
	c->face = number(j, "face", 0, 15);
	c->size = number(j, "size", 0, 2);
	c->nation = number(j, "nation", 0, 2);
	return valid_mode(c->mode) && c->job > 0 && c->race > 0 &&
	       c->face >= 0 && c->size >= 0 && c->nation >= 0;
}

/* No I, L, O or U: those are read as 1, 1, 0 and a mistake. */
static const char base32[] = "0123456789ABCDEFGHJKMNPQRSTVWXYZ";

#define KEY_BYTES 32
#define CODE_BYTES (KEY_BYTES + 3)
#define CODE_CHARS (CODE_BYTES * 8 / 5)

/* CRC-24: finds any one wrong letter, and any two swapped neighbours. */
static uint32_t crc24(const uint8_t *p, size_t n)
{
	uint32_t c = 0xB704CE;

	while (n--) {
		c ^= (uint32_t)*p++ << 16;
		for (int i = 0; i < 8; i++)
			c = c & 0x800000 ? (c << 1 ^ 0x864CFB) & 0xFFFFFF : c << 1;
	}
	return c;
}

int fox_backup(const char *token, char *out, size_t n)
{
	uint8_t key[CODE_BYTES];
	uint32_t crc, bits = 0;
	int have = 0, made = 0;

	if (n < FOX_BACKUP || !fox_hex(token, 2 * KEY_BYTES))
		return 0;
	for (int i = 0; i < KEY_BYTES; i++) {
		int hi = strchr("0123456789abcdef", token[2 * i]) - "0123456789abcdef";
		int lo = strchr("0123456789abcdef", token[2 * i + 1]) - "0123456789abcdef";

		key[i] = (uint8_t)(hi << 4 | lo);
	}
	crc = crc24(key, KEY_BYTES);
	for (int i = 0; i < 3; i++)
		key[KEY_BYTES + i] = (uint8_t)(crc >> (16 - 8 * i));
	for (int i = 0; i < CODE_BYTES; i++) {
		bits = (bits << 8 | key[i]) & 0xFFFF;
		for (have += 8; have >= 5; have -= 5) {
			if (made && made % 4 == 0)
				*out++ = '-';
			*out++ = base32[bits >> (have - 5) & 31];
			made++;
		}
	}
	*out = 0;
	fox_clear(key, sizeof(key));
	return 1;
}

int fox_restore(const char *text, char *token, size_t n)
{
	static const char prefix[] = FOX_BACKUP_QR;
	uint8_t key[CODE_BYTES];
	uint32_t bits = 0;
	size_t at = 0;
	int have = 0, chars = 0, ok = 0;

	if (n < 2 * KEY_BYTES + 1)
		return 0;
	token[0] = 0;
	while (prefix[at] && toupper((unsigned char)text[at]) == prefix[at])
		at++;
	if (!prefix[at])
		text += at;
	at = 0;
	for (; *text; text++) {
		int c = toupper((unsigned char)*text);
		const char *digit;

		if (c == ' ' || c == '-' || c == '\r' || c == '\n')
			continue;
		if (c == 'O')
			c = '0';
		if (c == 'I' || c == 'L')
			c = '1';
		digit = strchr(base32, c);
		if (!digit || chars++ == CODE_CHARS)
			goto done;
		bits = (bits << 5 | (uint32_t)(digit - base32)) & 0xFFFF;
		have += 5;
		if (have >= 8) {
			have -= 8;
			key[at++] = (uint8_t)(bits >> have);
		}
	}
	if (chars != CODE_CHARS ||
	    crc24(key, KEY_BYTES) != ((uint32_t)key[KEY_BYTES] << 16 |
				      (uint32_t)key[KEY_BYTES + 1] << 8 |
				      key[KEY_BYTES + 2]))
		goto done;
	for (int i = 0; i < KEY_BYTES; i++)
		snprintf(token + 2 * i, 3, "%02x", key[i]);
	ok = 1;
done:
	fox_clear(key, sizeof(key));
	return ok;
}

int fox_register(struct fox_state *f)
{
	char token[65] = { 0 };
	int ok;

	if (f->token[0])
		return fail(f, "This system is already linked.");
	ok = ask(f, ROUTE "device/register", "{}") &&
	     field(reply, "token", token, sizeof(token)) && fox_hex(token, 64);
	if (ok)
		memcpy(f->token, token, sizeof(token));
	else if (!f->error[0])
		fail(f, "Invalid registration.");
	fox_clear(token, sizeof(token));
	fox_clear(reply, sizeof(reply));
	return ok;
}

int fox_list(struct fox_state *f)
{
	const char *at = NULL, *end;
	char obj[512];
	int n = 0;

	f->count = 0;
	if (!ask(f, ROUTE "resident/list", "{}"))
		return 0;
	end = json_find(reply, "characters");
	if (!end || *end++ != '[')
		return fail(f, "Invalid roster.");
	while (json_each(reply, "characters", &at, obj, sizeof(obj))) {
		if (n >= 16 || !parse_character(obj, &f->roster[n]))
			return fail(f, "Invalid character.");
		end = at;
		n++;
	}
	if (*end != ']')
		return fail(f, "Incomplete roster.");
	f->count = n;
	return 1;
}

int fox_create(struct fox_state *f, const struct fox_character *c,
	       const char *request)
{
	char body[320], fields[160];
	struct fox_character made;
	const char *j;

	if (!fox_hex(request, 32) || !valid_name(c->name))
		return fail(f, "Use 3 to 15 letters for the name.");
	if (!valid_mode(c->mode) || (c->mode != 4 && !choices(c)) ||
	    (c->option && c->mode != 4 && c->mode != 6))
		return fail(f, "Invalid character choices.");
	if (c->mode == 4) {
		snprintf(fields, sizeof(fields), "\"perma\":%s",
			 c->option ? "true" : "false");
	} else {
		snprintf(fields, sizeof(fields),
			 "\"race\":%d,\"face\":%d,\"size\":%d,"
			 "\"job\":%d,\"nation\":%d%s",
			 c->race, c->face, c->size, c->job, c->nation,
			 c->option ? ",\"plus\":true" : "");
	}
	snprintf(body, sizeof(body),
		 "{\"requestId\":\"%s\",\"name\":\"%s\",\"mode\":%d,%s}",
		 request, c->name, c->mode, fields);
	if (!ask(f, ROUTE "resident/create", body))
		return 0;
	j = json_find(reply, "character");
	if (!j || !parse_character(j, &made) || made.mode != c->mode ||
	    made.option != c->option || !same_name(c->name, made.name))
		return fail(f, "Check your roster before retrying.");
	return 1;
}

static int read_visit(struct fox_state *f)
{
	char trip[25], state[12];
	struct fox_character guest = { 0 };
	int id = number(reply, "charid", 0, 2147483647);

	if (!field(reply, "visitId", trip, sizeof(trip)) || !fox_hex(trip, 24) ||
	    (f->visit[0] && strcmp(f->visit, trip)) ||
	    !field(reply, "state", state, sizeof(state)) ||
	    (strcmp(state, "active") && strcmp(state, "gone") &&
	     strcmp(state, "left")) || id < 0 ||
	    !field(reply, "name", guest.name, sizeof(guest.name)))
		return fail(f, "Invalid visit.");
	if (!strcmp(state, "active") && (!id || !valid_name(guest.name)))
		return fail(f, "Invalid guest.");
	guest.id = (uint32_t)id;
	f->guest = guest;
	memcpy(f->visit, trip, sizeof(trip));
	snprintf(f->state, sizeof(f->state), "%s", state);
	f->online = json_true(reply, "online");
	return 1;
}

int fox_link(struct fox_state *f, const char *code)
{
	char body[32];
	int ok;

	if (f->visit[0])
		return fail(f, "Finish this visit first.");
	if (strlen(code) != 12 || strspn(code, NUMBERS "ABCDEF") != 12)
		return fail(f, "Enter 12 digits or letters A to F.");
	snprintf(body, sizeof(body), "{\"code\":\"%s\"}", code);
	ok = ask(f, ROUTE "visit/claim", body) && read_visit(f);
	fox_clear(body, sizeof(body));
	return ok;
}

static int trip_action(struct fox_state *f, const char *path)
{
	char body[64];

	if (!fox_hex(f->visit, 24))
		return fail(f, "No linked visit.");
	snprintf(body, sizeof(body), "{\"visitId\":\"%s\"}", f->visit);
	return ask(f, path, body) && read_visit(f);
}

int fox_status(struct fox_state *f, int send_home)
{
	if (send_home && f->online)
		return fail(f, "Log out and refresh first.");
	return trip_action(f, send_home ? ROUTE "visit/return" :
					 ROUTE "visit/status");
}

int fox_squad(struct fox_state *f, uint32_t id)
{
	char body[80], obj[1024];
	const char *at = NULL, *end;
	int n = 0;

	f->nmates = 0;
	snprintf(body, sizeof(body), "{\"charid\":%lu,\"do\":\"squad\"}",
		 (unsigned long)id);
	if (!ask(f, ROUTE "menu", body))
		return 0;
	end = json_find(reply, "mates");
	if (!end || *end++ != '[')
		return fail(f, "Invalid squad.");
	while (json_each(reply, "mates", &at, obj, sizeof(obj))) {
		if (n >= 18 ||
		    !field(obj, "name", f->mates[n].name, sizeof(f->mates[n].name)))
			return fail(f, "Invalid mate.");
		f->mates[n].level = number(obj, "level", 0, 255);
		f->mates[n].job = number(obj, "mjob", 0, 255);
		if (f->mates[n].level < 0 || f->mates[n].job < 0)
			return fail(f, "Invalid mate stats.");
		n++;
		end = at;
	}
	if (*end != ']')
		return fail(f, "Incomplete squad.");
	f->nmates = n;
	return 1;
}

int fox_news(struct fox_state *f)
{
	int ok = ask(f, ROUTE "version", "{}") &&
		 field(reply, "kit", f->latest, sizeof(f->latest)) &&
		 strspn(f->latest, LETTERS NUMBERS ".-") == strlen(f->latest);

	if (!ok)
		f->latest[0] = 0;
	f->error[0] = 0;
	return ok;
}

/* Only between release numbers such as v0.5.6: a test build has none. */
int fox_newer(const char *theirs, const char *mine)
{
	int a[3], b[3], used = 0, end = 0;

	if (sscanf(theirs, "v%4d.%4d.%4d%n", &a[0], &a[1], &a[2], &used) != 3 ||
	    theirs[used] ||
	    sscanf(mine, "v%4d.%4d.%4d%n", &b[0], &b[1], &b[2], &end) != 3 ||
	    mine[end])
		return 0;
	for (int i = 0; i < 3; i++)
		if (a[i] != b[i])
			return a[i] > b[i];
	return 0;
}

/* XIFO can read this offline. Project exactly these display fields. */
int fox_snapshot(const struct fox_state *f, const struct fox_character *c,
		 char *out, size_t n)
{
	int used;

	if (!valid_name(c->name) || !valid_mode(c->mode) || c->job < 1 ||
	    c->job > 22 || f->nmates < 0 || f->nmates > 18)
		return 0;
	used = snprintf(out, n, "XIFO1\n%s|%d|%d|%d|%d\n", c->name, c->job,
			c->mode, !!c->option, !!c->dead);
	if (used < 0 || (size_t)used >= n)
		return 0;
	for (int i = 0; i < f->nmates; i++) {
		const struct fox_mate *m = &f->mates[i];
		int count;

		if (!valid_name(m->name) || m->job < 1 || m->job > 22 ||
		    m->level < 0 || m->level > 99)
			return 0;
		count = snprintf(out + used, n - (size_t)used, "%s|%d|%d\n",
				 m->name, m->job, m->level);
		if (count < 0 || (size_t)count >= n - (size_t)used)
			return 0;
		used += count;
	}
	return used;
}

int fox_play(struct fox_state *f, uint32_t id, int guest, struct fox_game *out)
{
	char body[64], host[128], pin[64];
	const char *j;
	int ok = 0;

	fox_clear(out, sizeof(*out));
	if (!id)
		return fail(f, "Select a character.");
	for (int i = 0; !guest && i < f->count; i++)
		if (f->roster[i].id == id && f->roster[i].dead)
			return fail(f, "Character has fallen.");
	if (guest) {
		if (!trip_action(f, ROUTE "visit/play"))
			goto done;
		if (f->guest.id != id || strcmp(f->state, "active") || f->online)
			goto done;
	} else {
		snprintf(body, sizeof(body), "{\"charid\":%lu}", (unsigned long)id);
		if (!ask(f, ROUTE "resident/play", body))
			goto done;
	}
	j = json_find(reply, "game");
	ok = j && *j == '{' &&
	     field(j, "address", host, sizeof(host)) && !strcmp(host, FOX_HOST) &&
	     field(j, "fingerprint", pin, sizeof(pin)) && !strcmp(pin, FOX_PIN) &&
	     field(j, "login", out->login, sizeof(out->login)) &&
	     field(j, "password", out->password, sizeof(out->password)) &&
	     strlen(out->login) == (guest ? 12u : 16u) &&
	     strspn(out->login, LETTERS NUMBERS) == strlen(out->login) &&
	     strlen(out->password) == 16 &&
	     strspn(out->password, LETTERS NUMBERS) == 16;
done:
	fox_clear(reply, sizeof(reply));
	if (!ok) {
		fox_clear(out, sizeof(*out));
		if (!f->error[0])
			fail(f, "Hub ticket refused. Refresh first.");
	}
	return ok;
}
