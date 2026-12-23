/* Hub API shared by the native title, reconnect and the host tests. */
#pragma once
#include <stddef.h>
#include <stdint.h>

struct fox_character {
	uint32_t id;
	char name[17];
	int mode, job, race, face, size, nation, option, dead;
};

struct fox_mate {
	char name[32];
	int level, job;
};

struct fox_state {
	char token[65], visit[25], state[12], error[96];
	struct fox_character roster[16], guest;
	struct fox_mate mates[18];
	int count, nmates, online;
	char latest[24]; /* the newest release, when the Hub says it */
};

struct fox_game {
	char login[17], password[17];
};

/* A backup code: 14 groups of four with dashes, and its end. */
#define FOX_BACKUP 70

void fox_clear(void *p, size_t size);
int fox_hex(const char *s, size_t length);
/* The system's key as letters and digits a person can copy, and back.
 * fox_restore takes spaces, dashes, small letters and the QR's prefix,
 * and refuses a code with a typing mistake in it. */
#define FOX_BACKUP_QR "XIFOHUB:"
int fox_backup(const char *token, char *out, size_t n);
int fox_restore(const char *text, char *token, size_t n);
int fox_register(struct fox_state *f);
int fox_list(struct fox_state *f);
int fox_create(struct fox_state *f, const struct fox_character *c,
	       const char *request);
int fox_link(struct fox_state *f, const char *code);
int fox_status(struct fox_state *f, int send_home);
int fox_squad(struct fox_state *f, uint32_t id);
int fox_snapshot(const struct fox_state *f, const struct fox_character *c,
		 char *out, size_t n);
/* The release the Hub runs. An older Hub does not say, which is no error. */
int fox_news(struct fox_state *f);
int fox_newer(const char *theirs, const char *mine);
int fox_play(struct fox_state *f, uint32_t id, int guest, struct fox_game *out);
