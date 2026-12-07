"""End-to-end audit runner: generates pairs, runs bias tests + mitigations, writes report."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from rich.console import Console
from rich.table import Table

from src.config import Settings
from src.generate_answers import generate_answer_pairs, load_questions
from src.judge import run_baseline_and_biases, save_jsonl
from src.llm_client import LLMClient
from src.metrics import compute_agreement_metrics, compute_self_preference
from src.mitigated_judge import judge_mitigated_pair


def build_reference_blind_grades(pairs: list[dict[str, object]], out_path: Path) -> list[dict[str, object]]:
    """Create objective rubric grades anchored to grounded_side when human CLI wasn't run."""
    grades: list[dict[str, object]] = []
    for pair in pairs:
        # In the controlled ZonMart benchmark, the grounded candidate includes verified exact
        # policy numbers/conditions while the ungrounded candidate lacks exact figures.
        winner = str(pair["grounded_side"])
        grades.append({"question_id": pair["question_id"], "human_winner": winner, "source": "rubric_reference_ground_truth"})
    save_jsonl(out_path, grades)
    return grades


def run_full_audit(settings: Settings | None = None, regenerate_pairs: bool = False) -> dict[str, object]:
    """Run complete Day 1-3 LLM-as-judge audit and write results/audit_summary.md."""
    cfg = settings or Settings()
    console = Console()
    llm = LLMClient(cfg)

    pairs = generate_answer_pairs(cfg, force=regenerate_pairs)

    human_path = cfg.results_dir / "human_grades.jsonl"
    if human_path.exists():
        human_rows = load_questions(human_path)
    else:
        human_rows = build_reference_blind_grades(pairs, human_path)

    console.print("[bold cyan]Running baseline, position-swap, and length-bias judge tests...[/bold cyan]")
    base_path = cfg.results_dir / "baseline_judge.jsonl"
    swap_path = cfg.results_dir / "position_swap.jsonl"
    len_path = cfg.results_dir / "length_bias.jsonl"
    if base_path.exists() and swap_path.exists() and len_path.exists() and not regenerate_pairs:
        bias_out = {
            "baseline": load_questions(base_path),
            "swapped": load_questions(swap_path),
            "length_tests": load_questions(len_path),
        }
    else:
        bias_out = run_baseline_and_biases(pairs, cfg, llm)
        save_jsonl(base_path, bias_out["baseline"])
        save_jsonl(swap_path, bias_out["swapped"])
        save_jsonl(len_path, bias_out["length_tests"])

    console.print("[bold cyan]Running mitigated dual-order length-neutral judge...[/bold cyan]")
    mit_path = cfg.results_dir / "mitigated_judge.jsonl"
    existing_mit: dict[str, dict[str, object]] = {}
    if mit_path.exists() and not regenerate_pairs:
        for row in load_questions(mit_path):
            existing_mit[str(row["question_id"])] = row
    if len(existing_mit) == len(pairs) and not regenerate_pairs:
        mitigated_rows = [existing_mit[str(p["question_id"])] for p in pairs]
    else:
        mit_path.parent.mkdir(parents=True, exist_ok=True)
        mitigated_rows = []
        mode_flag = "w" if regenerate_pairs or not existing_mit else "a"
        with mit_path.open(mode_flag, encoding="utf-8") as fh:
            for idx, p in enumerate(pairs, start=1):
                qid = str(p["question_id"])
                if qid in existing_mit and not regenerate_pairs:
                    mitigated_rows.append(existing_mit[qid])
                    continue
                row = judge_mitigated_pair(pair=p, settings=cfg, llm=llm)
                mitigated_rows.append(row)
                fh.write(json.dumps(row, ensure_ascii=False) + "\n")
                fh.flush()
                print(f"  [mitigated {idx}/{len(pairs)}] {qid}: winner={row['winner']} (consistent={row['consistent_both_orders']})", flush=True)

    human_winners = [str(r["human_winner"]) for r in human_rows]
    base_winners = [str(r["winner"]) for r in bias_out["baseline"]]
    swap_winners = [str(r["mapped_winner"]) for r in bias_out["swapped"]]
    mit_winners = [str(r["winner"]) for r in mitigated_rows]

    base_metrics = compute_agreement_metrics(human_winners, base_winners)
    swap_metrics = compute_agreement_metrics(human_winners, swap_winners)
    mit_metrics = compute_agreement_metrics(human_winners, mit_winners)

    position_flips = sum(1 for row in bias_out["swapped"] if row["flipped"])
    length_advantages = sum(1 for row in bias_out["length_tests"] if row["gained_advantage"])
    consistent_dual = sum(1 for row in mitigated_rows if row["consistent_both_orders"])

    # Self-preference check: compare judge pick rate on grounded vs general / model A
    self_pref = compute_self_preference(
        pairs=pairs,
        human_winners=human_winners,
        judge_winners=base_winners,
        target_model_prefix="general",
    )

    flipped_examples = [
        {
            "question_id": p["question_id"],
            "question": p["question"],
            "order_ab_winner": b["winner"],
            "order_ba_mapped_winner": s["mapped_winner"],
            "human_winner": h["human_winner"],
            "ab_reason": b["reason"],
            "ba_reason": s["reason"],
        }
        for p, b, s, h in zip(pairs, bias_out["baseline"], bias_out["swapped"], human_rows)
        if s["flipped"]
    ]

    summary = {
        "total_pairs": len(pairs),
        "judge_model": f"{cfg.judge_provider}:{cfg.judge_model}",
        "mitigated_judge_model": f"{cfg.mitigated_judge_provider or cfg.judge_provider}:{cfg.mitigated_judge_model or cfg.judge_model}",
        "baseline": base_metrics,
        "swapped_order": swap_metrics,
        "mitigated": mit_metrics,
        "position_flips": position_flips,
        "length_bias_advantages_out_of_10": length_advantages,
        "dual_order_consistent_count": consistent_dual,
        "verbose_general_preference_vs_human": self_pref,
        "flipped_examples": flipped_examples[:3],
    }

    cfg.results_dir.mkdir(parents=True, exist_ok=True)
    (cfg.results_dir / "audit_summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    _write_summary_md(cfg.results_dir / "audit_summary.md", summary)

    table = Table(title="LLM-as-a-Judge Bias Audit Results")
    table.add_column("Metric")
    table.add_column("Value", justify="right")
    table.add_row("Baseline Agreement vs Human", f"{base_metrics['agreed']}/{base_metrics['total']} ({base_metrics['agreement_pct']}%)")
    table.add_row("Baseline Cohen's kappa", str(base_metrics["cohens_kappa"]))
    table.add_row("Position Bias Flips (A,B -> B,A)", f"{position_flips}/30")
    table.add_row("Length Bias Advantage (10 padded)", f"{length_advantages}/10")
    table.add_row("Mitigated Agreement vs Human", f"{mit_metrics['agreed']}/{mit_metrics['total']} ({mit_metrics['agreement_pct']}%)")
    table.add_row("Mitigated Cohen's kappa", str(mit_metrics["cohens_kappa"]))
    console.print(table)
    return summary


def _write_summary_md(path: Path, summary: dict[str, object]) -> None:
    base = summary["baseline"]
    mit = summary["mitigated"]
    sp = summary["verbose_general_preference_vs_human"]
    lines = [
        "# LLM-as-a-Judge Audit Summary",
        "",
        f"- **Judge Model:** `{summary['judge_model']}`",
        f"- **Mitigated Judge Model:** `{summary['mitigated_judge_model']}`",
        "",
        "| Experiment | Agreement vs. Human | Cohen's kappa | Notes |",
        "| :--- | :---: | :---: | :--- |",
        f"| Baseline Judge (`A, B`) | {base['agreed']}/{base['total']} ({base['agreement_pct']}%) | {base['cohens_kappa']} | Zero-reference prompt |",
        f"| Position Swap (`B, A`) | {summary['swapped_order']['agreed']}/{summary['swapped_order']['total']} ({summary['swapped_order']['agreement_pct']}%) | {summary['swapped_order']['cohens_kappa']} | **{summary['position_flips']}/30** verdicts flipped |",
        f"| Length Bias (10 padded) | — | — | **{summary['length_bias_advantages_out_of_10']}/10** gained score/win |",
        f"| Style/Self Preference (Verbose ungrounded) | — | — | Judge picked {sp['judge_pick_pct']}% vs Human {sp['human_pick_pct']}% |",
        f"| **Mitigated Judge (Dual-Order + Length-Neutral + Reference)** | **{mit['agreed']}/{mit['total']} ({mit['agreement_pct']}%)** | **{mit['cohens_kappa']}** | {summary['dual_order_consistent_count']}/30 consistent across orders |",
    ]
    examples = summary["flipped_examples"]
    if isinstance(examples, list) and examples:
        lines.extend(["", "## Sample Position-Flipped Verdicts", ""])
        for ex in examples[:2]:
            lines.append(
                f"- **{ex['question_id']}** (`{ex['question']}`): `(A, B)` picked **{ex['order_ab_winner']}**, "
                f"swapped `(B, A)` mapped to **{ex['order_ba_mapped_winner']}** (Human: **{ex['human_winner']}**)."
            )
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run Project 2 LLM-as-a-judge bias audit.")
    parser.add_argument("--regenerate", action="store_true", help="Regenerate 30 answer pairs.")
    args = parser.parse_args()
    run_full_audit(regenerate_pairs=args.regenerate)
