"""`python -m beam_calculator …`: linia de comandă (vezi beam_calculator.cli)."""

import sys

from .cli import main

if __name__ == "__main__":
    sys.exit(main())
