/*
 * xifo_vr_keyboard.c - Steam Frame OpenVR virtual keyboard helper.
 *
 * Bridges SteamVR's virtual keyboard overlay to xiris-vr-host.exe over a
 * 4096-byte shared-memory SPSC ring at /tmp/xifo-vr-kb.shm
 * (Z:\tmp\xifo-vr-kb.shm inside Wine/Proton).
 */

#define _GNU_SOURCE
#include <dlfcn.h>
#include <errno.h>
#include <fcntl.h>
#include <math.h>
#include <signal.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>

#include "openvr_capi.h"

#define XIFO_KB_SHM_PATH "/tmp/xifo-vr-kb.shm"
#define XIFO_KB_SHM_MAGIC 0x58494B42u /* "XIKB" */
#define XIFO_KB_SHM_VERSION 1u
#define XIFO_KB_RING_CAP 256u
#define XIFO_KB_SHM_SIZE 4096u

#define XIFO_KB_KIND_CHAR 1u
#define XIFO_KB_KIND_VKEY 2u

#define XIFO_KB_FLAG_EXTENDED 1u
#define XIFO_KB_FLAG_SHIFT 2u

/* Windows VK_* constants */
#define WIN_VK_BACK 0x08u
#define WIN_VK_TAB 0x09u
#define WIN_VK_RETURN 0x0Du
#define WIN_VK_ESCAPE 0x1Bu
#define WIN_VK_END 0x23u
#define WIN_VK_HOME 0x24u
#define WIN_VK_LEFT 0x25u
#define WIN_VK_UP 0x26u
#define WIN_VK_RIGHT 0x27u
#define WIN_VK_DOWN 0x28u
#define WIN_VK_DELETE 0x2Eu

typedef struct XifoVrKbEvent {
    uint32_t kind;
    uint32_t code;
    uint32_t flags;
} XifoVrKbEvent;

typedef struct XifoVrKbShm {
    uint32_t magic;
    uint32_t version;
    volatile uint32_t toggle_req;
    volatile uint32_t kb_visible;
    volatile uint32_t head;
    volatile uint32_t tail;
    uint32_t reserved[2];
    XifoVrKbEvent ring[XIFO_KB_RING_CAP];
} XifoVrKbShm;

static volatile sig_atomic_t g_running = 1;
static XifoVrKbShm *g_shm = NULL;
static int g_shm_fd = -1;
static bool g_verbose = false;
static bool g_auto_dismiss = true;
static char g_app_key[128] = "";
static char g_app_name[128] = "Final Fantasy XI";
static char g_app_image[600] = "";
static char g_manifest_path[256] = "";
static bool g_manifest_registered = false;

static intptr_t (*p_VR_InitInternal)(EVRInitError *, EVRApplicationType) = NULL;
static intptr_t (*p_VR_GetGenericInterface)(const char *, EVRInitError *) = NULL;
static void (*p_VR_ShutdownInternal)(void) = NULL;
static void *g_openvr_lib = NULL;

static struct VR_IVRSystem_FnTable *g_sys = NULL;
static struct VR_IVROverlay_FnTable *g_overlay = NULL;
static struct VR_IVRApplications_FnTable *g_apps = NULL;

static uint64_t monotonic_ms(void) {
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (uint64_t)ts.tv_sec * 1000ULL + (uint64_t)(ts.tv_nsec / 1000000L);
}

static const char *find_vrcmd(char *buf, size_t buf_sz) {
    static const char *kOpt = "/opt/steamvr/bin/linuxarm64/vrcmd";
    if (access(kOpt, X_OK) == 0) {
        return kOpt;
    }
    const char *home = getenv("HOME");
    if (home && home[0]) {
        snprintf(buf, buf_sz,
                 "%s/.local/share/Steam/steamapps/common/SteamVR/bin/linuxarm64/vrcmd",
                 home);
        if (access(buf, X_OK) == 0) {
            return buf;
        }
    }
    return NULL;
}

