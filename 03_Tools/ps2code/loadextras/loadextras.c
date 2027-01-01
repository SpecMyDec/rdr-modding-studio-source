/* More characters and props on the PS2 load screen (Level > Load screen; part of the "loadhold" code mod).
 *
 * How the game draws its one character (SLUS_205.00, read from the code 2026-12-18; the show object is s3, its
 * parsed .lsh from +0x6B0):
 *   setup 0x002247B0:  0x00140320(skeleton ref +0xE0, code)  -- the skeleton by the character's code
 *                      0x00219E70(0x24) -> 0x00140A38(skel, 0x41, 0); skel+0x20 = vtable 0x00507908; vt[3](skel, ref, 0)
 *                      0x0021C2F8(code, models, &count, 0, lod distances, &rsc, &rnt, buf, flag, attach +0x124, 0, 0, -1)
 *                          "<code>_lods" loaded, its models built (models[0] = the body -> +0xD8)
 *                      0x003B8530("<code>_face", 8, 0x112) -> +0xDC  (after 0x003BE660(2))
 *                      0x002CEF50(loop animation, 0) -> +0xF0
 *   draw (the show's frame 0x002223E8):
 *                      0x002D5818(pose, channels, storage); 0x002CF530(anim, pose, f12 = phase 0..1)
 *                      0x002D55B8(pose, skel, 1); bones past the animation's set to identity (0x50 bytes each)
 *                      0x00140FC8(skel); 0x003BF568(world matrix); 0x003B66F8(body, *(skel+8), *(body+4), 0)
 *                      hat (attach[0]) and face: 0x001411D0(skel, "head", 0, 0) -> bone; 0x001448E8(out, bone, world);
 *                      0x003BF568(out); 0x003B6528(model, *(model+4), 0)
 *                      phase += 30 / frames * dt (f29 of the frame)
 *   a matrix is 3 x 4 floats: the x, y and z axes, then the position (a point p goes to p.x X + p.y Y + p.z Z + P).
 *
 * This code does the same for up to NX more characters and NP props, each placed in the main character's own
 * space. The level's .lsh gives them, one text field each (registered by lx_register, emptied before each parse):
 *   Extra1..4   "<code>,<loop animation>,<x>,<y>,<z>,<turn degrees>[,<phase 0..1>[,<scale>]]"
 *   Prop1..8    "<model>,<x>,<y>,<z>,<pitch>,<turn>,<roll>[,<scale>[,<owner 0 main / 1-4 extra>[,<bone>]]]"
 * A prop's rotation: roll (z), then pitch (x), then turn (y). With a bone it rides that bone of its owner.
 */
#include "loadextras.h"

/* ---- the game's routines */
#define FN(addr, ret, args) ((ret(*) args)(addr))
#define REG_FIELD   FN(0x00100888, u8 *, (void *, s32, const char *, void *, s32, s32))
#define SKEL_REF    FN(0x00140320, void, (void *, const char *))
#define ALLOC       FN(0x00219E70, void *, (s32))
#define SKEL_INIT   FN(0x00140A38, void, (void *, s32, s32))
#define LODS_LOAD   FN(0x0021C2F8, s32, (const char *, void *, s32 *, s32, void *, void **, void **, void *, \
                                         u8 *, void *, s64, s64, s64))
#define RSC_FREE    FN(0x0025E858, void, (void *))
#define POOL        FN(0x003BE660, s32, (s32))
#define MODEL_GET   FN(0x003B8530, void *, (const char *, s32, s32))
#define ANIM_GET    FN(0x002CEF50, void *, (const char *, s32))
#define POSE_INIT   FN(0x002D5818, void, (void *, s32, void *))
#define POSE_APPLY  FN(0x002D55B8, void, (void *, void *, s32))
#define SKEL_SOLVE  FN(0x00140FC8, void, (void *))
#define BONE_FIND   FN(0x001411D0, float *, (void *, const char *, s32, s32))
#define MAT_SET     FN(0x003BF568, void, (const float *))
#define DRAW_SKIN   FN(0x003B66F8, void, (void *, void *, void *, s32))
#define DRAW_MODEL  FN(0x003B6528, void, (void *, void *, s32))
#define SKEL_VT     0x00507908u
#define HEAP_USED   (*(u32 *)(*(u32 *)0x0079DD80 + 12))     /* the current heap's bytes in use */

