"""Unit tests for temp_converter."""

from __future__ import annotations

import io
import math
import subprocess
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from temp_converter import c_to_f, f_to_c, main


class TestTemperatureConversions(unittest.TestCase):
    def test_freezing_point(self) -> None:
        self.assertEqual(c_to_f(0), 32.0)
        self.assertIsInstance(c_to_f(0), float)
        self.assertEqual(f_to_c(32), 0.0)
        self.assertIsInstance(f_to_c(32), float)

    def test_boiling_point(self) -> None:
        self.assertEqual(c_to_f(100), 212.0)
        self.assertIsInstance(c_to_f(100), float)
        self.assertEqual(f_to_c(212), 100.0)
        self.assertIsInstance(f_to_c(212), float)

    def test_crossover_point(self) -> None:
        self.assertEqual(c_to_f(-40), -40.0)
        self.assertEqual(f_to_c(-40), -40.0)

    def test_fractional_round_trip(self) -> None:
        for celsius in (-273.15, -17.5, 20.25, 37.0, 98.6):
            fahrenheit = c_to_f(celsius)
            self.assertAlmostEqual(f_to_c(fahrenheit), celsius, places=9)


class TestInvalidInputs(unittest.TestCase):
    INVALID_VALUES = (
        "abc",
        "",
        "32",
        None,
        True,
        False,
        float("nan"),
        float("inf"),
        float("-inf"),
        complex(1, 2),
        [0],
    )

    def test_c_to_f_rejects_invalid_inputs(self) -> None:
        for bad in self.INVALID_VALUES:
            with self.subTest(value=bad):
                with self.assertRaises(ValueError):
                    c_to_f(bad)  # type: ignore[arg-type]

    def test_f_to_c_rejects_invalid_inputs(self) -> None:
        for bad in self.INVALID_VALUES:
            with self.subTest(value=bad):
                with self.assertRaises(ValueError):
                    f_to_c(bad)  # type: ignore[arg-type]

    def test_non_finite_result_impossible_for_finite_inputs(self) -> None:
        self.assertTrue(math.isfinite(c_to_f(1e100)))
        self.assertTrue(math.isfinite(f_to_c(-1e100)))


class TestCLI(unittest.TestCase):
    def test_cli_valid_conversions(self) -> None:
        for argv, expected in (
            (["c2f", "0"], "32.0"),
            (["f2c", "32"], "0.0"),
            (["c2f", "100"], "212.0"),
            (["f2c", "212"], "100.0"),
            (["c2f", "-40"], "-40.0"),
            (["f2c", "-40"], "-40.0"),
        ):
            with self.subTest(argv=argv):
                stdout = io.StringIO()
                stderr = io.StringIO()
                with redirect_stdout(stdout), redirect_stderr(stderr):
                    code = main(argv)
                self.assertEqual(code, 0)
                self.assertEqual(stderr.getvalue(), "")
                self.assertEqual(stdout.getvalue().strip(), expected)

    def test_cli_invalid_inputs_exit_nonzero_without_traceback(self) -> None:
        script = str(Path(__file__).resolve().parent / "temp_converter.py")
        for args in (["c2f", "abc"], ["f2c", "nan"], ["c2f", "inf"], ["bad", "0"]):
            with self.subTest(args=args):
                proc = subprocess.run(
                    [sys.executable, script, *args],
                    capture_output=True,
                    text=True,
                    check=False,
                )
                self.assertNotEqual(proc.returncode, 0)
                self.assertNotIn("Traceback", proc.stderr)
                self.assertTrue(proc.stderr.strip())


if __name__ == "__main__":
    unittest.main()
