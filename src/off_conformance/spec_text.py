"""The vendored OFF specification text: numbered sections, keywords and the §15.1 rows (PROJ-12).

``vendor/off-specification/open-fitness-framework-spec.md`` is split at its Markdown headings
outside fenced code blocks. A numbered heading (``## 8``, ``### 8.1``, ``#### 4.5.1``) opens a
section; any other heading (Abstract, Contents, Appendix A, TODOs, References) closes it. A
section's *own text* runs from its heading line to the next heading of any level, so a section
never contains the text of its subsections. Only sections 1 to 15 are kept: Appendix A, TODOs and
References are not normative (OFF §2).

A keyword occurrence is an uppercase BCP 14 keyword of OFF §2 (``MUST``, ``MUST NOT``,
``REQUIRED``, ``SHOULD``, ``SHOULD NOT``, ``MAY``) as a whole word; ``MUST NOT`` and
``SHOULD NOT`` count once.
"""

import itertools
import re
from dataclasses import dataclass
from pathlib import Path

SPEC_TEXT_DIR = ("vendor", "off-specification")
SPEC_TEXT_FILE = "open-fitness-framework-spec.md"
SPEC_TEXT = (*SPEC_TEXT_DIR, SPEC_TEXT_FILE)
"""Path of the vendored spec text relative to the suite directory."""

SOURCE_NOTE = (*SPEC_TEXT_DIR, "SOURCE.md")
"""The source note of the vendored folder, which names the pinned commit (PROJ-11)."""

FIRST_SECTION = 1
LAST_SECTION = 15
ROWS_SECTION = "15.1"
"""The section whose table rows ("Case and scope", "Expected outcome") are statements."""

LEVELS = ("MUST", "SHOULD", "MAY")
"""Statement levels from the strongest to the weakest."""

KEYWORD_LEVEL = {
    "MUST": "MUST",
    "MUST NOT": "MUST",
    "REQUIRED": "MUST",
    "SHOULD": "SHOULD",
    "SHOULD NOT": "SHOULD",
    "MAY": "MAY",
}
"""The level of each BCP 14 keyword (OFF §2)."""

_KEYWORD = re.compile(
    r"(?<![A-Za-z0-9_])(MUST NOT|SHOULD NOT|MUST|REQUIRED|SHOULD|MAY)(?![A-Za-z0-9_])"
)
_HEADING = re.compile(r"^(#{1,6})[ \t]+(.*?)[ \t]*$")
_NUMBERED = re.compile(r"^((?:0|[1-9][0-9]*)(?:\.(?:0|[1-9][0-9]*))*)[ \t]")
_FENCE = re.compile(r"^[ \t]{0,3}(```|~~~)")
_COMMIT = re.compile(r"^\| Commit \| `([0-9a-f]{40})` \|$", re.M)


@dataclass(frozen=True)
class Section:
    """A numbered section: its number and the offsets of its own text in the document."""

    number: str
    start: int
    end: int


@dataclass(frozen=True)
class Keyword:
    """A keyword occurrence: the keyword and its offsets in the document."""

    keyword: str
    start: int
    end: int

    @property
    def level(self) -> str:
        """The level of the keyword: ``MUST``, ``SHOULD`` or ``MAY``."""
        return KEYWORD_LEVEL[self.keyword]


@dataclass(frozen=True)
class Row:
    """A §15.1 table row: its two cells and its statement text (first to second cell)."""

    case_and_scope: str
    expected: str
    text: str
    start: int

    @property
    def extension_class(self) -> str:
        """``core`` for a "Core:" row, otherwise the extension prefix (``E3``, ``E4``)."""
        prefix = self.case_and_scope.split(":", 1)[0]
        return "core" if prefix == "Core" else prefix


