function report = self_test_ehss_tl_property_tables()
%SELF_TEST_EHSS_TL_PROPERTY_TABLES Positive and negative V17 guard tests.
% Revision: R2025b-contract-v17

P = ehss_simscape_tl_parameters();
positive = ehss_validate_tl_property_tables(P);
negativeRejected = false;
negativeIdentifier = '';
Pbad = P;
Pbad.tl.fluid.specific_internal_energy_J_kg = ...
    Pbad.tl.fluid.specific_internal_energy_J_kg(:,1:end-1);
try
    ehss_validate_tl_property_tables(Pbad);
catch ME
    negativeIdentifier = ME.identifier;
    negativeRejected = strcmp(ME.identifier,'ehss:TLTableShapeMismatch');
end
report = struct();
report.revision = 'R2025b-contract-v17';
report.positive_case_passed = positive.passed;
report.negative_case_rejected = negativeRejected;
report.negative_identifier = negativeIdentifier;
report.passed = report.positive_case_passed && report.negative_case_rejected;
if ~report.passed
    error('ehss:TLTableValidatorSelfTestFailed', ...
        ['TL table validator self-test failed. positive=%d negative=%d ' ...
         'identifier=%s'],report.positive_case_passed, ...
        report.negative_case_rejected,report.negative_identifier);
end
fprintf('V17 TL property-table guard self-test: PASS\n');
end
