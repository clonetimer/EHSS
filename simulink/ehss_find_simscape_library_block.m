function [source,details] = ehss_find_simscape_library_block(nameCandidates,preferredPatterns)
%EHSS_FIND_SIMSCAPE_LIBRARY_BLOCK Find a Simscape block across product libraries.
%   SOURCE = EHSS_FIND_SIMSCAPE_LIBRARY_BLOCK(NAMES,PATTERNS) searches
%   loaded libraries, recursively follows their library-link metadata, and
%   finally scans trusted MathWorks block-diagram files under matlabroot.
%   The same resolver is used by the environment checker, builder, and
%   parameter inspector so that all three components use identical rules.
%
%   NAMES can be a character vector, string array, or cell array. SOURCE is
%   an empty string when no block is found. DETAILS records the search
%   method, linked-library records, files inspected, and any nonfatal errors.


revision = "R2025b-contract-v17";
if nargin >= 1 && isscalar(string(nameCandidates)) && ...
        string(nameCandidates) == "__ehss_revision__"
    source = revision;
    details = struct('revision',revision);
    return
end

if nargin < 2 || isempty(preferredPatterns)
    preferredPatterns = strings(0,1);
end
if ischar(nameCandidates)
    nameCandidates = string({nameCandidates});
else
    nameCandidates = string(nameCandidates);
end
if ischar(preferredPatterns)
    preferredPatterns = string({preferredPatterns});
else
    preferredPatterns = string(preferredPatterns);
end
nameCandidates = nameCandidates(:);
preferredPatterns = preferredPatterns(:);
nameCandidates = nameCandidates(strlength(nameCandidates) > 0);
preferredPatterns = preferredPatterns(strlength(preferredPatterns) > 0);

source = "";
details = new_details(nameCandidates,preferredPatterns);

% Load the documented public Physical Modeling roots explicitly. This makes
% a direct resolver call independent of whether the caller ran the environment
% checker first. Missing candidates are nonfatal because product naming varies
% across releases.
[rootLibraries,rootErrors] = load_known_library_roots();
details.root_libraries_loaded = rootLibraries;
details.errors = [details.errors; rootErrors(:)];

% Initializing the Library Browser causes registered product libraries to be
% discovered without opening a visible window. Failure is nonfatal because
% explicitly loaded roots and link metadata remain available.
try
    slLibraryBrowser('noshow');
catch ME
    details.errors(end+1,1) = ...
        "Library Browser initialization: " + string(ME.message);
end

% Search all libraries currently loaded in memory. Simulink.allBlockDiagrams
% is the documented API for this purpose; filtering find_system by the
% BlockDiagramType parameter can omit libraries in some releases.
[hits,errors,libraries] = search_loaded_libraries(nameCandidates);
details.errors = [details.errors; errors(:)];
details.loaded_libraries_considered = libraries;
if ~isempty(hits)
    details.method = "loaded-library";
end

% If the public root does not expose the source block directly, inspect
% official library-link metadata. libinfo returns each referenced source
% library and ReferenceBlock path, and following links can load additional
% internal product libraries without guessing private filenames.
if isempty(hits)
    [linkHits,linkDetails] = search_library_link_graph( ...
        libraries,nameCandidates,preferredPatterns);
    hits = [hits; linkHits(:)];
    details.errors = [details.errors; linkDetails.errors(:)];
    details.link_records_considered = ...
        linkDetails.link_records_considered;
    details.reference_libraries_loaded = ...
        linkDetails.reference_libraries_loaded;
    details.loaded_libraries_considered = unique([ ...
        details.loaded_libraries_considered; ...
        linkDetails.libraries_considered(:)],'stable');
    if ~isempty(linkHits)
        details.method = "library-link-metadata";
    end
end

% Library-link traversal may have loaded the actual implementation library.
% Search all loaded libraries again before touching the filesystem.
if isempty(hits)
    [hits,errors,libraries] = search_loaded_libraries(nameCandidates);
    details.errors = [details.errors; errors(:)];
    details.loaded_libraries_considered = unique([ ...
        details.loaded_libraries_considered; libraries(:)],'stable');
    if ~isempty(hits)
        details.method = "loaded-library-after-link-traversal";
    end
