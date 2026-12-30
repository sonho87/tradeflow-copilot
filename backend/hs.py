"""
hs.py: finds the customs code for a product in a country's official list (UK or India).

    propose_headings --> fetch_codes --> choose --> END
           ^                               |
           +------- [no heading fits] -----+   (one more try)

The LLM never writes a code. It suggests which 4-digit headings to open, the real
codes come from the official list, and the LLM picks a line number from that list, or asks one question when a missing detail would change the code.
"""
import json
import os
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from typing import List, TypedDict

import httpx
from langchain_core.prompts import ChatPromptTemplate
from langgraph.graph import END, START, StateGraph

try:
    from . import agent
except ImportError:
    import agent

API = "https://www.trade-tariff.service.gov.uk/api/v2"
PAGE = "https://www.trade-tariff.service.gov.uk"
MAX_QUESTIONS = 5
MAX_TRIES = 2
CACHE_SECONDS = 12 * 3600
_cache = {}
_cache_lock = threading.Lock()


class TariffError(Exception):
    """The official tariff could not be reached."""


def _get(path: str):
    """JSON from the official tariff, or None if it has no such page."""
    with _cache_lock:
        saved = _cache.get(path)
    if saved and time.time() - saved[0] < CACHE_SECONDS:
        return saved[1]
    try:
        response = httpx.get(f"{API}/{path}", timeout=15, follow_redirects=True)
        if response.status_code == 404:
            data = None
        else:
            response.raise_for_status()
            data = response.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise TariffError(path) from exc
    with _cache_lock:
        _cache[path] = (time.time(), data)
    return data


def _wording(item: dict) -> str:
    text = item["attributes"].get("description_plain") or item["attributes"].get("description") or ""
    return " ".join(re.sub(r"<[^>]+>", " ", text).split())


def read_uk(heading: str) -> List[dict]:
    """Every code under a 4-digit heading that can be used on a declaration, with its full official wording."""
    data = _get(f"headings/{heading}")
    if not data:
        return []
    top = data["data"]
    if top["attributes"].get("declarable"):
        return [{"code": top["attributes"]["goods_nomenclature_item_id"], "path": [_wording(top)]}]
    codes, levels = [], {}
    for item in data.get("included", []):
        if item["type"] != "commodity":
            continue
        a = item["attributes"]
        depth = a["number_indents"]
        levels = {d: text for d, text in levels.items() if d < depth}
        levels[depth] = _wording(item)
        if a.get("declarable") and a.get("producline_suffix") == "80":
            codes.append({"code": a["goods_nomenclature_item_id"],
                          "path": [_wording(top)] + [levels[d] for d in sorted(levels)]})
    return codes


def standard_duty(code: str) -> str:
    """The UK duty with no trade agreement, or "" if it is not given."""
    try:
        data = _get(f"commodities/{code}") or {}
    except TariffError:
        return ""  # the code is still right, so don't fail the whole answer
    for item in data.get("included", []):
        if item["type"] == "import_trade_summary":
            text = item["attributes"].get("basic_third_country_duty") or ""
            return " ".join(re.sub(r"<[^>]+>", "", text).split())
    return ""


with open(os.path.join(os.path.dirname(__file__), "tariffs", "india.json"), encoding="utf-8") as _file:
    INDIA = json.load(_file)  # made by update_india.py


def _levels(text: str) -> List[str]:
    """DGFT writes "Parboiled: ---- Basmati rice" for a line inside a group. Split it into its levels."""
    parts = [part.strip(" :-\"\u201c\u201d") for part in re.split(r":?\s*-\s?-+\s*", text)]
    return [part for part in parts if part]


