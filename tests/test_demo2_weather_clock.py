"""Exercise the delivered browser clock adapter without network or private inputs."""
from pathlib import Path
import subprocess
import unittest


ROOT = Path(__file__).resolve().parents[1]


class WeatherClockTests(unittest.TestCase):
    def test_browser_clock_contract(self):
        result = subprocess.run(
            ["node", "--test-reporter=tap", str(ROOT / "tests/test_demo2_weather_clock.cjs")],
            text=True, capture_output=True, timeout=60, check=False,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("# pass 8", result.stdout)
        self.assertIn("# fail 0", result.stdout)


if __name__ == "__main__":
    unittest.main()
