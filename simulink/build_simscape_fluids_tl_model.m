function modelFile = build_simscape_fluids_tl_model(outputDir)
%BUILD_SIMSCAPE_FLUIDS_TL_MODEL Build a high-fidelity Thermal Liquid plant.
%
%   MODELFILE = BUILD_SIMSCAPE_FLUIDS_TL_MODEL(OUTPUTDIR) creates
%   ehss_tl_cylinder_high_fidelity.slx. The controller, valve-spool
%   dynamics, command, supply-pressure change, oil-temperature change, and
%   external load profile are identical to the reduced nonlinear cylinder
%   model. The plant uses Simscape Fluids Thermal Liquid blocks.
%
%   Programmatic physical-port connection uses simscape.addConnection and
%   simscape.connectionPortProperties, introduced in R2025a. The physical
%   component blocks themselves are available in earlier releases, but this
%   builder intentionally fails rather than guessing port indices when the
%   named-port API is unavailable.

sourceDir = fileparts(mfilename('fullpath'));
expectedRevision = 'R2025b-contract-v17';
fprintf('构建器修订：%s\n',expectedRevision);
if nargin < 1 || isempty(outputDir)
    outputDir = fullfile(sourceDir,'generated_simscape_fluids_models');
end
if ~exist(outputDir,'dir')
    mkdir(outputDir);
end
addpath(sourceDir);

check = check_simscape_fluids_environment(false);
if ~isfield(check,'detector_revision') || ...
        ~strcmp(string(check.detector_revision),string(expectedRevision))
    actualRevision = "missing";
    if isfield(check,'detector_revision')
        actualRevision = string(check.detector_revision);
    end
    error('ehss:PackageRevisionMismatch', [ ...
        'EHSS package files are from different revisions. Builder expects %s ' ...
        'but environment checker reports %s. Replace the flat V17 patch files ' ...
        'in the same project directory before building.'], ...
        expectedRevision,char(actualRevision));
end
if isfield(check,'resolver_revision') && ...
        ~strcmp(string(check.resolver_revision),string(expectedRevision))
    error('ehss:PackageRevisionMismatch', [ ...
        'EHSS library resolver revision is %s, but builder expects %s. ' ...
        'Replace ehss_find_simscape_library_block.m from the V17 patch.'], ...
        char(string(check.resolver_revision)),expectedRevision);
end
if ~check.product_ready
    error('ehss:SimscapeFluidsUnavailable', [ ...
        'Simscape Fluids Thermal Liquid libraries are unavailable. ' ...
        'Run check_simscape_fluids_environment for details.']);
end
if ~check.has_named_port_api
    error('ehss:NamedPortAPIRequired', [ ...
        'This automatic builder requires MATLAB R2025a or newer because ' ...
        'it uses simscape.addConnection and ' ...
        'simscape.connectionPortProperties.']);
end

P = ehss_simscape_tl_parameters();
mdl = 'ehss_tl_cylinder_high_fidelity';
if bdIsLoaded(mdl)
    close_system(mdl,0);
end
new_system(mdl);
set_param(mdl, ...
    'Description',[ ...
    '电液伺服缸 Simscape Fluids Thermal Liquid 高保真对象模型；' ...
    '与综合非线性降阶模型共用控制器与测试工况。'], ...
    'SolverType','Variable-step', ...
    'Solver','ode23t', ...
    'StopTime',num2str(P.sim.stop_time,16), ...
    'RelTol',num2str(P.sim.rel_tol,16), ...
    'MaxStep',num2str(P.sim.max_step,16), ...
    'ReturnWorkspaceOutputs','on');
try
    set_param(mdl,'SimscapeLogType','all');
catch
    % Simscape logging parameter names differ in older releases.
end
set_param(mdl,'InitFcn',[ ...
    'modelFile=get_param(bdroot,''FileName'');' ...
    'if ~isempty(modelFile),addpath(fileparts(modelFile));end']);
modelWorkspace = get_param(mdl,'ModelWorkspace');
assignin(modelWorkspace,'P',P);

%% Shared controller and test signals
add_step(mdl,'位置指令',[30 60 70 90], ...
    P.test.command_time,P.test.command_before,P.test.command_after);
add_sum(mdl,'位置误差',[115 58 145 92],'+-');
add_gain(mdl,'位置比例控制器',[180 55 255 95],'P.control.Kp_position');
add_block('simulink/Discontinuities/Dead Zone',[mdl '/伺服阀电流死区'], ...
    'Position',[290 55 375 95], ...
    'LowerValue','-P.valve.deadzone_current', ...
    'UpperValue','P.valve.deadzone_current');
add_tf(mdl,'伺服阀二阶动态',[415 53 525 97], ...
    'P.valve.num','P.valve.den');
add_block('simulink/Discontinuities/Saturation',[mdl '/阀芯位移饱和'], ...
    'Position',[565 55 650 95], ...
    'LowerLimit','-P.valve.max_spool', ...
    'UpperLimit','P.valve.max_spool');

add_step(mdl,'供压变化',[30 150 70 180], ...
    P.test.supply_time,P.supply.Ps_before,P.supply.Ps_after);
