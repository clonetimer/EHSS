function report = check_simscape_fluids_environment(verbose)
%CHECK_SIMSCAPE_FLUIDS_ENVIRONMENT Check product, license, library, and API availability.
%   REPORT = CHECK_SIMSCAPE_FLUIDS_ENVIRONMENT() never throws solely because
%   a product or license is absent. The builder uses REPORT.ready to decide
%   whether the MATLAB product environment can attempt model generation.
%   Component protocol and model compilation readiness are validated separately.

if nargin < 1
    verbose = true;
end
v = ver;
names = string({v.Name});
report.matlab_release = version('-release');
report.detector_revision = 'R2025b-contract-v17';
report.resolver_revision = "";
try
    [resolverRevision,~] = ehss_find_simscape_library_block( ...
        "__ehss_revision__",strings(0,1));
    report.resolver_revision = string(resolverRevision);
catch ME
    report.resolver_revision = "unavailable: " + string(ME.message);
end
report.has_simulink = any(strcmpi(names,'Simulink'));
report.has_simscape = any(strcmpi(names,'Simscape'));
report.has_simscape_fluids = any(strcmpi(names,'Simscape Fluids'));

% R2025a introduced these functions as namespace/built-in functions. Testing
% exist(...,'file') == 2 is therefore too restrictive and can reject a valid
% installation. WHICH works for both M-files and built-in namespace methods.
apiNames = ["simscape.addConnection"; ...
    "simscape.connectionPortProperties"];
report.named_port_api_locations = strings(size(apiNames));
for k = 1:numel(apiNames)
    location = which(char(apiNames(k)));
    if ~isempty(location)
        report.named_port_api_locations(k) = string(location);
    end
end
report.has_named_port_api = ...
    all(strlength(report.named_port_api_locations) > 0);

% Simscape Fluids retains the historical FlexNet feature name
% "SimHydraulics". Keep the product-style name as a fallback for unusual
% license configurations, but do not use it as the only feature check.
report.fluids_license_features_tested = ...
    ["SimHydraulics"; "Simscape_Fluids"];
report.available_fluids_license_features = strings(0,1);
report.license_errors = strings(0,1);
for k = 1:numel(report.fluids_license_features_tested)
    feature = report.fluids_license_features_tested(k);
    try
        if license('test',char(feature))
            report.available_fluids_license_features(end+1,1) = ...
                feature; %#ok<AGROW>
        end
    catch ME
        report.license_errors(end+1,1) = ...
            feature + ": " + string(ME.message); %#ok<AGROW>
    end
end
report.has_simscape_fluids_license = ...
    ~isempty(report.available_fluids_license_features);

report.has_tl_entrained_air = false;
try
    report.has_tl_entrained_air = ~verLessThan('matlab','26.1');
catch
    % Keep false if release comparison is unavailable.
end

report.loaded_libraries = strings(0,1);
report.library_errors = strings(0,1);
report.fluids_library_candidates_tested = ["sh_lib"; "fluids_lib"];
report.fluids_library_candidate_errors = strings(0,1);

% fl_lib is the Simscape Foundation Library. In R2025b, Simscape Fluids
% product blocks are normally exposed through the historical sh_lib root.
% Some releases/installations may expose fluids_lib instead, so treat both
% names as candidates rather than requiring either name unconditionally.
requiredLibraries = ["simulink"; "simscape"; "fl_lib"];
for k = 1:numel(requiredLibraries)
    library = requiredLibraries(k);
    try
        load_system(char(library));
        report.loaded_libraries(end+1,1) = library; %#ok<AGROW>
    catch ME
        report.library_errors(end+1,1) = ...
            library + ": " + string(ME.message); %#ok<AGROW>
    end
end

for k = 1:numel(report.fluids_library_candidates_tested)
    library = report.fluids_library_candidates_tested(k);
    try
        location = which(char(library));
        if isempty(location) && ~bdIsLoaded(char(library))
            report.fluids_library_candidate_errors(end+1,1) = ...
                library + ": not found on MATLAB path"; %#ok<AGROW>
            continue
        end
        load_system(char(library));
        report.loaded_libraries(end+1,1) = library; %#ok<AGROW>
    catch ME
        report.fluids_library_candidate_errors(end+1,1) = ...
            library + ": " + string(ME.message); %#ok<AGROW>
    end
