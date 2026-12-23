# Roadmap — from toy proof-of-concept to useful evidence

This is a research log, not a product roadmap promising official SWM parity. Priorities are ordered by how much they would change our confidence in the mechanism.

## P0 — finish the execution/observation loop

1. **Live DSH CUA demo (blocked on environment).** The provider is present but returned `sessionLocked=true` and permissions false. After the user unlocks the desktop and grants/checks accessibility + screen recording:
   - run `bridge.preflight(cua)` → require `ok:true`;
   - serve `python -m swm_repro.mock_erp --port 8765`;
   - open a browser window we own at `http://127.0.0.1:8765/`;
   - start with read-only `observe` via `cua_run_code` and `integrations/dsh/plans/mock_erp_exp022.json`;
   - only then consider background `invoke`/`setValue` to submit the SWM decision, re-observe, verify visible `Passed: True`, capture a screenshot, close the window we opened.
2. Record exact screenshots/accessibility snippets and a DSH trace. Until then call CUA “bridge executed in preflight, live UI unverified”.
   - **Alternative already verified (web-only):** ego-browser agent TaskSpace operated the mock ERP end-to-end while DSH CUA stayed locked (see `integrations/ego/README.md` and `evidence/ego_browser_mock_erp_actual.json`). Continue browser experiments there if the native desktop stays unavailable; keep the labels distinct. Native CUA is still needed to claim anything about arbitrary desktop windows/OS input.

## P1 — make the experiment harder to fool

3. **Full neural matrix.** `swm_assist` has now been run on all24 expert tasks (24/24 strict, valid, exact reasons; oracle-seeded). Still run raw and notes on the same full24 set, ideally multiple independent jobs/trials, for a fair head-to-head matrix. The raw/notes neural evidence remains only the five-task diagnostic slice; do not compare unequal subsets as a headline win.
4. **Stronger notes baseline.** Add (a) periodic LLM summarization/consolidation with a token budget, (b) retrieval of top-k similar notes, (c) structured Markdown templates the model may write. Compare against compact typed SWM context. This tests whether our observed gap is symbolic structure/execution or simply bad note administration.
5. **Weaker/more realistic feedback compiler.** Replace reviewer-emitted typed `rule_updates` with raw human-style critiques/trajectory diffs; have an LLM extract candidate rules, validate against replays, detect conflicts and require review. Measure extraction precision/recall and cost. This is the real continual-learning bottleneck.
6. **Move beyond a hand-authored skill.** Add a small domain-specific skill format (typed parameters, preconditions, ordered checks, exception branches) and let the agent synthesize/refine skills from accepted rules/trajectories; regression-test old episodes before promotion. Compare fixed `process_bill_v1` vs generated skills.
7. **Repeated trials & uncertainty.** Multiple deterministic seeds/jobs, confidence intervals, pass^k across repeated expert attempts, leakage checks and held-out vendors/categories/policy variants. Include adversarial/OOD bills where learned rules conflict or are outdated.

## P2 — realism and efficiency

8. **Native serving stack.** Swap the slow BF16-dequantized reference gateway for official vLLM/SGLang/llama.cpp paths on supported hardware; report prefill/decode latency, peak VRAM, energy where available. Our ~4–5 tok/s is not a model claim.
9. **True multimodal job surface.** PDF invoices/receipts, screenshots, email threads, ERP state/history; test whether SWM map + screen grounding helps when visual artifacts are noisy. Compare with and without DSH CUA accessibility vs screenshot-only perception.
10. **Cross-model shared SWM.** Evaluate the same frozen store with multiple open/frontier models (when available under appropriate terms) and effort levels. Test how much gain comes from model vs memory, and whether skills reduce tokens/cost across models.
11. **Cost accounting.** Full amortised compute/tokens/human-review time for apprenticeship, memory build, maintenance, inference; never compare only one side's inference cost.

## P3 — real-world safety & governance

12. Permissioned tools, approval gates for irreversible AP actions (payments, vendor master changes), prompt-injection defenses from bill attachments/web pages, PII retention and deletion, audit/replay of every memory mutation and skill promotion.
13. Red-team SWM poisoning: false reviewer feedback, stale policies, duplicated/malicious skills, conflict between map/knowledge/program, unbounded memory growth.

## Explicit non-goals

- Chasing NeoCognition's undisclosed 72–76%/80–86%/1/90 cost numbers as if comparable.
- Claiming Skydive parity or reverse-engineering OpenAI's model from our DSH CUA harness.
- Turning a five-task toy pilot into headline state-of-the-art claims.
