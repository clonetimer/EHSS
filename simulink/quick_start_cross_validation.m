% QUICK_START_CROSS_VALIDATION Build all models and run NL-vs-TL comparison.
thisFile = mfilename('fullpath');
thisDir = fileparts(thisFile);
addpath(thisDir);
rootOut = fullfile(thisDir,'generated_models_complete');
outputs = build_complete_ehss_package(rootOut); %#ok<NASGU>
results = run_ehss_cross_validation(rootOut); %#ok<NASGU>
