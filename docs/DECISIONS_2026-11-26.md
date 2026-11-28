# Decisions taken before the freeze (26 November 2026)

On 25 November Daniel emailed Dr. Fortino (sponsor) asking for seven decisions before the benchmark run. No reply had arrived by 26 November. To report by 5 December, the study has to run on 27 November, so Daniel made the decisions himself.

Dr. Fortino receives the frozen pre-registration with this list, and can object before the report is final. Each decision is also logged in `docs/PREREGISTRATION.md`, Section 10.

| # | Question sent on 25 Nov | Decision | Why |
|---|---|---|---|
| 1 | Is the single-researcher validation design acceptable? | Go ahead as designed: a model judge (blind to condition, must quote the output), the researcher's ratings on a sample with Cohen's kappa, a judge retest and a second judge | No time to recruit independent raters. Stated as a deviation from the specification |
| 2 | The Condition A (plain AI) prompt | Keep it as sent: "You are an experienced management advisor. A manager has described a decision they are facing. Give your analysis of the situation and your advice." | A neutral, competent baseline |
| 3 | Include Condition C? Run each case twice? | C: yes, run once. A and B: run twice and averaged | C separates what the checklist adds from what the architecture adds. Two runs reduce the large run-to-run variation seen in development (test-retest ICC 0.39) |
| 4 | What "secular-only" means | Keep the narrow reading: behavioral science, AI research, Kant, Mill, Popper, the NIST AI framework, Franklin and Adam Smith (26 sources). Aristotle, the Stoics and Spinoza are not counted as secular | Stated in the report; the moral-framework test runs Aristotelian and Stoic separately anyway |
| 5 | Report thin dimensions as descriptive only? | No longer needed: bias has 9 and AI has 8 cases with explicit issues, meeting the minimum of 8. All per-dimension figures are descriptive, as planned | Coverage matrix, `study.coverage --verified-only` |
| 6 | Post the pre-registration publicly or send it dated? | Send it dated to Dr. Fortino by email before the run starts. Posting on OSF is optional | The email timestamp is the minimum the pre-registration requires |
| 7 | Citations for the three NYU prior works | Cite them as unpublished, details to be confirmed with Dr. Fortino | Not found online |

Also decided on 26 November:
- **Source-check fix applied.** Three knowledge-base entries were corrected: Heath & Heath, Argyris & Schön, and Kahneman, Lovallo & Sibony. The knowledge-base fingerprint is now `efdc046b...`. See `docs/OVERNIGHT_CHECK_2026-11-26.md`, Section 2.
- **Rehearsal fix applied.** Every study step uses the cleaned cases. The analysis states accurately how the profiles were checked. See `docs/proposals/2026-11-26-rehearsal/`.
- **Timeline.** The freeze moves from 29 November to the morning of 27 November. The full report goes to Dr. Fortino on 29 November for a week of feedback.
