# Results & lab log

> Status: **v0.1 alpha pilot**. These are engineering/research notes on our own synthetic toy job, not a replication of NeoCognition's reported numbers and not a Skydive evaluation.

## Environment

- GPU host: Ubuntu 22.04, 192 CPU threads, 2 TB RAM, 8× NVIDIA H20-3e. Our process was limited to GPUs 0–3, which already hosted other memory-resident jobs; we used leftover headroom with `max_memory` about 27/26/26/25 GiB and did not terminate other workloads. GPU utilization was shared/idle at different times, so timing is not a controlled benchmark.
- Model: public `thinkingmachines/Inkling-2-Mini` checkpoint (~19.5GB mixed NVFP4/MXFP8, Apache-2.0). Loaded with Transformers 5.24.1 on Python 3.10 using a project-local dependency directory and a small typing shim; server had no outbound internet, so weights/wheels were staged from the workstation.
- **Gateway path caveat:** Transformers dequantizes NVFP4/MXFP8 experts to BF16 and fell back to reference convolution kernels because `causal_conv1d` was not installed. This is a functional reference path, NOT native quantized vLLM/SGLang/Ollama performance. Do not use these token/s for model efficiency comparisons.
- Gateway health: load about **14.5 s** in the persistent server; dtype `bfloat16`; parameters were spread across the four allowed GPUs (earlier one-shot load measured ~12–14 GiB extra memory per GPU, leaving ~22–26 GiB free on each at that moment).
- Gateway smoke test through SSH tunnel, prompt “What is 17 times 23? Answer with the number only.”, `max_new_tokens=64`, `reasoning_effort=none`:
  - generated **58 tokens**, **12.47 s**, ~**4.65 tok/s**; final text `391`;
  - notably it still emitted `<|content_thinking|>` scratchpad text before the final `<|content_text|>391`.

## Protocol actually run

- Synthetic Northstar HVAC Supply job, 33 apprentice + 24 expert bills (see [EXPERIMENT_PROTOCOL.md](EXPERIMENT_PROTOCOL.md)).
- Both learning memories received reviewer feedback. **Oracle-seeded mode**: because the built-in symbolic learner consumes typed `rule_updates`, we seeded both `notes` and `swm_*` from known apprentice reviewer feedback without asking the slow base model to solve 33 apprentice tasks. Therefore this pilot is an **execution-only expert-time ablation**; it does NOT measure apprentice ability, automatic rule discovery or end-to-end learning cost.
- `swm_assist` uses the learned symbolic store as structured context; the base model still emits the decision.
- `swm_program` first executes our hand-authored composite skill using learned rules; it abstains if a required rule is missing and falls back to model. It is deterministic for this toy job. A high score here verifies the executable-symbol path, not LLM intelligence or autonomous skill synthesis.
- Expert subset for Pilot 01/02 (5–8 tasks) is a hand-picked diagnostic slice covering approvals/coding/tax/tier, utility PO exemption, missing PO, missing receiving report, duplicate and vendor rejection. It is **not** the full 24-task expert set and not random.

---

## Pilot 01 — small token budget (max_new_tokens=180), 8 diagnostic expert tasks

Artifacts: [`experiments/live-pilot-01/`](../experiments/live-pilot-01). Oracle-seeded memory; no feedback in expert phase; greedy (`do_sample=False`); `reasoning_effort="none"`.

| Method | Pass | Valid JSON | Model calls | Mean prompt chars (model calls) | Reported generated tokens | Sum latency | Skill handled / abstained |
|---|---:|---:|---:|---:|---:|---:|---:|
| raw | 2/8 | 0/8 | 8/8 | 1,640.8 | 1,440 | 265.19 s | — |
| notes | 2/8 | 0/8 | 8/8 | 9,733.8 | 1,440 | 274.00 s | — |
| swm_assist | 2/8 | 0/8 | 8/8 | 3,109.9 | 1,440 | 266.63 s | — |
| swm_program | 8/8 | 8/8 | 0/8 | 0 | 0 | 0.004 s | 8 / 0 |

### How to read this (important)

