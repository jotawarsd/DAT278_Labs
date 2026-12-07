// preproc.c - Stage 1: sensor calibration of one camera frame.
//
// The image sensor reads the frame column by column, so each column has its own gain.
// For every pixel:   norm = raw * (1 / mean of its column)
//                    out  = norm + mask1 - mask2
//                    mask1 -= norm,  mask2 += norm      (the two calibration masks follow the scene)
//
// Usage: preproc <variant> [seconds]   run the variant back-to-back for <seconds> (default 3)
//        preproc <variant> check       compare the variant's output with variant 1

#include "frame.h"
#include <arm_neon.h>

#define N ((long)FRAME_W * FRAME_H)

// ---------------------------------------------------------------------------- P1
void preproc_1(const float *raw, float *mask1, float *mask2, float *out)
{
    for (int x = 0; x < FRAME_W; x++) {
        float sum = 0.0f;
        for (int y = 0; y < FRAME_H; y++)
            sum += raw[y * FRAME_W + x];
        float rec = 1.0f / (sum / FRAME_H);

        for (int y = 0; y < FRAME_H; y++) {
            long i = (long)y * FRAME_W + x;
            float norm = raw[i] * rec;
            out[i] = norm + mask1[i] - mask2[i];
            mask1[i] -= norm;
            mask2[i] += norm;
        }
    }
}

// ---------------------------------------------------------------------------- P2
void preproc_2(const float *raw, float *mask1, float *mask2, float *out)
{
    float rec[FRAME_W] = {0};
    for (int y = 0; y < FRAME_H; y++)
        for (int x = 0; x < FRAME_W; x++)
            rec[x] += raw[y * FRAME_W + x];
    for (int x = 0; x < FRAME_W; x++)
        rec[x] = 1.0f / (rec[x] / FRAME_H);

    for (int y = 0; y < FRAME_H; y++) {
        for (int x = 0; x < FRAME_W; x++) {
            long i = (long)y * FRAME_W + x;
            float norm = raw[i] * rec[x];
            out[i] = norm + mask1[i] - mask2[i];
            mask1[i] -= norm;
            mask2[i] += norm;
        }
    }
}

// ---------------------------------------------------------------------------- P3
void preproc_3(const float *raw, float *mask1, float *mask2, float *out)
{
    float rec[FRAME_W] = {0};
    #pragma omp parallel for schedule(static) reduction(+:rec[:FRAME_W])
    for (int y = 0; y < FRAME_H; y++)
        for (int x = 0; x < FRAME_W; x++)
            rec[x] += raw[y * FRAME_W + x];
    for (int x = 0; x < FRAME_W; x++)
        rec[x] = 1.0f / (rec[x] / FRAME_H);

    #pragma omp parallel for schedule(static)
    for (int y = 0; y < FRAME_H; y++) {
        for (int x = 0; x < FRAME_W; x++) {
            long i = (long)y * FRAME_W + x;
            float norm = raw[i] * rec[x];
            out[i] = norm + mask1[i] - mask2[i];
            mask1[i] -= norm;
            mask2[i] += norm;
        }
    }
}

// ---------------------------------------------------------------------------- P4
void preproc_4(const float *raw, float *mask1, float *mask2, float *out)
{
    float rec[FRAME_W] = {0};
    #pragma omp parallel for schedule(static) reduction(+:rec[:FRAME_W])
    for (int y = 0; y < FRAME_H; y++)
        for (int x = 0; x < FRAME_W; x += 4)
            vst1q_f32(&rec[x], vaddq_f32(vld1q_f32(&rec[x]), vld1q_f32(&raw[y * FRAME_W + x])));
    for (int x = 0; x < FRAME_W; x++)
        rec[x] = 1.0f / (rec[x] / FRAME_H);

    #pragma omp parallel for schedule(static)
    for (int y = 0; y < FRAME_H; y++) {
        for (int x = 0; x < FRAME_W; x += 4) {
            long i = (long)y * FRAME_W + x;
            float32x4_t norm = vmulq_f32(vld1q_f32(&raw[i]), vld1q_f32(&rec[x]));
            float32x4_t m1 = vld1q_f32(&mask1[i]), m2 = vld1q_f32(&mask2[i]);
            vst1q_f32(&out[i], vsubq_f32(vaddq_f32(norm, m1), m2));
            vst1q_f32(&mask1[i], vsubq_f32(m1, norm));
            vst1q_f32(&mask2[i], vaddq_f32(m2, norm));
        }
    }
}

// ----------------------------------------------------------------------------
typedef void (*preproc_fn)(const float *, float *, float *, float *);
static const preproc_fn VARIANTS[] = {preproc_1, preproc_2, preproc_3, preproc_4};
static const int THREADED[] = {0, 0, 1, 1};
#define NVAR ((int)(sizeof VARIANTS / sizeof *VARIANTS))

static void setup(float *raw, float *mask1, float *mask2)
{
    fill(raw, N, 1.0f, 255.0f, 1);
    fill(mask1, N, 0.0f, 8.0f, 2);
    fill(mask2, N, 0.0f, 8.0f, 3);
}

int main(int argc, char **argv)
{
    int v = argc > 1 ? atoi(argv[1]) : 0;
    if (v < 1 || v > NVAR) {
        fprintf(stderr, "usage: %s <variant 1-%d> [seconds | check]\n", argv[0], NVAR);
        return 1;
    }
    float *raw = alloc(N), *mask1 = alloc(N), *mask2 = alloc(N), *out = alloc(N);
    setup(raw, mask1, mask2);

    if (argc > 2 && strcmp(argv[2], "check") == 0) {
        float *ref = alloc(N);
        preproc_1(raw, mask1, mask2, ref);
        setup(raw, mask1, mask2);
        VARIANTS[v - 1](raw, mask1, mask2, out);
        double d = max_rel_diff(out, ref, N);
        printf("check=%s\nmax_rel_diff=%.2e\n", d < 1e-4 ? "OK" : "FAIL", d);
        return d < 1e-4 ? 0 : 1;
    }

    double seconds = argc > 2 ? atof(argv[2]) : 3.0;
    VARIANTS[v - 1](raw, mask1, mask2, out);             // warm-up frame
    long frames = 0;
    double busy = 0, start = omp_get_wtime();
    do {
        double t0 = omp_get_wtime();
        VARIANTS[v - 1](raw, mask1, mask2, out);
        busy += omp_get_wtime() - t0;
        frames++;
    } while (omp_get_wtime() - start < seconds);

    double latency = busy / frames;
    printf("variant=P%d\nthreads=%d\nframes=%ld\nlatency_ms=%.4f\ngflops=%.3f\n",
           v, THREADED[v - 1] ? omp_get_max_threads() : 1, frames, latency * 1e3,
           6.0 * N / latency / 1e9);
    return 0;
}
