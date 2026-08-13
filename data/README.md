# Corpus

`ingest.py` reads every `.pdf`, `.txt`, and `.md` file in this folder, chunks it,
embeds it with a local model, and builds the searchable vector index the agent queries.

## Current documents
- `incoterms-basics.txt` — the Incoterms 2020 rules and who bears cost/risk where
- `hs-classification.txt` — how HS codes are structured and goods are classified
- `import-docs-checklist.txt` — documents required to clear an import
- `customs-holds-playbook.txt` — common reasons shipments are held and how to resolve them

## Adding your own
Drop any `.txt`, `.md`, or `.pdf` trade-compliance document here (Incoterms, HS-code
notes, FTA/rules-of-origin texts, customs checklists), then re-run:

```bash
python backend/ingest.py
```

The agent answers only from what is in this folder and cites the source document, so the
quality of its answers tracks the quality of the corpus. A few focused, accurate documents
work better than a large, noisy pile.
