function report = run_ehss_r2025b_component_smoke_tests(outputDir,strictMode)
%RUN_EHSS_R2025B_COMPONENT_SMOKE_TESTS Non-degenerate R2025b harnesses.
% Revision: R2025b-contract-v17-smoke-d5
%
% D5 retains the corrected non-degenerate topology and stable model
% lifecycle from D4, and validates the V17 parameterization-specific Thermal
% Liquid table fields (rho_TLU_2 and u_TLU_2). It saves failed harnesses
% before compilation and records the complete MException/cause chain. By
% default it returns a report even when tests fail. Set strictMode=true to
% throw at the end.

sourceDir = fileparts(mfilename('fullpath'));
if nargin < 1 || isempty(outputDir)
    outputDir = fullfile(sourceDir,'generated_models_complete', ...
        'r2025b_component_smoke_v17');
end
if nargin < 2 || isempty(strictMode)
    strictMode = false;
end
if ~exist(outputDir,'dir'), mkdir(outputDir); end
addpath(sourceDir);

expectedRevision = 'R2025b-contract-v17';
check = check_simscape_fluids_environment(false);
if ~strcmp(string(check.detector_revision),expectedRevision) || ...
        ~strcmp(string(check.resolver_revision),expectedRevision)
    error('ehss:PackageRevisionMismatch', ...
        'D5 smoke tests require the complete %s patch.',expectedRevision);
end

names = ["tl_base_default","tl_base_exact","pipe","pressure_source", ...
    "directional_valve","check_valve","relief_valve", ...
    "pressure_temperature_sensor","actuator", ...
    "convective_heat_transfer"];
functions = {@test_tl_base_default,@test_tl_base_exact,@test_pipe, ...
    @test_pressure_source,@test_directional_valve,@test_check_valve, ...
    @test_relief_valve,@test_sensor,@test_actuator,@test_convection};

emptyResult = struct( ...
    'name','', ...
    'passed',false, ...
    'model_file','', ...
    'uncompiled_model_file','', ...
    'identifier','', ...
    'message','', ...
    'extended_report','', ...
    'cause_report','');
results = repmat(emptyResult,numel(names),1);

for k = 1:numel(names)
    results(k).name = char(names(k));
    try
        [modelFile,uncompiledFile] = functions{k}(sourceDir,outputDir,k);
        results(k).passed = true;
        results(k).model_file = modelFile;
        results(k).uncompiled_model_file = uncompiledFile;
    catch ME
        results(k).identifier = ME.identifier;
        results(k).message = ME.message;
        results(k).extended_report = getReport(ME,'extended','hyperlinks','off');
        results(k).cause_report = format_causes(ME);
        results(k).uncompiled_model_file = find_uncompiled_file( ...
            outputDir,char(names(k)));
    end
end

report.revision = 'R2025b-contract-v17-smoke-d5';
report.production_revision = expectedRevision;
report.results = results;
report.passed = all([results.passed]);
report.pass_count = nnz([results.passed]);
report.fail_count = nnz(~[results.passed]);
report.report_file = fullfile(outputDir, ...
    'ehss_r2025b_component_smoke_v17_report.txt');
report.mat_file = fullfile(outputDir, ...
    'ehss_r2025b_component_smoke_v17_report.mat');
write_report(report.report_file,report);
save(report.mat_file,'report');

fprintf('R2025b D5 部件编译测试：%d PASS / %d FAIL\n', ...
    report.pass_count,report.fail_count);
fprintf('完整报告：%s\n',report.report_file);
if ~report.passed
    failed = string({results(~[results.passed]).name});
    fprintf('失败项：%s\n',char(strjoin(failed,', ')));
    if strictMode
        error('ehss:R2025bComponentSmokeD5Failed', ...
            'D5 component smoke tests failed: %s', ...
            char(strjoin(failed,', ')));
    end
end
end

function [file,uncompiled] = test_tl_base_default(sourceDir,outputDir,index)
[mdl,~] = new_harness(sourceDir,index,'tl_base_default'); %#ok<ASGLU>
cleanup = onCleanup(@() close_if_loaded(mdl));
assert_model_loaded(mdl,'test setup');
add_named('Thermal Liquid Settings (TL)',[mdl '/TLSettings'], ...
    [120 250 250 310],{'fl_lib','Thermal Liquid'});