static void trigger_hide_dashboard(void) {
    char home_buf[512];
    const char *vrcmd = find_vrcmd(home_buf, sizeof(home_buf));
    if (!vrcmd) {
        if (g_verbose) fprintf(stderr, "xifo-vr-keyboard: vrcmd not found\n");
        return;
    }
    pid_t pid = fork();
    if (pid == 0) {
        int devnull = open("/dev/null", O_RDWR);
        if (devnull >= 0) {
            dup2(devnull, STDIN_FILENO);
            dup2(devnull, STDOUT_FILENO);
            dup2(devnull, STDERR_FILENO);
            close(devnull);
        }
        char *const args[] = {(char *)vrcmd, "--hidedashboard", NULL};
        execv(vrcmd, args);
        _exit(127);
    }
}

static void on_signal(int sig) {
    (void)sig;
    g_running = 0;
}

static void sleep_ms(int ms) {
    struct timespec ts;
    ts.tv_sec = ms / 1000;
    ts.tv_nsec = (long)(ms % 1000) * 1000000L;
    nanosleep(&ts, NULL);
}

typedef struct Vec3f {
    float x, y, z;
} Vec3f;

static Vec3f v3_cross(Vec3f a, Vec3f b) {
    Vec3f r = {
        a.y * b.z - a.z * b.y,
        a.z * b.x - a.x * b.z,
        a.x * b.y - a.y * b.x
    };
    return r;
}

static float v3_len(Vec3f v) {
    return sqrtf(v.x * v.x + v.y * v.y + v.z * v.z);
}

static Vec3f v3_norm(Vec3f v) {
    float n = v3_len(v);
    if (n > 1e-6f) {
        Vec3f r = { v.x / n, v.y / n, v.z / n };
        return r;
    }
    Vec3f z = { 0.0f, 0.0f, 1.0f };
    return z;
}

static void position_keyboard_to_hmd(void) {
    if (!g_sys || !g_overlay || !g_overlay->SetKeyboardTransformAbsolute ||
        !g_sys->GetDeviceToAbsoluteTrackingPose) {
        return;
    }
    TrackedDevicePose_t hmd_pose;
    memset(&hmd_pose, 0, sizeof(hmd_pose));
    g_sys->GetDeviceToAbsoluteTrackingPose(
        ETrackingUniverseOrigin_TrackingUniverseStanding,
        0.0f,
        &hmd_pose,
        1);
    if (!hmd_pose.bPoseIsValid) {
        return;
    }
    const float (*m)[4] = hmd_pose.mDeviceToAbsoluteTracking.m;
    Vec3f pos = { m[0][3], m[1][3], m[2][3] };
    Vec3f r_hmd = v3_norm((Vec3f){ m[0][0], m[1][0], m[2][0] });
    Vec3f u_hmd = v3_norm((Vec3f){ m[0][1], m[1][1], m[2][1] });
    Vec3f f_hmd = v3_norm((Vec3f){ -m[0][2], -m[1][2], -m[2][2] });

    /* Roll-free, gimbal-lock-free frame aligned to head gaze (works upright or lying down). */
    Vec3f r_proj = { r_hmd.x, 0.0f, r_hmd.z };
    Vec3f x_kb, y_kb, z_kb;
    if (v3_len(r_proj) > 0.15f) {
        x_kb = v3_norm(r_proj);
        Vec3f z_init = { -f_hmd.x, -f_hmd.y, -f_hmd.z };
        y_kb = v3_norm(v3_cross(z_init, x_kb));
        z_kb = v3_norm(v3_cross(x_kb, y_kb));
    } else {
        x_kb = r_hmd;
        y_kb = u_hmd;
        z_kb = v3_norm(v3_cross(x_kb, y_kb));
    }

    const float dist = 1.35f;
    const float drop = 0.30f;
    Vec3f kb_pos = {
        pos.x - z_kb.x * dist - y_kb.x * drop,
        pos.y - z_kb.y * dist - y_kb.y * drop,
        pos.z - z_kb.z * dist - y_kb.z * drop
    };

    /* Tilt keyboard +12 deg upward toward eyes around local X axis. */
    const float tilt = 12.0f * (3.14159265f / 180.0f);
    const float c = cosf(tilt);
    const float s = sinf(tilt);
    Vec3f y_t = {
        y_kb.x * c - z_kb.x * s,
        y_kb.y * c - z_kb.y * s,
        y_kb.z * c - z_kb.z * s
    };
    Vec3f z_t = {
        y_kb.x * s + z_kb.x * c,
        y_kb.y * s + z_kb.y * c,
        y_kb.z * s + z_kb.z * c
    };

    HmdMatrix34_t mat;
    memset(&mat, 0, sizeof(mat));
    mat.m[0][0] = x_kb.x; mat.m[0][1] = y_t.x; mat.m[0][2] = z_t.x; mat.m[0][3] = kb_pos.x;
    mat.m[1][0] = x_kb.y; mat.m[1][1] = y_t.y; mat.m[1][2] = z_t.y; mat.m[1][3] = kb_pos.y;
    mat.m[2][0] = x_kb.z; mat.m[2][1] = y_t.z; mat.m[2][2] = z_t.z; mat.m[2][3] = kb_pos.z;

    g_overlay->SetKeyboardTransformAbsolute(
        ETrackingUniverseOrigin_TrackingUniverseStanding,
        &mat);
}

