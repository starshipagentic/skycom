# Runtime improvement, separate from teacher repairs

The original tool oversight was structural: executable tools and a handwritten model prompt were maintained independently. Existing tests exercised particular workflows and entry points, not correspondence between the whole ordinary tool reference and dispatch. The fix is `skycom tools audit`: the ordinary controller now appends every packaged tool's own CLI help, and checks coverage before contacting a model. AX dispatch verbs are compared against its actual `COUNTS` registry plus `run`. The audit also recognizes current command-dispatch branches and argparse choices, and generates missing option documentation from parser declarations. It found and repaired five missing Chrome commands and exposed dlaya’s JEV endpoint/model options. This is a practical check of the current dispatch idioms, not a formal proof of every possible future code path. Scoped Chrome/JEV controllers intentionally expose a restricted surface and are not claimed covered by this ordinary-controller audit. Installed dependencies are listed separately from untested runtime permissions.

## Executable loop

```sh
skycom learn run --profile winnow --cycles 1
skycom learn status
```

The configured local model proposes a concise **instruction patch**, not executable code. The first adapter is Calculator. Its native action restrictions, focus checks, independent arithmetic oracle and completion gate cannot be changed by the proposal.

Each episode:

1. Freeze source fingerprint, baseline patch and twelve development cases. Seal a disjoint twelve-case holdout before asking for a proposal.
2. Measure the baseline and give the proposer only development inputs, labels and baseline results.
3. Ask the local model for a hypothesis and reusable instruction. Feed prior rejected development results into subsequent proposals; held-out labels never enter that feedback. Permit an explicit no-change decision when no supported correction exists. Save its raw response and exact candidate hash.
4. Compare baseline/candidate on development cases in randomized paired order. A regression rejects the candidate without opening the holdout.
5. Evaluate the selected candidate on the sealed holdout. Require zero paired regressions, positive improvement, and a one-sided exact paired sign-test p below a prospectively recorded threshold. Successive holdout tests spend alpha as .05 / (k × (k + 1)); the first threshold is .025. Earlier development-only rejections do not consume a holdout test. Ties are not improvement. This statistic describes the fixed cases; the numeric-instance holdout reuses six state templates and does not establish cross-template or cross-app generalization.
6. Only a qualifying candidate proceeds to three matched live Calculator expressions per arm, using the existing Choose/Execute/Complete verifier. All live outcomes must pass. Timing is recorded; speed alone does not trigger promotion.
7. Promote the exact patch for the exact model/endpoint and source fingerprint only after all gates pass. Preserve the previous champion. Normal matching Calculator tasks load an eligible champion automatically; source changes invalidate it. Rejected candidates never change production behavior.

`--no-live` allows decision-only experiments but can never promote. `--cycles N` runs a bounded series with fresh held-out instances per cycle. Reports are saved incrementally under `~/.local/state/skycom/improvement/episodes`; interrupted or failed episodes remain explicit. The Foundation page shows running counts, hypothesis, paired scores, uncertainty, and acceptance/rejection reasons.

## What this is and is not

This is automatic proposal, evaluation and gated prompt adaptation. It is more than remembering successes, but it is not model-weight training, autonomous source repair, or a completed learning system for every Foundation area. Teacher work is still required to define trustworthy task-family adapters and independent outcome checks. There is currently one such improvement adapter here; procedural maintenance and the older strategy-retention counter remain separate mechanisms.

The installed `skycom-improvement-loop` skill guides teacher work. Its source is `skills/skycom-improvement-loop/SKILL.md`. The running Python loop does not depend on a teacher reading the skill or editing a candidate between trials.

## Live bakeoff and feedback loop

`skycom learn live --profiles winnow qwen36` replays the eight saved candidate instructions through real desktop workers. `--candidates PATH` selects a different shootout summary; `--rounds 1` or `2` bounds revision attempts. `--revise-report PATH --proposer-profile qwen36 --profiles winnow` changes the proposer while retaining Winnow as executor. The adapter currently available is `--adapter calculator`.

The runner has a 17-minute desktop cutoff from its start timestamp and reserves reporting time. Passing an earlier `--started` epoch includes setup time in that budget. It uses bounded worker timers, action cleanup and desktop ownership. Candidate comparison is allowed independently of promotion, so offline ties no longer prevent real testing. No live pilot changes the production champion.

Adapters supply fixtures, observations, execution, verification, cleanup, development cases and fresh revision cases. The scheduler and compact receipt feedback are shared. A failed candidate can produce another model-authored instruction; a repeated failure ends the branch. This is a reusable boundary with one implemented app, not proof that other applications learn automatically. See the October 12 live bakeoff diary for successes, rejected proposals, context overflow, source epochs and limits.
