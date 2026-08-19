function P = ehss_default_parameters()
%EHSS_DEFAULT_PARAMETERS Example SI-unit parameters for the generated models.
% These values are for model checkout and numerical demonstration only.
% Replace them with data identified from the actual valve, cylinder/motor,
% piping, load, and sensor before using the model for engineering decisions.

% General test settings
P.test.step_time = 0.05;          % s
P.test.Ui_position = 0.50;        % V, command voltage
P.test.Ui_angle = 0.50;           % V, command voltage
P.test.load_force = 0;            % N, default disturbance disabled
P.test.load_torque = 0;           % N*m, default disturbance disabled

% Effective fluid bulk modulus
P.fluid.beta_e = 7.0e8;           % Pa

% Electronic amplifier and feedback sensors
P.control.kA = 0.10;              % A/V, valve amplifier current gain
P.control.kpA = 1.00;             % 1, pump servo amplifier gain
P.control.kd_x = 100.0;           % V/m, position feedback gain
P.control.kd_theta = 5.0;         % V/rad, angular feedback gain

% Electrohydraulic servo valve: Xv(s)/Is(s)
P.valve.Ksv = 5.0e-4;             % m/A, valve spool DC gain
P.valve.wn = 2*pi*80;             % rad/s
P.valve.zeta = 0.75;              % 1
P.valve.num = P.valve.Ksv*P.valve.wn^2;
P.valve.den = [1, 2*P.valve.zeta*P.valve.wn, P.valve.wn^2];
P.valve.Kqx = 0.80;               % m^2/s, linearized flow gain
P.valve.Kc = 1.5e-11;             % m^3/(s*Pa), pressure-flow coefficient

% Symmetric hydraulic cylinder and translational load
P.cyl.A = 3.0e-3;                 % m^2, effective piston area A_L
P.cyl.Vt = 3.0e-3;                % m^3, total compressed volume
P.cyl.Cp = 1.0e-12;               % m^3/(s*Pa), actuator leakage coefficient
P.cyl.m = 500.0;                  % kg
P.cyl.B = 4.0e3;                  % N*s/m
P.cyl.Kce = P.valve.Kc + P.cyl.Cp;
P.cyl.Ch = P.cyl.Vt/(4*P.fluid.beta_e);

% Asymmetric cylinder linearized about a fixed piston position
P.asym.A1 = 3.0e-3;               % m^2
P.asym.A2 = 2.2e-3;               % m^2
P.asym.V1 = 1.5e-3;               % m^3
P.asym.V2 = 1.2e-3;               % m^3
P.asym.Kqx1 = 0.80;               % m^2/s
P.asym.Kqx2 = 0.65;               % m^2/s
P.asym.Kqp1 = 1.5e-11;            % m^3/(s*Pa)
P.asym.Kqp2 = 1.5e-11;            % m^3/(s*Pa)
P.asym.m = 500.0;                 % kg
P.asym.B = 4.0e3;                 % N*s/m

% Hydraulic motor and rotational load
% Dm is expressed per radian. If the datasheet gives m^3/rev, divide by 2*pi.
P.motor.Dm = 1.6e-5;              % m^3/rad
P.motor.Vt = 1.0e-3;              % m^3
P.motor.Cm = 1.0e-12;             % m^3/(s*Pa)
P.motor.J = 0.60;                 % kg*m^2
P.motor.B = 3.0;                  % N*m*s/rad
P.motor.Kce = P.valve.Kc + P.motor.Cm;
P.motor.Ch = P.motor.Vt/(4*P.fluid.beta_e);

% Variable-displacement pump servo: theta_p(s)/u(s)
P.pump.Ksp = 0.05;                % normalized swash command per V
P.pump.wn = 2*pi*20;              % rad/s
P.pump.zeta = 0.80;               % 1
P.pump.num = P.pump.Ksp*P.pump.wn^2;
P.pump.den = [1, 2*P.pump.zeta*P.pump.wn, P.pump.wn^2];
P.pump.kdp = 1.0;                 % displacement control coefficient
P.pump.omega = 2*pi*1500/60;      % rad/s, pump shaft speed
P.pump.Dp = 40e-6;                % m^3/rev
% Correct when omega is rad/s and Dp is m^3/rev.
P.pump.Kflow = P.pump.kdp*P.pump.omega*P.pump.Dp/(2*pi);
P.pump.Cpp = 5.0e-12;             % m^3/(s*Pa), pump leakage

% Pump-controlled cylinder and motor effective leakage
P.pump_cyl.Kce = P.pump.Cpp + P.cyl.Cp;
P.pump_motor.Cpm = 1.0e-12;       % m^3/(s*Pa), motor leakage
P.pump_motor.Kce = P.pump.Cpp + P.pump_motor.Cpm;

% Slide-11 reduced-order parameters (standard approximation)
% Neglects the small constant term B*Kce/A^2 when normalizing the hydraulic
% second-order denominator, matching the form shown in the diagram.
P.reduced.wn = P.cyl.A/sqrt(P.cyl.m*P.cyl.Ch);
P.reduced.zeta = (P.cyl.m*P.cyl.Kce + P.cyl.B*P.cyl.Ch) / ...
    (2*P.cyl.A*sqrt(P.cyl.m*P.cyl.Ch));
P.reduced.num = P.reduced.wn^2;
P.reduced.den = [1, 2*P.reduced.zeta*P.reduced.wn, P.reduced.wn^2];
end
