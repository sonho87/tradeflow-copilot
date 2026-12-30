"""
update_india.py: refresh the saved copy of India's ITC(HS) import codes from the DGFT website.

    python backend/update_india.py

Nothing is saved unless every chapter was read and the result looks complete.
"""
import datetime
import html
import json
import os
import re
from concurrent.futures import ThreadPoolExecutor

import httpx

UK = "https://www.trade-tariff.service.gov.uk/api/v2/headings/"
HOME = "https://www.dgft.gov.in/CP/"
OUT = os.path.join(os.path.dirname(__file__), "tariffs", "india.json")
# 77 is reserved for future use in the Harmonized System.
# Codes the website still lists although a DGFT notice withdrew them. Checked by hand on 26 Dec 2026.
# When a new "Syncing of ITC (HS)" notice comes out, check its "Deleted" rows and add any that are still listed.
WITHDRAWN = {
    # Notifications 09/2025-26 and 44/2025-26 (Finance Act 2025)
    "10063020", "29032900", "29309040", "29309050", "29309060", "29309070", "29309080", "29309093", "29309095",
    "29309097", "29315900", "29333100",
    # Notifications 15/2026-27 and 24/2026-27 (Finance Act 2026)
    "29159099", "86090000",
    # The list has no heading 2990 or 9808, so these look like typing mistakes
    "29909091", "98089299",
}
CHAPTERS = [f"{n:02d}" for n in range(1, 99) if n != 77]


def read_chapter(client, chapter):
    params = {"requestType": "ApplicationRH", "actionVal": "preview", "screenId": "90000802", "itc-code": chapter, "type": "1"}
    response = client.post(HOME + "webHP", params=params)
    response.raise_for_status()
    codes = {}
    for row in response.json():
        code = (row["itcCode"] or "").strip()
        if code.startswith(chapter) and re.fullmatch(r"\d{2}|\d{4}|\d{6}|\d{8}", code):
            codes[code] = " ".join(html.unescape(row["itcDescription"] or "").split())
    return codes


def fill_gaps(codes):
    """The website leaves out some 4 and 6-digit lines. Those are international, so take their wording from the UK list."""
    full = [c for c in codes if len(c) == 8]
    missing = {c[:4] for c in full if c[:4] not in codes and not c.endswith("0000")}
    missing |= {c[:6] for c in full if c[:6] not in codes and not c.endswith("00")}
    headings = sorted({m[:4] for m in missing})

    def read_uk(heading):
        response = httpx.get(UK + heading, timeout=30)
        if response.status_code == 404:
            return {}
        response.raise_for_status()
        data = response.json()
        lines = {}
        for item in [data["data"]] + data.get("included", []):
            a = item.get("attributes") or {}
            if item["type"] == "heading" or (item["type"] == "commodity" and a["producline_suffix"] == "80"):
                code = a["goods_nomenclature_item_id"]
                key = heading if item["type"] == "heading" else code[:6] if code.endswith("0000") else None
                if key:
                    lines.setdefault(key, " ".join((a.get("description_plain") or a["description"]).split()))
        return lines

    with ThreadPoolExecutor(4) as pool:
        for lines in pool.map(read_uk, headings):
            codes.update({key: text for key, text in lines.items() if key in missing})
    print(f"{len(missing)} missing group lines, not found in the UK list: {sorted(m for m in missing if m not in codes)}")


def main():
    headers = {"User-Agent": "Mozilla/5.0", "X-Requested-With": "XMLHttpRequest", "Referer": HOME}
    with httpx.Client(headers=headers, timeout=40, follow_redirects=True) as client:
        client.get(HOME)
        with ThreadPoolExecutor(3) as pool:  # a few at a time, to be gentle on the site
            chapters = list(pool.map(lambda c: read_chapter(client, c), CHAPTERS))
    codes = {code: text for chapter in chapters for code, text in chapter.items() if code not in WITHDRAWN}
    fill_gaps(codes)
    full = [c for c in codes if len(c) == 8]
    empty = [n for n, found in zip(CHAPTERS, chapters) if not any(len(c) == 8 for c in found)]
    # A heading with a single code, such as 09030000, has no separate heading row.
    orphans = [c for c in full if c[:4] not in codes and not c.endswith("0000")]
    print(f"{len(full)} codes, {len(empty)} empty chapters {empty}, {len(orphans)} without a heading {orphans[:10]}")
    if len(full) < 11000 or empty or orphans:
        raise SystemExit("This looks incomplete, so nothing was saved.")
    data = {"source": "DGFT ITC(HS) import codes", "date": datetime.date.today().isoformat(), "codes": dict(sorted(codes.items()))}
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=0)
    print("Saved", OUT)


if __name__ == "__main__":
    main()
