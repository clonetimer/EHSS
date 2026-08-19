function outputs = build_complete_ehss_package(rootOutputDir)
%BUILD_COMPLETE_EHSS_PACKAGE Build linear, reduced nonlinear, and TL models.

if nargin < 1 || isempty(rootOutputDir)
    rootOutputDir = fullfile(pwd,'generated_models_complete');
end
linearDir = fullfile(rootOutputDir,'linear_models');
nonlinearDir = fullfile(rootOutputDir,'nonlinear_models');
tlDir = fullfile(rootOutputDir,'simscape_fluids_models');
outputs.linear = build_all_ehss_models(linearDir);
outputs.nonlinear = build_nonlinear_ehss_models(nonlinearDir);
outputs.simscape_fluids = {};
outputs.simscape_environment = check_simscape_fluids_environment(false);
if outputs.simscape_environment.ready
    try
        outputs.simscape_fluids = {build_simscape_fluids_tl_model(tlDir)};
    catch ME
        warning('ehss:SimscapeFluidsBuildSkipped', ...
            ['Linear and reduced nonlinear models were generated, but the ' ...
             'Thermal Liquid model failed: %s'],ME.message);
        outputs.simscape_error = ME;
    end
else
    warning('ehss:SimscapeFluidsUnavailable', ...
        ['Linear and reduced nonlinear models were generated. Install or ' ...
         'enable Simscape and Simscape Fluids to generate the Thermal ' ...
         'Liquid model.']);
end
end
