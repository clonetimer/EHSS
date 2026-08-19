function ehss_apply_r2025b_exact_config(role,block,varargin)
% Revision: R2025b-contract-v17
%EHSS_APPLY_R2025B_EXACT_CONFIG Configure one EHSS block by exact mask names.
%   This function deliberately does not inspect localized prompts or perform
%   semantic/fuzzy matching. It implements the protocol captured from
%   MATLAB R2025b on 2026-07-31.

role = lower(string(role));
block = char(block);
switch role
    case "tl_settings"
        validate_model_tl_tables(block);
        set_enum_exact(block,'table_dimensions', ...
            'foundation.enum.table_dimensions_TL.two_dimensional');
        set_enum_exact(block,'rho_parameterization_2D', ...
            'foundation.enum.rho_parameterization_2D.rho_table');
        set_enum_exact(block,'u_parameterization_2D', ...
            'foundation.enum.u_parameterization_2D.u');
        set_value_exact(block,'T_TLU','P.tl.fluid.temperature_K','K');
        set_value_exact(block,'p_TLU','P.tl.fluid.pressure_Pa','Pa');
        set_value_exact(block,'rho_TLU_2','P.tl.fluid.density_kg_m3','kg/m^3');
        set_value_exact(block,'u_TLU_2', ...
            'P.tl.fluid.specific_internal_energy_J_kg','m^2/s^2');
        set_value_exact(block,'nu_TLU', ...
            'P.tl.fluid.kinematic_viscosity_m2_s','m^2/s');
        set_value_exact(block,'k_TLU', ...
            'P.tl.fluid.thermal_conductivity_W_mK','W/(K*m)');
        set_value_exact(block,'p_atm','P.supply.tank_pressure','Pa');
        set_enum_exact(block,'pT_region_flag', ...
            'foundation.enum.pT_region_TL.min_max');
        set_value_exact(block,'T_min','P.tl.fluid.temperature_K(1)','K');
        set_value_exact(block,'T_max','P.tl.fluid.temperature_K(end)','K');
        set_value_exact(block,'p_min','P.tl.fluid.pressure_Pa(1)','Pa');
        set_value_exact(block,'p_max','P.tl.fluid.pressure_Pa(end)','Pa');
        set_enum_exact(block,'properties_range_check', ...
            'simscape.enum.assert.action.warn');

    case "reservoir"
        set_enum_exact(block,'pressure_spec', ...
            'foundation.enum.pressure_spec.specified');
        set_value_exact(block,'reservoir_pressure', ...
            'P.supply.tank_pressure','Pa');
        set_value_exact(block,'area','P.tl.pipe.area','m^2');

    case "pressure_source"
        set_enum_exact(block,'source_type', ...
            'foundation.enum.constant_controlled.controlled');
        set_enum_exact(block,'power_spec', ...
            'foundation.enum.power_spec.isentropic');
        set_value_exact(block,'area','P.tl.pipe.area','m^2');

    case "pipe"
        if numel(varargin) < 2
            error('ehss:ExactConfigArguments', ...
                'Pipe configuration requires length and initial-pressure expressions.');
        end
        lengthExpression = char(varargin{1});
        pressureExpression = char(varargin{2});
        set_enum_exact(block,'dynamic_compressibility','true');
        set_enum_exact(block,'inertia','true');
        set_value_exact(block,'length',lengthExpression,'m');
        set_value_exact(block,'area','P.tl.pipe.area','m^2');
        set_value_exact(block,'Dh','P.tl.pipe.diameter','m');
        set_value_exact(block,'roughness','P.tl.pipe.roughness','m');
        set_value_exact(block,'p0',pressureExpression,'Pa');
        set_value_exact(block,'T0','P.tl.actuator.initial_temperature','K');
        set_value_exact(block,'mdot0','0','kg/s');

    case "temperature_source"
        set_value_exact(block,'temperature','P.tl.pipe.wall_temperature','K');

    case "heat_transfer"
        set_enum_exact(block,'thermal_type', ...
            'foundation.enum.constant_variable.constant');
        set_value_exact(block,'area','P.tl.actuator.heat_transfer_area','m^2');
        set_value_exact(block,'heat_tr_coeff', ...
            'P.tl.actuator.heat_transfer_coefficient','W/(K*m^2)');

    case "directional_valve"
        set_enum_exact(block,'open_orifices_pos', ...
            ['fluids.thermal_liquid.valves.directional_control_valves.' ...
             'enum.OpenOrifices4WayPosNeg.PA_BT']);
        set_enum_exact(block,'open_orifices_neu', ...
            ['fluids.thermal_liquid.valves.directional_control_valves.' ...
             'enum.OpenOrifices4WayNeu.all_closed']);
        set_enum_exact(block,'open_orifices_neg', ...
            ['fluids.thermal_liquid.valves.directional_control_valves.' ...
             'enum.OpenOrifices4WayPosNeg.PB_AT']);
        set_enum_exact(block,'area_spec', ...
            ['fluids.thermal_liquid.valves.directional_control_valves.' ...
             'enum.area_spec.identical']);
        set_enum_exact(block,'valve_spec', ...
            ['fluids.thermal_liquid.valves.directional_control_valves.' ...
             'enum.ValveSpec.Linear']);
        set_value_exact(block,'del_S_max','P.valve.max_spool','m');
        set_value_exact(block,'area_max','P.tl.valve.max_orifice_area','m^2');
        set_value_exact(block,'area_leak','P.tl.valve.leakage_area','m^2');
        set_value_exact(block,'area','P.tl.pipe.area','m^2');
        set_value_exact(block,'Cd','P.valve.Cd','1');
        set_value_exact(block,'Re_c','P.tl.valve.critical_reynolds','1');
        set_value_exact(block,'smoothing_factor', ...
            'P.tl.valve.smoothing_factor','1');
        set_enum_exact(block,'pressure_recovery','false');

    case "actuator"
        set_enum_exact(block,'single_fluid','true');
        set_enum_exact(block,'mech_orientation', ...
            'foundation.enum.MechOrientationTranslational.Positive');
        set_value_exact(block,'piston_area_A','P.cylinder.A','m^2');
        set_value_exact(block,'piston_area_B','P.cylinder.A','m^2');
        set_value_exact(block,'stroke','P.tl.actuator.stroke','m');
        set_value_exact(block,'dead_volume_A','P.tl.actuator.dead_volume_A','m^3');
        set_value_exact(block,'dead_volume_B','P.tl.actuator.dead_volume_B','m^3');
        set_enum_exact(block,'environment_spec', ...
            'foundation.enum.pressure_spec.specified');
        set_value_exact(block,'environment_pressure', ...
            'P.supply.tank_pressure','Pa');
        set_enum_exact(block,'hardstop_model','simscape.enum.hardstop.smooth');
        set_value_exact(block,'stiff_coeff','P.cylinder.stop_stiffness','N/m');
        set_value_exact(block,'damping_coeff','P.cylinder.stop_damping','N*s/m');
        set_value_exact(block,'transition', ...
            'P.tl.actuator.hard_stop_transition','m');
        set_enum_exact(block,'cushion_A_spec','true');
        set_enum_exact(block,'cushion_B_spec','true');
        set_value_exact(block,'length_plunger_A', ...
            'P.tl.actuator.cushion_length','m');
        set_value_exact(block,'length_plunger_B', ...
            'P.tl.actuator.cushion_length','m');
        set_enum_exact(block,'friction_spec','true');
        set_value_exact(block,'preload_force','P.tl.actuator.preload_force','N');
        set_value_exact(block,'Coulomb_coeff', ...
            'P.tl.actuator.coulomb_pressure_coefficient','N/Pa');
        set_value_exact(block,'breakaway_Coulomb_ratio', ...
            'P.tl.actuator.breakaway_to_coulomb_ratio','1');
        set_value_exact(block,'breakaway_velocity', ...
            'P.tl.actuator.breakaway_velocity','m/s');
        set_value_exact(block,'viscous_coeff', ...
            'P.tl.actuator.viscous_coefficient','N*s/m');
        set_enum_exact(block,'displacement_spec', ...
            'foundation.enum.DisplacementSpec.Calculate');
        set_value_exact(block,'x0','P.tl.actuator.initial_position_from_A','m');
        set_enum_exact(block,'dynamic_compressibility','true');
        set_value_exact(block,'p0_A','P.tl.actuator.initial_pressure_A','Pa');
        set_value_exact(block,'p0_B','P.tl.actuator.initial_pressure_B','Pa');
        set_value_exact(block,'T0_A','P.tl.actuator.initial_temperature','K');
        set_value_exact(block,'T0_B','P.tl.actuator.initial_temperature','K');

    case "pressure_temperature_sensor"
        set_enum_exact(block,'reference', ...
            'foundation.enum.MeasurementReference.absolute');
        set_enum_exact(block,'pressure','true');
        set_enum_exact(block,'pressure_spec', ...
            'foundation.enum.PressureMeasementSpec.Absolute');
        set_enum_exact(block,'temperature','true');

    case "check_valve"
        set_enum_exact(block,'opening_spec', ...
            'fluids.thermal_liquid.valves.enum.PressureOpeningSpec.Linear');
        set_enum_exact(block,'pressure_spec', ...
            ['fluids.thermal_liquid.valves.enum.' ...
             'PressureControlSpec.PressureDifferential']);
        set_value_exact(block,'p_crack_differential', ...
            'P.tl.makeup.cracking_pressure','Pa');
        set_value_exact(block,'press_max_differential', ...
            'P.tl.makeup.full_open_pressure','Pa');
        set_value_exact(block,'area_max', ...
            'P.tl.makeup.maximum_opening_area','m^2');
        set_value_exact(block,'area_leak','P.tl.makeup.leakage_area','m^2');
        set_value_exact(block,'area','P.tl.pipe.area','m^2');
        set_value_exact(block,'Cd','P.valve.Cd','1');
        set_value_exact(block,'Re_c','P.tl.valve.critical_reynolds','1');
        set_value_exact(block,'smoothing_factor', ...
            'P.tl.valve.smoothing_factor','1');
        set_enum_exact(block,'pressure_recovery','false');
        set_enum_exact(block,'opening_dynamics','false');

    case "relief_valve"
        set_enum_exact(block,'set_pressure_spec', ...
            'foundation.enum.constant_controlled.constant');
        set_enum_exact(block,'opening_spec', ...
            'fluids.thermal_liquid.valves.enum.PressureOpeningSpec.Linear');
        set_enum_exact(block,'pressure_spec', ...
            'fluids.thermal_liquid.valves.enum.PressureControlSpec.PressureA');
        set_value_exact(block,'p_set_gauge', ...
            'P.tl.relief.cracking_pressure','Pa');
        set_value_exact(block,'p_range', ...
            'P.tl.relief.pressure_regulation_range','Pa');
        set_value_exact(block,'area_max', ...
            'P.tl.relief.maximum_opening_area','m^2');
        set_value_exact(block,'area_leak','P.tl.relief.leakage_area','m^2');
        set_value_exact(block,'area','P.tl.pipe.area','m^2');
        set_value_exact(block,'Cd','P.valve.Cd','1');
        set_value_exact(block,'Re_c','P.tl.valve.critical_reynolds','1');
        set_value_exact(block,'smoothing_factor', ...
            'P.tl.valve.smoothing_factor','1');
        set_enum_exact(block,'pressure_recovery','false');
        set_enum_exact(block,'opening_dynamics','false');

    case "mass"
        set_value_exact(block,'mass','P.cylinder.mass','kg');
        set_enum_exact(block,'num_ports','foundation.enum.numPorts2.one');

    case "motion_sensor"
        set_enum_exact(block,'reference', ...
            'foundation.enum.MeasurementReference.difference');
        set_enum_exact(block,'acceleration_port','false');
        set_enum_exact(block,'velocity_port','true');
        set_enum_exact(block,'position_port','true');
        set_value_exact(block,'offset','0','m');

    case "converter"
        if isempty(varargin)
            error('ehss:ExactConfigArguments', ...
                'Converter configuration requires a unit string.');
        end
        unit = char(varargin{1});
        assert_parameter(block,'Unit');
        set_param(block,'Unit',unit);

    otherwise
        error('ehss:UnknownExactConfigurationRole', ...
            'Unknown R2025b exact configuration role: %s',char(role));