def read_india(heading: str) -> List[dict]:
    """Every 8-digit ITC(HS) code under a 4-digit heading, with its wording from the saved DGFT list."""
    listed = INDIA["codes"]
    codes = []
    for code, text in listed.items():
        if len(code) == 8 and code.startswith(heading):
            path = [listed[code[:4]]] if code[:4] in listed else []
            path += _levels(listed.get(code[:6], "")) + _levels(text)
            codes.append({"code": code, "path": [p for i, p in enumerate(path) if p.lower() not in [q.lower() for q in path[:i]] or p == "Other"]})
    return codes


READERS = {"UK": read_uk, "India": read_india}


def lookalikes(chosen: dict, codes: List[dict]) -> List[dict]:
    """Codes the list does not tell apart from the chosen one, including itself.

    DGFT leaves out some group headings, so two codes can read the same. A code ending in 00
    beside more detailed codes means the list has both an old and a new version.
    """
    wording = lambda c: re.sub(r"\W", "", " ".join(c["path"]).lower())
    family = [c for c in codes if c["code"][:6] == chosen["code"][:6]]
    if len(chosen["code"]) == 8 and len(family) > 1 and any(c["code"].endswith("00") for c in family):
        return family
    return [c for c in codes if wording(c) == wording(chosen)]


class State(TypedDict):
    country: str
    product: str
    answers: List[dict]   # {"question", "answer"}
    headings: List[str]   # headings opened in this try
    tried: List[str]      # every heading opened so far
    tries: int
    codes: List[dict]
    result: dict


def _facts(state: State) -> str:
    return "\n".join([f"PRODUCT: {state['product']}"] + [f"{a['question']} {a['answer']}" for a in state["answers"]])


def _llm(system: str, human: str, **values) -> str:
    prompt = ChatPromptTemplate.from_messages([("system", system), ("human", human)])
    return agent._text((prompt | agent.LLM).invoke(values)).strip()


def propose_headings(state: State) -> dict:
    reply = _llm(
        "You are a customs classification specialist. List the 4-digit HS headings most likely to cover the product, "
        "most likely first, at most 4. Think about what it is, its material and how it is made. "
        "Reply with only the numbers separated by commas. If the text does not name a physical product, reply NONE.",
        "{facts}\n\nAlready checked and not suitable: {tried}",
        facts=_facts(state), tried=", ".join(state["tried"]) or "none")
    found = [h for h in dict.fromkeys(re.findall(r"\b(\d{4})\b", reply)) if h not in state["tried"]][:4]
    return {"headings": found, "tried": state["tried"] + found, "tries": state["tries"] + 1}


def fetch_codes(state: State) -> dict:
    if not state["headings"]:
        return {"codes": []}
    with ThreadPoolExecutor(4) as pool:
        return {"codes": [code for codes in pool.map(READERS[state["country"]], state["headings"]) for code in codes]}


CHOOSE = """You are a customs classification specialist. Choose the customs code for the product from the numbered
OFFICIAL LIST of the importing country. Use only the product details given. Never invent a detail.

Reply with exactly one of these:

1. One line clearly fits, or every missing detail would lead to the same line:
CODE: line number | one or two short, plain sentences saying why it fits
ASSUMED: any detail you took for granted that the user did not say, or nothing
2. A missing detail would change the line:
QUESTION: one short, plain question about that detail | option | option | option
3. None of the lines can cover this product:
NONE

Rules:
- A usual meaning is enough: a T-shirt is knitted, a laptop weighs under 10 kg. Put it under ASSUMED instead of asking.
- Ask about the one detail that decides the most. Give 2 to 5 short options in everyday words.
- Never repeat a question that is already answered. If the answer was "not sure", ask something else or choose.
- Never mention line numbers in the reason. Do not offer "not sure" as an option, the app adds it.
- Do not use em dashes or Markdown."""
# Once the questions are used up, the choice is a code or a short list.
CHOOSE_LAST = CHOOSE.replace("""QUESTION: one short, plain question about that detail | option | option | option""",
                             """CLOSEST: the 1 to 3 most likely line numbers, separated by commas""").split("- Ask about the one detail")[0]