static void parse_keyboard_input(const char *buf, size_t len);

static void handle_vr_event(
    const struct VREvent_t *ev,
    bool *kb_open,
    uint64_t *scene_started_ms,
    uint64_t *dash_seen_ms,
    uint64_t now_ms) {
    if (ev->eventType == EVREventType_VREvent_KeyboardCharInput) {
        parse_keyboard_input(ev->data.keyboard.cNewInput,
                             sizeof(ev->data.keyboard.cNewInput));
    } else if (ev->eventType == EVREventType_VREvent_KeyboardDone ||
               ev->eventType == EVREventType_VREvent_KeyboardClosed) {
        *kb_open = false;
        g_shm->kb_visible = 0u;
        if (g_verbose) {
            fprintf(stderr, "xifo-vr-keyboard: keyboard closed (ev=%u)\n",
                    ev->eventType);
        }
    } else if (ev->eventType == EVREventType_VREvent_SceneApplicationChanged ||
               ev->eventType == EVREventType_VREvent_SceneApplicationStateChanged) {
        if (*scene_started_ms == 0) {
            *scene_started_ms = now_ms;
        }
    } else if (ev->eventType == EVREventType_VREvent_DashboardActivated) {
        if (*dash_seen_ms == 0) {
            *dash_seen_ms = now_ms;
        }
    } else if (ev->eventType == EVREventType_VREvent_Quit) {
        g_running = 0;
    }
}

static int open_shm(void) {
    g_shm_fd = open(XIFO_KB_SHM_PATH, O_CREAT | O_RDWR, 0666);
    if (g_shm_fd < 0) {
        fprintf(stderr, "xifo-vr-keyboard: failed to open %s: %s\n",
                XIFO_KB_SHM_PATH, strerror(errno));
        return -1;
    }
    chmod(XIFO_KB_SHM_PATH, 0666);
    if (ftruncate(g_shm_fd, XIFO_KB_SHM_SIZE) != 0) {
        fprintf(stderr, "xifo-vr-keyboard: ftruncate failed: %s\n", strerror(errno));
        close(g_shm_fd);
        g_shm_fd = -1;
        return -1;
    }
    void *ptr = mmap(NULL, XIFO_KB_SHM_SIZE, PROT_READ | PROT_WRITE,
                     MAP_SHARED, g_shm_fd, 0);
    if (ptr == MAP_FAILED) {
        fprintf(stderr, "xifo-vr-keyboard: mmap failed: %s\n", strerror(errno));
        close(g_shm_fd);
        g_shm_fd = -1;
        return -1;
    }
    g_shm = (XifoVrKbShm *)ptr;
    if (g_shm->magic != XIFO_KB_SHM_MAGIC || g_shm->version != XIFO_KB_SHM_VERSION) {
        memset(g_shm, 0, sizeof(*g_shm));
        g_shm->version = XIFO_KB_SHM_VERSION;
        __sync_synchronize();
        g_shm->magic = XIFO_KB_SHM_MAGIC;
    } else {
        g_shm->kb_visible = 0;
    }
    return 0;
}

