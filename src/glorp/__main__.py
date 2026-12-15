"""
Runs the glorp command, for python -m glorp.
"""

from glorp import cli


def main() -> None:
    """
    Run it.
    """
    cli.main()

# main guard
if (__name__ == "__main__"):
    main()
