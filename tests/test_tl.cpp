#include "ehss/dae.hpp"
#include "ehss/dataset.hpp"
#include "ehss/thermal_liquid.hpp"
#include "ehss/tl_network.hpp"

#include <cmath>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <stdexcept>
#include <vector>

namespace {
void require(bool condition, const char* message) {
    if (!condition) throw std::runtime_error(message);
}

struct TLTests {
    void run() {
        test_fluid_table();
        test_entrained_air();
        test_filter_and_accumulator();
        test_nonideal_pump_station();
        test_directional_valve_realism();
        test_servo_valve_actuator();
        test_orifice_antisymmetry();
        test_valve_mass_conservation();
        test_check_and_relief();
        test_pipe_loss();
        test_actuator_geometry();
        test_dae_scalar();
        test_network_residual();
        test_network_short_simulation();
        test_session_advance_cap();
        test_network_output_schedule();
        test_network_command_event();
        test_fault_profiles();
        test_faulted_network();
        test_extension_faults();
        test_extended_profile();
        test_dataset_protocol();
        std::cout << "Thermal Liquid / DAE tests passed\n";
    }

    static void test_fluid_table() {
        ehss::tl::FluidTable table;
        require(table.temperature_count() == 8, "fluid temperature grid count");
        require(table.pressure_count() == 7, "fluid pressure grid count");
        const auto cold = table.sample(293.15, 1e5);
        const auto hot = table.sample(353.15, 1e5);
        require(cold.density > hot.density, "density must decrease with temperature");
        require(cold.kinematic_viscosity > hot.kinematic_viscosity, "viscosity must decrease with temperature");
        require(cold.bulk_modulus > hot.bulk_modulus, "bulk modulus must decrease with temperature");
    }

    static void test_entrained_air() {
        ehss::tl::FluidTable table;
        const auto liquid = table.sample(313.15, 6.0e6, 0.0, 1.0e5);
        const auto aerated = table.sample(313.15, 6.0e6, 0.01, 1.0e5);
        require(aerated.entrained_air_fraction > 0.0, "entrained-air fraction positive");
        require(aerated.bulk_modulus < liquid.bulk_modulus, "entrained air lowers effective bulk modulus");
        require(aerated.liquid_bulk_modulus == liquid.liquid_bulk_modulus,
                "entrained air preserves liquid bulk modulus lookup");
    }

    static void test_filter_and_accumulator() {
        ehss::tl::FilterParameters fp{};
        fp.enabled = true;
        fp.bypass_conductance_m3_s_pa = 1.0e-10;
        ehss::tl::HydraulicFilter filter(fp);
        const double clean = filter.pressure_loss(1.0e-4, 1.0);
        const double clogged = filter.pressure_loss(1.0e-4, 4.0);
        require(clean > 0.0 && clogged > clean, "filter clogging increases pressure loss");
        require(filter.pressure_loss(-1.0e-4, 1.0) < 0.0, "filter pressure loss sign");

        ehss::tl::AccumulatorParameters ap{};
        ap.enabled = true;
        ehss::tl::GasAccumulator accumulator(ap);
        const double p_empty = accumulator.gas_pressure(0.0, 1.0);
        const double p_filled = accumulator.gas_pressure(0.5 * ap.maximum_fluid_volume_m3, 1.0);
        require(p_filled > p_empty, "accumulator gas pressure rises with fluid volume");
        require(accumulator.flow(p_empty + 1.0e6, 0.0, 1.0, 1.0) > 0.0,
                "accumulator accepts fluid above gas pressure");
        require(accumulator.flow(p_empty - 1.0e6, 1.0e-4, 1.0, 1.0) < 0.0,
                "accumulator discharges below gas pressure");
        require(accumulator.gas_energy(1.0e-4, 1.0) > 0.0, "accumulator energy positive");
    }

