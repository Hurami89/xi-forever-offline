/*
 * Prints the backup code the New 3DS client makes for each key given, and
 * reads each code back, so run_tests.py can hold the Android app's codes
 * against them. Built with 3ds/game/fox_core.c itself and stand-in headers.
 */
#include <stdio.h>
#include <string.h>
#include "fox_core.h"
#include "fox_http.h"
#include "net/json.h"

int fox_post(const char *path, const char *token, const char *body,
	     char *reply, size_t cap, char *err, size_t errn)
{
	(void)path, (void)token, (void)body, (void)reply, (void)cap;
	(void)err, (void)errn;
	return 0;
}

const char *json_find(const char *json, const char *key)
{
	(void)json, (void)key;
	return NULL;
}

int json_true(const char *json, const char *key)
{
	(void)json, (void)key;
	return 0;
}

int json_int(const char *json, const char *key, long long *out)
{
	(void)json, (void)key, (void)out;
	return 0;
}

int json_each(const char *json, const char *key, const char **at, char *obj,
	      size_t cap)
{
	(void)json, (void)key, (void)at, (void)obj, (void)cap;
	return 0;
}

int main(int argc, char **argv)
{
	for (int i = 1; i < argc; i++) {
		char code[FOX_BACKUP], token[65];

		if (!fox_backup(argv[i], code, sizeof(code)) ||
		    !fox_restore(code, token, sizeof(token)) ||
		    strcmp(token, argv[i]))
			return 1;
		printf("%s %s\n", argv[i], code);
	}
	return 0;
}