end
report.loaded_libraries = unique(report.loaded_libraries,'stable');
report.available_fluids_libraries = report.loaded_libraries( ...
    ismember(report.loaded_libraries,report.fluids_library_candidates_tested));
report.has_fluids_library = ~isempty(report.available_fluids_libraries);
if ~report.has_fluids_library
    report.library_errors(end+1,1) = ...
        "Simscape Fluids library root unavailable; tested sh_lib and fluids_lib.";
end

% Verify representative blocks that the builder actually requires. Use the
% shared resolver so the environment check and builder have identical search
% semantics. The resolver first searches loaded libraries with exactly one of
% the R2025a+ link-search option names, then scans trusted MathWorks library
% files under the installed Simscape Fluids product directory if necessary.
requiredTLBlocks = ["Thermal Liquid Settings (TL)"; ...
    "Pipe (TL)"; "Double-Acting Actuator (TL)"];
preferredPatterns = {
    {'fl_lib','Thermal Liquid'}
    {'fl_lib','Thermal Liquid'}
    {'sh_lib','fluids','Thermal Liquid','Actuators'}};
report.required_tl_blocks = requiredTLBlocks;
report.found_tl_blocks = strings(size(requiredTLBlocks));
report.tl_block_search_methods = strings(size(requiredTLBlocks));
report.tl_block_search_errors = strings(0,1);
report.tl_block_files_considered = zeros(size(requiredTLBlocks));
report.tl_block_candidate_files_total = zeros(size(requiredTLBlocks));
report.tl_block_last_file_considered = strings(size(requiredTLBlocks));
report.tl_block_loaded_files = strings(0,1);
report.tl_block_search_roots = strings(0,1);
report.tl_block_link_records_considered = zeros(size(requiredTLBlocks));
report.tl_block_reference_libraries_loaded = strings(0,1);
report.tl_block_loaded_libraries_considered = strings(0,1);
report.tl_block_root_libraries_loaded = strings(0,1);
report.tl_block_search_libraries = report.loaded_libraries(ismember( ...
    report.loaded_libraries,["fl_lib"; report.fluids_library_candidates_tested]));
for k = 1:numel(requiredTLBlocks)
    [blockPath,details] = ehss_find_simscape_library_block( ...
        requiredTLBlocks(k),preferredPatterns{k});
    report.found_tl_blocks(k) = blockPath;
    report.tl_block_search_methods(k) = details.method;
    report.tl_block_files_considered(k) = details.files_considered;
    report.tl_block_candidate_files_total(k) = details.candidate_files_total;
    report.tl_block_last_file_considered(k) = details.last_file_considered;
    report.tl_block_link_records_considered(k) = ...
        details.link_records_considered;
    report.tl_block_reference_libraries_loaded = [ ...
        report.tl_block_reference_libraries_loaded; ...
        details.reference_libraries_loaded(:)]; %#ok<AGROW>
    report.tl_block_loaded_libraries_considered = [ ...
        report.tl_block_loaded_libraries_considered; ...
        details.loaded_libraries_considered(:)]; %#ok<AGROW>
    report.tl_block_root_libraries_loaded = [ ...
        report.tl_block_root_libraries_loaded; ...
        details.root_libraries_loaded(:)]; %#ok<AGROW>
    report.tl_block_search_errors = [report.tl_block_search_errors; ...
        details.errors(:)]; %#ok<AGROW>
    report.tl_block_loaded_files = [report.tl_block_loaded_files; ...
        details.loaded_files(:)]; %#ok<AGROW>
    report.tl_block_search_roots = [report.tl_block_search_roots; ...
        details.file_scan_roots(:)]; %#ok<AGROW>
end
report.tl_block_search_errors = unique( ...
    report.tl_block_search_errors( ...
    strlength(report.tl_block_search_errors) > 0),'stable');
report.tl_block_loaded_files = unique( ...
    report.tl_block_loaded_files( ...
    strlength(report.tl_block_loaded_files) > 0),'stable');
report.tl_block_search_roots = unique( ...
    report.tl_block_search_roots( ...
    strlength(report.tl_block_search_roots) > 0),'stable');
