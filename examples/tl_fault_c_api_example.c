#include "ehss/c_api.h"

#include <stdio.h>
#include <string.h>

int main(void) {
    ehss_tl_session_handle* session = ehss_tl_session_create();
    if (!session) { fprintf(stderr, "%s\n", ehss_last_error()); return 1; }
    double leakage = 0.0;
    if (ehss_tl_session_get_parameter(session, EHSS_TL_PARAM_VALVE_LEAKAGE_AREA, &leakage) != 0) return 2;
    if (ehss_tl_session_set_parameter(session, EHSS_TL_PARAM_VALVE_LEAKAGE_AREA, leakage * 2.0) != 0) return 3;
    ehss_fault_event fault;
    memset(&fault, 0, sizeof(fault));
    strcpy(fault.id, "valve_leakage_runtime");
    fault.target = EHSS_FAULT_DIRECTIONAL_VALVE;
    fault.mode = EHSS_FAULT_INTERNAL_LEAKAGE;
    fault.profile = EHSS_FAULT_PROFILE_RAMP;
    fault.start_time_s = 0.01;
    fault.end_time_s = -1.0;
    fault.severity = 0.5;
    fault.time_constant_s = 0.02;
    fault.period_s = 0.25;
    fault.duty_cycle = 0.5;
    if (ehss_tl_session_add_fault(session, &fault) != 0) { fprintf(stderr, "%s\n", ehss_last_error()); return 4; }
    for (int i = 0; i < 6000; ++i) {
        ehss_tl_step_report report;
        if (ehss_tl_session_step_fixed(session, 1e-5, &report) != 0) {
            fprintf(stderr, "%s\n", ehss_last_error()); return 5;
        }
    }
    char ids[256];
    if (ehss_tl_session_get_active_fault_ids(session, ids, sizeof(ids)) != 0) return 6;
    printf("time=%.6f faults=%zu active=%s\n", ehss_tl_session_time(session),
           ehss_tl_session_fault_count(session), ids);
    ehss_tl_session_destroy(session);
    return 0;
}
