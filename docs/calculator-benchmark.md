# Calculator is an end-to-end gate

Run `skycom bench calculator --profiles winnow` for real native trials. Trials start at 778 or an unfinished 777+1 expression; alternate trials put Finder in front. Each trial asks the model to clear and calculate fresh arithmetic, observes every action, then independently reads the Calculator answer through its accessibility tree. The expected answer is computed outside the controller. Global OCR and the terminal are not answer sources.

Three independent verdicts:

- **Choose:** the model selected supported app-targeted commands, cleared before typing, entered the requested expression, and proposed no rejected actions. Recovery after an invalid decision does not erase that failure.
- **Execute:** successful tool returns, observed zero after clear, observed typing, Calculator foreground after actions, and correct app-scoped display. A subprocess exiting zero alone does not pass.
- **Complete:** the verified-outcome controller terminates successfully and independent Calculator readback equals the expected result with Calculator foreground.

Full pass requires all three. The original owner-run 123+456 attempt was a failed, human-assisted run. It is not converted into a timed benchmark result.

The model chooses commands; Python binds the expression parameter and performs setup, command validation, observations, arithmetic oracle, grading and evidence storage. Once independently verified clear/input/result conditions hold, code completes the bounded request without asking the model to agree with arithmetic. An unsupported DONE cannot skip those conditions. This arm is generative local-model control, not JEV candidate scoring. Calculator's scoped command surface is deliberately small. This is a bounded arithmetic contract, not general native-app competence. Unsupported freeform Calculator tasks do not acquire an automatic arithmetic oracle.

## Experience loop

Each finished trial first saves its receipt, then updates per-model strategy memory. Two independently verified passes enable retrieval; two consecutive failures disable it. Future Calculator arithmetic tasks retrieve the eligible strategy automatically. The template is authored, not a newly generated algorithm or trained weights. Source repairs remain coding-agent-assisted. Retention and retrieval are observable; a speed or accuracy benefit requires matched trials and is not assumed.

Private evidence is under `~/.local/state/skycom/bench/calculator/`. Each trial records model proposals, rejected actions, tool results, app readbacks, timings, and memory state. The Foundation page shows sanitized results separately; Calculator does not inflate the nine-area radar.

All benchmark adapters should retain these three verdicts and independent postconditions. Older adapters that measure only selection or authored execution remain labeled as such; this change does not retroactively qualify them as whole-request tests.

The standard `skycom bench run` default case list now includes `calculator`. Its worker records Choose/Execute/Complete and labels this arm generative even when other cases in the same suite use JEV. Direct-only suites record a missing-model blocker for this model-control case.
