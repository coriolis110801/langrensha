// 双路本地采集。mic 只读默认输入；game 只采集 MuMuEmulator 自身。
// 不修改默认设备、音量或静音，不使用全局 tap。

#import <AppKit/AppKit.h>
#import <AudioToolbox/AudioToolbox.h>
#import <AVFoundation/AVFoundation.h>
#import <CoreAudio/CoreAudio.h>
#import <CoreAudio/HostTime.h>
#import <Foundation/Foundation.h>
#import <objc/message.h>
#import <objc/runtime.h>

#include <dlfcn.h>
#include <errno.h>
#include <mach/mach_time.h>
#include <math.h>
#include <poll.h>
#include <pthread.h>
#include <signal.h>
#include <stdarg.h>
#include <stdatomic.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/time.h>
#include <time.h>
#include <unistd.h>

static const char *kBundleID = "com.netease.mumu.nemux.emulator";
static const UInt32 kSelProcessList = 0x70727323; // 'prs#'
static const UInt32 kSelPID = 0x70706964;         // 'ppid' 进程自身 ID
static const UInt32 kSelBundle = 0x70626964;      // 'pbid'
static const UInt32 kSelTapUID = 0x74756964;      // 'tuid'
static const UInt32 kSelTapList = 0x74707323;     // 'tps#'

enum {
    kExitPerm = 2,
    kExitNoProc = 3,
    kExitClock = 4
};

enum {
    kFrameSamples = 320,
    kFrameBytes = 640,
    kRingSlots = 32,
    kMaxPacketFrames = 4096,
    kMaxChannels = 8,
    kMaxList = 64,
    kMaxMatch = 32
};

static pthread_mutex_t g_err_mu = PTHREAD_MUTEX_INITIALIZER;
static pthread_mutex_t g_out_mu = PTHREAD_MUTEX_INITIALIZER;
static volatile sig_atomic_t g_stop = 0;
static int64_t g_unix_minus_host_ms = 0;

static void diag(const char *fmt, ...) __attribute__((format(printf, 1, 2)));

static int write_all(int fd, const void *buf, size_t n) {
    const char *p = buf;
    while (n) {
        ssize_t w = write(fd, p, n);
        if (w < 0) {
            if (errno == EINTR) continue;
            return -1;
        }
        p += (size_t)w;
        n -= (size_t)w;
    }
    return 0;
}

static void diag(const char *fmt, ...) {
    char buf[1024];
    va_list ap;
    va_start(ap, fmt);
    int n = vsnprintf(buf, sizeof(buf) - 1, fmt, ap);
    va_end(ap);
    if (n < 0) return;
    if (n > (int)sizeof(buf) - 2) n = (int)sizeof(buf) - 2;
    buf[n++] = '\n';
    pthread_mutex_lock(&g_err_mu);
    write_all(STDERR_FILENO, buf, (size_t)n);
    pthread_mutex_unlock(&g_err_mu);
}

static void status_text(OSStatus st, char *buf, size_t n) {
    unsigned u = (unsigned)st;
    char cc[5];
    int printable = 1;
    for (int i = 0; i < 4; i++) {
        unsigned char c = (u >> (24 - 8 * i)) & 0xff;
        cc[i] = (char)c;
        if (c < 32 || c > 126) printable = 0;
    }
    cc[4] = 0;
    if (printable) snprintf(buf, n, "%d (%s)", (int)st, cc);
    else snprintf(buf, n, "%d", (int)st);
}

static size_t b64_encode(const uint8_t *in, size_t n, char *out, size_t cap) {
    static const char tab[] = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
    size_t o = 0;
    size_t i = 0;
    while (i + 3 <= n) {
        unsigned v = ((unsigned)in[i] << 16) | ((unsigned)in[i + 1] << 8) | in[i + 2];
        if (o + 4 >= cap) return 0;
        out[o++] = tab[(v >> 18) & 63];
        out[o++] = tab[(v >> 12) & 63];
        out[o++] = tab[(v >> 6) & 63];
        out[o++] = tab[v & 63];
        i += 3;
    }
    if (i < n) {
        unsigned v = (unsigned)in[i] << 16;
        if (i + 1 < n) v |= (unsigned)in[i + 1] << 8;
        if (o + 4 >= cap) return 0;
        out[o++] = tab[(v >> 18) & 63];
        out[o++] = tab[(v >> 12) & 63];
        if (i + 1 < n) {
            out[o++] = tab[(v >> 6) & 63];
            out[o++] = '=';
        } else {
            out[o++] = '=';
            out[o++] = '=';
        }
    }
    if (o >= cap) return 0;
    out[o] = 0;
    return o;
}

static int emit_frame(const char *source, int64_t ts_ms, const int16_t *pcm) {
    char b64[900];
    if (b64_encode((const uint8_t *)pcm, kFrameBytes, b64, sizeof(b64)) == 0) return -1;
    char line[1200];
    int n = snprintf(line, sizeof(line),
                     "{\"source\":\"%s\",\"ts_ms\":%lld,\"pcm\":\"%s\"}\n",
                     source, (long long)ts_ms, b64);
    if (n <= 0 || n >= (int)sizeof(line)) return -1;
    pthread_mutex_lock(&g_out_mu);
    int rc = write_all(STDOUT_FILENO, line, (size_t)n);
    pthread_mutex_unlock(&g_out_mu);
    if (rc != 0) g_stop = 1;
    return rc;
}

static AudioObjectPropertyAddress addr_of(AudioObjectPropertySelector sel, AudioObjectPropertyScope scope) {
    AudioObjectPropertyAddress a;
    a.mSelector = sel;
    a.mScope = scope;
    a.mElement = kAudioObjectPropertyElementMaster;
    return a;
}

static OSStatus read_u32(AudioObjectID obj, AudioObjectPropertySelector sel, UInt32 *out) {
    AudioObjectPropertyAddress a = addr_of(sel, kAudioObjectPropertyScopeGlobal);
    UInt32 sz = sizeof(*out);
    return AudioObjectGetPropertyData(obj, &a, 0, NULL, &sz, out);
}

static OSStatus read_cfstring(AudioObjectID obj, AudioObjectPropertySelector sel, CFStringRef *out) {
    *out = NULL;
    AudioObjectPropertyAddress a = addr_of(sel, kAudioObjectPropertyScopeGlobal);
    UInt32 sz = 0;
    OSStatus st = AudioObjectGetPropertyDataSize(obj, &a, 0, NULL, &sz);
    if (st != noErr) return st;
    if (sz != sizeof(CFStringRef)) return -1;
    return AudioObjectGetPropertyData(obj, &a, 0, NULL, &sz, out);
}

static int cf_to_buf(CFStringRef s, char *buf, size_t n) {
    if (!s || n == 0) {
        if (n) buf[0] = 0;
        return -1;
    }
    if (!CFStringGetCString(s, buf, (CFIndex)n, kCFStringEncodingUTF8)) {
        buf[0] = 0;
        return -1;
    }
    return 0;
}