end

% Last-resort scan. Unlike V5, this scan is stateless: every call can inspect
% the relevant candidate set and its diagnostics are not affected by an
% earlier call that exhausted a persistent index. The scan covers the whole
% installed Physical Modeling tree rather than only documentation-model
% folders under the product root.
if isempty(hits)
    [candidateFiles,candidateRoots,errors] = product_library_files();
    details.errors = [details.errors; errors(:)];
    details.file_scan_roots = candidateRoots;
    details.candidate_files_total = numel(candidateFiles);

    for fileIndex = 1:numel(candidateFiles)
        file = candidateFiles(fileIndex);
        details.files_considered = details.files_considered + 1;
        details.last_file_considered = file;
        try
            info = Simulink.MDLInfo(char(file));
            if ~is_library_file(info)
                continue
            end
            libraryName = string(info.BlockDiagramName);
            if strlength(libraryName) == 0
                continue
            end
            if ~bdIsLoaded(char(libraryName))
                load_system(char(file));
                details.loaded_files(end+1,1) = file; %#ok<AGROW>
            end

            [localHits,localErrors] = search_one_library( ...
                libraryName,nameCandidates);
            details.errors = [details.errors; localErrors(:)]; %#ok<AGROW>
            hits = [hits; localHits(:)]; %#ok<AGROW>

            if isempty(localHits)
                [linkHits,linkDetails] = search_library_link_graph( ...
                    libraryName,nameCandidates,preferredPatterns);
                hits = [hits; linkHits(:)]; %#ok<AGROW>
                details.errors = [details.errors; ...
                    linkDetails.errors(:)]; %#ok<AGROW>
                details.link_records_considered = ...
                    details.link_records_considered + ...
                    linkDetails.link_records_considered;
                details.reference_libraries_loaded = unique([ ...
                    details.reference_libraries_loaded; ...
                    linkDetails.reference_libraries_loaded(:)],'stable');
                details.loaded_libraries_considered = unique([ ...
                    details.loaded_libraries_considered; ...
                    linkDetails.libraries_considered(:)],'stable');
            end

            if ~isempty(hits)
                details.method = "product-library-file-scan";
                break
            end
        catch ME
            details.errors(end+1,1) = ...
                file + ": " + string(ME.message); %#ok<AGROW>
        end
    end
end

% A scan or link traversal can load further source libraries. Include one
% final pass before reporting failure.
if isempty(hits)
    [hits,errors,libraries] = search_loaded_libraries(nameCandidates);
    details.errors = [details.errors; errors(:)];
    details.loaded_libraries_considered = unique([ ...
        details.loaded_libraries_considered; libraries(:)],'stable');
    if ~isempty(hits)
        details.method = "loaded-library-after-file-scan";
    end
end

hits = unique(hits(strlength(hits) > 0),'stable');
details.hits = hits;
details.errors = unique(details.errors(strlength(details.errors) > 0), ...
    'stable');
details.loaded_files = unique(details.loaded_files,'stable');
details.reference_libraries_loaded = unique( ...
    details.reference_libraries_loaded,'stable');
details.loaded_libraries_considered = unique( ...
    details.loaded_libraries_considered,'stable');
details.root_libraries_loaded = unique( ...
    details.root_libraries_loaded,'stable');
if isempty(hits)
    return
end

score = zeros(size(hits));
normalizedCandidates = normalize_block_name(nameCandidates);
selectedCandidate = strings(size(hits));
for k = 1:numel(hits)
    % Candidate order is semantically significant. For example, R2025b has
    % both Controlled Reservoir (TL) and fixed Reservoir (TL); the caller
    % lists the controlled block first because R2025b requires its T_in temperature input while pressure remains parameterized.
    % Give exact leaf-name priority a dominant score before library-path hints.
    hitLeaf = normalize_block_name(path_leaf(hits(k)));
    candidateIndex = find(hitLeaf == normalizedCandidates,1,'first');
    if ~isempty(candidateIndex)
        score(k) = score(k) + ...
            1e6*(numel(normalizedCandidates)-candidateIndex+1);
        selectedCandidate(k) = nameCandidates(candidateIndex);
    end
    for p = 1:numel(preferredPatterns)
        if contains(lower(hits(k)),lower(preferredPatterns(p)))
            score(k) = score(k) + 2^(numel(preferredPatterns)-p);
        end
    end
