# RE-JOIN Consortium publications

A one-page website listing every journal article and preprint in PubMed that credits one of the RE-JOIN Consortium's NIH UC2 awards (AR082186, AR082195, AR082196, AR082197, AR082200).

## How it stays current

A GitHub Action (`.github/workflows/refresh.yml`) runs `scripts/refresh.py` every Monday. It searches PubMed by award number, rebuilds `pubs.json`, links preprints to their published versions, and commits only if something changed. GitHub Pages then republishes the site automatically. To run it now: **Actions → Refresh publications from PubMed → Run workflow**.

## Common edits

- **Hide a paper:** add its PMID to `exclude.txt` and commit. The list rebuilds right away.
- **Team names and institutions:** edit the `T={...}` line near the top of the script in `index.html`.
- **Add an award:** add it to `GRANTS` in `scripts/refresh.py` and to `G` and `T` in `index.html`.

## Files

| File | What it is |
|---|---|
| `index.html` | The page (no build step) |
| `pubs.json` | Publication data, generated |
| `updated.json` | Date of the last PubMed search, generated |
| `scripts/refresh.py` | PubMed refresh script (Python standard library only) |
| `exclude.txt` | PMIDs to leave off the site |

Data: PubMed, U.S. National Library of Medicine.