static OSStatus read_id_list(AudioObjectID obj, AudioObjectPropertySelector sel, AudioObjectID **out, UInt32 *count) {
    *out = NULL;
    *count = 0;
    AudioObjectPropertyAddress a = addr_of(sel, kAudioObjectPropertyScopeGlobal);
    UInt32 sz = 0;
    OSStatus st = AudioObjectGetPropertyDataSize(obj, &a, 0, NULL, &sz);
    if (st != noErr) return st;
    if (sz == 0) return noErr;
    if (sz > 1024 * 1024) return -1;
    AudioObjectID *ids = malloc(sz);
    if (!ids) return -1;
    st = AudioObjectGetPropertyData(obj, &a, 0, NULL, &sz, ids);
    if (st != noErr) {
        free(ids);
        return st;
    }
    *out = ids;
    *count = sz / (UInt32)sizeof(AudioObjectID);
    return noErr;
}

static void copy_device_uid(AudioObjectID dev, char *buf, size_t n) {
    if (n) buf[0] = 0;
    if (!dev) return;
    CFStringRef s = NULL;
    if (read_cfstring(dev, kAudioDevicePropertyDeviceUID, &s) == noErr && s) {
        cf_to_buf(s, buf, n);
        CFRelease(s);
    }
}

static AudioObjectID read_default(AudioObjectPropertySelector sel) {
    UInt32 id = 0;
    if (read_u32(kAudioObjectSystemObject, sel, &id) != noErr) return 0;
    return id;
}

static void read_gain(AudioObjectID dev, AudioObjectPropertyScope scope, int *have_mute, UInt32 *mute,
                      int *have_vol, UInt32 *vol_bits) {
    *have_mute = 0;
    *have_vol = 0;
    *mute = 0;
    *vol_bits = 0;
    if (!dev) return;
    AudioObjectPropertyAddress a = addr_of(kAudioDevicePropertyMute, scope);
    UInt32 m = 0;
    UInt32 sz = sizeof(m);
    if (AudioObjectGetPropertyData(dev, &a, 0, NULL, &sz, &m) == noErr) {
        *have_mute = 1;
        *mute = m;
    }
    Float32 vol = 0;
    sz = sizeof(vol);
    a.mSelector = kAudioDevicePropertyVolumeScalar;
    if (AudioObjectGetPropertyData(dev, &a, 0, NULL, &sz, &vol) == noErr) {
        *have_vol = 1;
        memcpy(vol_bits, &vol, sizeof(vol));
    }
}

typedef struct {
    AudioObjectID in_id, out_id, sys_id;
    char in_uid[128], out_uid[128], sys_uid[128];
    int in_mute_ok, out_mute_ok, in_vol_ok, out_vol_ok;
    UInt32 in_mute, out_mute, in_vol, out_vol;
    UInt32 taps[kMaxList];
    UInt32 tap_count;
    int tap_ok;
    char dev_uid[kMaxList][128];
    UInt32 dev_count;
    int dev_ok;
} Snap;

static int cmp_u32(const void *a, const void *b) {
    UInt32 x = *(const UInt32 *)a;
    UInt32 y = *(const UInt32 *)b;
    return (x > y) - (x < y);
}

static int cmp_str(const void *a, const void *b) {
    return strcmp(a, b);
}

static int take_snap(Snap *s) {
    memset(s, 0, sizeof(*s));
    s->in_id = read_default(kAudioHardwarePropertyDefaultInputDevice);
    s->out_id = read_default(kAudioHardwarePropertyDefaultOutputDevice);
    s->sys_id = read_default(kAudioHardwarePropertyDefaultSystemOutputDevice);
    copy_device_uid(s->in_id, s->in_uid, sizeof(s->in_uid));
    copy_device_uid(s->out_id, s->out_uid, sizeof(s->out_uid));
    copy_device_uid(s->sys_id, s->sys_uid, sizeof(s->sys_uid));
    read_gain(s->in_id, kAudioObjectPropertyScopeInput, &s->in_mute_ok, &s->in_mute, &s->in_vol_ok, &s->in_vol);
    read_gain(s->out_id, kAudioObjectPropertyScopeOutput, &s->out_mute_ok, &s->out_mute, &s->out_vol_ok, &s->out_vol);

    AudioObjectID *ids = NULL;
    UInt32 n = 0;
    OSStatus st = read_id_list(kAudioObjectSystemObject, kSelTapList, &ids, &n);
    if (st != noErr || n > kMaxList) {
        s->tap_ok = 0;
        free(ids);
    } else {
        s->tap_ok = 1;
        s->tap_count = n;
        if (n) memcpy(s->taps, ids, n * sizeof(UInt32));
        if (n > 1) qsort(s->taps, n, sizeof(UInt32), cmp_u32);
        free(ids);
    }

    ids = NULL;
    n = 0;
    st = read_id_list(kAudioObjectSystemObject, kAudioHardwarePropertyDevices, &ids, &n);
    if (st != noErr || n > kMaxList) {
        s->dev_ok = 0;
        free(ids);
        return -1;
    }
    s->dev_ok = 1;
    s->dev_count = n;
    for (UInt32 i = 0; i < n; i++) copy_device_uid(ids[i], s->dev_uid[i], sizeof(s->dev_uid[i]));
    if (n > 1) qsort(s->dev_uid, n, sizeof(s->dev_uid[0]), cmp_str);
    free(ids);
    return s->tap_ok ? 0 : -1;
}

static void fmt_vol(int ok, UInt32 bits, char *buf, size_t n) {
    if (!ok) {
        snprintf(buf, n, "na");
        return;
    }
    float v;
    memcpy(&v, &bits, sizeof(v));
    snprintf(buf, n, "%.6f", v);
}

static int snap_equal(const Snap *a, const Snap *b) {
    if (!a->tap_ok || !b->tap_ok || !a->dev_ok || !b->dev_ok) return 0;
    if (a->in_id != b->in_id || a->out_id != b->out_id || a->sys_id != b->sys_id) return 0;
    if (strcmp(a->in_uid, b->in_uid) || strcmp(a->out_uid, b->out_uid) || strcmp(a->sys_uid, b->sys_uid)) return 0;
    if (a->in_mute_ok != b->in_mute_ok || a->out_mute_ok != b->out_mute_ok) return 0;
    if (a->in_vol_ok != b->in_vol_ok || a->out_vol_ok != b->out_vol_ok) return 0;
    if (a->in_mute_ok && a->in_mute != b->in_mute) return 0;
    if (a->out_mute_ok && a->out_mute != b->out_mute) return 0;
    if (a->in_vol_ok && a->in_vol != b->in_vol) return 0;
    if (a->out_vol_ok && a->out_vol != b->out_vol) return 0;
    if (a->tap_count != b->tap_count || memcmp(a->taps, b->taps, a->tap_count * sizeof(UInt32))) return 0;
    if (a->dev_count != b->dev_count) return 0;
    for (UInt32 i = 0; i < a->dev_count; i++) {
        if (strcmp(a->dev_uid[i], b->dev_uid[i])) return 0;
    }
    return 1;
}

