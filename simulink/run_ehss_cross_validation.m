function results = run_ehss_cross_validation(rootOutputDir)
%RUN_EHSS_CROSS_VALIDATION Compare reduced nonlinear and TL plant models.
%   RESULTS = RUN_EHSS_CROSS_VALIDATION(ROOTOUTPUTDIR) builds missing models,
%   applies the same P structure to both, simulates both models, aligns the
%   outputs, computes global and event-window metrics, and writes MAT, CSV,
%   and PNG results.

sourceDir = fileparts(mfilename('fullpath'));
if nargin < 1 || isempty(rootOutputDir)
    rootOutputDir = fullfile(sourceDir,'generated_models_complete');
end
addpath(sourceDir);

nonlinearDir = fullfile(rootOutputDir,'nonlinear_models');
tlDir = fullfile(rootOutputDir,'simscape_fluids_models');
nlModel = 'ehss_nl_cylinder_all_effects';
tlModel = 'ehss_tl_cylinder_high_fidelity';
nlFile = fullfile(nonlinearDir,[nlModel '.slx']);
tlFile = fullfile(tlDir,[tlModel '.slx']);

if ~exist(nlFile,'file')
    build_nonlinear_ehss_models(nonlinearDir);
end
if ~exist(tlFile,'file')
    build_simscape_fluids_tl_model(tlDir);
end
addpath(nonlinearDir,tlDir);
P = ehss_simscape_tl_parameters();

load_system(nlFile);
load_system(tlFile);
cleanup = onCleanup(@() close_models(nlModel,tlModel)); %#ok<NASGU>
apply_ehss_shared_scenario(nlModel,P);
apply_ehss_shared_scenario(tlModel,P);

fprintf('正在仿真降阶非线性模型：%s\n',nlModel);
outReduced = sim(nlModel,'ReturnWorkspaceOutputs','on');
fprintf('正在仿真 Thermal Liquid 高保真模型：%s\n',tlModel);
outTL = sim(tlModel,'ReturnWorkspaceOutputs','on');

nlState = read_timeseries(outReduced,'nl_state');
tlState = read_timeseries(outTL,'tl_state');
tlTemperature = read_timeseries(outTL,'tl_temperature');
tlMinPressure = read_timeseries(outTL,'tl_min_pressure');

[summaryTable,windowTable,aligned] = ...
    ehss_cross_validation_metrics(nlState,tlState,P);
results.parameters = P;
results.summary = summaryTable;
results.windows = windowTable;
results.aligned = aligned;
results.thermal_liquid_temperature = tlTemperature;
results.thermal_liquid_min_pressure = tlMinPressure;
results.low_pressure_detected = ...
    min(double(tlMinPressure.Data(:))) < ...
    P.cross_validation.low_pressure_warning;
results.minimum_absolute_pressure_Pa = min(double(tlMinPressure.Data(:)));

resultDir = fullfile(rootOutputDir,P.cross_validation.result_directory);
if ~exist(resultDir,'dir')
    mkdir(resultDir);
end
writetable(summaryTable,fullfile(resultDir,'总体交叉验证指标.csv'), ...
    'Encoding','UTF-8');
writetable(windowTable,fullfile(resultDir,'分工况交叉验证指标.csv'), ...
    'Encoding','UTF-8');
save(fullfile(resultDir,'交叉验证结果.mat'),'results');
write_step_metrics(resultDir,aligned);
create_plots(resultDir,aligned,tlTemperature,tlMinPressure,P);
write_summary_text(resultDir,results);

fprintf('\n交叉验证完成，结果目录：\n  %s\n',resultDir);
disp(summaryTable);
if results.low_pressure_detected
    warning('ehss:LowPressureDetected', ...
        'Thermal Liquid model minimum pressure %.3g Pa is below warning threshold %.3g Pa.', ...
        results.minimum_absolute_pressure_Pa, ...
        P.cross_validation.low_pressure_warning);
end
end

function ts = read_timeseries(simOut,name)
try
    ts = simOut.get(name);
catch
    ts = [];
end
if isempty(ts) || ~isa(ts,'timeseries')
    error('ehss:MissingSimulationOutput', ...
        'Simulation output %s is missing or is not a timeseries.',name);
end
end

function create_plots(resultDir,aligned,temperature,minPressure,P)
t = aligned.time;

fig = figure('Visible','off','Name','位置交叉验证');
plot(t,aligned.reduced(:,1),'LineWidth',1.1); hold on
plot(t,aligned.thermal_liquid(:,1),'--','LineWidth',1.1);
yline(P.test.command_after,':'); grid on
xlabel('时间 / s'); ylabel('位移 / m');
legend('降阶非线性','Thermal Liquid','指令','Location','best');
title('液压缸位置响应交叉验证');
exportgraphics(fig,fullfile(resultDir,'位置响应对比.png'),'Resolution',160);
close(fig);

