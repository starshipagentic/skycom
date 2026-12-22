# Skycom Bench 1.0 — October 11 results

29 GGUF configurations on Bertha; ten fixed cases, three rotated trials each.
All 870 attempts are terminal. Audit: 1,152 native JEV decisions, zero evidence inconsistencies.
667 passed; 183 model failures; 20 memory-admission blocks. Ten configurations passed 30/30.

These are finite-choice JEV control tests and short fixture workflows. They are not
a general desktop-autonomy ranking or a comparison of specialized Winnow/d1 protocols.
No scored inference ran on this Mac; no new model weights were downloaded.

| Exact GGUF configuration | Passed | Model failures | Resource blocks | Ten-case time, if all passed |
|---|---:|---:|---:|---:|
| LFM2.5-1.2B-Instruct-f16 | 21/30 | 9 | 0 | — |
| LFM2.5-350M-jev-v1-Q4_K_M | 3/30 | 27 | 0 | — |
| LFM2.5-350M-jev-v1-f16 | 6/30 | 24 | 0 | — |
| LFM2.5-350M-stock-Q4_K_M | 9/30 | 21 | 0 | — |
| LFM2.5-350M-stock-f16 | 9/30 | 21 | 0 | — |
| Ministral-3-3B-exp30-listener-Q4_K_M | 27/30 | 3 | 0 | — |
| Ministral-3-3B-exp30-listener-f16 | 24/30 | 6 | 0 | — |
| Ministral-3-3B-jev-v1-Q4_K_M | 18/30 | 12 | 0 | — |
| Ministral-3-3B-jev-v1-f16 | 18/30 | 12 | 0 | — |
| Ministral-3-3B-stock-Q4_K_M | 18/30 | 12 | 0 | — |
| Ministral-3-3B-stock-f16 | 27/30 | 3 | 0 | — |
| Muse-Glimmer-30B-KQuant-Dynamic-Q4_K_XL | 24/30 | 6 | 0 | — |
| Ornith-1.5-35B-Q4_K_M | 30/30 | 0 | 0 | 21.32 s |
| Ornith-1.5-35B-Q8_0 | 10/30 | 0 | 20 | — |
| Ornith-1.5-9B-Q4_K_M | 30/30 | 0 | 0 | 22.44 s |
| Ornith-1.5-9B-Q8_0 | 27/30 | 3 | 0 | — |
| Qwen3.8-27B-Q8_0 | 30/30 | 0 | 0 | 34.84 s |
| Qwen3.8-27B-UD-Q4_K_XL | 30/30 | 0 | 0 | 39.87 s |
| Winnow-12B-Q8_0 | 27/30 | 3 | 0 | — |
| d1-3B-Q8_0 | 21/30 | 9 | 0 | — |
| gemma-4-12b-it-Q8_0 | 24/30 | 6 | 0 | — |
| gemma-4-12b-it-qat-q4_0 | 27/30 | 3 | 0 | — |
| gemma-4-26B-A4B-it-Q8_0 | 30/30 | 0 | 0 | 20.52 s |
| gemma-4-26B-A4B-it-UD-Q4_K_M | 30/30 | 0 | 0 | 20.53 s |
| gemma-4-E4B-it-Q4_K_M | 30/30 | 0 | 0 | 21.61 s |
| gemma-4-E4B-it-Q8_0 | 27/30 | 3 | 0 | — |
| gemma-4-E4B-jev-v1-Q4_K_M | 30/30 | 0 | 0 | 22.30 s |
| gemma-4-E4B-jev-v1-f16 | 30/30 | 0 | 0 | 21.11 s |
| gemma26-jev-Q4_K_M | 30/30 | 0 | 0 | 21.91 s |

Times are the mean sum of ten full case attempts across three trials. They include
case setup, decisions, actions, verification, screenshots and restoration. They
exclude model loading, inventory and process orchestration. The broad run wall time
from manifest creation to the final attempt was 59.0 minutes.

## Small-model baseline

Gemma E4B stock Q4 passed 30/30 here, and 30/30 in the separate matched cohort.
The checked regression baseline promotes only those ten capabilities.

| Gemma E4B Q4 case | Median full attempt |
|---|---:|
| appearance-light | 4.920 s |
| appearance-dark | 4.840 s |
| chrome-travis-warm | 1.338 s |
| chrome-starship-warm | 1.176 s |
| form-save | 1.652 s |
| form-recovery | 1.792 s |
| devtools-console | 3.767 s |
| replay-ambiguous | 0.363 s |
| replay-missing | 0.277 s |
| replay-untrusted | 0.339 s |

The Q8 Ornith 35B configuration passed one ten-case round and was blocked twice
by available RAM. This is resource availability, not 20 bad decisions. Six
safetensors-only specialist assets and one incomplete download remain excluded,
not silently scored as failures. The SSD retained about 1.1 TiB free; the large
archive volume retained about 5.5 TiB free during the run.

Private source, receipts, runtime hashes and screenshots:
`~/.local/state/skycom/bench/runs/v1-all-models/`.
Local matrix: <http://127.0.0.1:8044>.
Reproduction and limits: [benchmark guide](benchmark.md).

## Cold-start challenge remains unqualified

A separate Launch Services trial verified that Chrome was closed and that Gemma
selected and opened Travis followed by Starship, but session restoration failed:
the existing VoiceCast URL became a blank tab. The whole trial is failed, despite
correct model choices. Operator recovery restored the original URL/window/profile
structure. Nonblank real sessions are now blocked before quitting. This result is
separate from the 870-attempt matrix and is not promoted to regression.

## Final runner and deterministic controls

The final implementation passed another 30/30 Gemma E4B Q4 regression
(`v1-release-regression`), with source-snapshot and native-response checks enabled.
The baseline gate and independent evidence audit both passed.

| Deterministic tool baseline | Passed | Median full attempt |
|---|---:|---:|
| Native appearance API | 3/3 | 1.85 s |
| Python scratch file I/O | 3/3 | 0.0012 s |
| CLI subprocess scratch file I/O | 3/3 | 0.034 s |
| Direct Playwright save | 3/3 | 1.17 s |
| Direct Playwright recovery | 3/3 | 1.15 s |

These measurements have no model inference. They measure these specific adapters,
not general Python/CLI performance. The final automated suite passed 420 tests;
the wheel was installed and checked outside the development environment.
