function ehss_nonlinear_cylinder_sfun(block)
%EHSS_NONLINEAR_CYLINDER_SFUN Level-2 MATLAB S-function for cylinder states.
setup(block);
end

function setup(block)
block.NumDialogPrms = 1;
block.DialogPrmsTunable = {'Nontunable'};
block.NumInputPorts = 1;
block.NumOutputPorts = 1;
block.NumContStates = 4;

block.SetPreCompInpPortInfoToDynamic;
block.InputPort(1).Dimensions = 4;
block.InputPort(1).DatatypeID = 0;
block.InputPort(1).Complexity = 'Real';
block.InputPort(1).DirectFeedthrough = false;
block.InputPort(1).SamplingMode = 'Sample';

block.SetPreCompOutPortInfoToDynamic;
block.OutputPort(1).Dimensions = 4;
block.OutputPort(1).DatatypeID = 0;
block.OutputPort(1).Complexity = 'Real';
block.OutputPort(1).SamplingMode = 'Sample';

block.SampleTimes = [0 0];
block.SimStateCompliance = 'DefaultSimState';
block.SupportsMultipleExecInstances = true;
block.RegBlockMethod('InitializeConditions', @initialize_conditions);
block.RegBlockMethod('Outputs', @outputs);
block.RegBlockMethod('Derivatives', @derivatives);
block.RegBlockMethod('Terminate', @terminate);
end

function initialize_conditions(block)
P = block.DialogPrm(1).Data;
block.ContStates.Data = P.cylinder.initial(:);
end

function outputs(block)
block.OutputPort(1).Data = block.ContStates.Data;
end

function derivatives(block)
P = block.DialogPrm(1).Data;
x = block.ContStates.Data;
u = block.InputPort(1).Data;
dx = ehss_nonlinear_cylinder_core(x, u, P);
block.Derivatives.Data = dx;
end

function terminate(~)
end
