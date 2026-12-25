"""Tests for the self-correcting loop. Uses a fake LLM: no API keys, no network.

Run: python -m unittest discover tests
"""
import os
import unittest
from unittest.mock import patch

os.environ["DEEPSEEK_API_KEY"] = "test"
os.environ["GOOGLE_API_KEY"] = "test"

from langchain_core.documents import Document
from langchain_core.messages import AIMessage
from langchain_core.runnables import RunnableLambda

from backend import agent


class FakeStore:
    def __init__(self, docs):
        self.docs = docs

    def similarity_search(self, query, k):
        return self.docs


DOCS = [Document(page_content="FOB notes", metadata={"source": "incoterms.txt"})]
GUIDE = [
    Document(page_content="Unrelated passage.", metadata={"source": "hs-classification.txt"}),
    Document(page_content="Risk transfers once the goods\nare on board. [icc](https://example.com/a) The buyer pays freight.",
             metadata={"source": "incoterms-basics.txt"}),
]


class SelfCorrectingLoop(unittest.TestCase):
    def run_agent(self, verdicts, docs=DOCS):
        calls, verdicts = [], iter(verdicts)

        def fake_llm(prompt):
            system = prompt.to_messages()[0].content
            if "You are a grader" in system:
                calls.append("grade")
                return AIMessage(next(verdicts))
            if "Rewrite the user's question" in system:
                calls.append("rewrite")
                return AIMessage("better query")
            calls.append("generate")
            return AIMessage("answer")

        with patch.object(agent, "LLM", RunnableLambda(fake_llm)), \
                patch.object(agent, "get_vectorstore", lambda: FakeStore(docs)):
            return agent.ask("What is FOB?"), calls

    def test_good_evidence_answers_without_rewriting(self):
        answer, calls = self.run_agent(["yes"])
        self.assertEqual(calls, ["grade", "generate"])
        self.assertIn("Sources: incoterms.txt", answer)

    def test_weak_evidence_rewrites_then_answers(self):
        _, calls = self.run_agent(["no", "yes"])
        self.assertEqual(calls, ["grade", "rewrite", "grade", "generate"])

    def test_stops_after_max_rewrites(self):
        _, calls = self.run_agent(["no"] * 3)
        self.assertEqual(calls.count("rewrite"), agent.MAX_REWRITES)
        self.assertEqual(calls[-1], "generate")

    def test_no_documents_says_so(self):
        answer, calls = self.run_agent([], docs=[])
        self.assertEqual(calls, ["rewrite"] * agent.MAX_REWRITES)
        self.assertIn("couldn't find", answer)


class Reply(unittest.TestCase):
    def test_points_link_to_the_real_passage(self):
        got = agent.parse_reply(
            "SUMMARY: Risk passes on board.\nPOINT: Risk | It passes at origin. | 2 | risk transfers once the goods are on board", GUIDE)
        self.assertEqual(got["summary"], "Risk passes on board.")
        self.assertEqual(got["points"], [{"head": "Risk", "text": "It passes at origin.", "source": 1,
                                          "quote": "Risk transfers once the goods\nare on board"}])
        self.assertEqual([(s["n"], s["name"]) for s in got["sources"]], [(1, "Incoterms basics")])
        self.assertNotIn("example.com", got["sources"][0]["text"])

    def test_made_up_quotes_and_passages_are_dropped(self):
        got = agent.parse_reply(
            "SUMMARY: S\nPOINT: A | a | 2 | the seller always pays for everything\nPOINT: B | b | 9 | whatever it says here", GUIDE)
        self.assertEqual([(p["source"], p["quote"]) for p in got["points"]], [(1, ""), (None, "")])

    def test_unexpected_format_is_still_shown(self):
        got = agent.parse_reply("Just some text.", GUIDE)
        self.assertEqual((got["summary"], got["points"], len(got["sources"])), ("Just some text.", [], 2))

    def test_no_answer_shows_no_sources(self):
        self.assertEqual(agent.parse_reply("SUMMARY: The guides do not cover this.", GUIDE)["sources"], [])


if __name__ == "__main__":
    unittest.main()
