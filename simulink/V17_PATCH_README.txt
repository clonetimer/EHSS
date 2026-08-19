EHSS R2025b parameterization-specific TL table patch V17
Revision: R2025b-contract-v17

Why V17 exists
--------------
D4 produced the first valid Simscape compile evidence:
- tl_base_default: PASS
- convective_heat_transfer: PASS
- eight hydraulic cases: blocked by one shared TL Settings table-size error

V16 selected:
- rho_parameterization_2D = foundation.enum.rho_parameterization_2D.rho_table
- u_parameterization_2D   = foundation.enum.u_parameterization_2D.u

In R2025b those selections activate rho_TLU_2 and u_TLU_2. V16 wrote the
custom 8-by-7 tables to rho_TLU and u_TLU instead, so the active fields kept
the library's default 11-by-12 values. Simscape correctly rejected the
11-by-12 u(T,p) table against the custom 8-point temperature and 7-point
pressure grids.

V17 correction
--------------
- Writes density to rho_TLU_2.
- Writes specific internal energy to u_TLU_2.
- Keeps viscosity in nu_TLU and conductivity in k_TLU.
- Updates the exact component contract to require rho_TLU_2/u_TLU_2.
- Validates before mutation and before model creation:
  * temperature grid: increasing M-by-1 column vector
  * pressure grid: increasing 1-by-N row vector
  * density/internal-energy/viscosity/conductivity: M-by-N
  * all values finite; positive-only properties strictly positive
- Adds a positive/negative validator self-test.
- D5 retains D4's non-degenerate networks, stable model lifecycle, pre-update
  snapshots, and complete exception cause chains.

Installation
------------
1. Extract the flat patch to a temporary folder.
2. In MATLAB:

   cd('D:\Project\ehss_v17_patch');
   installReport = install_ehss_v17_patch( ...
       'D:\Project\ehss_simulink_package');

The installer verifies revisions/path resolution and runs the TL table guard
self-test. Expected console evidence includes:

   V17 TL property-table guard self-test: PASS
   油液表维度门禁：PASS

Required local evidence order
-----------------------------
1. Environment/revision:

   cd('D:\Project\ehss_simulink_package');
   clear functions
   rehash toolboxcache
   report = check_simscape_fluids_environment;
   report.detector_revision
   report.resolver_revision
   report.environment_ready

2. D5 aggregate compile tests:

   outDir = fullfile(pwd,'generated_models_complete', ...
       'r2025b_component_smoke_d5');
   smokeReport = run_ehss_r2025b_component_smoke_tests_d5( ...
       outDir,false);
   smokeReport.pass_count
   smokeReport.fail_count
   smokeReport.passed

3. Only after reviewing D5, build the full model:

   outDir = fullfile(pwd,'generated_models_complete', ...
       'simscape_fluids_models');
   modelFile = build_simscape_fluids_tl_model(outDir);

Evidence interpretation
-----------------------
- tl_base_default must remain PASS.
- tl_base_exact is the direct V17 acceptance gate.
- If tl_base_exact passes, any remaining failure belongs to the named component
  or its isolated harness rather than to the shared custom fluid tables.
- A 10 PASS / 0 FAIL D5 result permits full-model compilation, but does not by
  itself prove complete scenario simulation or numerical validity.

No local MATLAB claim
---------------------
The package was statically audited and archive/checksum integrity was tested in
an environment without MATLAB. R2025b compile/simulation evidence remains the
user-side gate.