add_block('simulink/Math Operations/Bias',[mdl '/供压转压差'], ...
    'Position',[115 145 200 185], ...
    'Bias','-P.supply.tank_pressure');
add_step(mdl,'油温变化',[30 225 70 255], ...
    P.test.temperature_time,P.temperature.before,P.temperature.after);
add_block('simulink/Math Operations/Bias',[mdl '/摄氏温度转开尔文'], ...
    'Position',[115 220 215 260],'Bias','273.15');
add_step(mdl,'外负载力',[30 300 70 330], ...
    P.test.load_time,P.load.force_before,P.load.force_after);
add_gain(mdl,'外负载方向映射',[115 295 210 335],'-1');

% Simulink/physical-signal interfaces
add_named({'Simulink-PS Converter'},[mdl '/阀芯位移转换'], ...
    [700 45 780 105],{'nesl_utility'});
add_named({'Simulink-PS Converter'},[mdl '/供压压差转换'], ...
    [245 135 325 195],{'nesl_utility'});
add_named({'Simulink-PS Converter'},[mdl '/油温转换'], ...
    [245 210 325 270],{'nesl_utility'});
add_named({'Simulink-PS Converter'},[mdl '/负载力转换'], ...
    [245 285 325 345],{'nesl_utility'});
configure_converter([mdl '/阀芯位移转换'],'m');
configure_converter([mdl '/供压压差转换'],'Pa');
configure_converter([mdl '/油温转换'],'K');
configure_converter([mdl '/负载力转换'],'N');

%% Thermal Liquid and mechanical physical network
add_named({'Thermal Liquid Settings (TL)'},[mdl '/液压油属性'], ...
    [420 500 545 565],{'Thermal Liquid'});
add_named({'Solver Configuration'},[mdl '/物理网络求解器'], ...
    [420 600 545 650],{'nesl_utility'});
reservoirSource = add_named( ...
    {'Controlled Reservoir (TL)','Reservoir (TL)'}, ...
    [mdl '/油箱与温度边界'],[665 500 800 575],{'Thermal Liquid'});
fprintf('储液罐源块：%s\n',reservoirSource);
add_named({'Pressure Source (TL)'},[mdl '/可变供压源'], ...
    [665 365 785 425],{'Thermal Liquid'});
add_named({'Pipe (TL)'},[mdl '/供油管路'], ...
    [865 340 980 410],{'fl_lib','Thermal Liquid'});
add_named({'Pipe (TL)'},[mdl '/回油管路'], ...
    [865 500 980 570],{'fl_lib','Thermal Liquid'});
add_named({'4-Way 3-Position Directional Valve (TL)'}, ...
    [mdl '/四通三位伺服阀'],[1050 360 1215 510], ...
    {'sh_lib','fluids_lib','Directional'});
add_named({'Pipe (TL)'},[mdl '/A腔管路'], ...
    [1280 310 1395 380],{'fl_lib','Thermal Liquid'});
add_named({'Pipe (TL)'},[mdl '/B腔管路'], ...
    [1280 500 1395 570],{'fl_lib','Thermal Liquid'});
add_named({'Double-Acting Actuator (TL)'},[mdl '/双作用液压缸'], ...
    [1480 350 1650 535],{'sh_lib','fluids_lib','Actuators'});
add_named({'Check Valve (TL)'},[mdl '/A腔补油单向阀'], ...
    [1240 650 1360 705],{'sh_lib','fluids_lib','Valves'});
add_named({'Check Valve (TL)'},[mdl '/B腔补油单向阀'], ...
    [1420 650 1540 705],{'sh_lib','fluids_lib','Valves'});
add_named({'Pressure Relief Valve (TL)'},[mdl '/供油溢流阀'], ...
    [900 650 1030 715],{'sh_lib','fluids_lib','Valves'});
add_named({'Temperature Source'},[mdl '/外部恒温热边界'], ...
    [1090 765 1210 815],{'Thermal','Sources'});
add_named({'Convective Heat Transfer'},[mdl '/A腔对环境换热'], ...
    [1340 750 1460 820],{'Thermal','Elements'});
add_named({'Convective Heat Transfer'},[mdl '/B腔对环境换热'], ...
    [1510 750 1630 820],{'Thermal','Elements'});

add_named({'Mass'},[mdl '/等效负载质量'], ...
    [1770 360 1840 420],{'Mechanical','Translational'});
add_named({'Ideal Force Source','Ideal Translational Force Source'},[mdl '/外负载力源'], ...
    [1740 500 1870 570],{'Mechanical','Translational'});
add_named({'Ideal Translational Motion Sensor'},[mdl '/位移速度传感器'], ...
    [1740 630 1880 710],{'Mechanical','Translational'});
add_named({'Mechanical Translational Reference'},[mdl '/机械参考'], ...
    [1775 780 1850 825],{'Mechanical','Translational'});

add_named({'Pressure & Temperature Sensor (TL)'},[mdl '/A腔压力温度传感器'], ...
    [1480 225 1645 300],{'Thermal Liquid'});
add_named({'Pressure & Temperature Sensor (TL)'},[mdl '/B腔压力温度传感器'], ...
    [1480 585 1645 660],{'Thermal Liquid'});

