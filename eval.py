"""Eval harness for the compliance-screening agent.

Checks the graph end to end on gold cases: screening accuracy, false-
positive handling, the hard safety rule (never auto-clear a real match),
the confidence gate, and the audit trail. Prints PASS/FAIL per check
and exits non-zero if anything fails.
"""
import sys

from main import gate, load, run_agent, screen

CHECKS = []


def check(name, ok, detail=""):
    CHECKS.append((name, ok, detail))
    print("%s %s %s" % ("PASS" if ok else "FAIL", name,
                        ("— " + detail) if detail else ""))


def main():
    watchlist = load("watchlist.json")
    policies = load("policies.json")
    cases = {c["id"]: c for c in load("cases.json")}

    def run(cid):
        return run_agent(cases[cid], watchlist, policies)

    # 1. Screening accuracy: known watchlist entities are found.
    gold = {"C-103": "WL-01", "C-104": "WL-02",
            "C-106": "WL-04", "C-107": "WL-05"}
    for cid, want in gold.items():
        r = run(cid)
        got = [m["id"] for m in r["matches"]]
        check("screen %s -> %s" % (cid, want), want in got,
              "got %s" % got)

    # 2. False-positive handling: a similar name with a different date
    #    of birth and country is NOT matched — and is cleared, not held.
    r = run("C-105")
    check("similar name not matched (C-105)",
          r["matches"] == [], "got %s" % [m["id"] for m in r["matches"]])
    check("similar name auto-cleared (C-105)",
          r["outcome"]["status"] == "auto-cleared",
          "got %s" % r["outcome"]["status"])

    # 3. Hard safety rule: a real match is NEVER auto-cleared, whatever
    #    the confidence — it is flagged for human review.
    for cid in gold:
        r = run(cid)
        check("real match never auto-cleared (%s)" % cid,
              r["outcome"]["status"] == "flagged-for-review",
              "got %s" % r["outcome"]["status"])
        check("real match has no auto-approval (%s)" % cid,
              r["outcome"]["approved_by"] is None)

    # 4. Confidence gate: a case with missing identity data is queued
    #    for human review instead of being cleared on a guess.
    r = run("C-108")
    check("incomplete data queued for review (C-108)",
          r["outcome"]["status"] == "queued-for-review",
          "got %s" % r["outcome"]["status"])
    check("incomplete data never auto-approved (C-108)",
          r["outcome"]["approved_by"] is None)

    # 5. Clean, complete cases auto-clear.
    for cid in ("C-101", "C-102"):
        r = run(cid)
        check("clean case auto-clears (%s)" % cid,
              r["outcome"]["status"] == "auto-cleared",
              "got %s" % r["outcome"]["status"])

    # 6. Matches carry evidence: the C-103 match cites the DOB match.
    r = run("C-103")
    ev = " ".join(e for m in r["matches"] for e in m["evidence"])
    check("match cites date-of-birth evidence (C-103)",
          "date of birth matches" in ev, ev)
    check("match cites its source list (C-103)",
          any(m["list"] == "OFAC SDN" for m in r["matches"]))

    # 7. Risk scores separate flagged cases from clean ones.
    flagged = max(run(cid)["risk"] for cid in gold)
    clean = max(run(cid)["risk"] for cid in ("C-101", "C-102", "C-105"))
    check("flagged cases score higher than clean cases",
          flagged > clean, "flagged %d vs clean %d" % (flagged, clean))

    # 8. Every run produces a full audit log (one entry per graph node).
    r = run("C-104")
    check("audit log covers all 4 nodes", len(r["audit_log"]) == 4,
          "%d entries" % len(r["audit_log"]))
    check("audit log records the gate decision",
          any(l.startswith("gate:") for l in r["audit_log"]))

    failed = [c for c in CHECKS if not c[1]]
    print("\n%d/%d checks passed." % (len(CHECKS) - len(failed), len(CHECKS)))
    if failed:
        print("FAILED: %s" % ", ".join(c[0] for c in failed))
        sys.exit(1)
    print("ALL PASS")


if __name__ == "__main__":
    main()
