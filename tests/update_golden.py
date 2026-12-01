"""Write ``tests/examples/golden.sha256``: the SHA-256 of every file that ``generate`` produces
for the example suites (PROJ-4 AC-3), one ``<digest>  <suite>/<path>`` line per file, in the
format of ``sha256sum``.

Run ``uv run python tests/update_golden.py`` only after a deliberate change of an example source
or of the generator, and review the diff: a changed digest means changed bytes.
"""

import hashlib
import tempfile
from pathlib import Path

from helpers import EXAMPLES, GENERATOR_EXAMPLES, copy_sources
from off_conformance.generator import generate_suite

GOLDEN = Path(__file__).parent / "examples" / "golden.sha256"


def digests(source: Path) -> dict[str, str]:
    """Generate the sources of ``source`` in a temporary directory; digest every output."""
    with tempfile.TemporaryDirectory() as temporary:
        root = Path(temporary)
        copy_sources(source, root)
        result = generate_suite(root)
        if result.errors:
            raise SystemExit("\n".join(error.line() for error in result.errors))
        cases = root / "cases"
        return {
            path.relative_to(cases).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in sorted(cases.rglob("*"))
            if path.is_file() and "src" not in path.relative_to(cases).parts[2:3]
        }


def main() -> None:
    """Write the golden digests."""
    lines = [
        f"{digest}  {name}/{path}\n"
        for name, source in (("valid", EXAMPLES), ("generator", GENERATOR_EXAMPLES))
        for path, digest in digests(source).items()
    ]
    GOLDEN.write_text("".join(lines), encoding="utf-8")


if __name__ == "__main__":
    main()
