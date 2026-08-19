function report = self_test_nonlinear_equations()
%SELF_TEST_NONLINEAR_EQUATIONS Basic finite-value tests without Simulink.

Pc = ehss_nonlinear_parameters('cylinder_all');
uc = [0; Pc.supply.Ps_before; Pc.temperature.before; 0];
[dxc, dc] = ehss_nonlinear_cylinder_core(Pc.cylinder.initial, uc, Pc);

Pm = ehss_nonlinear_parameters('motor_all');
um = [0; Pm.supply.Ps_before; Pm.temperature.before; 0];
[dxm, dm] = ehss_nonlinear_motor_core(Pm.motor.initial, um, Pm);

assert(all(isfinite(dxc)) && all(isfinite(dc)), ...
    'Cylinder core returned non-finite values.');
assert(all(isfinite(dxm)) && all(isfinite(dm)), ...
    'Motor core returned non-finite values.');
assert(numel(dxc)==4 && numel(dc)==8, 'Unexpected cylinder dimensions.');
assert(numel(dxm)==4 && numel(dm)==7, 'Unexpected motor dimensions.');

report = struct('CylinderDerivative',dxc,'CylinderDiagnostic',dc, ...
    'MotorDerivative',dxm,'MotorDiagnostic',dm,'Status','PASS');
disp(report);
end