static void close_shm(void) {
    if (g_shm) {
        g_shm->kb_visible = 0;
        munmap(g_shm, XIFO_KB_SHM_SIZE);
        g_shm = NULL;
    }
    if (g_shm_fd >= 0) {
        close(g_shm_fd);
        g_shm_fd = -1;
    }
}

static void push_event(uint32_t kind, uint32_t code, uint32_t flags) {
    if (g_verbose) {
        fprintf(stderr, "xifo-vr-keyboard: event kind=%u code=0x%x flags=%u\n",
                kind, code, flags);
    }
    if (!g_shm) return;
    uint32_t head = g_shm->head;
    uint32_t tail = g_shm->tail;
    if ((uint32_t)(head - tail) >= XIFO_KB_RING_CAP) {
        if (g_verbose) {
            fprintf(stderr, "xifo-vr-keyboard: ring full, dropping event\n");
        }
        return;
    }
    XifoVrKbEvent *slot = &g_shm->ring[head % XIFO_KB_RING_CAP];
    slot->kind = kind;
    slot->code = code;
    slot->flags = flags;
    __sync_synchronize();
    g_shm->head = head + 1u;
}

static void parse_keyboard_input(const char *buf, size_t len) {
    size_t i = 0;
    while (i < len && buf[i] != '\0') {
        unsigned char c = (unsigned char)buf[i];
        if (c == 0x1Bu) {
            /* ANSI escape sequence for arrows / Home / End / Delete */
            if (i + 2 < len && buf[i + 1] == '[') {
                unsigned char code = (unsigned char)buf[i + 2];
                if (code == 'A') { push_event(XIFO_KB_KIND_VKEY, WIN_VK_UP, XIFO_KB_FLAG_EXTENDED); i += 3; continue; }
                if (code == 'B') { push_event(XIFO_KB_KIND_VKEY, WIN_VK_DOWN, XIFO_KB_FLAG_EXTENDED); i += 3; continue; }
                if (code == 'C') { push_event(XIFO_KB_KIND_VKEY, WIN_VK_RIGHT, XIFO_KB_FLAG_EXTENDED); i += 3; continue; }
                if (code == 'D') { push_event(XIFO_KB_KIND_VKEY, WIN_VK_LEFT, XIFO_KB_FLAG_EXTENDED); i += 3; continue; }
                if (code == 'H') { push_event(XIFO_KB_KIND_VKEY, WIN_VK_HOME, XIFO_KB_FLAG_EXTENDED); i += 3; continue; }
                if (code == 'F') { push_event(XIFO_KB_KIND_VKEY, WIN_VK_END, XIFO_KB_FLAG_EXTENDED); i += 3; continue; }
                if (i + 3 < len && code == '3' && buf[i + 3] == '~') {
                    push_event(XIFO_KB_KIND_VKEY, WIN_VK_DELETE, XIFO_KB_FLAG_EXTENDED);
                    i += 4;
                    continue;
                }
            }
            push_event(XIFO_KB_KIND_VKEY, WIN_VK_ESCAPE, 0);
            i += 1;
            continue;
        }
        if (c == '\b' || c == 0x7Fu) {
            push_event(XIFO_KB_KIND_VKEY, WIN_VK_BACK, 0);
            i += 1;
            continue;
        }
        if (c == '\r' || c == '\n') {
            push_event(XIFO_KB_KIND_VKEY, WIN_VK_RETURN, 0);
            i += 1;
            continue;
        }
        if (c == '\t') {
            push_event(XIFO_KB_KIND_VKEY, WIN_VK_TAB, 0);
            i += 1;
            continue;
        }
        if (c < 0x20u) {
            i += 1;
            continue;
        }
        /* Decode UTF-8 to BMP UTF-16 codepoint */
        uint32_t cp = 0;
        if (c < 0x80u) {
            cp = c;
            i += 1;
        } else if ((c & 0xE0u) == 0xC0u && i + 1 < len) {
            cp = ((uint32_t)(c & 0x1Fu) << 6) | ((uint32_t)buf[i + 1] & 0x3Fu);
            i += 2;
        } else if ((c & 0xF0u) == 0xE0u && i + 2 < len) {
            cp = ((uint32_t)(c & 0x0Fu) << 12) |
                 (((uint32_t)buf[i + 1] & 0x3Fu) << 6) |
                 ((uint32_t)buf[i + 2] & 0x3Fu);
            i += 3;
        } else if ((c & 0xF8u) == 0xF0u && i + 3 < len) {
            i += 4;
            continue; /* Skip astral plane codepoints (FFXI uses BMP/ASCII) */
        } else {
            i += 1;
            continue;
        }
        if (cp >= 0x20u && cp <= 0xFFFFu) {
            push_event(XIFO_KB_KIND_CHAR, cp, 0);
        }
    }
}