@dataclass(frozen=True)
class SpecText:
    """The vendored spec text with its numbered sections 1 to 15."""

    text: str
    sections: tuple[Section, ...]

    def section(self, number: str) -> Section | None:
        """The section ``number``, or ``None``."""
        for section in self.sections:
            if section.number == number:
                return section
        return None

    def own_text(self, section: Section) -> str:
        """The own text of ``section`` (heading line up to the next heading)."""
        return self.text[section.start : section.end]

    def keywords(self) -> tuple[Keyword, ...]:
        """Every keyword occurrence in sections 1 to 15, in document order."""
        found: list[Keyword] = []
        for section in self.sections:
            for match in _KEYWORD.finditer(self.text, section.start, section.end):
                found.append(Keyword(match.group(1), match.start(), match.end()))
        return tuple(found)

    def section_of(self, offset: int) -> Section | None:
        """The section whose own text contains ``offset``."""
        for section in self.sections:
            if section.start <= offset < section.end:
                return section
        return None

    def rows(self) -> tuple[Row, ...]:
        """The rows of the §15.1 table, in document order (header and separator excluded)."""
        section = self.section(ROWS_SECTION)
        if section is None:
            return ()
        rows: list[Row] = []
        offset = section.start
        in_table = False
        for line in self.own_text(section).splitlines(keepends=True):
            start = offset
            offset += len(line)
            content = line.rstrip("\r\n")
            if not content.startswith("|"):
                in_table = False
                continue
            if not in_table:
                in_table = True
                continue
            cells = _cells(content)
            if len(cells) < 2 or all(set(text) <= set("-: ") for text, _ in cells):
                continue
            (first, first_at), (second, second_at) = cells[0], cells[1]
            text = content[first_at : second_at + len(second)]
            rows.append(Row(first, second, text, start + first_at))
        return tuple(rows)


def _cells(line: str) -> list[tuple[str, int]]:
    """The trimmed cells of a table line with the offset of each cell's content in the line."""
    cells: list[tuple[str, int]] = []
    bounds = [
        index for index, char in enumerate(line) if char == "|" and line[index - 1 : index] != "\\"
    ]
    for left, right in itertools.pairwise(bounds):
        raw = line[left + 1 : right]
        stripped = raw.strip()
        cells.append((stripped, left + 1 + (len(raw) - len(raw.lstrip()))))
    return cells


def _top_number(number: str) -> int:
    return int(number.split(".", 1)[0])


def parse_spec_text(text: str) -> SpecText:
    """Split ``text`` into its numbered sections 1 to 15 (own text only)."""
    sections: list[Section] = []
    current: tuple[str, int] | None = None
    in_fence = False
    offset = 0
    for line in text.splitlines(keepends=True):
        start = offset
        offset += len(line)
        if _FENCE.match(line):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        heading = _HEADING.match(line.rstrip("\r\n"))
        if heading is None:
            continue
        if current is not None:
            sections.append(Section(current[0], current[1], start))
            current = None
        numbered = _NUMBERED.match(heading.group(2) + " ")
        if numbered is not None:
            current = (numbered.group(1), start)
    if current is not None:
        sections.append(Section(current[0], current[1], offset))
    kept = tuple(
        section
        for section in sections
        if FIRST_SECTION <= _top_number(section.number) <= LAST_SECTION
    )
    return SpecText(text, kept)


def read_spec_text(suite: Path) -> SpecText:
    """Read and parse the vendored spec text of ``suite`` (raises ``OSError``, ``ValueError``)."""
    data = suite.joinpath(*SPEC_TEXT).read_bytes()
    return parse_spec_text(data.decode("utf-8"))


def pinned_commit(suite: Path) -> str | None:
    """The commit the source note of the vendored folder names, or ``None``."""
    try:
        note = suite.joinpath(*SOURCE_NOTE).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return None
    match = _COMMIT.search(note)
    return None if match is None else match.group(1)


def strongest_level(levels: list[str]) -> str | None:
    """The strongest of ``levels`` (``MUST`` > ``SHOULD`` > ``MAY``), or ``None`` if empty."""
    for level in LEVELS:
        if level in levels:
            return level
    return None
