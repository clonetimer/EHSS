function report = run_ehss_r2025b_component_smoke_tests_d5(outputDir,strictMode)
%RUN_EHSS_R2025B_COMPONENT_SMOKE_TESTS_D5 Explicit V17/D5 entry point.
% Revision: R2025b-contract-v17-smoke-d5
if nargin < 1 || isempty(outputDir)
    sourceDir = fileparts(mfilename('fullpath'));
    outputDir = fullfile(sourceDir,'generated_models_complete', ...
        'r2025b_component_smoke_d5');
end
if nargin < 2 || isempty(strictMode)
    strictMode = false;
end
report = run_ehss_r2025b_component_smoke_tests(outputDir,strictMode);
end