end
end


function validate_model_tl_tables(block)
mdl = bdroot(block);
try
    workspace = get_param(mdl,'ModelWorkspace');
    P = evalin(workspace,'P');
catch ME
    error('ehss:TLTableWorkspaceUnavailable', ...
        ['Cannot read model-workspace variable P while configuring %s. ' ...
         'The exact TL table protocol cannot be validated. Cause: %s'], ...
        block,ME.message);
end
report = ehss_validate_tl_property_tables(P);
if ~report.passed
    error('ehss:TLTableShapeMismatch', ...
        'Thermal Liquid property-table validation failed for %s.',block);
end
end

function set_enum_exact(block,name,value)
assert_parameter(block,name);
mask = Simulink.Mask.get(block);
if isempty(mask)
    error('ehss:MissingMask','Block has no mask: %s',block);
end
params = mask.Parameters;
idx = find(strcmp(string({params.Name}),string(name)),1);
if isempty(idx)
    error('ehss:ExactParameterNotFound', ...
        'Exact mask parameter %s not found in %s.',name,block);
end
options = string(params(idx).TypeOptions);
if ~isempty(options) && ~any(strcmp(options,string(value)))
    error('ehss:ExactEnumOptionNotFound', ...
        ['Exact enum option not available in %s/%s. Requested: %s. ' ...
         'Available: %s'],block,name,value,char(strjoin(options,' | ')));
end
set_param(block,name,value);
end

function set_value_exact(block,name,value,unit)
assert_parameter(block,name);
set_param(block,name,value);
if nargin >= 4 && ~isempty(unit) && ~strcmp(unit,'1')
    unitName = [name '_unit'];
    assert_parameter(block,unitName);
    set_param(block,unitName,unit);
end
end

function assert_parameter(block,name)
dialog = get_param(block,'DialogParameters');
if ~isstruct(dialog) || ~isfield(dialog,name)
    available = "";
    if isstruct(dialog)
        available = strjoin(string(fieldnames(dialog)),', ');
    end
    error('ehss:ExactParameterNotFound', ...
        ['Exact R2025b parameter %s not found in %s. Available: %s. ' ...
         'Do not fall back to localized prompt matching.'], ...
        name,block,char(available));
end
end
