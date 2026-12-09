"""Regression coverage for repository discovery from a relocated atlas."""
import os
from pathlib import Path
import tempfile
import unittest

from repository_paths import find_repository_root


class FindRepositoryRootTests(unittest.TestCase):
    def test_finds_root_from_tool_path_outside_current_working_directory(self):
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            repo = base / "project"
            tool = repo / "datasets/curated/tools/probe.py"
            tool.parent.mkdir(parents=True)
            tool.touch()
            (repo / "pyproject.toml").touch()
            (repo / "datasets/raw/2021-2024/Code4rena").mkdir(parents=True)
            (repo / "datasets/raw/2021-2024/DeFiHackLabsCVEs").mkdir()

            previous = Path.cwd()
            unrelated = base / "elsewhere"
            unrelated.mkdir()
            try:
                os.chdir(unrelated)
                self.assertEqual(find_repository_root(tool), repo.resolve())
            finally:
                os.chdir(previous)


if __name__ == "__main__":
    unittest.main()
