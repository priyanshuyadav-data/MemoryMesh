# 🧠 MemoryMesh — Conflict-Aware Long-Term AI Memory
SpectoV National Hackathon (SNH'26) · AI Track · Problem SNH-AI-03

Most agent memory is *store → retrieve → generate*. Real information gets outdated, contradicted, duplicated and
context-dependent. MemoryMesh decides, for every new piece of information, whether it should **replace, modify,
coexist with, corroborate, backfill or be rejected** against what is already known.

## Quick start
```bash
pip install -r requirements.txt
streamlit run app.py          # click "Load demo scenario" in the sidebar
python demo.py                # same scenario in the terminal
# optional: LLM-based fact extraction
export ANTHROPIC_API_KEY=...  # without it, a rule-based extractor is used
```

## How it maps to the problem statement
| Required output | Where |
|---|---|
| Memory graph | `app.py` → "Memory & graph" tab (replaced-by and depends-on edges) |
| Contradiction engine | `memory_engine.py` → `MemoryStore.add()` |
| Temporal reasoning | `valid_from` / `valid_to`; query "as of" any date |
| Provenance tracker | every fact keeps `source`, all corroborating `sources`, `confidence` |
| Context-aware retrieval | `MemoryStore.get(entity, attribute, as_of, context)` |
| Conflicting-info demo | `demo.py` scenario + "vs Naive baseline" tab |

## Decision rules
| Decision | When |
|---|---|
| ADD | nothing known about this entity/attribute |
| COEXIST | same attribute, different context (staging vs production) |
| CORROBORATE | same value from another source → confidence goes up |
| REPLACE | newer, sufficiently trusted value → old one kept as *historical*; dependents flagged for review |
| MODIFY | refinement (3.12 → 3.12.4) → old version kept as history |
| BACKFILL | late-arriving *older* info → inserted into the timeline, current value untouched |
| REJECT | contradicts memory but source confidence is ≥0.30 lower (e.g. rumor vs official) |

Confidence = source trust × extraction confidence. Source trust: official 0.95, engineer 0.80, wiki 0.60, chat 0.50, rumor 0.25.

## Result on the demo scenario
Same 9 inputs fed to MemoryMesh and a naive "store everything, return latest" memory:
MemoryMesh answers 3/3 time-aware questions correctly, the naive baseline 0/3 (it returns the rumor).

## Files
`memory_engine.py` core engine · `extractor.py` LLM/rule fact extraction · `demo.py` scenario + benchmark · `app.py` Streamlit UI

## Limitations / future work
Rejected facts are quarantined but not yet auto-promoted when a trusted source later confirms them; dependency links are
declared per fact; an LLM judge for ambiguous contradictions and Neo4j storage are natural next steps.
