// memory_roof.c - DRAM bandwidth: all threads sum one 256 MB array. Read-only, since writes lower bandwidth.
// Usage: memory_roof [seconds]

#include <stdio.h>
#include <stdlib.h>
#include <omp.h>

#define N (64L << 20)      // 64M floats = 256 MB, far larger than the caches

int main(int argc, char **argv) {
    const double seconds = argc > 1 ? atof(argv[1]) : 6.0;
    float *a = malloc(N * sizeof *a);
    if (!a) return 1;

    #pragma omp parallel for schedule(static)
    for (long i = 0; i < N; i++)   // values 1..32 like the other programs (same power per byte),
        a[i] = (i & 32 ? -1.0f : 1.0f) * (1 + i % 32);   // signs alternate so the float sums stay exact

    int threads = 0, runs = 0;
    double check = 0, start = omp_get_wtime(), elapsed;
    do {
        float sum = 0;
        #pragma omp parallel
        {
            if (omp_get_thread_num() == 0) threads = omp_get_num_threads();
            #pragma omp for simd schedule(static) reduction(+:sum)
            for (long i = 0; i < N; i++) sum += a[i];
        }
        check += sum;
        runs++;
        elapsed = omp_get_wtime() - start;
    } while (elapsed < seconds);

    printf("check=%.0f (expected 0)\nthreads=%d\ntime_s=%.3f\nbandwidth_gb_s=%.2f\n",
           check, threads, elapsed, 4.0 * N * runs / elapsed / 1e9);
    free(a);
    return 0;
}
