// conv.c - Stage 2: 16 x 16 feature filter (convolution) over the calibrated frame.
//
// out[y][x] = sum over ky, kx of in[y + ky][x + kx] * filter[ky][kx]     ("valid" region only)
//
// Usage: conv <variant> [seconds]   run the variant back-to-back for <seconds> (default 3)
//        conv <variant> check       compare the variant's output with variant 1

#include "frame.h"
#include <arm_neon.h>

// ---------------------------------------------------------------------------- C1
void conv_1(const float *in, const float *filter, float *out)
{
    for (int y = 0; y < OUT_H; y++) {
        for (int x = 0; x < OUT_W; x++) {
            float acc = 0.0f;
            for (int ky = 0; ky < FILTER; ky++)
                for (int kx = 0; kx < FILTER; kx++)
                    acc += in[(y + ky) * FRAME_W + x + kx] * filter[ky * FILTER + kx];
            out[y * OUT_W + x] = acc;
        }
    }
}

// one output pixel, used by C2-C5 for the last columns of a row
static inline float pixel(const float *in, const float *filter, int y, int x)
{
    float acc = 0.0f;
    for (int ky = 0; ky < FILTER; ky++)
        for (int kx = 0; kx < FILTER; kx++)
            acc += in[(y + ky) * FRAME_W + x + kx] * filter[ky * FILTER + kx];
    return acc;
}

// 8 neighbouring output pixels of row y, starting at column x
static inline void block8(const float *in, const float *filter, float *out, int y, int x)
{
    float acc[8] = {0};
    for (int ky = 0; ky < FILTER; ky++) {
        const float *row = &in[(y + ky) * FRAME_W + x];
        #pragma GCC unroll 16
        for (int kx = 0; kx < FILTER; kx++) {
            float k = filter[ky * FILTER + kx];
            for (int j = 0; j < 8; j++)
                acc[j] += row[kx + j] * k;
        }
    }
    for (int j = 0; j < 8; j++)
        out[y * OUT_W + x + j] = acc[j];
}

static inline void row8(const float *in, const float *filter, float *out, int y)
{
    int x = 0;
    for (; x + 8 <= OUT_W; x += 8)
        block8(in, filter, out, y, x);
    for (; x < OUT_W; x++)
        out[y * OUT_W + x] = pixel(in, filter, y, x);
}

// ---------------------------------------------------------------------------- C2
void conv_2(const float *in, const float *filter, float *out)
{
    for (int y = 0; y < OUT_H; y++)
        row8(in, filter, out, y);
}

// 32 neighbouring output pixels of row y (8 NEON registers of 4 floats), starting at column x
static inline void block32(const float *in, const float *filter, float *out, int y, int x)
{
    float32x4_t acc[8];
    for (int j = 0; j < 8; j++)
        acc[j] = vdupq_n_f32(0.0f);
    for (int ky = 0; ky < FILTER; ky++) {
        const float *row = &in[(y + ky) * FRAME_W + x];
        #pragma GCC unroll 16
        for (int kx = 0; kx < FILTER; kx++) {
            float32x4_t k = vdupq_n_f32(filter[ky * FILTER + kx]);
            for (int j = 0; j < 8; j++)
                acc[j] = vfmaq_f32(acc[j], vld1q_f32(&row[kx + 4 * j]), k);
        }
    }
    for (int j = 0; j < 8; j++)
        vst1q_f32(&out[y * OUT_W + x + 4 * j], acc[j]);
}

// 4 neighbouring output pixels (1 NEON register), for the end of a row
static inline void block4(const float *in, const float *filter, float *out, int y, int x)
{
    float32x4_t acc = vdupq_n_f32(0.0f);
    for (int ky = 0; ky < FILTER; ky++)
        for (int kx = 0; kx < FILTER; kx++)
            acc = vfmaq_f32(acc, vld1q_f32(&in[(y + ky) * FRAME_W + x + kx]),
                            vdupq_n_f32(filter[ky * FILTER + kx]));
    vst1q_f32(&out[y * OUT_W + x], acc);
}

static inline void row32(const float *in, const float *filter, float *out, int y)
{
    int x = 0;
    for (; x + 32 <= OUT_W; x += 32)
        block32(in, filter, out, y, x);
    for (; x + 4 <= OUT_W; x += 4)
        block4(in, filter, out, y, x);
    for (; x < OUT_W; x++)
        out[y * OUT_W + x] = pixel(in, filter, y, x);
}

// ---------------------------------------------------------------------------- C3
void conv_3(const float *in, const float *filter, float *out)
{
    for (int y = 0; y < OUT_H; y++)
        row32(in, filter, out, y);
}

// ---------------------------------------------------------------------------- C4
void conv_4(const float *in, const float *filter, float *out)
{
    #pragma omp parallel for schedule(static)
    for (int y = 0; y < OUT_H; y++)
        row8(in, filter, out, y);
}

// ---------------------------------------------------------------------------- C5
void conv_5(const float *in, const float *filter, float *out)
{
    #pragma omp parallel for schedule(static)
    for (int y = 0; y < OUT_H; y++)
        row32(in, filter, out, y);
}

// ----------------------------------------------------------------------------
typedef void (*conv_fn)(const float *, const float *, float *);
static const conv_fn VARIANTS[] = {conv_1, conv_2, conv_3, conv_4, conv_5};
static const int THREADED[] = {0, 0, 0, 1, 1};
#define NVAR ((int)(sizeof VARIANTS / sizeof *VARIANTS))

int main(int argc, char **argv)
{
    int v = argc > 1 ? atoi(argv[1]) : 0;
    if (v < 1 || v > NVAR) {
        fprintf(stderr, "usage: %s <variant 1-%d> [seconds | check]\n", argv[0], NVAR);
        return 1;
    }
    long n_in = (long)FRAME_W * FRAME_H, n_out = (long)OUT_W * OUT_H;
    float *in = alloc(n_in), *filter = alloc(FILTER * FILTER), *out = alloc(n_out);
    fill(in, n_in, -4.0f, 4.0f, 4);                      // a calibrated frame
    fill(filter, FILTER * FILTER, -1.0f, 1.0f, 5);

    if (argc > 2 && strcmp(argv[2], "check") == 0) {
        float *ref = alloc(n_out);
        conv_1(in, filter, ref);
        VARIANTS[v - 1](in, filter, out);
        double d = max_rel_diff(out, ref, n_out);
        printf("check=%s\nmax_rel_diff=%.2e\n", d < 1e-4 ? "OK" : "FAIL", d);
        return d < 1e-4 ? 0 : 1;
    }

    double seconds = argc > 2 ? atof(argv[2]) : 3.0;
    VARIANTS[v - 1](in, filter, out);                    // warm-up frame
    long frames = 0;
    double busy = 0, start = omp_get_wtime();
    do {
        double t0 = omp_get_wtime();
        VARIANTS[v - 1](in, filter, out);
        busy += omp_get_wtime() - t0;
        frames++;
    } while (omp_get_wtime() - start < seconds);

    double latency = busy / frames;
    printf("variant=C%d\nthreads=%d\nframes=%ld\nlatency_ms=%.4f\ngflops=%.3f\n",
           v, THREADED[v - 1] ? omp_get_max_threads() : 1, frames, latency * 1e3,
           2.0 * FILTER * FILTER * n_out / latency / 1e9);
    return 0;
}
