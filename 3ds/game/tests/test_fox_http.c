/* No network or credentials. See run_fox_http.py for the test-only headers. */
#include "fox_http.h"
#include "fox_config.h"
#include "net/xinet.h"
#include "net/xinet_sock.h"

#include <assert.h>
#include <stdio.h>
#include <string.h>

#define HOST "hub.test.invalid"
#define PIN "SHA256:AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
#define TOKEN "0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef"
#define REGISTER "/3ds/v1/device/register"
#define MENU "/3ds/v1/menu"
#define OK "HTTP/1.0 200 OK\r\nContent-Length: 2\r\n\r\n{}"
#define REJECTED "{\"ok\":false,\"code\":\"invalid_code\"}"

const char *test_host, *test_pin;
int test_port;

static struct {
	const char *response, *dial_error;
	size_t available, received, packet_size, sent;
	int dials, writes, hangups, fail_write, stall, transient;
	uint64_t clock;
	char outgoing[8192];
} net;
static char reply[FOX_HTTP_MAX_REPLY + 2], error[64];

uint64_t xi_ms(void) { return net.clock; }

void *xi_tls_dial(const char *host, uint16_t port, const char *pin, int wait_ms,
                  char *err, size_t errn)
{
	assert(++net.dials == 1 && wait_ms > 0);
	assert(!strcmp(host, HOST) && port == 54100 && !strcmp(pin, PIN));
	if (net.dial_error) {
		snprintf(err, errn, "%s", net.dial_error);
		return NULL;
	}
	return &net;
}

int xi_tls_write(void *conn, const void *p, size_t n)
{
	assert(conn == &net && !net.hangups && net.sent + n < sizeof(net.outgoing));
	if (++net.writes == net.fail_write)
		return 0;
	memcpy(net.outgoing + net.sent, p, n);
	net.sent += n;
	return 1;
}

long xi_tls_read(void *conn, void *p, size_t n, int wait_ms)
{
	size_t left = net.available - net.received;
	assert(conn == &net && !net.hangups && wait_ms > 0 && n);
	if (net.stall || net.transient) {
		net.clock += net.stall ? (uint64_t)wait_ms : 1;
		net.transient = 0;
		return 0;
	}
	if (!left)
		return -1;
	if (n > left)
		n = left;
	if (n > net.packet_size)
		n = net.packet_size;
	memcpy(p, net.response + net.received, n);
	net.received += n;
	return (long)n;
}

void xi_tls_hangup(void *conn)
{
	assert(conn == &net && ++net.hangups == 1);
}

static void reset(const char *response)
{
	test_host = HOST;
	test_pin = PIN;
	test_port = 54100;
	memset(&net, 0, sizeof(net));
	net.response = response;
	net.available = strlen(response);
	net.packet_size = net.available;
	memset(reply, 'X', sizeof(reply));
	memset(error, 'X', sizeof(error));
}

static int post(const char *path, const char *token, const char *body, size_t cap)
{
	int ok = fox_post(path, token, body, reply, cap, error, sizeof(error));
	assert(net.hangups == net.dials - (net.dial_error != NULL));
	assert(ok ? !*error : *error != 0);
	assert(ok || !cap || !*reply);
	assert(reply[cap] == 'X');
	return ok;
}

static void requests(void)
{
	char large_body[FOX_HTTP_MAX_BODY + 2];
	reset(OK);
	assert(post(REGISTER, NULL, "{}", 3));
	assert(!strcmp(reply, "{}"));
	assert(!strcmp(net.outgoing,
	               "POST " REGISTER " HTTP/1.0\r\nHost: " HOST ":54100\r\n"
	               "Content-Type: application/json\r\nAccept: application/json\r\n"
	               "Accept-Encoding: identity\r\nConnection: close\r\n"
	               "Content-Length: 2\r\n\r\n{}"));
	reset(OK);
	assert(post(REGISTER, "", "{}", 3));
	reset(OK);
	assert(post("/3ds/v1/version", NULL, "{}", 3));
	assert(!strstr(net.outgoing, "Authorization"));
	reset(OK);
	assert(post(MENU, TOKEN, "{\"q\":1}", 3));
	assert(strstr(net.outgoing, "POST " MENU " HTTP/1.0\r\n") == net.outgoing);
	assert(strstr(net.outgoing, "\r\nAuthorization: Bearer " TOKEN "\r\n"
	                            "Content-Length: 7\r\n\r\n{\"q\":1}"));
	memset(large_body, ' ', sizeof(large_body));
	large_body[0] = '{';
	large_body[1] = '}';
	large_body[FOX_HTTP_MAX_BODY + 1] = 0;
	reset(OK);
	assert(!post(MENU, TOKEN, large_body, 3) && !net.dials);
	large_body[FOX_HTTP_MAX_BODY] = 0;
	reset(OK);
	assert(post(MENU, TOKEN, large_body, 3));
	assert(strstr(net.outgoing, "\r\nContent-Length: 4096\r\n\r\n"));
}

