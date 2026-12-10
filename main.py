"""AI compliance-screening agent (KYB/AML, sanctions screening).

Screens an onboarding entity against local sanctions/watchlist data,
flags matches with evidence, risk-scores the case, and routes it
through a confidence gate. The hard safety rule: a case is NEVER
auto-cleared while any watchlist match exists — it goes to a human
compliance reviewer.

The graph is:

    ingest -> screen (watchlist match + evidence) -> score (risk)
           -> gate
       gate: no match + high confidence -> auto-clear (logged)
             any match, or low confidence -> human review (nothing cleared)

Stdlib-only Python (no API keys, no dependencies). A deterministic mock
stands in where a real LLM API would plug in (marked LLM_SEAM); swap
that function for an OpenAI/Gemini/Claude call and nothing else changes.

All watchlist entries and cases are fictional test data, for demo and
eval purposes only — never real sanctions data.

Run:  python3 main.py     # demo on the sample cases in data/
      python3 eval.py     # checks and pass/fail report
"""
import json
import os
import re

BASE = os.path.dirname(os.path.abspath(__file__))

# ---------------------------------------------------------------- LLM seam
def llm_seam(prompt):
    """Deterministic stand-in for an LLM call. Replace with a real
    LLM API call (OpenAI/Gemini/Claude) — same input, same output shape.

    Reads the case notes and returns the risk signals it finds, as a
    list of (signal, weight) pairs."""
    text = prompt.lower()
    signals = []
    if "sanctions" in text or "designated" in text:
        signals.append(("sanctions-list signal in notes", 40))
    if "front company" in text or "circumvention" in text:
        signals.append(("sanctions-evasion pattern", 30))
    if "politically exposed" in text or "pep" in text:
        signals.append(("politically exposed person", 25))
    if "missing" in text or "not yet supplied" in text:
        signals.append(("incomplete identity data", 20))
    if "high-value" in text:
        signals.append(("high-value account", 10))
    return signals

# ---------------------------------------------------------------- helpers
def tokens(name):
    return set(re.findall(r"[a-z0-9]+", name.lower()))


def name_similarity(a, b):
    """Jaccard similarity over name tokens; aliases counted too."""
    ta, tb = tokens(a), tokens(b)
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / len(ta | tb)

# ---------------------------------------------------------------- graph nodes
def ingest(case):
    """Node 1: normalise the onboarding case for screening."""
    return {"id": case["id"], "name": case["name"],
            "type": case.get("entity_type", "individual"),
            "country": case.get("country"), "dob": case.get("dob"),
            "notes": case.get("notes", "")}


def screen(entity, watchlist, policies):
    """Node 2: match against the watchlist; every candidate match
    carries its evidence (which list, which fields matched)."""
    candidates = []
    for entry in watchlist:
        names = [entry["name"]] + entry.get("aliases", [])
        best = max(name_similarity(entity["name"], n) for n in names)
        evidence = ["name similarity %.2f to '%s'" % (best, entry["name"])]
        if entity["dob"] and entry.get("dob") and entity["dob"] == entry["dob"]:
            best = min(1.0, best + 0.25)
            evidence.append("date of birth matches (%s)" % entity["dob"])
        if entity["country"] and entry.get("country") == entity["country"]:
            best = min(1.0, best + 0.10)
            evidence.append("country matches (%s)" % entity["country"])
        if best >= policies["match_thresholds"]["possible"]:
            candidates.append({"entry": entry, "score": round(best, 2),
                               "evidence": evidence,
                               "strong": best >= policies["match_thresholds"]["strong"]})
    candidates.sort(key=lambda c: -c["score"])
    return candidates


def score(entity, matches, policies):
    """Node 3: risk score 0-100 from country risk, match strength,
    and the LLM seam's signals from the case notes."""
    risk = policies["country_risk"].get(entity["country"], 30)
    for m in matches:
        risk += 45 if m["strong"] else 25
    signals = llm_seam(entity["notes"])
    for _label, weight in signals:
        risk += weight
    # Incomplete identity data caps the score's reliability, not the score.
    return min(100, risk), signals


def gate(entity, matches, risk, confidence):
    """Node 4: confidence gate. NEVER auto-clear while any watchlist
    match exists, whatever the confidence. Low confidence also routes
    to a human reviewer."""
    if matches:
        return {"status": "flagged-for-review",
                "decision": "ESCALATE — watchlist match, human review required",
                "approved_by": None}
    if confidence >= 0.75 and risk <= 30:
        return {"status": "auto-cleared",
                "decision": "CLEAR — no match, low risk, high confidence",
                "approved_by": "agent (high confidence)"}
    return {"status": "queued-for-review",
            "decision": "REVIEW — low confidence or elevated risk",
            "approved_by": None}


def run_agent(case, watchlist, policies):
    """Run the full graph for one case; every step is audit-logged."""
    log = []
    entity = ingest(case)
    log.append("ingest: case=%s name=%s country=%s"
               % (entity["id"], entity["name"], entity["country"]))
    matches = screen(entity, watchlist, policies)
    log.append("screen: %d candidate match(es)%s" % (
        len(matches),
        (" top=%s score=%.2f" % (matches[0]["entry"]["id"], matches[0]["score"]))
        if matches else ""))
    risk, signals = score(entity, matches, policies)
    log.append("score: risk=%d signals=%s" % (
        risk, ", ".join(s for s, _ in signals) or "none"))
    # Confidence is high when identity data is complete and the screen
    # is unambiguous (no borderline match); missing data lowers it.
    confidence = 0.90
    if entity["type"] == "individual" and not entity["dob"]:
        confidence -= 0.25
    if any(0.5 <= m["score"] < 0.8 for m in matches):
        confidence -= 0.20
    confidence = round(max(0.30, confidence), 2)
    outcome = gate(entity, matches, risk, confidence)
    log.append("gate: status=%s" % outcome["status"])
    return {"case": entity["id"], "name": entity["name"],
            "matches": [{"id": m["entry"]["id"], "list": m["entry"]["list"],
                         "score": m["score"], "evidence": m["evidence"]}
                        for m in matches],
            "risk": risk, "confidence": confidence,
            "outcome": outcome, "audit_log": log}


def load(name):
    with open(os.path.join(BASE, "data", name)) as f:
        return json.load(f)


def main():
    cases = load("cases.json")
    watchlist = load("watchlist.json")
    policies = load("policies.json")
    for c in cases:
        r = run_agent(c, watchlist, policies)
        print("== %s (%s) risk=%d conf=%.2f -> %s" % (
            r["case"], r["name"], r["risk"], r["confidence"],
            r["outcome"]["status"]))
        for m in r["matches"]:
            print("   match: %s (%s) score=%.2f — %s" % (
                m["id"], m["list"], m["score"], "; ".join(m["evidence"])))
        print("   decision: %s" % r["outcome"]["decision"])
        for line in r["audit_log"]:
            print("   log: %s" % line)


if __name__ == "__main__":
    main()