static void print_snap(const char *tag, const Snap *s) {
    char iv[32], ov[32];
    fmt_vol(s->in_vol_ok, s->in_vol, iv, sizeof(iv));
    fmt_vol(s->out_vol_ok, s->out_vol, ov, sizeof(ov));
    diag("probe default-input-%s: id=%u uid=%s mute=%s vol=%s", tag, s->in_id, s->in_uid,
         s->in_mute_ok ? (s->in_mute ? "1" : "0") : "na", iv);
    diag("probe default-output-%s: id=%u uid=%s mute=%s vol=%s", tag, s->out_id, s->out_uid,
         s->out_mute_ok ? (s->out_mute ? "1" : "0") : "na", ov);
    diag("probe default-system-%s: id=%u uid=%s", tag, s->sys_id, s->sys_uid);
    if (!s->tap_ok) {
        diag("probe taps-%s: unavailable", tag);
        return;
    }
    char list[512];
    size_t used = 0;
    list[0] = 0;
    for (UInt32 i = 0; i < s->tap_count && used + 16 < sizeof(list); i++) {
        int w = snprintf(list + used, sizeof(list) - used, "%s%u", i ? "," : "", s->taps[i]);
        if (w < 0) break;
        used += (size_t)w;
    }
    diag("probe taps-%s: count=%u ids=%s", tag, s->tap_count, s->tap_count ? list : "none");
    diag("probe devices-%s: count=%u", tag, s->dev_count);
}

static int bundle_exact(CFStringRef s) {
    if (!s) return 0;
    return CFStringCompare(s, CFSTR("com.netease.mumu.nemux.emulator"), 0) == kCFCompareEqualTo;
}

typedef struct {
    pid_t pid;
    AudioObjectID obj;
    char via[16];
} MumuMatch;

static int pid_in(const pid_t *pids, int n, pid_t pid) {
    for (int i = 0; i < n; i++) {
        if (pids[i] == pid) return 1;
    }
    return 0;
}

static int match_has(const MumuMatch *m, int n, pid_t pid) {
    for (int i = 0; i < n; i++) {
        if (m[i].pid == pid) return 1;
    }
    return 0;
}

static int find_mumu(MumuMatch *out, int cap) {
    int n = 0;
    pid_t app_pids[kMaxMatch];
    int app_n = 0;
    NSArray *apps = [NSRunningApplication runningApplicationsWithBundleIdentifier:@"com.netease.mumu.nemux.emulator"];
    for (NSRunningApplication *app in apps) {
        pid_t pid = app.processIdentifier;
        if (pid <= 0 || pid_in(app_pids, app_n, pid)) continue;
        if (app_n < kMaxMatch) app_pids[app_n++] = pid;
    }

    AudioObjectID *objs = NULL;
    UInt32 count = 0;
    OSStatus st = read_id_list(kAudioObjectSystemObject, kSelProcessList, &objs, &count);
    if (st != noErr) {
        char txt[32];
        status_text(st, txt, sizeof(txt));
        diag("prs# 读取失败 %s", txt);
    } else {
        for (UInt32 i = 0; i < count && n < cap; i++) {
            UInt32 pid_u = 0;
            if (read_u32(objs[i], kSelPID, &pid_u) != noErr || pid_u == 0) continue;
            pid_t pid = (pid_t)pid_u;
            CFStringRef bid = NULL;
            int by_bundle = 0;
            if (read_cfstring(objs[i], kSelBundle, &bid) == noErr) by_bundle = bundle_exact(bid);
            if (bid) CFRelease(bid);
            int by_app = pid_in(app_pids, app_n, pid);
            if (!by_bundle && !by_app) continue;
            if (match_has(out, n, pid)) continue;
            out[n].pid = pid;
            out[n].obj = objs[i];
            snprintf(out[n].via, sizeof(out[n].via), "%s", (by_bundle && by_app) ? "pbid+app" : (by_bundle ? "pbid" : "app"));
            n++;
        }
    }
    free(objs);
    for (int i = 0; i < app_n && n < cap; i++) {
        if (match_has(out, n, app_pids[i])) continue;
        out[n].pid = app_pids[i];
        out[n].obj = 0;
        snprintf(out[n].via, sizeof(out[n].via), "app");
        n++;
    }
    return n;
}

static const char *mic_auth_name(AVAuthorizationStatus st) {
    switch (st) {
        case AVAuthorizationStatusNotDetermined: return "not-determined";
        case AVAuthorizationStatusRestricted: return "restricted";
        case AVAuthorizationStatusDenied: return "denied";
        case AVAuthorizationStatusAuthorized: return "authorized";
        default: return "unknown";
    }
}

static const char *game_auth_name(int v) {
    if (v == 0) return "granted";
    if (v == 1) return "denied";
    if (v == 2) return "not-determined";
    return "unknown";
}

static int game_preflight(void) {
    void *lib = dlopen("/System/Library/PrivateFrameworks/TCC.framework/TCC", RTLD_LAZY);
    if (!lib) return -1;
    typedef int (*PreflightFn)(CFStringRef);
    PreflightFn fn = (PreflightFn)dlsym(lib, "TCCAccessPreflight");
    if (!fn) return -1;
    return fn(CFSTR("kTCCServiceAudioCapture"));
}

static void load_coreaudio(void) {
    dlopen("/System/Library/Frameworks/CoreAudio.framework/CoreAudio", RTLD_LAZY | RTLD_GLOBAL);
}

typedef OSStatus (*CreateTapFn)(id description, AudioObjectID *out_tap);
typedef OSStatus (*DestroyTapFn)(AudioObjectID tap);

static CreateTapFn g_create_tap = NULL;
static DestroyTapFn g_destroy_tap = NULL;

static int load_tap_syms(void) {
    load_coreaudio();
    g_create_tap = (CreateTapFn)dlsym(RTLD_DEFAULT, "AudioHardwareCreateProcessTap");
    g_destroy_tap = (DestroyTapFn)dlsym(RTLD_DEFAULT, "AudioHardwareDestroyProcessTap");
    return g_create_tap && g_destroy_tap;
}

static void sleep_ms(int ms) {
    struct timespec ts;
    ts.tv_sec = ms / 1000;
    ts.tv_nsec = (long)(ms % 1000) * 1000000L;
    nanosleep(&ts, NULL);
}

static void init_clock(void) {
    struct timeval tv;
    gettimeofday(&tv, NULL);
    uint64_t now = mach_absolute_time();
    uint64_t nanos = AudioConvertHostTimeToNanos(now);
    int64_t unix_ms = (int64_t)tv.tv_sec * 1000 + (int64_t)tv.tv_usec / 1000;
    g_unix_minus_host_ms = unix_ms - (int64_t)(nanos / 1000000ULL);
}

static int64_t host_to_unix_ms(uint64_t host) {
    uint64_t nanos = AudioConvertHostTimeToNanos(host);
    return (int64_t)(nanos / 1000000ULL) + g_unix_minus_host_ms;
}

static uint64_t host_ticks_for_ns(uint64_t ns) {
    return AudioConvertNanosToHostTime(ns);
}

static uint64_t host_ticks_for_samples(uint32_t n, double rate) {
    if (rate <= 0 || n == 0) return 0;
    double ns = (double)n * 1e9 / rate;
    if (ns < 0) ns = 0;
    return AudioConvertNanosToHostTime((uint64_t)ns);
}

typedef struct {
    uint64_t host_time;
    uint32_t frames;
    uint32_t channels;
    float samples[kMaxPacketFrames * kMaxChannels];
} Packet;

typedef struct {
    Packet slots[kRingSlots];
    atomic_uint write_index;
    atomic_uint read_index;
    atomic_uint drops;
} Ring;

typedef struct Feed {
    float *data;
    uint32_t frames;
    uint32_t offset;
} Feed;