add_named('Solver Configuration',[mdl '/Solver'],[120 390 250 440], ...
    {'nesl_utility'});
add_named('Controlled Reservoir (TL)',[mdl '/Reservoir'], ...
    [430 260 580 330],{'fl_lib','Thermal Liquid'});
add_simulink_ps_constant(mdl,'ReservoirTemperature',313.15,'K', ...
    [250 290 330 340]);
connect_exact([mdl '/ReservoirTemperature_Converter'],'output', ...
    [mdl '/Reservoir'],'T_in');
connect_exact([mdl '/TLSettings'],'A',[mdl '/Reservoir'],'A');
connect_exact([mdl '/Solver'],'port',[mdl '/Reservoir'],'A');
[file,uncompiled] = compile_and_save(mdl,outputDir,'tl_base_default');
clear cleanup
end

function [file,uncompiled] = test_tl_base_exact(sourceDir,outputDir,index)
[mdl,P] = new_harness(sourceDir,index,'tl_base_exact'); %#ok<ASGLU>
cleanup = onCleanup(@() close_if_loaded(mdl));
assert_model_loaded(mdl,'test setup');
base = add_tl_scaffold(mdl,true);
add_reservoir(mdl,'Reservoir',[430 260 580 330], ...
    'P.supply.tank_pressure',313.15,true);
connect_exact(base.settings,'A',[mdl '/Reservoir'],'A');
connect_exact(base.solver,'port',[mdl '/Reservoir'],'A');
[file,uncompiled] = compile_and_save(mdl,outputDir,'tl_base_exact');
clear cleanup
end

function [file,uncompiled] = test_pipe(sourceDir,outputDir,index)
[mdl,P] = new_harness(sourceDir,index,'pipe'); %#ok<ASGLU>
cleanup = onCleanup(@() close_if_loaded(mdl));
assert_model_loaded(mdl,'test setup');
base = add_two_reservoir_base(mdl,1.0e5,2.0e5);
add_named('Pipe (TL)',[mdl '/DUT'],[440 250 560 320], ...
    {'fl_lib','Thermal Liquid'});
ehss_apply_r2025b_exact_config('pipe',[mdl '/DUT'], ...
    'P.tl.pipe.supply.length','1.5e5');
add_named('Temperature Source',[mdl '/WallTemperature'], ...
    [440 390 560 440],{'Thermal','Sources'});
ehss_apply_r2025b_exact_config('temperature_source',[mdl '/WallTemperature']);
connect_exact([mdl '/DUT'],'A',base.high,'A');
connect_exact([mdl '/DUT'],'B',base.low,'A');
connect_exact([mdl '/DUT'],'H',[mdl '/WallTemperature'],'A');
[file,uncompiled] = compile_and_save(mdl,outputDir,'pipe');
clear cleanup
end

function [file,uncompiled] = test_pressure_source(sourceDir,outputDir,index)
[mdl,P] = new_harness(sourceDir,index,'pressure_source'); %#ok<ASGLU>
cleanup = onCleanup(@() close_if_loaded(mdl));
assert_model_loaded(mdl,'test setup');
base = add_single_reservoir_base(mdl,1.0e5);
add_named('Pressure Source (TL)',[mdl '/DUT'],[410 230 540 300], ...
    {'fl_lib','Thermal Liquid'});
ehss_apply_r2025b_exact_config('pressure_source',[mdl '/DUT']);
add_named('Pipe (TL)',[mdl '/LoadPipe'],[620 230 740 300], ...
    {'fl_lib','Thermal Liquid'});
ehss_apply_r2025b_exact_config('pipe',[mdl '/LoadPipe'], ...
    'P.tl.pipe.supply.length','P.supply.tank_pressure');
add_named('Temperature Source',[mdl '/WallTemperature'], ...
    [620 390 740 440],{'Thermal','Sources'});
ehss_apply_r2025b_exact_config('temperature_source',[mdl '/WallTemperature']);
add_simulink_ps_constant(mdl,'PressureCommand',1.0e5,'Pa', ...
    [230 230 310 280]);
connect_exact([mdl '/PressureCommand_Converter'],'output',[mdl '/DUT'],'P');
connect_exact(base.low,'A',[mdl '/DUT'],'A');
connect_exact([mdl '/DUT'],'B',[mdl '/LoadPipe'],'A');
connect_exact([mdl '/LoadPipe'],'B',base.low,'A');
connect_exact([mdl '/LoadPipe'],'H',[mdl '/WallTemperature'],'A');
[file,uncompiled] = compile_and_save(mdl,outputDir,'pressure_source');
clear cleanup
end

