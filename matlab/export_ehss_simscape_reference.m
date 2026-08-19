function files = export_ehss_simscape_reference(projectRoot, outputDir)
%EXPORT_EHSS_SIMSCAPE_REFERENCE Export V17 Simscape TL signals for C++ alignment.
% The output CSV uses a fixed 1 ms grid and SI units.

if nargin < 1 || isempty(projectRoot)
    projectRoot = fileparts(fileparts(mfilename('fullpath')));
end
if nargin < 2 || isempty(outputDir)
    outputDir = fullfile(projectRoot,'generated_models_complete','cpp_alignment_reference');
end
if ~exist(outputDir,'dir'), mkdir(outputDir); end
addpath(projectRoot);
modelDir = fullfile(projectRoot,'generated_models_complete','simscape_fluids_models');
modelName = 'ehss_tl_cylinder_high_fidelity';
modelFile = fullfile(modelDir,[modelName '.slx']);
if ~exist(modelFile,'file')
    modelFile = build_simscape_fluids_tl_model(modelDir);
end
addpath(modelDir);
load_system(modelFile);
cleanup = onCleanup(@() close_system(modelName,0)); %#ok<NASGU>
P = ehss_simscape_tl_parameters();
apply_ehss_shared_scenario(modelName,P);
set_param(modelName,'SimulationCommand','update');
out = sim(modelName,'ReturnWorkspaceOutputs','on');
state = require_ts(out,'tl_state');
temperature = require_ts(out,'tl_temperature');
spool = require_ts(out,'tl_valve_spool');
command = require_ts(out,'tl_command');
stateData = ts_matrix(state);
tempData = ts_matrix(temperature);
spoolData = ts_matrix(spool);
commandData = ts_matrix(command);
if size(stateData,2) < 4, error('ehss:InvalidStateOutput','tl_state must be [x v pA pB].'); end
if size(tempData,2) < 2, error('ehss:InvalidTemperatureOutput','tl_temperature must be [TA TB].'); end
sampleTime = P.cross_validation.sample_time;
t = (0:sampleTime:P.sim.stop_time)';
reference = table(t, ...
    interp1(double(state.Time(:)),stateData(:,1),t,'linear','extrap'), ...
    interp1(double(state.Time(:)),stateData(:,2),t,'linear','extrap'), ...
    interp1(double(state.Time(:)),stateData(:,3),t,'linear','extrap'), ...
    interp1(double(state.Time(:)),stateData(:,4),t,'linear','extrap'), ...
    interp1(double(temperature.Time(:)),tempData(:,1),t,'linear','extrap'), ...
    interp1(double(temperature.Time(:)),tempData(:,2),t,'linear','extrap'), ...
    interp1(double(spool.Time(:)),spoolData(:,1),t,'linear','extrap'), ...
    interp1(double(command.Time(:)),commandData(:,1),t,'previous','extrap'), ...
    'VariableNames',{'time_s','position_m','velocity_m_s','pressure_a_pa','pressure_b_pa', ...
    'temperature_a_k','temperature_b_k','valve_spool_m','command_m'});
csvFile = fullfile(outputDir,'simscape_tl_reference.csv');
writetable(reference,csvFile);
metadata.model = modelName;
metadata.model_file = modelFile;
metadata.matlab_release = version('-release');
metadata.export_revision = 'ehss-cpp-alignment-v0.3.0';
metadata.sample_time_s = sampleTime;
metadata.sample_count = height(reference);
metadata.columns = reference.Properties.VariableNames;
metadata.parameters = struct( ...
    'valve_max_spool_m',P.valve.max_spool, ...
    'valve_deadzone_current_a',P.valve.deadzone_current, ...
    'valve_wn_rad_s',P.valve.wn, ...
    'valve_gain_m_a',P.valve.Ksv, ...
    'valve_area_gradient_m',P.valve.gradient, ...
    'pipe_diameter_m',P.tl.pipe.diameter, ...
    'actuator_area_m2',P.cylinder.A, ...
    'actuator_mass_kg',P.cylinder.mass, ...
    'relief_cracking_pressure_pa',P.tl.relief.cracking_pressure);
jsonFile = fullfile(outputDir,'simscape_tl_reference_metadata.json');
fid = fopen(jsonFile,'w');
if fid < 0, error('ehss:WriteFailed','Cannot write %s',jsonFile); end
fwrite(fid,jsonencode(metadata,'PrettyPrint',true),'char');
fclose(fid);
files = struct('csv',csvFile,'metadata',jsonFile,'model',modelFile);
fprintf('Simscape C++ alignment reference exported:\n  %s\n  %s\n',csvFile,jsonFile);
end

function ts = require_ts(out,name)
ts = out.get(name);
if isempty(ts) || ~isa(ts,'timeseries')
    error('ehss:MissingSimulationOutput','Missing timeseries %s.',name);
end
end

function data = ts_matrix(ts)
n = numel(ts.Time);
data = squeeze(double(ts.Data));
if isvector(data), data = data(:);
elseif size(data,1) == n, data = reshape(data,n,[]);
elseif size(data,2) == n, data = reshape(data.',n,[]);
else, data = reshape(double(ts.Data),n,[]);
end
end