typedef struct Stream {
    char name[8];
    Ring *ring;
    AudioStreamBasicDescription fmt;
    atomic_int format_ready;
    AudioConverterRef converter;
    float *pending;
    uint32_t pending_count;
    uint32_t pending_cap;
    uint64_t pending_host;
    int16_t *out_pcm;
    uint32_t out_count;
    uint32_t out_cap;
    uint64_t frame_host;
    double sample_rate;
    unsigned last_drops;
    atomic_int side;
    int side_logged;
    int stall_logged;
    AudioObjectID device;
    AudioDeviceIOProcID proc;
    int started;
} Stream;

static Stream g_mic;
static Stream g_game;
static AudioObjectID g_tap_id = 0;
static AudioObjectID g_agg_id = 0;
static int g_worker_started = 0;
static pthread_t g_worker;
static atomic_int g_worker_stop;
static int g_cleaned = 0;

static void free_stream(Stream *s) {
    free(s->ring);
    free(s->pending);
    free(s->out_pcm);
    s->ring = NULL;
    s->pending = NULL;
    s->out_pcm = NULL;
}

static int stream_prepare(Stream *s, const char *name) {
    memset(s, 0, sizeof(*s));
    snprintf(s->name, sizeof(s->name), "%s", name);
    s->ring = calloc(1, sizeof(Ring));
    s->pending_cap = 160000;
    s->pending = calloc(s->pending_cap, sizeof(float));
    s->out_cap = 4096;
    s->out_pcm = calloc(s->out_cap, sizeof(int16_t));
    if (!s->ring || !s->pending || !s->out_pcm) {
        free_stream(s);
        return -1;
    }
    return 0;
}

static int format_ok(const AudioStreamBasicDescription *fmt) {
    if (fmt->mFormatID != kAudioFormatLinearPCM) return 0;
    if (fmt->mChannelsPerFrame == 0 || fmt->mChannelsPerFrame > kMaxChannels) return 0;
    if (fmt->mBytesPerFrame == 0) return 0;
    if (fmt->mSampleRate < 8000 || fmt->mSampleRate > 192000) return 0;
    if (fmt->mFormatFlags & kAudioFormatFlagIsBigEndian) return 0;
    int is_float = (fmt->mFormatFlags & kAudioFormatFlagIsFloat) != 0;
    if (is_float) return fmt->mBitsPerChannel == 32;
    return fmt->mBitsPerChannel == 16 || fmt->mBitsPerChannel == 32;
}

static const uint8_t *sample_ptr(const AudioBufferList *abl, const AudioStreamBasicDescription *fmt,
                                 uint32_t frame, uint32_t ch) {
    int non_int = (fmt->mFormatFlags & kAudioFormatFlagIsNonInterleaved) != 0;
    uint32_t bps = fmt->mBitsPerChannel / 8;
    if (bps == 0) return NULL;
    if (non_int) {
        if (ch >= abl->mNumberBuffers) return NULL;
        const uint8_t *base = abl->mBuffers[ch].mData;
        if (!base) return NULL;
        return base + (size_t)frame * fmt->mBytesPerFrame;
    }
    if (abl->mNumberBuffers == 0) return NULL;
    const uint8_t *base = abl->mBuffers[0].mData;
    if (!base) return NULL;
    return base + (size_t)frame * fmt->mBytesPerFrame + (size_t)ch * bps;
}

static float sample_float(const uint8_t *p, const AudioStreamBasicDescription *fmt) {
    if (!p) return 0;
    if (fmt->mFormatFlags & kAudioFormatFlagIsFloat) {
        float f;
        memcpy(&f, p, 4);
        return f;
    }
    if (fmt->mBitsPerChannel == 16) {
        int16_t s;
        memcpy(&s, p, 2);
        return (float)s / 32768.0f;
    }
    int32_t s;
    memcpy(&s, p, 4);
    return (float)s / 2147483648.0f;
}

static void enqueue(Stream *s, const AudioBufferList *abl, uint64_t host) {
    if (!abl || abl->mNumberBuffers == 0) return;
    const AudioStreamBasicDescription *fmt = &s->fmt;
    int non_int = (fmt->mFormatFlags & kAudioFormatFlagIsNonInterleaved) != 0;
    uint32_t channels = fmt->mChannelsPerFrame;
    if (channels == 0 || fmt->mBytesPerFrame == 0) {
        atomic_fetch_add_explicit(&s->ring->drops, 1, memory_order_relaxed);
        return;
    }
    uint32_t frames = 0;
    if (non_int) {
        if (!abl->mBuffers[0].mData) return;
        frames = abl->mBuffers[0].mDataByteSize / fmt->mBytesPerFrame;
        if (abl->mNumberBuffers < channels) {
            atomic_fetch_add_explicit(&s->ring->drops, 1, memory_order_relaxed);
            return;
        }
    } else {
        if (!abl->mBuffers[0].mData) return;
        frames = abl->mBuffers[0].mDataByteSize / fmt->mBytesPerFrame;
    }
    if (frames == 0) return;
    if (frames > kMaxPacketFrames || channels > kMaxChannels) {
        atomic_fetch_add_explicit(&s->ring->drops, 1, memory_order_relaxed);
        return;
    }
    Ring *ring = s->ring;
    unsigned w = atomic_load_explicit(&ring->write_index, memory_order_relaxed);
    unsigned r = atomic_load_explicit(&ring->read_index, memory_order_acquire);
    if (w - r >= kRingSlots) {
        atomic_fetch_add_explicit(&ring->drops, 1, memory_order_relaxed);
        return;
    }
    Packet *pkt = &ring->slots[w % kRingSlots];
    pkt->host_time = host;
    pkt->frames = frames;
    pkt->channels = channels;
    if (!non_int && (fmt->mFormatFlags & kAudioFormatFlagIsFloat) && fmt->mBitsPerChannel == 32 &&
        fmt->mBytesPerFrame == channels * 4) {
        memcpy(pkt->samples, abl->mBuffers[0].mData, (size_t)frames * channels * sizeof(float));
    } else {
        for (uint32_t i = 0; i < frames; i++) {
            for (uint32_t c = 0; c < channels; c++) {
                pkt->samples[i * channels + c] = sample_float(sample_ptr(abl, fmt, i, c), fmt);
            }
        }
    }
    atomic_store_explicit(&ring->write_index, w + 1, memory_order_release);
}

static OSStatus capture_ioproc(AudioObjectID dev, const AudioTimeStamp *now,
                               const AudioBufferList *in_input, const AudioTimeStamp *in_time,
                               AudioBufferList *out_output, const AudioTimeStamp *out_time,
                               void *client) {
    (void)dev;
    Stream *s = client;
    if (!atomic_load_explicit(&s->format_ready, memory_order_acquire)) return noErr;
    const AudioBufferList *abl = NULL;
    const AudioTimeStamp *ts = NULL;
    int side = 0;
    if (in_input && in_input->mNumberBuffers > 0 && in_input->mBuffers[0].mDataByteSize > 0) {
        abl = in_input;
        ts = in_time ? in_time : now;
        side = 1;
    } else if (out_output && out_output->mNumberBuffers > 0 && out_output->mBuffers[0].mData &&
               out_output->mBuffers[0].mDataByteSize > 0) {
        abl = out_output;
        ts = out_time ? out_time : now;
        side = 2;
    } else {
        return noErr;
    }
    atomic_store_explicit(&s->side, side, memory_order_relaxed);
    uint64_t host = mach_absolute_time();
    if (ts && (ts->mFlags & kAudioTimeStampHostTimeValid)) host = ts->mHostTime;
    enqueue(s, abl, host);
    return noErr;
}