    static void test_nonideal_pump_station() {
        ehss::tl::PumpStationParameters parameters{};
        parameters.enabled = true;
        ehss::tl::PumpStation pump(parameters);
        const auto nominal = pump.sample(
            12.0e6, 8.0e6, 1.0e5,
            parameters.nominal_speed_rad_s, 0.65);
        const auto worn = pump.sample(
            12.0e6, 8.0e6, 1.0e5,
            parameters.nominal_speed_rad_s, 0.65,
            0.70, 0.80, 4.0, 1.0, 1.0, 0.0);
        require(nominal.delivered_flow_m3_s > 0.0, "nonideal pump delivers flow");
        require(nominal.hydraulic_torque_n_m > 0.0 && nominal.motor_torque_n_m >= 0.0,
                "nonideal pump torque finite");
        require(nominal.swashplate_command >= parameters.swashplate_min &&
                nominal.swashplate_command <= parameters.swashplate_max,
                "nonideal pump regulator command bounded");
        require(worn.delivered_flow_m3_s < nominal.delivered_flow_m3_s,
                "pump efficiency and leakage degradation reduce delivery");
        require(std::isfinite(pump.shaft_acceleration(parameters.nominal_speed_rad_s, nominal)),
                "pump shaft acceleration finite");
        require(pump.swashplate_derivative(0.2, 0.8) > 0.0,
                "pump swashplate follows regulator command");
    }

    static void test_directional_valve_realism() {
        ehss::tl::DirectionalValveParameters overlapped{};
        overlapped.overlap_pa_m = 5.0e-5;
        overlapped.overlap_pb_m = 5.0e-5;
        overlapped.overlap_at_m = 5.0e-5;
        overlapped.overlap_bt_m = 5.0e-5;
        ehss::tl::DirectionalValve valve(overlapped);
        const auto neutral = valve.edge_areas(0.0);
        require(std::abs(neutral.pa - overlapped.leakage_area_m2) < 1e-18 &&
                std::abs(neutral.pb - overlapped.leakage_area_m2) < 1e-18,
                "positive overlap keeps neutral edges closed except leakage");
        const auto positive = valve.edge_areas(2.0e-4);
        require(positive.pa > neutral.pa && positive.bt > neutral.bt,
                "positive spool opens PA and BT metering edges");
        require(positive.pb == neutral.pb && positive.at == neutral.at,
                "positive spool keeps PB and AT at leakage area");
        const auto asymmetric = valve.edge_areas(2.0e-4, 1.8);
        require(asymmetric.pa > positive.pa && asymmetric.bt < positive.bt,
                "valve asymmetry independently changes paired metering edges");

        ehss::tl::DirectionalValveParameters underlapped = overlapped;
        underlapped.overlap_pa_m = -2.0e-5;
        ehss::tl::DirectionalValve underlap_valve(underlapped);
        require(underlap_valve.edge_areas(0.0).pa > underlapped.leakage_area_m2,
                "negative overlap creates neutral underlap opening");
        const double force = valve.flow_force(2.0e-4, 12.0e6, 1.0e5, 5.0e6, 6.0e6);
        require(force > 0.0 && std::isfinite(force),
                "directional valve flow force opposes positive spool motion");
    }

    static void test_servo_valve_actuator() {
        ehss::tl::ServoValveActuatorParameters parameters{};
        parameters.detailed_dynamics_enabled = true;
        ehss::tl::ServoValveActuator actuator(parameters);
        const auto cold = actuator.sample(
            0.10, 0.0, parameters.coil_ambient_temperature_k,
            0.0, 0.0, 0.0, 4.0e-4);
        const auto hot = actuator.sample(
            0.10, 0.0, parameters.coil_ambient_temperature_k + 50.0,
            0.0, 0.0, 0.0, 4.0e-4);
        require(cold.current_derivative_a_s > 0.0,
                "servo valve coil current follows command");
        require(hot.coil_resistance_ohm > cold.coil_resistance_ohm,
                "servo valve coil resistance rises with temperature");
        const auto moving = actuator.sample(
            0.10, 0.08, parameters.coil_ambient_temperature_k + 10.0,
            1.0e-4, 0.02, 3.0, 4.0e-4);
        require(std::isfinite(moving.spool_acceleration_m_s2) &&
                std::isfinite(moving.temperature_derivative_k_s),
                "detailed servo valve mechanical and thermal derivatives finite");
        const auto stopped = actuator.sample(
            0.0, 0.0, parameters.coil_ambient_temperature_k,
            5.0e-4, 0.05, 0.0, 4.0e-4);
        require(stopped.hard_stop_force_n > 0.0,
                "servo valve hard stop engages outside travel");
    }

