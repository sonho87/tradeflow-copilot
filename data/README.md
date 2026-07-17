# Corpus — drop trade-compliance documents here

`ingest.py` reads every `.pdf`, `.txt`, and `.md` file in this folder, chunks it,
embeds it, and builds the searchable index. **Start with 5 docs; grow to ~15.**

## What to put here (all free / public)

| Doc | What it covers | Where to get it |
|---|---|---|
| **Incoterms 2020 summary** | Shipping responsibility terms (FOB, CIF, DDP…) | ICC site / any public Incoterms 2020 explainer — paste into `incoterms-2020.txt` |
| **HS code section/chapter notes** | How goods are classified (e.g. Ch. 61–62 = apparel) | WCO HS nomenclature notes, or India CBIC Customs Tariff — `hs-code-notes.txt` |
| **India–UAE CEPA** | India–UAE trade agreement, tariff concessions, rules of origin | commerce.gov.in / public CEPA text PDF → `india-uae-cepa.pdf` |
| **India–EU FTA status** | India–EU trade negotiation / GSP terms | public EU/India trade brief → `india-eu-fta.txt` |
| **Import documentation checklist** | Bill of Entry, Certificate of Origin, packing list, etc. | any customs broker checklist / DGFT guide → `import-docs-checklist.txt` |
| **Export documentation checklist** | Shipping bill, LUT, e-BRC, etc. | DGFT / customs guide → `export-docs-checklist.txt` |

## Fastest start (your own knowledge = honest content)
You have **14 years of supply-chain + trade-compliance experience**. The quickest, fully-legit
way to seed this corpus is to **write 4–5 short `.txt` notes yourself** from your domain knowledge:
- `incoterms-2020.txt` — the 11 Incoterms and who bears cost/risk where
- `hs-classification-basics.txt` — how HS chapters/headings/subheadings work
- `import-docs-checklist.txt` — documents required to import into UAE / EU
- `rules-of-origin.txt` — how FTA/CEPA origin rules and preferential duty work

This makes the demo *yours* and means you can answer any interview question about the content.
Add official PDFs on top to make it richer.

> Tip: 800–2,000 words per doc is plenty for a great demo. Quality + relevance beats volume.
