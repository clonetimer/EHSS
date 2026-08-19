function results = validate_generated_models(modelDir)
%VALIDATE_GENERATED_MODELS Update and simulate every generated model.
% Run this after build_all_ehss_models. A failed model records the complete
% MATLAB error message instead of stopping validation of the remaining ones.

if nargin < 1 || isempty(modelDir)
    modelDir = fullfile(pwd, 'generated_models');
end

names = {
    'ehss_valve_cylinder_asymmetric'
    'ehss_valve_cylinder_symmetric'
    'ehss_valve_hydraulic_motor'
    'ehss_pump_cylinder'
    'ehss_pump_hydraulic_motor'
    'ehss_valve_cylinder_reduced'};

results = struct('Model', names, 'Update', '', 'Simulation', '', 'Message', '');
for k = 1:numel(names)
    mdl = names{k};
    file = fullfile(modelDir, [mdl '.slx']);
    try
        load_system(file);
        set_param(mdl, 'SimulationCommand', 'update');
        results(k).Update = 'PASS';
        sim(mdl);
        results(k).Simulation = 'PASS';
        results(k).Message = '';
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
