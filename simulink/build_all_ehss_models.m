function modelFiles = build_all_ehss_models(outputDir)
%BUILD_ALL_EHSS_MODELS Programmatically create six Simulink models with Chinese block names.
%
% modelFiles = build_all_ehss_models(outputDir)
%
% Generated models (all block names are Chinese):
%   1) ehss_valve_cylinder_asymmetric  - detailed two-chamber cylinder
%   2) ehss_valve_cylinder_symmetric   - standard load-pressure model
%   3) ehss_valve_hydraulic_motor      - valve-controlled hydraulic motor
%   4) ehss_pump_cylinder              - variable-pump controlled cylinder
%   5) ehss_pump_hydraulic_motor       - variable-pump controlled motor
%   6) ehss_valve_cylinder_reduced     - corrected slide-11 reduction
%
% The generated .slx files store the parameter struct P in each model's
% Model Workspace, so they do not depend on base-workspace variables.

if nargin < 1 || isempty(outputDir)
    outputDir = fullfile(pwd, 'generated_models');
end
if ~exist(outputDir, 'dir')
    mkdir(outputDir);
end

P = ehss_default_parameters();
load_system('simulink');

builders = {@build_asymmetric_cylinder, @build_symmetric_cylinder, ...
    @build_valve_motor, @build_pump_cylinder, @build_pump_motor, ...
    @build_reduced_cylinder};

modelFiles = cell(numel(builders), 1);
for k = 1:numel(builders)
    modelFiles{k} = builders{k}(P, outputDir);
end

fprintf('\nGenerated %d Simulink models in:\n  %s\n', numel(modelFiles), outputDir);
for k = 1:numel(modelFiles)
    fprintf('  %s\n', modelFiles{k});
end
end

function file = build_asymmetric_cylinder(P, outputDir)
mdl = 'ehss_valve_cylinder_asymmetric';
prepare_model(mdl, P, 1.5);

add_step(mdl, '指令输入', [30 95 65 125], 'P.test.step_time', '0', 'P.test.Ui_position');
add_sum(mdl, '位置误差', [100 94 130 126], '+-');
add_gain(mdl, '伺服阀功率放大器', [165 92 225 128], 'P.control.kA');
add_tf(mdl, '电液伺服阀动态', [260 88 365 132], 'P.valve.num', 'P.valve.den');
add_gain(mdl, '一腔阀流量增益', [405 35 475 70], 'P.asym.Kqx1');
add_gain(mdl, '二腔阀流量增益', [405 155 475 190], 'P.asym.Kqx2');
add_sum(mdl, '一腔连续性方程', [520 36 550 69], '+-');
add_sum(mdl, '二腔连续性方程', [520 156 550 189], '-+');
add_tf(mdl, '一腔压力到推力', [590 25 720 80], 'P.asym.A1', ...
    '[P.asym.V1/P.fluid.beta_e, P.asym.Kqp1]');
add_tf(mdl, '二腔压力到推力', [590 145 720 200], 'P.asym.A2', ...
    '[P.asym.V2/P.fluid.beta_e, P.asym.Kqp2]');
add_constant(mdl, '外负载力', [755 210 805 240], 'P.test.load_force');
add_sum(mdl, '力平衡', [775 92 810 138], '+--');
add_tf(mdl, '质量与阻尼', [850 92 950 138], '1', '[P.asym.m, P.asym.B]');
add_integrator(mdl, '位置积分器', [990 96 1025 134]);
add_gain(mdl, '速度到一腔流量', [735 5 800 35], 'P.asym.A1');
add_gain(mdl, '速度到二腔流量', [735 165 800 195], 'P.asym.A2');
add_gain(mdl, '位置反馈传感器', [430 280 520 315], 'P.control.kd_x');
add_mux_scope_and_output(mdl, '位置', [1065 75 1110 150], ...
    [1135 75 1185 115], [1065 170 1165 205], 'x_t');

