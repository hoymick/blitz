# Real-world check: Blitz on 10 recently merged open-source PRs

Not a bug benchmark: these PRs have **no known bug**. Each is a real merged change to logic with
tests, and we ran the PR bot's exact default command on it to see what Blitz reports. Everything
is published — PRs where Blitz found nothing, and PRs where it could not run at all.

- **Frozen list:** [`benchmarks/real_prs_cases.json`](../benchmarks/real_prs_cases.json), committed
  before any run (commit `a21c6c4`). Selection rule, command and checkout are in the file.
- **Results:** [`benchmarks/real_prs_results.json`](../benchmarks/real_prs_results.json); raw
  per-PR output and logs in [`benchmarks/real_prs_logs/`](../benchmarks/real_prs_logs/). The
  **rerun after the setup fixes** (only the 5 PRs that failed the first run) is in
  [`benchmarks/real_prs_rerun_results.json`](../benchmarks/real_prs_rerun_results.json) and
  [`benchmarks/real_prs_rerun_logs/`](../benchmarks/real_prs_rerun_logs/); the original results
  above are kept unchanged.
- **Command** (the PR bot's defaults in `action.yml`, `fix: comment`):
  `blitz run . --diff <base_commit> --swarm 3 --max-files 10 --budget-seconds 120 --fast --regression-pass --smart --fix --json <out>`
  on the PR's merge commit; model `auto`; run sequentially on Dec 20, 2026, 19:36–19:44 UTC.

## How the PRs were picked (fixed before any run)

Repos fixed first: Python — more-itertools, toolz, boltons, click, humanize, cachetools;
TypeScript — unjs/ufo, pathe, defu, citty (reserve, in order: destr, scule, rou3, ohash, std-env,
cookie-es, knitwork). Per repo: the most recently merged non-bot PR that changes ≥1 source file
and ≥1 test file, with ≤300 changed source lines, merged in 2026, and whose commit was never used
in an earlier benchmark. That skipped toolz #635, pathe #246, ufo #335 and defu #156 (already in
earlier benchmarks); ufo and defu were replaced from the reserve because their next qualifying PR
was from 2025 and 2024 (destr and scule also failed the 2026 rule; rou3 and ohash qualified).

## Results — all 10