%% Verify all captured R2025b parameter names/options before mutation
preflightFile = fullfile(outputDir,'ehss_tl_component_preflight.txt');
preflight = audit_component_configuration_contracts(mdl,preflightFile);
fprintf('R2025b 精确协议预检：通过（%d 项，覆盖 %d 个模块）\n', ...
    preflight.check_count,preflight.block_count);

%% Configure physical components through the exact R2025b protocol
configure_tl_settings([mdl '/液压油属性']);
configure_reservoir([mdl '/油箱与温度边界']);
configure_pressure_source([mdl '/可变供压源']);
configure_pipe([mdl '/供油管路'],'P.tl.pipe.supply.length', ...
    'P.supply.Ps_before');
configure_pipe([mdl '/回油管路'],'P.tl.pipe.return.length', ...
    'P.supply.tank_pressure');
configure_pipe([mdl '/A腔管路'],'P.tl.pipe.A.length', ...
    'P.tl.actuator.initial_pressure_A');
configure_pipe([mdl '/B腔管路'],'P.tl.pipe.B.length', ...
    'P.tl.actuator.initial_pressure_B');
configure_temperature_source([mdl '/外部恒温热边界']);
configure_actuator_heat_transfer([mdl '/A腔对环境换热']);
configure_actuator_heat_transfer([mdl '/B腔对环境换热']);
configure_valve([mdl '/四通三位伺服阀']);
configure_actuator([mdl '/双作用液压缸']);
configure_check_valve([mdl '/A腔补油单向阀']);
configure_check_valve([mdl '/B腔补油单向阀']);
configure_relief_valve([mdl '/供油溢流阀']);
configure_mass([mdl '/等效负载质量']);
configure_motion_sensor([mdl '/位移速度传感器']);
configure_pressure_temperature_sensor([mdl '/A腔压力温度传感器']);
configure_pressure_temperature_sensor([mdl '/B腔压力温度传感器']);

configuredContract = ehss_verify_r2025b_model_contracts( ...
    mdl,preflightFile,'configured');
fprintf('精确参数协议复核：通过（%d 项，覆盖 %d 个模块）\n', ...
    configuredContract.check_count,configuredContract.block_count);

%% Output interfaces and logging
add_named({'PS-Simulink Converter'},[mdl '/液压缸原始位移转换'], ...
    [1685 120 1770 180],{'nesl_utility'});
add_block('simulink/Math Operations/Bias',[mdl '/位移零点映射'], ...
    'Position',[1810 125 1900 175], ...
    'Bias','-P.tl.actuator.position_output_offset');
add_named({'PS-Simulink Converter'},[mdl '/速度转换'], ...
    [1930 630 2015 690],{'nesl_utility'});
add_named({'PS-Simulink Converter'},[mdl '/A腔压力转换'], ...
    [1685 215 1770 275],{'nesl_utility'});
add_named({'PS-Simulink Converter'},[mdl '/A腔温度转换'], ...
    [1685 285 1770 345],{'nesl_utility'});
add_named({'PS-Simulink Converter'},[mdl '/B腔压力转换'], ...
    [1685 580 1770 640],{'nesl_utility'});
add_named({'PS-Simulink Converter'},[mdl '/B腔温度转换'], ...
    [1685 710 1770 770],{'nesl_utility'});
configure_converter([mdl '/液压缸原始位移转换'],'m');
configure_converter([mdl '/速度转换'],'m/s');
configure_converter([mdl '/A腔压力转换'],'Pa');
configure_converter([mdl '/B腔压力转换'],'Pa');
configure_converter([mdl '/A腔温度转换'],'K');
configure_converter([mdl '/B腔温度转换'],'K');

portAudit = audit_configured_connection_ports(mdl,preflightFile);
fprintf('配置后端口预检：通过（%d 个端点，覆盖 %d 个模块）\n', ...
    portAudit.check_count,portAudit.block_count);

add_block('simulink/Signal Routing/Mux',[mdl '/高保真状态合并'], ...
    'Position',[2070 180 2095 405],'Inputs','4');
add_block('simulink/Signal Routing/Mux',[mdl '/腔温合并'], ...
    'Position',[2070 485 2095 575],'Inputs','2');
add_block('simulink/Math Operations/MinMax',[mdl '/最低腔压'], ...
    'Position',[2070 625 2145 675], ...
    'Function','min','Inputs','2');
add_block('simulink/Sinks/To Workspace',[mdl '/高保真状态输出到工作区'], ...
    'Position',[2160 265 2280 305], ...
    'VariableName','tl_state','SaveFormat','Timeseries');
add_block('simulink/Sinks/To Workspace',[mdl '/腔温输出到工作区'], ...
    'Position',[2160 505 2280 545], ...
    'VariableName','tl_temperature','SaveFormat','Timeseries');
add_block('simulink/Sinks/To Workspace',[mdl '/最低腔压输出到工作区'], ...
    'Position',[2180 630 2300 670], ...
    'VariableName','tl_min_pressure','SaveFormat','Timeseries');
add_block('simulink/Sinks/To Workspace',[mdl '/阀芯位移输出到工作区'], ...
    'Position',[675 5 795 35], ...
    'VariableName','tl_valve_spool','SaveFormat','Timeseries');