static void invalid_requests(void)
{
#define INVALID(path, tok, body) do { reset(OK); \
	assert(!post(path, tok, body, 3) && !net.dials); } while (0)
	INVALID(NULL, TOKEN, "{}");
	INVALID("/3ds/v1/../admin", TOKEN, "{}");
	INVALID(MENU "\r\nInjected: 1", TOKEN, "{}");
	INVALID("https://elsewhere.invalid", TOKEN, "{}");
	INVALID(REGISTER, TOKEN, "{}");
	INVALID("/3ds/v1/version", TOKEN, "{}");
	INVALID("/3ds/v1/versions", "", "{}");
	INVALID(MENU, "", "{}");
	INVALID(MENU, NULL, "{}");
	INVALID(MENU, "abc", "{}");
	INVALID(MENU, TOKEN "\r\n", "{}");
	INVALID(MENU, "g123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef", "{}");
	INVALID(MENU, TOKEN, "");
	INVALID(MENU, TOKEN, NULL);
#undef INVALID
	reset(OK);
	assert(!post(MENU, TOKEN, "{}", 0) && !net.dials);
	assert(!fox_post(MENU, TOKEN, "{}", NULL, 3, NULL, 0) && !net.dials);
	reset(OK);
	test_pin = "";
	assert(!post(MENU, TOKEN, "{}", 3) && !net.dials);
	reset(OK);
	test_pin = NULL;
	assert(!post(MENU, TOKEN, "{}", 3) && !net.dials);
	reset(OK);
	test_pin = "SHA256:invalid";
	assert(!post(MENU, TOKEN, "{}", 3) && !net.dials);
	reset(OK);
	test_host = "";
	assert(!post(MENU, TOKEN, "{}", 3) && !net.dials);
	reset(OK);
	test_host = HOST "\r\nInjected";
	assert(!post(MENU, TOKEN, "{}", 3) && !net.dials);
	reset(OK);
	test_port = 0;
	assert(!post(MENU, TOKEN, "{}", 3) && !net.dials);
	reset(OK);
	test_port = 65536;
	assert(!post(MENU, TOKEN, "{}", 3) && !net.dials);
}

static void fragments(void)
{
	const char response[] = "HTTP/1.1 201 Created\r\nServer: Hub\r\n"
	                        "cOnTeNt-LeNgTh:\t12 \r\nContent-Encoding: Identity\r\n"
	                        "\r\n{\"ok\":false}";
	static char large[FOX_HTTP_MAX_REPLY + 128];
	size_t i;
	int head;
	for (i = 1; i <= sizeof(response); ++i) {
		reset(response);
		net.packet_size = i;
		net.transient = 1;
		assert(post(MENU, TOKEN, "{}", 13));
		assert(!strcmp(reply, "{\"ok\":false}"));
	}
	reset("HTTP/1.1 204 No Content\r\n\r\n");
	assert(post(MENU, TOKEN, "{}", 1) && !*reply);
	head = snprintf(large, sizeof(large), "HTTP/1.0 200 OK\r\nContent-Length: %u\r\n\r\n",
	                FOX_HTTP_MAX_REPLY);
	assert(head > 0);
	memset(large + head, 'x', FOX_HTTP_MAX_REPLY);
	reset(large);
	assert(post(MENU, TOKEN, "{}", FOX_HTTP_MAX_REPLY + 1));
	assert(strlen(reply) == FOX_HTTP_MAX_REPLY && !memcmp(reply, large + head, strlen(reply)));
	reset(large);
	assert(!post(MENU, TOKEN, "{}", FOX_HTTP_MAX_REPLY));
	memset(large, 'x', 4200);
	large[4200] = 0;
	reset(large);
	assert(!post(MENU, TOKEN, "{}", 3));
}