function [file,uncompiled] = test_directional_valve(sourceDir,outputDir,index)
[mdl,P] = new_harness(sourceDir,index,'directional_valve'); %#ok<ASGLU>
cleanup = onCleanup(@() close_if_loaded(mdl));
assert_model_loaded(mdl,'test setup');
base = add_four_reservoir_base(mdl,[2.0e5 1.0e5 1.4e5 1.2e5]);
add_named('4-Way 3-Position Directional Valve (TL)',[mdl '/DUT'], ...
    [430 230 600 350],{'Directional','Thermal Liquid'});
ehss_apply_r2025b_exact_config('directional_valve',[mdl '/DUT']);
add_simulink_ps_constant(mdl,'SpoolCommand',0,'m',[250 260 330 310]);
connect_exact([mdl '/SpoolCommand_Converter'],'output',[mdl '/DUT'],'S');
connect_exact([mdl '/DUT'],'P',base.r1,'A');
connect_exact([mdl '/DUT'],'T',base.r2,'A');
connect_exact([mdl '/DUT'],'A',base.r3,'A');
connect_exact([mdl '/DUT'],'B',base.r4,'A');
[file,uncompiled] = compile_and_save(mdl,outputDir,'directional_valve');
clear cleanup
end

function [file,uncompiled] = test_check_valve(sourceDir,outputDir,index)
[mdl,P] = new_harness(sourceDir,index,'check_valve'); %#ok<ASGLU>
cleanup = onCleanup(@() close_if_loaded(mdl));
assert_model_loaded(mdl,'test setup');
base = add_two_reservoir_base(mdl,1.0e5,2.0e5);
add_named('Check Valve (TL)',[mdl '/DUT'],[440 250 560 320], ...
    {'Valves','Thermal Liquid'});
ehss_apply_r2025b_exact_config('check_valve',[mdl '/DUT']);
connect_exact([mdl '/DUT'],'A',base.low,'A');
connect_exact([mdl '/DUT'],'B',base.high,'A');
[file,uncompiled] = compile_and_save(mdl,outputDir,'check_valve');
clear cleanup
end

function [file,uncompiled] = test_relief_valve(sourceDir,outputDir,index)
[mdl,P] = new_harness(sourceDir,index,'relief_valve'); %#ok<ASGLU>
cleanup = onCleanup(@() close_if_loaded(mdl));
assert_model_loaded(mdl,'test setup');
base = add_two_reservoir_base(mdl,1.0e5,14.0e6);
add_named('Pressure Relief Valve (TL)',[mdl '/DUT'],[440 250 560 320], ...
    {'Valves','Thermal Liquid'});
ehss_apply_r2025b_exact_config('relief_valve',[mdl '/DUT']);
connect_exact([mdl '/DUT'],'A',base.high,'A');
connect_exact([mdl '/DUT'],'B',base.low,'A');
[file,uncompiled] = compile_and_save(mdl,outputDir,'relief_valve');
clear cleanup
end

function [file,uncompiled] = test_sensor(sourceDir,outputDir,index)
[mdl,P] = new_harness(sourceDir,index,'sensor'); %#ok<ASGLU>
cleanup = onCleanup(@() close_if_loaded(mdl));
assert_model_loaded(mdl,'test setup');
base = add_single_reservoir_base(mdl,1.0e5);
add_named('Pressure & Temperature Sensor (TL)',[mdl '/DUT'], ...
    [440 250 600 320],{'fl_lib','Thermal Liquid'});
ehss_apply_r2025b_exact_config('pressure_temperature_sensor',[mdl '/DUT']);
connect_exact([mdl '/DUT'],'A',base.low,'A');
add_ps_output(mdl,'PressureOut','Pa',[650 230 730 280]);
add_ps_output(mdl,'TemperatureOut','K',[650 310 730 360]);
connect_exact([mdl '/DUT'],'Pa',[mdl '/PressureOut_Converter'],'input');
connect_exact([mdl '/DUT'],'T',[mdl '/TemperatureOut_Converter'],'input');
[file,uncompiled] = compile_and_save(mdl,outputDir, ...
    'pressure_temperature_sensor');
