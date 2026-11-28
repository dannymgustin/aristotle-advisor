# The Aristotle Advisor

A philosophical advisor for business decisions. The Aristotle Advisor builds on conventional business analysis by examining truth and evidence, moral obligations, cultural context and stakeholder perspectives. It analyzes a decision along eight professional-judgment dimensions, grounds each analysis in a curated, citation-checked library of 40 philosophical, behavioral and management sources, challenges its own reasoning in a four-step review, and leaves the decision to the accountable person.

Built by Daniel Gustin for the NYU School of Professional Studies AI Lab (sponsor: Dr. Andres Fortino) as the Applied Technical Project for the MS in Management and Analytics, Fall 2026.

## What the study found

The advisor was compared with the same model asked plainly (A) and with the same eight-dimension checklist requested in a single prompt (C), on 24 business cases with teaching notes from the open-access *Journal of Business Cases and Applications* (AABRI).

| Design | Model calls | Coverage of expert issues, synthetic validation | Coverage of case authors' own answers, final validation | Cost per decision |
|---|---|---|---|---|
| A, plain model | 1 | 0.608 | 0.676 | $0.04 |
| B, full Aristotle Advisor | 12 | 0.608 | 0.613 | $0.40 |
| C, checklist in one prompt | 1 | 0.698 | 0.730 | $0.09 |

- **Synthetic validation:** expert issue lists drafted by a model from the teaching notes; outputs scored by a model judge blind to condition; pre-registered.
- **Final validation:** the case authors' own answers to their teaching-note questions (130 answers, verbatim) as human-expert ground truth; same judge. Designed after the synthetic results and not pre-registered.
- The full architecture did not find more of the issues that matter than the plain model, and the single-prompt checklist found the most. The architecture was clearly better at handling uncertainty and, when a key fact was withheld, noticed the gap in 4 of 6 cases without inventing it.
- A one-page redesign, the **Aristotle Brief** (two model calls), kept those strengths at about $0.12 per decision.

Full results are in [`results/`](results/); the study's plan and prompts are in [`docs/`](docs/).

## Quick start (demo mode, free, no API key)

Requires Python 3.11 or later.

```bash
git clone https://github.com/<your-username>/aristotle-advisor.git
cd aristotle-advisor
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python -m web.server               # opens http://127.0.0.1:8765
```

In the browser:

1. Type or paste a decision (or click **Try the sample**).
2. Optionally write what you would decide now, before reading any advice.
3. Choose the **one-page Brief** or the **full memorandum**, **Demo** mode, and which moral traditions to draw on (or **Secular only**).
4. Watch the eight analyses and the four-step review run, then read the advice, open any cited source, and fill in the Human Decision Record yourself.

Demo mode runs the whole pipeline with a placeholder model, so every screen works but the text is placeholder text. It costs nothing.

A command-line version: `python run_demo.py "Your decision scenario."`

## Live mode (real model)

Live mode calls the Anthropic API and needs your own key. Set it in the terminal before starting the server; the web page never asks for it.

```bash
export ANTHROPIC_API_KEY="your-key"
python -m web.server
```

Then choose **Live** in the run menu. A full memorandum costs about $0.40 and takes a few minutes; a Brief about $0.12. The model defaults to `claude-sonnet-5-5` and can be changed with `ARISTOTLE_MODEL`.

## How it works

| Part | Folder | What it does |
|---|---|---|
| Eight dimensions | `dimensions/` | Evidence and Uncertainty, Alternatives, Stakeholders, Virtues and Character, Moral and Wisdom Counsel, Bias Audit, AI and Analytics Audit, Reflection and Learning. Each is a separate model call with its own retrieved sources. |
| Knowledge base | `knowledge_base/` | 40 entries in 13 source groups (Aristotle, the Stoics, Confucius, the Bhagavad Gita, Spinoza, Adam Smith, Kant, Mill, Popper, Franklin, behavioral science, AI and decision-support research, the NIST AI RMF), each with edition, locator and verification state. |
| Spinoza-Popper Gateway | `gateway/` | Four steps: name the first framing, ground it in the analyses, build the strongest case against it, then form an advisory lean that says what the challenge changed. |
| Memorandum and Brief | `advisor/` | The 14-element memorandum, the one-page Brief, integrity checks (unmatched quotations, figures not in the case, citations never offered), and the prompt framing. |
| Web app | `web/` | Local browser app; standard library only. |
| Study tools | `study/`, `tools/`, `run_batch.py` | Batch runs, the blind judge, scoring, statistics, robustness tests and both validations. |
| Tests | `tests/` | 182 automated tests; run `cd tests && python -m pytest -q`. They use the placeholder model and need no key. |

The advisor gives advice, not decisions: the lean is labeled as advice, every memorandum includes the strongest dissenting case, and only the user fills in the Human Decision Record.

## Reproducing the study

The case narratives, teaching notes and the expert profiles derived from them are **not included**, because the AABRI cases are copyrighted (see the AABRI copyright policy). The scripts to rebuild them are:

```bash
bash cases/download_shortlist.sh      # downloads the case PDFs from jo.aabri.com
python cases/prepare_cases.py         # splits narrative from teaching note
python cases/clean_cases.py           # cuts retrospective cases at the decision point
```

Then follow [`docs/STUDY_PROTOCOL.md`](docs/STUDY_PROTOCOL.md). The expert profiles are drafted with `python -m study.draft_profiles` and must be verified before scoring; the final validation's answer units are cut with `python -m study.tn_validation split`. The main study's two runs cost about $25 in API usage and their scoring about $17.

The [`results/`](results/) folder holds the study's scores and summaries (per-issue and per-output scores, run records with prompt and knowledge-base fingerprints, robustness and moral-framework results, the second-judge reliability check, and the final validation). The advisor's full memoranda are not included because they quote the cases.

## Documents

- [`docs/PREREGISTRATION.md`](docs/PREREGISTRATION.md): hypotheses, measures and analysis plan, frozen before the run (advisor prompts `4d5e834e`, judge prompts `d7ce5191`, knowledge base `efdc046b`)
- [`docs/PROMPTS.md`](docs/PROMPTS.md): every prompt used in the study
- [`docs/STUDY_PROTOCOL.md`](docs/STUDY_PROTOCOL.md): step-by-step procedure
- [`docs/DECISIONS_2026-11-26.md`](docs/DECISIONS_2026-11-26.md): design decisions taken before the run
- [`docs/KNOWLEDGE_BASE.md`](docs/KNOWLEDGE_BASE.md): the source library and how it was checked

## Changes after the study

On 2026-11-27, at the sponsor's request, the advisor's purpose (a philosophical advisor for business decisions) was added to its prompts, and Aristotle, the Stoics and Spinoza were added to secular-only mode. The study's results come from the frozen version; the prompts without the new framing still reproduce fingerprint `4d5e834e`, which a test checks.

## Limitations

All scoring was done by language-model judges, checked against a second model rather than independent human raters; one model family was used throughout; 24 cases from one journal. See the final report for the full discussion.

## Author

Daniel Gustin, MS in Management and Analytics, NYU School of Professional Studies, 2026.
