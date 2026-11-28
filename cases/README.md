# Case files

The benchmark cases for the validation study live here, one plain-text file
per case. The file name without `.txt` is the case id.

## Getting the cases

1. `shortlist.csv` lists the candidate cases from the AABRI *Journal of
   Business Cases and Applications* that include a teaching note with
   suggested answers. The type and dimension columns come from an automated
   reading of each PDF and need checking.
2. On your own computer, from the `aristotle_advisor` folder, run
   `bash cases/download_shortlist.sh`. It saves the PDFs to `cases/pdfs/`.
3. Run `python cases/prepare_cases.py`. It writes the narrative to
   `cases/<id>.txt` and the teaching note to `cases/teaching_notes/<id>.txt`.
4. Check every case by hand: no teaching-note text or suggested answers in
   the narrative, and no part of the story cut off.

## Rules

- A case file holds only the case narrative, as the decision-maker would
  see it. Never the teaching note or the discussion questions' answers:
  they are the expert benchmark the outputs are scored against.
  `run_batch.py` refuses to run if a case file mentions a teaching note.
- For retrospective cases (the decision was already made and the outcome is
  told), cut the narrative at the point of decision so the advisor does not
  read the outcome.
- Keep the PDFs and teaching notes out of any public repository
  (`.gitignore` already excludes them).

`examples/example_store_closures.txt` is an invented scenario for trying the
tools. It is in a subfolder so it is never run as part of the study.