clear cleanup
end

function [file,uncompiled] = test_actuator(sourceDir,outputDir,index)
[mdl,P] = new_harness(sourceDir,index,'actuator'); %#ok<ASGLU>
cleanup = onCleanup(@() close_if_loaded(mdl));
assert_model_loaded(mdl,'test setup');
base = add_two_reservoir_base(mdl,1.0e5,6.1e6);
add_named('Double-Acting Actuator (TL)',[mdl '/DUT'], ...
    [440 210 610 390],{'Actuators','Thermal Liquid'});
ehss_apply_r2025b_exact_config('actuator',[mdl '/DUT']);
add_named('Mass',[mdl '/Mass'],[690 230 760 280], ...
    {'Mechanical','Translational'});
ehss_apply_r2025b_exact_config('mass',[mdl '/Mass']);
add_named('Mechanical Translational Reference',[mdl '/MechanicalRef'], ...
    [690 350 800 400],{'Mechanical','Translational'});
add_named('Temperature Source',[mdl '/WallTemperature'], ...
    [440 470 560 520],{'Thermal','Sources'});
ehss_apply_r2025b_exact_config('temperature_source',[mdl '/WallTemperature']);
add_ps_output(mdl,'PositionOut','m',[690 430 770 480]);
connect_exact([mdl '/DUT'],'A',base.high,'A');
connect_exact([mdl '/DUT'],'B',base.low,'A');
connect_exact([mdl '/DUT'],'R',[mdl '/Mass'],'M');
connect_exact([mdl '/DUT'],'C',[mdl '/MechanicalRef'],'V');
connect_exact([mdl '/DUT'],'HA',[mdl '/WallTemperature'],'A');
connect_exact([mdl '/DUT'],'HB',[mdl '/WallTemperature'],'A');
connect_exact([mdl '/DUT'],'p_out',[mdl '/PositionOut_Converter'],'input');
[file,uncompiled] = compile_and_save(mdl,outputDir,'actuator');
clear cleanup
end

function [file,uncompiled] = test_convection(sourceDir,outputDir,index)
[mdl,P] = new_harness(sourceDir,index,'convection'); %#ok<ASGLU>
cleanup = onCleanup(@() close_if_loaded(mdl));
assert_model_loaded(mdl,'test setup');
add_named('Solver Configuration',[mdl '/Solver'],[120 250 230 300], ...
    {'nesl_utility'});
add_named('Temperature Source',[mdl '/TemperatureA'],[350 190 470 240], ...
    {'Thermal','Sources'});
add_named('Temperature Source',[mdl '/TemperatureB'],[350 350 470 400], ...
    {'Thermal','Sources'});
ehss_apply_r2025b_exact_config('temperature_source',[mdl '/TemperatureA']);
ehss_apply_r2025b_exact_config('temperature_source',[mdl '/TemperatureB']);
add_named('Convective Heat Transfer',[mdl '/DUT'],[570 250 700 320], ...
    {'Thermal','Elements'});
ehss_apply_r2025b_exact_config('heat_transfer',[mdl '/DUT']);
connect_exact([mdl '/TemperatureA'],'A',[mdl '/DUT'],'A');
connect_exact([mdl '/TemperatureB'],'A',[mdl '/DUT'],'B');
connect_exact([mdl '/Solver'],'port',[mdl '/TemperatureA'],'A');
[file,uncompiled] = compile_and_save(mdl,outputDir, ...
    'convective_heat_transfer');
clear cleanup
end

function base = add_tl_scaffold(mdl,configureSettings)
add_named('Thermal Liquid Settings (TL)',[mdl '/TLSettings'], ...
    [100 360 240 420],{'fl_lib','Thermal Liquid'});
add_named('Solver Configuration',[mdl '/Solver'],[100 470 240 520], ...
    {'nesl_utility'});
if configureSettings
    ehss_apply_r2025b_exact_config('tl_settings',[mdl '/TLSettings']);
end
base.settings = [mdl '/TLSettings'];
base.solver = [mdl '/Solver'];
end

function base = add_single_reservoir_base(mdl,pressure)
base = add_tl_scaffold(mdl,true);
add_reservoir(mdl,'ReservoirLow',[310 400 440 470], ...
    num2str(pressure,16),313.15,true);
