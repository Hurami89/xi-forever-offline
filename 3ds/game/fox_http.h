#ifndef FOX_HTTP_H
#define FOX_HTTP_H

#include <stddef.h>

#ifdef __cplusplus
extern "C" {
#endif

#define FOX_HTTP_MAX_BODY 4096u
#define FOX_HTTP_MAX_REPLY 16384u

/* Synchronous, one pinned POST. No retry. Use a worker after socket init.
 * Pass NULL or "" for registration and version only. Other calls need a device token.
 * All sizes include room for NUL. Use separate buffers for every argument.
 * 1 = complete 2xx, caller still checks JSON "ok". 0 = empty reply, with
 * an optional compact error code, HTTP status or local diagnostic in err. */
int fox_post(const char *path, const char *token, const char *body,
             char *reply, size_t cap, char *err, size_t errn);

#ifdef __cplusplus
}
#endif
#endif