wire(mdl, '指令输入/1', '位置误差/1');
wire(mdl, '位置误差/1', '伺服阀功率放大器/1');
wire(mdl, '伺服阀功率放大器/1', '电液伺服阀动态/1');
wire(mdl, '电液伺服阀动态/1', '一腔阀流量增益/1');
wire(mdl, '电液伺服阀动态/1', '二腔阀流量增益/1');
wire(mdl, '一腔阀流量增益/1', '一腔连续性方程/1');
wire(mdl, '二腔阀流量增益/1', '二腔连续性方程/1');
wire(mdl, '一腔连续性方程/1', '一腔压力到推力/1');
wire(mdl, '二腔连续性方程/1', '二腔压力到推力/1');
wire(mdl, '一腔压力到推力/1', '力平衡/1');
wire(mdl, '二腔压力到推力/1', '力平衡/2');
wire(mdl, '外负载力/1', '力平衡/3');
wire(mdl, '力平衡/1', '质量与阻尼/1');
wire(mdl, '质量与阻尼/1', '位置积分器/1');
wire(mdl, '质量与阻尼/1', '速度到一腔流量/1');
wire(mdl, '质量与阻尼/1', '速度到二腔流量/1');
wire(mdl, '速度到一腔流量/1', '一腔连续性方程/2');
wire(mdl, '速度到二腔流量/1', '二腔连续性方程/2');
wire(mdl, '位置积分器/1', '位置反馈传感器/1');
wire(mdl, '位置反馈传感器/1', '位置误差/2');
wire(mdl, '指令输入/1', '位置信号合并/1');
wire(mdl, '位置反馈传感器/1', '位置信号合并/2');
wire(mdl, '位置信号合并/1', '位置示波器/1');
wire(mdl, '位置积分器/1', '位置输出到工作区/1');

file = finish_model(mdl, outputDir);
end

function file = build_symmetric_cylinder(P, outputDir)
mdl = 'ehss_valve_cylinder_symmetric';
prepare_model(mdl, P, 1.5);

add_step(mdl, '指令输入', [25 95 60 125], 'P.test.step_time', '0', 'P.test.Ui_position');
add_sum(mdl, '位置误差', [95 94 125 126], '+-');
add_gain(mdl, '伺服阀功率放大器', [160 92 220 128], 'P.control.kA');
add_tf(mdl, '电液伺服阀动态', [255 88 360 132], 'P.valve.num', 'P.valve.den');
add_gain(mdl, '伺服阀流量增益', [395 92 470 128], 'P.valve.Kqx');
add_sum(mdl, '流量连续性方程', [510 93 540 127], '+-');
add_tf(mdl, '负载压力到液压力', [580 82 720 138], 'P.cyl.A', ...
    '[P.cyl.Ch, P.cyl.Kce]');
add_constant(mdl, '外负载力', [635 185 690 215], 'P.test.load_force');
add_sum(mdl, '力平衡', [760 94 790 126], '+-');
add_tf(mdl, '质量与阻尼', [830 90 930 130], '1', '[P.cyl.m, P.cyl.B]');
add_integrator(mdl, '位置积分器', [970 93 1005 127]);
add_gain(mdl, '速度流量反馈', [700 20 775 55], 'P.cyl.A');
add_gain(mdl, '位置反馈传感器', [430 245 520 280], 'P.control.kd_x');
add_mux_scope_and_output(mdl, '位置', [1045 75 1090 150], ...
    [1115 75 1165 115], [1045 165 1145 200], 'x_t');