static int load_openvr(void) {
    char home_path[512];
    const char *home = getenv("HOME");
    home_path[0] = '\0';
    if (home && home[0]) {
        snprintf(home_path, sizeof(home_path),
                 "%s/.local/share/Steam/steamapps/common/SteamVR/bin/linuxarm64/libopenvr_api.so",
                 home);
    }
    const char *candidates[4] = {
        "/opt/steamvr/bin/linuxarm64/libopenvr_api.so",
        home_path[0] ? home_path : NULL,
        "libopenvr_api.so",
        NULL
    };
    for (int i = 0; i < 3; ++i) {
        if (!candidates[i]) continue;
        g_openvr_lib = dlopen(candidates[i], RTLD_LAZY | RTLD_LOCAL);
        if (g_openvr_lib) {
            if (g_verbose) {
                fprintf(stderr, "xifo-vr-keyboard: loaded %s\n", candidates[i]);
            }
            break;
        }
    }
    if (!g_openvr_lib) {
        fprintf(stderr, "xifo-vr-keyboard: failed to load libopenvr_api.so: %s\n",
                dlerror());
        return -1;
    }
    p_VR_InitInternal = dlsym(g_openvr_lib, "VR_InitInternal");
    p_VR_GetGenericInterface = dlsym(g_openvr_lib, "VR_GetGenericInterface");
    p_VR_ShutdownInternal = dlsym(g_openvr_lib, "VR_ShutdownInternal");
    if (!p_VR_InitInternal || !p_VR_GetGenericInterface || !p_VR_ShutdownInternal) {
        fprintf(stderr, "xifo-vr-keyboard: missing OpenVR C API symbols\n");
        dlclose(g_openvr_lib);
        g_openvr_lib = NULL;
        return -1;
    }
    return 0;
}

static bool connect_openvr(void) {
    EVRInitError err = 0;
    p_VR_InitInternal(&err, EVRApplicationType_VRApplication_Overlay);
    if (err != 0) {
        return false;
    }
    char sys_key[64];
    char ovl_key[64];
    snprintf(sys_key, sizeof(sys_key), "FnTable:%s", IVRSystem_Version);
    snprintf(ovl_key, sizeof(ovl_key), "FnTable:%s", IVROverlay_Version);
    g_sys = (struct VR_IVRSystem_FnTable *)p_VR_GetGenericInterface(sys_key, &err);
    if (!g_sys || err != 0) {
        p_VR_ShutdownInternal();
        g_sys = NULL;
        return false;
    }
    g_overlay = (struct VR_IVROverlay_FnTable *)p_VR_GetGenericInterface(ovl_key, &err);
    if (!g_overlay || err != 0) {
        p_VR_ShutdownInternal();
        g_sys = NULL;
        g_overlay = NULL;
        return false;
    }
    char apps_key[64];
    snprintf(apps_key, sizeof(apps_key), "FnTable:%s", IVRApplications_Version);
    g_apps = (struct VR_IVRApplications_FnTable *)p_VR_GetGenericInterface(apps_key, &err);
    if (err != 0) {
        g_apps = NULL;
    }
    fprintf(stderr, "xifo-vr-keyboard: connected to SteamVR (%s, %s, apps=%d)\n",
            IVRSystem_Version, IVROverlay_Version, g_apps ? 1 : 0);
    return true;
}

static void print_usage(const char *prog) {
    printf("Usage: %s [--no-auto-dismiss] [--app-key KEY] [--app-name NAME] [--app-image PATH] [--verbose] [--help]\n", prog);
    printf("Bridges SteamVR virtual keyboard events to %s (4096-byte SPSC ring).\n",
           XIFO_KB_SHM_PATH);
}

