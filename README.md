# Compliance-Screening Agent

Built by Amit Sahu (Bengaluru, India — available full-time now) as a working example of a production-style AI compliance agent for KYB/AML onboarding.

## The problem
A compliance platform onboarding fintechs, marketplaces and payment companies has to screen every new customer against sanctions and watchlists, score the risk, and decide fast — but a wrong "clear" is a regulatory failure, and a wrong "block" is a lost customer. A demo that auto-clears everything is not the job; a workflow that knows when a human must decide is.

## What this does
A multi-step agent graph, implemented in stdlib-only Python (no dependencies, no API keys needed). The graph is:

```
ingest → screen (watchlist match + evidence) → score (risk) → gate
   gate: no match + high confidence + low risk → auto-clear (logged)
         any match, or low confidence         → human review (nothing cleared)
```

- **Ingest:** normalises an onboarding case (individual or company, country, date of birth, notes).
- **Screen:** fuzzy name matching (including aliases) against a local sanctions/watchlist file, with date-of-birth and country corroboration. Every candidate match carries its evidence — which list, which fields matched, and how strongly.
- **Score:** risk 0–100 from country risk, match strength, and risk signals read from the case notes.
- **Gate:** the hard safety rule — a case is **never auto-cleared while any watchlist match exists**, whatever the confidence. Low-confidence cases (e.g. missing identity data) are also routed to a human reviewer instead of being cleared on a guess.
- **Audit log:** every graph node logs its decision, so any clear or escalation can be traced.

A deterministic mock stands in where a real LLM API would plug in (marked `LLM_SEAM` in the code); swap that function for an OpenAI/Gemini/Claude call and nothing else changes. The screening, scoring and gating logic maps 1:1 onto a LangGraph/LangChain agent, and the watchlist file stands in for a vendor API (the 80+ identity/compliance vendors a platform like this orchestrates). All watchlist entries and cases are fictional test data, for demo and eval purposes only.

## Run it
```bash
python3 main.py        # demo on the sample cases in data/
python3 eval.py        # runs the checks and prints a pass/fail report
```

Eval checks (23): screening accuracy on a 4-case gold set (sanctioned individual, front company, designated commodities trader, politically exposed person), false-positive handling (a similar name with a different date of birth and country is not matched and is cleared), the hard safety rule (a real match is never auto-cleared and never auto-approved), the confidence gate (a case with missing identity data is queued for human review), clean cases auto-clearing, matches citing their evidence and source list, risk scores separating flagged cases from clean ones, and a complete 4-node audit log.

## How it maps to the AiPrise Software Engineer I role
| Posting requirement | Where it is shown here |
|---|---|
| Build AI-powered compliance agents (KYB/AML, sanctions screening, risk scoring) | The whole agent: screen → score → gate, with a human-in-the-loop safety rule |
| Build scalable REST APIs and microservices orchestrating checks across vendors | `screen()` is one vendor-check step; each check is a pure function over a case, ready to sit behind a REST endpoint or an orchestration API |
| Develop case management workflows and business logic for KYB/AML | The gate produces case outcomes (auto-clear / flagged / queued) with decisions a case-management UI can consume |
| Create data pipelines for ingesting, transforming, routing compliance data | `ingest()` normalises raw onboarding cases; the audit log is the routing trace |
| Strong Python; REST APIs; relational databases; Docker, CI/CD | Stdlib-only Python, no hidden dependencies — runs anywhere, including a Docker container, with an eval harness as the CI check |
| Knowledge of compliance workflows (KYC/KYB, AML, sanctions screening) | Watchlist data is organised by real list families (OFAC SDN, EU Consolidated, UN, UK HMT); the gate encodes the "never auto-clear a match" rule |
| Background working with ML/AI systems; data-intensive applications | LLM seam + risk scoring + eval harness measuring screening accuracy and false positives |

## Push it to GitHub
```bash
cd compliance-screening-agent
git init
git add .
git commit -m "Initial commit: Compliance-Screening Agent"
git branch -M main
git remote add origin https://github.com/zach-1o/compliance-screening-agent.git
git push -u origin main
```
Repo name: `compliance-screening-agent` — create it on github.com/zach-1o first (empty repo, no README).
