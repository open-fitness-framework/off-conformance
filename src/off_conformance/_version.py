"""Version constants of the suite tooling."""

from importlib.metadata import version

SPEC_VERSION = "0.3-draft"
"""The OFF specification version the suite tracks."""

TOOL_VERSION = version("off-conformance")
"""Version of the installed tooling package: the suite version, equal to the release tag (PROJ-13)."""
