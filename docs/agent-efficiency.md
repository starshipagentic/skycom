# Agent completion, recovery and efficiency

Never interpret a strict Choose failure as proof that the agent cannot finish.
The controller can reject a command, return feedback, and let the model try again
within the same eight-decision trial. Each model response consumes a step,
including greetings, invalid commands and premature claims of completion.

Keep the existing independent Choose / Execute / Complete checks, then report:

- **Command admission:** dispatched RUN commands divided by proposed RUN commands.
  Admission proves that the command passed the tool contract, not that it was a
  sensible action in the current state.
- **Protocol errors:** replies that are not one RUN, DONE or FAIL line. These are
  separate from rejected commands. A greeting costs a step but is not a bad tool call.
- **Clean completion:** the whole task passed, Choose passed, and no recorded
  protocol, command, tool or premature-DONE error occurred.
- **Recovered completion:** the whole task passed after a recorded error. This
  credits recovery without erasing the error. Unrecorded semantic errors cannot
  be inferred from these traces.
- **Efficiency:** model steps, dispatched tool calls, rejections, first-reply
  classification, model time, task time, fixture time and total trial time.
  Task time minus model time includes observation and orchestration, not just tools.
- **Coverage:** blocked or unstarted trials remain visible. A missing measurement
  is not a zero-second successful task. Report medians for all measured trials
  and successful trials separately, so fast failures cannot masquerade as speed.

`python -m skycom.agent_metrics REPORT.json --output metrics.json` projects these
metrics without executing anything or rewriting the original task outcomes.
Every per-trial metric can be traced back to the original events.

For an installed checkout with the live-learning adapter, repeat the original
twenty-trial matrix with selected profiles:

```sh
python scripts/repeat_agent_bakeoff.py /path/to/report.json --profiles winnow qwen36 --minutes 17
```

This uses real Calculator actions and fresh fixtures, keeps the original candidate
instructions and independent verifier, and does not promote a candidate. It is
a repeated development experiment, not a held-out test of general capability.
Model inference runs through the configured profiles; no model is downloaded.

Report learning separately: a model recovering inside a task is not evidence that
it learned a durable improvement for its next task. That requires a tested,
retained instruction or procedure change and a later independent comparison.