static OSStatus feed_cb(AudioConverterRef conv, UInt32 *io_packets, AudioBufferList *io_data,
                        AudioStreamPacketDescription **out_desc, void *user) {
    (void)conv;
    if (out_desc) *out_desc = NULL;
    Feed *f = user;
    uint32_t remain = f->frames - f->offset;
    if (remain == 0) {
        *io_packets = 0;
        io_data->mBuffers[0].mData = NULL;
        io_data->mBuffers[0].mDataByteSize = 0;
        return 1;
    }
    uint32_t give = remain;
    if (give > *io_packets) give = *io_packets;
    io_data->mNumberBuffers = 1;
    io_data->mBuffers[0].mNumberChannels = 1;
    io_data->mBuffers[0].mData = f->data + f->offset;
    io_data->mBuffers[0].mDataByteSize = give * (UInt32)sizeof(float);
    f->offset += give;
    *io_packets = give;
    return noErr;
}

static int make_converter(Stream *s) {
    AudioStreamBasicDescription in;
    memset(&in, 0, sizeof(in));
    in.mSampleRate = s->sample_rate;
    in.mFormatID = kAudioFormatLinearPCM;
    in.mFormatFlags = kAudioFormatFlagIsFloat | kAudioFormatFlagIsPacked;
    in.mBitsPerChannel = 32;
    in.mChannelsPerFrame = 1;
    in.mBytesPerFrame = 4;
    in.mFramesPerPacket = 1;
    in.mBytesPerPacket = 4;
    AudioStreamBasicDescription out;
    memset(&out, 0, sizeof(out));
    out.mSampleRate = 16000;
    out.mFormatID = kAudioFormatLinearPCM;
    out.mFormatFlags = kAudioFormatFlagIsSignedInteger | kAudioFormatFlagIsPacked;
    out.mBitsPerChannel = 16;
    out.mChannelsPerFrame = 1;
    out.mBytesPerFrame = 2;
    out.mFramesPerPacket = 1;
    out.mBytesPerPacket = 2;
    OSStatus st = AudioConverterNew(&in, &out, &s->converter);
    if (st != noErr) return st;
    UInt32 q = kAudioConverterQuality_Medium;
    AudioConverterSetProperty(s->converter, kAudioConverterSampleRateConverterQuality, sizeof(q), &q);
    return noErr;
}

static int convert_some(Stream *s) {
    if (!s->converter || s->sample_rate <= 0) return 0;
    uint32_t need = (uint32_t)(320.0 * (s->sample_rate / 16000.0) + 64.0);
    if (need < 320) need = 320;
    if (s->pending_count < need) return 0;
    if (s->out_count >= s->out_cap) return 0;
    uint32_t room = s->out_cap - s->out_count;
    if (room > 512) room = 512;
    Feed feed;
    feed.data = s->pending;
    feed.frames = s->pending_count;
    feed.offset = 0;
    int16_t tmp[512];
    AudioBufferList abl;
    memset(&abl, 0, sizeof(abl));
    abl.mNumberBuffers = 1;
    abl.mBuffers[0].mNumberChannels = 1;
    abl.mBuffers[0].mDataByteSize = room * (UInt32)sizeof(int16_t);
    abl.mBuffers[0].mData = tmp;
    UInt32 packets = room;
    if (s->out_count == 0) s->frame_host = s->pending_host;
    AudioConverterFillComplexBuffer(s->converter, feed_cb, &feed, &packets, &abl, NULL);
    if (feed.offset > 0) {
        uint32_t left = s->pending_count - feed.offset;
        memmove(s->pending, s->pending + feed.offset, left * sizeof(float));
        s->pending_count = left;
        s->pending_host += host_ticks_for_samples(feed.offset, s->sample_rate);
    }
    if (packets > room) packets = room;
    if (packets > 0) {
        memcpy(s->out_pcm + s->out_count, tmp, packets * sizeof(int16_t));
        s->out_count += packets;
        while (s->out_count >= kFrameSamples) {
            if (emit_frame(s->name, host_to_unix_ms(s->frame_host), s->out_pcm) != 0) return 1;
            memmove(s->out_pcm, s->out_pcm + kFrameSamples, (s->out_count - kFrameSamples) * sizeof(int16_t));
            s->out_count -= kFrameSamples;
            s->frame_host += host_ticks_for_ns(20000000ULL);
        }
    }
    if (feed.offset == 0 && packets == 0) {
        uint32_t drop = need / 2;
        if (drop > s->pending_count) drop = s->pending_count;
        if (drop == 0) return 0;
        uint32_t left = s->pending_count - drop;
        memmove(s->pending, s->pending + drop, left * sizeof(float));
        s->pending_count = left;
        s->pending_host += host_ticks_for_samples(drop, s->sample_rate);
        AudioConverterReset(s->converter);
        if (!s->stall_logged) {
            diag("%s AudioConverter 未消耗输入，已丢弃一段并重置", s->name);
            s->stall_logged = 1;
        }
        return 1;
    }
    return feed.offset > 0 || packets > 0;
}

static int pop_downmix(Stream *s) {
    Ring *ring = s->ring;
    unsigned r = atomic_load_explicit(&ring->read_index, memory_order_relaxed);
    unsigned w = atomic_load_explicit(&ring->write_index, memory_order_acquire);
    if (r == w) return 0;
    Packet *pkt = &ring->slots[r % kRingSlots];
    uint32_t frames = pkt->frames;
    uint32_t ch = pkt->channels;
    uint64_t host = pkt->host_time;
    if (frames == 0 || ch == 0 || frames > kMaxPacketFrames || ch > kMaxChannels ||
        s->pending_count + frames > s->pending_cap) {
        atomic_fetch_add_explicit(&ring->drops, 1, memory_order_relaxed);
        atomic_store_explicit(&ring->read_index, r + 1, memory_order_release);
        return 1;
    }
    if (s->pending_count > 0 && s->sample_rate > 0) {
        uint64_t expected = s->pending_host + host_ticks_for_samples(s->pending_count, s->sample_rate);
        uint64_t diff = host > expected ? host - expected : expected - host;
        if (diff > host_ticks_for_ns(80000000ULL)) {
            s->pending_count = 0;
            s->out_count = 0;
            if (s->converter) AudioConverterReset(s->converter);
        }
    }
    if (s->pending_count == 0) s->pending_host = host;
    for (uint32_t i = 0; i < frames; i++) {
        float sum = 0;
        for (uint32_t c = 0; c < ch; c++) sum += pkt->samples[i * (uint32_t)ch + c];
        s->pending[s->pending_count++] = sum / (float)ch;
    }
    atomic_store_explicit(&ring->read_index, r + 1, memory_order_release);
    return 1;
}

