# Bounded login learning loop

`bench/login_learning_loop.py` coordinates model-authored proposals and actual isolated Chromium executions. It is a login adapter, not a universal desktop learner. It does not access personal Chrome or Paylocity and cannot promote a production instruction.

The runner consumes existing development journals and a previously tested instruction. The proposer receives real failures, available structured actions, previous instruction outcomes, and validation feedback. `--semantic-context` maps recorded action targets to their actual labels and states while omitting ephemeral field IDs; raw evidence remains unchanged. The execution controller still receives live target references.

Each admitted proposal runs against the incumbent on redirect login and stale-username replacement. Two repeats per task and randomized arm order are defaults. Every trial uses the ordinary structured controller, real browser actions, independent server outcomes, and separate Choose/Execute/Complete metrics. Artifact paths connect the campaign to each trial's commands and receipts.

Development retention requires equal trial counts, more clean finishes overall, and no task losing clean finishes. A partial improvement can qualify for further development; perfect scores are not required. This small-sample comparison is not statistical proof or sealed held-out qualification. Production promotion is always false in this adapter.

The runner can perform up to three rounds. After failures it feeds candidate failures and the preceding proposal into the next round. Invalid instructions containing observed field IDs are not executed; their validation errors go to the next proposal. An abstention stops the campaign. A command error or timeout stops with an error record. Interruptions are recorded explicitly. A process handle must still be checked before claiming a recorded running campaign is live.

Example (paths must point to existing owned experiment artifacts):

```sh
python -m bench.login_learning_loop \
  --output /path/to/new-campaign \
  --episode /path/to/failed-run \
  --episode /path/to/another-failed-task \
  --incumbent /path/to/tested-instruction.json \
  --incumbent-results /path/to/tested-run \
  --profile gemma4 --proposer qwen36 \
  --semantic-context --rounds 2 --repeats 2
```

October 14 evidence: an earlier instruction improved Gemma's redirect development runs from0/3 to2/3, but failed stale-username replacement. A subsequent semantic-context proposal passed validation yet lost the randomized-order comparison: incumbent2/2 versus candidate0/2 on redirects; both0/2 on replacement. The runner retained the incumbent and did not promote anything. Improving the learner remains unfinished.

### Learning from production CLI receipts

`bench.login_proposal` accepts both multi-trial fixture reports and single-trial production CLI reports. CLI evidence must include exactly one task journal, matching model identity and a passed artifact secret scan. Decisions and refusals come from that journal, not report estimates.

Use `--include-recovery` to include completed tasks with refusals or an explicit recovered score. The proposal receives completion, cleanliness, actual observations, actions and refusal reasons together; a successful result remains successful. The automatic loop enables this option and carries non-clean candidate trials into its next round. Clean successes alone do not create invented failure feedback.

For example, a production CLI replacement task completed after one redundant username-fill proposal was blocked. This recorded recovery can now seed a model-authored instruction proposal. A proposal still requires real paired execution before any retention, and development retention is not production promotion.

Paired revision feedback now includes every tested variant and both baseline/candidate arms, with completion, clean/recovered metrics, refusal counts and timings. The next round consumes the entire preceding round report, not only its first candidate trial. Invalid proposals receive validation feedback without claiming they were executed. This preserves the distinction between a patch that completes tasks and a patch that actually improves them.
