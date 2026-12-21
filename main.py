"""NovaTube entry point.

    python main.py            normal start
    python main.py --demo     offline demo content (no API key needed)
    python main.py --debug    verbose logging
"""
import sys

from novatube.app.application import run

if __name__ == "__main__":
    sys.exit(run(sys.argv))