/* lx_sample (shims.S): 0x002CF530(anim, pose, f12 = phase) */
extern void lx_sample(void *anim, void *pose, float phase);

/* ---- the .lsh fields */
static char extra_text[NX][TLEN];
static char prop_text[NP][TLEN];
static const char extra_key[NX][8] = {"Extra1", "Extra2", "Extra3", "Extra4"};
static const char prop_key[NP][8] = {"Prop1", "Prop2", "Prop3", "Prop4", "Prop5", "Prop6", "Prop7", "Prop8"};

/* ---- what was made for this show */
typedef struct {
    u8 ref[16];                 /* the skeleton reference */
    void *skel;
    void *models[8];
    s32 count;
    float lods[8];
    void *rsc, *rnt;
    u8 buf[32];
    u8 flag[16];
    u8 attach[64];              /* the hat: attach[0..3] its model */
    void *face;
    void *anim;
    float phase, speed;
    float local[12];            /* its place in the main character's space */
    float world[12];
    s32 ok;
} Extra;

typedef struct {
    void *model;
    u8 ref[16];                 /* a model of 2+ bones: its skeleton (<model without _lod_NN>.skel), in its rest pose */
    void *skel;
    float local[12];
    s32 owner;                  /* 0 the main character, 1..NX an extra */
    char bone[NAMELEN];
    s32 ok;
} Prop;

static Extra ex[NX];
static Prop pr[NP];
static u8 pose[32];
static float pose_store[MAXCH];
static float tmp[12], tmp2[12];
static char namebuf[NAMELEN + 8];
static const char head_bone[] = "head";

u32 lx_cost[NX + NP];
u32 lx_stats[16];                /* made / drawn counts, for the tests */

/* ---- small helpers */
static void copy(char *d, const char *s, s32 n)
{
    s32 k = 0;
    for (; k < n - 1 && s[k]; k++)
        d[k] = s[k];
    d[k] = 0;
}

static void zero(void *p, s32 n)
{
    u8 *b = (u8 *)p;
    for (s32 k = 0; k < n; k++)
        b[k] = 0;
}

/* the next comma-separated part of s (from *at) into out; 0 when none is left */
static s32 part(const char *s, s32 *at, char *out, s32 n)
{
    s32 k = 0, i = *at;
    if (!s[i])
        return 0;
    while (s[i] && s[i] != ',') {
        if (k < n - 1)
            out[k++] = s[i];
        i++;
    }
    out[k] = 0;
    if (s[i] == ',')
        i++;
    *at = i;
    return 1;
}

static float num(const char *s)
{
    float v = 0.0f, f = 0.1f;
    s32 neg = 0, k = 0;
    if (s[k] == '-') {
        neg = 1;
        k++;
    } else if (s[k] == '+') {
        k++;
    }
    for (; s[k] >= '0' && s[k] <= '9'; k++)
        v = v * 10.0f + (float)(s[k] - '0');
    if (s[k] == '.') {
        for (k++; s[k] >= '0' && s[k] <= '9'; k++) {
            v += (float)(s[k] - '0') * f;
            f *= 0.1f;
        }
    }
    return neg ? -v : v;
}

static s32 inum(const char *s)
{
    s32 v = 0, k = 0;
    for (; s[k] >= '0' && s[k] <= '9'; k++)
        v = v * 10 + (s[k] - '0');
    return v;
}

#define PI 3.14159265f

static float sine(float x)
{
    /* to -pi..pi, then to -pi/2..pi/2, then a 7th-order series */
    while (x > PI)
        x -= 2.0f * PI;
    while (x < -PI)
        x += 2.0f * PI;
    if (x > PI * 0.5f)
        x = PI - x;
    else if (x < -PI * 0.5f)
        x = -PI - x;
    float x2 = x * x;
    return x * (1.0f - x2 / 6.0f * (1.0f - x2 / 20.0f * (1.0f - x2 / 42.0f)));
}