static int pump_stream(Stream *s) {
    if (!s->ring) return 0;
    unsigned drops = atomic_load_explicit(&s->ring->drops, memory_order_relaxed);
    if (drops >= s->last_drops + 50) {
        diag("%s 缓冲已满，累计丢弃 %u 块", s->name, drops);
        s->last_drops = drops;
    }
    int side = atomic_load_explicit(&s->side, memory_order_relaxed);
    if (side && !s->side_logged) {
        diag("%s 回调数据在%s", s->name, side == 1 ? "输入" : "输出");
        s->side_logged = 1;
    }
    int did = 0;
    if (convert_some(s)) did = 1;
    if (pop_downmix(s)) did = 1;
    if (convert_some(s)) did = 1;
    return did;
}

static void *worker_main(void *arg) {
    (void)arg;
    pthread_setname_np("capture-writer");
    while (!atomic_load_explicit(&g_worker_stop, memory_order_acquire)) {
        int did = pump_stream(&g_mic) | pump_stream(&g_game);
        if (!did) sleep_ms(2);
    }
    for (int i = 0; i < 200; i++) {
        if (!(pump_stream(&g_mic) | pump_stream(&g_game))) break;
    }
    return NULL;
}

static void cleanup_audio(void) {
    if (g_cleaned) return;
    g_cleaned = 1;
    if (g_mic.started && g_mic.device) AudioDeviceStop(g_mic.device, g_mic.proc);
    if (g_game.started && g_game.device) AudioDeviceStop(g_game.device, g_game.proc);
    g_mic.started = 0;
    g_game.started = 0;
    atomic_store_explicit(&g_worker_stop, 1, memory_order_release);
    if (g_worker_started) {
        pthread_join(g_worker, NULL);
        g_worker_started = 0;
    }
    if (g_mic.ring) {
        unsigned d = atomic_load_explicit(&g_mic.ring->drops, memory_order_relaxed);
        if (d) diag("mic 累计丢弃 %u 块", d);
    }
    if (g_game.ring) {
        unsigned d = atomic_load_explicit(&g_game.ring->drops, memory_order_relaxed);
        if (d) diag("game 累计丢弃 %u 块", d);
    }
    if (g_mic.proc && g_mic.device) AudioDeviceDestroyIOProcID(g_mic.device, g_mic.proc);
    if (g_game.proc && g_game.device) AudioDeviceDestroyIOProcID(g_game.device, g_game.proc);
    g_mic.proc = NULL;
    g_game.proc = NULL;
    if (g_agg_id) {
        OSStatus st = AudioHardwareDestroyAggregateDevice(g_agg_id);
        if (st != noErr) {
            char txt[32];
            status_text(st, txt, sizeof(txt));
            diag("销毁聚合设备失败 %s", txt);
        }
        g_agg_id = 0;
    }
    if (g_tap_id && g_destroy_tap) {
        OSStatus st = g_destroy_tap(g_tap_id);
        if (st != noErr) {
            char txt[32];
            status_text(st, txt, sizeof(txt));
            diag("销毁 tap 失败 %s", txt);
        }
        g_tap_id = 0;
    }
    if (g_mic.converter) AudioConverterDispose(g_mic.converter);
    if (g_game.converter) AudioConverterDispose(g_game.converter);
    g_mic.converter = NULL;
    g_game.converter = NULL;
    free_stream(&g_mic);
    free_stream(&g_game);
}

static OSStatus read_format(AudioObjectID dev, AudioObjectPropertyScope scope, AudioStreamBasicDescription *out) {
    AudioObjectPropertyAddress a = addr_of(kAudioDevicePropertyStreamFormat, scope);
    UInt32 sz = sizeof(*out);
    memset(out, 0, sizeof(*out));
    return AudioObjectGetPropertyData(dev, &a, 0, NULL, &sz, out);
}

static int read_usable_format(AudioObjectID dev, AudioStreamBasicDescription *out) {
    if (read_format(dev, kAudioObjectPropertyScopeInput, out) == noErr && format_ok(out)) return 0;
    if (read_format(dev, kAudioObjectPropertyScopeOutput, out) == noErr && format_ok(out)) return 0;
    return -1;
}

static void log_format(const char *name, const AudioStreamBasicDescription *fmt) {
    const char *kind = (fmt->mFormatFlags & kAudioFormatFlagIsFloat) ? "float" : "int";
    diag("%s 格式 %.0fHz %uch %s%u", name, fmt->mSampleRate, fmt->mChannelsPerFrame, kind, fmt->mBitsPerChannel);
}

static int attach_converter(Stream *s, const AudioStreamBasicDescription *fmt) {
    s->fmt = *fmt;
    s->sample_rate = fmt->mSampleRate;
    OSStatus st = make_converter(s);
    if (st != noErr) {
        char txt[32];
        status_text(st, txt, sizeof(txt));
        diag("%s AudioConverter 失败 %s", s->name, txt);
        return -1;
    }
    atomic_store_explicit(&s->format_ready, 1, memory_order_release);
    st = AudioDeviceCreateIOProcID(s->device, capture_ioproc, s, &s->proc);
    if (st != noErr) {
        char txt[32];
        status_text(st, txt, sizeof(txt));
        diag("%s 创建 IOProc 失败 %s", s->name, txt);
        return -1;
    }
    return 0;
}

static int string_prop(AudioObjectID obj, AudioObjectPropertySelector sel, char *buf, size_t n) {
    CFStringRef s = NULL;
    if (read_cfstring(obj, sel, &s) != noErr || !s) return -1;
    int rc = cf_to_buf(s, buf, n);
    CFRelease(s);
    return rc;
}