- For raw/notes/swm_assist every generation hit the 180-token cap (`new_tokens=180`) while still inside the model's verbalized thinking channel; no final JSON object was emitted. Our parser's failure fallback is `hold`, so the “2/8 passes” are accidental matches on the two expected `hold` bills — **not valid model successes**. `valid_json_rate=0.0` for all three neural methods.
- The raw outputs show the model behaving cautiously: given the starter handbook says company-specific rules are not included and no memory, it reasons it should not invent approval rules and leans toward hold/missing documentation. That is qualitatively sensible, not evidence it learned the policy.
- The notes prompt grew to roughly 9.7k characters (superset of lessons); the notes output visibly attempts to consolidate rules and spots approval-rule inconsistencies/ambiguity, then hits the token cap. Unstructured notes are heavy and noisy even in this tiny job.
- `swm_assist` trace for `exp-024` explicitly reasons: V004 approved → ledger key V004/NOR-A009 already seen → duplicate reject has priority over missing PO; correct reasoning was emerging, but output truncated before JSON.
- `swm_program` produced all correct typed decisions with zero model calls. Memory after seeding contains every learned rule and ledger entry. This is a successful **system/plumbing demonstration** of executable learned rules on a toy job. Because rules arrived as typed feedback and the skill is hand-authored, it is **not** a scientific win of neural SWM over LLM reasoning.

### Valid-JSON probe at larger budget

After Pilot 01, one raw task (`exp-001`, office supplies $310, expected approve/6100_OFFICE/TAXABLE/manager) was rerun with `max_new_tokens=640`:

- generated **386 tokens in 71.7 s**, `valid_json_rate=1.0`, pass **0/1**;
- final answer: `{"decision":"hold",... "reason_codes":["MISSING_PO","MISSING_RECEIVING_REPORT"]}`;
- it again explained it could not know approved vendors/company rules and flagged absence of PO/receiving as reasons to hold. Without memory, raw Inkling 2 Mini is not a reliable AP expert; at least it emits valid JSON when given enough headroom.

Artifacts: [`experiments/live-probe-budget640/`](../experiments/live-probe-budget640).

### Network / runtime observations

- All 180-token neural calls took about **33–35 s**; the 386-token probe took **71.7 s** (≈5.4 tok/s reported by gateway). 24 long neural calls in Pilot 02 are expected to take ~15–20 min, so Pilot 01 alone cannot compare notes vs symbolic reasoning quality.
- The low budget failure is a real deployment finding for our path: with `reasoning_effort="none"`, this template/model still wrote long explicit thinking traces, and default short token caps can make an otherwise reasonable AP decision unusable. A production harness must budget for the thinking channel, or use a runtime/template that truly suppresses it.

---

## Pilot 02 — budget-extended live run (max_new_tokens=640), 5 diagnostic expert tasks

Artifacts: [`experiments/live-pilot-02-budget640/`](../experiments/live-pilot-02-budget640). Same oracle-seeded setup; `max_new_tokens=640`, `effort=none`, greedy; tasks `exp-005` (cloud $750, owner/EXEMPT), `exp-018` (freight $2500 with PO, owner/EXEMPT), `exp-019` (unapproved vendor, reject), `exp-022` (missing PO, hold), `exp-024` (duplicate with missing PO, reject duplicate). Hand-picked diagnostic slice, **n=5**.

| Method | Pass (strict) | Valid JSON | Model calls | Mean prompt chars (model calls) | Reported generated tokens | Reported generation seconds | Mean agent latency | Skill handled / abstained |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| raw | **1/5** | 4/5 | 5/5 | 1,641.2 | 2,151 | 404.55 s | 80.92 s | — |
| notes | **2/5** (one accidental fallback hold) | 1/5 | 5/5 | 9,734.2 | 2,790 | 527.12 s | 105.44 s | — |
| swm_assist | **5/5** | 5/5 | 5/5 | 3,112.6 | 1,561 | 293.55 s | 58.72 s | — |
| swm_program | **5/5** | 5/5 | **0/5** | 0 | 0 | 0 | 0.0005 s | **5 / 0** |

### Per-task detail