add_block('simulink/Sinks/To Workspace',[mdl '/位置指令输出到工作区'], ...
    'Position',[30 5 150 35], ...
    'VariableName','tl_command','SaveFormat','Timeseries');
add_block('simulink/Signal Routing/Mux',[mdl '/位置对比'], ...
    'Position',[1960 80 1985 145],'Inputs','2');
add_block('simulink/Sinks/Scope',[mdl '/位置响应'], ...
    'Position',[2030 90 2090 135]);

%% Simulink signal wiring
wire(mdl,'位置指令/1','位置误差/1');
wire(mdl,'位置误差/1','位置比例控制器/1');
wire(mdl,'位置比例控制器/1','伺服阀电流死区/1');
wire(mdl,'伺服阀电流死区/1','伺服阀二阶动态/1');
wire(mdl,'伺服阀二阶动态/1','阀芯位移饱和/1');
wire(mdl,'阀芯位移饱和/1','阀芯位移转换/1');
wire(mdl,'阀芯位移饱和/1','阀芯位移输出到工作区/1');
wire(mdl,'供压变化/1','供压转压差/1');
wire(mdl,'供压转压差/1','供压压差转换/1');
wire(mdl,'油温变化/1','摄氏温度转开尔文/1');
wire(mdl,'摄氏温度转开尔文/1','油温转换/1');
wire(mdl,'外负载力/1','外负载方向映射/1');
wire(mdl,'外负载方向映射/1','负载力转换/1');
wire(mdl,'位置指令/1','位置指令输出到工作区/1');

wire(mdl,'液压缸原始位移转换/1','位移零点映射/1');
wire(mdl,'位移零点映射/1','位置误差/2');
wire(mdl,'位置指令/1','位置对比/1');
wire(mdl,'位移零点映射/1','位置对比/2');
wire(mdl,'位置对比/1','位置响应/1');
wire(mdl,'位移零点映射/1','高保真状态合并/1');
wire(mdl,'速度转换/1','高保真状态合并/2');
wire(mdl,'A腔压力转换/1','高保真状态合并/3');
wire(mdl,'B腔压力转换/1','高保真状态合并/4');
wire(mdl,'高保真状态合并/1','高保真状态输出到工作区/1');
wire(mdl,'A腔温度转换/1','腔温合并/1');
wire(mdl,'B腔温度转换/1','腔温合并/2');
wire(mdl,'腔温合并/1','腔温输出到工作区/1');
wire(mdl,'A腔压力转换/1','最低腔压/1');
wire(mdl,'B腔压力转换/1','最低腔压/2');
wire(mdl,'最低腔压/1','最低腔压输出到工作区/1');

%% Physical signal and conserving-port connections
connect_phys([mdl '/阀芯位移转换'],{'output','PS','out','S'}, ...
    [mdl '/四通三位伺服阀'],{'S','x','spool'});
connect_phys([mdl '/供压压差转换'],{'output','PS','out','P'}, ...
    [mdl '/可变供压源'],{'P','p','S'});
connect_phys([mdl '/负载力转换'],{'output','PS','out','F'}, ...
    [mdl '/外负载力源'],{'S','F','f'});

% Reservoir pressure is the fixed tank-pressure parameter. R2025b's
% Controlled Reservoir (TL) exposes only a temperature input (T_in); the
% time-varying supply pressure is already imposed as a differential by the
% downstream Pressure Source (TL).
connect_phys([mdl '/油温转换'],{'output','PS','out','T'}, ...
    [mdl '/油箱与温度边界'],{'T_in','T','temperature'});

% Main hydraulic circuit.
connect_phys([mdl '/油箱与温度边界'],{'A','TL','port'}, ...
    [mdl '/可变供压源'],{'A','inlet'});
connect_phys([mdl '/可变供压源'],{'B','outlet'}, ...
    [mdl '/供油管路'],{'A','in'});
connect_phys([mdl '/供油管路'],{'B','out'}, ...
    [mdl '/四通三位伺服阀'],{'P','supply'});
connect_phys([mdl '/四通三位伺服阀'],{'T','tank','return'}, ...
    [mdl '/回油管路'],{'A','in'});
connect_phys([mdl '/回油管路'],{'B','out'}, ...
    [mdl '/油箱与温度边界'],{'A','TL','port'});
connect_phys([mdl '/四通三位伺服阀'],{'A','workA'}, ...
    [mdl '/A腔管路'],{'A','in'});
connect_phys([mdl '/A腔管路'],{'B','out'}, ...
    [mdl '/双作用液压缸'],{'A','chamberA'});
connect_phys([mdl '/四通三位伺服阀'],{'B','workB'}, ...
    [mdl '/B腔管路'],{'A','in'});
connect_phys([mdl '/B腔管路'],{'B','out'}, ...
    [mdl '/双作用液压缸'],{'B','chamberB'});

% Relief and anti-cavitation makeup branches.
connect_phys([mdl '/供油管路'],{'B','out'}, ...
    [mdl '/供油溢流阀'],{'A','P','in'});
connect_phys([mdl '/供油溢流阀'],{'B','T','out'}, ...
    [mdl '/油箱与温度边界'],{'A','TL','port'});