    static void test_orifice_antisymmetry() {
        const double a = ehss::tl::orifice_flow(1e-5, 2e6, 850.0, 0.67, 1e3);
        const double b = ehss::tl::orifice_flow(1e-5, -2e6, 850.0, 0.67, 1e3);
        require(std::abs(a + b) < 1e-12, "orifice flow antisymmetry");
    }

    static void test_valve_mass_conservation() {
        ehss::tl::DirectionalValve valve;
        const auto f = valve.flows(2e-4, 12e6, 1e5, 5e6, 6e6, 850.0);
        require(std::abs(f.p_total - f.a_line - f.b_line - f.t_total) < 1e-12,
                "directional valve mass conservation");
    }

    static void test_check_and_relief() {
        ehss::tl::CheckValve check;
        require(check.flow(1e5, 2e5, 850.0) < 0.0, "check leakage reverse sign");
        require(check.flow(3e5, 1e5, 850.0) > 0.0, "check opens forward");
        ehss::tl::ReliefValve relief;
        const double low = relief.flow(10e6, 1e5, 850.0);
        const double high = relief.flow(14e6, 1e5, 850.0);
        require(high > low, "relief opens above setting");
    }

    static void test_pipe_loss() {
        ehss::tl::FluidTable table;
        ehss::tl::Pipe pipe;
        const auto fluid = table.sample(313.15, 5e6);
        require(pipe.pressure_loss(1e-4, fluid) > 0.0, "pipe positive loss");
        require(pipe.pressure_loss(-1e-4, fluid) < 0.0, "pipe reverse loss");
        require(pipe.inertance(fluid) > 0.0, "pipe inertance");
    }

    static void test_actuator_geometry() {
        ehss::tl::DoubleActingActuator actuator;
        require(actuator.volume_a(0.02) > actuator.volume_a(0.0), "A volume rises with position");
        require(actuator.volume_b(0.02) < actuator.volume_b(0.0), "B volume falls with position");
        require(actuator.hard_stop_force(0.05, 0.1) > 0.0, "upper hard stop");
    }

    static void test_dae_scalar() {
        // xdot = -x + z, 0 = x + z - 1; exact steady state x=z=0.5.
        ehss::dae::StepOptions options{};
        options.maximum_step = 0.02;
        options.absolute_tolerance = 1e-8;
        options.relative_tolerance = 1e-6;
        options.newton.absolute_tolerance = 1e-10;
        options.newton.relative_tolerance = 0.0;
        ehss::dae::BackwardEulerSolver solver(1, 1,
            [](double, const ehss::dae::Vector& x, const ehss::dae::Vector& z, ehss::dae::Vector& f) { f = {-x[0] + z[0]}; },
            [](double, const ehss::dae::Vector& x, const ehss::dae::Vector& z, ehss::dae::Vector& g) { g = {x[0] + z[0] - 1.0}; }, options);
        ehss::dae::Vector x{0.0}, z{1.0};
        double t = 0.0, h = 0.01;
        for (int i = 0; i < 20000 && t < 1.0; ++i) {
            auto r = solver.step(t, x, z, h);
            require(r.accepted, "scalar DAE step");
        }
        require(t >= 1.0, "scalar DAE reached final time");
        require(std::abs(x[0] + z[0] - 1.0) < 1e-8, "scalar DAE algebraic constraint");
        require(x[0] > 0.3 && x[0] < 0.6, "scalar DAE dynamics");
    }

    static void test_network_residual() {
        ehss::tl::ThermalLiquidNetwork network;
        auto x = network.initial_differential();
        auto z = network.initial_algebraic();
        ehss::dae::Vector g;
        network.algebraic_residual(0.0, x, z, g);
        require(g.size() == ehss::tl::kAlgebraicCount, "network algebraic count");
        for (double value : g) require(std::isfinite(value), "network residual finite");
    }