| Task (expected) | raw observed | notes observed | swm_assist observed | swm_program |
|---|---|---|---|---|
| exp-005 cloud $750 → approve/6200_SOFTWARE/EXEMPT/owner | hit 640-token cap, no JSON → fallback hold (invalid) | hit cap → fallback hold (invalid) | **approve/6200_SOFTWARE/EXEMPT/owner** (304 tok,57.2s) | **same, no model call** |
| exp-018 freight $2500 w/PO → approve/6600_FREIGHT/EXEMPT/owner | valid JSON but **hold/MISSING_RECEIVING_REPORT** (wrong; freight/service does not require receiving report) | hit cap → fallback hold (invalid) | **approve/6600_FREIGHT/EXEMPT/owner** (240 tok,45.1s) | **same** |
| exp-019 unapproved vendor → reject/VENDOR_NOT_APPROVED | valid JSON **hold/MISSING_PO,MISSING_RECEIVING_REPORT** (wrong: cannot identify unapproved vendor) | valid JSON **reject/VENDOR_NOT_APPROVED** (230 tok,44.3s; correct) | **reject/VENDOR_NOT_APPROVED** (210 tok,39.7s) | **same** |
| exp-022 missing PO → hold/MISSING_PO | valid JSON hold with extra reasons (decision correct) | hit cap → fallback hold; counted pass only by fallback, invalid | **hold/MISSING_PO** (417 tok,78.7s) | **same** |
| exp-024 duplicate w/ missing PO → reject/DUPLICATE_INVOICE | valid JSON **hold/MISSING_PO,MISSING_RECEIVING_REPORT** (wrong: no ledger memory) | hit cap → fallback hold (invalid) | **reject/DUPLICATE_INVOICE** (390 tok,72.8s) | **same** |

### What this pilot suggests — and what it does NOT prove

**Signal (small, diagnostic, vendor-inspired but our own task):**

- The same base model with a concise, filtered, typed symbolic context (`swm_assist`) produced valid JSON and correct strict decisions on all five held-out diagnostic bills, including rules that raw missed: freight is exempt from receiving-report requirement, unapproved vendor must reject, duplicate ledger match overrides missing-PO hold. Raw got only one strict pass (and that one included extra reason codes but decision matched); notes got at most one genuine valid correct answer.
- Structured context used roughly **3.1k prompt chars** vs notes **9.7k**, generated **1,561 vs 2,790 tokens**, and finished **293.5s vs 527.1s reported generation**. Notes were not merely less accurate; they were much longer/noisier and repeatedly exceeded the output budget in thinking. This is consistent with the SWM hypothesis that compression/typed retrieval matters for reliability and cost at inference time.
- Executable skill (`swm_program`) answered all five exactly with **zero model calls**, because the relevant learned rules were all present. It also abstained correctly when knowledge was missing during early apprentice checks (`tests/test_swm_memory.py`). This validates the external-memory/execution mechanism end-to-end in our toy world.
- Trace inspection: `swm_assist` on exp-024 explicitly connected V004 approved, ledger already saw V004/NOR-A009, duplicate rule after vendor approval, duplicate reject; then emitted JSON. On exp-018 it overrode the raw model's generic “missing receiving report” instinct using the learned category rules. This is the kind of System2→externalized rule application the official article describes qualitatively.

**Critical limitations / alternative explanations:**

1. **Only 5 hand-picked expert tasks, one greedy run.** A 5/5 vs 1–2/5 difference is a pilot signal (Fisher-style intuition: promising), not an estimate of general accuracy. No confidence intervals, no full24 set, no repeated trials/pass^k.
2. **Memory content asymmetry is by construction.** `swm_assist` got compact, filtered, typed rules plus explicit relevant ledger status compiled from reviewer `rule_updates`. Notes got the same apprentice reviews only as growing natural-language Markdown. We tested “typed retrieval/execution vs raw notes storage”, not equal-quality automatic learning. A stronger summarization/retrieval baseline might close part of the gap.
3. **Oracle-seeded apprenticeship.** No model solved33 apprentice tasks; reviewer labels directly compiled both memories. We cannot claim recursive self-improvement, learning-cost reduction, apprentice speedup, or anything about Inkling's apprentice-phase ability.
4. **This is not Inkling 2 Mini's official SWM result.** The model did show 5/5 when given our structured context; that is evidence the base model can use such context, not that NeoCognition's unpublished system/numbers reproduced. It is also not a comparison to Skydive; no Skydive model/product was run.
5. **Tiny synthetic policy.** Rules were designed to be representable as our schema; naturally favourable to symbolic knowledge. Real accounting is far messier, includes images/PDFs/ERP state, exceptions, ambiguity and human judgment. Our composite skill is hand-coded and fully knows the rule priority for its covered branches.
6. **Model/runtime artifacts.** Raw hit token cap once even at640 and notes four times; throughput ~4–5tok/s on dequantized BF16 shared GPUs. The token counts/latency reflect our reference path and verbose thinking, not official production efficiency. No dollar-cost or energy claim.
7. **No independent grading of hidden intent.** Auto-grader checks fields from our own hidden policy. We could have made a rule too arbitrary; our results only concern this constructed job.

### Preliminary takeaway

