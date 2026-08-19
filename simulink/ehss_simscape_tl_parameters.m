function P = ehss_simscape_tl_parameters()
%EHSS_SIMSCAPE_TL_PARAMETERS Parameters for the Thermal Liquid plant model.
%   P = EHSS_SIMSCAPE_TL_PARAMETERS() starts from the same controller and
%   test profile as the reduced nonlinear cylinder model, then adds
%   Simscape Fluids Thermal Liquid component and fluid-property data.
%
%   All values use SI units. Pressures are absolute pressures. The supplied
%   values are an engineering demonstration and must be replaced or
%   identified from the real valve, piping, cylinder, seals, and oil data.

P = ehss_nonlinear_parameters('cylinder_all');
P.meta.model_family = 'Simscape Fluids Thermal Liquid';
P.meta.fidelity_note = [ ...
    'Single-phase Thermal Liquid network with variable chamber volume, ' ...
    'line dynamics, pressure/temperature-dependent properties, friction, ' ...
    'hard stops, relief, makeup check valves, and physical sensors.'];

% Cross-validation settings
P.cross_validation.sample_time = 1.0e-3;
P.cross_validation.result_directory = 'cross_validation_results';
P.cross_validation.position_full_scale = ...
    P.cylinder.x_max - P.cylinder.x_min;
P.cross_validation.low_pressure_warning = 1.25e5; % Pa absolute
P.cross_validation.position_nrmse_target = 0.15;
P.cross_validation.pressure_nrmse_target = 0.30;

% Servo valve physical geometry
P.tl.valve.max_orifice_area = P.valve.gradient * P.valve.max_spool;
P.tl.valve.leakage_area = 1.0e-10;
P.tl.valve.smoothing_factor = 0.01;
P.tl.valve.critical_reynolds = 150;

% Pipe geometry. Four independent lines retain line inertia, friction,
% dynamic compressibility, and thermal transport.
P.tl.pipe.supply.length = 1.5;
P.tl.pipe.return.length = 1.5;
P.tl.pipe.A.length = 1.0;
P.tl.pipe.B.length = 1.0;
P.tl.pipe.diameter = 12e-3;
P.tl.pipe.area = pi*P.tl.pipe.diameter^2/4;
P.tl.pipe.roughness = 15e-6;
P.tl.pipe.segments = 2;
% Absolute pipe-wall boundary temperature. The time-varying inlet oil
% temperature remains imposed by the reservoir; the 40 degC wall acts as
% an explicit heat sink/source through each Pipe (TL) thermal port H.
P.tl.pipe.wall_temperature = 313.15;

% Double-acting, symmetric actuator. The Thermal Liquid actuator position
% is measured from chamber-A end, while the reduced model is centered at
% zero; the output offset below maps between the two conventions.
P.tl.actuator.stroke = P.cylinder.x_max - P.cylinder.x_min;
P.tl.actuator.initial_position_from_A = -P.cylinder.x_min;
P.tl.actuator.position_output_offset = P.tl.actuator.initial_position_from_A;
P.tl.actuator.dead_volume_A = ...
    P.cylinder.V1 - P.cylinder.A*P.tl.actuator.initial_position_from_A;
P.tl.actuator.dead_volume_B = ...
    P.cylinder.V2 - P.cylinder.A*...
    (P.tl.actuator.stroke-P.tl.actuator.initial_position_from_A);
if P.tl.actuator.dead_volume_A <= 0 || P.tl.actuator.dead_volume_B <= 0
    error('ehss:InvalidDeadVolume', ...
        'Cylinder dead volume must remain positive at the initial position.');
end
P.tl.actuator.initial_pressure_A = P.cylinder.initial(3);
P.tl.actuator.initial_pressure_B = P.cylinder.initial(4);
P.tl.actuator.initial_temperature = P.temperature.before + 273.15;
P.tl.actuator.breakaway_to_coulomb_ratio = ...
    P.cylinder.F_static/max(P.cylinder.F_coulomb, eps);
P.tl.actuator.breakaway_velocity = P.cylinder.v_stribeck;
P.tl.actuator.coulomb_force = P.cylinder.F_coulomb;
% Cylinder Friction (TL) inside the actuator parameterizes Coulomb friction
% as preload plus a pressure-dependent coefficient. Match the reduced
% model at the initial mean gauge pressure while keeping a finite preload.
initialGaugePressureSum = max( ...
    P.tl.actuator.initial_pressure_A-P.supply.tank_pressure + ...
    P.tl.actuator.initial_pressure_B-P.supply.tank_pressure,1.0e5);
