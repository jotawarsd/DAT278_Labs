// frame.h - frame size and the small helpers shared by the two pipeline stages.
#ifndef LAB4_FRAME_H
#define LAB4_FRAME_H

#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <math.h>
#include <omp.h>

#define FRAME_W 1280                 // one 720p grayscale camera frame
#define FRAME_H 720
#define FILTER  16                   // 16 x 16 feature filter
#define OUT_W   (FRAME_W - FILTER + 1)
#define OUT_H   (FRAME_H - FILTER + 1)

// Fill a buffer with pseudo-random values in [lo, hi) (fast, reproducible)
static void fill(float *a, long n, float lo, float hi, unsigned seed)
{
    unsigned s = seed;
    for (long i = 0; i < n; i++) {
        s = s * 1664525u + 1013904223u;
        a[i] = lo + (hi - lo) * (float)(s >> 8) / 16777216.0f;
    }
}

static float *alloc(long n)
{
    float *a = aligned_alloc(64, ((n * sizeof(float) + 63) / 64) * 64);
    if (!a) { fprintf(stderr, "out of memory\n"); exit(1); }
    return a;
}

// Largest relative difference between two outputs (1 = same scale as the values)
static double max_rel_diff(const float *a, const float *ref, long n)
{
    double scale = 0, diff = 0;
    for (long i = 0; i < n; i++) {
        double r = fabs(ref[i]), d = fabs((double)a[i] - ref[i]);
        if (r > scale) scale = r;
        if (d > diff) diff = d;
    }
    return scale > 0 ? diff / scale : diff;
}

#endif
