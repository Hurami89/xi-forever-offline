/* All network responses are local fixtures. Link with the real upstream json.c. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "fox_config.h"
#include "fox_core.h"
#include "fox_http.h"

#define TOKEN "abcdef0123456789abcdef0123456789abcdef0123456789abcdef0123456789"
#define REQUEST "0123456789abcdef0123456789abcdef"
#define TRIP "abcdef0123456789abcdef01"
#define PASS "0123456789abcdef"
#define LOGIN "ds00000000000001"
#define VISITOR "guest1234567"
#define OK "{\"ok\":true,"
#define EMPTY "{\"ok\":true}"
#define TRIP_BODY "{\"visitId\":\"" TRIP "\"}"
#define ACTIVE "\"visitId\":\"" TRIP "\",\"state\":\"active\",\"name\":\"Fiore\",\"charid\":12,"
#define GAME(host, pin, user, pass) "\"game\":{\"address\":\"" host "\",\"fingerprint\":\"" pin \
    "\",\"login\":\"" user "\",\"password\":\"" pass "\"}"
#define TICKET(user) GAME(FOX_HOST, FOX_PIN, user, PASS)
#define ROW(id, name, mode, dead) "{\"charid\":" id ",\"name\":\"" name "\",\"mode\":" mode \
    ",\"race\":8,\"face\":15,\"size\":2,\"job\":6,\"nation\":2,\"dead\":" dead ",\"perma\":false,\"plus\":false}"
#define FIORE ROW("12", "Fiore", "0", "false")
#define FALLEN ROW("13", "Mari", "3", "true")
#define LIST(rows) OK "\"slots\":16,\"characters\":[" rows "]}"
#define MATE "{\"name\":\"Nia\",\"mjob\":4,\"level\":19,\"slot\":1}"
#define MENU_BODY "{\"charid\":12,\"do\":\"squad\"}"
#define SELECT_BODY "{\"charid\":12}"

static unsigned checks, calls;
static const char *expected_path, *expected_body, *response;
static char request_body[FOX_HTTP_MAX_BODY + 1];

#define CHECK(expr) do { \
    ++checks; \
    if (!(expr)) { \
        fprintf(stderr, "client.c:%d failed %s\n", __LINE__, #expr); \
        exit(EXIT_FAILURE); \
    } \
} while (0)

static void expect(const char *route, const char *body, const char *answer)
{
    CHECK(expected_path == NULL);
    expected_path = route;
    expected_body = body;
    response = answer;
}

int fox_post(const char *path, const char *token, const char *body,
             char *reply, size_t cap, char *err, size_t errn)
{
    const char *base = "/3ds/v1/";
    CHECK(expected_path != NULL);
    CHECK(!strncmp(path, base, strlen(base)));
    CHECK(!strcmp(path + strlen(base), expected_path));
    if (!strcmp(expected_path, "device/register") || !strcmp(expected_path, "version"))
        CHECK(!token || !*token);
    else
        CHECK(token && !strcmp(token, TOKEN));
    CHECK(!expected_body || !strcmp(body, expected_body));
    CHECK(strlen(body) < sizeof(request_body));
    memcpy(request_body, body, strlen(body) + 1);
    ++calls;
    expected_path = NULL;
    if (!response) {
        snprintf(err, errn, "%s", "offline");
        reply[0] = 0;
        return 0;
    }
    CHECK(strlen(response) < cap);
    memcpy(reply, response, strlen(response) + 1);
    return 1;
}

static void registration(struct fox_state *f)
{
    CHECK(fox_hex(TOKEN, 64));
    CHECK(!fox_hex("abcD", 4));
    CHECK(!fox_hex("a3", 3));
    CHECK(!fox_list(f));
    CHECK(!fox_link(f, "ABCDEFFEDCBA"));
    expect("device/register", "{}", OK "\"token\":\"" TOKEN "x\"}");
    CHECK(!fox_register(f) && !f->token[0]);
    expect("device/register", "{}", OK "\"token\":\"abcd\"}");
    CHECK(!fox_register(f) && !f->token[0]);
    expect("device/register", "{}", OK "\"token\":\"" TOKEN "\"}");
    CHECK(fox_register(f) && !strcmp(f->token, TOKEN));
    CHECK(!fox_register(f));
}

static void creation(struct fox_state *f)
{
    const int modes[] = {0, 1, 2, 3, 4, 4, 6, 6};
    struct fox_character c = {0};
    char body[384], answer[512];
    size_t i;
    strcpy(c.name, "Fiore");
    c.job = 6; c.size = 2; c.race = 8; c.nation = 2; c.face = 15;
    for (i = 0; i < sizeof(modes) / sizeof(modes[0]); ++i) {
        c.mode = modes[i];
        c.option = (i == 5 || i == 7);
        snprintf(answer, sizeof(answer), OK "\"character\":{\"charid\":12,\"name\":\"Fiore\","
                 "\"race\":8,\"face\":15,\"size\":2,\"job\":6,\"nation\":2,\"mode\":%d,"
                 "\"perma\":%s,\"plus\":%s,\"dead\":false}}", c.mode,
                 c.mode == 4 && c.option ? "true" : "false", c.mode == 6 && c.option ? "true" : "false");
        if (c.mode == 4)
            snprintf(body, sizeof(body), "{\"requestId\":\"" REQUEST "\",\"name\":\"Fiore\","
                     "\"mode\":4,\"perma\":%s}", c.option ? "true" : "false");
        else
            snprintf(body, sizeof(body), "{\"requestId\":\"" REQUEST "\",\"name\":\"Fiore\","
                     "\"mode\":%d,\"race\":8,\"face\":15,\"size\":2,\"job\":6,\"nation\":2%s}",
                     c.mode, c.option ? ",\"plus\":true" : "");
        expect("resident/create", body, answer);
        CHECK(fox_create(f, &c, REQUEST));
    }
    c.mode = 3;
    CHECK(!fox_create(f, &c, REQUEST)); /* option on a mode that has none */
    c.option = 0;
    c.mode = 5;
    CHECK(!fox_create(f, &c, REQUEST));
    c.mode = 0;
    c.job = 7;
    CHECK(!fox_create(f, &c, REQUEST));
    c.job = 1; c.race = 9;
    CHECK(!fox_create(f, &c, REQUEST));
    c.race = 1;
    CHECK(!fox_create(f, &c, "short"));
    strcpy(c.name, "Fi\"ore");
    CHECK(!fox_create(f, &c, REQUEST));
    strcpy(c.name, "Fiore");
    expect("resident/create", NULL, OK "\"character\":" FALLEN "}");
    CHECK(!fox_create(f, &c, REQUEST));
    expect("resident/create", NULL, OK "\"character\":" ROW("12","Other","0","false") "}");
    CHECK(!fox_create(f, &c, REQUEST));
    expect("resident/create", NULL, "{\"ok\":false,\"code\":\"no_slots\"}");
    CHECK(!fox_create(f, &c, REQUEST));
}