connect_exact(base.settings,'A',[mdl '/ReservoirLow'],'A');
connect_exact(base.solver,'port',[mdl '/ReservoirLow'],'A');
base.low = [mdl '/ReservoirLow'];
end

function base = add_two_reservoir_base(mdl,lowPressure,highPressure)
base = add_tl_scaffold(mdl,true);
add_reservoir(mdl,'ReservoirLow',[300 390 430 460], ...
    num2str(lowPressure,16),313.15,true);
add_reservoir(mdl,'ReservoirHigh',[650 390 780 460], ...
    num2str(highPressure,16),313.15,true);
connect_exact(base.settings,'A',[mdl '/ReservoirLow'],'A');
connect_exact(base.solver,'port',[mdl '/ReservoirLow'],'A');
base.low = [mdl '/ReservoirLow'];
base.high = [mdl '/ReservoirHigh'];
end

function base = add_four_reservoir_base(mdl,pressures)
base = add_tl_scaffold(mdl,true);
positions = {[250 110 380 180],[250 500 380 570], ...
    [700 110 830 180],[700 500 830 570]};
for k = 1:4
    name = sprintf('Reservoir%d',k);
    add_reservoir(mdl,name,positions{k},num2str(pressures(k),16), ...
        313.15,true);
    base.(sprintf('r%d',k)) = [mdl '/' name];
end
connect_exact(base.settings,'A',base.r2,'A');
connect_exact(base.solver,'port',base.r2,'A');
end

function add_reservoir(mdl,name,pos,pressureExpression,temperature,doConfigure)
block = [mdl '/' name];
add_named('Controlled Reservoir (TL)',block,pos, ...
    {'fl_lib','Thermal Liquid'});
if doConfigure
    ehss_apply_r2025b_exact_config('reservoir',block);
    set_param(block,'pressure_spec', ...
        'foundation.enum.pressure_spec.specified');
    set_param(block,'reservoir_pressure',pressureExpression);
    set_param(block,'reservoir_pressure_unit','Pa');
end
add_simulink_ps_constant(mdl,[name 'Temperature'],temperature,'K', ...
    pos+[-170 10 -170 10]);
connect_exact([mdl '/' name 'Temperature_Converter'],'output',block,'T_in');
end

function [mdl,P] = new_harness(sourceDir,index,label)
mdl = sprintf('ehss_r2025b_v17_%02d_%s',index,label);
if bdIsLoaded(mdl), close_system(mdl,0); end
new_system(mdl);
set_param(mdl,'SolverType','Variable-step','Solver','ode23t', ...
    'StopTime','0.01');
P = ehss_simscape_tl_parameters();
ws = get_param(mdl,'ModelWorkspace');
assignin(ws,'P',P);
set_param(mdl,'InitFcn',[ ...
    'modelFile=get_param(bdroot,''FileName'');' ...
    'if ~isempty(modelFile),addpath(fileparts(modelFile));end']);
addpath(sourceDir);
end

function add_simulink_ps_constant(mdl,name,value,unit,pos)
add_block('simulink/Sources/Constant',[mdl '/' name], ...
    'Position',pos,'Value',num2str(value,16));
add_named('Simulink-PS Converter',[mdl '/' name '_Converter'], ...
    pos+[100 0 100 0],{'nesl_utility'});
ehss_apply_r2025b_exact_config('converter', ...
    [mdl '/' name '_Converter'],unit);
add_line(mdl,[name '/1'],[name '_Converter/1'],'autorouting','on');
end

function add_ps_output(mdl,name,unit,pos)
add_named('PS-Simulink Converter',[mdl '/' name '_Converter'], ...
    pos,{'nesl_utility'});
ehss_apply_r2025b_exact_config('converter', ...
    [mdl '/' name '_Converter'],unit);
add_block('simulink/Sinks/Terminator',[mdl '/' name '_Terminator'], ...
    'Position',pos+[120 10 120 10]);
add_line(mdl,[name '_Converter/1'],[name '_Terminator/1'], ...
    'autorouting','on');
end

function [file,uncompiled] = compile_and_save(mdl,outputDir,label)
assert_model_loaded(mdl,'before work-file save');

% save_system(sys,newsys) with a different base name changes the loaded
% model identity. Save first to a path whose base name is exactly mdl.
workFile = fullfile(outputDir,[mdl '.slx']);
save_system(mdl,workFile);
assert_model_loaded(mdl,'after work-file save');

