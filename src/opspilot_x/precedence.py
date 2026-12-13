"""Resolve replacement links within already authorized, known evidence."""

from collections import defaultdict
from dataclasses import dataclass

from .schema import Evidence


@dataclass(frozen=True)
class Precedence:
    superseded: set[str]
    cyclic: set[str]


def scope(item: Evidence) -> tuple[str, ...]:
    # An observation can revise another observation, never an approved instruction.
    return item.tenant, item.team, item.asset_id, item.claim_key, item.authority


def _cycle_members(edges: dict[str, set[str]]) -> set[str]:
    """Iterative Kosaraju, so long chains need no call-stack budget.

    Descendants of a cycle are not necessarily themselves in a cycle.
    """
    reverse = {node: set() for node in edges}
    for node, targets in edges.items():
        for target in targets:
            reverse[target].add(node)

    seen = set()
    order = []
    for root in edges:
        if root in seen:
            continue
        seen.add(root)
        stack = [(root, iter(edges[root]))]
        while stack:
            node, neighbors = stack[-1]
            for neighbor in neighbors:
                if neighbor not in seen:
                    seen.add(neighbor)
                    stack.append((neighbor, iter(edges[neighbor])))
                    break
            else:
                order.append(node)
                stack.pop()

    seen.clear()
    cyclic = set()
    for root in reversed(order):
        if root in seen:
            continue
        component = {root}
        pending = [root]
        seen.add(root)
        while pending:
            for neighbor in reverse[pending.pop()]:
                if neighbor not in seen:
                    seen.add(neighbor)
                    component.add(neighbor)
                    pending.append(neighbor)
        if len(component) > 1 or root in edges[root]:
            cyclic.update(component)
    return cyclic


def resolve_precedence(current: list[Evidence]) -> Precedence:
    """Both endpoints must already be visible and valid at the same instant."""
    groups = defaultdict(dict)
    for item in current:
        groups[scope(item)][item.evidence_id] = item
    superseded, cyclic = set(), set()
    for group in groups.values():
        edges = {
            key: {old for old in item.supersedes if old in group} for key, item in group.items()
        }
        if not any(edges.values()):
            continue
        members = _cycle_members(edges)
        if members:
            # No precedence can be assumed for this claim. Keep its full evidence
            # for inspection, including any otherwise unopposed instruction.
            cyclic.update(members)
        else:
            for targets in edges.values():
                superseded.update(targets)
    return Precedence(superseded, cyclic)
