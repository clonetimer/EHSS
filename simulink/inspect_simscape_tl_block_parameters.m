function reportFile = inspect_simscape_tl_block_parameters(reportFile)
%INSPECT_SIMSCAPE_TL_BLOCK_PARAMETERS Export block prompts, options, ports.
% Revision: R2025b-contract-v17
%   Use this diagnostic if a MathWorks release changes a mask prompt or
%   physical-port name used by BUILD_SIMSCAPE_FLUIDS_TL_MODEL.

if nargin < 1 || isempty(reportFile)
    reportFile = fullfile(pwd,'simscape_tl_block_parameter_report.txt');
end
check = check_simscape_fluids_environment(false);
if ~check.ready
    error('ehss:SimscapeFluidsUnavailable', ...
        'Simscape and Simscape Fluids are required for this diagnostic.');
end

blockNames = {
    'Thermal Liquid Settings (TL)'
    'Reservoir (TL)'
    'Controlled Reservoir (TL)'
    'Pressure Source (TL)'
    'Pipe (TL)'
    '4-Way 3-Position Directional Valve (TL)'
    'Check Valve (TL)'
    'Pressure Relief Valve (TL)'
    'Double-Acting Actuator (TL)'
    'Pressure & Temperature Sensor (TL)'
    'Temperature Source'
    'Convective Heat Transfer'
    'Solver Configuration'
    'Simulink-PS Converter'
    'PS-Simulink Converter'
    'Mass'
    'Ideal Translational Force Source'
    'Ideal Translational Motion Sensor'
    'Mechanical Translational Reference'};

fid = fopen(reportFile,'w');
if fid < 0
    error('ehss:DiagnosticWriteFailed', ...
        'Cannot open diagnostic file: %s',reportFile);
end
cleanup = onCleanup(@() fclose(fid)); %#ok<NASGU>
fprintf(fid,'Simscape Thermal Liquid block inspection\n');
fprintf(fid,'MATLAB release: %s\n\n',version('-release'));
for k = 1:numel(blockNames)
    hits = local_find_blocks(blockNames{k});
    fprintf(fid,'============================================================\n');
    fprintf(fid,'%s\n',blockNames{k});
    if isempty(hits)
        fprintf(fid,'NOT FOUND\n\n');
        continue
    end
    for h = 1:numel(hits)
        fprintf(fid,'Source: %s\n',hits{h});
        try
            mask = Simulink.Mask.get(hits{h});
            if ~isempty(mask)
                params = mask.Parameters;
                for p = 1:numel(params)
                    opts = string(params(p).TypeOptions);
                    fprintf(fid,'  %-36s | prompt=%s | type=%s | options=%s\n', ...
                        params(p).Name,params(p).Prompt,params(p).Type, ...
                        strjoin(opts,', '));
                end
            end
        catch ME
            fprintf(fid,'  Mask inspection failed: %s\n',ME.message);
        end
        try
            if ~isempty(which('simscape.connectionPortProperties'))
                ports = simscape.connectionPortProperties(hits{h});
                for p = 1:numel(ports)
                    fprintf(fid,'  PORT name=%s label=%s type=%s\n', ...
                        string(ports(p).Name),string(ports(p).Label), ...
                        string(ports(p).Type));
                end
            else
                fprintf(fid,'  Named-port inspection requires R2025a+.\n');
            end
        catch ME
            fprintf(fid,'  Port inspection failed: %s\n',ME.message);
        end
        fprintf(fid,'\n');
    end
end
fprintf('已写出诊断文件：%s\n',reportFile);
end

function hits = local_find_blocks(name)
[source,details] = ehss_find_simscape_library_block(name,strings(0,1));
hits = {};
if strlength(source) > 0
    hits = {char(source)};
elseif ~isempty(details.hits)
    hits = cellstr(details.hits);
end
end
