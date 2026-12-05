"""Demo scenario with intentionally conflicting information + benchmark vs a naive memory."""
from datetime import datetime

from extractor import extract
from memory_engine import MemoryStore, NaiveMemory

D = lambda s: datetime.strptime(s, "%Y-%m-%d")

# (text, source, date, depends_on)
EVENTS = [
    ("Server A uses Python 3.10", "official", "2025-01-10", None),
    ("Server A uses Python 3.10", "wiki", "2025-01-15", None),                      # duplicate -> corroborate
    ("Server A uses Django 4.2", "official", "2025-02-01", ("Server A", "python_version")),  # depends on python
    ("Server B uses Python 3.11 in staging", "engineer", "2025-02-01", None),
    ("Server B uses Python 3.12 in production", "engineer", "2025-02-05", None),    # coexist (context)
    ("Server A migrated to Python 3.12", "official", "2025-06-01", None),           # replace + flag Django
    ("Server A uses Python 3.12.4", "engineer", "2025-07-01", None),                # modify (refinement)
    ("Server A uses Python 3.8", "engineer", "2024-12-01", None),                   # late old info -> backfill
    ("Server A uses Python 3.9", "rumor", "2025-06-20", None),                      # rumor -> reject
]

# (entity, attribute, as_of date or None, expected value)
QUESTIONS = [
    ("Server A", "python_version", None, "3.12.4"),
    ("Server A", "python_version", "2025-03-01", "3.10"),
    ("Server A", "python_version", "2024-12-15", "3.8"),
]


def load(store: MemoryStore, naive: NaiveMemory | None = None):
    for text, src, date, dep in EVENTS:
        facts, _ = extract(text)
        for f in facts:
            store.add(f["entity"], f["attribute"], f["value"], source=src, context=f.get("context", "global"),
                      at=D(date), extract_conf=f.get("confidence", 1.0), raw=text, depends_on=dep)
            if naive:
                naive.add(f["entity"], f["attribute"], f["value"], context=f.get("context", "global"))


def benchmark(store: MemoryStore, naive: NaiveMemory):
    rows = []
    for ent, attr, date, expected in QUESTIONS:
        got = store.get(ent, attr, D(date) if date else None)
        mm = got[0].value if got else None
        nv = naive.answer(ent, attr)  # naive has no concept of time: always "latest inserted"
        rows.append({"question": f"{attr} of {ent}" + (f" on {date}" if date else " now"),
                     "expected": expected, "MemoryMesh": mm, "naive": nv,
                     "MemoryMesh ok": mm == expected, "naive ok": nv == expected})
    return rows


if __name__ == "__main__":
    s, n = MemoryStore(), NaiveMemory()
    load(s, n)
    for e in s.log:
        print(f"{e['action']:<11} {e['entity']}/{e['attribute']}={e['value']:<7} [{e['source']}] {e['reason']}")
    print()
    for r in benchmark(s, n):
        print(r)
