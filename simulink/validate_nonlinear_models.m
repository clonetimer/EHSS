function results = validate_nonlinear_models(modelDir)
%VALIDATE_NONLINEAR_MODELS Update and simulate all generated nonlinear models.

if nargin < 1 || isempty(modelDir)
    modelDir = fullfile(pwd, 'generated_nonlinear_models');
end
addpath(modelDir);
names = {
    'ehss_nl_cylinder_all_effects'
    'ehss_nl_cylinder_valve_supply_cavitation'
    'ehss_nl_cylinder_friction_deadzone_saturation'
    'ehss_nl_cylinder_stroke_limit'
    'ehss_nl_cylinder_temperature'
    'ehss_nl_motor_all_effects'};

results = struct('Model',names,'Update','','Simulation','','Message','');
for k = 1:numel(names)
    mdl = names{k};
    file = fullfile(modelDir, [mdl '.slx']);
    try
        load_system(file);
        set_param(mdl, 'SimulationCommand', 'update');
        results(k).Update = 'PASS';
        sim(mdl);
        results(k).Simulation = 'PASS';
    catch ME
        if isempty(results(k).Update)
            results(k).Update = 'FAIL';
            results(k).Simulation = 'NOT RUN';
        else
            results(k).Simulation = 'FAIL';
        end
        results(k).Message = getReport(ME, 'extended', 'hyperlinks', 'off');
    end
    if bdIsLoaded(mdl)
        close_system(mdl, 0);
    end
end
disp(struct2table(results));
end