static bool is_valid_app_id(const char *s) {
    if (!s || !s[0] || strcmp(s, "0") == 0) {
        return false;
    }
    for (const char *p = s; *p; ++p) {
        if (*p < '0' || *p > '9') {
            return false;
        }
    }
    return true;
}

static bool resolve_kit_dir(char *buf, size_t buf_sz) {
    ssize_t n = readlink("/proc/self/exe", buf, buf_sz - 1);
    if (n <= 0) {
        buf[0] = '\0';
        return false;
    }
    buf[n] = '\0';
    /* Strip /lib/xifo-vr-keyboard to obtain <kit> directory. */
    char *slash = strrchr(buf, '/');
    if (!slash) {
        buf[0] = '\0';
        return false;
    }
    *slash = '\0';
    slash = strrchr(buf, '/');
    if (!slash) {
        buf[0] = '\0';
        return false;
    }
    *slash = '\0';
    return buf[0] != '\0';
}

static void resolve_app_defaults(void) {
    if (g_app_key[0] == '\0') {
        const char *app_id = getenv("SteamAppId");
        if (!is_valid_app_id(app_id)) {
            app_id = getenv("STEAM_COMPAT_APP_ID");
        }
        if (is_valid_app_id(app_id)) {
            snprintf(g_app_key, sizeof(g_app_key), "steam.app.%s", app_id);
        }
    }
    if (g_app_image[0] == '\0') {
        char kit_dir[512];
        if (resolve_kit_dir(kit_dir, sizeof(kit_dir))) {
            char cand[600];
            snprintf(cand, sizeof(cand), "%s/assets/ui/icon.png", kit_dir);
            if (access(cand, R_OK) == 0) {
                snprintf(g_app_image, sizeof(g_app_image), "%s", cand);
            }
        }
    }
    if (g_verbose) {
        fprintf(stderr, "xifo-vr-keyboard: app_key='%s' app_name='%s' app_image='%s'\n",
                g_app_key, g_app_name, g_app_image);
    }
}

static void json_write_escaped(FILE *fp, const char *s) {
    for (const unsigned char *p = (const unsigned char *)s; *p; ++p) {
        if (*p == '\\') {
            fputs("\\\\", fp);
        } else if (*p == '"') {
            fputs("\\\"", fp);
        } else if (*p == '\n') {
            fputs("\\n", fp);
        } else if (*p == '\r') {
            fputs("\\r", fp);
        } else if (*p == '\t') {
            fputs("\\t", fp);
        } else if (*p < 0x20u) {
            fprintf(fp, "\\u%04x", (unsigned int)*p);
        } else {
            fputc((int)*p, fp);
        }
    }
}

static void register_app_manifest(void) {
    if (!g_apps || g_app_key[0] == '\0') {
        return;
    }
    char bin_path[600];
    snprintf(bin_path, sizeof(bin_path), "/bin/true");
    char kit_dir[512];
    if (resolve_kit_dir(kit_dir, sizeof(kit_dir))) {
        char cand[600];
        snprintf(cand, sizeof(cand), "%s/XI-Forever-Offline", kit_dir);
        if (access(cand, R_OK) == 0) {
            snprintf(bin_path, sizeof(bin_path), "%s", cand);
        }
    }
    snprintf(g_manifest_path, sizeof(g_manifest_path),
             "/tmp/xifo-vr-app-%d.vrmanifest", (int)getpid());
    FILE *fp = fopen(g_manifest_path, "w");
    if (!fp) {
        fprintf(stderr, "xifo-vr-keyboard: failed to write %s: %s\n",
                g_manifest_path, strerror(errno));
        g_manifest_path[0] = '\0';
        return;
    }
    fputs("{\n  \"source\": \"builtin\",\n  \"applications\": [\n    {\n", fp);
    fputs("      \"app_key\": \"", fp);
    json_write_escaped(fp, g_app_key);
    fputs("\",\n      \"launch_type\": \"binary\",\n", fp);
    fputs("      \"binary_path_linux\": \"", fp);
    json_write_escaped(fp, bin_path);
    fputs("\",\n      \"binary_path_linux_arm\": \"", fp);
    json_write_escaped(fp, bin_path);
    fputs("\",\n      \"is_dashboard_overlay\": false,\n", fp);
    if (g_app_image[0] != '\0' && access(g_app_image, R_OK) == 0) {
        fputs("      \"image_path\": \"", fp);
        json_write_escaped(fp, g_app_image);
        fputs("\",\n      \"image_path_capsule\": \"", fp);
        json_write_escaped(fp, g_app_image);
        fputs("\",\n", fp);
    }
    fputs("      \"strings\": {\n        \"en_us\": {\n          \"name\": \"", fp);
    json_write_escaped(fp, g_app_name);
    fputs("\",\n          \"description\": \"XI: Forever Offline\"\n        }\n      }\n", fp);
    fputs("    }\n  ]\n}\n", fp);
    if (fclose(fp) != 0) {
        unlink(g_manifest_path);
        g_manifest_path[0] = '\0';
        return;
    }
    EVRApplicationError aerr = g_apps->AddApplicationManifest(g_manifest_path, true);
    if (aerr == EVRApplicationError_VRApplicationError_None) {
        g_manifest_registered = true;
        fprintf(stderr, "xifo-vr-keyboard: registered temporary VR manifest for %s (%s)\n",
                g_app_key, g_app_name);
    } else {
        fprintf(stderr, "xifo-vr-keyboard: AddApplicationManifest failed (err=%d)\n", (int)aerr);
        unlink(g_manifest_path);
        g_manifest_path[0] = '\0';
    }
}

