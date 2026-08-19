#include "ehss/c_api.h"

#include <stdio.h>

int main(void) {
    double state[6] = {0.0, 0.0, 0.0, 0.0, 6.1e6, 6.1e6};
    const double input[4] = {0.015, 12.1e6, 40.0, 0.0};
    double next[6] = {0.0};

    const int code = ehss_nonlinear_rk4_step(
        EHSS_CYLINDER_ALL, 0.0, 2.0e-5, state, input, next);
    if (code != 0) {
        fprintf(stderr, "EHSS error: %s\n", ehss_last_error());
        return 1;
    }
    printf("EHSS %s next state:\n", ehss_version());
    for (int i = 0; i < 6; ++i) {
        printf("  x[%d] = %.17g\n", i, next[i]);
    }
    return 0;
}
