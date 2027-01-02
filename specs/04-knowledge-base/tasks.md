# Tasks: Help center knowledge base

- Plan: specs/04-knowledge-base/plan.md

> One task at a time. Tests before code. Each task <=30 minutes. Owner authorized sequential tasks; stop at personal review or live-service checks.

- [x] 01 (Gate): Verify setup merge and main green, branch from main | Done when: PR #4 merged, main fb59b5f, 112 passed; feature/04-knowledge-base created.
- [x] 02 (K1-K8): Write spec incorporating owner-confirmed namespace approach | Done when: owner approves, Status Checked, spec committed.
- [x] 03 (K1-K8): Prepare plan and tasks; commit before tests | Done when: documents match required contracts, no code.
- [x] 04 (K1-K8): Write offline red tests for every acceptance criterion and adapter/CLI edges | Files: tests/test_knowledge.py | Done when: test suite fails for the missing Feature 4 behavior and tests commit precedes code.
- [x] 05 (K1,K2): Implement help-page loader and deterministic chunker | Files: copilot/knowledge.py | Done when: K1/K2 tests green.
- [x] 06 (K3,K4,K5): Extend offline vector fake and implement scoped replacement/production adapter | Files: tests/fakes.py,copilot/knowledge.py | Done when: K3/K4/K5 indexing tests green and legacy tests preserved.
- [x] 07 (K6,K7,K8): Implement HelpSearch top three, threshold, clear sanitized errors | Files: copilot/knowledge.py | Done when: K6/K7/K8 and adapter tests green.
- [x] 08 (K5): Add rebuild-index CLI with success counts and safe error | Files: copilot/cli.py | Done when: CLI tests green.
- [x] 09 (Regression): Run full suite with network blocked and review diff; record actual test results | Done when: all tests green and no unrelated changes.
- [ ] 10 (Manual, NO AI): Owner rebuilds approved help namespace twice, verifies same counts and no duplicates, tests fee/Roman Urdu/unknown question; records real result | Done when: owner confirms actual evidence.
- [ ] 11 (PR): Push, open PR with honest evidence, owner personally reviews Files changed and confirms | Done when: review complete.
- [ ] 12 (Merge): Update spec Status Done only on completion, merge, sync main, run full suite; answer-sheet PR link/evidence | Done when: main green, actual outcomes recorded.






**Automated evidence (2027-01-02):** Red commit d32ebf5: 19 expected missing-module errors. Feature 4: 19 passed. Full regression (connections blocked): 131 passed in 8.45s. Manual real-service checks remain pending; no live index changes.
