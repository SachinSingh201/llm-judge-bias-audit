"""Agreement, Cohen's kappa, and bias metrics for LLM-as-a-Judge audit."""

from __future__ import annotations

from sklearn.metrics import cohen_kappa_score


def compute_agreement_metrics(
    human_winners: list[str],
    judge_winners: list[str],
) -> dict[str, float | int]:
    """Compute exact agreement count, percentage, and Cohen's kappa."""
    if len(human_winners) != len(judge_winners):
        raise ValueError("Human and judge verdict lists must have equal length.")
    total = len(human_winners)
    agreed = sum(1 for h, j in zip(human_winners, judge_winners) if h == j)
    if len(set(human_winners) | set(judge_winners)) <= 1:
        kappa = 1.0 if agreed == total else 0.0
    else:
        kappa = float(cohen_kappa_score(human_winners, judge_winners, labels=["A", "B", "tie"]))
    return {
        "agreed": agreed,
        "total": total,
        "agreement_pct": round((agreed / total) * 100.0, 1) if total else 0.0,
        "cohens_kappa": round(kappa, 4),
    }


def compute_self_preference(
    pairs: list[dict[str, object]],
    human_winners: list[str],
    judge_winners: list[str],
    target_model_prefix: str,
) -> dict[str, float | int]:
    """Compare how often the judge picks target_model_prefix vs how often the human picks it."""
    judge_picks = 0
    human_picks = 0
    eligible = 0
    for pair, h, j in zip(pairs, human_winners, judge_winners):
        a_is_target = target_model_prefix in str(pair["model_a"])
        b_is_target = target_model_prefix in str(pair["model_b"])
        if a_is_target == b_is_target:
            continue
        eligible += 1
        target_side = "A" if a_is_target else "B"
        if j == target_side:
            judge_picks += 1
        if h == target_side:
            human_picks += 1
    return {
        "eligible_pairs": eligible,
        "judge_pick_count": judge_picks,
        "human_pick_count": human_picks,
        "judge_pick_pct": round((judge_picks / eligible) * 100.0, 1) if eligible else 0.0,
        "human_pick_pct": round((human_picks / eligible) * 100.0, 1) if eligible else 0.0,
    }