| PR | Language | Status | Score before → after | Mutants on changed lines | Verified tests written | First verified | Wall time | AI calls | Tokens | Est. cost |
|---|---|---|---|---|---|---|---|---|---|---|
| [more-itertools #1338](https://github.com/more-itertools/more-itertools/pull/1338) | Python | incomplete (120 s budget ran out during fix; score not re-measured) | 90% → not re-scored | 10 tested: 9 caught, **1 missed** | **2** | 19.3 s | 122.0 s | 3 | 93,027 | $0.12 |
| [toolz #634](https://github.com/pytoolz/toolz/pull/634) | Python | **failed at baseline** (0 AI calls) | — | — | — | — | 4.4 s | 0 | 0 | $0 |
| [boltons #610](https://github.com/mahmoud/boltons/pull/610) | Python | completed | 64% → 79% | 14 tested: 9 caught, **3 missed**, 2 timeouts | **2** | 4.4 s | 118.9 s | 13 | 136,115 | $0.18 |
| [click #3929](https://github.com/pallets/click/pull/3929) | Python | **no changes to mutate** (0 AI calls) | — | — | — | — | 2.3 s | 0 | 0 | $0 |
| [humanize #514](https://github.com/python-humanize/humanize/pull/514) | Python | **failed at baseline** (0 AI calls) | — | — | — | — | 4.3 s | 0 | 0 | $0 |
| [cachetools #445](https://github.com/tkem/cachetools/pull/445) | Python | completed — **found nothing** | 100% → 100% | 1 tested: 1 caught, 0 missed | 0 | — | 66.5 s | 2 | 25,510 | $0.03 |
| [pathe #241](https://github.com/unjs/pathe/pull/241) | TypeScript | completed | 93% → 100% | 14 tested: 13 caught, **1 missed** | **1** | 5.9 s | 60.6 s | 6 | 76,739 | $0.10 |
| [citty #156](https://github.com/unjs/citty/pull/156) | TypeScript | completed | 12% → 25% | 8 tested: 1 caught, **7 missed** | **1** | 5.2 s | 66.1 s | 25 | 245,875 | $0.28 |
| [ohash #195](https://github.com/unjs/ohash/pull/195) | TypeScript | **failed at baseline** (0 AI calls) | — | — | — | — | 3.3 s | 0 | 0 | $0 |
| [rou3 #246](https://github.com/h3js/rou3/pull/246) | TypeScript | **failed at baseline** (0 AI calls) | — | — | — | — | 28.2 s | 0 | 0 | $0 |

"Verified test" = passes on the PR's code and fails on the planted mutant it targets (Blitz's
two-way rule). Est. cost is from published Fireworks rates (same estimate as
[docs/results.md](results.md)). **5 of 10 ran to a result; 5 stopped at setup/baseline before any
AI call.** Across the 5 that ran: 49 AI calls, 577,266 tokens, est. $0.71, 7.8 minutes total.

## What Blitz found, PR by PR

**more-itertools #1338 — "Fix replace() leaking a padding value for an empty iterable"** (7 source
lines). Score 90%: 1 of 10 mutants missed — `more.py:3512`, `repeat(_marker, window_size - 1)` →
`window_size + 1`. Two verified tests: the one-shot regression test (tests `replace()` on empty
and short iterables, asserts no padding or sentinel leaks) and one swarm test for the missed
mutant. **Caveat on the swarm test:** it uses a custom `int` subclass (`WeirdWindowSize`) whose
`__sub__`/`__add__` return different values on the first call, so it fails on the mutant because
of the subclass trick rather than because a real caller would see a difference — with ordinary
integers the extra markers are stripped. The budget ran out during the fix stage, so the score
was not re-measured after the tests.

**toolz #634 — failed at baseline, before any AI call.** toolz derives its version from git tags
at build time (`setuptools-git-versioning`). Blitz installs the project's metadata from a
throwaway copy without `.git`, so `toolz.__version__` is `0.0.1` and the project's own
`test_has_version` fails. The same would happen in the PR bot's CI. Blitz limitation, not a PR
problem.

**boltons #610 — "October PR sweep follow-up"** (5 source files). Score 64%: 14 tested, 9 caught,
3 missed, 2 timeouts.
- Missed, runtime behaviour: `urlutils.py:1229`, `E.items(multi=True)` → `multi=False`. Blitz
  tried 3 candidates for it and none verified (the unverified attempt is in the raw output).
  **No test delivered for this one.**
- Missed, docstring only: `timeutils.py:118–119`, the URL and wording inside `isoparse`'s
  docstring. Blitz wrote 2 verified tests for these — both assert text inside `isoparse.__doc__`.
  They meet the two-way rule, but they test documentation text, not behaviour: low value.
- Timeouts (not judged): `ioutils.py:464` (`if length == 0:` → `!= 0`) and `dictutils.py:325`
  (`E.items(multi=True)` → `E.iteritems(multi=True)`).

**click #3929 — "Remove deprecations 9.0".** The PR only deletes deprecated code: 230 deleted
source lines, 0 added or modified source lines. There is nothing on the changed lines to mutate,
so Blitz reports "No source files to mutate in the diff" (`no_changes`). Correct outcome for a
pure-deletion PR.

**humanize #514 — failed at baseline, before any AI call.** `humanize/_version.py` is generated
at build time (hatch-vcs) in the temp build copy, not in the workspace copy imported at test
time: `ModuleNotFoundError: No module named 'humanize._version'`. Blitz limitation.

**cachetools #445 — found nothing.** Score 100%: the changed lines produced 1 mutant and the
existing tests caught it. 0 verified tests, 66.5 s, 2 calls. A clean result.

**pathe #241 — "fix(resolve): preserve UNC prefix".** Score 93%: 14 tested, 13 caught, 1 missed —
`src/_path.ts:284`, `if (dir === "." && !normalizeWindowsPath(p)...includes("/"))` → `||`.
Blitz wrote 1 verified test: `parse("./myfile.html").dir` is `"."` even though the path contains a
slash (existing tests never checked this). Score after: 100%. **This is the clearest useful hit:
a real missed behaviour with a verified regression test.**

**citty #156 — "feat(default): support default sub command".** Score 12%: 8 tested, 1 caught,
7 missed. **6 of the 7 misses are type-only edits in `src/types.ts` line 102**
(`default?: Resolvable<string>` → `default: …`, `string`, `Resolvable<number>`, `string[]`,
`Awaitable<string>`, renamed `defaults?`). Vitest runs transpile-only, so no runtime test can
catch them — a TypeScript mutator limitation (type-level mutants are counted as missed). The 1
runtime miss is `src/command.ts:84`, `else if (!cmd.run)` → `else if (cmd.run)`: a parent command
that has both subcommands and its own `run` never ran its main command. Blitz wrote 1 verified
test for it; score after 25% (2 of 8).

**ohash #195 — failed at baseline, before any AI call.** `test/bundle.test.ts` builds the package
with esbuild and resolves its own name `ohash/crypto`, which needs the package installed or linked
in `node_modules`; the baseline test run fails on that.

**rou3 #246 — failed at baseline, before any AI call.** `test/find-all.test.ts` throws
`'toMatchFileSnapshot' cannot be used without test context` (an unhandled rejection) under
Blitz's Vitest run, so the baseline fails.

## Honest summary (first run — see the rerun below for the 5 that failed)

- **5 of 10 PRs could be checked at all.** The other 5 stopped before any AI call: 3 because
  Blitz's setup could not run the project's own test suite in its workspace (toolz, humanize,
  ohash), 1 because of a Vitest incompatibility (rou3), 1 because the PR only deletes code (click).
  These are Blitz limitations or correct no-ops, and all cost 0 tokens.
- **Of the 5 checked, 4 had at least one mutant the tests missed; 1 (cachetools) was clean.**
- **Useful outcome (real missed behaviour + a verified test): pathe #241 and citty #156.** On
  citty, 6 of the 7 reported misses are type-only mutants that no runtime test can catch, so the
  raw score (12%) overstates the gap.
- **Weak outcomes, published as they are:** boltons' 2 verified tests assert docstring text and
  its real missed mutant got no test; more-itertools' swarm test relies on an `int` subclass trick
  (its one-shot regression test is a normal test of the changed behaviour).
- **Limitations this surfaced in Blitz:** metadata installs that need `.git` or generate files at
  build time (toolz, humanize); self-referencing package names in a bundle test (ohash); a Vitest
  snapshot API failing under Blitz's runner (rou3); TypeScript type-level mutants counted as
  missed (citty); docstring mutants accepted as worth testing (boltons). None was fixed or rerun
  for this report.

---

## Rerun of the 5 failed PRs, after the setup fixes (Dec 20, ~20:39 UTC)

Two fixes, prompted by the first run's failures ([commit `2824dad`](https://github.com/hoymick/blitz/commit/2824dad)):
version metadata is now built with the checkout's `.git` (so `setuptools-git-versioning` /
`hatch-vcs` see the git tags instead of falling back to `0.0.1`) and generated `_version.py`
files are copied into the workspace; and a baseline that fails no longer aborts the run — the
already-failing tests are **quarantined** (excluded from mutant judging, so mutants are judged
only by tests that pass on the original code, listed in the run and report as "failed before
Blitz ran"). The run still aborts if no test passes at all. Same frozen list, same command, same
120 s budget. The original results above are unchanged.

| PR | Status (first run → rerun) | Rerun: score, mutants on changed lines | Verified tests | Quarantined (failing before Blitz ran) | Wall time | AI calls | Tokens | Est. cost |
|---|---|---|---|---|---|---|---|---|
| [toolz #634](https://github.com/pytoolz/toolz/pull/634) | baseline fail → **completed** | 86% → 100% · 14 tested: 12 caught, **2 missed** | **3** (2 swarm + 1 regression) | none (the `.git` fix made the baseline green) | 107.5 s | 8 | 184,856 | $0.20 |
| [click #3929](https://github.com/pallets/click/pull/3929) | no changes → **no changes** (unchanged, correctly: the PR only deletes code) | — | — | — | 0.4 s | 0 | 0 | $0 |
| [humanize #514](https://github.com/python-humanize/humanize/pull/514) | baseline fail → **incomplete** (budget ran out during fix) | 83% · 6 tested: 5 caught, **1 missed** | 0 (the one candidate was rejected) | none (the `_version.py` overlay made the baseline green) | 123.5 s | 4 | 21,622 | $0.05 |
| [ohash #195](https://github.com/unjs/ohash/pull/195) | baseline fail → **completed** | 100% · 16 tested: 16 caught, 0 missed — **found nothing** | 0 (nothing missed) | **3 test files**: `test/hash.test.ts`, `test/serialize.test.ts`, `test/bundle.test.ts` | 54.5 s | 3 | 34,709 | $0.05 |
| [rou3 #246](https://github.com/h3js/rou3/pull/246) | baseline fail → **incomplete** (budget ran out during mutation) | 50% · 6 tested: 3 caught, 0 missed, **3 timeouts**, 10 deferred | 0 (nothing missed among the judged) | **1 test file**: `test/wpt.test.ts` | 123.0 s | 3 | 83,475 | $0.07 |

**After the setup fixes, 9 of 10 PRs run to a result** (the first run: 5 of 10); click still
correctly reports `no_changes` for a pure-deletion PR. The rerun used 18 AI calls, 324,662
tokens, est. $0.37.

Per PR:

- **toolz #634 — the clearest gain.** The baseline is now green (the build saw `.git`, so
  `toolz.__version__` is the real `1.1.0+…` and the project's `test_has_version` passes). Score
  86%: 2 missed mutants, both the same boundary — `functoolz.py:10` and `:632`
  `if sys.version_info >= (3, 14):` → `>`. Blitz wrote **3 verified tests** (two swarm tests that
  force `sys.version_info` to exactly `(3, 14)`, plus the one-shot regression test for the changed
  behaviour), first verified at 12.9 s; score after 100%.
- **humanize #514 — runs, but did not finish the fix.** The baseline is green (the generated
  `src/humanize/_version.py` was copied into the workspace). 6 mutants: 1 missed
  (`filesize.py:8`, `_gettext_noop as N_` → `_gettext`). The one fix candidate was rejected (it
  did not verify), and the 120 s budget ran out during the fix stage — no verified test delivered.
- **ohash #195 — runs, and finds nothing to complain about.** The discovery run showed
  **3 test files** already fail on the unmodified code in this environment (`test/hash.test.ts`,
  `test/serialize.test.ts`, `test/bundle.test.ts` — they build/import the package by its own
  name). They are quarantined; the remaining suite (20 tests) passes and catches all 16 mutants on
  the changed lines: score 100%, nothing to fix.
- **rou3 #246 — runs, but the suite is too big for the 120 s PR budget.** The real baseline
  failure is `test/wpt.test.ts` (Node's `URLPattern` differs; with `--bail=1` this surfaced as the
  misleading `toMatchFileSnapshot` error in the first run). It is quarantined; the remaining suite
  is 3,705 tests and the baseline alone took 70.4 s of the 120 s budget, so judging stopped after
  6 of 16 mutants (3 caught, 3 timeouts, 10 deferred). Incomplete, published as such — the
  deeper scan (`budget-seconds: ""`) is the documented answer for a suite this size.

## Noise mutants excluded from the score: rerun of boltons #610, citty #156 and pathe #241 (Dec 20, ~22:15–22:25 UTC)

Change (commits `b564d25`, `04aee2d`): mutants that cannot change runtime behaviour are no
longer counted as missed behaviour. **Docstring/comment-only mutants** (Python: same AST with
docstrings stripped; TypeScript: same token stream) and **TypeScript type-only mutants** (same
runtime AST after erasing pure type syntax) are **excluded from the behaviour score**, not
judged, and every report shows how many were excluded and why: `excluded: docstring-only`, or
`excluded: type-only, not checked by a runtime test runner`. Type-only mutants are judged
normally only when a type checker actually evaluates them: vitest with `typecheck.enabled: true`
**and** type tests (`*.test-d.*`) or an explicit typecheck `include`, or jest with ts-jest. Same
frozen list (`benchmarks/real_prs_cases.json`), same PR-bot command, same 120 s budget. The
original results above are unchanged.

Why these three: the first run counted **2 docstring-only smart mutants** on boltons #610 (Blitz
then wrote 2 tests asserting the docstring text) and **6 type-only smart mutants** on citty
#156's `src/types.ts` (a runtime test runner cannot catch them). pathe #241 had no noise mutants
and was rerun as a control.

| PR | Original run (kept above, unchanged) | Exclusion rerun (Dec 20) |
|---|---|---|
| [boltons #610](https://github.com/mahmoud/boltons/pull/610) | completed · 64% → 79% · 14 counted: 9 caught, 3 missed, 2 timeouts · 5 missed incl. **2 docstring-only** · 2 verified tests (both asserting docstring text) · 13 calls, 136,115 tok, est. $0.18 · 118.9 s | **incomplete** (budget ran out during fix) · **50%** · 18 counted: 9 caught, 7 missed, 2 timeouts · **0 excluded** (this run's AI proposed no docstring mutants; all its smart mutants were runtime changes on `urlutils.py:1229`) · **0 verified tests**, 7 bugs deferred · 24 calls, 231,629 tok, est. $0.20 · 122.7 s |
| [citty #156](https://github.com/unjs/citty/pull/156) | completed · 12% → 25% · 8 counted: 1 caught, 7 missed · 7 missed incl. **6 type-only** · 1 verified test · 25 calls, 245,875 tok, est. $0.28 · 66.1 s | **incomplete** (budget ran out during fix; re-score skipped) · **50%** · **8 counted**: 4 caught, 3 missed, 1 timeout · **6 excluded: type-only, not checked by a runtime test runner** · **3 verified tests** (first at 4.9 s) · 12 calls, 79,510 tok, est. $0.08 · 122.2 s |
| [pathe #241](https://github.com/unjs/pathe/pull/241) | completed · 93% → 100% · 14 counted: 13 caught, 1 missed · 1 verified test · 6 calls, 76,739 tok, est. $0.10 · 60.6 s | **completed** · **92% → 100%** · 13 counted: 12 caught, 1 missed · **0 excluded** · 1 verified test (first at 4.2 s) · 6 calls, 78,395 tok, est. $0.09 · 57.4 s |

Rerun totals: 42 calls, 389,534 tokens, est. $0.37. Raw files:
[benchmarks/real_prs_exclusion_results.json](../benchmarks/real_prs_exclusion_results.json),
[benchmarks/real_prs_exclusion_logs/](../benchmarks/real_prs_exclusion_logs/).

Per PR:

- **boltons #610 — no noise mutants this run; the fix stage ran out of budget.** 18 mutants
  (12 from AI): 9 caught, 7 missed, 2 timeouts, score 50%. All 7 missed mutants are runtime
  changes (6 on `urlutils.py:1229`, `update_extend` iterating `E.items(multi=True)`), so 0 were
  excluded — AI smart mutants vary between runs, and this time it proposed none on the docstring.
  The fix stage spent its 24 calls on those 7 bugs; every candidate was rejected (e.g. tests that
  call `update_extend(qpd)` on itself did not fail by assertion on the mutant), and the 120 s
  budget expired before any test was verified: **incomplete, 0 verified tests, 7 bugs deferred**.
  The original run's 2 verified tests asserted docstring text — the kind of test the exclusion
  change now prevents (docstring mutants are never judged or offered to the fixer).
- **citty #156 — 6 type-only mutants excluded; 3 verified tests.** 14 mutants planned: 8 runtime
  mutants on `src/command.ts` counted (4 caught, 3 missed, 1 timeout → 50%) and 6 type-only
  mutants on `src/types.ts:102` excluded (`default?: Resolvable<string>` → `Resolvable<number>`,
  `Resolvable<boolean>`, `string`, required, `defaultValue`, `Resolvable<string[]>`). The CLI
  summary prints: `4 caught · 3 missed · 1 timeout · 8 mutants (6 🧠 AI) · 6 excluded: type-only,
  not checked by a runtime test runner`. Note on the type checker: citty's own `pnpm test` runs
  `tsgo --noEmit`, but Blitz runs `vitest run`; citty's `vitest.config.ts` sets
  `typecheck: { enabled: true }` yet the repo has no `*.test-d.*` type tests and no explicit
  typecheck include, so vitest evaluates no type tests and the type-only mutants stay excluded.
  Three verified tests (first at 4.9 s), one per missed runtime bug:
  - `#1 src/command.ts:84` `} else if (!cmd.run) {` → `} else if (cmd.run) {`:
    `expect(result).toStrictEqual({ result: "main" })` after `runCommand(command, { rawArgs: [] })`
    on a command with `subCommands` and its own `run` handler.
  - `#4 src/command.ts:64` `} else {` → `} else if (cmd.default) {`:
    `await expect(runCommand(command, { rawArgs: [] })).rejects.toThrow("No command specified.")`.
  - `#7 src/command.ts:84` `} else if (!cmd.run) {` → `} else if (!cmd.default) {`:
    `await expect(runCommand(command, { rawArgs: [] })).resolves.toEqual({ result: "main" })`.
  Each passes on the PR's code and fails by assertion on its mutant; the re-score did not run
  (budget expired during the fix stage), so there is no score-after.
- **pathe #241 — control: nothing excluded, same outcome.** 13 counted mutants: 12 caught,
  1 missed (`src/_path.ts:284` `&&` → `||`, the same mutant as the first run) → 92%; 1 verified
  test, first at 4.2 s: `expect(parse("./foo").dir).toBe(".")` — breaking input `parse("./foo")`
  → original `{"root":"","dir":".","base":"foo","ext":"","name":"foo"}` vs mutant
  `{"root":"","dir":"","base":"foo","ext":"","name":"foo"}`; score after 100%. (13 vs 14 counted,
  92% vs 93% and the input string are the AI's run-to-run variation; no noise mutants in either
  run.)

---

[← Back to the README](../README.md)
