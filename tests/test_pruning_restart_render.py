"""Run the shipped page code against resets, missing days and a real reference."""
from pathlib import Path
import subprocess
import unittest


class PruningRestartTests(unittest.TestCase):
    def test_plotted_levels_and_daily_details(self):
        subprocess.run(["node", "tests/pruning_restart_render.cjs"],
                       cwd=Path(__file__).resolve().parents[1], check=True, timeout=30)