static float cosine(float x) { return sine(x + PI * 0.5f); }

static void ident(float *m)
{
    zero(m, 48);
    m[0] = m[4] = m[8] = 1.0f;
}

/* out = a then b (a point goes through a first): out's rows = a's rows through b's 3 x 3, the position through b */
static void mul(float *out, const float *a, const float *b)
{
    float r[12];
    for (s32 i = 0; i < 4; i++) {
        for (s32 j = 0; j < 3; j++) {
            r[3 * i + j] = a[3 * i] * b[j] + a[3 * i + 1] * b[3 + j] + a[3 * i + 2] * b[6 + j] + (i == 3 ? b[9 + j] : 0.0f);
        }
    }
    for (s32 k = 0; k < 12; k++)
        out[k] = r[k];
}

/* the game's own turn (0x00145B88): x axis (c, 0, -s), y (0, 1, 0), z (s, 0, c) */
static void rot_y(float *m, float a)
{
    float c = cosine(a), s = sine(a);
    ident(m);
    m[0] = c; m[2] = -s;
    m[6] = s; m[8] = c;
}

static void rot_x(float *m, float a)
{
    float c = cosine(a), s = sine(a);
    ident(m);
    m[4] = c; m[5] = s;
    m[7] = -s; m[8] = c;
}

static void rot_z(float *m, float a)
{
    float c = cosine(a), s = sine(a);
    ident(m);
    m[0] = c; m[1] = s;
    m[3] = -s; m[4] = c;
}

static void scale3(float *m, float s)
{
    for (s32 k = 0; k < 9; k++)
        m[k] *= s;
}

/* ---- the fields: registered (and emptied) once per .lsh parse; reader = the .lsh reader */
void lx_register(void *reader)
{
    for (s32 k = 0; k < NX; k++) {
        extra_text[k][0] = 0;
        u8 *node = REG_FIELD(reader, 0, extra_key[k], extra_text[k], 1, 0);
        *(u16 *)(node + 6) = TLEN - 1;
    }
    for (s32 k = 0; k < NP; k++) {
        prop_text[k][0] = 0;
        u8 *node = REG_FIELD(reader, 0, prop_key[k], prop_text[k], 1, 0);
        *(u16 *)(node + 6) = TLEN - 1;
    }
}

static void make_extra(Extra *e, const char *text)
{
    char code[NAMELEN], anim[NAMELEN], v[24];
    float x = 0, y = 0, z = 0, turn = 0, phase = 0, sc = 1.0f;
    s32 at = 0;
    zero(e, sizeof(Extra));
    if (!part(text, &at, code, NAMELEN) || !code[0])
        return;
    if (!part(text, &at, anim, NAMELEN) || !anim[0])
        return;
    if (part(text, &at, v, 24)) x = num(v);
    if (part(text, &at, v, 24)) y = num(v);
    if (part(text, &at, v, 24)) z = num(v);
    if (part(text, &at, v, 24)) turn = num(v);
    if (part(text, &at, v, 24)) phase = num(v);
    if (part(text, &at, v, 24)) { sc = num(v); if (sc <= 0.0f) sc = 1.0f; }

    e->anim = ANIM_GET(anim, 0);
    if (!e->anim)
        return;
    s32 ch = *(s16 *)((u8 *)e->anim + 6);
    if (ch <= 0 || ch > MAXCH)
        return;

    SKEL_REF(e->ref, code);
    e->skel = ALLOC(0x24);
    if (!e->skel)
        return;
    SKEL_INIT(e->skel, 0x41, 0);
    u32 vt = SKEL_VT;
    *(u32 *)((u8 *)e->skel + 0x20) = vt;
    FN(*(u32 *)(vt + 0xC), void, (void *, void *, s32))(e->skel, e->ref, 0);

    LODS_LOAD(code, e->models, &e->count, 0, e->lods, &e->rsc, &e->rnt, e->buf, e->flag, e->attach, 0, 0, -1);
    if (e->rnt) {                               /* as the game's own one-off character build does (0x0030CC48) */
        RSC_FREE(e->rnt);
        e->rnt = 0;
    }
    if (!e->models[0])
        return;
    copy(namebuf, code, NAMELEN);
    s32 n = 0;
    while (namebuf[n]) n++;
    copy(namebuf + n, "_face", 8);
    POOL(2);
    e->face = MODEL_GET(namebuf, 8, 0x112);

    rot_y(e->local, turn * (PI / 180.0f));
    scale3(e->local, sc);
    e->local[9] = x; e->local[10] = y; e->local[11] = z;
    while (phase >= 1.0f) phase -= 1.0f;
    while (phase < 0.0f) phase += 1.0f;
    e->phase = phase;
    e->ok = 1;
    lx_stats[0]++;
}

