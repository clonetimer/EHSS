# R1 final offline research closeout — 2026-11-28
User explicitly reported no site equipment and requested final closeout. Status **OFFLINE_RESEARCH_CLOSED_WITH_LIMITATIONS**. E1–E6 exploratory experiments executed and archived; E7 **DEFERRED_EXTERNAL_VALIDATION**, not executed/passed. No LIVE, product API integration, flight qualification, or operator UI work.
 
## Evidence preserved
Original R1 ZIP sha256 9d60d21fd8ec82f941c194c666a77d8adfb664c5cdb809b3fbb606fe7737169e. All 380 prior CHG007 bundle files byte-identical. Rerun 15 local tests PASS, 230 paired group contrasts with group bootstrap, original group audit JSON byte-identical; 360 curves/48600 CHG007 decisions/10080 metric checks byte-identical. UCI and Paderborn archived metric recomputation passed. No new fit or historical VAL selection. 74 original simulation archives privately preserved with CRC and SHA256 verification; no public raw telemetry or restricted raw measured waveform distribution.
 
Scientific conclusion: no general superiority of physics-informed selection or DOR decisions; physics benefits depend on learner/task; value of no-action, conditional gain, and risk-cost/coverage monitoring; unseen joint-fault and physical-bearing shift remain limiting. Full Fisher/MI/DBN and exact field cost not claimed. Close rather than tune same historical development cohorts.

## Code and merge disposition
DOR [PR #1](https://github.com/clonetimer/DOR/pull/1), frozen research head e35f80e13b4bcfa3a91eb7c57884f53b508cac0b, default base 604fea653fb9f3f640ac2693496fff24d5dcd097, 11 files added, no original file modified. Linux full457 passed/1 skip, Windows focused PASS, expanded full Windows M2N failure WinError193; fail-fast driver did not reach FEC/ISGN. Run 46127382580; same-baseline attribution run 46127382631 still running at this snapshot, not proven equivalent. 
autogen [PR #59](https://github.com/clonetimer/autogen/pull/59), head c9f45203ab59c70038a016064a451c1d05d1f145, base 368bb7c9db0936feb07730e86bb4a8efcc00c7bf, seven added files, no original file modified. Linux855 passed/47 skips; Windows focused PASS; expanded full Windows809 pass,27 failure,19 errors,47 skips. Same-environment attribution 46127329036 passed: original baseline802 pass and identical old test status/exception type; seven new tests passed. Existing Stable gate46127109327 eight executed jobs pass, publish skipped; latest full run46127328945. 
Both PR bodies updated: **HOLD_DEFAULT_BRANCH_MERGE_LEGACY_WINDOWS**, remain draft. No merge of red full regression, self-approval, or changes to default branches/releases. Legacy maintenance not part of further R1 scientific iteration. No all-platform release claim.

## Delivery hashes (files delivered privately to user, not uploaded to this Git repo)
- DOR-autogen-research-R1-final-closeout.zip (402 files,1418870 bytes): 21000d31f52e7869edeb8e47e57805c8468795db7c65f7768b52a226fa6a675f
- R1-final-research-report.md: be88953b2f8616e4ebbca8379b1266536fe1a6233d5de87d52b1315ec6959cdc
- DOR-autogen-R1-native-replay-inputs.zip (74 original simulator archives,59983874 bytes): 5a55b194200f42cc63cfc6ea86ab08a0245ae84f51578be5734b2a6a35f8b0d1

E7 external protocol retained. No further R1 science run on already-seen VAL. User-facing redesign deferred.