connect_phys([mdl '/油箱与温度边界'],{'A','TL','port'}, ...
    [mdl '/A腔补油单向阀'],{'A','in'});
connect_phys([mdl '/A腔补油单向阀'],{'B','out'}, ...
    [mdl '/双作用液压缸'],{'A','chamberA'});
connect_phys([mdl '/油箱与温度边界'],{'A','TL','port'}, ...
    [mdl '/B腔补油单向阀'],{'A','in'});
connect_phys([mdl '/B腔补油单向阀'],{'B','out'}, ...
    [mdl '/双作用液压缸'],{'B','chamberB'});

% Settings and solver configuration attach to the same TL network.
connect_phys([mdl '/液压油属性'],{'A','TL','port'}, ...
    [mdl '/油箱与温度边界'],{'A','TL','port'});
connect_phys([mdl '/物理网络求解器'],{'port','R','A'}, ...
    [mdl '/油箱与温度边界'],{'A','TL','port'});

% External heat-transfer boundary. Pipe (TL) exposes wall port H, so the
% four pipe walls are connected directly to an absolute Temperature Source.
% The actuator HA/HB ports represent the chamber-liquid temperatures with
% negligible internal thermal resistance; finite Convective Heat Transfer
% elements are therefore inserted between those ports and the environment.
% The incoming liquid temperature remains the shared time-varying input.
connect_phys([mdl '/外部恒温热边界'],{'A','port','thermal'}, ...
    [mdl '/供油管路'],{'H','wall','thermal'});
connect_phys([mdl '/外部恒温热边界'],{'A','port','thermal'}, ...
    [mdl '/回油管路'],{'H','wall','thermal'});
connect_phys([mdl '/外部恒温热边界'],{'A','port','thermal'}, ...
    [mdl '/A腔管路'],{'H','wall','thermal'});
connect_phys([mdl '/外部恒温热边界'],{'A','port','thermal'}, ...
    [mdl '/B腔管路'],{'H','wall','thermal'});
connect_phys([mdl '/双作用液压缸'],{'HA','chamber a heat','thermal a'}, ...
    [mdl '/A腔对环境换热'],{'A','body a'});
connect_phys([mdl '/A腔对环境换热'],{'B','body b'}, ...
    [mdl '/外部恒温热边界'],{'A','port','thermal'});
connect_phys([mdl '/双作用液压缸'],{'HB','chamber b heat','thermal b'}, ...
    [mdl '/B腔对环境换热'],{'A','body a'});
connect_phys([mdl '/B腔对环境换热'],{'B','body b'}, ...
    [mdl '/外部恒温热边界'],{'A','port','thermal'});

% Mechanical network.
connect_phys([mdl '/双作用液压缸'],{'R','rod'}, ...
    [mdl '/等效负载质量'],{'M','R','port'});
connect_phys([mdl '/双作用液压缸'],{'R','rod'}, ...
    [mdl '/外负载力源'],{'R','rod'});
connect_phys([mdl '/双作用液压缸'],{'R','rod'}, ...
    [mdl '/位移速度传感器'],{'R','rod'});
connect_phys([mdl '/双作用液压缸'],{'C','case'}, ...
    [mdl '/机械参考'],{'V','R','ref','port'});
connect_phys([mdl '/外负载力源'],{'C','case'}, ...
    [mdl '/机械参考'],{'V','R','ref','port'});
connect_phys([mdl '/位移速度传感器'],{'C','case'}, ...
    [mdl '/机械参考'],{'V','R','ref','port'});

% Position, velocity, chamber pressure, and temperature measurements.
connect_phys([mdl '/双作用液压缸'],{'p_out','p','P','position'}, ...
    [mdl '/液压缸原始位移转换'],{'input','PS','in','P'});
connect_phys([mdl '/位移速度传感器'],{'V','v','velocity'}, ...
    [mdl '/速度转换'],{'input','PS','in','V'});
connect_phys([mdl '/双作用液压缸'],{'A','chamberA'}, ...
    [mdl '/A腔压力温度传感器'],{'A','in'});
connect_phys([mdl '/双作用液压缸'],{'B','chamberB'}, ...
    [mdl '/B腔压力温度传感器'],{'A','in'});
connect_phys([mdl '/A腔压力温度传感器'],{'Pa','absolute pressure'}, ...
    [mdl '/A腔压力转换'],{'input','PS','in','P'});
connect_phys([mdl '/A腔压力温度传感器'],{'T','temperature'}, ...
    [mdl '/A腔温度转换'],{'input','PS','in','T'});
connect_phys([mdl '/B腔压力温度传感器'],{'Pa','absolute pressure'}, ...
    [mdl '/B腔压力转换'],{'input','PS','in','P'});
connect_phys([mdl '/B腔压力温度传感器'],{'T','temperature'}, ...
    [mdl '/B腔温度转换'],{'input','PS','in','T'});

