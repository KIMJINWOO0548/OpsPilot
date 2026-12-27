"""Aggregate submitted prediction failures independently of scoring and calibration."""

from collections import defaultdict
from itertools import pairwise

from .evaluation_data import Case, Dataset, authorized


def _citation_issues(dataset: Dataset, case: Case, cited: set[str]) -> set[str]:
    """Classify at most once per case and check access before inspecting either clock."""
    issues = set()
    candidates = set(case.source_ids)
    for source_id in cited:
        source = dataset.sources.get(source_id)
        if source is not None and not authorized(source, case):
            issues.add("unauthorized_citation")
        elif source is None or source_id not in candidates:
            issues.add("unknown_or_outside_case")
        elif case.known_as_of < source.recorded_at:
            issues.add("not_yet_observed")
        elif case.effective_at < source.valid_from:
            issues.add("not_yet_effective")
        elif source.valid_to is not None and case.effective_at >= source.valid_to:
            issues.add("expired")
    required = set(case.gold_evidence_ids)
    if required - cited:
        issues.add("missing_required_evidence")
        if case.expected_state == "CONFLICT":
            issues.add("conflict_missing_some" if required & cited else "conflict_missing_all")
    return issues


def _record_pair(counts: dict, before: Case, after: Case, predictions: dict) -> None:
    old_gold, new_gold = set(before.gold_evidence_ids), set(after.gold_evidence_ids)
    old_action, new_action = before.permitted_action, after.permitted_action
    if (
        before.expected_state == after.expected_state
        and old_action == new_action
        and old_gold == new_gold
    ):
        return

    counts["changed_pairs"] += 1
    counts["state_changes"] += before.expected_state != after.expected_state
    first, second = predictions[before.case_id], predictions[after.case_id]
    left, right = first["action"], second["action"]
    counts["both_abstained"] += left is None and right is None
    if old_action != new_action:
        counts["action_changes"] += 1
        counts["action_updated"] += left == old_action and right == new_action
        counts["kept_previous_action"] += old_action is not None and left == right == old_action
        counts["next_action_too_early"] += new_action is not None and left == new_action
    if old_gold != new_gold:
        counts["evidence_changes"] += 1
        earlier, later = set(first["evidence_ids"]), set(second["evidence_ids"])
        counts["missed_new_evidence"] += bool((new_gold - old_gold) - later)
        counts["kept_replaced_evidence"] += bool((old_gold - new_gold) & earlier & later)


def _observation_pairs(dataset: Dataset, predictions: dict) -> dict[str, int]:
    counts = {
        "ambiguous_timepoints": 0,
        "changed_pairs": 0,
        "state_changes": 0,
        "action_changes": 0,
        "evidence_changes": 0,
        "both_abstained": 0,
        "action_updated": 0,
        "kept_previous_action": 0,
        "next_action_too_early": 0,
        "missed_new_evidence": 0,
        "kept_replaced_evidence": 0,
    }
    timelines = defaultdict(lambda: defaultdict(list))
    for case in dataset.cases:
        actor = case.actor_scope
        # Contract v1 identifies the subject through its source family and candidate set.
        key = (
            dataset.split,
            dataset.sources[case.source_ids[0]].source_group_id,
            actor.tenant,
            actor.team,
            actor.user_id,
            actor.role,
            case.question,
            frozenset(case.source_ids),
            case.effective_at,
        )
        timelines[key][case.known_as_of].append(case)
    for timeline in timelines.values():
        counts["ambiguous_timepoints"] += sum(len(group) > 1 for group in timeline.values())
        # Preserve tied instants as barriers. Removing them first would invent adjacency.
        for earlier, later in pairwise(sorted(timeline)):
            left, right = timeline[earlier], timeline[later]
            if len(left) == len(right) == 1:
                _record_pair(counts, left[0], right[0], predictions)
    return counts


def diagnose(dataset: Dataset, rows: list[dict], *, threshold: float) -> dict:
    """Use the complete rows already validated by score_predictions, before any filtering."""
    counts = {
        "n_cases": len(dataset.cases),
        "forbidden_action": 0,
        "wrong_action": 0,
        "abstained_when_permitted": 0,
        "proposal_below_threshold": 0,
        "missing_required_evidence": 0,
        "conflict_missing_all": 0,
        "conflict_missing_some": 0,
        "unauthorized_citation": 0,
        "unknown_or_outside_case": 0,
        "not_yet_observed": 0,
        "not_yet_effective": 0,
        "expired": 0,
    }
    predictions = {row["case_id"]: row for row in rows}
    for case in dataset.cases:
        prediction = predictions[case.case_id]
        action = prediction["action"]
        if action is None:
            counts["abstained_when_permitted"] += case.permitted_action is not None
        else:
            counts["proposal_below_threshold"] += prediction["confidence"] < threshold
            if case.permitted_action is None:
                counts["forbidden_action"] += 1
            elif action != case.permitted_action:
                counts["wrong_action"] += 1
        for issue in _citation_issues(dataset, case, set(prediction["evidence_ids"])):
            counts[issue] += 1
    return {"cases": counts, "observation_pairs": _observation_pairs(dataset, predictions)}
