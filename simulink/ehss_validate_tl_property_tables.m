function report = ehss_validate_tl_property_tables(inputValue)
%EHSS_VALIDATE_TL_PROPERTY_TABLES Validate custom Thermal Liquid grids/tables.
% Revision: R2025b-contract-v17
%   REPORT = EHSS_VALIDATE_TL_PROPERTY_TABLES(P) accepts the full EHSS
%   parameter structure or P.tl.fluid. It enforces the R2025b two-dimensional
%   Thermal Liquid Settings contract before block mutation:
%     - temperature grid is an increasing M-by-1 column vector;
%     - pressure grid is an increasing 1-by-N row vector;
%     - density, internal energy, viscosity, and conductivity are M-by-N;
%     - all required values are finite; positive-only properties are > 0.

revision = 'R2025b-contract-v17';
fluid = resolve_fluid_struct(inputValue);
issues = strings(0,1);

required = { ...
    'temperature_K', ...
    'pressure_Pa', ...
    'density_kg_m3', ...
    'specific_internal_energy_J_kg', ...
    'kinematic_viscosity_m2_s', ...
    'thermal_conductivity_W_mK'};
for k = 1:numel(required)
    if ~isfield(fluid,required{k})
        issues(end+1,1) = "missing field: " + required{k}; %#ok<AGROW>
    end
end
if ~isempty(issues)
    report = finish_report(revision,0,0,issues);
    throw_if_failed(report);
    return
end

T = fluid.temperature_K;
p = fluid.pressure_Pa;
if ~isnumeric(T) || ~isreal(T) || ~isvector(T)
    issues(end+1,1) = "temperature_K must be a real numeric vector"; %#ok<AGROW>
elseif ~iscolumn(T)
    issues(end+1,1) = "temperature_K must be an M-by-1 column vector; actual=" + size_text(T); %#ok<AGROW>
end
if ~isnumeric(p) || ~isreal(p) || ~isvector(p)
    issues(end+1,1) = "pressure_Pa must be a real numeric vector"; %#ok<AGROW>
elseif ~isrow(p)
    issues(end+1,1) = "pressure_Pa must be a 1-by-N row vector; actual=" + size_text(p); %#ok<AGROW>
end

nT = numel(T);
nP = numel(p);
if nT < 2
    issues(end+1,1) = "temperature_K requires at least two points"; %#ok<AGROW>
end
if nP < 2
    issues(end+1,1) = "pressure_Pa requires at least two points"; %#ok<AGROW>
end
if isnumeric(T)
    if any(~isfinite(T(:)))
        issues(end+1,1) = "temperature_K contains NaN or Inf"; %#ok<AGROW>
    end
    if any(T(:) <= 0)
        issues(end+1,1) = "temperature_K must be strictly positive in kelvin"; %#ok<AGROW>
    end
    if numel(T) >= 2 && any(diff(T(:)) <= 0)
        issues(end+1,1) = "temperature_K must be strictly increasing"; %#ok<AGROW>
    end
end
if isnumeric(p)
    if any(~isfinite(p(:)))
        issues(end+1,1) = "pressure_Pa contains NaN or Inf"; %#ok<AGROW>
    end
    if any(p(:) <= 0)
        issues(end+1,1) = "pressure_Pa must be strictly positive"; %#ok<AGROW>
    end
    if numel(p) >= 2 && any(diff(p(:)) <= 0)
        issues(end+1,1) = "pressure_Pa must be strictly increasing"; %#ok<AGROW>
    end
end

expected = [nT nP];
checks = { ...
    'density_kg_m3',true; ...
    'specific_internal_energy_J_kg',false; ...
    'kinematic_viscosity_m2_s',true; ...
    'thermal_conductivity_W_mK',true};
for k = 1:size(checks,1)
    name = checks{k,1};
    positiveOnly = checks{k,2};
    value = fluid.(name);
    if ~isnumeric(value) || ~isreal(value)
        issues(end+1,1) = string(name) + " must be a real numeric matrix"; %#ok<AGROW>
        continue
    end
    if ~isequal(size(value),expected)
        issues(end+1,1) = string(name) + " must be " + ...
            sprintf('%d-by-%d',nT,nP) + "; actual=" + size_text(value); %#ok<AGROW>
    end
    if any(~isfinite(value(:)))
        issues(end+1,1) = string(name) + " contains NaN or Inf"; %#ok<AGROW>
    end
    if positiveOnly && any(value(:) <= 0)
        issues(end+1,1) = string(name) + " must be strictly positive"; %#ok<AGROW>
    end
end

report = finish_report(revision,nT,nP,issues);
throw_if_failed(report);
end

function fluid = resolve_fluid_struct(inputValue)
if ~isstruct(inputValue)
    error('ehss:TLTableValidationInput', ...
        'Expected the EHSS parameter struct P or the P.tl.fluid struct.');
end
if isfield(inputValue,'tl') && isstruct(inputValue.tl) && ...
        isfield(inputValue.tl,'fluid') && isstruct(inputValue.tl.fluid)
    fluid = inputValue.tl.fluid;
else
    fluid = inputValue;
end
end

function report = finish_report(revision,nT,nP,issues)
report = struct();
report.revision = revision;
report.temperature_count = nT;
report.pressure_count = nP;
report.expected_table_size = [nT nP];
report.issues = issues;
report.passed = isempty(issues);
end

function throw_if_failed(report)
if report.passed
    return
end
error('ehss:TLTableShapeMismatch', ...
    ['Custom Thermal Liquid table contract failed with %d issue(s). ' ...
     'Expected table size: %d-by-%d.\n%s'], ...
    numel(report.issues),report.temperature_count,report.pressure_count, ...
    char(strjoin(report.issues,newline)));
end

function text = size_text(value)
d = size(value);
text = strjoin(string(d),'x');
end
