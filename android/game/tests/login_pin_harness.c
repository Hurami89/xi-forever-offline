/*
 * Opens one TLS link with the game's own sign-in code (host/signin/
 * lsb_login.c with the overlay's key check, included whole) and writes a
 * line through it. Prints "open", or "refused: " and why. test_login_pin.py
 * builds and runs it against a stand-in server on this machine.
 */
#include <time.h>
#include "lsb_login.c"

/* What the rest of the file asks of the game. The TLS client needs the sleep alone. */
void gamecore_set_session(const uint8_t v[16])
{
	(void)v;
}

void gamecore_set_cmdline(const char *text)
{
	(void)text;
}

int keychain_get(const char *key, char *out, size_t n)
{
	(void)key, (void)out, (void)n;
	return 0;
}

int keychain_set(const char *key, const char *password)
{
	(void)key, (void)password;
	return 0;
}

void keychain_delete(const char *key)
{
	(void)key;
}

int plat_thread_start(void (*fn)(void *), void *arg)
{
	(void)fn, (void)arg;
	return 0;
}

void plat_sleep_ms(uint32_t ms)
{
	struct timespec wait = { ms / 1000, (long)(ms % 1000) * 1000000L };

	nanosleep(&wait, NULL);
}

uint64_t plat_wall_ms(void)
{
	return (uint64_t)time(NULL) * 1000u;
}

void ws2_set_lobby_session(const uint8_t hash[16], uint16_t data_port,
			   uint16_t view_port)
{
	(void)hash, (void)data_port, (void)view_port;
}

void ws2_set_lobby_relay(uint16_t local_port)
{
	(void)local_port;
}

int main(int argc, char **argv)
{
	TlsConn t;
	char err[256] = "";

	if (argc != 2)
		return 2;
	if (!mb_open(&t, 0x7F000001u, (uint16_t)atoi(argv[1]), err,
		     sizeof err)) {
		printf("refused: %s\n", err);
		return 1;
	}
	mb_write(&t, "hello\n", 6);
	mb_close(&t);
	printf("open\n");
	return 0;
}
