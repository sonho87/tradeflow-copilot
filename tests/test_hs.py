"""Tests for the UK code finder. Uses a fake LLM and a fake tariff: no API keys, no network."""
import os
import unittest
from unittest.mock import patch

os.environ["DEEPSEEK_API_KEY"] = "test"
os.environ["GOOGLE_API_KEY"] = "test"

import httpx
from langchain_core.messages import AIMessage
from langchain_core.runnables import RunnableLambda

from backend import agent, hs


def item(code, indents, text, declarable, suffix="80"):
    return {"type": "commodity", "attributes": {"goods_nomenclature_item_id": code, "number_indents": indents,
            "description_plain": text, "declarable": declarable, "producline_suffix": suffix}}


TARIFF = {
    "headings/6109": {
        "data": {"attributes": {"goods_nomenclature_item_id": "6109000000", "description_plain": "T-shirts, knitted", "declarable": False}},
        "included": [item("6109100000", 1, "Of cotton", False), item("6109100010", 2, "T-shirts", True),
                     item("6109100090", 2, "Other", True), item("6109900000", 1, "Of other materials", False),
                     item("6109902000", 2, "Of wool", True)]},
    "headings/9705": {"data": {"attributes": {"goods_nomenclature_item_id": "9705000000", "description_plain": "Whole heading", "declarable": True}}},
    "commodities/6109100010": {"included": [{"type": "import_trade_summary", "attributes": {"basic_third_country_duty": "<span>12.00</span> %"}}]},
}


class Finder(unittest.TestCase):
    def find(self, replies, answers=(), country="UK"):
        self.prompts, replies = [], iter(replies)

        def fake_llm(prompt):
            self.prompts.append(prompt.to_messages())
            return AIMessage(next(replies))

        with patch.object(agent, "LLM", RunnableLambda(fake_llm)), patch.object(hs, "_get", TARIFF.get):
            return hs.find_code("cotton T-shirt", answers, country)

    def test_picks_an_official_line(self):
        got = self.find(["6109", "CODE: 1 | It is a cotton T-shirt.\nASSUMED: knitted fabric"])
        self.assertEqual((got["status"], got["code"], got["assumed"], got["duty"]), ("match", "6109100010", "knitted fabric", "12.00 %"))
        self.assertEqual(got["path"], ["T-shirts, knitted", "Of cotton", "T-shirts"])
        self.assertTrue(got["url"].endswith("/commodities/6109100010"))

    def test_wording_restarts_for_the_next_branch(self):
        with patch.object(hs, "_get", TARIFF.get):
            self.assertEqual(hs.read_uk("6109")[-1]["path"], ["T-shirts, knitted", "Of other materials", "Of wool"])
            self.assertEqual(hs.read_uk("9705"), [{"code": "9705000000", "path": ["Whole heading"]}])
            self.assertEqual(hs.read_uk("0000"), [])

    def test_a_code_outside_the_list_is_never_shown(self):
        for reply in ("CODE: 99 | made up", "CODE: 6109100011 | made up", "The code is 6109100010"):
            self.assertEqual(self.find(["6109", reply, "NONE"])["status"], "none")

    def test_asks_a_question_and_uses_the_answer(self):
        got = self.find(["6109", "QUESTION: What is it made of? | Cotton | Wool"])
        self.assertEqual((got["status"], got["options"]), ("question", ["Cotton", "Wool"]))
        self.find(["6109", "CODE: 1 | Fits."], [{"question": "What is it made of?", "answer": "Cotton"}])
        self.assertIn("What is it made of? Cotton", self.prompts[1][1].content)

    def test_stops_asking_after_the_limit(self):
        done = [{"question": "Q?", "answer": "A"}] * hs.MAX_QUESTIONS
        self.assertEqual([c["code"] for c in self.find(["6109", "CLOSEST: 1, 3"], done)["codes"]], ["6109100010", "6109902000"])

    def test_stops_asking_after_two_not_sure(self):
        unsure = [{"question": "Q?", "answer": "Not sure"}] * 2
        self.assertEqual(self.find(["6109", "CLOSEST: 1, 2"], unsure)["status"], "closest")
        self.assertNotIn("QUESTION:", self.prompts[1][0].content)

    def test_tries_other_headings_once(self):
        got = self.find(["9705", "NONE", "6109", "CODE: 1 | Fits."])
        self.assertEqual(got["code"], "6109100010")

    def test_not_a_product(self):
        self.assertEqual(self.find(["NONE"])["status"], "none")

    def test_india_uses_the_saved_official_list(self):
        got = self.find(["6109", "CODE: 1 | Fits."], country="India")
        self.assertEqual((got["code"], got["path"][-1], got["country"]), ("61091000", "Of cotton", "India"))
        self.assertNotIn("duty", got)

    def test_india_list_is_complete_and_current(self):
        codes = hs.INDIA["codes"]
        self.assertGreater(sum(len(c) == 8 for c in codes), 12000)
        self.assertNotIn("10063020", codes)  # withdrawn basmati code
        self.assertIn("10063092", codes)

    def test_india_shows_every_code_with_the_same_wording(self):
        lines = [c["code"] for c in hs.read_india("3908")]
        got = self.find(["3908", f"CODE: {lines.index('39081011') + 1} | Fits."], country="India")
        self.assertEqual(got["status"], "same_wording")
        self.assertIn("39081021", [c["code"] for c in got["codes"]])

    def test_tariff_down_is_an_error_not_a_guess(self):
        hs._cache.clear()
        with patch.object(hs.httpx, "get", side_effect=httpx.ConnectError("down")), self.assertRaises(hs.TariffError):
            hs.read_uk("6109")


if __name__ == "__main__":
    unittest.main()
