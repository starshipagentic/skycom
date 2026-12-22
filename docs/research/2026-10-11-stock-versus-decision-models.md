# Stock models versus decision specialists: what Skycom has established

Checked 2026-10-11 against the immutable `v1-all-models` receipts, and fetched
Benchmark Heaven's published v1.6.1 export again. This is not a ranking of
arbitrary computer-control ability.

## Matched local evidence

All configurations below ran the same ten fixed Skycom cases three times using
the same generic llama.cpp native JEV tree protocol on Bertha. Thirty attempts
means ten distinct cases, not thirty different user journeys.

| Configuration | Passed / attempts | Interpretation |
|---|---:|---|
| Stock Gemma E4B Q4 | 30/30 | Compact, successful baseline |
| Gemma E4B JEV tune Q4 / f16 | 30/30 each | Ties stock; no observed accuracy advantage |
| Stock Ministral 3B f16 | 27/30 | Better than its tested JEV tune |
| Ministral 3B JEV tune f16 | 18/30 | Tuning did not transfer to these cases |
| Stock Ministral 3B Q4 | 18/30 | Quantization changes the comparison |
| Ministral 3B JEV tune Q4 | 18/30 | Ties the matching stock quantization |
| Stock LFM 350M Q4 / f16 | 9/30 each | Neither stock configuration is adequate |
| LFM 350M JEV tune Q4 / f16 | 3/30, 6/30 | Worse than matching stock configurations |
| Stock Qwen 27B Q4 / Q8 | 30/30 each | Successful, larger baseline |
| Ornith 9B Q4 / 35B Q4 | 30/30 each | Ties successful stock models |
| Winnow 12B Q8 | 27/30 | Generic tree protocol only |
| d1 3B Q8 | 21/30 | Generic tree protocol only |

Winnow and d1's intended specialist readout protocols were not evaluated by this
sweep. H2O, Quyet and Decider safetensors were excluded from this GGUF run. These
results cannot establish that stock models beat those systems as designed.
The 35B Ornith Q8 configuration hit memory admission blocks in 20 attempts;
resource blocks are not bad model decisions.

## What the new names represent

The [published Benchmark Heaven export](https://benchmarkheaven.com/api/decision-results/jevbench/v1.6.1/json)
identifies Quyet, decisio, deck and Rene as Gemma 31B-based systems, Bobcat as
Gemma 26B with adapters, and H2O Lightning as a Qwen 3.5 4B fine-tune. Some change
weights; some chiefly change serving, prompts and probability readout. The new
names therefore do not necessarily represent new base-model families.

In this pinned export, Quyet leads open-weight **capability** at 81.69. H2O
Lightning leads open-weight **composite** at 72.52. Capability averages
intelligence and calibration within eligibility caps. Composite combines
intelligence, calibration, speed and cost with harmonic-mean and floor penalties.
Those are different objectives. Neither measures logging into a particular
website on this Mac.

[H2O's primary model card](https://huggingface.co/h2oai/h2o-lightning-4b)
specifies a stock-vLLM shim and one-token readout. Its headline comparison is
versioned October 7. The fetched export explicitly separates its published
snapshot and addenda through October 8 from later live-board reruns. Do not call
this snapshot today's universal model ranking.

The fetched data is retained in `2026-10-11-jevbench-v1.6.1-refresh.json`; its
declared source hash is
`5cd8c1332226ea9c179883d2285c0d8b8cc593ae38f2645197364a7ddd9c83c1`.

## Next comparison rule

First establish the real Gmail, authenticator, password-manager and saved-login
journeys. Then compare stock and specialist configurations with identical
starting states, owner bindings, completion checks and budgets. Keep a generic
tree track and a native specialist-protocol track separate. Score actual task
success and elapsed time, retaining model failures, executor failures, resource
blocks and operator intervention as distinct outcomes.