end
[~,idx] = max(score);
details.selected_hit = hits(idx);
details.selected_name_candidate = selectedCandidate(idx);
source = resolve_library_source(hits(idx));
end

function details = new_details(nameCandidates,preferredPatterns)
details = struct;
details.name_candidates = nameCandidates;
details.preferred_patterns = preferredPatterns;
details.hits = strings(0,1);
details.errors = strings(0,1);
details.loaded_files = strings(0,1);
details.file_scan_roots = strings(0,1);
details.files_considered = 0;
details.candidate_files_total = 0;
details.last_file_considered = "";
details.method = "";
details.loaded_libraries_considered = strings(0,1);
details.link_records_considered = 0;
details.reference_libraries_loaded = strings(0,1);
details.root_libraries_loaded = strings(0,1);
details.selected_hit = "";
details.selected_name_candidate = "";
end

function [loaded,errors] = load_known_library_roots()
loaded = strings(0,1);
errors = strings(0,1);
candidates = ["fl_lib"; "sh_lib"; "fluids_lib"];
for k = 1:numel(candidates)
    library = candidates(k);
    try
        location = which(char(library));
        if isempty(location) && ~bdIsLoaded(char(library))
            continue
        end
        if ~bdIsLoaded(char(library))
            load_system(char(library));
        end
        loaded(end+1,1) = library; %#ok<AGROW>
    catch ME
        errors(end+1,1) = ...
            library + ": " + string(ME.message); %#ok<AGROW>
    end
end
loaded = unique(loaded,'stable');
errors = unique(errors(strlength(errors) > 0),'stable');
end

function [hits,errors,libraries] = search_loaded_libraries(nameCandidates)
hits = strings(0,1);
errors = strings(0,1);
libraries = strings(0,1);
try
    handles = Simulink.allBlockDiagrams('library');
    if ~isempty(handles)
        libraries = string(get_param(handles,'Name'));
        libraries = libraries(:);
    end
catch ME
    errors(end+1,1) = ...
        "Simulink.allBlockDiagrams: " + string(ME.message);
end

% Compatibility fallback for releases where allBlockDiagrams is absent or
% returns no libraries. Filter the loaded block diagrams after enumeration,
% rather than using BlockDiagramType as a find_system search criterion.
if isempty(libraries)
    try
        diagrams = string(find_system('Type','block_diagram'));
        diagrams = diagrams(:);
        for k = 1:numel(diagrams)
            try
                if strcmpi(get_param(char(diagrams(k)), ...
                        'BlockDiagramType'),'library')
                    libraries(end+1,1) = diagrams(k); %#ok<AGROW>
                end
            catch
            end
        end
    catch ME
        errors(end+1,1) = ...
            "loaded block diagrams: " + string(ME.message); %#ok<AGROW>
    end
end
libraries = prioritize_libraries( ...
    unique(libraries(strlength(libraries) > 0),'stable'),strings(0,1));
considered = strings(0,1);
for k = 1:numel(libraries)
    considered(end+1,1) = libraries(k); %#ok<AGROW>
    [found,localErrors] = search_one_library( ...
        libraries(k),nameCandidates);
    hits = [hits; found(:)]; %#ok<AGROW>
    errors = [errors; localErrors(:)]; %#ok<AGROW>
    if ~isempty(found)
        break
    end
end
libraries = considered;
hits = unique(hits,'stable');
end

function [hits,details] = search_library_link_graph(seedLibraries,nameCandidates,preferredPatterns)
hits = strings(0,1);
details = struct;
details.errors = strings(0,1);
details.link_records_considered = 0;
details.reference_libraries_loaded = strings(0,1);
details.libraries_considered = strings(0,1);

