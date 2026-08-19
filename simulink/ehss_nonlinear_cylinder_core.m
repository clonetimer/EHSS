function [dx, diagnostic] = ehss_nonlinear_cylinder_core(x, u, P)
%EHSS_NONLINEAR_CYLINDER_CORE Nonlinear valve-controlled cylinder equations.
% x = [position; velocity; chamber1_pressure; chamber2_pressure]
% u = [valve_spool; supply_pressure; oil_temperature; external_load_force]
% diagnostic = [q1;q2;friction;stop_force;hydraulic_force;beta;mu_ratio;cavitation]

x = x(:);
u = u(:);
position = x(1);
velocity = x(2);
p1 = x(3);
p2 = x(4);
spool = u(1);
Ps = max(u(2), P.supply.tank_pressure + 1.0e4);
temperature = u(3);
load_force = u(4);
Pt = P.supply.tank_pressure;
pv = P.fluid.vapor_pressure;

[beta, mu_ratio] = fluid_properties(temperature, P);
Cint = P.cylinder.leak_internal_ref/mu_ratio;
Cext = P.cylinder.leak_external_ref/mu_ratio;
Bvis = P.cylinder.B_ref*mu_ratio;

if P.enable.square_root_flow
    Kor = P.valve.Cd*P.valve.gradient*sqrt(2/P.fluid.rho);
    if spool >= 0
        q1 = Kor*spool*signed_sqrt(Ps-p1);
        q2 = -Kor*spool*signed_sqrt(p2-Pt);
    else
        q1 = Kor*spool*signed_sqrt(p1-Pt);
        q2 = -Kor*spool*signed_sqrt(Ps-p2);
    end
else
    qL = P.valve.Kqx_linear*spool - ...
        P.valve.Kc_linear*(p1-p2);
    q1 = qL;
    q2 = -qL;
end

cav1 = 0;
cav2 = 0;
if P.enable.cavitation
    cav1 = P.fluid.cavitation_recharge*sqrt(max(pv-p1, 0));
    cav2 = P.fluid.cavitation_recharge*sqrt(max(pv-p2, 0));
end

leak12 = Cint*(p1-p2);
dp1 = beta/P.cylinder.V1 * ...
    (q1 + cav1 - P.cylinder.A*velocity - leak12 - Cext*(p1-Pt));
dp2 = beta/P.cylinder.V2 * ...
    (q2 + cav2 + P.cylinder.A*velocity + leak12 - Cext*(p2-Pt));

if P.enable.cavitation
    if p1 <= pv && dp1 < 0
        dp1 = 0;
    end
    if p2 <= pv && dp2 < 0
        dp2 = 0;
    end
end

if P.enable.friction
    stribeck = P.cylinder.F_coulomb + ...
        (P.cylinder.F_static-P.cylinder.F_coulomb)* ...
        exp(-(abs(velocity)/P.cylinder.v_stribeck)^2);
    friction_force = Bvis*velocity + ...
        stribeck*tanh(velocity/P.cylinder.v_smooth);
else
    friction_force = Bvis*velocity;
end

stop_force = 0;
if P.enable.stroke_limit
    if position > P.cylinder.x_max
        stop_force = P.cylinder.stop_stiffness*(position-P.cylinder.x_max) + ...
            P.cylinder.stop_damping*max(velocity,0);
    elseif position < P.cylinder.x_min
        stop_force = P.cylinder.stop_stiffness*(position-P.cylinder.x_min) + ...
            P.cylinder.stop_damping*min(velocity,0);
    end
end

hydraulic_force = P.cylinder.A*(p1-p2);
acceleration = (hydraulic_force-friction_force-stop_force-load_force) / ...
    P.cylinder.mass;

dx = [velocity; acceleration; dp1; dp2];
cavitation_indicator = double(p1 <= pv || p2 <= pv || cav1 > 0 || cav2 > 0);
diagnostic = [q1; q2; friction_force; stop_force; hydraulic_force; ...
    beta; mu_ratio; cavitation_indicator];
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
