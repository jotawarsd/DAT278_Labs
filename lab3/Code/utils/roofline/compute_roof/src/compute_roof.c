// compute_roof.c - peak FLOP/s: 32 independent FMA chains per thread (8 NEON vectors), no memory traffic.
// Usage: compute_roof <a> <b> [seconds]    a must be tiny (e.g. 1e-8) so t = t + t*a stays finite.

#include <stdio.h>
#include <stdlib.h>
#include <omp.h>

#define ACC   32           // chains per thread: 2 FMA pipes x 4-cycle latency x 4 lanes
#define STEPS 400000000L   // steps per run, split over the threads

int main(int argc, char **argv) {
    if (argc < 3) {
        fprintf(stderr, "usage: %s <a> <b> [seconds]\n", argv[0]);
        return 1;
    }
    const double seconds = argc > 3 ? atof(argv[3]) : 6.0;
    float a[ACC], b[ACC];
    for (int j = 0; j < ACC; j++) { a[j] = atof(argv[1]); b[j] = atof(argv[2]) + j; }

    int threads = 0, runs = 0;
    double check = 0, start = omp_get_wtime(), elapsed;
    do {
        #pragma omp parallel reduction(+:check)
        {
            if (omp_get_thread_num() == 0) threads = omp_get_num_threads();
            float t[ACC];
            for (int j = 0; j < ACC; j++) t[j] = b[j];
            // omp for (not a private loop): otherwise GCC swaps the loops and runs one scalar chain at a time
            #pragma omp for schedule(static)
            for (long i = 0; i < STEPS; i++)
                for (int j = 0; j < ACC; j++) t[j] = t[j] + t[j] * a[j];
            for (int j = 0; j < ACC; j++) check += t[j];
        }
        runs++;
        elapsed = omp_get_wtime() - start;
    } while (elapsed < seconds);

    printf("check=%g\nthreads=%d\ntime_s=%.3f\ngflops=%.2f\n",
           check, threads, elapsed, 2.0 * ACC * STEPS * runs / elapsed / 1e9);
    return 0;
}
