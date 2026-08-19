function results = rename_existing_models_to_chinese(modelDir)
%RENAME_EXISTING_MODELS_TO_CHINESE Rename blocks in previously generated SLX files.
% The signal connections and block parameters are preserved by Simulink when
% block Name properties are changed.

if nargin < 1 || isempty(modelDir)
    modelDir = fullfile(pwd, 'generated_models');
end
files = dir(fullfile(modelDir, '*.slx'));
if isempty(files)
    warning('ehss:NoModels', '目录中没有找到 SLX 文件：%s', modelDir);
    results = table;
    return;
end

mapping = {
    'Command_Ui','指令输入';
    'Position_Error','位置误差';
    'Amplifier_kA','伺服阀功率放大器';
    'Servo_Valve_Gsv','电液伺服阀动态';
    'Flow_Gain_1','一腔阀流量增益';
    'Flow_Gain_2','二腔阀流量增益';
    'Chamber_1_Continuity','一腔连续性方程';
    'Chamber_2_Continuity','二腔连续性方程';
    'Chamber_1_to_Force','一腔压力到推力';
    'Chamber_2_to_Force','二腔压力到推力';
    'Load_Force_FL','外负载力';
    'Force_Balance','力平衡';
    'Mass_Damping','质量与阻尼';
    'Position_Integrator','位置积分器';
    'Velocity_to_Q1','速度到一腔流量';
    'Velocity_to_Q2','速度到二腔流量';
    'Position_Feedback_kd','位置反馈传感器';
    'Position_Mux','位置信号合并';
    'Position_Scope','位置示波器';
    'Position_To_Workspace','位置输出到工作区';
    'Valve_Flow_Gain','伺服阀流量增益';
    'Flow_Continuity','流量连续性方程';
    'Hydraulic_to_Force','负载压力到液压力';
    'Velocity_Flow_Feedback','速度流量反馈';
    'Angle_Error','转角误差';
    'Hydraulic_to_Torque','负载压力到液压转矩';
    'Load_Torque_TL','外负载转矩';
    'Torque_Balance','转矩平衡';
    'Inertia_Damping','转动惯量与阻尼';
    'Angle_Integrator','转角积分器';
    'Speed_Flow_Feedback','转速流量反馈';
    'Angle_Feedback_kd','转角反馈传感器';
    'Angle_Mux','转角信号合并';
    'Angle_Scope','转角示波器';
    'Angle_To_Workspace','转角输出到工作区';
    'Pump_Amplifier_kpA','泵控功率放大器';
    'Pump_Servo_Gsp','变量泵伺服动态';
    'Pump_Flow_Gain','泵流量增益';
    'Equivalent_Flow_Input','等效流量输入';
    'Equivalent_Input_Sum','等效输入求和';
    'Hydraulic_Second_Order','液压二阶环节';
    'Load_Leakage_Term','负载泄漏项';
    'Load_Derivative','负载力微分';
    'Load_Compressibility_Term','负载压缩性项';
    'Equivalent_Load_Disturbance','等效负载扰动'};

results = struct('Model',{},'RenamedBlocks',{},'Status',{},'Message',{});
for k = 1:numel(files)
    file = fullfile(files(k).folder, files(k).name);
    [~, mdl] = fileparts(file);
    renamed = 0;
    status = 'PASS';
    message = '';
    try
        load_system(file);
        for j = 1:size(mapping,1)
            oldName = mapping{j,1};
            newName = mapping{j,2};
            hit = find_system(mdl, 'SearchDepth', 1, 'Type', 'Block', ...
                'Name', oldName);
            if ~isempty(hit)
                set_param(hit{1}, 'Name', newName);
                renamed = renamed + 1;
            end
        end
        save_system(mdl, file);
    catch ME
        status = 'FAIL';
        message = getReport(ME, 'extended', 'hyperlinks', 'off');
    end
    if bdIsLoaded(mdl)
        close_system(mdl, 0);
    end
    results(end+1) = struct('Model',mdl,'RenamedBlocks',renamed, ... %#ok<AGROW>
        'Status',status,'Message',message);
end
results = struct2table(results);
disp(results);
end
