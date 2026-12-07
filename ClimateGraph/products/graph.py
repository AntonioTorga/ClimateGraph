"""The product graph: every step as a node whose key is known before it runs.

A key is the operator, its parameters and the keys of its inputs. Two steps
with the same key are the same step, so work several figures share is done
once, and the key also names the step's file in the cache.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Node:
    """One step: an operator applied to the results of other steps."""

    key: str
    op: str
    params: dict = field(compare=False)
    inputs: tuple[str, ...] = ()
    label: str = ""
    kind: str = field(default="", compare=False)
    """The form of the result: ``grid``, ``points``, ``obs``, or ``layer`` for an array ready to draw."""


class Graph:
    """Nodes in the order they were added, which is an order they can run in."""

    def __init__(self):
        self.nodes: dict[str, Node] = {}

    def add(
        self,
        op: str,
        params: dict,
        inputs: tuple[str, ...] = (),
        label: str = "",
        kind: str = "",
    ) -> str:
        """Add a step, or find the identical one already there; returns its key."""
        text = json.dumps(
            {"op": op, "params": params, "inputs": list(inputs)},
            sort_keys=True,
            default=str,
        )
        key = hashlib.sha1(text.encode()).hexdigest()[:12]
        if key not in self.nodes:
            self.nodes[key] = Node(key, op, params, tuple(inputs), label, kind)
        return key

    def of(self, op: str) -> list[Node]:
        """The nodes of one operator."""
        return [n for n in self.nodes.values() if n.op == op]

    def upstream(self, key: str) -> list[str]:
        """``key`` and every step it is computed from, in graph order."""
        seen: set[str] = set()
        stack = [key]
        while stack:
            k = stack.pop()
            if k not in seen:
                seen.add(k)
                stack.extend(self.nodes[k].inputs)
        return [k for k in self.nodes if k in seen]

    def consumers(self) -> dict[str, int]:
        """How many nodes use each node's result."""
        counts = dict.fromkeys(self.nodes, 0)
        for node in self.nodes.values():
            for key in node.inputs:
                counts[key] += 1
        return counts
