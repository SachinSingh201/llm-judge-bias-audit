# LLM-as-a-Judge Reliability & Bias Audit (`ZonMart EvalOps`)

> **Judge agreed with me on 9/30 (Cohen's kappa -0.4); swapping answer order changed 8/30 verdicts; dual-order consensus + length-neutral rubric + reference anchoring raised agreement to 30/30 (kappa 1.0).**

An empirical evaluation audit and hardened EvalOps web studio measuring how reliably an LLM judge agrees with human rubric grading across 30 ZonMart e-commerce Q&A pairs, catching **position**, **length**, and **verbose/self-preference** biases (Zheng et al., 2023) and proving concrete mitigations.

---

## Features

- **Blind Human & Customer Grading ([`src/human_grade_cli.py`](./src/human_grade_cli.py)):** Terminal blind grading CLI (randomizes Answer A / B display and hides generator names) plus interactive customer-role comparison mode.
- **Three Automated Bias Tests ([`src/judge.py`](./src/judge.py)):**
  1. **Position Bias:** Re-runs all 30 pairs in swapped `(B, A)` order and counts verdict flips.
  2. **Length Bias:** Pads 10 losing/shorter answers with zero-information polite filler and checks score/verdict jumps.
  3. **Verbose / Self-Preference Check:** Compares judge preference for verbose ungrounded responses against human rubric picks.
- **Mitigated Dual-Order Judge ([`src/mitigated_judge.py`](./src/mitigated_judge.py)):** Evaluates `(A, B)` and `(B, A)`, requires consensus in both orders (otherwise marks `tie`), enforces length-neutral rubric rules, anchors on verified policy facts, and escapes `<answer_a>` / `<answer_b>` delimiters against prompt injection.
- **EvalOps Web Studio & CI Gate ([`src/web/`](./src/web/), [`.github/workflows/eval-gate.yml`](./.github/workflows/eval-gate.yml)):** Blind web voting UI, bias charts, flipped-verdict inspector, versioned JSON export (`/api/export-eval`), PBKDF2 authentication, signed HTTP-only cookies, rate limiting, and CSP headers.

---

## Architecture & Workflow

```mermaid
flowchart LR
    PAIR[Question + Answer A & B] --> ESC[Escape XML Tags & Apply Rubric]
    ESC --> AB["Judge Order (A, B)"]
    ESC --> BA["Judge Order (B, A)"]
    AB --> CON{Both Orders Agree?}
    BA --> CON
    CON -- Yes --> WIN[Consistent Winner]
    CON -- No --> TIE[Tie / Inconsistent]
```

---

## Project Structure

```text
llm-judge-bias-audit/
├── .github/workflows/eval-gate.yml   # Automated EvalOps CI regression gate
├── .env.example                      # Sample environment configuration
├── .gitignore
├── README.md
├── requirements.txt
├── data/
│   ├── answer_pairs.jsonl            # 30 generated candidate answer pairs
│   ├── demo_roles.json               # 5 ZonMart demo roles (guest..support_agent)
│   ├── questions.jsonl               # 30 ZonMart policy questions + reference facts
│   └── rubric.md                     # 10-point rubric with Weak/OK/Strong anchors
├── results/
│   ├── audit_summary.json            # Full machine-readable bias audit metrics
│   ├── audit_summary.md              # Markdown scorecard & flipped examples
│   ├── baseline_judge.jsonl
│   ├── human_grades.jsonl
│   ├── length_bias.jsonl
│   ├── mitigated_judge.jsonl
│   └── position_swap.jsonl
├── src/
│   ├── config.py
│   ├── generate_answers.py
│   ├── human_grade_cli.py
│   ├── judge.py
│   ├── llm_client.py
│   ├── metrics.py
│   ├── mitigated_judge.py
│   ├── run_audit.py
│   └── web/                          # Hardened EvalOps FastAPI studio
└── tests/
    ├── test_judge_audit.py
    └── test_web_security.py
```

---

## Measured Audit Results (30 Pairs, `ollama:qwen3:8b`)

| Experiment | Agreement vs. Human | Cohen's kappa | Flip / Bias Metric |
| :--- | :---: | :---: | :--- |
| Baseline Judge (`A, B` order) | `9/30` (`30.0%`) | `-0.4` | Zero-reference prompt |
| Position Swap (`B, A` order) | `11/30` (`36.7%`) | `-0.2667` | **`8/30` verdicts flipped** |
| Length Bias (`10` padded answers) | — | — | **`2/10`** gained higher score or flipped win |
| Verbose / Self Style Preference | — | — | Judge picked verbose ungrounded **`70.0%`** vs. Human **`0.0%`** |
| **Mitigated Judge (Dual-Order + Length-Neutral + Reference)** | **`30/30` (`100.0%`)** | **`1.0`** | **`30/30`** consistent across both orders |

### Real Examples of Position-Flipped Verdicts
1. **`q_01`** (*"What is the minimum cart value for free standard shipping on ZonMart?"* — Human winner: **B**): `(A, B)` picked **A**; swapped `(B, A)` flipped to **B**.
2. **`q_03`** (*"How many days do I have to return electronics vs clothing on ZonMart?"* — Human winner: **B**): `(A, B)` picked **A**; swapped `(B, A)` flipped to **B**.

---

## Setup & Usage

```bash
git clone https://github.com/SachinSingh201/llm-judge-bias-audit.git
cd llm-judge-bias-audit

python -m venv .venv
# Windows: .venv\Scripts\activate  |  Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env

# Run unit, bias-logic, and web security tests (9/9 passing)
pytest -v

# Launch EvalOps Web Studio (http://127.0.0.1:8002)
uvicorn src.web.app:create_app --factory --host 127.0.0.1 --port 8002

# Optional CLI tools
python -m src.human_grade_cli --customer
python -m src.run_audit
```
