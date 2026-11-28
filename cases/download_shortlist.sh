#!/bin/bash
# Downloads every case PDF in shortlist.csv into cases/pdfs/.
# Run it on your own Mac, from the aristotle_advisor folder:
#     bash cases/download_shortlist.sh
# The PDFs are published open-access by AABRI. They are for this study only:
# do not put them in a public repository.
set -u
cd "$(dirname "$0")"
mkdir -p pdfs
tail -n +2 shortlist.csv | while IFS=, read -r id rest; do
  url="https://jo.aabri.com/manuscripts/${id}.pdf"
  if [ -s "pdfs/${id}.pdf" ]; then echo "have ${id}"; continue; fi
  if curl -sSfL -o "pdfs/${id}.pdf" "$url"; then echo "got  ${id}"; else echo "FAILED ${id}"; rm -f "pdfs/${id}.pdf"; fi
  sleep 1
done
echo "Done. $(ls pdfs/*.pdf 2>/dev/null | wc -l) PDFs in cases/pdfs/"
