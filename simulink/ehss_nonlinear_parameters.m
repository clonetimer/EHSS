function P = ehss_nonlinear_parameters(configuration)
%EHSS_NONLINEAR_PARAMETERS Parameters for nonlinear EHSS demonstration models.
% All quantities use SI units. Pressure variables are absolute pressures.
% The values are illustrative and must be replaced with identified hardware data.
%
% Supported configurations:
%   cylinder_all
%   cylinder_hydraulic
%   cylinder_friction
%   cylinder_stroke
%   cylinder_temperature
%   motor_all

if nargin < 1 || isempty(configuration)
    configuration = 'cylinder_all';
end
configuration = char(configuration);

% Simulation and test profiles
P.meta.configuration = configuration;
P.sim.stop_time = 3.0;
P.sim.max_step = 2.0e-4;
P.sim.rel_tol = 1.0e-5;
P.test.command_time = 0.10;
P.test.command_before = 0;
P.test.command_after = 0.015;       % m for cylinder, rad for motor
P.test.supply_time = 1.10;
P.test.temperature_time = 1.60;
P.test.load_time = 2.10;

% Controller and valve dynamics
P.control.Kp_position = 22.0;       % A/m
P.control.Kp_angle = 0.90;          % A/rad
P.valve.deadzone_current = 0.012;   % A
P.valve.max_spool = 4.0e-4;         % m
P.valve.Ksv = 2.5e-3;               % m/A
P.valve.wn = 2*pi*70;               % rad/s
P.valve.zeta = 0.80;
P.valve.num = P.valve.Ksv*P.valve.wn^2;
P.valve.den = [1, 2*P.valve.zeta*P.valve.wn, P.valve.wn^2];
P.valve.Cd = 0.67;
P.valve.gradient = 0.020;            % m, equivalent area gradient
P.valve.Kqx_linear = 0.75;           % m^2/s
P.valve.Kc_linear = 1.5e-11;         % m^3/(s*Pa)

% Fluid, supply, tank, vapor pressure, and temperature laws
P.fluid.rho = 850;                   % kg/m^3
P.fluid.beta_ref = 7.0e8;            % Pa
P.fluid.beta_min = 2.5e8;            % Pa
P.fluid.beta_max = 1.2e9;            % Pa
P.fluid.temperature_ref = 40;        % degC
P.fluid.alpha_viscosity = 0.025;     % 1/degC, exponential viscosity law
P.fluid.alpha_bulk = 0.0040;         % 1/degC, linear bulk-modulus law
P.fluid.viscosity_ratio_min = 0.12;
P.fluid.viscosity_ratio_max = 4.0;
P.fluid.vapor_pressure = 3.0e3;      % Pa absolute
P.fluid.cavitation_recharge = 1.0e-7;% m^3/(s*sqrt(Pa)), reduced-order refill
P.supply.tank_pressure = 1.0e5;      % Pa absolute
P.supply.Ps_before = 12.1e6;         % Pa absolute
P.supply.Ps_after = 9.1e6;           % Pa absolute
P.temperature.before = 40;           % degC
P.temperature.after = 70;            % degC

% Symmetric double-rod cylinder and load
P.cylinder.A = 3.0e-3;               % m^2
P.cylinder.V1 = 1.2e-3;              % m^3
P.cylinder.V2 = 1.2e-3;              % m^3
P.cylinder.mass = 500;                % kg
P.cylinder.leak_internal_ref = 1.0e-12; % m^3/(s*Pa)
P.cylinder.leak_external_ref = 2.0e-13; % m^3/(s*Pa)
P.cylinder.B_ref = 2.5e3;            % N*s/m
P.cylinder.F_coulomb = 2.2e3;        % N
P.cylinder.F_static = 3.5e3;         % N
P.cylinder.v_stribeck = 0.020;       % m/s
P.cylinder.v_smooth = 2.0e-4;        % m/s
P.cylinder.x_min = -0.040;           % m
P.cylinder.x_max = 0.040;            % m
P.cylinder.stop_stiffness = 2.0e8;   % N/m
P.cylinder.stop_damping = 2.0e5;     % N*s/m
P.cylinder.initial = [0; 0; 6.1e6; 6.1e6]; % [x;v;p1;p2]
P.load.force_before = 0;             % N
P.load.force_after = 4.0e3;          % N

% Hydraulic motor and rotational load
P.motor.Dm = 1.6e-5;                 % m^3/rad
P.motor.VA = 5.0e-4;                 % m^3
P.motor.VB = 5.0e-4;                 % m^3
P.motor.J = 0.60;                    % kg*m^2
P.motor.leak_internal_ref = 1.0e-12; % m^3/(s*Pa)
P.motor.leak_external_ref = 2.0e-13; % m^3/(s*Pa)
P.motor.B_ref = 0.80;                % N*m*s/rad
P.motor.T_coulomb = 4.0;             % N*m
P.motor.T_static = 6.5;              % N*m
P.motor.w_stribeck = 0.50;           % rad/s
P.motor.w_smooth = 0.01;             % rad/s
P.motor.initial = [0; 0; 6.1e6; 6.1e6]; % [theta;omega;pA;pB]
P.load.torque_before = 0;            % N*m
P.load.torque_after = 12.0;           % N*m

% Feature flags. Disabled features remain visible in the block diagram but
% are parameterized to have no effect.
P.enable.square_root_flow = true;
P.enable.supply_variation = true;
P.enable.cavitation = true;
P.enable.friction = true;
P.enable.deadzone = true;
P.enable.saturation = true;
P.enable.stroke_limit = true;
P.enable.temperature = true;

switch lower(configuration)
    case 'cylinder_all'
        % Defaults: all requested nonlinearities enabled.

    case 'cylinder_hydraulic'
        P.test.command_after = 0.018;
        P.supply.Ps_after = 5.0e6;
        P.load.force_after = 8.0e3;
        P.enable.friction = false;
        P.enable.deadzone = false;
        P.enable.stroke_limit = false;
        P.enable.temperature = false;
        P.temperature.after = P.temperature.before;

    case 'cylinder_friction'
        P.test.command_after = 0.004;
        P.supply.Ps_after = P.supply.Ps_before;
        P.temperature.after = P.temperature.before;
        P.load.force_after = 0;
        P.enable.supply_variation = false;
        P.enable.stroke_limit = false;
        P.enable.temperature = false;

    case 'cylinder_stroke'
        P.test.command_after = 0.060;
        P.supply.Ps_after = P.supply.Ps_before;
        P.temperature.after = P.temperature.before;
        P.load.force_after = 0;
        P.cylinder.x_min = -0.035;
        P.cylinder.x_max = 0.035;
        P.enable.supply_variation = false;
        P.enable.temperature = false;

    case 'cylinder_temperature'
        P.test.command_after = 0.015;
        P.supply.Ps_after = P.supply.Ps_before;
        P.temperature.before = 30;
        P.temperature.after = 80;
        P.load.force_after = 2.0e3;
        P.enable.supply_variation = false;
        P.enable.stroke_limit = false;

    case 'motor_all'
        P.test.command_after = 0.80;
        P.supply.Ps_after = 8.0e6;
        P.temperature.after = 75;
        P.enable.stroke_limit = false;

    otherwise
        error('ehss:UnknownConfiguration', ...
            'Unknown nonlinear model configuration: %s', configuration);
end
end