wire(mdl, '指令输入/1', '位置误差/1');
wire(mdl, '位置误差/1', '伺服阀功率放大器/1');
wire(mdl, '伺服阀功率放大器/1', '电液伺服阀动态/1');
wire(mdl, '电液伺服阀动态/1', '伺服阀流量增益/1');
wire(mdl, '伺服阀流量增益/1', '流量连续性方程/1');
wire(mdl, '流量连续性方程/1', '负载压力到液压力/1');
wire(mdl, '负载压力到液压力/1', '力平衡/1');
wire(mdl, '外负载力/1', '力平衡/2');
wire(mdl, '力平衡/1', '质量与阻尼/1');
wire(mdl, '质量与阻尼/1', '位置积分器/1');
wire(mdl, '质量与阻尼/1', '速度流量反馈/1');
wire(mdl, '速度流量反馈/1', '流量连续性方程/2');
wire(mdl, '位置积分器/1', '位置反馈传感器/1');
wire(mdl, '位置反馈传感器/1', '位置误差/2');
wire(mdl, '指令输入/1', '位置信号合并/1');
wire(mdl, '位置反馈传感器/1', '位置信号合并/2');
wire(mdl, '位置信号合并/1', '位置示波器/1');
wire(mdl, '位置积分器/1', '位置输出到工作区/1');

file = finish_model(mdl, outputDir);
end

function file = build_valve_motor(P, outputDir)
mdl = 'ehss_valve_hydraulic_motor';
prepare_model(mdl, P, 2.0);

add_step(mdl, '指令输入', [25 95 60 125], 'P.test.step_time', '0', 'P.test.Ui_angle');
add_sum(mdl, '转角误差', [95 94 125 126], '+-');
add_gain(mdl, '伺服阀功率放大器', [160 92 220 128], 'P.control.kA');
add_tf(mdl, '电液伺服阀动态', [255 88 360 132], 'P.valve.num', 'P.valve.den');
add_gain(mdl, '伺服阀流量增益', [395 92 470 128], 'P.valve.Kqx');
add_sum(mdl, '流量连续性方程', [510 93 540 127], '+-');
add_tf(mdl, '负载压力到液压转矩', [580 82 720 138], 'P.motor.Dm', ...
    '[P.motor.Ch, P.motor.Kce]');
add_constant(mdl, '外负载转矩', [635 185 690 215], 'P.test.load_torque');
add_sum(mdl, '转矩平衡', [760 94 790 126], '+-');
add_tf(mdl, '转动惯量与阻尼', [830 90 930 130], '1', '[P.motor.J, P.motor.B]');
add_integrator(mdl, '转角积分器', [970 93 1005 127]);
add_gain(mdl, '转速流量反馈', [700 20 775 55], 'P.motor.Dm');
add_gain(mdl, '转角反馈传感器', [430 245 520 280], 'P.control.kd_theta');
add_mux_scope_and_output(mdl, '转角', [1045 75 1090 150], ...
    [1115 75 1165 115], [1045 165 1145 200], 'theta_m');

wire(mdl, '指令输入/1', '转角误差/1');
wire(mdl, '转角误差/1', '伺服阀功率放大器/1');
wire(mdl, '伺服阀功率放大器/1', '电液伺服阀动态/1');
wire(mdl, '电液伺服阀动态/1', '伺服阀流量增益/1');
wire(mdl, '伺服阀流量增益/1', '流量连续性方程/1');
wire(mdl, '流量连续性方程/1', '负载压力到液压转矩/1');
wire(mdl, '负载压力到液压转矩/1', '转矩平衡/1');
wire(mdl, '外负载转矩/1', '转矩平衡/2');
wire(mdl, '转矩平衡/1', '转动惯量与阻尼/1');
wire(mdl, '转动惯量与阻尼/1', '转角积分器/1');
wire(mdl, '转动惯量与阻尼/1', '转速流量反馈/1');
wire(mdl, '转速流量反馈/1', '流量连续性方程/2');
wire(mdl, '转角积分器/1', '转角反馈传感器/1');
wire(mdl, '转角反馈传感器/1', '转角误差/2');
wire(mdl, '指令输入/1', '转角信号合并/1');
wire(mdl, '转角反馈传感器/1', '转角信号合并/2');
wire(mdl, '转角信号合并/1', '转角示波器/1');
wire(mdl, '转角积分器/1', '转角输出到工作区/1');

file = finish_model(mdl, outputDir);
end