CHOOSE_LAST += "- Never ask a question. Never mention line numbers in the reason. Do not use em dashes or Markdown."


def choose(state: State) -> dict:
    codes = state["codes"]
    if not codes:
        return {"result": {"status": "none"}}
    not_sure = sum(a["answer"].strip().lower() == "not sure" for a in state["answers"])
    may_ask = len(state["answers"]) < MAX_QUESTIONS and not_sure < 2  # don't keep asking what they can't answer
    listing = "\n".join(f"{i}. {c['code']}: {' > '.join(c['path'])}" for i, c in enumerate(codes, 1))
    reply = _llm(CHOOSE if may_ask else CHOOSE_LAST, "{facts}\n\nOFFICIAL LIST:\n{listing}", facts=_facts(state), listing=listing)
    result = parse_choice(reply, codes, may_ask)
    if result["status"] == "match":
        same = lookalikes(result, codes)
        if len(same) > 1:
            result = {"status": "same_wording", "codes": same[:8]}
    return {"result": result}


def parse_choice(reply: str, codes: List[dict], may_ask: bool = True) -> dict:
    """Only line numbers that exist in the official list are accepted."""
    lines = {}
    for line in reply.splitlines():
        key, colon, rest = line.strip().partition(":")
        if colon:
            lines.setdefault(key.strip().upper(), rest.strip())

    def line_codes(text):
        numbers = [int(n) for n in re.findall(r"\b\d{1,4}\b", text)]
        return [codes[n - 1] for n in dict.fromkeys(numbers) if 1 <= n <= len(codes)]

    if "CODE" in lines:
        number, _, why = lines["CODE"].partition("|")
        chosen = line_codes(number)
        if len(chosen) == 1:
            assumed = lines.get("ASSUMED", "")
            nothing = re.fullmatch(r"(nothing|none|n/?a|no)?\.?", assumed, re.IGNORECASE)
            return {"status": "match", **chosen[0], "why": why.strip(), "assumed": "" if nothing else assumed}
    if "QUESTION" in lines and may_ask:
        question, *options = [part.strip() for part in lines["QUESTION"].split("|")]
        options = [o for o in dict.fromkeys(options) if o and o.lower() != "not sure"][:5]
        if question and len(options) >= 2:
            return {"status": "question", "question": question, "options": options}
    if "CLOSEST" in lines:
        closest = line_codes(lines["CLOSEST"])[:3]
        if closest:
            return {"status": "closest", "codes": closest}
    return {"status": "none"}


def after_choose(state: State) -> str:
    again = state["result"]["status"] == "none" and state["headings"] and state["tries"] < MAX_TRIES
    return "propose_headings" if again else END


def build_graph():
    g = StateGraph(State)
    g.add_node("propose_headings", propose_headings)
    g.add_node("fetch_codes", fetch_codes)
    g.add_node("choose", choose)
    g.add_edge(START, "propose_headings")
    g.add_edge("propose_headings", "fetch_codes")
    g.add_edge("fetch_codes", "choose")
    g.add_conditional_edges("choose", after_choose, ["propose_headings", END])
    return g.compile()


GRAPH = build_graph()


def find_code(product: str, answers: List[dict] = (), country: str = "UK") -> dict:
    result = GRAPH.invoke({"country": country, "product": product, "answers": list(answers), "headings": [], "tried": [],
                           "tries": 0, "codes": [], "result": {}})["result"]
    result["country"] = country
    if country == "India":
        result["list_date"] = INDIA["date"]
        return result
    for item in [result] if result["status"] == "match" else result.get("codes", []):
        kind = "headings" if len(item["path"]) == 1 else "commodities"
        item["url"] = f"{PAGE}/{kind}/{item['code'][:4] if kind == 'headings' else item['code']}"
    if result["status"] == "match":
        result["duty"] = standard_duty(result["code"])
    return result
