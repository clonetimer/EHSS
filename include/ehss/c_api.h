#ifndef EHSS_C_API_H
#define EHSS_C_API_H

#include <stddef.h>

#if defined(_WIN32) || defined(__CYGWIN__)
  #if defined(EHSS_C_API_BUILD)
    #define EHSS_API __declspec(dllexport)
  #else
    #define EHSS_API __declspec(dllimport)
  #endif
#else
  #define EHSS_API __attribute__((visibility("default")))
#endif

#ifdef __cplusplus
extern "C" {
#endif

typedef enum ehss_nonlinear_configuration {
    EHSS_CYLINDER_ALL = 0,
    EHSS_CYLINDER_HYDRAULIC = 1,
    EHSS_CYLINDER_FRICTION = 2,
    EHSS_CYLINDER_STROKE = 3,
    EHSS_CYLINDER_TEMPERATURE = 4,
    EHSS_MOTOR_ALL = 5
} ehss_nonlinear_configuration;

typedef enum ehss_linear_model {
    EHSS_VALVE_CYLINDER_ASYMMETRIC = 0,
    EHSS_VALVE_CYLINDER_SYMMETRIC = 1,
    EHSS_VALVE_HYDRAULIC_MOTOR = 2,
    EHSS_PUMP_CYLINDER = 3,
    EHSS_PUMP_HYDRAULIC_MOTOR = 4,
    EHSS_VALVE_CYLINDER_REDUCED = 5
} ehss_linear_model;

EHSS_API const char* ehss_version(void);
EHSS_API const char* ehss_baseline(void);
EHSS_API const char* ehss_last_error(void);

typedef struct ehss_model_handle ehss_model_handle;

/* Opaque reusable model handle. It avoids reconstructing default parameters on
 * every call and is the recommended C interface for real-time loops. */
EHSS_API ehss_model_handle* ehss_model_create(int configuration);
EHSS_API void ehss_model_destroy(ehss_model_handle* model);
EHSS_API int ehss_model_initial_state(const ehss_model_handle* model, double state[6]);
EHSS_API int ehss_model_rhs(
    const ehss_model_handle* model,
    const double state[6],
    const double external_input[4],
    double derivative[6]);
EHSS_API int ehss_model_rk4_step(
    const ehss_model_handle* model,
    double time,
    double dt,
    const double state[6],
    const double external_input[4],
    double next_state[6]);

/* Plant states: [position/angle, velocity/angular speed, pressure A, pressure B].
 * Inputs: [valve spool, supply pressure, temperature C, force/torque load]. */
EHSS_API int ehss_cylinder_derivative(
    int configuration,
    const double state[4],
    const double input[4],
    double derivative[4],
    double diagnostic[8]);

EHSS_API int ehss_motor_derivative(
    const double state[4],
    const double input[4],
    double derivative[4],
    double diagnostic[7]);

/* Combined state: [internal spool, spool rate, plant state x4].
 * External input: [command, supply pressure, temperature C, load]. */
EHSS_API int ehss_nonlinear_rhs(
    int configuration,
    const double state[6],
    const double external_input[4],
    double derivative[6]);

/* One fixed-step RK4 advance with zero-order-held external input. */
EHSS_API int ehss_nonlinear_rk4_step(
    int configuration,
    double time,
    double dt,
    const double state[6],
    const double external_input[4],
    double next_state[6]);

EHSS_API int ehss_simulate_nonlinear_csv(
    int configuration,
    double stop_time,
    double internal_dt,
    double output_dt,
    const char* csv_path);

EHSS_API int ehss_simulate_linear_csv(
    int model,
    double stop_time,
    double internal_dt,
    double output_dt,
    const char* csv_path);


#define EHSS_TL_DIFFERENTIAL_COUNT 26
#define EHSS_TL_ALGEBRAIC_COUNT 4
#define EHSS_TL_INPUT_COUNT 4
#define EHSS_TL_DIAGNOSTIC_COUNT 63

typedef struct ehss_tl_session_handle ehss_tl_session_handle;

typedef struct ehss_tl_step_report {
    int accepted;
    double attempted_step;
    double suggested_step;
    double error_norm;
    int newton_converged;
    size_t newton_iterations;
    double newton_residual_norm;
} ehss_tl_step_report;

/* Componentized Thermal Liquid index-1 DAE session.
 * Differential-state ordering is documented in include/ehss/tl_network.hpp.
 * Algebraic ordering: [q_PA, q_PB, q_AT, q_BT].
 * Input ordering: [position command, absolute supply pressure,
 *                  reservoir temperature K, external load N].
 * Diagnostic ordering:
 * [qPA,qPB,qAT,qBT,qP,qA,qB,qT,pP,pT,pA,pB,relief,makeupA,makeupB,returnMakeup,
 *  externalLeakA,externalLeakB,filterDP,filterBypass,accumulatorFlow,accumulatorGasPressure,
 *  accumulatorFluidVolume,airFraction,betaA,betaB,hydraulicForce,frictionForce,hardStopForce,
 *  valveResidual,manifoldStorage,thermalEnergy,compressiveEnergy,accumulatorEnergy,
 *  mechanicalEnergy,totalEnergy,hydraulicInputPower,loadPower,frictionPower,leakagePower,wallHeatFlow,
 *  areaPA,areaPB,areaAT,areaBT,pumpPressure,pumpDeliveredFlow,pumpGeometricFlow,pumpLeakageFlow,
 *  pumpHydraulicTorque,pumpMotorTorque,pumpSwashplate,pumpSpeed,pumpEfficiency,valveCoilCurrent,
 *  valveCoilTemperature,valveDriveVoltage,valveFlowForce,valveSpoolFriction,valveSpoolStop,
 *  pumpRotationalEnergy,pumpShaftPower,valveElectricalPower]. */
EHSS_API ehss_tl_session_handle* ehss_tl_session_create(void);
EHSS_API void ehss_tl_session_destroy(ehss_tl_session_handle* session);
EHSS_API int ehss_tl_session_reset(ehss_tl_session_handle* session);
EHSS_API int ehss_tl_session_set_model_profile(ehss_tl_session_handle* session, int profile);
EHSS_API double ehss_tl_session_time(const ehss_tl_session_handle* session);
EHSS_API double ehss_tl_session_suggested_step(const ehss_tl_session_handle* session);
EHSS_API int ehss_tl_session_get_state(
    const ehss_tl_session_handle* session,
    double differential[EHSS_TL_DIFFERENTIAL_COUNT],
    double algebraic[EHSS_TL_ALGEBRAIC_COUNT]);
EHSS_API int ehss_tl_session_get_input(
    const ehss_tl_session_handle* session,
    double input[EHSS_TL_INPUT_COUNT]);
EHSS_API int ehss_tl_session_get_diagnostics(
    const ehss_tl_session_handle* session,
    double diagnostic[EHSS_TL_DIAGNOSTIC_COUNT]);
EHSS_API int ehss_tl_session_step_adaptive(
    ehss_tl_session_handle* session,
    double maximum_advance,
    ehss_tl_step_report* report);
EHSS_API int ehss_tl_session_step_fixed(
    ehss_tl_session_handle* session,
    double step_size,
    ehss_tl_step_report* report);
EHSS_API int ehss_simulate_thermal_liquid_csv(
    double stop_time,
    double output_dt,
    double initial_step,
    const char* csv_path);


typedef enum ehss_tl_parameter_id {
    EHSS_TL_PARAM_VALVE_LEAKAGE_AREA = 0,
    EHSS_TL_PARAM_VALVE_DEADZONE_CURRENT,
    EHSS_TL_PARAM_VALVE_NATURAL_FREQUENCY,
    EHSS_TL_PARAM_VALVE_DC_GAIN,
    EHSS_TL_PARAM_VALVE_MAX_SPOOL,
    EHSS_TL_PARAM_SUPPLY_PIPE_DIAMETER,
    EHSS_TL_PARAM_RETURN_PIPE_DIAMETER,
    EHSS_TL_PARAM_A_PIPE_DIAMETER,
    EHSS_TL_PARAM_B_PIPE_DIAMETER,
    EHSS_TL_PARAM_ACTUATOR_INTERNAL_LEAKAGE,
    EHSS_TL_PARAM_ACTUATOR_COULOMB_FRICTION,
    EHSS_TL_PARAM_ACTUATOR_BREAKAWAY_FRICTION,
    EHSS_TL_PARAM_ACTUATOR_VISCOUS_FRICTION,
    EHSS_TL_PARAM_RELIEF_CRACKING_PRESSURE,
    EHSS_TL_PARAM_RELIEF_MAXIMUM_AREA,
    EHSS_TL_PARAM_MAKEUP_MAXIMUM_AREA,
    EHSS_TL_PARAM_SUPPLY_PRESSURE_BEFORE,
    EHSS_TL_PARAM_SUPPLY_PRESSURE_AFTER,
    EHSS_TL_PARAM_POSITION_CONTROLLER_GAIN,
    EHSS_TL_PARAM_VALVE_NODE_VOLUME,
    EHSS_TL_PARAM_VALVE_AREA_GRADIENT,
    EHSS_TL_PARAM_ACTUATOR_AREA_A,
    EHSS_TL_PARAM_ACTUATOR_AREA_B,
    EHSS_TL_PARAM_ACTUATOR_MASS,
    EHSS_TL_PARAM_ACTUATOR_EXTERNAL_LEAKAGE_A,
    EHSS_TL_PARAM_ACTUATOR_EXTERNAL_LEAKAGE_B,
    EHSS_TL_PARAM_ENTRAINED_AIR_FRACTION,
    EHSS_TL_PARAM_FILTER_ENABLED,
    EHSS_TL_PARAM_FILTER_CLEAN_PRESSURE_DROP,
    EHSS_TL_PARAM_FILTER_NOMINAL_FLOW,
    EHSS_TL_PARAM_ACCUMULATOR_ENABLED,
    EHSS_TL_PARAM_ACCUMULATOR_PRECHARGE_PRESSURE,
    EHSS_TL_PARAM_ACCUMULATOR_GAS_VOLUME,
    EHSS_TL_PARAM_ACCUMULATOR_MAX_FLUID_VOLUME,
    EHSS_TL_PARAM_ACCUMULATOR_PORT_RESISTANCE,
    EHSS_TL_PARAM_ACCUMULATOR_MAXIMUM_FLOW,
    EHSS_TL_PARAM_PUMP_ENABLED,
    EHSS_TL_PARAM_PUMP_DISPLACEMENT,
    EHSS_TL_PARAM_PUMP_NOMINAL_SPEED,
    EHSS_TL_PARAM_PUMP_VOLUMETRIC_EFFICIENCY,
    EHSS_TL_PARAM_PUMP_MECHANICAL_EFFICIENCY,
    EHSS_TL_PARAM_PUMP_INTERNAL_LEAKAGE,
    EHSS_TL_PARAM_PUMP_OUTLET_VOLUME,
    EHSS_TL_PARAM_PUMP_REGULATOR_GAIN,
    EHSS_TL_PARAM_VALVE_DETAILED_DYNAMICS_ENABLED,
    EHSS_TL_PARAM_VALVE_COIL_RESISTANCE,
    EHSS_TL_PARAM_VALVE_COIL_INDUCTANCE,
    EHSS_TL_PARAM_VALVE_FORCE_CONSTANT,
    EHSS_TL_PARAM_VALVE_SPOOL_MASS,
    EHSS_TL_PARAM_VALVE_CENTERING_SPRING,
    EHSS_TL_PARAM_VALVE_SPOOL_FRICTION,
    EHSS_TL_PARAM_VALVE_OVERLAP_PA,
    EHSS_TL_PARAM_VALVE_OVERLAP_PB,
    EHSS_TL_PARAM_VALVE_OVERLAP_AT,
    EHSS_TL_PARAM_VALVE_OVERLAP_BT,
    EHSS_TL_PARAM_COMMAND_PROFILE,
    EHSS_TL_PARAM_COMMAND_START_TIME,
    EHSS_TL_PARAM_COMMAND_BEFORE,
    EHSS_TL_PARAM_COMMAND_AFTER,
    EHSS_TL_PARAM_COMMAND_AMPLITUDE,
    EHSS_TL_PARAM_COMMAND_FREQUENCY,
    EHSS_TL_PARAM_COMMAND_RATE,
    EHSS_TL_PARAM_COMMAND_PHASE,
    EHSS_TL_PARAM_COMMAND_SEED
} ehss_tl_parameter_id;

/* Model profile: 0 = Simscape-compatible, 1 = diagnosis-extended. */

typedef enum ehss_fault_target {
    EHSS_FAULT_DIRECTIONAL_VALVE = 0,
    EHSS_FAULT_SUPPLY_PIPE,
    EHSS_FAULT_RETURN_PIPE,
    EHSS_FAULT_A_PIPE,
    EHSS_FAULT_B_PIPE,
    EHSS_FAULT_ACTUATOR,
    EHSS_FAULT_RELIEF_VALVE,
    EHSS_FAULT_MAKEUP_A,
    EHSS_FAULT_MAKEUP_B,
    EHSS_FAULT_PRESSURE_SOURCE,
    EHSS_FAULT_SUPPLY_FILTER,
    EHSS_FAULT_SUPPLY_ACCUMULATOR,
    EHSS_FAULT_FLUID,
    EHSS_FAULT_POSITION_SENSOR,
    EHSS_FAULT_VELOCITY_SENSOR,
    EHSS_FAULT_PRESSURE_A_SENSOR,
    EHSS_FAULT_PRESSURE_B_SENSOR,
    EHSS_FAULT_TEMPERATURE_A_SENSOR,
    EHSS_FAULT_TEMPERATURE_B_SENSOR,
    EHSS_FAULT_SUPPLY_PUMP,
    EHSS_FAULT_PUMP_MOTOR,
    EHSS_FAULT_PUMP_REGULATOR,
    EHSS_FAULT_SUPPLY_PRESSURE_SENSOR,
    EHSS_FAULT_SUPPLY_FLOW_SENSOR,
    EHSS_FAULT_VALVE_SPOOL_SENSOR,
    EHSS_FAULT_VALVE_CURRENT_SENSOR,
    EHSS_FAULT_PUMP_SPEED_SENSOR
} ehss_fault_target;

typedef enum ehss_fault_mode {
    EHSS_FAULT_INTERNAL_LEAKAGE = 0,
    EHSS_FAULT_EXTERNAL_LEAKAGE,
    EHSS_FAULT_DEADZONE_INCREASE,
    EHSS_FAULT_BANDWIDTH_LOSS,
    EHSS_FAULT_GAIN_LOSS,
    EHSS_FAULT_STUCK,
    EHSS_FAULT_BLOCKAGE,
    EHSS_FAULT_FRICTION_INCREASE,
    EHSS_FAULT_SETPOINT_DRIFT,
    EHSS_FAULT_CAPACITY_LOSS,
    EHSS_FAULT_SUPPLY_PRESSURE_LOSS,
    EHSS_FAULT_AIR_INGRESS,
    EHSS_FAULT_PRECHARGE_LOSS,
    EHSS_FAULT_BIAS,
    EHSS_FAULT_SCALE,
    EHSS_FAULT_NOISE,
    EHSS_FAULT_DROPOUT,
    EHSS_FAULT_DELAY,
    EHSS_FAULT_QUANTIZATION,
    EHSS_FAULT_DRIFT,
    EHSS_FAULT_VOLUMETRIC_EFFICIENCY_LOSS,
    EHSS_FAULT_MECHANICAL_EFFICIENCY_LOSS,
    EHSS_FAULT_SPEED_LOSS,
    EHSS_FAULT_LEAKAGE_INCREASE,
    EHSS_FAULT_COIL_RESISTANCE_INCREASE,
    EHSS_FAULT_HYSTERESIS_INCREASE,
    EHSS_FAULT_SPRING_DRIFT,
    EHSS_FAULT_ASYMMETRY_INCREASE,
    EHSS_FAULT_SPOOL_FRICTION_INCREASE,
    EHSS_FAULT_REGULATOR_DRIFT
} ehss_fault_mode;

typedef enum ehss_fault_profile {
    EHSS_FAULT_PROFILE_STEP = 0,
    EHSS_FAULT_PROFILE_RAMP,
    EHSS_FAULT_PROFILE_EXPONENTIAL,
    EHSS_FAULT_PROFILE_PULSE,
    EHSS_FAULT_PROFILE_INTERMITTENT
} ehss_fault_profile;

typedef struct ehss_fault_event {
    char id[64];
    int target;
    int mode;
    int profile;
    double start_time_s;
    double end_time_s;
    double severity;
    double value;
    double time_constant_s;
    double period_s;
    double duty_cycle;
    unsigned long long seed;
} ehss_fault_event;

EHSS_API int ehss_tl_session_set_parameter(
    ehss_tl_session_handle* session, int parameter_id, double value);
EHSS_API int ehss_tl_session_get_parameter(
    const ehss_tl_session_handle* session, int parameter_id, double* value);
EHSS_API int ehss_tl_session_add_fault(
    ehss_tl_session_handle* session, const ehss_fault_event* fault);
EHSS_API int ehss_tl_session_clear_faults(ehss_tl_session_handle* session);
EHSS_API size_t ehss_tl_session_fault_count(const ehss_tl_session_handle* session);
EHSS_API size_t ehss_tl_session_active_fault_count(const ehss_tl_session_handle* session);
EHSS_API int ehss_tl_session_get_active_fault_ids(
    const ehss_tl_session_handle* session, char* buffer, size_t buffer_size);


#ifdef __cplusplus
}
#endif

#endif
