# Fine-tuning a Blitz test-writer on Fireworks: research notes (F4, stopped)

Researched 2026-12-15 from the current Fireworks docs. **Result: F4 is stopped before
spending anything.** Training itself would be free, but evaluating and serving the trained
model would be billed per token, and this project's key is a Nexus plan key that can't call
non-router models. The task's rule: "If ANY charge would apply, or the Nexus account can't do
it, STOP this feature."

## What the docs say

| Question | Answer | Source |
|---|---|---|
| Managed SFT (`firectl sftj`)? | **Closed to new jobs.** "Managed SFT and DPO no longer accept new jobs." | [Fine-tuning models](https://docs.fireworks.ai/fine-tuning/fine-tuning-models) |
| What replaces it? | The **Training API**, driven from the [Fireworks cookbook](https://github.com/fw-ai-external/cookbook) (`sft_loop.py`, `muse_glimmer_starter`). The training loop runs in your own Python process for the whole job. | [Migrate from managed training](https://docs.fireworks.ai/fine-tuning/migrate-from-managed-training) |
| Dataset format | Chat JSONL, OpenAI format: `{"messages": [{"role": "system"\|"user"\|"assistant", "content": …}]}`, 3 to 3M lines, local file (Fireworks-hosted datasets not readable by the Training API) | same pages |
| Free training? | **Yes:** "Inkling 2 Small and GLM 5.3 Flash" (`accounts/fireworks/models/glm-5p3-flash`). "No dollar or token cap", 1 active free run per model per account, waits behind paid work, `FIREWORKS_TRAINING_TIER=free`. Training tokens and *rollout sampling from the run's checkpoints while the run is active* are free. | [Free serverless training](https://docs.fireworks.ai/fine-tuning/training-api/free-training), [Free first fine-tune](https://docs.fireworks.ai/fine-tuning/training-api/cookbook/free-first-fine-tune), [blog](https://fireworks.ai/blog/train-inkling-2-small-and-glm-5.3-flash-for-free) |
| What is **not** free | "Base-model sampling without a run checkpoint is always paid"; "once the training session is deleted or expires, sampling saved checkpoints is billed at paid sampler rates"; "Deployments and serverless inference bill at normal rates." | [Free serverless training](https://docs.fireworks.ai/fine-tuning/training-api/free-training) |
| Serving the LoRA (Specialized Model Inference) | `firectl model load-lora <id> --serverless`, then call `accounts/<ACCOUNT_ID>/models/<LORA_ID>`. Supported bases: GLM 5.3 Flash, Kimi K3, Muse Glimmer 30B; LoRA rank ≤ 64. **Billed per token at the base model's serverless rate** (GLM 5.3 Flash: $0.15 input / $0.03 cached / $0.50 output per 1M tokens). Loading and idle time are free. | [Specialized Model Inference](https://docs.fireworks.ai/serverless/specialized-model-inference/overview) |

## What this account can do (checked with read-only calls, no cost)

- The key reaches the control plane: `GET /v1/accounts` → 200 (1 account), model metadata for
  `glm-5p3-flash` → 200.
- Inference with an explicit, non-router model id is refused for this key. Earlier in this
  project, a request for `accounts/fireworks/routers/deepseek-v4p1-flash-1017-ultrafast` returned
  **403**: "Your Nexus plan includes the Nexus router (firerouter, nexus or auto) and Claude and
  GPT models". A fine-tuned `accounts/<id>/models/<lora>` id is the same kind of explicit model,
  so Blitz couldn't call it with this key.
- Not checked, to avoid any chance of a charge: whether a Nexus key may launch Training API runs.
  The cookbook's `plan` step is read-only and would answer this.

## Where the plan would cost money

| F4 step | Cost |
|---|---|
| A. Build the dataset (Blitz swarm over 30–60 functions) | Nexus Auto calls on the existing plan (usage cap, no extra charge) |
| B. Train GLM 5.3 Flash LoRA, free tier | **$0** |
| C. Eval (a) Nexus Auto | existing plan |
| C. Eval (b) base GLM 5.3 Flash | **paid**: base-model sampling is always billed (and 403 on this key) |
| C. Eval (c) fine-tuned model | free only via checkpoint sampling *while the run is active*; afterwards **paid** per token |
| D. Use it in Blitz ("Blitz fine-tuned" lanes) | **paid** per token via Specialized Model Inference (and needs a key that may call explicit models) |

Rough size of the paid part, if you allow it: an eval of ~100 held-out prompts × 2 models ×
best-of-3 is about 600 calls × (~1.5k input + ~300 output tokens). That's about 0.9M input +
0.18M output tokens ≈ **$0.14 + $0.09 ≈ $0.25** at GLM 5.3 Flash rates. Product use costs the
same per-token rate for every fine-tuned lane.

## What's needed to continue

1. **A Fireworks key on a pay-as-you-go account** (payment method or credits), not only the
   Nexus plan: one that can call `accounts/fireworks/models/glm-5p3-flash` and your own
   `accounts/<id>/models/<lora>`. Put it in `.env` as e.g. `FIREWORKS_TRAINING_API_KEY` (Blitz
   would keep using the Nexus key for everything else).
2. **Your OK for the per-token charges above** (eval ≈ $0.25 one-off, plus normal per-token
   rates whenever the fine-tuned lanes are used).
3. `firectl` ≥ 1.8.15 (for `model load-lora --serverless`) and the Fireworks cookbook installed
   in a separate venv. Training runs in a local Python process for the whole job, so the
   machine has to stay on.

With those, the plan is unchanged: free GLM 5.3 Flash LoRA training on Blitz's verified tests
(dataset split by function), evaluation, then mixed swarm lanes.
