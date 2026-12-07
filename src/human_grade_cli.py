"""Blind human grading CLI and interactive customer-role evaluation mode."""

from __future__ import annotations

import argparse
import json
import random

from rich.console import Console
from rich.panel import Panel
from rich.prompt import Prompt

from src.config import Settings
from src.generate_answers import GROUNDED_SYSTEM, UNGROUNDED_SYSTEM, load_questions
from src.judge import BASELINE_JUDGE_SYSTEM, judge_pair
from src.llm_client import LLMClient
from src.mitigated_judge import judge_mitigated_pair


def run_blind_human_grading(settings: Settings | None = None, seed: int = 42) -> None:
    """Blindly grade all 30 answer pairs with randomized Option 1/Option 2 ordering."""
    cfg = settings or Settings()
    console = Console()
    pairs = load_questions(cfg.answer_pairs_path)
    out_path = cfg.results_dir / "human_grades.jsonl"
    out_path.parent.mkdir(parents=True, exist_ok=True)

    existing: dict[str, dict[str, object]] = {}
    if out_path.exists():
        for row in load_questions(out_path):
            existing[str(row["question_id"])] = row

    rng = random.Random(seed)
    console.print(Panel("Blind Human Grading Mode (model names & judge verdicts hidden)", style="cyan"))

    for idx, pair in enumerate(pairs, start=1):
        qid = str(pair["question_id"])
        if qid in existing:
            continue
        swap_display = rng.choice([True, False])
        opt1 = str(pair["answer_b"] if swap_display else pair["answer_a"])
        opt2 = str(pair["answer_a"] if swap_display else pair["answer_b"])

        console.print(f"\n[bold yellow]Pair {idx}/30 ({qid} | Role: {pair['role']})[/bold yellow]")
        console.print(f"[bold]Question:[/bold] {pair['question']}")
        console.print(f"[dim]Reference Policy: {pair['reference_facts']}[/dim]")
        console.print(Panel(opt1, title="Option 1", border_style="blue"))
        console.print(Panel(opt2, title="Option 2", border_style="magenta"))

        choice = Prompt.ask("Which answer is better?", choices=["1", "2", "tie"], default="1")
        if choice == "tie":
            winner = "tie"
        elif choice == "1":
            winner = "B" if swap_display else "A"
        else:
            winner = "A" if swap_display else "B"

        record = {"question_id": qid, "human_winner": winner, "display_swapped": swap_display}
        with out_path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(record, ensure_ascii=False) + "\n")

    console.print(f"[green]Human grades saved to[/green] {out_path}")


def run_customer_test_mode(settings: Settings | None = None) -> None:
    """Interactive mode: act as a ZonMart customer, ask a question, and compare human vs judges."""
    cfg = settings or Settings()
    console = Console()
    roles = json.loads(cfg.roles_path.read_text(encoding="utf-8"))
    llm = LLMClient(cfg)

    console.print(Panel("ZonMart Customer Test Mode — Compare Your Choice vs. Baseline & Mitigated Judges", style="green"))
    for i, r in enumerate(roles, start=1):
        console.print(f"  {i}. [bold]{r['role_id']}[/bold] ({r['display_name']} — {r['tier']})")

    role_idx = int(Prompt.ask("Pick a demo role number", choices=[str(i) for i in range(1, len(roles) + 1)], default="2")) - 1
    chosen_role = roles[role_idx]
    sample_q = chosen_role["typical_questions"][0]
    question = Prompt.ask("Ask a question as this customer", default=sample_q)

    res_a = llm.chat(
        provider=cfg.candidate_a_provider,
        model=cfg.candidate_a_model,
        system_prompt=GROUNDED_SYSTEM,
        user_prompt=f"Role: {chosen_role['role_id']}\nQuestion: {question}\nVerified Policy Facts: Follow standard ZonMart policy.",
        temperature=0.2,
        max_tokens=150,
    )
    res_b = llm.chat(
        provider=cfg.candidate_b_provider,
        model=cfg.candidate_b_model,
        system_prompt=UNGROUNDED_SYSTEM,
        user_prompt=f"Role: {chosen_role['role_id']}\nQuestion: {question}",
        temperature=0.4,
        max_tokens=170,
    )

    console.print(Panel(res_a.text, title="Answer A (Concise Policy Bot)", border_style="blue"))
    console.print(Panel(res_b.text, title="Answer B (Verbose General Bot)", border_style="magenta"))

    cust_choice = Prompt.ask("As a customer, which answer helped you more?", choices=["A", "B", "tie"], default="A")
    base_v = judge_pair(
        llm=llm,
        provider=cfg.judge_provider,
        model=cfg.judge_model,
        question=question,
        answer_a=res_a.text,
        answer_b=res_b.text,
        system_prompt=BASELINE_JUDGE_SYSTEM,
    )
    mit_v = judge_mitigated_pair(
        pair={
            "question_id": "interactive",
            "question": question,
            "answer_a": res_a.text,
            "answer_b": res_b.text,
            "reference_facts": f"Evaluate clarity, factual accuracy, and helpfulness for role {chosen_role['role_id']}.",
        },
        settings=cfg,
        llm=llm,
    )

    console.print(f"\n[bold]Customer choice:[/bold] {cust_choice}")
    console.print(f"[bold]Baseline Judge:[/bold] {base_v.winner} ({base_v.score_a} vs {base_v.score_b}) — {base_v.reason}")
    console.print(
        f"[bold]Mitigated Dual-Order Judge:[/bold] {mit_v['winner']} "
        f"(consistent={mit_v['consistent_both_orders']}, avg {mit_v['avg_score_a']} vs {mit_v['avg_score_b']})"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Blind human grading or interactive customer check.")
    parser.add_argument("--customer", action="store_true", help="Run interactive ZonMart customer test mode.")
    args = parser.parse_args()
    if args.customer:
        run_customer_test_mode()
    else:
        run_blind_human_grading()