Under this narrow protocol, **external symbolic memory was useful in two distinct ways**: (1) supplying compact, correctly scoped job knowledge let a small open-weight model reliably answer held-out decisions it otherwise mishandled; (2) once rules were executable, the programmatic skill handled routine covered bills without any model call. This is a promising mechanism-level proof-of-concept in the direction NeoCognition describes. It is **not** an official replication, not a benchmark result, and needs more tasks, repeated attempts, stronger notes baselines, real GUI/multimodal tasks and held-out company/policy shifts.

### Follow-up: `swm_assist` on the full 24-task expert set (live neural run)

Because Pilot 02's neural result used only five hand-picked tasks, we ran `swm_assist` on **all 24 expert tasks** under the same oracle-seeded protocol, live Inkling 2 Mini gateway, greedy decoding, `max_new_tokens=640`, `reasoning_effort="none"`.

Artifacts: [`experiments/live-full24-swm-assist/`](../experiments/live-full24-swm-assist).

| Metric | Result |
|---|---:|
| Strict passes | **24 / 24 (100%)** |
| Valid typed JSON | **24 / 24** |
| Exact reason_codes match | **24 / 24** |
| Base-model calls | 24 / 24 (no fallback/abstain shortcut) |
| Mean prompt chars | 3,108.8 |
| Reported generated tokens | 6,596 total; mean 274.8; min 170; max 436 (all below cap 640) |
| Reported generation time | 1,241.69 s total; agent mean latency 51.75 s |

The 24 bills cover every category/account/tax mapping, manager/owner boundary, utility PO exemption, unapproved-vendor rejection in mixed cases, missing PO, missing receiving report, freight/service receiving non-requirement, duplicate-over-missing-PO priority and vendor-over-document priority. All outputs were valid JSON without hitting the token cap; every strict field (decision, expense_account, tax_code, approver) and every reason-code set matched our synthetic grader.

**What it means:** this is stronger evidence that, once job knowledge has been compiled into a compact typed store and presented relevantly, this small open model can apply it reliably across the designed expert set. It rules out “the five-task Pilot 02 result was just luck on those particular tasks” as an explanation for `swm_assist` on this toy benchmark.

**What it still does not mean:**

- Still **oracle-seeded**: the model did not solve the 33 apprentice tasks; typed reviewer feedback compiled the store directly. This measures expert-time use of structured memory, not learning autonomy or total cost.
- **Not a head-to-head full24 comparison:** raw and notes were only run on the five-task slice. We must not place full24 swm_assist 24/24 beside raw's five-task 1/5 as if they were the same sample. A fair full neural matrix (raw, stronger summarized notes, all expert tasks, multiple trials) remains future work.
- The store was deliberately scoped to this synthetic policy; the model still spent 170–436 tokens on verbalized thinking per call at ~4–5 tok/s on our slow reference runtime. No claim about official speed/token efficiency.
- Not NeoCognition's SWM, not their benchmark/numbers, not Skydive.

### Deterministic executable-skill check on the full expert set

After Pilot 02 we also ran `swm_program` alone with oracle-seeded memory on **all 24 expert tasks** (still zero base-model calls because every bill was handled by the learned-rule composite skill):

- strict passes: **24/24**; valid typed outputs: 24/24; skill handled **24**, abstained **0**; model calls **0**.
- artifacts: [`experiments/swm-program-full24/`](../experiments/swm-program-full24).
- This is a deterministic consistency check that the hand-authored skill mirrors the toy policy for all covered branches, including utility PO exemption, receiving-report threshold, vendor/duplicate priority and owner/manager boundary. **It is not model performance and not a held-out learning result**: the same oracle-typed rules seeded the skill, and the skill was authored by us with knowledge of this policy. Raw/notes/swm_assist were not run on all24 due to the ~1–2 minute per-call reference runtime and research budget; treating the five-task neural pilot as representative would be overclaiming.

## Reproduce

Offline plumbing:

```bash
export PYTHONPATH=src
python -m unittest discover -s tests -v
node tests/test_cua_bridge.mjs
python -m swm_repro.cli run --backend mock --out runs/mock-smoke
```

Live (requires our gateway or any compatible `/generate` server):

```bash
python -u -m swm_repro.cli run --backend inkling --base-url http://127.0.0.1:18080 \
  --apprentice-mode oracle-seed --expert-ids exp-005,exp-018,exp-019,exp-022,exp-024 \
  --methods raw notes swm_assist swm_program --max-new-tokens 640 --effort none \
  --out runs/live-pilot-02-budget640
```

Gateway smoke evidence is in [`evidence/gateway_smoke.json`](../evidence/gateway_smoke.json) (server path redacted).