static int start_game(const MumuMatch *matches, int n) {
    Class cls = NSClassFromString(@"CATapDescription");
    SEL init_sel = sel_registerName("initMonoMixdownOfProcesses:");
    if (!cls || ![cls instancesRespondToSelector:init_sel] || !g_create_tap) {
        diag("game 缺少 CATapDescription 或 CreateProcessTap");
        return 1;
    }
    NSMutableArray *pids = [[NSMutableArray alloc] init];
    for (int i = 0; i < n; i++) {
        [pids addObject:[NSNumber numberWithInt:(int)matches[i].pid]];
        diag("game 匹配 pid=%d object=%u via=%s", (int)matches[i].pid, matches[i].obj, matches[i].via);
    }
    id desc = [cls alloc];
    desc = ((id (*)(id, SEL, id))objc_msgSend)(desc, init_sel, pids);
    [pids release];
    if (!desc) {
        diag("game initMonoMixdownOfProcesses: 失败");
        return 1;
    }
    ((void (*)(id, SEL, NSInteger))objc_msgSend)(desc, sel_registerName("setMuteBehavior:"), (NSInteger)0);
    ((void (*)(id, SEL, BOOL))objc_msgSend)(desc, sel_registerName("setPrivate:"), (BOOL)YES);
    ((void (*)(id, SEL, id))objc_msgSend)(desc, sel_registerName("setName:"), @"WerewolfCapture");
    id uuid = ((id (*)(id, SEL))objc_msgSend)(desc, sel_registerName("UUID"));
    if (!uuid) {
        uuid = [NSUUID UUID];
        ((void (*)(id, SEL, id))objc_msgSend)(desc, sel_registerName("setUUID:"), uuid);
    }
    NSString *uuid_str = [uuid UUIDString];
    char tap_uid[128];
    snprintf(tap_uid, sizeof(tap_uid), "%s", uuid_str ? [uuid_str UTF8String] : "");
    AudioObjectID tap = 0;
    OSStatus st = g_create_tap(desc, &tap);
    [desc release];
    if (st != noErr || tap == 0) {
        char txt[32];
        status_text(st, txt, sizeof(txt));
        int auth = game_preflight();
        if (auth == 0) {
            diag("game 创建 tap 失败 %s", txt);
            return 1;
        }
        diag("game 创建 tap 失败 %s。请到「系统设置 → 隐私与安全性 → 系统音频录制」允许 Capture（local.werewolf.capture）。", txt);
        return kExitPerm;
    }
    g_tap_id = tap;
    char hal_uid[128];
    if (string_prop(tap, kSelTapUID, hal_uid, sizeof(hal_uid)) == 0 && hal_uid[0]) {
        snprintf(tap_uid, sizeof(tap_uid), "%s", hal_uid);
        diag("game tap uid 来自 tuid");
    } else if (string_prop(tap, kAudioDevicePropertyDeviceUID, hal_uid, sizeof(hal_uid)) == 0 && hal_uid[0]) {
        snprintf(tap_uid, sizeof(tap_uid), "%s", hal_uid);
        diag("game tap uid 来自 uid");
    } else {
        diag("game tap uid 来自描述 UUID");
    }
    NSString *agg_uid = [[NSUUID UUID] UUIDString];
    NSDictionary *sub = [NSDictionary dictionaryWithObjectsAndKeys:
                                      [NSString stringWithUTF8String:tap_uid], @"uid",
                                      [NSNumber numberWithBool:NO], @"drift", nil];
    NSDictionary *agg = [NSDictionary dictionaryWithObjectsAndKeys:
                                      @"WerewolfCapture", @"name",
                                      agg_uid, @"uid",
                                      [NSNumber numberWithBool:YES], @"private",
                                      [NSNumber numberWithBool:NO], @"stacked",
                                      [NSNumber numberWithBool:NO], @"tapautostart",
                                      [NSArray arrayWithObject:sub], @"taps",
                                      [NSArray array], @"subdevices", nil];
    AudioObjectID agg_id = 0;
    st = AudioHardwareCreateAggregateDevice((CFDictionaryRef)agg, &agg_id);
    if (st != noErr || agg_id == 0) {
        char txt[32];
        status_text(st, txt, sizeof(txt));
        diag("game 仅含 tap 的私有聚合设备无法建立（%s）。不改用全局采集，不改默认设备。", txt);
        return kExitClock;
    }
    g_agg_id = agg_id;
    g_game.device = agg_id;
    AudioStreamBasicDescription fmt;
    int got = -1;
    for (int i = 0; i < 10; i++) {
        got = read_usable_format(agg_id, &fmt);
        if (got == 0) break;
        sleep_ms(50);
    }
    if (got != 0) {
        diag("game 仅含 tap 的私有聚合设备没有可用时钟或格式。不改用全局采集，不改默认设备。");
        return kExitClock;
    }
    log_format("game", &fmt);
    if (attach_converter(&g_game, &fmt) != 0) return 1;
    diag("game tap 已建，muteBehavior=0 private=1，未改默认设备");
    return 0;
}

static int start_mic(void) {
    AudioObjectID dev = read_default(kAudioHardwarePropertyDefaultInputDevice);
    if (!dev) {
        diag("mic 没有默认输入设备，不采集");
        return 1;
    }
    g_mic.device = dev;
    char uid[128];
    copy_device_uid(dev, uid, sizeof(uid));
    diag("mic 只读默认输入 id=%u uid=%s", dev, uid);
    AudioStreamBasicDescription fmt;
    if (read_format(dev, kAudioObjectPropertyScopeInput, &fmt) != noErr || !format_ok(&fmt)) {
        diag("mic 默认输入格式不可用");
        return 1;
    }
    log_format("mic", &fmt);
    if (attach_converter(&g_mic, &fmt) != 0) return 1;
    return 0;
}

static int ensure_mic_permission(void) {
    AVAuthorizationStatus st = [AVCaptureDevice authorizationStatusForMediaType:AVMediaTypeAudio];
    diag("mic 权限 %s", mic_auth_name(st));
    if (st == AVAuthorizationStatusAuthorized) return 0;
    if (st == AVAuthorizationStatusDenied || st == AVAuthorizationStatusRestricted) {
        diag("mic 权限被拒绝。请到「系统设置 → 隐私与安全性 → 麦克风」允许 Capture（local.werewolf.capture）。");
        return kExitPerm;
    }
    [NSApplication sharedApplication];
    [NSApp setActivationPolicy:NSApplicationActivationPolicyAccessory];
    [NSApp activateIgnoringOtherApps:YES];
    __block BOOL granted = NO;
    __block BOOL done = NO;
    [AVCaptureDevice requestAccessForMediaType:AVMediaTypeAudio completionHandler:^(BOOL ok) {
        granted = ok;
        done = YES;
    }];
    NSDate *deadline = [NSDate dateWithTimeIntervalSinceNow:180];
    while (!done && [deadline timeIntervalSinceNow] > 0) {
        [[NSRunLoop currentRunLoop] runUntilDate:[NSDate dateWithTimeIntervalSinceNow:0.05]];
    }
    if (!granted) {
        diag("mic 权限被拒绝。请到「系统设置 → 隐私与安全性 → 麦克风」允许 Capture（local.werewolf.capture）。");
        return kExitPerm;
    }
    return 0;
}

static void on_signal(int sig) {
    if (g_stop) {
        signal(sig, SIG_DFL);
        raise(sig);
        return;
    }
    g_stop = 1;
}

static int stdin_already_closed(void) {
    struct pollfd p;
    p.fd = STDIN_FILENO;
    p.events = POLLIN;
    p.revents = 0;
    int rc = poll(&p, 1, 0);
    if (rc < 0) return 0;
    if (p.revents & (POLLHUP | POLLERR | POLLNVAL)) return 1;
    if (p.revents & POLLIN) {
        char buf[256];
        ssize_t n = read(STDIN_FILENO, buf, sizeof(buf));
        if (n == 0) return 1;
    }
    return 0;
}

static void print_input_devices(void) {
    AudioObjectID *ids = NULL;
    UInt32 n = 0;
    if (read_id_list(kAudioObjectSystemObject, kAudioHardwarePropertyDevices, &ids, &n) != noErr) {
        diag("probe 设备列表读取失败");
        return;
    }
    for (UInt32 i = 0; i < n; i++) {
        AudioObjectPropertyAddress a = addr_of(kAudioDevicePropertyStreams, kAudioObjectPropertyScopeInput);
        UInt32 sz = 0;
        if (AudioObjectGetPropertyDataSize(ids[i], &a, 0, NULL, &sz) != noErr || sz == 0) continue;
        CFStringRef name = NULL;
        char name_buf[128] = {0};
        char uid[128] = {0};
        AudioObjectPropertyAddress na = addr_of(kAudioObjectPropertyName, kAudioObjectPropertyScopeGlobal);
        UInt32 nsz = sizeof(name);
        if (AudioObjectGetPropertyData(ids[i], &na, 0, NULL, &nsz, &name) == noErr && name) {
            cf_to_buf(name, name_buf, sizeof(name_buf));
            CFRelease(name);
        }
        copy_device_uid(ids[i], uid, sizeof(uid));
        diag("probe input: id=%u name=%s uid=%s", ids[i], name_buf, uid);
    }
    free(ids);
}