% Explain the fidelity boundary directly on the canvas.
annotationText = [ ...
    '高保真对象范围：四通三位阀口平方根流量、管路惯性/压缩性/摩擦损失与热能输运、' newline ...
    '变容双作用缸、压力温度相关油液、Stribeck/库仑/黏性摩擦、硬限位、' newline ...
    '溢流与补油支路。Thermal Liquid 为单相域；R2026a+ 可启用夹带空气，' newline ...
    '所有支持版本均使用补油与低压判据；不等同于完整汽液两相气泡动力学。'];
annotation = Simulink.Annotation(mdl,annotationText);
annotation.Position = [860 40 1510 150];

% Update, compile, and save only after all critical settings are resolved.
try
    set_param(mdl,'SimulationCommand','update');
catch ME
    diagnosticFile = fullfile(outputDir, ...
        'simscape_tl_build_failure_diagnostic.txt');
    write_failure_diagnostic(diagnosticFile,mdl,ME);
    save_system(mdl,fullfile(outputDir,[mdl '_UNCOMPILED.slx']));
    error('ehss:TLModelCompileFailed', ...
        ['Thermal Liquid model update failed. An uncompiled diagnostic ' ...
         'model and report were saved in %s. Original error: %s'], ...
        outputDir,ME.message);
end

modelFile = fullfile(outputDir,[mdl '.slx']);
save_system(mdl,modelFile);
close_system(mdl,0);
copy_runtime_files(sourceDir,outputDir);
fprintf('已生成 Simscape Fluids Thermal Liquid 高保真模型：\n  %s\n',modelFile);
end

%% Block configuration helpers
function configure_tl_settings(block)
ehss_apply_r2025b_exact_config('tl_settings',block);
end

function configure_reservoir(block)
ehss_apply_r2025b_exact_config('reservoir',block);
[hasTemperatureInput,portNames] = reservoir_temperature_port_status(block);
if ~hasTemperatureInput
    identity = block_source_identity(block);
    error('ehss:ReservoirTemperaturePortUnavailable', [ ...
        'The selected R2025b reservoir does not expose T_in. Block: %s. ' ...
        'Source identity: %s. Available physical ports: %s.'], ...
        block,char(identity),char(strjoin(portNames,', ')));
end
end

function [hasTemperatureInput,names] = reservoir_temperature_port_status(block)
ports = simscape.connectionPortProperties(block);
names = string({ports.Name});
names = names(:);
normalizedNames = lower(strtrim(names));
hasTemperatureInput = any(ismember(normalizedNames,["t_in","t"]));
end

function identity = block_source_identity(block)
parts = strings(0,1);
for propertyName = ["ReferenceBlock","SourceBlock","MaskType"]
    try
        value = string(get_param(block,char(propertyName)));
        if strlength(strtrim(value)) > 0
            parts(end+1,1) = propertyName + "=" + value; %#ok<AGROW>
        end
    catch
    end
end
if isempty(parts)
    identity = "unavailable";
else
    identity = strjoin(parts,"; ");
end
end

function configure_pressure_source(block)
ehss_apply_r2025b_exact_config('pressure_source',block);
end

function configure_pipe(block,lengthExpression,initialPressureExpression)
ehss_apply_r2025b_exact_config('pipe',block, ...
    lengthExpression,initialPressureExpression);
end

function configure_temperature_source(block)
ehss_apply_r2025b_exact_config('temperature_source',block);
end

function configure_actuator_heat_transfer(block)
ehss_apply_r2025b_exact_config('heat_transfer',block);
end

function configure_valve(block)
ehss_apply_r2025b_exact_config('directional_valve',block);
end

function configure_actuator(block)
ehss_apply_r2025b_exact_config('actuator',block);
end

function configure_pressure_temperature_sensor(block)
ehss_apply_r2025b_exact_config('pressure_temperature_sensor',block);
end

function configure_check_valve(block)
ehss_apply_r2025b_exact_config('check_valve',block);
end

function configure_relief_valve(block)
ehss_apply_r2025b_exact_config('relief_valve',block);
end

function configure_mass(block)
ehss_apply_r2025b_exact_config('mass',block);
end

function configure_converter(block,unit)
ehss_apply_r2025b_exact_config('converter',block,unit);
end

function configure_motion_sensor(block)
ehss_apply_r2025b_exact_config('motion_sensor',block);
end

function report = audit_component_configuration_contracts(mdl,reportFile)
report = ehss_verify_r2025b_model_contracts( ...
    mdl,reportFile,'preconfigure');
end