queue = prioritize_libraries(string(seedLibraries(:)),preferredPatterns);
queue = queue(strlength(queue) > 0);
visited = strings(0,1);
while ~isempty(queue)
    library = queue(1);
    queue(1) = [];
    if any(visited == library)
        continue
    end
    visited(end+1,1) = library; %#ok<AGROW>
    details.libraries_considered(end+1,1) = library; %#ok<AGROW>

    try
        % Traverse one link layer at a time so source libraries can be queued
        % explicitly and diagnostics retain the actual graph structure.
        records = libinfo_without_variant_warnings(char(library), ...
            'LookUnderMasks','all','FollowLinks','off');
        if isempty(records)
            % Some product roots expose only nested implicit links. Use the
            % documented recursive mode as a fallback for those roots.
            records = libinfo_without_variant_warnings(char(library), ...
                'LookUnderMasks','all','FollowLinks','on');
        end
    catch ME
        details.errors(end+1,1) = ...
            library + " libinfo: " + string(ME.message); %#ok<AGROW>
        continue
    end
    if isempty(records)
        [localHits,localErrors] = search_one_library( ...
            library,nameCandidates);
        hits = [hits; localHits(:)]; %#ok<AGROW>
        details.errors = [details.errors; localErrors(:)]; %#ok<AGROW>
        continue
    end
    details.link_records_considered = ...
        details.link_records_considered + numel(records);

    for recordIndex = 1:numel(records)
        record = records(recordIndex);
        reference = field_string(record,'ReferenceBlock');
        instance = field_string(record,'Block');
        sourceLibrary = field_string(record,'Library');

        if path_matches_name(reference,nameCandidates) || ...
                path_matches_name(instance,nameCandidates)
            if strlength(reference) > 0
                hits(end+1,1) = reference; %#ok<AGROW>
            elseif strlength(instance) > 0
                hits(end+1,1) = instance; %#ok<AGROW>
            end
        end

        if strlength(sourceLibrary) > 0 && ...
                ~any(visited == sourceLibrary) && ...
                ~any(queue == sourceLibrary)
            try
                if ~bdIsLoaded(char(sourceLibrary))
                    load_system(char(sourceLibrary));
                    details.reference_libraries_loaded(end+1,1) = ...
                        sourceLibrary; %#ok<AGROW>
                end
                queue = [sourceLibrary; queue]; %#ok<AGROW>
            catch ME
                details.errors(end+1,1) = ...
                    sourceLibrary + ": " + string(ME.message); %#ok<AGROW>
            end
        end
    end

    [localHits,localErrors] = search_one_library( ...
        library,nameCandidates);
    hits = [hits; localHits(:)]; %#ok<AGROW>
    details.errors = [details.errors; localErrors(:)]; %#ok<AGROW>
end
hits = unique(hits(strlength(hits) > 0),'stable');
details.errors = unique(details.errors(strlength(details.errors) > 0), ...
    'stable');
details.reference_libraries_loaded = unique( ...
    details.reference_libraries_loaded,'stable');
details.libraries_considered = unique( ...
    details.libraries_considered,'stable');
end

function records = libinfo_without_variant_warnings(varargin)
% libinfo does not expose MatchFilter. MathWorks documents these warning
% identifiers for the find_system/libinfo Variant argument transition. Keep
% suppression local and restore every prior warning state on function exit.
warningIds = [ ...
    "Simulink:Commands:FindSystemDefaultVariantsOptionWithVariantModel", ...
    "Simulink:Commands:FindSystemAllVariantsRemoval", ...
    "Simulink:Commands:FindSystemVariantsOptionRemoval"];
prior = cell(numel(warningIds),1);
for k = 1:numel(warningIds)
    prior{k} = warning('query',char(warningIds(k)));
    warning('off',char(warningIds(k)));
end
cleanup = onCleanup(@() restore_warning_states(prior)); %#ok<NASGU>
records = libinfo(varargin{:});
end

function restore_warning_states(states)
for k = 1:numel(states)
    warning(states{k});
end
end

function [hits,errors] = search_one_library(library,nameCandidates)
hits = strings(0,1);
errors = strings(0,1);
targets = normalize_block_name(nameCandidates);
blocks = strings(0,1);

% Use the legacy spellings first because the user's R2025b installation has
% already demonstrated that this exact call finds the Foundation TL blocks.
% The modern R2025a+ spellings are a separate fallback, never passed together
% with their legacy aliases.
try
    result = find_system(char(library), ...
        'LookUnderMasks','all', ...
        'FollowLinks','on', ...
        'MatchFilter',@Simulink.match.allVariants, ...
        'Type','Block');
    blocks = [blocks; string(result(:))];