function file = build_pump_cylinder(P, outputDir)
mdl = 'ehss_pump_cylinder';
prepare_model(mdl, P, 2.0);

add_step(mdl, '指令输入', [25 95 60 125], 'P.test.step_time', '0', 'P.test.Ui_position');
add_sum(mdl, '位置误差', [95 94 125 126], '+-');
add_gain(mdl, '泵控功率放大器', [160 92 230 128], 'P.control.kpA');
add_tf(mdl, '变量泵伺服动态', [265 88 370 132], 'P.pump.num', 'P.pump.den');
add_gain(mdl, '泵流量增益', [405 92 495 128], 'P.pump.Kflow');
add_sum(mdl, '流量连续性方程', [535 93 565 127], '+-');
add_tf(mdl, '负载压力到液压力', [605 82 745 138], 'P.cyl.A', ...
    '[P.cyl.Ch, P.pump_cyl.Kce]');
add_constant(mdl, '外负载力', [660 185 715 215], 'P.test.load_force');
add_sum(mdl, '力平衡', [785 94 815 126], '+-');
add_tf(mdl, '质量与阻尼', [855 90 955 130], '1', '[P.cyl.m, P.cyl.B]');
add_integrator(mdl, '位置积分器', [995 93 1030 127]);
add_gain(mdl, '速度流量反馈', [725 20 800 55], 'P.cyl.A');
add_gain(mdl, '位置反馈传感器', [455 245 545 280], 'P.control.kd_x');
add_mux_scope_and_output(mdl, '位置', [1070 75 1115 150], ...
    [1140 75 1190 115], [1070 165 1170 200], 'x_t');

wire(mdl, '指令输入/1', '位置误差/1');
wire(mdl, '位置误差/1', '泵控功率放大器/1');
wire(mdl, '泵控功率放大器/1', '变量泵伺服动态/1');
wire(mdl, '变量泵伺服动态/1', '泵流量增益/1');
wire(mdl, '泵流量增益/1', '流量连续性方程/1');
wire(mdl, '流量连续性方程/1', '负载压力到液压力/1');
wire(mdl, '负载压力到液压力/1', '力平衡/1');
wire(mdl, '外负载力/1', '力平衡/2');
wire(mdl, '力平衡/1', '质量与阻尼/1');
wire(mdl, '质量与阻尼/1', '位置积分器/1');
wire(mdl, '质量与阻尼/1', '速度流量反馈/1');
wire(mdl, '速度流量反馈/1', '流量连续性方程/2');
wire(mdl, '位置积分器/1', '位置反馈传感器/1');
wire(mdl, '位置反馈传感器/1', '位置误差/2');
wire(mdl, '指令输入/1', '位置信号合并/1');
wire(mdl, '位置反馈传感器/1', '位置信号合并/2');
wire(mdl, '位置信号合并/1', '位置示波器/1');
wire(mdl, '位置积分器/1', '位置输出到工作区/1');

file = finish_model(mdl, outputDir);
end

function file = build_pump_motor(P, outputDir)
mdl = 'ehss_pump_hydraulic_motor';
prepare_model(mdl, P, 2.5);

add_step(mdl, '指令输入', [25 95 60 125], 'P.test.step_time', '0', 'P.test.Ui_angle');
add_sum(mdl, '转角误差', [95 94 125 126], '+-');
add_gain(mdl, '泵控功率放大器', [160 92 230 128], 'P.control.kpA');
add_tf(mdl, '变量泵伺服动态', [265 88 370 132], 'P.pump.num', 'P.pump.den');
add_gain(mdl, '泵流量增益', [405 92 495 128], 'P.pump.Kflow');
add_sum(mdl, '流量连续性方程', [535 93 565 127], '+-');
add_tf(mdl, '负载压力到液压转矩', [605 82 745 138], 'P.motor.Dm', ...
    '[P.motor.Ch, P.pump_motor.Kce]');