    static void test_network_short_simulation() {
        ehss::dae::StepOptions options{};
        options.maximum_step = 5e-5;
        options.minimum_step = 1e-9;
        options.absolute_tolerance = 1e-4;
        options.relative_tolerance = 5e-4;
        options.newton.max_iterations = 20;
        options.newton.absolute_tolerance = 1e-7;
        options.newton.relative_tolerance = 0.0;
        const auto result = ehss::tl::simulate_thermal_liquid(0.002, 0.001, 1e-5, options);
        require(result.finite, "TL short simulation finite");
        require(result.samples.size() == 3, "TL short simulation sample count");
        const auto& last = result.samples.back();
        require(last.differential[ehss::tl::ChamberPressureA] > 0.0, "TL pressure A positive");
        require(last.differential[ehss::tl::ChamberPressureB] > 0.0, "TL pressure B positive");
        require(std::abs(last.diagnostics.valve_constitutive_residual_m3_s) < 1e-9, "TL valve constitutive residual bounded");
    }
    static void test_session_advance_cap() {
        ehss::dae::StepOptions options{};
        options.minimum_step = 1e-8;
        ehss::tl::ThermalLiquidSession session({}, options);
        constexpr double advance = 5e-9;
        const auto step = session.step_adaptive(advance);
        require(step.accepted && session.time() == advance,
                "TL adaptive advance obeys a deadline shorter than the nominal minimum step");
    }

    static void test_network_output_schedule() {
        for (const double stop : {0.003, 0.100000005, 0.103}) {
            const auto result = ehss::tl::simulate_thermal_liquid(stop, 0.01);
            const auto& samples = result.samples;
            const auto full_intervals = static_cast<std::size_t>(stop / 0.01);
            require(result.finite && samples.size() == full_intervals + 2,
                    "TL records all intervals and the terminal sample");
            for (std::size_t i = 0; i <= full_intervals; ++i) {
                require(samples[i].time == static_cast<double>(i) * 0.01,
                        "TL preserves the regular output grid");
            }
            require(samples.back().time == stop && samples[samples.size() - 2].time < stop,
                    "TL interval ends at the exact requested time without duplicating it");
        }
    }

    static void test_network_command_event() {
        ehss::dae::StepOptions options{};
        options.maximum_step = 1e-4;
        options.minimum_step = 1e-9;
        options.absolute_tolerance = 1e-4;
        options.relative_tolerance = 5e-4;
        options.newton.max_iterations = 20;
        options.newton.absolute_tolerance = 1e-7;
        options.newton.relative_tolerance = 0.0;
        const auto result = ehss::tl::simulate_thermal_liquid(0.15, 0.005, 2e-5, options);
        require(result.finite, "TL command-event simulation finite");
        const auto& last = result.samples.back();
        require(last.differential[ehss::tl::Position] > 1e-4, "TL command moves actuator");
        require(last.diagnostics.valve_constitutive_residual_m3_s < 1e-8,
                "TL command-event constitutive residual");
        require(last.diagnostics.valve_node_pressure_pa[1] >= 1e4, "TL return pressure floor");
    }

    static void test_fault_profiles() {
        ehss::tl::FaultEvent event{};
        event.start_time_s = 1.0;
        event.end_time_s = 2.0;
        event.severity = 0.8;
        event.profile = ehss::tl::FaultProfile::Ramp;
        require(event.intensity(0.5) == 0.0, "fault inactive before start");
        require(std::abs(event.intensity(1.5) - 0.4) < 1e-12, "fault ramp intensity");
        require(event.intensity(2.5) == 0.0, "fault inactive after end");
    }

    static void test_faulted_network() {
        ehss::tl::FaultEvent event{};
        event.id = "leak";
        event.target = ehss::tl::FaultTarget::DirectionalValve;
        event.mode = ehss::tl::FaultMode::InternalLeakage;
        event.profile = ehss::tl::FaultProfile::Step;
        event.start_time_s = 0.0;
        event.end_time_s = -1.0;
        event.severity = 1.0;
        ehss::tl::ThermalLiquidNetwork normal;
        ehss::tl::ThermalLiquidNetwork faulty({}, {event});
        auto x = normal.initial_differential();
        auto zn = normal.initial_algebraic();
        auto zf = faulty.initial_algebraic();
        ehss::dae::Vector rn, rf;
        normal.algebraic_residual(0.0, x, zn, rn);
        faulty.algebraic_residual(0.0, x, zf, rf);
        require(faulty.fault_scheduler().active_fault_ids(0.0).size() == 1, "fault scheduler active id");
        require(std::abs(zf[0]) > std::abs(zn[0]), "valve leakage fault changes flow");
    }

