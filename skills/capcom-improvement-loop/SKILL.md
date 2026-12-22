---
name: skycom-improvement-loop
description: Repair and improve SkyCom computer-control tasks using model-visible tool audits, separate decision/action/outcome evidence, and bounded model-proposed experiments with held-out and live promotion gates. Use when extending or diagnosing SkyCom reliability and learning, not for ordinary one-off desktop requests.
---

# SkyCom improvement loop

Work in the actual SkyCom checkout; the current development checkout is `/Users/t/dev/skycom`. Read its `docs/self-improvement.md` and the relevant task contract before proposing a change. User authorization persists, but a new task family does not acquire permission for unrelated accounts, privileged operations, or destructive changes.

## Diagnose without inflating evidence

- Run `skycom tools audit`. The ordinary model prompt must derive its tool reference from packaged CLI help. Check a scoped controller against its declared action surface; it intentionally need not expose every tool.
- Separate **Choose** (model proposal), **Execute** (tool action and observed state transition), and **Complete** (independent whole-request outcome). A zero process exit, OCR text in the terminal, or a model's DONE cannot substitute for application-bound evidence.
- Preserve failed proposals and human interventions. A successful recovery is useful but does not erase the original decision failure.
- Freeze code during a measured run. If code changes, invalidate that comparison; never compare convenient fragments from different builds as one experiment.

## Teacher work versus the runtime loop

Teacher responsibilities: define an independently checkable task contract; implement missing general primitives; identify explicit failure modes; create a bounded adapter and honest labels. Do not hide an authored procedure inside a model-intelligence score.

Runtime responsibilities: collect receipts; ask a local model to propose a bounded instruction change from development evidence; compare candidate and baseline in randomized paired order; use a sealed held-out set only after candidate selection; require live end-to-end checks before promotion. Generated text may advise a controller but cannot change tool guards, verifiers, permission boundaries, or execute itself.

Use `skycom learn run --profile winnow --cycles 1` for the implemented Calculator adapter. It uses the configured local endpoint, not a new cloud service or model download. `skycom learn status` reports accepted and rejected episodes. Add new task-family adapters to this process as their independent outcome checks become available; Calculator evidence is not evidence for Gmail or authentication.

## Reporting and promotion

- Record hypothesis, model/configuration, source fingerprint, cohort, case split, raw proposals, paired scores, times, uncertainty, and every remaining blocker.
- Choose the candidate using development data. Do not feed held-out labels into the same candidate and then call that set held out. Repeated cycles need fresh held-out cases.
- A rejected candidate is a completed experiment, not an improvement. Never weaken acceptance rules to manufacture a promotion.
- Distinguish automatic retention/retrieval, automatic prompt proposal/evaluation, automatic promotion, coding-agent repair, and weight training. State which actually occurred.
- Update the Foundation website and diary from the recorded receipts. Preserve earlier failures. Do not inflate the nine-area radar using a supplemental gate or model-free baseline.