add_constant(mdl, '外负载转矩', [660 185 715 215], 'P.test.load_torque');
add_sum(mdl, '转矩平衡', [785 94 815 126], '+-');
add_tf(mdl, '转动惯量与阻尼', [855 90 955 130], '1', '[P.motor.J, P.motor.B]');
add_integrator(mdl, '转角积分器', [995 93 1030 127]);
add_gain(mdl, '转速流量反馈', [725 20 800 55], 'P.motor.Dm');
add_gain(mdl, '转角反馈传感器', [455 245 545 280], 'P.control.kd_theta');
add_mux_scope_and_output(mdl, '转角', [1070 75 1115 150], ...
    [1140 75 1190 115], [1070 165 1170 200], 'theta_m');

wire(mdl, '指令输入/1', '转角误差/1');
wire(mdl, '转角误差/1', '泵控功率放大器/1');
wire(mdl, '泵控功率放大器/1', '变量泵伺服动态/1');
wire(mdl, '变量泵伺服动态/1', '泵流量增益/1');
wire(mdl, '泵流量增益/1', '流量连续性方程/1');
wire(mdl, '流量连续性方程/1', '负载压力到液压转矩/1');
wire(mdl, '负载压力到液压转矩/1', '转矩平衡/1');
wire(mdl, '外负载转矩/1', '转矩平衡/2');
wire(mdl, '转矩平衡/1', '转动惯量与阻尼/1');
wire(mdl, '转动惯量与阻尼/1', '转角积分器/1');
wire(mdl, '转动惯量与阻尼/1', '转速流量反馈/1');
wire(mdl, '转速流量反馈/1', '流量连续性方程/2');
wire(mdl, '转角积分器/1', '转角反馈传感器/1');
wire(mdl, '转角反馈传感器/1', '转角误差/2');
wire(mdl, '指令输入/1', '转角信号合并/1');
wire(mdl, '转角反馈传感器/1', '转角信号合并/2');
wire(mdl, '转角信号合并/1', '转角示波器/1');
wire(mdl, '转角积分器/1', '转角输出到工作区/1');

file = finish_model(mdl, outputDir);
end

function file = build_reduced_cylinder(P, outputDir)
mdl = 'ehss_valve_cylinder_reduced';
prepare_model(mdl, P, 1.5);

add_step(mdl, '指令输入', [25 105 60 135], 'P.test.step_time', '0', 'P.test.Ui_position');
add_sum(mdl, '位置误差', [95 104 125 136], '+-');
add_gain(mdl, '伺服阀功率放大器', [160 102 220 138], 'P.control.kA');
add_tf(mdl, '电液伺服阀动态', [255 98 360 142], 'P.valve.num', 'P.valve.den');
add_gain(mdl, '等效流量输入', [395 102 485 138], 'P.valve.Kqx/P.cyl.A');
add_sum(mdl, '等效输入求和', [535 104 565 136], '+-');
add_tf(mdl, '液压二阶环节', [610 92 755 148], ...
    'P.reduced.num', 'P.reduced.den');
add_integrator(mdl, '位置积分器', [800 104 835 136]);
add_gain(mdl, '位置反馈传感器', [415 280 505 315], 'P.control.kd_x');

% Corrected load-force path omitted in the source diagram:
% F_L*(Kce + Ch*s)/A^2. It is implemented as proportional plus derivative.
add_constant(mdl, '外负载力', [300 205 355 235], 'P.test.load_force');
add_gain(mdl, '负载泄漏项', [405 185 500 220], 'P.cyl.Kce/P.cyl.A^2');
add_block('simulink/Continuous/Derivative', [mdl '/负载力微分'], ...
    'Position', [405 230 440 260]);
add_gain(mdl, '负载压缩性项', [465 230 560 265], 'P.cyl.Ch/P.cyl.A^2');
add_sum(mdl, '等效负载扰动', [585 205 615 245], '++');
add_mux_scope_and_output(mdl, '位置', [875 85 920 160], ...
    [945 85 995 125], [875 175 975 210], 'x_t');

