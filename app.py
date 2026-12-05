import os
from datetime import date, datetime, time

import pandas as pd
import streamlit as st

import demo
from extractor import extract
from memory_engine import SOURCE_TRUST, MemoryStore, NaiveMemory

st.set_page_config(page_title="MemoryMesh", page_icon="🧠", layout="wide")

if "store" not in st.session_state:
    st.session_state.store, st.session_state.naive = MemoryStore(), NaiveMemory()
store: MemoryStore = st.session_state.store
naive: NaiveMemory = st.session_state.naive

st.title("🧠 MemoryMesh")
if st.session_state.get("msg"):
    st.success(st.session_state.pop("msg"))
st.caption("Conflict-aware long-term AI memory: temporal validity, provenance, contradictions, dependencies")

with st.sidebar:
    st.header("Controls")
    if st.button("▶ Load demo scenario", width="stretch"):
        st.session_state.store, st.session_state.naive = MemoryStore(), NaiveMemory()
        demo.load(st.session_state.store, st.session_state.naive)
        st.session_state.msg = "✅ Demo loaded: 9 statements processed. Open the **Memory & graph**, **Decision log** and **vs Naive baseline** tabs."
        st.rerun()
    if st.button("🗑 Reset memory", width="stretch"):
        st.session_state.store, st.session_state.naive = MemoryStore(), NaiveMemory()
        st.rerun()
    st.divider()
    st.write("**Extractor:** " + ("LLM (Claude)" if os.getenv("ANTHROPIC_API_KEY") else "rule-based (set ANTHROPIC_API_KEY for LLM)"))
    st.write("**Source trust**")
    st.json(SOURCE_TRUST)

tab_add, tab_mem, tab_ask, tab_log, tab_cmp = st.tabs(
    ["➕ Add information", "🗂 Memory & graph", "❓ Ask", "📜 Decision log", "⚔ vs Naive baseline"])

ICON = {"ADD": "🟢", "COEXIST": "🟣", "CORROBORATE": "🔵", "REPLACE": "🟠",
        "MODIFY": "🟡", "BACKFILL": "⚪", "REJECT": "🔴"}

# ------------------------------------------------------------------ add
with tab_add:
    st.write("Type a statement, pick where it came from and when it was true. Try: *Server A uses Python 3.10*")
    c1, c2, c3 = st.columns([4, 1.5, 1.5])
    text = c1.text_input("Statement", placeholder="Server A migrated to Python 3.12")
    src = c2.selectbox("Source", list(SOURCE_TRUST))
    when = c3.date_input("Date", value=date.today())
    if st.button("Add to memory", type="primary") and text.strip():
        facts, mode = extract(text)
        if not facts:
            st.warning("Could not extract a fact. Try the form 'X uses Y' (or set an API key for the LLM extractor).")
        for f in facts:
            d = store.add(f["entity"], f["attribute"], f["value"], source=src, context=f.get("context", "global"),
                          at=datetime.combine(when, time.min), extract_conf=f.get("confidence", 1.0), raw=text)
            naive.add(f["entity"], f["attribute"], f["value"], context=f.get("context", "global"))
            st.success(f"{ICON[d['action']]} **{d['action']}**: {d['reason']}  _(extracted via {mode})_")

    if store.log:
        st.subheader("Latest decisions")
        for e in reversed(store.log[-9:]):
            st.write(f"{ICON[e['action']]} **{e['action']}** · {e['entity']} / {e['attribute']} = `{e['value']}` · _{e['source']}_  \n&nbsp;&nbsp;&nbsp;{e['reason']}")

# --------------------------------------------------------------- memory
with tab_mem:
    if not store.facts:
        st.info("Memory is empty. Click **Load demo scenario** in the sidebar.")
    else:
        rows = [{"id": f.id, "entity": f.entity, "attribute": f.attribute, "value": f.value, "context": f.context,
                 "status": f.status + (" ⚠ review" if f.needs_review else ""),
                 "valid from": str(f.valid_from.date()), "valid to": str(f.valid_to.date()) if f.valid_to else "—",
                 "confidence": f.confidence, "sources": ", ".join(f.sources)} for f in store.facts]
        st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True)

        color = {"active": "#9be7a5", "historical": "#d9d9d9", "rejected": "#f4a6a6"}
        dot = ['digraph G { rankdir=LR; node [shape=box, style="filled,rounded", fontsize=11];']
        for f in store.facts:
            span = f"{f.valid_from:%Y-%m-%d} → {f.valid_to:%Y-%m-%d}" if f.valid_to else f"{f.valid_from:%Y-%m-%d} → now"
            fill = "#ffd98a" if f.needs_review else color[f.status]
            dot.append(f'f{f.id} [fillcolor="{fill}", label="{f.entity}\\n{f.attribute} = {f.value}\\n({f.context}) {span}"];')
            if f.superseded_by:
                dot.append(f'f{f.id} -> f{f.superseded_by} [label="replaced by"];')
            for p in f.depends_on:
                dot.append(f'f{f.id} -> f{p} [style=dashed, label="depends on"];')
        dot.append("}")
        st.graphviz_chart("\n".join(dot), width="stretch")
        st.caption("Green = active · grey = historical · red = rejected · orange = needs review (dependency changed)")

# ------------------------------------------------------------------ ask
with tab_ask:
    if not store.facts:
        st.info("Add some facts first.")
    else:
        c1, c2, c3 = st.columns(3)
        ent = c1.selectbox("Entity", store.entities())
        attr = c2.selectbox("Attribute", store.attributes(ent))
        use_date = c3.checkbox("Ask about a past date")
        as_of = datetime.combine(c3.date_input("As of", value=date(2025, 3, 1)), time.min) if use_date else None
        res = store.get(ent, attr, as_of)
        st.subheader("Answer")
        if res:
            for f in res:
                st.success(f"**{f.value}**  (context: {f.context}, confidence {f.confidence}, sources: {', '.join(f.sources)})")
        else:
            st.warning("Nothing valid at that time.")
        st.subheader("Full history")
        for f in store.history(ent, attr):
            end = f.valid_to.date() if f.valid_to else "now"
            st.write(f"- `{f.status}` **{f.value}** ({f.context}) {f.valid_from.date()} → {end} · {f.source}")

# ------------------------------------------------------------------ log
with tab_log:
    for e in reversed(store.log):
        st.write(f"{ICON[e['action']]} **{e['action']}** · {e['entity']} / {e['attribute']} = `{e['value']}` "
                 f"· _{e['source']}_ · {e['time']:%Y-%m-%d}  \n&nbsp;&nbsp;&nbsp;{e['reason']}")

# ------------------------------------------------------------------ cmp
with tab_cmp:
    st.write("Same inputs, two memories. The naive one just stores everything and returns the last thing it heard.")
    if not store.facts:
        st.info("Click **Load demo scenario** first.")
    else:
        rows = demo.benchmark(store, naive)
        st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True)
        a = sum(r["MemoryMesh ok"] for r in rows) / len(rows)
        b = sum(r["naive ok"] for r in rows) / len(rows)
        m1, m2 = st.columns(2)
        m1.metric("MemoryMesh accuracy", f"{a:.0%}")
        m2.metric("Naive accuracy", f"{b:.0%}")