report.tl_block_reference_libraries_loaded = unique( ...
    report.tl_block_reference_libraries_loaded( ...
    strlength(report.tl_block_reference_libraries_loaded) > 0),'stable');
report.tl_block_loaded_libraries_considered = unique( ...
    report.tl_block_loaded_libraries_considered( ...
    strlength(report.tl_block_loaded_libraries_considered) > 0),'stable');
report.tl_block_root_libraries_loaded = unique( ...
    report.tl_block_root_libraries_loaded( ...
    strlength(report.tl_block_root_libraries_loaded) > 0),'stable');

% Include internal source libraries loaded by the fallback resolver in the
% diagnostic report. Product readiness still requires the public root sh_lib
% or fluids_lib, not a private implementation library by itself.
try
    libraryHandles = Simulink.allBlockDiagrams('library');
    allLoadedLibraries = string(get_param(libraryHandles,'Name'));
    report.loaded_libraries = unique([report.loaded_libraries; ...
        allLoadedLibraries(:)],'stable');
catch
    % Keep the root-library list if enumeration is unavailable.
end
report.has_tl_library_blocks = ...
    all(strlength(report.found_tl_blocks) > 0);
report.missing_tl_blocks = requiredTLBlocks( ...
    strlength(report.found_tl_blocks) == 0);

% The generated scenario keeps tank pressure fixed and drives reservoir oil
% temperature. R2025b therefore requires Controlled Reservoir (TL), whose
% physical-signal temperature port is T_in. R2026a merges this capability into
% Reservoir (TL), where the temperature input can be enabled by a mask switch.
report.temperature_controlled_reservoir_candidates = "Controlled Reservoir (TL)";
try
    if ~verLessThan('matlab','26.1')
        report.temperature_controlled_reservoir_candidates = "Reservoir (TL)";
    end
catch
end
report.temperature_controlled_reservoir_source = "";
report.temperature_controlled_reservoir_search_errors = strings(0,1);
for candidateIndex = 1:numel(report.temperature_controlled_reservoir_candidates)
    [candidateSource,details] = ehss_find_simscape_library_block( ...
        report.temperature_controlled_reservoir_candidates(candidateIndex), ...
        ["fl_lib"; "Thermal Liquid"; "Elements"]);
    report.temperature_controlled_reservoir_search_errors = [ ...
        report.temperature_controlled_reservoir_search_errors; ...
        details.errors(:)]; %#ok<AGROW>
    if strlength(candidateSource) > 0
        report.temperature_controlled_reservoir_source = candidateSource;
        break
    end
end
report.temperature_controlled_reservoir_search_errors = unique( ...
    report.temperature_controlled_reservoir_search_errors( ...
    strlength(report.temperature_controlled_reservoir_search_errors) > 0), ...
    'stable');
report.has_temperature_controlled_reservoir_block = ...
    strlength(report.temperature_controlled_reservoir_source) > 0;
% Backward-compatible aliases retained for existing local test snippets.
report.dynamic_reservoir_candidates = ...
    report.temperature_controlled_reservoir_candidates;
report.dynamic_reservoir_source = ...
    report.temperature_controlled_reservoir_source;
report.dynamic_reservoir_search_errors = ...
    report.temperature_controlled_reservoir_search_errors;
report.has_dynamic_reservoir_block = ...
    report.has_temperature_controlled_reservoir_block;

report.product_ready = report.has_simulink && report.has_simscape && ...
    report.has_simscape_fluids && ...
    report.has_simscape_fluids_license && ...
    any(report.loaded_libraries == "fl_lib") && ...
    report.has_fluids_library && ...
    report.has_tl_library_blocks && ...
    report.has_temperature_controlled_reservoir_block;
report.environment_ready = report.product_ready && report.has_named_port_api;
report.component_contract_ready = NaN; % Unknown until exact contract preflight runs.
report.model_compile_ready = NaN;      % Unknown until model update succeeds.
report.simulation_ready = NaN;         % Unknown until a simulation completes.
report.ready = report.environment_ready; % Backward-compatible alias.

if verbose
    fprintf('环境检查修订：%s\n',report.detector_revision);