static void make_prop(Prop *p, const char *text)
{
    char model[NAMELEN], v[24];
    float x = 0, y = 0, z = 0, pitch = 0, turn = 0, roll = 0, sc = 1.0f;
    s32 at = 0;
    zero(p, sizeof(Prop));
    if (!part(text, &at, model, NAMELEN) || !model[0])
        return;
    if (part(text, &at, v, 24)) x = num(v);
    if (part(text, &at, v, 24)) y = num(v);
    if (part(text, &at, v, 24)) z = num(v);
    if (part(text, &at, v, 24)) pitch = num(v);
    if (part(text, &at, v, 24)) turn = num(v);
    if (part(text, &at, v, 24)) roll = num(v);
    if (part(text, &at, v, 24)) { sc = num(v); if (sc <= 0.0f) sc = 1.0f; }
    if (part(text, &at, v, 24)) p->owner = inum(v);
    if (part(text, &at, v, 24)) copy(p->bone, v, NAMELEN);
    if (p->owner < 0 || p->owner > NX)
        p->owner = 0;

    POOL(2);
    p->model = MODEL_GET(model, 0, 0x112);
    if (!p->model)
        return;
    s32 bones = *((u8 *)p->model + 1);
    if (bones >= 2) {                           /* as the load show's own weapon of 2+ bones (0x00224BE8) */
        char stem[NAMELEN];
        copy(stem, model, NAMELEN);
        s32 n = 0;
        while (stem[n]) n++;
        if (n > 7 && stem[n - 7] == '_' && stem[n - 6] == 'l' && stem[n - 5] == 'o' && stem[n - 4] == 'd' &&
            stem[n - 3] == '_')
            stem[n - 7] = 0;
        SKEL_REF(p->ref, stem);
        p->skel = ALLOC(0x24);
        if (!p->skel)
            return;
        SKEL_INIT(p->skel, bones, 0);
        u32 vt = SKEL_VT;
        *(u32 *)((u8 *)p->skel + 0x20) = vt;
        FN(*(u32 *)(vt + 0xC), void, (void *, void *, s32))(p->skel, p->ref, 0);
        if (lx_stats[1] < 2) {
            float *b1 = (float *)(*(u8 **)((u8 *)p->skel + 4) + 0x50);
            union { float f; u32 u; } t;
            t.f = b1[9]; lx_stats[8 + 2 * lx_stats[1]] = t.u;
            t.f = b1[10]; lx_stats[9 + 2 * lx_stats[1]] = t.u;
        }
    }
    const float d = PI / 180.0f;
    rot_z(tmp, roll * d);
    rot_x(tmp2, pitch * d);
    mul(tmp, tmp, tmp2);
    rot_y(tmp2, turn * d);
    mul(p->local, tmp, tmp2);
    scale3(p->local, sc);
    p->local[9] = x; p->local[10] = y; p->local[11] = z;
    p->ok = 1;
    if (lx_stats[1] < 2) {                        /* for the tests: the first two props' models and bone counts */
        lx_stats[4 + 2 * lx_stats[1]] = (u32)p->model;
        lx_stats[5 + 2 * lx_stats[1]] = *((u8 *)p->model + 1);
    }
    lx_stats[1]++;
}