P.tl.actuator.preload_force = 0.5*P.cylinder.F_coulomb;
P.tl.actuator.coulomb_pressure_coefficient = ...
    (P.cylinder.F_coulomb-P.tl.actuator.preload_force)/ ...
    initialGaugePressureSum;
P.tl.actuator.viscous_coefficient = P.cylinder.B_ref;
P.tl.actuator.hard_stop_transition = 0.25e-3;
P.tl.actuator.cushion_length = 5e-3;
% Finite heat transfer from each chamber liquid to the 40 degC external
% casing boundary. Directly clamping HA/HB would unrealistically fix the
% chamber liquid temperature because the converter thermal resistance is
% negligible.
P.tl.actuator.heat_transfer_area = 0.04;
P.tl.actuator.heat_transfer_coefficient = 50;

% Supply protection and cavitation-risk mitigation. Thermal Liquid is a
% single-phase domain; these values model relief and makeup paths rather
% than a vapor/two-phase bubble population model.
P.tl.relief.cracking_pressure = 13.0e6;
P.tl.relief.maximum_opening_area = 2.5e-5;
P.tl.relief.pressure_regulation_range = 5.0e5;
P.tl.relief.leakage_area = 1.0e-10;
P.tl.makeup.cracking_pressure = 2.0e4;
P.tl.makeup.full_open_pressure = 1.0e5;
P.tl.makeup.maximum_opening_area = 1.0e-5;
P.tl.makeup.leakage_area = 1.0e-10;

% Custom hydraulic-oil property tables for Thermal Liquid Settings (TL).
% Rows correspond to temperature, columns to pressure.
P.tl.fluid.temperature_K = (20:10:90)' + 273.15;
P.tl.fluid.pressure_Pa = [0.01 0.05 0.10 5 10 15 20]*1e6;
P.tl.fluid.reference_pressure = 1.0e5;
P.tl.fluid.reference_kinematic_viscosity = 46e-6; % m^2/s at 40 degC
P.tl.fluid.specific_heat = 1900;                  % J/(kg*K)
P.tl.fluid.thermal_conductivity = 0.13;           % W/(m*K)
P.tl.fluid.volumetric_expansion = 7.0e-4;         % 1/K
P.tl.fluid.entrained_air_fraction = 0.005;
P.tl.fluid.air_dissolution_pressure = 2.0e6;

nT = numel(P.tl.fluid.temperature_K);
nP = numel(P.tl.fluid.pressure_Pa);
P.tl.fluid.density_kg_m3 = zeros(nT,nP);
P.tl.fluid.kinematic_viscosity_m2_s = zeros(nT,nP);
P.tl.fluid.specific_internal_energy_J_kg = zeros(nT,nP);
P.tl.fluid.thermal_conductivity_W_mK = ...
    P.tl.fluid.thermal_conductivity*ones(nT,nP);

for i = 1:nT
    Tc = P.tl.fluid.temperature_K(i)-273.15;
    rhoT = P.fluid.rho*(1-P.tl.fluid.volumetric_expansion*...
        (Tc-P.fluid.temperature_ref));
    betaT = min(max(P.fluid.beta_ref*(1-P.fluid.alpha_bulk*...
        (Tc-P.fluid.temperature_ref)),P.fluid.beta_min),P.fluid.beta_max);
    nuT = P.tl.fluid.reference_kinematic_viscosity*...
        exp(-P.fluid.alpha_viscosity*(Tc-P.fluid.temperature_ref));
    for j = 1:nP
        dp = P.tl.fluid.pressure_Pa(j)-P.tl.fluid.reference_pressure;
        P.tl.fluid.density_kg_m3(i,j) = rhoT*(1+dp/betaT);
        P.tl.fluid.kinematic_viscosity_m2_s(i,j) = ...
            nuT*(1+0.015*max(dp,0)/1e7);
        P.tl.fluid.specific_internal_energy_J_kg(i,j) = ...
            P.tl.fluid.specific_heat*...
            (P.tl.fluid.temperature_K(i)-273.15) + ...
            dp/P.tl.fluid.density_kg_m3(i,j);
    end
end

% Fail before model generation when any custom Thermal Liquid table no longer
% matches the declared temperature/pressure grids.
ehss_validate_tl_property_tables(P);

end
