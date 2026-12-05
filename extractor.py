"""Turn free text into structured facts. Uses an LLM if ANTHROPIC_API_KEY is set, else simple rules."""
import json
import os
import re

MODEL = os.getenv("MEMORYMESH_MODEL", "claude-haiku-5-5")

PROMPT = """Extract factual statements from the text as a JSON array. Each item:
{"entity": str, "attribute": str, "value": str, "context": str, "confidence": float 0-1}
- attribute: snake_case, e.g. python_version, owner, location
- context: "staging", "production", etc., or "global" if none
- confidence: how certain the wording is (hedges like "I think"/"maybe" -> low)
Return ONLY the JSON array, no markdown.

Text: """

VERBS = r"(?:now uses|is now using|uses|is using|runs|is running|migrated to|upgraded to|moved to|switched to|is on)"
CTX = r"staging|production|prod|dev|development|testing"
RULE = re.compile(rf"^(?P<entity>.+?)\s+{VERBS}\s+(?P<value>.+?)(?:\s+in\s+(?P<ctx>{CTX}))?\.?$", re.I)
TECHVER = re.compile(r"^(?P<tech>[A-Za-z][A-Za-z+#.\- ]*?)\s*v?(?P<ver>\d+(?:\.\d+)*)$")


def _rule_extract(text: str):
    m = RULE.match(text.strip())
    if not m:
        return []
    value, ctx = m["value"].strip(), (m["ctx"] or "global").lower()
    ctx = {"prod": "production", "dev": "development"}.get(ctx, ctx)
    tv = TECHVER.match(value)
    if tv:
        attribute, value = tv["tech"].strip().lower().replace(" ", "_") + "_version", tv["ver"]
    else:
        attribute = "setup"
    hedge = re.search(r"\b(i think|maybe|probably|heard|rumou?r)\b", text, re.I)
    return [{"entity": m["entity"].strip(), "attribute": attribute, "value": value,
             "context": ctx, "confidence": 0.6 if hedge else 1.0}]


def _llm_extract(text: str):
    import anthropic
    client = anthropic.Anthropic()
    msg = client.messages.create(model=MODEL, max_tokens=500,
                                 messages=[{"role": "user", "content": PROMPT + text}])
    raw = "".join(b.text for b in msg.content if b.type == "text")
    raw = re.sub(r"```json|```", "", raw).strip()
    return json.loads(raw)


def extract(text: str):
    """Returns (facts, mode) where mode is 'llm' or 'rules'."""
    if os.getenv("ANTHROPIC_API_KEY"):
        try:
            return _llm_extract(text), "llm"
        except Exception:
            pass  # fall back silently so the demo never breaks
    return _rule_extract(text), "rules"