fig = figure('Visible','off','Name','腔压交叉验证');
plot(t,aligned.reduced(:,3)/1e6,'LineWidth',1.1); hold on
plot(t,aligned.thermal_liquid(:,3)/1e6,'--','LineWidth',1.1);
plot(t,aligned.reduced(:,4)/1e6,'LineWidth',1.1);
plot(t,aligned.thermal_liquid(:,4)/1e6,'--','LineWidth',1.1); grid on
xlabel('时间 / s'); ylabel('绝对压力 / MPa');
legend('降阶 A腔','TL A腔','降阶 B腔','TL B腔','Location','best');
title('两腔绝对压力交叉验证');
exportgraphics(fig,fullfile(resultDir,'两腔压力对比.png'),'Resolution',160);
close(fig);

fig = figure('Visible','off','Name','模型偏差');
plot(t,aligned.error_tl_minus_reduced(:,1)*1e3,'LineWidth',1.1); grid on
xlabel('时间 / s'); ylabel('TL - 降阶 / mm');
title('位置模型偏差');
exportgraphics(fig,fullfile(resultDir,'位置模型偏差.png'),'Resolution',160);
close(fig);

fig = figure('Visible','off','Name','温度与最低压力');
Ttime = double(temperature.Time(:));
Tdata = timeseries_matrix(temperature);
if size(Tdata,2) < 2
    error('ehss:InvalidTemperatureOutput', ...
        'Thermal Liquid temperature output must contain A/B chamber columns.');
end
plot(Ttime,Tdata(:,1)-273.15,'LineWidth',1.1); hold on
plot(Ttime,Tdata(:,2)-273.15,'--','LineWidth',1.1); grid on
xlabel('时间 / s'); ylabel('温度 / degC');
legend('A腔','B腔','Location','best');
title('Thermal Liquid 腔体温度');
exportgraphics(fig,fullfile(resultDir,'腔体温度.png'),'Resolution',160);
close(fig);

fig = figure('Visible','off','Name','最低绝对腔压');
plot(double(minPressure.Time(:)),double(minPressure.Data(:))/1e5, ...
    'LineWidth',1.1); hold on
yline(P.cross_validation.low_pressure_warning/1e5,'--'); grid on
xlabel('时间 / s'); ylabel('最低绝对腔压 / bar');
legend('最低腔压','预警阈值','Location','best');
title('空化风险低压判据');
exportgraphics(fig,fullfile(resultDir,'最低绝对腔压.png'),'Resolution',160);
close(fig);
end

function write_step_metrics(resultDir,aligned)
name = {'降阶非线性';'Thermal Liquid'};
m = [aligned.reduced_step;aligned.thermal_liquid_step];
T = table(name, ...
    [m.initial]',[m.target]',[m.final]', ...
    [m.rise_time_10_90]',[m.settling_time_2pct]',[m.overshoot_percent]', ...
    'VariableNames',{'模型','初值_m','指令_m','终值_m', ...
    '上升时间10到90_s','调节时间2pct_s','超调量_pct'});
writetable(T,fullfile(resultDir,'阶跃响应指标.csv'),'Encoding','UTF-8');
end

function write_summary_text(resultDir,results)
file = fullfile(resultDir,'交叉验证摘要.txt');
fid = fopen(file,'w');
if fid < 0
    error('ehss:SummaryWriteFailed','Cannot open summary file: %s',file);
end
cleanup = onCleanup(@() fclose(fid)); %#ok<NASGU>
fprintf(fid,'电液伺服缸降阶非线性模型与 Simscape Fluids Thermal Liquid 交叉验证\n');
fprintf(fid,'MATLAB release: %s\n',version('-release'));
fprintf(fid,'最低绝对腔压: %.9g Pa\n',results.minimum_absolute_pressure_Pa);
fprintf(fid,'低压预警: %d\n\n',results.low_pressure_detected);
fprintf(fid,'说明：Thermal Liquid 是单相热液域。补油单向阀、最低压力以及\n');
fprintf(fid,'R2026a+ 可用的夹带空气用于识别和缓解空化风险，不构成完整汽液两相空化预测。\n\n');
fprintf(fid,'%s\n',evalc('disp(results.summary)'));
fprintf(fid,'%s\n',evalc('disp(results.windows)'));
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

function close_models(varargin)
for k = 1:nargin
    if bdIsLoaded(varargin{k})
        close_system(varargin{k},0);
    end
end
end