/* the show's setup has made its own character: make ours (show = the show object) */
void lx_create(void *show)
{
    (void)show;
    lx_stats[12] = HEAP_USED;                     /* (for the tests) the heap before and after, in bytes */
    u32 was = HEAP_USED;
    for (s32 k = 0; k < NX + NP; k++) {
        if (k < NX)
            make_extra(&ex[k], extra_text[k]);
        else
            make_prop(&pr[k - NX], prop_text[k - NX]);
        lx_cost[k] = HEAP_USED - was;             /* what each took (the Studio's table was measured with it) */
        was = HEAP_USED;
    }
    lx_stats[13] = HEAP_USED;
}

static void draw_at_bone(void *skel, const float *world, const char *bone, void *model)
{
    float *b = BONE_FIND(skel, bone, 0, 0);
    if (!b)
        return;
    FN(0x001448E8, void, (float *, float *, const float *))(tmp, b, world);
    MAT_SET(tmp);
    DRAW_MODEL(model, *(void **)((u8 *)model + 4), 0);
}

/* after the main character (and its first weapon) is drawn: show, its world matrix, the frame's time (bits) */
void lx_draw(void *show, const float *main_world, u32 dt_bits)
{
    union { u32 u; float f; } dt;
    dt.u = dt_bits;
    for (s32 k = 0; k < NX; k++) {
        Extra *e = &ex[k];
        if (!e->ok)
            continue;
        s32 frames = *(s16 *)((u8 *)e->anim + 4);
        s32 ch = *(s16 *)((u8 *)e->anim + 6);
        POSE_INIT(pose, ch, pose_store);
        lx_sample(e->anim, pose, e->phase);
        POSE_APPLY(pose, e->skel, 1);
        /* the bones the animation does not move: identity, as the game does */
        u8 *bones = *(u8 **)((u8 *)e->skel + 4);
        s32 nb = **(u8 **)e->skel;
        for (s32 b = *(s16 *)pose / 3; b < nb; b++) {
            float *m = (float *)(bones + 0x50 * b);
            for (s32 i = 0; i < 15; i++)
                m[i] = 0.0f;
            m[0] = m[4] = m[8] = 1.0f;
        }
        SKEL_SOLVE(e->skel);
        mul(e->world, e->local, main_world);
        MAT_SET(e->world);
        DRAW_SKIN(e->models[0], *(void **)((u8 *)e->skel + 8), *(void **)((u8 *)e->models[0] + 4), 0);
        void *hat = *(void **)e->attach;
        if (hat)
            draw_at_bone(e->skel, e->world, head_bone, hat);
        if (e->face)
            draw_at_bone(e->skel, e->world, head_bone, e->face);
        if (frames > 0) {
            e->phase += 30.0f / (float)frames * dt.f;
            while (e->phase >= 1.0f)
                e->phase -= 1.0f;
        }
        lx_stats[2]++;
    }
    for (s32 k = 0; k < NP; k++) {
        Prop *p = &pr[k];
        if (!p->ok)
            continue;
        void *skel = *(void **)((u8 *)show + 0xEC);
        const float *base = main_world;
        if (p->owner > 0) {
            Extra *e = &ex[p->owner - 1];
            if (!e->ok)
                continue;
            skel = e->skel;
            base = e->world;
        }
        if (p->bone[0]) {
            float *b = BONE_FIND(skel, p->bone, 0, 0);
            if (!b)
                continue;
            FN(0x001448E8, void, (float *, float *, const float *))(tmp2, b, base);
            mul(tmp, p->local, tmp2);
        } else {
            mul(tmp, p->local, base);
        }
        MAT_SET(tmp);
        if (p->skel) {
            SKEL_SOLVE(p->skel);
            DRAW_SKIN(p->model, *(void **)((u8 *)p->skel + 8), *(void **)((u8 *)p->model + 4), 0);
        } else {
            DRAW_MODEL(p->model, *(void **)((u8 *)p->model + 4), 0);
        }
        lx_stats[3]++;
    }
}
