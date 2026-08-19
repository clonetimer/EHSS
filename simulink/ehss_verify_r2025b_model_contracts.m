function report = ehss_verify_r2025b_model_contracts(mdl,reportFile,phase)
% Revision: R2025b-contract-v17
%EHSS_VERIFY_R2025B_MODEL_CONTRACTS Verify exact captured parameters/ports.
%   REPORT = ... (MDL, REPORTFILE, PHASE) validates the blocks already
%   present in MDL against ehss_r2025b_component_contract. PHASE is
%   'preconfigure' or 'configured'. No prompt-based or semantic matching is
%   performed.

if nargin < 3 || isempty(phase)
    phase = 'preconfigure';
end
if nargin < 2 || isempty(reportFile)
    reportFile = fullfile(pwd,'ehss_r2025b_exact_contract_report.txt');
end
phase = lower(string(phase));
if ~any(phase == ["preconfigure","configured"])
    error('ehss:InvalidContractPhase','Unsupported contract phase: %s',phase);
end
C = ehss_r2025b_component_contract();
roles = fieldnames(C.components);
records = strings(0,1);
failures = strings(0,1);
checkedBlocks = strings(0,1);

for roleIndex = 1:numel(roles)
    role = roles{roleIndex};
    spec = C.components.(role);
    block = [char(mdl) '/' char(spec.model_block)];
    if getSimulinkBlockHandle(block) < 0
        failures(end+1,1) = string(block) + ...
            " | block | required block is absent"; %#ok<AGROW>
        records(end+1,1) = "FAIL | " + string(block) + ...
            " | block | required block is absent"; %#ok<AGROW>
        continue
    end
    checkedBlocks(end+1,1) = string(block); %#ok<AGROW>

    % Verify component identity when the Simscape component exposes it.
    if strlength(string(spec.component_path)) > 0
        [ok,detail] = verify_component_path(block,spec.component_path);
        add_record(ok,block,'component_path',detail);
    end

    % Verify exact mask parameter names used by production configuration.
    for parameterIndex = 1:numel(spec.parameters)
        parameterName = char(spec.parameters{parameterIndex});
        dialog = get_param(block,'DialogParameters');
        ok = isstruct(dialog) && isfield(dialog,parameterName);
        detail = "name=" + string(parameterName);
        add_record(ok,block,'parameter',detail);
    end

    % Verify exact enum options from the captured TypeOptions set. In the
    % configured phase also verify the selected value.
    for enumIndex = 1:size(spec.enums,1)
        parameterName = char(spec.enums{enumIndex,1});
        expectedValue = string(spec.enums{enumIndex,2});
        [ok,detail,currentValue] = verify_enum_option( ...
            block,parameterName,expectedValue);
        if ok && phase == "configured"
            ok = strcmp(string(currentValue),expectedValue);
            detail = detail + "; current=" + string(currentValue);
        end
        add_record(ok,block,'enum',detail);
    end

    if phase == "preconfigure"
        expectedPorts = string(spec.ports_initial);
    else
        expectedPorts = string(spec.ports_configured);
    end
    [ok,detail] = verify_ports(block,expectedPorts);
    add_record(ok,block,'ports',detail);
end

report.revision = C.revision;
report.phase = char(phase);
report.check_count = numel(records);
report.block_count = numel(unique(checkedBlocks));
report.failures = failures;
report.report_file = string(reportFile);
write_report(reportFile,C,phase,records);
if ~isempty(failures)
    error('ehss:R2025bExactContractFailed', ...
        ['R2025b exact component contract failed during %s with %d ' ...
         'issue(s). Full report: %s\n%s'], ...
        char(phase),numel(failures),reportFile,char(strjoin(failures,newline)));
end

    function add_record(ok,blockName,kind,detail)
        state = "PASS";
        if ~ok
            state = "FAIL";
            failures(end+1,1) = string(blockName) + " | " + ...
                string(kind) + " | " + string(detail); %#ok<AGROW>
        end
        records(end+1,1) = state + " | " + string(blockName) + ...
            " | " + string(kind) + " | " + string(detail); %#ok<AGROW>
    end
end

function [ok,detail] = verify_component_path(block,expected)
ok = false;
try
    actual = string(get_param(block,'ComponentPath'));
    ok = strcmp(actual,string(expected));
    detail = "expected=" + string(expected) + "; actual=" + actual;
catch ME
    detail = "ComponentPath unavailable: " + string(ME.message);
end
end

function [ok,detail,currentValue] = verify_enum_option(block,name,expected)
ok = false;
currentValue = "";
try
    dialog = get_param(block,'DialogParameters');
    if ~isstruct(dialog) || ~isfield(dialog,name)
        detail = "parameter missing: " + string(name);
        return
    end
    currentValue = string(get_param(block,name));
    mask = Simulink.Mask.get(block);
    if isempty(mask)
        detail = "block has no mask";
        return
    end
    params = mask.Parameters;
    idx = find(strcmp(string({params.Name}),string(name)),1);
    if isempty(idx)
        detail = "mask parameter missing: " + string(name);
        return
    end
    options = string(params(idx).TypeOptions);
    ok = isempty(options) || any(strcmp(options,string(expected)));
    detail = "name=" + string(name) + "; expected=" + string(expected) + ...
        "; options=" + strjoin(options,' | ');
catch ME
    detail = "enum inspection failed: " + string(ME.message);
end
end

function [ok,detail] = verify_ports(block,expected)
ok = false;
try
    ports = simscape.connectionPortProperties(block);
    actual = string({ports.Name});
    actual = actual(:);
    missing = strings(0,1);
    for k = 1:numel(expected)
        if ~any(strcmpi(actual,expected(k)))
            missing(end+1,1) = expected(k); %#ok<AGROW>
        end
    end
    ok = isempty(missing);
    detail = "actual=" + strjoin(actual,', ');
    if ~isempty(missing)
        detail = detail + "; missing=" + strjoin(missing,', ');
    end
catch ME
    detail = "port inspection failed: " + string(ME.message);
end
end

function write_report(reportFile,C,phase,records)
mode = 'w';
if phase == "configured" && exist(reportFile,'file')
    mode = 'a';
end
fid = fopen(reportFile,mode);
if fid < 0
    return
end
cleanup = onCleanup(@() fclose(fid)); %#ok<NASGU>
if strcmp(mode,'w')
    fprintf(fid,'EHSS R2025b exact component contract\n');
    fprintf(fid,'Revision: %s\n',C.revision);
    fprintf(fid,'Snapshot MAT SHA-256: %s\n',C.snapshot_mat_sha256);
    fprintf(fid,'Snapshot TXT SHA-256: %s\n',C.snapshot_text_sha256);
end
fprintf(fid,'\nPhase: %s\n',char(phase));
for k = 1:numel(records)
    fprintf(fid,'%s\n',char(records(k)));
end
end
