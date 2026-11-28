# R1 E7 — prospective physical rig / field shadow trial

Status: BLOCKED_EXTERNAL_EVIDENCE. R1 §3 requires an actual rig/site, current engineering procedure, shadow operation, independent human review, real missed/false alarms, work time, measurement/downtime costs, and supervisor/engineer acceptance. E1–E6 are exploratory historical/simulated comparisons. Offline archive replay cannot satisfy E7. Do not use on flight-safety or command/control paths.

## Freeze before acquiring/inspecting new outcomes

- Site/rig and actual equipment IDs, source permission and observation channel dictionary (units, timestamps, sample clock provenance, availability), approved operating modes and safety limits. Define who is the independent truth custodian and who is the site acceptance engineer; record the approval reference. Neither candidate nor baseline can issue commands or trigger tests.
- Choose one specific task and event/negative interval roster; record eligible events/exclusion policy, normal and fault adjudication procedure, event matching window, alarm merge and persistence rules, chronological train/CAL/holdout intervals with embargo, whole equipment/session IDs, model and preprocessing SHA-256, class/feature order and applicable domains. Fit on TRAIN only, freeze candidates and baseline before prospective evaluation; do not revisit the already seen R1 validation sets for selection.
- Baseline is actual existing engineering workflow, recorded independently with the same evidence available at its decision time. Candidate is frozen DOR/autogen offline or read-only ground shadow; any extra observations already authorized by the site are logged as advisory actions; explicit no-action alternative. Compare paired events/normal intervals; log all invalid/no-output/unknown/abstain as unresolved, not successes. Do not count correlated windows as independent equipment or events.
- Site engineers define numerical acceptance criteria before seeing outcomes: required event recall, false alarms per operating hour, normal coverage, unresolved fault count, decision latency, operator effort, extra measurement cost and downtime constraints, subgroup minima and stopping conditions. No universal cost ratios or safety thresholds are inferred from R1 simulation. Actual field cost units and cost sources must be stated and reconciled; never substitute the prior hypothetical 5/1/2/.75/.1 costs.
- Independent review: match prospective event log against blinded/frozen predictions by ID and timestamp after sealing; retain contradictory evidence and manual review outcomes. Report paired differences, per-equipment/session uncertainty, latency, manual review time, actual measurement and downtime costs. Compare existing workflow and candidate; report all negative outcomes. Supervisor/engineer makes approval or rejection in an external documented procedure. Software evidence may support review but never self-certify operation.

## Required external inputs (currently not provided)

1. Actual physical rig/site/equipment and accessible read-only observations (including normal periods and independently adjudicated real fault/abnormal events).
2. Source permission, clock/channel information, actual current engineering workflow and prospective independent event/cost/effort records.
3. Named accountable site supervisor and independent engineering reviewer; their approved protocol, numerical acceptance and safety limits. No automatic LIVE operation.

E7 has not started. No model, hardware, operator, event counts, costs, approvals, or safety limits have been fabricated. E1–E6 results remain unchanged. The user-facing workbench is expressly deferred until R1 completion.
