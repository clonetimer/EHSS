% QUICK_START Build all available Chinese-labeled EHSS model families.
thisFile = mfilename('fullpath');
thisDir = fileparts(thisFile);
addpath(thisDir);
rootOut = fullfile(thisDir,'generated_models_complete');
outputs = build_complete_ehss_package(rootOut);
if ~isempty(outputs.simscape_fluids)
    open_system(outputs.simscape_fluids{1});
else
    addpath(fullfile(rootOut,'nonlinear_models'));
    open_system(outputs.nonlinear{1});
end
fprintf('\n运行 quick_start_cross_validation 可执行降阶非线性与 Thermal Liquid 交叉验证。\n');