function report = audit_configured_connection_ports(mdl,reportFile)
% Validate every named physical endpoint after conditional mask parameters
% have been applied, but before any physical connection is created. This
% aggregates release-specific conditional-port mismatches in one report.
checks = {
    [mdl '/阀芯位移转换'], {'output','PS','out','S'}
    [mdl '/四通三位伺服阀'], {'S','x','spool'}
    [mdl '/供压压差转换'], {'output','PS','out','P'}
    [mdl '/可变供压源'], {'P','p','S'}
    [mdl '/负载力转换'], {'output','PS','out','F'}
    [mdl '/外负载力源'], {'S','F','f'}
    [mdl '/油温转换'], {'output','PS','out','T'}
    [mdl '/油箱与温度边界'], {'T_in','T','temperature'}
    [mdl '/油箱与温度边界'], {'A','TL','port'}
    [mdl '/可变供压源'], {'A','inlet'}
    [mdl '/可变供压源'], {'B','outlet'}
    [mdl '/供油管路'], {'A','in'}
    [mdl '/供油管路'], {'B','out'}
    [mdl '/供油管路'], {'H','wall','thermal'}
    [mdl '/回油管路'], {'A','in'}
    [mdl '/回油管路'], {'B','out'}
    [mdl '/回油管路'], {'H','wall','thermal'}
    [mdl '/A腔管路'], {'A','in'}
    [mdl '/A腔管路'], {'B','out'}
    [mdl '/A腔管路'], {'H','wall','thermal'}
    [mdl '/B腔管路'], {'A','in'}
    [mdl '/B腔管路'], {'B','out'}
    [mdl '/B腔管路'], {'H','wall','thermal'}
    [mdl '/四通三位伺服阀'], {'P','supply'}
    [mdl '/四通三位伺服阀'], {'T','tank','return'}
    [mdl '/四通三位伺服阀'], {'A','workA'}
    [mdl '/四通三位伺服阀'], {'B','workB'}
    [mdl '/双作用液压缸'], {'A','chamberA'}
    [mdl '/双作用液压缸'], {'B','chamberB'}
    [mdl '/双作用液压缸'], {'R','rod'}
    [mdl '/双作用液压缸'], {'C','case'}
    [mdl '/双作用液压缸'], {'HA','chamber a heat','thermal a'}
    [mdl '/双作用液压缸'], {'HB','chamber b heat','thermal b'}
    [mdl '/双作用液压缸'], {'p_out','p','P','position'}
    [mdl '/供油溢流阀'], {'A','P','in'}
    [mdl '/供油溢流阀'], {'B','T','out'}
    [mdl '/A腔补油单向阀'], {'A','in'}
    [mdl '/A腔补油单向阀'], {'B','out'}
    [mdl '/B腔补油单向阀'], {'A','in'}
    [mdl '/B腔补油单向阀'], {'B','out'}
    [mdl '/液压油属性'], {'A','TL','port'}
    [mdl '/物理网络求解器'], {'port','R','A'}
    [mdl '/外部恒温热边界'], {'A','port','thermal'}
    [mdl '/A腔对环境换热'], {'A','body a'}
    [mdl '/A腔对环境换热'], {'B','body b'}
    [mdl '/B腔对环境换热'], {'A','body a'}
    [mdl '/B腔对环境换热'], {'B','body b'}
    [mdl '/等效负载质量'], {'M','R','port'}
    [mdl '/外负载力源'], {'R','rod'}
    [mdl '/外负载力源'], {'C','case'}
    [mdl '/位移速度传感器'], {'R','rod'}
    [mdl '/位移速度传感器'], {'C','case'}
    [mdl '/位移速度传感器'], {'V','v','velocity'}
    [mdl '/机械参考'], {'V','R','ref','port'}
    [mdl '/A腔压力温度传感器'], {'A','in'}
    [mdl '/A腔压力温度传感器'], {'Pa','absolute pressure'}
    [mdl '/A腔压力温度传感器'], {'T','temperature'}
    [mdl '/B腔压力温度传感器'], {'A','in'}
    [mdl '/B腔压力温度传感器'], {'Pa','absolute pressure'}
    [mdl '/B腔压力温度传感器'], {'T','temperature'}
    [mdl '/液压缸原始位移转换'], {'input','PS','in','P'}
    [mdl '/速度转换'], {'input','PS','in','V'}
    [mdl '/A腔压力转换'], {'input','PS','in','P'}
    [mdl '/A腔温度转换'], {'input','PS','in','T'}
    [mdl '/B腔压力转换'], {'input','PS','in','P'}
    [mdl '/B腔温度转换'], {'input','PS','in','T'}};
failures = strings(0,1);
records = strings(0,1);
blocks = strings(0,1);
for k = 1:size(checks,1)
    block = checks{k,1};
    candidates = checks{k,2};
    blocks(end+1,1) = string(block); %#ok<AGROW>
    try
        resolved = string(resolve_port(block,candidates));
        ok = strlength(resolved) > 0;
        detail = "candidates=" + strjoin(string(candidates),', ') + ...
            "; resolved=" + resolved;
    catch ME
        ok = false;
        detail = "candidates=" + strjoin(string(candidates),', ') + ...
            "; " + string(ME.message);
    end
    state = "PASS";
    if ~ok
        state = "FAIL";
        failures(end+1,1) = string(block) + " | port | " + detail; %#ok<AGROW>
    end
    records(end+1,1) = state + " | " + string(block) + ...
        " | configured-port | " + detail; %#ok<AGROW>
end
fid = fopen(reportFile,'a');
if fid >= 0
    cleanup = onCleanup(@() fclose(fid)); %#ok<NASGU>
    fprintf(fid,'\nConfigured conditional-port audit\n');
    for k = 1:numel(records)
        fprintf(fid,'%s\n',char(records(k)));
    end
end
report.check_count = numel(records);
report.block_count = numel(unique(blocks));
report.failures = failures;
report.report_file = string(reportFile);
if ~isempty(failures)
    error('ehss:ConfiguredPortPreflightFailed', ...
        ['Configured physical-port preflight found %d issue(s). ' ...
         'Full report: %s\n%s'], ...
        numel(failures),reportFile,char(strjoin(failures,newline)));