catch legacyME
    try
        result = find_system(char(library), ...
            'SearchUnderMasks','all', ...
            'SearchInsideLibraryLinks','on', ...
            'MatchFilter',@Simulink.match.allVariants, ...
            'Type','Block');
        blocks = [blocks; string(result(:))];
    catch modernME
        errors(end+1,1) = library + ": " + ...
            string(legacyME.message) + " | modern fallback: " + ...
            string(modernME.message); %#ok<AGROW>
    end
end

% Also inspect the visible library layer without following links. This catches
% a block whose own path matches even when its contents cannot be traversed.
try
    result = find_system(char(library), ...
        'LookUnderMasks','all', ...
        'FollowLinks','off', ...
        'MatchFilter',@Simulink.match.allVariants, ...
        'Type','Block');
    blocks = [blocks; string(result(:))];
catch
end

blocks = unique(blocks(strlength(blocks) > 0),'stable');
if isempty(blocks)
    return
end
actualNames = get_block_parameter_strings(blocks,'Name');
maskTypes = get_block_parameter_strings(blocks,'MaskType');
normalizedNames = normalize_block_name(actualNames);
normalizedMaskTypes = normalize_block_name(maskTypes);
match = false(size(blocks));
for targetIndex = 1:numel(targets)
    match = match | normalizedNames == targets(targetIndex) | ...
        normalizedMaskTypes == targets(targetIndex);
end
hits = [hits; blocks(match)];

% A visible linked block can have a generic instance name while its canonical
% ReferenceBlock has the requested block name. Check both paths explicitly.
for blockIndex = 1:numel(blocks)
    try
        reference = string(get_param(char(blocks(blockIndex)), ...
            'ReferenceBlock'));
    catch
        reference = "";
    end
    if path_matches_name(reference,nameCandidates)
        hits(end+1,1) = reference; %#ok<AGROW>
    end
end
hits = unique(hits(strlength(hits) > 0),'stable');
end

function libraries = prioritize_libraries(libraries,preferredPatterns)
libraries = unique(libraries(strlength(libraries) > 0),'stable');
if isempty(libraries)
    return
end
score = zeros(size(libraries));
for k = 1:numel(libraries)
    name = lower(libraries(k));
    if any(name == ["fl_lib","sh_lib","fluids_lib"])
        score(k) = score(k) + 1024;
    end
    location = string(which(char(libraries(k))));
    normalizedLocation = normalize_path_text(location);
    if contains(normalizedLocation,"/toolbox/physmod/")
        score(k) = score(k) + 512;
    end
    for p = 1:numel(preferredPatterns)
        if contains(name,lower(preferredPatterns(p))) || ...
                contains(normalizedLocation, ...
                normalize_path_text(preferredPatterns(p)))
            score(k) = score(k) + 2^(min(8,numel(preferredPatterns)-p+1));
        end
    end
end
[~,order] = sort(score,'descend');
libraries = libraries(order);
end

function values = get_block_parameter_strings(blocks,parameter)
values = strings(size(blocks));
for k = 1:numel(blocks)
    try
        values(k) = string(get_param(char(blocks(k)),parameter));
    catch
        values(k) = "";
    end
end
end

function [files,roots,errors] = product_library_files()
files = strings(0,1);
roots = strings(0,1);
errors = strings(0,1);

% The product's public roots can live in different subtrees across releases.
% Always include the entire installed Physical Modeling tree as the final
% trusted boundary; candidates are still filtered to block-diagram files and
% verified with Simulink.MDLInfo before loading.
rootLibraries = ["sh_lib"; "fluids_lib"; "fl_lib"];
for k = 1:numel(rootLibraries)
    location = string(which(char(rootLibraries(k))));
    if strlength(location) == 0
        continue
    end
    folder = string(fileparts(char(location)));
    roots(end+1,1) = folder; %#ok<AGROW>
    roots(end+1,1) = string(fileparts(char(folder))); %#ok<AGROW>
