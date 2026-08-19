function ehss_nonlinear_cylinder_diag_sfun(block)
%EHSS_NONLINEAR_CYLINDER_DIAG_SFUN Stateless cylinder diagnostic block.
setup(block);
end

function setup(block)
block.NumDialogPrms = 1;
block.DialogPrmsTunable = {'Nontunable'};
block.NumInputPorts = 1;
block.NumOutputPorts = 1;
block.NumContStates = 0;

block.SetPreCompInpPortInfoToDynamic;
block.InputPort(1).Dimensions = 8;
block.InputPort(1).DatatypeID = 0;
block.InputPort(1).Complexity = 'Real';
block.InputPort(1).DirectFeedthrough = true;
block.InputPort(1).SamplingMode = 'Sample';

block.SetPreCompOutPortInfoToDynamic;
block.OutputPort(1).Dimensions = 8;
block.OutputPort(1).DatatypeID = 0;
block.OutputPort(1).Complexity = 'Real';
block.OutputPort(1).SamplingMode = 'Sample';

block.SampleTimes = [-1 0];
block.SimStateCompliance = 'DefaultSimState';
block.SupportsMultipleExecInstances = true;
block.RegBlockMethod('Outputs', @outputs);
block.RegBlockMethod('Terminate', @terminate);
end

function outputs(block)
P = block.DialogPrm(1).Data;
z = block.InputPort(1).Data;
[~, diagnostic] = ehss_nonlinear_cylinder_core(z(1:4), z(5:8), P);
block.OutputPort(1).Data = diagnostic;
end

function terminate(~)
end
