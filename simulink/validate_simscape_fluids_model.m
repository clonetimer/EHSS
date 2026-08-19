function result = validate_simscape_fluids_model(modelDir)
%VALIDATE_SIMSCAPE_FLUIDS_MODEL Compile and simulate the TL high-fidelity model.

sourceDir = fileparts(mfilename('fullpath'));
if nargin < 1 || isempty(modelDir)
    modelDir = fullfile(sourceDir,'generated_models_complete', ...
        'simscape_fluids_models');
end
modelName = 'ehss_tl_cylinder_high_fidelity';
modelFile = fullfile(modelDir,[modelName '.slx']);
if ~exist(modelFile,'file')
    modelFile = build_simscape_fluids_tl_model(modelDir);
end
addpath(sourceDir,modelDir);
load_system(modelFile);
cleanup = onCleanup(@() close_system(modelName,0)); %#ok<NASGU>
P = ehss_simscape_tl_parameters();
apply_ehss_shared_scenario(modelName,P);
set_param(modelName,'SimulationCommand','update');
out = sim(modelName,'ReturnWorkspaceOutputs','on');
state = out.get('tl_state');
temperature = out.get('tl_temperature');
minimumPressure = out.get('tl_min_pressure');

stateData = timeseries_matrix(state);
temperatureData = timeseries_matrix(temperature);
if size(stateData,2) < 4
    error('ehss:InvalidStateOutput','tl_state must contain [x v pA pB].');
end
if size(temperatureData,2) < 2
    error('ehss:InvalidTemperatureOutput', ...
        'tl_temperature must contain A/B chamber temperatures.');
end
minimumPressureData = double(minimumPressure.Data(:));
result.model_file = modelFile;
result.compiled = true;
result.simulated = true;
result.all_outputs_finite = all(isfinite(stateData(:))) && ...
    all(isfinite(temperatureData(:))) && all(isfinite(minimumPressureData));
result.position_within_stroke = all(stateData(:,1) >= P.cylinder.x_min-1e-4) && ...
    all(stateData(:,1) <= P.cylinder.x_max+1e-4);
result.minimum_absolute_pressure_Pa = min(minimumPressureData);
result.maximum_absolute_pressure_Pa = max(max(stateData(:,3:4)));
result.temperature_range_degC = [min(temperatureData(:)), ...
    max(temperatureData(:))]-273.15;
result.pass = result.compiled && result.simulated && ...
    result.all_outputs_finite && result.position_within_stroke && ...
    result.minimum_absolute_pressure_Pa > 0;

fprintf('Thermal Liquid 模型验证：%s\n',modelFile);
fprintf('  有限输出：%d\n',result.all_outputs_finite);
fprintf('  位移未越过冲程：%d\n',result.position_within_stroke);
fprintf('  最低绝对压力：%.6g Pa\n',result.minimum_absolute_pressure_Pa);
fprintf('  温度范围：%.3f 至 %.3f degC\n',result.temperature_range_degC);
fprintf('  总体通过：%d\n',result.pass);
end


function data = timeseries_matrix(ts)
nTime = numel(ts.Time);
data = squeeze(double(ts.Data));
if isvector(data)
    data = data(:);
elseif size(data,1) == nTime
    data = reshape(data,nTime,[]);
elseif size(data,2) == nTime
    data = data.';
    data = reshape(data,nTime,[]);
else
    data = reshape(double(ts.Data),nTime,[]);
end
end