wire(mdl, '指令输入/1', '位置误差/1');
wire(mdl, '位置误差/1', '伺服阀功率放大器/1');
wire(mdl, '伺服阀功率放大器/1', '电液伺服阀动态/1');
wire(mdl, '电液伺服阀动态/1', '等效流量输入/1');
wire(mdl, '等效流量输入/1', '等效输入求和/1');
wire(mdl, '等效输入求和/1', '液压二阶环节/1');
wire(mdl, '液压二阶环节/1', '位置积分器/1');
wire(mdl, '位置积分器/1', '位置反馈传感器/1');
wire(mdl, '位置反馈传感器/1', '位置误差/2');

wire(mdl, '外负载力/1', '负载泄漏项/1');
wire(mdl, '外负载力/1', '负载力微分/1');
wire(mdl, '负载力微分/1', '负载压缩性项/1');
wire(mdl, '负载泄漏项/1', '等效负载扰动/1');
wire(mdl, '负载压缩性项/1', '等效负载扰动/2');
wire(mdl, '等效负载扰动/1', '等效输入求和/2');

wire(mdl, '指令输入/1', '位置信号合并/1');
wire(mdl, '位置反馈传感器/1', '位置信号合并/2');
wire(mdl, '位置信号合并/1', '位置示波器/1');
wire(mdl, '位置积分器/1', '位置输出到工作区/1');

file = finish_model(mdl, outputDir);
end

function prepare_model(mdl, P, stopTime)
if bdIsLoaded(mdl)
    close_system(mdl, 0);
end
new_system(mdl);
set_param(mdl, 'SolverType', 'Variable-step', 'Solver', 'ode23t', ...
    'StopTime', num2str(stopTime), 'RelTol', '1e-5', 'MaxStep', '1e-3');
modelWorkspace = get_param(mdl, 'ModelWorkspace');
assignin(modelWorkspace, 'P', P);
end

function file = finish_model(mdl, outputDir)
set_param(mdl, 'SimulationCommand', 'update');
file = fullfile(outputDir, [mdl '.slx']);
save_system(mdl, file);
close_system(mdl, 0);
end

function add_step(mdl, name, pos, time, before, after)
add_block('simulink/Sources/Step', [mdl '/' name], 'Position', pos, ...
    'Time', time, 'Before', before, 'After', after);
end

function add_constant(mdl, name, pos, value)
add_block('simulink/Sources/Constant', [mdl '/' name], 'Position', pos, ...
    'Value', value);
end

function add_sum(mdl, name, pos, inputs)
add_block('simulink/Math Operations/Sum', [mdl '/' name], 'Position', pos, ...
    'Inputs', inputs, 'IconShape', 'round');
end

function add_gain(mdl, name, pos, gain)
add_block('simulink/Math Operations/Gain', [mdl '/' name], 'Position', pos, ...
    'Gain', gain);
end

function add_tf(mdl, name, pos, numerator, denominator)
add_block('simulink/Continuous/Transfer Fcn', [mdl '/' name], 'Position', pos, ...
    'Numerator', numerator, 'Denominator', denominator);
end

function add_integrator(mdl, name, pos)
add_block('simulink/Continuous/Integrator', [mdl '/' name], 'Position', pos, ...
    'InitialCondition', '0');
end

function add_mux_scope_and_output(mdl, prefix, muxPos, scopePos, outPos, variableName)
add_block('simulink/Signal Routing/Mux', [mdl '/' prefix '信号合并'], ...
    'Position', muxPos, 'Inputs', '2');
add_block('simulink/Sinks/Scope', [mdl '/' prefix '示波器'], 'Position', scopePos);
add_block('simulink/Sinks/To Workspace', [mdl '/' prefix '输出到工作区'], ...
    'Position', outPos, 'VariableName', variableName, 'SaveFormat', 'Timeseries');
end

function wire(mdl, source, destination)
add_line(mdl, source, destination, 'autorouting', 'on');
end