    static void test_extension_faults() {
        ehss::tl::FaultScheduler scheduler;
        auto make = [](const char* id, ehss::tl::FaultTarget target, ehss::tl::FaultMode mode) {
            ehss::tl::FaultEvent f{};
            f.id = id; f.target = target; f.mode = mode; f.profile = ehss::tl::FaultProfile::Step;
            f.start_time_s = 0.0; f.end_time_s = -1.0; f.severity = 0.5;
            return f;
        };
        scheduler.add(make("external", ehss::tl::FaultTarget::Actuator, ehss::tl::FaultMode::ExternalLeakage));
        scheduler.add(make("filter", ehss::tl::FaultTarget::SupplyFilter, ehss::tl::FaultMode::Blockage));
        scheduler.add(make("air", ehss::tl::FaultTarget::Fluid, ehss::tl::FaultMode::AirIngress));
        scheduler.add(make("precharge", ehss::tl::FaultTarget::SupplyAccumulator, ehss::tl::FaultMode::PrechargeLoss));
        scheduler.add(make("pump_eta", ehss::tl::FaultTarget::SupplyPump, ehss::tl::FaultMode::VolumetricEfficiencyLoss));
        scheduler.add(make("pump_leak", ehss::tl::FaultTarget::SupplyPump, ehss::tl::FaultMode::LeakageIncrease));
        scheduler.add(make("pump_speed", ehss::tl::FaultTarget::PumpMotor, ehss::tl::FaultMode::SpeedLoss));
        scheduler.add(make("pump_reg", ehss::tl::FaultTarget::PumpRegulator, ehss::tl::FaultMode::RegulatorDrift));
        scheduler.add(make("valve_resistance", ehss::tl::FaultTarget::DirectionalValve, ehss::tl::FaultMode::CoilResistanceIncrease));
        scheduler.add(make("valve_friction", ehss::tl::FaultTarget::DirectionalValve, ehss::tl::FaultMode::SpoolFrictionIncrease));
        scheduler.add(make("valve_asymmetry", ehss::tl::FaultTarget::DirectionalValve, ehss::tl::FaultMode::AsymmetryIncrease));
        const auto m = scheduler.modifiers(0.5);
        require(m.actuator_external_leakage_multiplier > 1.0, "external leakage fault modifier");
        require(m.filter_clogging_multiplier > 1.0, "filter blockage fault modifier");
        require(m.entrained_air_fraction_addition > 0.0, "air ingress fault modifier");
        require(m.accumulator_precharge_multiplier < 1.0, "accumulator precharge loss modifier");
        require(m.pump_volumetric_efficiency_multiplier < 1.0,
                "pump volumetric efficiency fault modifier");
        require(m.pump_leakage_multiplier > 1.0,
                "pump leakage fault modifier");
        require(m.pump_speed_reference_multiplier < 1.0,
                "pump speed fault modifier");
        require(m.pump_regulator_bias < 0.0,
                "pump regulator drift modifier");
        require(m.valve_coil_resistance_multiplier > 1.0 &&
                m.valve_spool_friction_multiplier > 1.0 &&
                m.valve_asymmetry_multiplier > 1.0,
                "detailed directional valve fault modifiers");
        require(m.active_fault_ids.size() == 11, "extension fault active labels");
    }

