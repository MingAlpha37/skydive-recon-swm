# Official sources, what we borrow, and what this repository is NOT

## Why this repository exists

This is an independent, open **research log / reproduction attempt** inspired by two public lines of work:

1. **NeoCognition — “Continual learning is world modeling”** (December 2026) describes a *symbolic world model (SWM)*: structured software maps, business knowledge and executable programmatic skills that an agent builds while doing a job. It reports large gains on its own ApprenticeBench accounting job and on other benchmarks.
2. **Thinking Machines Lab — Inkling 2 Mini** (November 20, 2026) releases an Apache-2.0 open-weight multimodal model intended for local agentic/tool-use/coding work. It is the base model used in NeoCognition's recent Inkling＋SWM demonstration.

We wanted to do more than repeat either company's claims. This repository is our attempt to turn the publicly described **mechanism** into a small, inspectable, falsifiable experiment that we can run on our own hardware and with our own DSH/DSH CUA tooling.

## This is NOT

- **Not NeoCognition's SWM.** We do not have their code, checkpoints, DSL, prompts, teacher setup, ApprenticeBench data, Odoo environment, raw logs or design-partner artifacts.
- **Not an official reproduction of 72–76%, 80–86%, Opus-level performance, or 1/90 cost.** Those are vendor-reported numbers on their tasks and configurations. We have not reproduced them.
- **Not ApprenticeBench.** Our “Northstar HVAC Supply” accounts-payable job is synthetic, API-level and deliberately tiny. It is a mechanism-level toy, not a validated benchmark.
- **Not Skydive, nor a Skydive clone.** DSH/DSH CUA are our own agent tooling. No OpenAI Skydive binaries/protocols/model weights are included. This repo is a related “specialized agent vs. general CUA” research artifact, not reverse-engineered Skydive code.
- **Not a claim that external symbolic memory is novel or proven superior in general.** It is a promising vendor claim plus a long line of work on memory/tools/program synthesis; our goal is to test a narrow version honestly.

## What we take from the public description

From NeoCognition's blog (read the original for full context and citations):

- A SWM is written as **structured files and code outside model weights**.
- Current instantiation has three parts: **(a) map of the software environment, (b) knowledge of the business, (c) programmatic/executable skills** with processes, exception handling, pre/postconditions and map-based operations.
- The loop is: agents work → learn from what happened → consolidate into the SWM → use it in later steps. Reviews can teach policies/exceptions; routine work should shift from deliberate System 2 reasoning to reusable System 1 skills.
- Their headline experiment: 100-task apprenticeship with feedback, then 100 new expert-phase bills with no feedback; one SWM learned during apprenticeship is shared across all evaluated models.

## What we implement in v0.1 (and how it differs)

| Official SWM concept | Our v0.1 implementation | Honest limitation |
|---|---|---|
| Software map | `map.json` describing our synthetic AP API fields/actions/observation surface | Tiny API, not real Odoo GUI or screen understanding |
| Business knowledge | `knowledge.json`: vendor approvals, category→account/tax, approval tiers, PO/receiving rules, duplicate policy, priorities | Rules are emitted by our reviewer as typed `rule_updates`; symbolic learner simply merges/validates them. A real system would extract from noisier demos/history |
| Programmatic skills | One fixed, white-box composite skill `process_bill_v1` parameterized by learned knowledge; abstains if a needed rule is unknown | **Not autonomous DSL synthesis/refinement.** It is hand-authored scaffolding to isolate the value of executing learned symbolic rules |
| Continual learning | After every apprentice task, environment reviewer feedback updates notes/SWM; expert phase frozen/no updates | Oracle-seeded live pilot skips model solving during apprenticeship to measure expert-time memory use only |
| One SWM shared across models | Our store is model-agnostic files; in the live pilot only Inkling 2 Mini is exercised | We did not run multiple backends yet |
| Cost/reliability claims | We log model calls, prompt chars, generated tokens, latency and pass/fail | No hard dollar cost claims; our BF16-dequantized Transformers gateway is slow/noncanonical; no pass^k (k>1) yet |
| Broad computer-use expertise | AP decisions over a small structured job | No GUI clicking yet; DSH CUA integration is a gated observation/action bridge, live UI blocked by locked session in first build |

## Sources

- NeoCognition, *Continual learning is world modeling* (December 2026): <https://neocognition.io/blog/continual-learning-is-world-modeling>
- NeoCognition, *ApprenticeBench* (September 2026): <https://neocognition.io/blog/apprentice-bench>
- Thinking Machines Lab, *Introducing Inkling 2 Mini* (2026-11-20): <https://thinkingmachines.ai/news/inkling-2-mini/>
- Thinking Machines Lab, *Inkling 2 Mini Model Card*: <https://thinkingmachines.ai/model-card/inkling-2-mini/>
- Thinking Machines Lab, *End-to-End 4-Bit Training* (2026-11-13): <https://thinkingmachines.ai/blog/end-to-end-4-bit-training/>
- Goodfire, *Interpreting Inkling 2 Mini* (2026-11-20): <https://www.goodfire.com/research/interpreting-inkling-2-mini/>
- Hugging Face model/weights: <https://huggingface.co/thinkingmachines/Inkling-2-Mini>

As of 2026-12-22 we found no official SWM paper/code release; NeoCognition's own BibTeX cites the work as `NeoCognition blog`, and its commercial call-to-action is a small design-partner program. Treat official numbers as vendor-reported until independently replicated.

