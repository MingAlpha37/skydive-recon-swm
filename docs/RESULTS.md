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

_This run was launched after Pilot 01. Artifacts will appear under `experiments/live-pilot-02-budget640/` when complete; see the next section for recorded results._