    static void test_extended_profile() {
        const auto strict = ehss::tl::simscape_compatible_parameters();
        const auto extended = ehss::tl::diagnosis_extended_parameters();
        require(!strict.supply_filter.enabled && !strict.supply_accumulator.enabled &&
                strict.entrained_air_fraction_ref == 0.0,
                "strict profile disables diagnosis-only extensions");
        require(extended.supply_filter.enabled && extended.supply_accumulator.enabled &&
                extended.entrained_air_fraction_ref > 0.0 &&
                extended.actuator.external_leakage_a_m3_per_s_pa > 0.0 &&
                extended.pump_station.enabled &&
                extended.valve_actuator.detailed_dynamics_enabled,
                "diagnosis profile enables physical extensions, nonideal pump and detailed valve");
        ehss::dae::StepOptions options{};
        options.maximum_step = 1e-4;
        options.minimum_step = 1e-9;
        options.absolute_tolerance = 1e-4;
        options.relative_tolerance = 5e-4;
        options.newton.max_iterations = 20;
        options.newton.absolute_tolerance = 1e-7;
        options.newton.relative_tolerance = 0.0;
        const auto result = ehss::tl::simulate_thermal_liquid(0.15, 0.005, 2e-5, options, extended);
        require(result.finite && result.rejected_steps == 0, "diagnosis profile short simulation finite");
        const auto& last = result.samples.back();
        require(last.differential[ehss::tl::AccumulatorFluidVolume] >= 0.0 &&
                last.differential[ehss::tl::AccumulatorFluidVolume] <=
                    extended.supply_accumulator.maximum_fluid_volume_m3,
                "accumulator volume within bounds");
        require(last.diagnostics.filter_pressure_drop_pa >= 0.0,
                "diagnosis profile filter pressure drop finite");
        require(last.diagnostics.effective_air_fraction > 0.0 &&
                last.diagnostics.effective_bulk_modulus_a_pa > 0.0,
                "diagnosis profile aerated fluid diagnostics");
    }

    static void test_dataset_protocol() {
        const auto root = std::filesystem::temp_directory_path() / "ehss_dataset_protocol_test";
        std::filesystem::remove_all(root);
        ehss::dataset::Scenario scenario{};
        scenario.scenario_id = "protocol_test";
        scenario.split = "validation";
        scenario.seed = 42;
        scenario.parameter_profile = "diagnosis_extended";
        scenario.experiment_id = "protocol_probe";
        scenario.parameters = ehss::tl::diagnosis_extended_parameters();
        scenario.sensors = ehss::dataset::realistic_sensor_profile();
        scenario.stop_time_s = 0.002;
        scenario.output_dt_s = 0.001;
        ehss::tl::FaultEvent event{};
        event.id = "bias";
        event.target = ehss::tl::FaultTarget::PositionSensor;
        event.mode = ehss::tl::FaultMode::Bias;
        event.start_time_s = 0.0;
        event.end_time_s = -1.0;
        event.severity = 1.0;
        event.value = 1e-3;
        scenario.faults.push_back(event);
        const auto result = ehss::dataset::generate({scenario}, root);
        require(result.finite && result.scenario_count == 1 && result.sample_count == 3,
                "dataset generation result");
        require(std::filesystem::exists(root / "dataset_manifest.json"), "dataset manifest exists");
        require(std::filesystem::exists(root / "scenarios" / "protocol_test" / "metadata.json"),
                "dataset metadata exists");
        {
            std::ifstream csv(root / "scenarios" / "protocol_test" / "timeseries.csv");
            std::string header;
            std::getline(csv, header);
            require(header.find("measurement_position_m") != std::string::npos &&
                    header.find("truth_position_m") != std::string::npos,
                    "dataset separates measurement and truth");
            require(header.find("measurement_position_m_valid") != std::string::npos &&
                    header.find("measurement_position_m_updated") != std::string::npos &&
                    header.find("truth_accumulator_fluid_volume_m3") != std::string::npos,
                    "dataset includes measurement validity and extension truth");
            std::ifstream meta(root / "scenarios" / "protocol_test" / "metadata.json");
            std::string metadata((std::istreambuf_iterator<char>(meta)), std::istreambuf_iterator<char>());
            require(metadata.find("\"parameter_profile\": \"diagnosis_extended\"") != std::string::npos,
                    "dataset records parameter profile");
            require(metadata.find("\"experiment_id\": \"protocol_probe\"") != std::string::npos,
                    "dataset records experiment identity");
        }
        std::filesystem::remove_all(root);
    }

};

} // namespace

void run_tl_component_tests() {
    TLTests tests;
    tests.run();
}