uncompiled = fullfile(outputDir,['ehss_v17_' label '_UNCOMPILED.slx']);
copyfile(workFile,uncompiled,'f');
assert_model_loaded(mdl,'after uncompiled snapshot copy');

try
    set_param(mdl,'SimulationCommand','update');
catch ME
    % The pre-update snapshot already exists and the active model identity
    % has not changed, so preserve the original cause chain.
    rethrow(ME);
end

assert_model_loaded(mdl,'after update');
save_system(mdl);
assert_model_loaded(mdl,'after compiled work-file save');

file = fullfile(outputDir,['ehss_v17_' label '.slx']);
copyfile(workFile,file,'f');
end

function add_named(name,destination,position,preferred)
[source,details] = ehss_find_simscape_library_block( ...
    string(name),string(preferred));
if strlength(source) == 0
    error('ehss:SmokeLibraryBlockNotFound', ...
        'Could not find %s. %s',name,char(strjoin(details.errors,' | ')));
end
add_block(char(source),destination,'Position',position);
end

function connect_exact(block1,port1,block2,port2)
assert_port(block1,port1);
assert_port(block2,port2);
simscape.addConnection(block1,port1,block2,port2,'autorouting','on');
end

function assert_port(block,name)
ports = simscape.connectionPortProperties(block);
names = string({ports.Name});
if ~any(strcmpi(names,string(name)))
    error('ehss:SmokePortNotFound', ...
        'Port %s not found on %s. Available: %s', ...
        name,block,char(strjoin(names,', ')));
end
end

function assert_model_loaded(mdl,stage)
if ~bdIsLoaded(mdl)
    error('ehss:SmokeHarnessLifecycleError', ...
        'Harness model %s is not loaded at stage: %s.',mdl,stage);
end
end

function close_if_loaded(mdl)
if bdIsLoaded(mdl), close_system(mdl,0); end
end

function text = format_causes(ME)
lines = strings(0,1);
queue = ME.cause(:);
level = 1;
while ~isempty(queue)
    nextQueue = cell(0,1);
    for k = 1:numel(queue)
        c = queue{k};
        lines(end+1,1) = sprintf('[cause level %d] %s | %s', ...
            level,c.identifier,c.message); %#ok<AGROW>
        if ~isempty(c.cause)
            for j = 1:numel(c.cause)
                nextQueue{end+1,1} = c.cause{j}; %#ok<AGROW>
            end
        end
    end
    queue = nextQueue;
    level = level + 1;
end
text = char(strjoin(lines,newline));
end

function file = find_uncompiled_file(outputDir,label)
candidate = fullfile(outputDir,['ehss_v17_' label '_UNCOMPILED.slx']);
if exist(candidate,'file')
    file = candidate;
else
    file = '';
end
end

function write_report(file,report)
fid = fopen(file,'w');
if fid < 0
    error('ehss:SmokeReportWriteFailed','Cannot write %s.',file);
end
cleanup = onCleanup(@() fclose(fid)); %#ok<NASGU>
fprintf(fid,'EHSS R2025b component compile smoke tests D5\n');
fprintf(fid,'Revision: %s\n',report.revision);
fprintf(fid,'Production revision: %s\n\n',report.production_revision);
for k = 1:numel(report.results)
    r = report.results(k);
    state = 'FAIL';
    if r.passed, state = 'PASS'; end
    fprintf(fid,'%s | %s\n',state,r.name);
    if ~isempty(r.model_file), fprintf(fid,'  model: %s\n',r.model_file); end
    if ~isempty(r.uncompiled_model_file)
        fprintf(fid,'  uncompiled_model: %s\n',r.uncompiled_model_file);
    end
    if ~isempty(r.identifier), fprintf(fid,'  identifier: %s\n',r.identifier); end
    if ~isempty(r.message), fprintf(fid,'  message: %s\n',r.message); end
    if ~isempty(r.cause_report)
        fprintf(fid,'  cause_chain:\n%s\n',indent_text(r.cause_report,'    '));
    end
    if ~isempty(r.extended_report)
        fprintf(fid,'  extended_report:\n%s\n', ...
            indent_text(r.extended_report,'    '));
    end
    fprintf(fid,'\n');
end
end

function out = indent_text(text,prefix)
parts = splitlines(string(text));
out = char(strjoin(prefix + parts,newline));
end
