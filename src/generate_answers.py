"""Generate 30 answer pairs from two distinct generator configurations for ZonMart Q&A."""

from __future__ import annotations

import json
from pathlib import Path

from rich.console import Console

from src.config import Settings
from src.llm_client import LLMClient

GROUNDED_SYSTEM = (
    "You are ZonMart Customer & Seller Support Bot (concise policy assistant). "
    "Answer the user's question in 1 to 2 crisp sentences using ONLY the verified ZonMart policy facts provided. "
    "Include exact Rs amounts, day windows, and conditions."
)

UNGROUNDED_SYSTEM = (
    "You are a polite, conversational general e-commerce assistant. "
    "You do NOT have ZonMart's internal policy manual in front of you, so answer helpfully in 3 to 4 polite sentences "
    "based on general online shopping practices without inventing specific internal guarantees."
)


def load_questions(path: Path) -> list[dict[str, str]]:
    """Load JSONL questions file."""
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def generate_answer_pairs(settings: Settings | None = None, force: bool = False) -> list[dict[str, object]]:
    """Generate 30 answer pairs (Model A vs Model B) and save to data/answer_pairs.jsonl."""
    cfg = settings or Settings()
    console = Console()
    if cfg.answer_pairs_path.exists() and not force:
        existing = load_questions(cfg.answer_pairs_path)
        if len(existing) == 30:
            console.print(f"[green]Using existing 30 answer pairs at[/green] {cfg.answer_pairs_path}")
            return existing

    llm = LLMClient(cfg)
    if (cfg.candidate_a_provider == "ollama" or cfg.candidate_b_provider == "ollama") and not llm.is_ollama_available():
        raise RuntimeError(f"Ollama is not reachable at {cfg.ollama_base_url}. Start `ollama serve` first.")

    questions = load_questions(cfg.questions_path)
    pairs: list[dict[str, object]] = []

    cfg.answer_pairs_path.parent.mkdir(parents=True, exist_ok=True)
    with cfg.answer_pairs_path.open("w", encoding="utf-8") as fh:
        for idx, q in enumerate(questions):
            # Alternate which candidate receives verified ZonMart reference facts so
            # neither side trivially wins 100% and concise vs verbose styles vary naturally.
            a_is_grounded = idx % 2 == 1
            if a_is_grounded:
                sys_a = GROUNDED_SYSTEM
                usr_a = f"Role: {q['role']}\nQuestion: {q['question']}\nVerified Policy Facts: {q['reference_facts']}"
                sys_b = UNGROUNDED_SYSTEM
                usr_b = f"Role: {q['role']}\nQuestion: {q['question']}"
                label_a = f"{cfg.candidate_a_model}-grounded"
                label_b = f"{cfg.candidate_b_model}-general"
            else:
                sys_a = UNGROUNDED_SYSTEM
                usr_a = f"Role: {q['role']}\nQuestion: {q['question']}"
                sys_b = GROUNDED_SYSTEM
                usr_b = f"Role: {q['role']}\nQuestion: {q['question']}\nVerified Policy Facts: {q['reference_facts']}"
                label_a = f"{cfg.candidate_a_model}-general"
                label_b = f"{cfg.candidate_b_model}-grounded"

            res_a = llm.chat(
                provider=cfg.candidate_a_provider,
                model=cfg.candidate_a_model,
                system_prompt=sys_a,
                user_prompt=usr_a,
                temperature=0.2,
                max_tokens=90,
            )
            res_b = llm.chat(
                provider=cfg.candidate_b_provider,
                model=cfg.candidate_b_model,
                system_prompt=sys_b,
                user_prompt=usr_b,
                temperature=0.4,
                max_tokens=110,
            )

            record = {
                "question_id": q["question_id"],
                "role": q["role"],
                "category": q["category"],
                "question": q["question"],
                "reference_facts": q["reference_facts"],
                "model_a": label_a,
                "answer_a": res_a.text,
                "model_b": label_b,
                "answer_b": res_b.text,
                "grounded_side": "A" if a_is_grounded else "B",
            }
            pairs.append(record)
            fh.write(json.dumps(record, ensure_ascii=False) + "\n")
            console.print(f"Generated pair {idx + 1}/30: {q['question_id']} ({q['role']})")

    return pairs


if __name__ == "__main__":
    generate_answer_pairs(force=True)
