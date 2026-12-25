"""The vector store must be opened once, even when requests arrive together."""
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

from backend import ingest


class SharedStore(unittest.TestCase):
    def test_simultaneous_requests_open_the_store_once(self):
        opened = []

        def slow_open(**kwargs):
            opened.append(1)
            time.sleep(0.05)
            return object()

        with patch.object(ingest, "_store", None), \
                patch.object(ingest, "get_embeddings", lambda: None), \
                patch.object(ingest, "Chroma", slow_open), \
                ThreadPoolExecutor(8) as pool:
            stores = list(pool.map(lambda _: ingest.get_vectorstore(), range(8)))

        self.assertEqual(len(opened), 1)
        self.assertEqual(len(set(map(id, stores))), 1)


if __name__ == "__main__":
    unittest.main()
