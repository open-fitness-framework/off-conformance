"""The release script of off-conformance (PROJ-13, docs/operations.md section 10).

Usage::

    uv run python scripts/release.py set-version <version>
    uv run python scripts/release.py guard --version <version> [--tag <tag>]
    uv run python scripts/release.py immutability [--version <version>]
    uv run python scripts/release.py archive [--version <version>] [--out dist] [--twice]
    uv run python scripts/release.py notes [--version <version>] [--out <file>]

``archive`` rebuilds a release byte for byte from a checkout of its tag: compare the
``SHA256SUMS`` it writes with the one of the GitHub Release. The logic is in
``off_conformance.release``; this script only calls it.
"""

import sys

from off_conformance.release.cli import main

if __name__ == "__main__":
    sys.exit(main())
