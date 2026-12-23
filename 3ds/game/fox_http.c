/* The Hub's bounded JSON protocol over the existing xinet pinned TLS API. */
#include "fox_http.h"
#include "fox_config.h"
#include "net/xinet.h"
#include "net/xinet_sock.h"

#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define HEADER_LIMIT 4096u
#define CONNECT_MS 8000
#define READ_MS 15000u

static void wipe(void *data, size_t count)
{
	volatile unsigned char *p = (volatile unsigned char *)data;
	while (count--)
		*p++ = 0;
}

static size_t bounded_length(const char *s, size_t limit)
{
	size_t n = 0;
	if (s)
		while (n <= limit && s[n])
			++n;
	return n;
}

static int digit(char c) { return c >= '0' && c <= '9'; }

static int alnum_ascii(char c)
{
	return digit(c) || (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z');
}

static int configured(const char *host, int port, const char *pin)
{
	size_t len = bounded_length(host, 253);
	if (!len || len > 253 || port <= 0 || port > 65535 ||
	    bounded_length(pin, 50) != 50 || strncmp(pin, "SHA256:", 7))
		return 0;
	for (; *host; ++host)
		if (!alnum_ascii(*host) && *host != '.' && *host != '-')
			return 0;
	/* xinet takes an unpadded SPKI pin. Never invoke its unpinned mode. */
	for (pin += 7; *pin; ++pin)
		if (!alnum_ascii(*pin) && *pin != '/' && *pin != '+')
			return 0;
	return 1;
}

static int valid_route(const char *path, const char *token)
{
	size_t n = bounded_length(path, 160);
	const char *p;
	if (n <= 8 || n > 160 || strncmp(path, "/3ds/v1/", 8) || strstr(path, "//"))
		return 0;
	for (p = path; *p; ++p)
		if (!alnum_ascii(*p) && *p != '/' && *p != '_' && *p != '-')
			return 0;
	/* the only two a system asks before it has a key */
	if (!strcmp(path, "/3ds/v1/device/register") ||
	    !strcmp(path, "/3ds/v1/version"))
		return !token || !*token;
	if (bounded_length(token, 64) != 64)
		return 0;
	for (p = token; *p; ++p)
		if (!digit(*p) && (*p < 'a' || *p > 'f'))
			return 0;
	return 1;
}

/* Case-insensitive match against a lower-case HTTP token. */
static int matches(const char *s, const char *lower)
{
	while (*s && *lower) {
		char c = *s++;
		if (c >= 'A' && c <= 'Z')
			c = (char)(c + ('a' - 'A'));
		if (c != *lower++)
			return 0;
	}
	return !*s && !*lower;
}

/* Parse only the unencoded, length-delimited responses the Hub emits. */
static int parse_headers(char *h, int *status, size_t *length)
{
	char *end = strstr(h, "\r\n");
	char *reason;
	int have_length = 0;
	if (!end || end - h < 12 ||
	    (strncmp(h, "HTTP/1.0 ", 9) && strncmp(h, "HTTP/1.1 ", 9)) ||
	    !digit(h[9]) || !digit(h[10]) || !digit(h[11]) ||
	    (h + 12 != end && h[12] != ' '))
		return 0;
	for (reason = h + 12; reason < end; ++reason)
		if ((unsigned char)*reason < 32 || *reason == 127)
			return 0;
	*status = (h[9] - '0') * 100 + (h[10] - '0') * 10 + h[11] - '0';
	if (*status < 200 || *status > 599)
		return 0;
	h = end + 2;
	for (;;) {
		char *value, *p;
		end = strstr(h, "\r\n");
		if (!end)
			return 0;
		if (end == h)
			break;
		*end = 0;
		value = strchr(h, ':');
		if (!value || value == h)
			return 0;
		*value++ = 0;
		for (p = h; *p; ++p)
			if (!alnum_ascii(*p) && !strchr("!#$%&'*+-.^_|~\x60", *p))
				return 0;
		while (*value == ' ' || *value == '\t')
			++value;
		for (p = value; *p; ++p)
			if (((unsigned char)*p < 32 && *p != '\t') || *p == 127)
				return 0;
		while (p > value && (p[-1] == ' ' || p[-1] == '\t'))
			*--p = 0;
		if (matches(h, "content-length")) {
			if (have_length || !*value)
				return 0;
			have_length = 1;
			for (; *value; ++value) {
				if (!digit(*value))
					return 0;
				*length = *length * 10 + (size_t)(*value - '0');
				if (*length > FOX_HTTP_MAX_REPLY)
					return 0;
			}
		} else if (matches(h, "transfer-encoding") ||
		           (matches(h, "content-encoding") && !matches(value, "identity"))) {
			return 0;
		}
		h = end + 2;
	}
	return *status == 204 ? *length == 0 : have_length;
}

/* One shared read budget, including all fragmented headers and payloads. */
static long read_some(void *conn, char *dst, size_t size, uint64_t start)
{
	for (;;) {
		uint64_t elapsed = xi_ms() - start;
		long n;
		if (elapsed >= READ_MS)
			return 0;
		n = xi_tls_read(conn, dst, size, (int)(READ_MS - elapsed));
		if (n < 0 || (size_t)n > size)
			return -1;
		if (n)
			return n;
	}
}

/* Only surface the exact, compact error envelope from the Hub. */
static const char *hub_code(char *body)
{
	static const char prefix[] = "{\"ok\":false,\"code\":\"";
	char *code, *p;
	if (strncmp(body, prefix, sizeof(prefix) - 1))
		return NULL;
	code = body + sizeof(prefix) - 1;
	for (p = code; alnum_ascii(*p) || *p == '_'; ++p)
		if (p - code >= 42)
			return NULL;
	if (p == code || strcmp(p, "\"}"))
		return NULL;
	*p = 0;
	return code;
}

int fox_post(const char *path, const char *token, const char *body,
             char *reply, size_t cap, char *err, size_t errn)
{
	char detail[64] = {0};
	char *buf = NULL, *split, *dest = NULL;
	const char *problem = "Invalid request";
	size_t out = bounded_length(body, FOX_HTTP_MAX_BODY);
	size_t used = 0, length = 0, have = 0;
	uint64_t start;
	void *conn = NULL;
	int status = 0, written, success = 0;
	if (err && errn)
		err[0] = 0;
	if (reply && cap)
		reply[0] = 0;
	if (!reply || !cap || !out || out > FOX_HTTP_MAX_BODY || !valid_route(path, token))
		goto done;
	problem = "Invalid Hub configuration";
	if (!configured(FOX_HOST, FOX_PORT, FOX_PIN))
		goto done;

	/* Keep the 4 KiB scratch area off the handheld's thread stack. */
	problem = "Out of memory";
	buf = (char *)malloc(HEADER_LIMIT + 1);
	if (!buf)
		goto done;
	if (!token)
		token = "";
	written = snprintf(buf, HEADER_LIMIT + 1,
	                   "POST %s HTTP/1.0\r\nHost: %s:%u\r\n"
	                   "Content-Type: application/json\r\nAccept: application/json\r\n"
	                   "Accept-Encoding: identity\r\nConnection: close\r\n"
	                   "%s%s%sContent-Length: %u\r\n\r\n",
	                   path, FOX_HOST, (unsigned)FOX_PORT,
	                   *token ? "Authorization: Bearer " : "", token,
	                   *token ? "\r\n" : "", (unsigned)out);
	problem = "Request too large";
	if (written <= 0 || (size_t)written > HEADER_LIMIT)
		goto done;
	conn = xi_tls_dial(FOX_HOST, (uint16_t)FOX_PORT, FOX_PIN, CONNECT_MS,
	                   detail, sizeof(detail));
	if (!conn) {
		problem = !strcmp(detail, "pin") ? "Hub pin mismatch" : "Hub connection failed";
		goto done;
	}
	problem = "Hub write failed";
	if (!xi_tls_write(conn, buf, (size_t)written) || !xi_tls_write(conn, body, out))
		goto done;
	wipe(buf, (size_t)written);

	start = xi_ms();
	do {
		size_t scan = used > 3 ? used - 3 : 0;
		long n;
		problem = "Hub headers too large";
		if (used == HEADER_LIMIT)
			goto done;
		n = read_some(conn, buf + used, HEADER_LIMIT - used, start);
		if (n <= 0) {
			problem = n ? "Incomplete Hub response" : "Hub read timeout";
			goto done;
		}
		problem = "Invalid Hub response";
		if (memchr(buf + used, 0, (size_t)n))
			goto done;
		used += (size_t)n;
		buf[used] = 0;
		split = strstr(buf + scan, "\r\n\r\n");
	} while (!split);
	split += 4;
	have = used - (size_t)(split - buf);
	/* Keep any coalesced body bytes intact while parsing the header lines. */
	if (!parse_headers(buf, &status, &length) || have > length)
		goto done;
	if (status >= 300) {
		snprintf(detail, sizeof(detail), "HTTP %d", status);
		problem = detail;
		if (status < 400 || length > HEADER_LIMIT)
			goto done;
		/* Error envelopes do not depend on the caller's reply capacity. */
		dest = buf;
		memmove(dest, split, have);
	} else {
		problem = "Hub reply too large";
		if (length >= cap)
			goto done;
		dest = reply;
		memcpy(dest, split, have);
	}
	while (have < length) {
		long n = read_some(conn, dest + have, length - have, start);
		if (n <= 0) {
			problem = n ? "Incomplete Hub response" : "Hub read timeout";
			goto done;
		}
		problem = "Invalid Hub response";
		if (memchr(dest + have, 0, (size_t)n))
			goto done;
		have += (size_t)n;
	}
	dest[length] = 0;
	if (status >= 400) {
		const char *code = hub_code(dest);
		problem = code ? code : detail;
		goto done;
	}
	success = 1;
done:
	if (conn)
		xi_tls_hangup(conn);
	if (!success) {
		if (dest && dest == reply)
			wipe(reply, length + 1);
		if (err && errn)
			snprintf(err, errn, "%s", problem);
	}
	if (buf) {
		wipe(buf, HEADER_LIMIT + 1);
		free(buf);
	}
	wipe(detail, sizeof(detail));
	return success;
}
