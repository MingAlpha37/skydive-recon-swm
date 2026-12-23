# SWM-like Reproduction × DSH / DSH CUA

> **Unofficial research prototype — not NeoCognition SWM, not ApprenticeBench, not Skydive.**
>
> Can a small open-weight model plus an **external, auditable symbolic job memory** and **executable skills** act like an experienced accounts-payable clerk? This repository is our attempt to turn that public idea into a small experiment we can inspect, break and reproduce.

[Thinking Machines Lab's **Inkling 2 Mini**](https://thinkingmachines.ai/news/inkling-2-mini/) is the open-weight base model. [NeoCognition's **Continual learning is world modeling**](https://neocognition.io/blog/continual-learning-is-world-modeling) is the public idea being studied. [DSH / DSH CUA](docs/DSH_CUA_INTEGRATION.md) is our local agent host and computer-use layer. **None of those organizations has endorsed or contributed to this repository.**

---

## What is in v0.1?

```text
Synthetic AP job ──► Agent method ──► Decision ──► Grader/Reviewer (known policy)
                        │                              │ apprentice feedback only
                        ├─ raw: no memory              ▼
                        ├─ notes: growing Markdown ◄───┤
                        ├─ swm_assist: typed rules ◄───┤
                        └─ swm_program: rules + executable skill
Inkling 2 Mini gateway (localhost/SSH tunnel) provides the base-model text calls.
DSH CUA is a separately gated hands/eyes layer; it is not required for the offline harness.
```

- **A self-contained synthetic job**: 33 apprentice bills + 24 expert bills for a made-up HVAC supplier. Hidden policies cover approved vendors, duplicates, PO requirement (with utility exemption), receiving reports, coding/tax, manager vs owner approval and rule priority.
- **A tiny local mock ERP UI/API** (`python -m swm_repro.mock_erp --port 8765`) for browser/CUA form-review experiments. Headless HTTP tests pass. On 2026-12-23 the **ego-browser agent-managed browser lane** drove it end-to-end while native DSH CUA was still session-locked: selected `hold`, entered `MISSING_PO`, submitted, observed `Passed: True (score 1.0)`, screenshot saved, TaskSpace closed. This is browser-only execution, **not native DSH CUA**; see [`integrations/ego/README.md`](integrations/ego/README.md).
- **Four matched methods**: `raw`, `notes`, `swm_assist`, `swm_program`.
- **A SWM-like store**: `map.json`, `knowledge.json`, `ledger.json`, `skills.json` + per-episode provenance. It is external to model weights and survives model swaps.
- **One hand-authored executable skill** (`process_bill_v1`) that consumes learned rules and abstains if knowledge is missing. It is not autonomous DSL synthesis; see scope below.
- **A real live path**: open-weight Inkling 2 Mini served by a localhost HTTP gateway on a Linux GPU server, reached by an SSH tunnel. A model backend and a deterministic mock backend are both included.
- **DSH/DSH CUA integration scaffolding**: a DSH skill, a deny-by-default TypeScript/JS CUA bridge, captured capability preflight and fake-provider tests. Live GUI execution was blocked in the first build by a locked desktop session; see [the integration status](docs/DSH_CUA_INTEGRATION.md).
- **No model weights are stored here.** Weights/licences belong to Thinking Machines Lab and other upstreams.

Read first:

- [Scope & official source notes](docs/OFFICIAL_SOURCES_AND_SCOPE.md) — exactly what we borrow, what we invent, and why this is not NeoCognition's SWM.
- [Experiment protocol](docs/EXPERIMENT_PROTOCOL.md) — rules, dataset construction, methods, metrics, oracle-seeded ablation.
- [DSH / DSH CUA integration](docs/DSH_CUA_INTEGRATION.md) — roles, verified capabilities and blockers.
- [ego-browser alternative execution lane](integrations/ego/README.md) — works for our web fixture while native CUA is locked; scope and isolation caveats.
- [Deployment notes from our live run](docs/DEPLOYMENT_NOTES.md) — why our Transformers path is slow, how the native-quantized alternatives fit, and runtime caveats.
- [Pilot results & limitations](docs/RESULTS.md) — what we actually ran.
- [Roadmap](docs/ROADMAP.md) — how to turn this toy proof-of-concept into stronger evidence.

---

## Quick start (offline, no GPU, no dependencies)

Requires Python ≥ 3.10 (standard library only; we tested 3.11 locally and 3.10 on the server).

```bash
cd skydive-recon-swm
export PYTHONPATH=src            # PowerShell: $env:PYTHONPATH = "$PWD/src"
python -m swm_repro.cli stats
python -m swm_repro.cli run --backend mock --out runs/mock-smoke
python -m unittest discover -s tests -v
node tests/test_cua_bridge.mjs
```

**Mock backend is plumbing only.** It is a keyword heuristic with no persistent-memory use; its scores prove the harness runs, not that any model learned anything.

### Files worth reading after a run

```text
runs/mock-smoke/summary.json                 # metrics + run metadata + disclaimers
runs/mock-smoke/swm_program/episodes.jsonl   # per-task trace: expected vs observed, skill rules, latency
runs/mock-smoke/swm_program/memory/swm_store/
    map.json        # software/API map from the agent's egocentric view
    knowledge.json  # vendor/category/approval/PO/receiving/duplicate rules learned from reviews
    ledger.json     # vendor_id + invoice_number keys seen (duplicate skill)
    skills.json     # skill registry and every handled/abstained run
    episodes.jsonl  # feedback -> rule updates provenance
```

Example: after `python -m swm_repro.cli dataset --out datasets/apprentice_expert.json`, the committed dataset snapshot is fully inspectable. No hidden API or download is needed.

---

## Live Inkling 2 Mini path (our actual deployment)

The GPU server is Linux, has no outbound internet, no sudo and no usable Docker for our user. We therefore staged wheels and weights from a workstation and ran everything user-space. Our notes (not all needed for a GPU host with internet):

1. **Model**: `thinkingmachines/Inkling-2-Mini` public Hugging Face checkpoint, ~19.5GB, mixed NVFP4/MXFP8 (`Apache-2.0`). The official launch page recommends native vLLM/SGLang/Ollama/llama.cpp paths.
2. **Functional reference gateway**: `scripts/serve_inkling.py` loads the model once with Transformers 5.24.1, `device_map="auto"`, memory caps on four shared H20 GPUs, and exposes `GET /health`, `POST /generate`, a minimal `POST /v1/chat/completions` (text only) and `GET /v1/models`. It binds **127.0.0.1 only**.
3. **Why our speed is not official model speed**: Transformers dequantizes the NVFP4/MXFP8 experts to BF16 (~53GB total) and falls back to reference PyTorch convolutions because `causal_conv1d` is absent. Load was ~10–15s; on our shared four-GPU slice greedy generation measured roughly **4–5 token/s**. That is a reproducibility-path limitation, not evidence about Inkling's native efficiency. Use official vLLM/SGLang/llama.cpp paths for performance claims.
4. **Workstation access**:

```powershell
ssh -N -L 18080:127.0.0.1:18080 your-gpu-host
Invoke-RestMethod http://127.0.0.1:18080/health
```

5. **Run the harness against it**:

```powershell
$env:PYTHONPATH = "$PWD/src"
python -m swm_repro.cli run --backend inkling --base-url http://127.0.0.1:18080 `
  --apprentice-mode oracle-seed --expert-ids exp-001,exp-005,exp-008,exp-018,exp-019,exp-022,exp-023,exp-024 `
  --methods raw notes swm_assist swm_program --max-new-tokens 640 --effort none --out runs/live-pilot
```

The gateway is only a base-model endpoint; it has **no agent tools, no SWM, no mouse/keyboard control**. Older notes on the base model's official capabilities/caveats and our deployment can be read in the companion research notes (not required to use this repo).

---

## Pilot results

See [docs/RESULTS.md](docs/RESULTS.md) for exact protocol, raw artifacts and interpretation. The short version:

- **Offline:** 13 Python unit tests (including the mock ERP HTML/JSON surface) + Node CUA-bridge preflight test pass; mock backend runs end-to-end and is explicitly non-evidence of learning.
- **Live gateway:** persistent localhost HTTP gateway loaded in ~14.5s; `/health`, `/generate`, OpenAI-compatible minimal endpoint implemented; SSH-tunnel smoke test answered 17×23→391, 58 tokens/12.47s (~4.65 tok/s, BF16-dequantized Transformers reference path, not native-quantized speed).
- **Pilot 01 (max_new_tokens=180, 8 hand-picked expert bills):** a negative deployment finding — all three neural methods exhausted the cap inside the thinking channel, valid JSON=0/8. Our fallback `hold` produced accidental passes on two expected-hold bills. Do not read those as model success.
- **Pilot 02 (max_new_tokens=640, 5 diagnostic expert bills, oracle-seeded memory):**

| Method | Strict pass | Valid JSON | Model calls | Mean latency |
|---|---:|---:|---:|---:|
| raw | 1/5 | 4/5 | 5/5 | 80.9 s |
| notes | 2/5 (only one genuine valid correct answer; one accidental fallback hold) | 1/5 | 5/5 | 105.4 s |
| swm_assist | **5/5** | 5/5 | 5/5 | 58.7 s |
| swm_program | **5/5** | 5/5 | **0/5** | 0.0005 s |

  The structured-context method used ~3.1k prompt chars vs ~9.7k for notes and produced correct decisions on cases raw missed (unapproved-vendor rejection, freight receiving-report exemption, duplicate-over-missing-PO priority). **n=5, hand-picked, one greedy run, oracle-seeded, typed feedback compiled by our reviewer** — a promising toy mechanism signal, not an official reproduction or general benchmark claim.
- **Full-expert follow-up (`swm_assist`, live neural, oracle-seeded, greedy, max640):** **24/24 strict pass, valid JSON 24/24, exact reason codes 24/24**, mean 274.8 generated tokens (max436 < cap), mean latency51.75s on our slow reference gateway. This extends the structured-memory signal to the complete designed expert set; raw/notes were not run on full24, so this is not a full head-to-head matrix. See [RESULTS.md](docs/RESULTS.md).
- `swm_program` is deterministic on this toy policy once rules are learned; 100% here shows the executable-skill path works, **not** that a model discovered the rules or that NeoCognition's numbers were reproduced.

## Honest limitations (v0.1)

1. **Toy job, API-only.** No Odoo, no screenshots/GUI clicking, no real company data. 33/24 tasks are tiny; single greedy pass, no confidence intervals or pass^k.
2. **Rules are compiled from typed reviewer updates.** Both learning methods receive rich feedback; symbolic learner merges structured `rule_updates` emitted by our reviewer simulator. We have not solved open-world rule extraction from raw trajectories/human reviews.
3. **Skill is hand-authored, not synthesized.** Official SWM describes programmatic skills built/evolved by agents. Our composite skill is fixed scaffolding configured by learned knowledge; it tests execution of symbolic rules, not autonomous program synthesis.
4. **Oracle-seeded live pilot is an ablation.** It skips apprentice inference and cannot support claims about learning cost, recursive self-improvement, or apprentice ability.
5. **Single small base model.** We did not run the shared-SWM cross-model matrix with Inkling/Qwen/Opus/DeepSeek.
6. **DSH CUA live UI not yet verified.** Provider present, but desktop session was locked and permissions false at preflight; only preflight/fake tests were possible. No screenshots/actions were taken.
7. **Not official, not peer-reviewed, not Skydive.** Everything here is an independent lab-notebook artifact.

## Repository layout

```text
src/swm_repro/          schema, policies, environment, dataset, memory, skills, agent, runner, backends, CLI
scripts/serve_inkling.py  localhost-only Inkling gateway (run on GPU host)
tests/                  Python unittest suite + Node bridge test
integrations/dsh/       DSH skill + cua_bridge.mjs + usage notes
docs/                   scope, protocol, DSH/CUA integration, results
datasets/               committed deterministic synthetic dataset snapshot
evidence/               captured preflight/runtime evidence
experiments/            our recorded pilot artifacts (copied back from server)
```

## License and names

Our original code is MIT (see [LICENSE](LICENSE)). Inkling 2 Mini, Thinking Machines Lab, NeoCognition, ApprenticeBench, OpenAI Skydive, DSH and DSH CUA are names of their respective owners; no affiliation or endorsement is claimed. Third-party weights/models/benchmarks remain under their own terms and are not redistributed here.
