"""The desktop app uses its own FFmpeg, a checkout the system's."""
import os
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from tape_deck.bundled_tools import use_bundled_tools


class BundledToolsTests(unittest.TestCase):
    def test_the_folder_comes_first_on_path_when_it_is_there(self) -> None:
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, {"PATH": "system"}):
            use_bundled_tools(Path(tmp) / "missing")
            self.assertEqual(os.environ["PATH"], "system")
            use_bundled_tools(Path(tmp))
            self.assertEqual(os.environ["PATH"].split(os.pathsep), [tmp, "system"])


if __name__ == "__main__":
    unittest.main()