static void bad_responses(void)
{
	const char *bad[] = {
		"", "HTTP/1.0 200", "HTTP/1.0 200 OK\r\n\r\n{}",
		"HTTP/1.1 2000 OK\r\nContent-Length: 2\r\n\r\n{}",
		"HTTP/2 200 OK\r\nContent-Length: 2\r\n\r\n{}",
		"HTTP/1.0 200 OK\nJunk\r\nContent-Length: 2\r\n\r\n{}",
		"HTTP/1.0 200 OK\r\nContent-Length: 3\r\n\r\n{}",
		"HTTP/1.0 200 OK\r\nContent-Length: 1\r\n\r\n{}",
		"HTTP/1.0 200 OK\r\nContent-Length: 2\r\nContent-Length: 2\r\n\r\n{}",
		"HTTP/1.0 200 OK\r\nContent-Length: -1\r\n\r\n{}",
		"HTTP/1.0 200 OK\r\nContent-Length: 2junk\r\n\r\n{}",
		"HTTP/1.0 200 OK\r\nContent-Length: 9999999999999999999999999\r\n\r\n{}",
		"HTTP/1.0 200 OK\r\nContent-Length: 2\r\nTransfer-Encoding: chunked\r\n\r\n{}",
		"HTTP/1.1 200 OK\r\nContent-Length: 2\r\nContent-Encoding: gzip\r\n\r\n{}",
		"HTTP/1.1 302 Found\r\nLocation: https://elsewhere.invalid\r\nContent-Length: 0\r\n\r\n"
	};
	char nul_response[] = OK;
	size_t i;
	for (i = 0; i < sizeof(bad) / sizeof(*bad); ++i) {
		reset(bad[i]);
		assert(!post(MENU, TOKEN, "{}", 16));
	}
	reset(OK);
	assert(!post(MENU, TOKEN, "{}", 2));
	reset(nul_response);
	nul_response[sizeof(nul_response) - 2] = 0;
	net.packet_size = 1;
	assert(!post(MENU, TOKEN, "{}", 3));
	assert(!reply[1] && !reply[2]);
}

static void failures(void)
{
	static const char invalid[] = "{\"ok\":false,\"code\":\"unsafe text\"}";
	char status[256];
	int i;
	snprintf(status, sizeof(status), "HTTP/1.0 403 Denied\r\nContent-Length: %u\r\n\r\n%s",
	         (unsigned)strlen(REJECTED), REJECTED);
	reset(status);
	net.packet_size = 1;
	assert(!post(MENU, TOKEN, "{}", 1) && !strcmp(error, "invalid_code"));
	reset(status);
	assert(!post(MENU, TOKEN, "{}", 1) && !strcmp(error, "invalid_code"));
	snprintf(status, sizeof(status), "HTTP/1.0 500 Error\r\nContent-Length: %u\r\n\r\n%s",
	         (unsigned)strlen(invalid), invalid);
	reset(status);
	assert(!post(MENU, TOKEN, "{}", 16) && !strcmp(error, "HTTP 500"));
	reset(OK);
	net.dial_error = "pin";
	assert(!post(MENU, TOKEN, "{}", 3) && !net.sent && !strcmp(error, "Hub pin mismatch"));
	reset(OK);
	net.dial_error = "untrusted raw text";
	assert(!post(MENU, TOKEN, "{}", 3) && !net.sent && !strstr(error, "untrusted"));
	for (i = 1; i <= 2; ++i) {
		reset(OK);
		net.fail_write = i;
		assert(!post(MENU, TOKEN, "{}", 3) && net.writes == i);
	}
	reset(OK);
	net.stall = 1;
	assert(!post(MENU, TOKEN, "{}", 3) && !strcmp(error, "Hub read timeout"));
	reset(OK);
	assert(fox_post(MENU, TOKEN, "{}", reply, 3, NULL, 0));
	reset(OK);
	assert(!fox_post(MENU, "", "{}", reply, 3, error, 1) && !*error && error[1] == 'X');
}

int main(void)
{
	requests();
	invalid_requests();
	fragments();
	bad_responses();
	failures();
	puts("fox_http host tests passed");
	return 0;
}