static void fill_array(char *text, const char *key, const char *row, int n)
{
    int i;
    sprintf(text, OK "\"%s\":[", key);
    for (i = 0; i < n; ++i) {
        if (i)
            strcat(text, ",");
        strcat(text, row);
    }
    strcat(text, "]}");
}

static void empty_ticket(const struct fox_game *ticket)
{
    struct fox_game cleared;
    memset(&cleared, 0, sizeof(cleared));
    CHECK(!memcmp(ticket, &cleared, sizeof(cleared)));
}

static void roster(struct fox_state *f)
{
    struct fox_game game;
    char text[FOX_HTTP_MAX_REPLY + 1];
    const char *invalid[] = {
        "[]", EMPTY, "{\"ok\":false,\"characters\":[]}", OK "\"characters\":[" FIORE,
        LIST(ROW("0","Fiore","0","false")), LIST(ROW("12","Fiore","5","false")),
        LIST(ROW("12","Fiore!","2","false")), LIST(ROW("12","Fiore","7","false")),
        OK "\"characters\":[]", LIST("{\"name\":\"Nia\"}")
    };
    size_t i;
    expect("resident/list", "{}", LIST(""));
    CHECK(fox_list(f) && f->count == 0);
    for (i = 0; i < sizeof(invalid) / sizeof(invalid[0]); ++i) {
        expect("resident/list", "{}", invalid[i]);
        CHECK(!fox_list(f) && f->count == 0);
    }
    fill_array(text, "characters", FIORE, 17);
    expect("resident/list", "{}", text);
    CHECK(!fox_list(f) && f->count == 0);
    expect("resident/list", "{}", LIST(FIORE "," FALLEN));
    CHECK(fox_list(f) && f->count == 2);
    CHECK(f->roster[0].id == 12 && !f->roster[0].dead && f->roster[0].race == 8);
    CHECK(f->roster[1].id == 13 && f->roster[1].dead && f->roster[1].mode == 3);
    memset(&game, 'z', sizeof(game));
    CHECK(!fox_play(f, 13, 0, &game));
    empty_ticket(&game);
}

