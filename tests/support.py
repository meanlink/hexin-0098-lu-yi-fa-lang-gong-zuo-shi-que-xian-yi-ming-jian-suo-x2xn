"""Open a disposable atlas with the real specimen records and source citations."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from domain import seed
from runtime.storage import connect


class AtlasTest(unittest.TestCase):
    def setUp(self):
        data = TemporaryDirectory()
        self.addCleanup(data.cleanup)
        self.database = Path(data.name)/"atlas.sqlite"
        self.conn = connect(self.database)
        self.addCleanup(self.conn.close)
        seed.seed(self.conn)
        self.conn.commit()
