"""Standard-library-only Celsius <-> Fahrenheit temperature converter."""

from __future__ import annotations

import argparse
import math
import numbers
import sys
from typing import Sequence


def _validate_temperature(value: object, name: str) -> float:
    """Validate that *value* is a finite real number (excluding bool)."""
    if isinstance(value, bool) or not isinstance(value, numbers.Real):
        raise ValueError(
            f"{name} must be a finite real number, got {type(value).__name__}"
        )
    numeric = float(value)
    if not math.isfinite(numeric):
        raise ValueError(f"{name} must be a finite number, got {value!r}")
    return numeric


def c_to_f(celsius: float | int) -> float:
    """Convert a temperature from Celsius to Fahrenheit."""
    c = _validate_temperature(celsius, "celsius")
    return c * 9.0 / 5.0 + 32.0


def f_to_c(fahrenheit: float | int) -> float:
    """Convert a temperature from Fahrenheit to Celsius."""
    f = _validate_temperature(fahrenheit, "fahrenheit")
    return (f - 32.0) * 5.0 / 9.0


def _parse_cli_number(raw: str) -> float:
    """Parse a CLI numeric string and validate finiteness."""
    try:
        value = float(raw)
    except ValueError as exc:
        raise ValueError(f"invalid numeric temperature: {raw!r}") from exc
    if not math.isfinite(value):
        raise ValueError(f"temperature must be finite, got {raw!r}")
    return value


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entrypoint for Celsius <-> Fahrenheit conversion."""
    parser = argparse.ArgumentParser(
        description="Convert temperatures between Celsius and Fahrenheit."
    )
    parser.add_argument(
        "direction",
        choices=("c2f", "f2c"),
        help="Conversion direction: 'c2f' (C -> F) or 'f2c' (F -> C).",
    )
    parser.add_argument(
        "value",
        help="Finite numeric temperature value to convert.",
    )

    try:
        args = parser.parse_args(argv)
        number = _parse_cli_number(args.value)
        result = c_to_f(number) if args.direction == "c2f" else f_to_c(number)
    except SystemExit as exc:
        return int(exc.code) if isinstance(exc.code, int) else 1
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    print(result)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