static int cmd_probe(void) {
    @autoreleasepool {
        load_coreaudio();
        Snap before, after;
        if (take_snap(&before) != 0) {
            diag("probe 无法读取默认设备或 tap 列表");
            return 1;
        }
        int syms = load_tap_syms();
        Class cls = NSClassFromString(@"CATapDescription");
        int has_init = cls && [cls instancesRespondToSelector:sel_registerName("initMonoMixdownOfProcesses:")];
        int has_mute = cls && [cls instancesRespondToSelector:sel_registerName("setMuteBehavior:")];
        int has_priv = cls && [cls instancesRespondToSelector:sel_registerName("setPrivate:")];
        NSString *bundle = [[NSBundle mainBundle] bundleIdentifier];
        diag("probe bundle=%s", bundle ? [bundle UTF8String] : "(none)");
        diag("probe symbol-create-tap: %s", syms ? "yes" : "no");
        diag("probe CATapDescription: %s", (has_init && has_mute && has_priv) ? "yes" : "no");
        AVAuthorizationStatus mic = [AVCaptureDevice authorizationStatusForMediaType:AVMediaTypeAudio];
        int game = game_preflight();
        diag("probe mic-auth: %s", mic_auth_name(mic));
        diag("probe game-auth: %d %s", game, game_auth_name(game));
        print_input_devices();
        MumuMatch matches[kMaxMatch];
        int n = find_mumu(matches, kMaxMatch);
        diag("probe mumu-match: %d", n);
        for (int i = 0; i < n; i++) {
            diag("probe mumu: pid=%d object=%u via=%s", (int)matches[i].pid, matches[i].obj, matches[i].via);
        }
        if (take_snap(&after) != 0) {
            diag("probe 结束后无法读取默认设备或 tap 列表");
            return 1;
        }
        print_snap("before", &before);
        print_snap("after", &after);
        int same = snap_equal(&before, &after);
        diag("probe unchanged: %s", same ? "yes" : "no");
        if (!syms || !has_init || !has_mute || !has_priv) return 1;
        return same ? 0 : 1;
    }
}

static int cmd_selftest(void) {
    diag("selftest 不打开设备，输出合成 mic 与 game");
    struct timeval tv;
    gettimeofday(&tv, NULL);
    int64_t t0 = (int64_t)tv.tv_sec * 1000 + (int64_t)tv.tv_usec / 1000;
    int16_t mic[kFrameSamples];
    int16_t game[kFrameSamples];
    for (int frame = 0; frame < 2; frame++) {
        for (int i = 0; i < kFrameSamples; i++) {
            float t = (float)(frame * kFrameSamples + i) / 16000.0f;
            mic[i] = (int16_t)(sinf(2.0f * 3.14159265f * 440.0f * t) * 8000.0f);
            game[i] = (int16_t)(sinf(2.0f * 3.14159265f * 880.0f * t) * 5000.0f);
        }
        if (frame == 0 && memcmp(mic, game, sizeof(mic)) == 0) {
            diag("selftest 两路波形相同");
            return 1;
        }
        if (frame == 0) {
            char b64[900];
            size_t n = b64_encode((const uint8_t *)mic, kFrameBytes, b64, sizeof(b64));
            if (n != 856) {
                diag("selftest base64 长度 %zu", n);
                return 1;
            }
        }
        if (emit_frame("mic", t0 + frame * 20, mic) != 0) return 1;
        if (emit_frame("game", t0 + frame * 20, game) != 0) return 1;
    }
    return 0;
}

static int cmd_run(void) {
    @autoreleasepool {
        g_cleaned = 0;
        g_stop = 0;
        if (stdin_already_closed()) {
            diag("stdin 已关闭，不开始采集");
            return 0;
        }
        struct sigaction sa;
        memset(&sa, 0, sizeof(sa));
        sa.sa_handler = on_signal;
        sigaction(SIGINT, &sa, NULL);
        sigaction(SIGTERM, &sa, NULL);
        signal(SIGPIPE, SIG_IGN);
        if (!load_tap_syms()) {
            diag("缺少 AudioHardwareCreateProcessTap");
            return 1;
        }
        int rc = ensure_mic_permission();
        if (rc) return rc;
        int gauth = game_preflight();
        diag("game 权限预检 %d %s", gauth, game_auth_name(gauth));
        if (gauth == 1) {
            diag("game 权限被拒绝。请到「系统设置 → 隐私与安全性 → 系统音频录制」允许 Capture（local.werewolf.capture）。");
            return kExitPerm;
        }
        MumuMatch matches[kMaxMatch];
        int n = find_mumu(matches, kMaxMatch);
        if (n <= 0) {
            diag("game 未找到 %s 自身进程，不创建 tap。", kBundleID);
            return kExitNoProc;
        }
        init_clock();
        if (stream_prepare(&g_mic, "mic") || stream_prepare(&g_game, "game")) {
            diag("内存不足");
            cleanup_audio();
            return 1;
        }
        rc = start_game(matches, n);
        if (rc) {
            cleanup_audio();
            return rc;
        }
        rc = start_mic();
        if (rc) {
            cleanup_audio();
            return rc;
        }
        atomic_store_explicit(&g_worker_stop, 0, memory_order_relaxed);
        if (pthread_create(&g_worker, NULL, worker_main, NULL) != 0) {
            diag("无法创建写出线程");
            cleanup_audio();
            return 1;
        }
        g_worker_started = 1;
        OSStatus st = AudioDeviceStart(g_mic.device, g_mic.proc);
        if (st != noErr) {
            char txt[32];
            status_text(st, txt, sizeof(txt));
            diag("mic 启动失败 %s", txt);
            cleanup_audio();
            return 1;
        }
        g_mic.started = 1;
        st = AudioDeviceStart(g_game.device, g_game.proc);
        if (st != noErr) {
            char txt[32];
            status_text(st, txt, sizeof(txt));
            diag("game 仅含 tap 的私有聚合设备无法启动（%s）。不改用全局采集，不改默认设备。", txt);
            cleanup_audio();
            return kExitClock;
        }
        g_game.started = 1;
        diag("run 开始，等待 SIGINT、SIGTERM 或 stdin 关闭");
        while (!g_stop) {
            struct pollfd p;
            p.fd = STDIN_FILENO;
            p.events = POLLIN;
            p.revents = 0;
            int pr = poll(&p, 1, 200);
            if (pr < 0) {
                if (errno == EINTR) continue;
                break;
            }
            if (pr == 0) continue;
            if (p.revents & (POLLHUP | POLLERR | POLLNVAL)) break;
            if (p.revents & POLLIN) {
                char buf[512];
                ssize_t got = read(STDIN_FILENO, buf, sizeof(buf));
                if (got == 0) break;
                if (got < 0 && errno != EINTR) break;
            }
        }
        diag("run 停止");
        cleanup_audio();
        return 0;
    }
}

int main(int argc, char **argv) {
    @autoreleasepool {
        if (argc == 2 && strcmp(argv[1], "selftest") == 0) return cmd_selftest();
        if (argc == 2 && strcmp(argv[1], "probe") == 0) return cmd_probe();
        if (argc == 2 && strcmp(argv[1], "run") == 0) return cmd_run();
        diag("用法: Capture probe|selftest|run");
        return 1;
    }
}
