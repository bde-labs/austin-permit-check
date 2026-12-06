"""Run the checker: python3 -B -m austin_permit_check [--json] [--as-of YYYY-MM-DD] [--no-parents] FILE."""
import sys

from .cli import main

sys.exit(main(sys.argv[1:], sys.stdout, sys.stderr))