static void tickets(struct fox_state *f)
{
    struct fox_game game;
    const char *invalid[] = {
        NULL, "[]", EMPTY, OK TICKET(LOGIN),
        OK GAME("other.test",FOX_PIN,LOGIN,PASS) "}",
        OK GAME(FOX_HOST,"SHA256:wrong",LOGIN,PASS) "}",
        OK GAME(FOX_HOST,FOX_PIN,LOGIN "a",PASS) "}",
        OK GAME(FOX_HOST,FOX_PIN,VISITOR,PASS) "}",
        OK GAME(FOX_HOST,FOX_PIN,LOGIN,PASS "7") "}",
        OK GAME(FOX_HOST,FOX_PIN,LOGIN,"invalid\\u0021") "}",
        OK GAME(FOX_HOST,FOX_PIN,LOGIN,"a123456789abcde!") "}",
        "{\"ok\":false," TICKET(LOGIN) "}"
    };
    size_t i;
    CHECK(!fox_play(f, 0, 0, &game));
    empty_ticket(&game);
    for (i = 0; i < sizeof(invalid) / sizeof(invalid[0]); ++i) {
        memset(&game, 'z', sizeof(game));
        expect("resident/play", SELECT_BODY, invalid[i]);
        CHECK(!fox_play(f, 12, 0, &game));
        empty_ticket(&game);
    }
    expect("resident/play", SELECT_BODY, OK TICKET(LOGIN) "}");
    CHECK(fox_play(f, 12, 0, &game));
    CHECK(!strcmp(game.login, LOGIN) && !strcmp(game.password, PASS));
    fox_clear(&game, sizeof(game));
    empty_ticket(&game);
}

static void visits(struct fox_state *f)
{
    struct fox_game game;
    CHECK(!fox_link(f, "abcdef123456"));
    CHECK(!fox_link(f, "ABCD"));
    CHECK(!fox_status(f, 0));
    expect("visit/claim", "{\"code\":\"ABCDEF123456\"}", OK ACTIVE "\"online\":false}");
    CHECK(fox_link(f, "ABCDEF123456"));
    CHECK(!strcmp(f->visit, TRIP) && f->guest.id == 12);
    CHECK(!fox_link(f, "ABCDEF123456"));
    expect("visit/status", TRIP_BODY, OK "\"visitId\":\"000000000000000000000000\","
           "\"state\":\"active\",\"name\":\"Fiore\",\"charid\":12,\"online\":false}");
    CHECK(!fox_status(f, 0) && !strcmp(f->visit, TRIP));
    expect("visit/play", TRIP_BODY, OK ACTIVE "\"online\":true," TICKET(VISITOR) "}");
    CHECK(!fox_play(f, 12, 1, &game));
    empty_ticket(&game);
    CHECK(!fox_status(f, 1));
    expect("visit/status", TRIP_BODY, OK ACTIVE "\"online\":false}");
    CHECK(fox_status(f, 0) && !f->online);
    expect("visit/play", TRIP_BODY, OK ACTIVE "\"online\":false," TICKET(VISITOR) "}");
    CHECK(fox_play(f, 12, 1, &game) && !strcmp(game.login, VISITOR));
    expect("visit/return", TRIP_BODY, OK "\"visitId\":\"" TRIP "\",\"state\":\"gone\","
           "\"name\":\"\",\"charid\":0,\"online\":false}");
    CHECK(fox_status(f, 1) && !strcmp(f->state, "gone"));
}

static void squad(struct fox_state *f)
{
    char text[FOX_HTTP_MAX_REPLY + 1];
    fill_array(text, "mates", MATE, 18);
    expect("menu", MENU_BODY, text);
    CHECK(fox_squad(f, 12) && f->nmates == 18);
    CHECK(f->mates[17].level == 19 && f->mates[0].job == 4);
    {
        struct fox_character c = {.id=713801, .name="Testa", .job=2, .mode=6, .option=1};
        char snapshot[768];
        int n=fox_snapshot(f, &c, snapshot, sizeof(snapshot));
        const char *prefix = "XIFO1\nTesta|2|6|1|0\n";
        CHECK(n > 0 && (size_t)n == strlen(prefix) + 18 * strlen("Nia|4|19\n"));
        CHECK(strncmp(snapshot, prefix, strlen(prefix)) == 0);
        CHECK(strstr(snapshot, "713801") == NULL && strstr(snapshot, f->token) == NULL);
        CHECK(fox_snapshot(f,&c,snapshot,10) == 0);
        f->mates[12].name[1]='|';
        CHECK(fox_snapshot(f,&c,snapshot,sizeof(snapshot)) == 0);
    }
    fill_array(text, "mates", MATE, 19);
    expect("menu", MENU_BODY, text);
    CHECK(!fox_squad(f, 12) && f->nmates == 0);
    expect("menu", MENU_BODY, OK "\"mates\":[{\"name\":\"Nia\",\"level\":-1}]}");
    CHECK(!fox_squad(f, 12) && f->nmates == 0);
    expect("menu", MENU_BODY, OK "\"mates\":[]}");
    CHECK(fox_squad(f, 12) && f->nmates == 0);
}

