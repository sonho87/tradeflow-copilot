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


if __name__ == "__main__":
    unittest.main()
