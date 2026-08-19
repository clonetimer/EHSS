#include "ehss/c_api.h"

#include <stdio.h>

int main(void) {
    ehss_tl_session_handle* session = ehss_tl_session_create();
    if (!session) {
        fprintf(stderr, "create failed: %s\n", ehss_last_error());
        return 1;
    }

    ehss_tl_step_report report;
    while (ehss_tl_session_time(session) < 0.12) {
        const double remaining = 0.12 - ehss_tl_session_time(session);
        if (ehss_tl_session_step_adaptive(session, remaining, &report) != 0) {
            fprintf(stderr, "step failed: %s\n", ehss_last_error());
            ehss_tl_session_destroy(session);
            return 2;
        }
    }

    double x[EHSS_TL_DIFFERENTIAL_COUNT];
    double z[EHSS_TL_ALGEBRAIC_COUNT];
    double diagnostic[EHSS_TL_DIAGNOSTIC_COUNT];
    if (ehss_tl_session_get_state(session, x, z) != 0 ||
        ehss_tl_session_get_diagnostics(session, diagnostic) != 0) {
        fprintf(stderr, "read failed: %s\n", ehss_last_error());
        ehss_tl_session_destroy(session);
        return 3;
    }

    /* Indexes 12 and 13 are position and velocity; diagnostics 8..11 are
       P/T/A/B valve-node absolute pressures. */
    printf("t=%.9f s\n", ehss_tl_session_time(session));
    printf("position=%.9g m, velocity=%.9g m/s\n", x[12], x[13]);
    printf("pA=%.9g Pa, pB=%.9g Pa\n", x[8], x[9]);
    printf("valve residual=%.9g m^3/s\n", diagnostic[19]);

    ehss_tl_session_destroy(session);
    return 0;
}