static void backups(void)
{
    char code[FOX_BACKUP], back[65], text[128];
    size_t i;
    CHECK(!fox_backup("abcd", code, sizeof(code)));
    CHECK(!fox_backup(TOKEN, code, sizeof(code) - 1));
    CHECK(fox_backup(TOKEN, code, sizeof(code)));
    CHECK(strlen(code) == FOX_BACKUP - 1 && code[4] == '-' && code[64] == '-');
    CHECK(strspn(code, "0123456789ABCDEFGHJKMNPQRSTVWXYZ-") == strlen(code));
    CHECK(fox_restore(code, back, sizeof(back)) && !strcmp(back, TOKEN));
    CHECK(!fox_restore(code, back, sizeof(back) - 1));
    /* as typed by hand: small letters, spaces, O for 0 and l for 1 */
    for (i = 0; code[i]; ++i)
        text[i] = code[i] == '-' ? ' ' : code[i] == '0' ? 'o' : code[i] == '1' ? 'l' :
                  (char)(code[i] >= 'A' ? code[i] + 32 : code[i]);
    text[i] = 0;
    CHECK(fox_restore(text, back, sizeof(back)) && !strcmp(back, TOKEN));
    snprintf(text, sizeof(text), "%s%s", FOX_BACKUP_QR, code);
    CHECK(fox_restore(text, back, sizeof(back)) && !strcmp(back, TOKEN));
    /* one wrong letter or two swapped ones anywhere is noticed */
    for (i = 0; code[i]; ++i) {
        if (code[i] == '-')
            continue;
        strcpy(text, code);
        text[i] = text[i] == '7' ? '8' : '7';
        CHECK(!fox_restore(text, back, sizeof(back)) && !back[0]);
        if (code[i + 1] && code[i + 1] != '-' && code[i + 1] != code[i]) {
            strcpy(text, code);
            text[i] = code[i + 1];
            text[i + 1] = code[i];
            CHECK(!fox_restore(text, back, sizeof(back)));
        }
    }
    snprintf(text, sizeof(text), "%sA", code);
    CHECK(!fox_restore(text, back, sizeof(back)));
    code[FOX_BACKUP - 2] = 0;
    CHECK(!fox_restore(code, back, sizeof(back)));
    CHECK(!fox_restore("", back, sizeof(back)));
    CHECK(!fox_restore("XIFOHUB:", back, sizeof(back)));
    CHECK(!fox_restore("https://example.invalid/u", back, sizeof(back)));
}

static void news(struct fox_state *f)
{
    expect("version", "{}", OK "\"kit\":\"v0.5.10\"}");
    CHECK(fox_news(f) && !strcmp(f->latest, "v0.5.10"));
    /* a Hub without the answer, or a strange one, is quiet */
    expect("version", "{}", NULL);
    CHECK(!fox_news(f) && !f->latest[0] && !f->error[0]);
    expect("version", "{}", OK "\"kit\":\"v1 <b>\"}");
    CHECK(!fox_news(f) && !f->latest[0]);
    CHECK(fox_newer("v0.5.10", "v0.5.9") && fox_newer("v1.0.0", "v0.9.9"));
    CHECK(!fox_newer("v0.5.6", "v0.5.6") && !fox_newer("v0.5.6", "v0.5.7"));
    CHECK(!fox_newer("dev", "v0.5.6") && !fox_newer("v0.5.6", "dev"));
    CHECK(!fox_newer("v0.5.6x", "v0.5.5") && !fox_newer("", "v0.5.6"));
}

int main(void)
{
    struct fox_state f = {0};
    backups();
    news(&f);
    registration(&f);
    creation(&f);
    roster(&f);
    tickets(&f);
    squad(&f);
    visits(&f);
    CHECK(expected_path == NULL);
    fox_clear(&f, sizeof(f));
    printf("Hub client passed %u checks with %u local responses.\n", checks, calls);
    return 0;
}
