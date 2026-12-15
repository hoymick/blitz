# Blitz — Feature: Blitz trains its own test-writer model (Fireworks fine-tuning)

Goal: turn the verified tests Blitz produces into training data, fine-tune a small
open model on Fireworks, serve it, and PROVE (with measured numbers) whether it writes
verified tests better/faster/cheaper than the base model. Keep everything working.

## 0. Research first (do not guess APIs)
- Read the current Fireworks docs (docs.fireworks.ai) for: supervised fine-tuning (SFT)
  dataset format, how to create a fine-tuning job (REST API and/or `firectl`), which base
  models are eligible (look for GLM-5.3-Flash and the free-training offer), and
  "Specialized Model Inference" (serverless LoRA serving, GA Dec 9 2026).
- Confirm whether the account behind FIREWORKS_API_KEY can run fine-tuning and whether it is
  FREE for the chosen base model. If ANY charge would apply, or the Nexus account can't do
  it, STOP this feature and tell me exactly what is needed (do not spend money).
- Write findings to docs/finetune-notes.md with links.

## A. Dataset builder (commit: "Finetune: dataset from verified tests")
1. `finetune/build_dataset.py`: generate many training cases by running Blitz's own
   pipeline (AST + smart mutants → swarm → two-way verification) over:
   - the 4 examples, plus 30–60 extra small Python functions in `finetune/corpus/`
     (write a varied corpus: string utils, math, dates, validation, data structures,
     pricing rules, parsers), each with deliberately weak tests.
2. Each sample = prompt (original code, existing tests, mutated line) → completion (the
   WINNING verified test only). Only verified tests are used. Dedupe. Chat JSONL format as
   required by the docs.
3. Split by FUNCTION (not by sample) into train / eval (80/20) so eval is truly held out.
   Save stats (counts, avg lengths) to finetune/dataset_stats.md.

## B. Train + serve (commit: "Finetune: job + deployment")
1. `finetune/train.py`: upload dataset, start the SFT/LoRA job on the eligible base model,
   poll status, save the resulting model id to finetune/model.json (no secrets).
2. Serve it via Specialized Model Inference (serverless LoRA) per the docs; record the
   model id used for inference.

## C. Evaluation — real numbers only (commit: "Finetune: eval results")
1. `finetune/eval.py`: on the held-out eval set, run test writing with (a) Nexus Auto,
   (b) the base model, (c) the fine-tuned model. Same prompts, 1 attempt each, then also
   best-of-3. Measure: verified rate per attempt, avg ms, avg output tokens, est. cost.
2. Save a table to finetune/results.md. If the fine-tuned model is NOT better, say so
   honestly — still useful (cheaper/faster?).

## D. Product integration (commit: "Finetune: use in Blitz")
- Settings option "Test writer model": Nexus Auto (default) | Blitz fine-tuned.
- In swarm mode, optionally mix lanes: e.g. 3 lanes Nexus Auto + 2 lanes fine-tuned; the
  race UI labels which lane used which model, so the speed/quality difference is visible.
- Landing page: a "Blitz learns" section showing the eval table (real numbers) and the
  loop: verified tests → dataset → fine-tune → better tests.
- README section "Self-improving test writer".