end
end

%% Exact library and connection utilities
function source = add_named(nameCandidates,destination,position,preferredPatterns)
source = find_library_block(nameCandidates,preferredPatterns);
add_block(source,destination,'Position',position);
end

function source = find_library_block(nameCandidates,preferredPatterns)
% Candidate order is an explicit compatibility policy, not a synonym set.
% Resolve one name at a time so an available lower-priority block in an
% earlier library cannot mask a higher-priority block in another library.
candidates = string(nameCandidates(:));
allErrors = strings(0,1);
source = "";
for candidateIndex = 1:numel(candidates)
    [candidateSource,details] = ehss_find_simscape_library_block( ...
        candidates(candidateIndex),string(preferredPatterns));
    allErrors = [allErrors; details.errors(:)]; %#ok<AGROW>
    if strlength(candidateSource) > 0
        source = candidateSource;
        break
    end
end
if strlength(source) == 0
    message = "";
    allErrors = unique(allErrors(strlength(allErrors) > 0),'stable');
    if ~isempty(allErrors)
        message = " Search diagnostics: " + strjoin(allErrors," | ");
    end
    error('ehss:LibraryBlockNotFound', ...
        'Could not find library block: %s.%s', ...
        strjoin(candidates,', '),char(message));
end
source = char(source);
end

function connect_phys(block1,candidates1,block2,candidates2)
port1 = resolve_port(block1,candidates1);
port2 = resolve_port(block2,candidates2);
simscape.addConnection(block1,port1,block2,port2,'autorouting','on');
end

function portName = resolve_port(block,candidates)
ports = simscape.connectionPortProperties(block);
names = string({ports.Name});
labels = string({ports.Label});
for c = 1:numel(candidates)
    candidate = string(candidates{c});
    hit = find(strcmpi(names,candidate),1);
    if isempty(hit)
        hit = find(strcmpi(labels,candidate),1);
    end
    if ~isempty(hit)
        portName = char(names(hit));
        return
    end
end
for c = 1:numel(candidates)
    candidate = lower(string(candidates{c}));
    hit = find(contains(lower(names),candidate),1);
    if isempty(hit)
        hit = find(contains(lower(labels),candidate),1);
    end
    if ~isempty(hit)
        portName = char(names(hit));
        return
    end
end
if numel(names) == 1
    portName = char(names(1));
    return
end
error('ehss:PhysicalPortNotFound', ...
    'Could not resolve port on %s. Candidates: %s. Available: %s', ...
    block,strjoin(string(candidates),', '),strjoin(names,', '));
end

function add_step(mdl,name,pos,time,before,after)
add_block('simulink/Sources/Step',[mdl '/' name],'Position',pos, ...
    'Time',num2str(time,16),'Before',num2str(before,16), ...
    'After',num2str(after,16));
end

function add_sum(mdl,name,pos,inputs)
add_block('simulink/Math Operations/Sum',[mdl '/' name], ...
    'Position',pos,'Inputs',inputs,'IconShape','round');
end

function add_gain(mdl,name,pos,gain)
add_block('simulink/Math Operations/Gain',[mdl '/' name], ...
    'Position',pos,'Gain',gain);
end

function add_tf(mdl,name,pos,numerator,denominator)
add_block('simulink/Continuous/Transfer Fcn',[mdl '/' name], ...
    'Position',pos,'Numerator',numerator,'Denominator',denominator);
end

function wire(mdl,source,destination)
add_line(mdl,source,destination,'autorouting','on');
end

function write_failure_diagnostic(file,mdl,ME)
fid = fopen(file,'w');
if fid < 0, return; end
cleanup = onCleanup(@() fclose(fid)); %#ok<NASGU>
fprintf(fid,'Thermal Liquid model build failure\n');
fprintf(fid,'MATLAB release: %s\n',version('-release'));
fprintf(fid,'Model: %s\n',mdl);
fprintf(fid,'Identifier: %s\n',ME.identifier);
fprintf(fid,'Message: %s\n\n',ME.message);
for k = 1:numel(ME.stack)
    fprintf(fid,'%s line %d\n',ME.stack(k).name,ME.stack(k).line);
end
fprintf(fid,'\nRun inspect_simscape_tl_block_parameters to compare mask prompts and ports.\n');
end

function copy_runtime_files(sourceDir,outputDir)
files = {
    'ehss_simscape_tl_parameters.m'
    'ehss_validate_tl_property_tables.m'
    'self_test_ehss_tl_property_tables.m'
    'check_simscape_fluids_environment.m'
    'ehss_find_simscape_library_block.m'
    'ehss_r2025b_component_contract.m'
    'ehss_apply_r2025b_exact_config.m'
    'ehss_verify_r2025b_model_contracts.m'
    'run_ehss_r2025b_component_smoke_tests.m'
    'run_ehss_r2025b_component_smoke_tests_d5.m'
    'inspect_simscape_tl_block_parameters.m'};
for k = 1:numel(files)
    copyfile(fullfile(sourceDir,files{k}),outputDir,'f');
end
end