fprintf('库解析器修订：%s\n',report.resolver_revision);
    fprintf('MATLAB 版本：%s\n', report.matlab_release);
    fprintf('Simulink：%s\n', yesno(report.has_simulink));
    fprintf('Simscape：%s\n', yesno(report.has_simscape));
    fprintf('Simscape Fluids：%s\n', yesno(report.has_simscape_fluids));
    fprintf('Simscape Fluids 许可：%s', ...
        yesno(report.has_simscape_fluids_license));
    if report.has_simscape_fluids_license
        fprintf('（%s）',strjoin( ...
            report.available_fluids_license_features,', '));
    else
        fprintf('（请测试 license(''test'',''SimHydraulics'')）');
    end
    fprintf('\n');
    fprintf('Simscape Fluids 库根：%s',yesno(report.has_fluids_library));
    if report.has_fluids_library
        fprintf('（%s）',strjoin(report.available_fluids_libraries,', '));
    end
    fprintf('\n');
    fprintf('命名物理端口 API（R2025a+）：%s\n', ...
        yesno(report.has_named_port_api));
    fprintf('Thermal Liquid 必需库块：%s\n', ...
        yesno(report.has_tl_library_blocks));
    fprintf('温度受控储液罐边界块：%s', ...
        yesno(report.has_temperature_controlled_reservoir_block));
    if report.has_temperature_controlled_reservoir_block
        fprintf('（%s）',report.temperature_controlled_reservoir_source);
    end
    fprintf('\n');
    if ~report.has_tl_library_blocks
        fprintf('Thermal Liquid 块诊断：\n');
        for k = 1:numel(report.required_tl_blocks)
            if strlength(report.found_tl_blocks(k)) == 0
                fprintf(['  未找到：%s（链接记录 %d，候选库文件 %d/%d）' ...
                    '\n'],report.required_tl_blocks(k), ...
                    report.tl_block_link_records_considered(k), ...
                    report.tl_block_files_considered(k), ...
                    report.tl_block_candidate_files_total(k));
            else
                fprintf('  已找到：%s -> %s', ...
                    report.required_tl_blocks(k),report.found_tl_blocks(k));
                if strlength(report.tl_block_search_methods(k)) > 0
                    fprintf('（%s）',report.tl_block_search_methods(k));
                end
                fprintf('\n');
            end
        end
    end
    fprintf('夹带空气/空气溶解（R2026a+）：%s\n', ...
        yesno(report.has_tl_entrained_air));
    fprintf('Thermal Liquid 环境就绪：%s\n', yesno(report.environment_ready));
    fprintf('部件协议/模型编译/仿真状态：需分别运行 V17 精确协议、D5 编译测试和整模型验证\n');
    if ~isempty(report.library_errors)
        fprintf('库加载诊断：\n');
        fprintf('  %s\n', report.library_errors);
    end
    if ~report.has_fluids_library && ...
            ~isempty(report.fluids_library_candidate_errors)
        fprintf('Simscape Fluids 候选库诊断：\n');
        fprintf('  %s\n',report.fluids_library_candidate_errors);
    end
    if ~report.has_tl_library_blocks && ...
            ~isempty(report.tl_block_search_roots)
        fprintf('产品库文件扫描根目录：\n');
        fprintf('  %s\n',report.tl_block_search_roots);
    end
    if ~report.has_tl_library_blocks && ...
            ~isempty(report.tl_block_reference_libraries_loaded)
        fprintf('通过库链接加载的源库：\n');
        fprintf('  %s\n',report.tl_block_reference_libraries_loaded);
    end
    if ~report.has_tl_library_blocks && ...
            ~isempty(report.tl_block_loaded_files)
        fprintf('检查期间加载的内部库文件：\n');
        fprintf('  %s\n',report.tl_block_loaded_files);
    end
    if ~isempty(report.tl_block_search_errors)
        fprintf('库块搜索诊断：\n');
        fprintf('  %s\n',unique(report.tl_block_search_errors,'stable'));
    end
    if ~isempty(report.license_errors)
        fprintf('许可证诊断：\n');
        fprintf('  %s\n', report.license_errors);
    end
end
end

function s = yesno(tf)
if tf
    s = '可用';
else
    s = '不可用';
end
end