end
roots = [roots; ...
    string(fullfile(matlabroot,'toolbox','physmod'))];
roots = unique(roots(strlength(roots) > 0),'stable');
roots = roots(isfolder(roots));

for k = 1:numel(roots)
    try
        extensions = {'*.slx','*.mdl','*.slxp'};
        for extensionIndex = 1:numel(extensions)
            entries = dir(fullfile(char(roots(k)),'**', ...
                extensions{extensionIndex}));
            for n = 1:numel(entries)
                files(end+1,1) = string(fullfile( ...
                    entries(n).folder,entries(n).name)); %#ok<AGROW>
            end
        end
    catch ME
        errors(end+1,1) = ...
            roots(k) + ": " + string(ME.message); %#ok<AGROW>
    end
end
files = unique(files,'stable');

% Source libraries before examples and documentation models. Do not exclude
% opaque filenames; ranking only affects order, not eligibility.
if ~isempty(files)
    lowerFiles = lower(replace(files,'\','/'));
    priority = ...
        128*double(contains(lowerFiles,'/library/')) + ...
        64*double(contains(lowerFiles,'/libraries/')) + ...
        32*double(contains(lowerFiles,'thermal')) + ...
        16*double(contains(lowerFiles,'liquid')) + ...
        8*double(contains(lowerFiles,'actuat')) + ...
        4*double(contains(lowerFiles,'valve')) + ...
        2*double(contains(lowerFiles,'hydraul')) + ...
        double(contains(lowerFiles,'lib')) - ...
        64*double(contains(lowerFiles,'documentation_models')) - ...
        32*double(contains(lowerFiles,'/examples/')) - ...
        16*double(contains(lowerFiles,'/demos/'));
    [~,order] = sort(priority,'descend');
    files = files(order);
end
end

function tf = is_library_file(info)
tf = false;
try
    value = info.IsLibrary;
    if islogical(value) || isnumeric(value)
        tf = all(value(:) ~= 0);
    else
        tf = any(strcmpi(string(value),["true","on","library"]));
    end
    return
catch
end
try
    tf = strcmpi(string(info.BlockDiagramType),'library');
catch
end
tf = logical(tf);
end

function source = resolve_library_source(candidate)
source = string(candidate);
try
    reference = string(get_param(char(candidate),'ReferenceBlock'));
    if strlength(reference) > 0
        handle = getSimulinkBlockHandle(char(reference),true);
        if handle ~= -1
            source = reference;
            return
        end
    end
catch
end
try
    handle = getSimulinkBlockHandle(char(candidate),true);
    if handle == -1
        source = "";
    end
catch
    % Keep the candidate. add_block will report a precise error if a link
    % record exposes a valid source path that cannot be preloaded here.
end
end

function tf = path_matches_name(path,nameCandidates)
tf = false;
path = string(path);
if strlength(path) == 0
    return
end
leaf = path_leaf(path);
normalizedLeaf = normalize_block_name(leaf);
targets = normalize_block_name(nameCandidates);
for k = 1:numel(targets)
    if normalizedLeaf == targets(k)
        tf = true;
        return
    end
end

% When the path cannot be split reliably, compare the normalized final text.
normalizedPath = normalize_path_text(path);
for k = 1:numel(targets)
    if endsWith(normalizedPath,"/" + targets(k)) || ...
            normalizedPath == targets(k)
        tf = true;
        return
    end
end
end

function leaf = path_leaf(path)
text = char(string(path));
placeholder = char(30);
text = strrep(text,'//',placeholder);
separator = find(text == '/',1,'last');
if isempty(separator)
    leafText = text;
else
    leafText = text(separator+1:end);
end
leafText = strrep(leafText,placeholder,'/');
leaf = string(leafText);
end

function value = field_string(record,fieldName)
value = "";
try
    if isfield(record,fieldName)
        value = string(record.(fieldName));
    end
catch
end
end

function text = normalize_block_name(text)
text = lower(string(text));
text = regexprep(text,'\s+',' ');
text = strtrim(text);
end

function text = normalize_path_text(text)
text = lower(string(text));
text = replace(text,'\','/');
text = regexprep(text,'\s+',' ');
text = strtrim(text);
end
