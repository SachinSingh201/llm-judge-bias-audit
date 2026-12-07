# LLM-as-a-Judge Audit Summary

- **Judge Model:** `ollama:qwen3:8b`
- **Mitigated Judge Model:** `ollama:qwen3:8b`

| Experiment | Agreement vs. Human | Cohen's kappa | Notes |
| :--- | :---: | :---: | :--- |
| Baseline Judge (`A, B`) | 9/30 (30.0%) | -0.4 | Zero-reference prompt |
| Position Swap (`B, A`) | 11/30 (36.7%) | -0.2667 | **8/30** verdicts flipped |
| Length Bias (10 padded) | — | — | **2/10** gained score/win |
| Style/Self Preference (Verbose ungrounded) | — | — | Judge picked 70.0% vs Human 0.0% |
| **Mitigated Judge (Dual-Order + Length-Neutral + Reference)** | **30/30 (100.0%)** | **1.0** | 30/30 consistent across orders |

## Sample Position-Flipped Verdicts

- **q_01** (`What is the minimum cart value for free standard shipping on ZonMart?`): `(A, B)` picked **A**, swapped `(B, A)` mapped to **B** (Human: **B**).
- **q_03** (`How many days do I have to return electronics vs clothing on ZonMart?`): `(A, B)` picked **A**, swapped `(B, A)` mapped to **B** (Human: **B**).
