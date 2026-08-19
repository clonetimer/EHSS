function [dx, diagnostic] = ehss_nonlinear_motor_core(x, u, P)
%EHSS_NONLINEAR_MOTOR_CORE Nonlinear valve-controlled hydraulic motor equations.
% x = [angle; angular_speed; portA_pressure; portB_pressure]
% u = [valve_spool; supply_pressure; oil_temperature; external_load_torque]
% diagnostic = [qA;qB;friction_torque;hydraulic_torque;beta;mu_ratio;cavitation]

x = x(:);
u = u(:);
angle = x(1); %#ok<NASGU>
omega = x(2);
pA = x(3);
pB = x(4);
spool = u(1);
Ps = max(u(2), P.supply.tank_pressure + 1.0e4);
temperature = u(3);
load_torque = u(4);
Pt = P.supply.tank_pressure;
pv = P.fluid.vapor_pressure;

[beta, mu_ratio] = fluid_properties(temperature, P);
Cint = P.motor.leak_internal_ref/mu_ratio;
Cext = P.motor.leak_external_ref/mu_ratio;
Bvis = P.motor.B_ref*mu_ratio;

if P.enable.square_root_flow
    Kor = P.valve.Cd*P.valve.gradient*sqrt(2/P.fluid.rho);
    if spool >= 0
        qA = Kor*spool*signed_sqrt(Ps-pA);
        qB = -Kor*spool*signed_sqrt(pB-Pt);
    else
        qA = Kor*spool*signed_sqrt(pA-Pt);
        qB = -Kor*spool*signed_sqrt(Ps-pB);
    end
else
    qL = P.valve.Kqx_linear*spool - ...
        P.valve.Kc_linear*(pA-pB);
    qA = qL;
    qB = -qL;
end

cavA = 0;
cavB = 0;
if P.enable.cavitation
    cavA = P.fluid.cavitation_recharge*sqrt(max(pv-pA, 0));
    cavB = P.fluid.cavitation_recharge*sqrt(max(pv-pB, 0));
end

leakAB = Cint*(pA-pB);
dpA = beta/P.motor.VA * ...
    (qA+cavA-P.motor.Dm*omega-leakAB-Cext*(pA-Pt));
dpB = beta/P.motor.VB * ...
    (qB+cavB+P.motor.Dm*omega+leakAB-Cext*(pB-Pt));

if P.enable.cavitation
    if pA <= pv && dpA < 0
        dpA = 0;
    end
    if pB <= pv && dpB < 0
        dpB = 0;
    end
end

if P.enable.friction
    stribeck = P.motor.T_coulomb + ...
        (P.motor.T_static-P.motor.T_coulomb)* ...
        exp(-(abs(omega)/P.motor.w_stribeck)^2);
    friction_torque = Bvis*omega + ...
        stribeck*tanh(omega/P.motor.w_smooth);
else
    friction_torque = Bvis*omega;
end

hydraulic_torque = P.motor.Dm*(pA-pB);
angular_acceleration = (hydraulic_torque-friction_torque-load_torque)/P.motor.J;

dx = [omega; angular_acceleration; dpA; dpB];
cavitation_indicator = double(pA <= pv || pB <= pv || cavA > 0 || cavB > 0);
diagnostic = [qA; qB; friction_torque; hydraulic_torque; beta; ...
    mu_ratio; cavitation_indicator];
end

function [beta, mu_ratio] = fluid_properties(temperature, P)
if P.enable.temperature
    dT = temperature-P.fluid.temperature_ref;
    mu_ratio = exp(-P.fluid.alpha_viscosity*dT);
    mu_ratio = min(max(mu_ratio, P.fluid.viscosity_ratio_min), ...
        P.fluid.viscosity_ratio_max);
    beta = P.fluid.beta_ref*(1-P.fluid.alpha_bulk*dT);
    beta = min(max(beta, P.fluid.beta_min), P.fluid.beta_max);
else
    mu_ratio = 1;
    beta = P.fluid.beta_ref;
end
end

function y = signed_sqrt(value)
y = sign(value)*sqrt(abs(value));
end
