// fma.c - per element: x = a[i], then ITERS times x = x + x * b[i]; the results are summed (nothing written).
// Usage: fma <iters> [seconds]

#include <stdio.h>
#include <stdlib.h>
#include <omp.h>

#define N     (16L << 20)  // 16M floats per array, far larger than the caches
#define BLOCK 32           // elements per block: 8 NEON vectors = 8 independent FMA chains

int main(int argc, char **argv) {
    if (argc < 2) {
        fprintf(stderr, "usage: %s <iters> [seconds]\n", argv[0]);
        return 1;
    }
    const int iters = atoi(argv[1]);
    const double seconds = argc > 2 ? atof(argv[2]) : 6.0;
    float *a = malloc(N * sizeof *a), *b = malloc(N * sizeof *b);
    if (!a || !b) return 1;

    #pragma omp parallel for schedule(static)
    for (long i = 0; i < N; i++) { a[i] = 1.0f + i % 32; b[i] = 1e-8f; }   // values 1..32, like compute_roof: same power per FLOP

    int threads = 0, runs = 0;
    double check = 0, start = omp_get_wtime(), elapsed;
    do {
        #pragma omp parallel reduction(+:check)
        {
            if (omp_get_thread_num() == 0) threads = omp_get_num_threads();
            float acc[BLOCK] = {0};
            #pragma omp for schedule(static)
            for (long i = 0; i < N; i += BLOCK) {
                float x[BLOCK], y[BLOCK];
                for (int j = 0; j < BLOCK; j++) { x[j] = a[i + j]; y[j] = b[i + j]; }
                for (int k = 0; k < iters; k++)
                    for (int j = 0; j < BLOCK; j++) x[j] = x[j] + x[j] * y[j];
                for (int j = 0; j < BLOCK; j++) acc[j] += x[j];
            }
            for (int j = 0; j < BLOCK; j++) check += acc[j];
        }
        runs++;
        elapsed = omp_get_wtime() - start;
    } while (elapsed < seconds);

    printf("check=%.4f (expected 16.5)\nthreads=%d\ntime_s=%.3f\ngflops=%.2f\n",
           check / ((double)N * runs), threads, elapsed, 2.0 * iters * N * runs / elapsed / 1e9);
    free(a); free(b);
    return 0;
}