static void unregister_app_manifest(void) {
    if (g_manifest_registered && g_apps && g_manifest_path[0] != '\0') {
        (void)g_apps->RemoveApplicationManifest(g_manifest_path);
        g_manifest_registered = false;
    }
    if (g_manifest_path[0] != '\0') {
        unlink(g_manifest_path);
        g_manifest_path[0] = '\0';
    }
}

int main(int argc, char **argv) {
    const char *no_dismiss_env = getenv("XIFO_VR_NO_AUTO_DISMISS");
    if (no_dismiss_env && strcmp(no_dismiss_env, "1") == 0) {
        g_auto_dismiss = false;
    }
    for (int i = 1; i < argc; ++i) {
        if (strcmp(argv[i], "--help") == 0 || strcmp(argv[i], "-h") == 0) {
            print_usage(argv[0]);
            return 0;
        } else if (strcmp(argv[i], "--no-auto-dismiss") == 0) {
            g_auto_dismiss = false;
        } else if (strcmp(argv[i], "--app-key") == 0 && i + 1 < argc) {
            snprintf(g_app_key, sizeof(g_app_key), "%s", argv[++i]);
        } else if (strcmp(argv[i], "--app-name") == 0 && i + 1 < argc) {
            snprintf(g_app_name, sizeof(g_app_name), "%s", argv[++i]);
        } else if (strcmp(argv[i], "--app-image") == 0 && i + 1 < argc) {
            snprintf(g_app_image, sizeof(g_app_image), "%s", argv[++i]);
        } else if (strcmp(argv[i], "--verbose") == 0 || strcmp(argv[i], "-v") == 0) {
            g_verbose = true;
        } else {
            fprintf(stderr, "xifo-vr-keyboard: unknown option: %s\n", argv[i]);
            print_usage(argv[0]);
            return 2;
        }
    }
    resolve_app_defaults();

    signal(SIGINT, on_signal);
    signal(SIGTERM, on_signal);
    signal(SIGCHLD, SIG_IGN);

    if (open_shm() != 0) {
        return 1;
    }
    if (load_openvr() != 0) {
        close_shm();
        return 1;
    }

    while (g_running && !connect_openvr()) {
        sleep_ms(1000);
    }
    if (!g_running) {
        dlclose(g_openvr_lib);
        close_shm();
        return 0;
    }
    register_app_manifest();

    uint32_t last_toggle_req = g_shm->toggle_req;
    bool kb_open = false;
    uint64_t kb_reposition_at_ms = 0;
    uint64_t scene_started_ms = 0;
    uint64_t dash_seen_ms = 0;
    uint64_t last_dismiss_ms = 0;
    int dismiss_attempts = 0;
    bool handoff_dismissed = false;
    const uint32_t kb_flags = (uint32_t)(
        EKeyboardFlags_KeyboardFlag_Minimal |
        EKeyboardFlags_KeyboardFlag_ShowArrowKeys |
        EKeyboardFlags_KeyboardFlag_HideDoneKey);

    while (g_running) {
        uint64_t now_ms = monotonic_ms();
        uint32_t req = g_shm->toggle_req;
        if (req != last_toggle_req) {
            last_toggle_req = req;
            if (!kb_open) {
                position_keyboard_to_hmd();
                EVROverlayError oerr = g_overlay->ShowKeyboard(
                    EGamepadTextInputMode_k_EGamepadTextInputModeNormal,
                    EGamepadTextInputLineMode_k_EGamepadTextInputLineModeSingleLine,
                    kb_flags,
                    "FFXI",
                    256,
                    "",
                    0);
                if (oerr == EVROverlayError_VROverlayError_None) {
                    kb_open = true;
                    g_shm->kb_visible = 1u;
                    position_keyboard_to_hmd();
                    kb_reposition_at_ms = now_ms + 100ULL;
                    if (g_verbose) fprintf(stderr, "xifo-vr-keyboard: ShowKeyboard ok\n");
                } else {
                    fprintf(stderr, "xifo-vr-keyboard: ShowKeyboard error %d\n", (int)oerr);
                }
            } else {
                g_overlay->HideKeyboard();
                kb_open = false;
                kb_reposition_at_ms = 0;
                g_shm->kb_visible = 0u;
                if (g_verbose) fprintf(stderr, "xifo-vr-keyboard: HideKeyboard\n");
            }
        }
        if (kb_open && kb_reposition_at_ms != 0 && now_ms >= kb_reposition_at_ms) {
            kb_reposition_at_ms = 0;
            position_keyboard_to_hmd();
        }

        struct VREvent_t ev;
        while (g_sys->PollNextEvent(&ev, sizeof(ev))) {
            handle_vr_event(&ev, &kb_open, &scene_started_ms, &dash_seen_ms, now_ms);
        }

        if (g_auto_dismiss && !handoff_dismissed) {
            EVRSceneApplicationState sstate = g_apps
                ? g_apps->GetSceneApplicationState()
                : EVRSceneApplicationState_None;
            if (sstate == EVRSceneApplicationState_Starting ||
                sstate == EVRSceneApplicationState_Running) {
                if (scene_started_ms == 0) {
                    scene_started_ms = now_ms;
                }
            } else if (scene_started_ms != 0 && sstate == EVRSceneApplicationState_None &&
                       (now_ms - scene_started_ms) > 15000ULL) {
                scene_started_ms = 0;
                dash_seen_ms = 0;
                dismiss_attempts = 0;
            }

            if (scene_started_ms != 0) {
                uint64_t elapsed = now_ms - scene_started_ms;
                if (elapsed > 12000ULL) {
                    handoff_dismissed = true;
                } else {
                    bool dash_vis = g_overlay->IsDashboardVisible();
                    if (dash_vis && dash_seen_ms == 0) {
                        dash_seen_ms = now_ms;
                    }
                    if (!dash_vis && dismiss_attempts > 0) {
                        handoff_dismissed = true;
                    } else if (dash_vis && dash_seen_ms != 0) {
                        if (dismiss_attempts == 0 ||
                            (dismiss_attempts == 1 && (now_ms - last_dismiss_ms) >= 250ULL)) {
                            trigger_hide_dashboard();
                            last_dismiss_ms = now_ms;
                            dismiss_attempts++;
                            if (dismiss_attempts == 1) {
                                fprintf(stderr, "xifo-vr-keyboard: auto-dismissed VR handoff dashboard\n");
                            }
                            if (dismiss_attempts >= 2) {
                                handoff_dismissed = true;
                            }
                        }
                    }
                }
            }
        }

        sleep_ms(10);
    }

    if (kb_open && g_overlay) {
        g_overlay->HideKeyboard();
    }
    unregister_app_manifest();
    if (p_VR_ShutdownInternal) {
        p_VR_ShutdownInternal();
    }
    if (g_openvr_lib) {
        dlclose(g_openvr_lib);
    }
    close_shm();
    return 0;
}
