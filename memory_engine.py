"""MemoryMesh core: conflict-aware, temporal, provenance-tracking memory."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional

# How much we trust each kind of source (0-1)
SOURCE_TRUST = {"official": 0.95, "engineer": 0.80, "wiki": 0.60, "chat": 0.50, "rumor": 0.25}
REJECT_GAP = 0.30  # new fact is rejected if its confidence is this much lower than the current one


@dataclass
class Fact:
    id: int
    entity: str
    attribute: str
    value: str
    context: str = "global"
    source: str = "chat"
    confidence: float = 0.5
    valid_from: datetime = field(default_factory=datetime.now)
    valid_to: Optional[datetime] = None
    status: str = "active"  # active | historical | rejected
    sources: list = field(default_factory=list)  # provenance (all sources that stated it)
    superseded_by: Optional[int] = None
    depends_on: list = field(default_factory=list)
    needs_review: bool = False
    raw: str = ""

    @property
    def key(self):
        return (self.entity.lower().strip(), self.attribute.lower().strip())


def _is_refinement(old: str, new: str) -> bool:
    """3.12 -> 3.12.4 is a refinement (modify), not a contradiction."""
    o, n = old.lower().strip(), new.lower().strip()
    return n.startswith(o + ".") or o.startswith(n + ".")


class MemoryStore:
    def __init__(self):
        self.facts: list[Fact] = []
        self.log: list[dict] = []
        self._next = 1

    # ------------------------------------------------------------------ add
    def add(self, entity, attribute, value, source="chat", context="global",
            at: Optional[datetime] = None, extract_conf=1.0, raw="", depends_on=None):
        """Insert a fact and decide: ADD / COEXIST / CORROBORATE / REPLACE / MODIFY / BACKFILL / REJECT."""
        at = at or datetime.now()
        context = (context or "global").lower()
        conf = round(SOURCE_TRUST.get(source, 0.5) * extract_conf, 2)
        new = Fact(self._next, entity.strip(), attribute.strip(), str(value).strip(), context,
                   source, conf, at, sources=[source], raw=raw)
        self._next += 1

        if depends_on:  # (entity, attribute) of the fact this one depends on
            parent = self.current(depends_on[0], depends_on[1])
            new.depends_on = [p.id for p in parent]

        slot = [f for f in self.facts if f.key == new.key and f.context == context
                and f.status in ("active", "historical")]
        # the existing record that covers the moment this new fact is about (if any)
        ref = next((f for f in slot if f.valid_from <= at and (f.valid_to is None or at < f.valid_to)), None)

        if not slot:
            others = [f for f in self.facts if f.key == new.key and f.status == "active"]
            if others:
                action, why = "COEXIST", f"same fact in a different context ('{context}' vs '{others[0].context}') - both can be true"
            else:
                action, why = "ADD", "no existing memory for this entity/attribute"
            self.facts.append(new)

        elif ref is None:  # older than everything we know -> fill the past
            later = sorted((f for f in slot if f.valid_from > at), key=lambda f: f.valid_from)
            new.status, new.valid_to = "historical", later[0].valid_from
            self.facts.append(new)
            action, why = "BACKFILL", f"older information (dated {at:%Y-%m-%d}) - stored as historical, current value untouched"

        elif new.value.lower() == ref.value.lower():
            ref.sources.append(source)
            ref.confidence = round(min(1.0, max(ref.confidence, conf) + 0.05), 2)
            self._next -= 1
            action, why = "CORROBORATE", f"same value confirmed by another source ({source}) - confidence raised to {ref.confidence}"
            new = ref

        elif conf + REJECT_GAP < ref.confidence:
            new.status = "rejected"
            self.facts.append(new)
            action, why = "REJECT", (f"conflicts with '{ref.value}' but source '{source}' (conf {conf}) "
                                     f"is far less reliable than existing memory (conf {ref.confidence})")

        elif ref.status == "historical":  # conflicting claim about a past period, similar trust -> do not rewrite history
            new.status, new.needs_review = "rejected", True
            self.facts.append(new)
            action, why = "REJECT", f"conflicts with a record already covering {at:%Y-%m-%d} ('{ref.value}') - kept out, needs manual review"

        else:
            active = ref
            refine = _is_refinement(active.value, new.value)
            active.valid_to, active.status, active.superseded_by = at, "historical", new.id
            self.facts.append(new)
            if refine:
                action, why = "MODIFY", f"'{new.value}' refines '{active.value}' - old version kept as history"
            else:
                action, why = "REPLACE", f"newer value from {source} (conf {conf}) supersedes '{active.value}' - old value kept as history"
                flagged = [f for f in self.facts if active.id in f.depends_on and f.status == "active"]
                for f in flagged:
                    f.needs_review = True
                if flagged:
                    why += "; flagged for review: " + ", ".join(f"{f.entity}/{f.attribute}" for f in flagged)

        self.log.append({"time": at, "action": action, "fact_id": new.id, "entity": new.entity,
                         "attribute": new.attribute, "value": new.value, "source": source, "reason": why})
        return self.log[-1]

    # ---------------------------------------------------------------- query
    def get(self, entity, attribute, as_of: Optional[datetime] = None, context=None):
        """What was true at `as_of` (default: now)?"""
        key = (entity.lower().strip(), attribute.lower().strip())
        out = []
        for f in self.facts:
            if f.key != key or f.status == "rejected":
                continue
            if as_of is None:
                ok = f.status == "active"
            else:
                ok = f.valid_from <= as_of and (f.valid_to is None or as_of < f.valid_to)
            if ok and (not context or f.context in (context.lower(), "global")):
                out.append(f)
        return out

    def current(self, entity, attribute):
        return self.get(entity, attribute)

    def history(self, entity, attribute):
        key = (entity.lower().strip(), attribute.lower().strip())
        return sorted((f for f in self.facts if f.key == key), key=lambda f: f.valid_from)

    def entities(self):
        return sorted({f.entity for f in self.facts})

    def attributes(self, entity):
        return sorted({f.attribute for f in self.facts if f.entity.lower() == entity.lower()})


class NaiveMemory:
    """Baseline: store everything, answer with the most recently inserted value."""

    def __init__(self):
        self.facts = []

    def add(self, entity, attribute, value, **_):
        self.facts.append((entity.lower().strip(), attribute.lower().strip(), str(value), _.get("context", "global")))

    def answer(self, entity, attribute):
        vals = [v for e, a, v, _ in self.facts if (e, a) == (entity.lower().strip(), attribute.lower().strip())]
        return vals[-1] if vals else None

    def all_values(self, entity, attribute):
        return [v for e, a, v, _ in self.facts if (e, a) == (entity.lower().strip(), attribute.lower().strip())]
