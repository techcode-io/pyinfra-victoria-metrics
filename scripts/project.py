"""Project maintenance script, invoked via poe (`uv run poe project:upgrade`)."""

import os
import re
import sys
import uuid
from pathlib import Path
from typing import Final, NamedTuple

import urllib3


class VersionBump(NamedTuple):
    before: str
    after: str

    @property
    def changed(self) -> bool:
        return self.before != self.after


REPO_ROOT: Final[Path] = Path(__file__).resolve().parent.parent
TASKS_PATH: Final[Path] = REPO_ROOT / "src" / "pyinfra_victoria_metrics" / "tasks.py"
README_PATH: Final[Path] = REPO_ROOT / "README.md"
CHANGELOG_PATH: Final[Path] = REPO_ROOT / "CHANGELOG.md"
LATEST_RELEASE_URL: Final[str] = (
    "https://api.github.com/repos/VictoriaMetrics/VictoriaMetrics/releases/latest"
)
CURRENT_VERSION_PATTERN: Final[re.Pattern] = re.compile(
    r'^DEFAULT_VERSION(?::\s*Final\[str\])?\s*=\s*"(?P<version>[^"]+)"$', re.MULTILINE
)
VERSION_PATTERN: Final[re.Pattern] = re.compile(
    r'^(?P<prefix>DEFAULT_VERSION(?::\s*Final\[str\])?\s*=\s*)"[^"]+"$', re.MULTILINE
)
README_SAMPLE_PATTERN: Final[re.Pattern] = re.compile(
    r'(?<=\n    version=")[^"]+(?=",\n)'
)
README_TABLE_PATTERN: Final[re.Pattern] = re.compile(
    r"(\| `install`\s*\| `version`\s*\| `)[^`]+(`\s*\|)"
)
UNRELEASED_PATTERN: Final[re.Pattern] = re.compile(
    r"^## \[Unreleased\]\n(?P<body>.*?)(?=^## \[|^\[)", re.MULTILINE | re.DOTALL
)
CHANGELOG_ENTRY_PREFIX: Final[str] = (
    "- Bump the default VictoriaMetrics and vmalert version to "
)


def fetch_latest_version() -> str:
    """Return the latest VictoriaMetrics release version (eg ``v1.133.0``), tag as-is.

    Authenticates with ``GITHUB_TOKEN`` when set: unauthenticated calls share a 60 requests/hour
    limit per IP, which GitHub-hosted runners regularly exhaust.
    """
    headers = {"Accept": "application/vnd.github+json"}
    if token := os.environ.get("GITHUB_TOKEN"):
        headers["Authorization"] = f"Bearer {token}"
    response = urllib3.request("GET", LATEST_RELEASE_URL, headers=headers)
    if response.status != 200:
        print(
            f"Failed to fetch {LATEST_RELEASE_URL}: HTTP {response.status}\n"
            f"{response.data.decode(errors='replace')}",
            file=sys.stderr,
        )
        sys.exit(1)
    return response.json()["tag_name"]


def upgrade_victoria_metrics() -> VersionBump:
    """Bump DEFAULT_VERSION in tasks.py and README.md to the latest upstream VictoriaMetrics release."""
    content = TASKS_PATH.read_text()
    current_match = CURRENT_VERSION_PATTERN.search(content)
    if current_match is None:
        print(f"Could not find DEFAULT_VERSION in {TASKS_PATH}", file=sys.stderr)
        sys.exit(1)
    current = current_match.group("version")

    latest = fetch_latest_version()

    updated, count = VERSION_PATTERN.subn(rf'\g<prefix>"{latest}"', content, count=1)
    if count == 0:
        print(f"Could not find DEFAULT_VERSION in {TASKS_PATH}", file=sys.stderr)
        sys.exit(1)

    TASKS_PATH.write_text(updated)
    print(f"DEFAULT_VERSION set to {latest} in {TASKS_PATH.relative_to(REPO_ROOT)}")

    readme = README_PATH.read_text()
    readme_updated, sample_count = README_SAMPLE_PATTERN.subn(latest, readme, count=1)
    readme_updated, table_count = README_TABLE_PATTERN.subn(
        rf"\g<1>{latest}\g<2>", readme_updated, count=1
    )
    if sample_count == 0 or table_count == 0:
        print(
            f"Could not find DEFAULT_VERSION reference(s) in {README_PATH}",
            file=sys.stderr,
        )
        sys.exit(1)

    README_PATH.write_text(readme_updated)
    print(f"DEFAULT_VERSION set to {latest} in {README_PATH.relative_to(REPO_ROOT)}")

    bump = VersionBump(current, latest)
    if bump.changed:
        update_changelog(bump)
    return bump


def update_changelog(bump: VersionBump) -> None:
    """Record the version bump under `### Changed` in the changelog's `## [Unreleased]` section.

    `release:pre` refuses an empty `## [Unreleased]` section, so without this entry a release made
    of Dependabot++ bumps only can't be cut. An entry left by an earlier, unreleased bump is
    replaced rather than piled up, so the changelog only names the version actually shipped.
    """
    data = CHANGELOG_PATH.read_text()
    unreleased = UNRELEASED_PATTERN.search(data)
    if unreleased is None:
        print(f"Could not find `## [Unreleased]` in {CHANGELOG_PATH}", file=sys.stderr)
        sys.exit(1)

    entry = f"{CHANGELOG_ENTRY_PREFIX}`{bump.after}`."
    lines = unreleased.group("body").strip("\n").splitlines()
    lines = [line for line in lines if not line.startswith(CHANGELOG_ENTRY_PREFIX)]
    if "### Changed" in lines:
        # Append at the end of the `### Changed` list, before the next subsection.
        heading = lines.index("### Changed")
        index = heading + 1
        while index < len(lines) and not lines[index].startswith("### "):
            index += 1
        while index > heading + 1 and lines[index - 1] == "":
            index -= 1
        lines[index:index] = ["", entry] if index == heading + 1 else [entry]
    else:
        if lines:
            lines.append("")
        lines += ["### Changed", "", entry]

    body = "\n" + "\n".join(lines).strip("\n") + "\n\n"
    start, end = unreleased.span("body")
    CHANGELOG_PATH.write_text(data[:start] + body + data[end:])
    print(
        f"Changelog entry for {bump.after} added to {CHANGELOG_PATH.relative_to(REPO_ROOT)}"
    )


def upgrade() -> None:
    """Bump DEFAULT_VERSION in tasks.py/README.md to the latest upstream VictoriaMetrics release."""
    upgrade_victoria_metrics()


def _write_github_output(values: dict[str, str]) -> None:
    """Append ``key=value`` pairs to the ``$GITHUB_OUTPUT`` file, using heredocs for multi-line values."""
    output_path = os.environ.get("GITHUB_OUTPUT")
    if not output_path:
        print("GITHUB_OUTPUT is not set; skipping output write", file=sys.stderr)
        sys.exit(1)

    with Path(output_path).open("a") as fh:
        for key, value in values.items():
            if "\n" in value:
                delimiter = f"EOF_{uuid.uuid4().hex}"
                fh.write(f"{key}<<{delimiter}\n{value}\n{delimiter}\n")
            else:
                fh.write(f"{key}={value}\n")


def upgrade_ci() -> None:
    """Bump the VictoriaMetrics version and write the diff as GitHub Actions step outputs.

    Used by the Dependabot++ workflow (`.github/workflows/dependabot-plus-plus.yml`) in place of
    hand-rolled bash diffing, so the "what changed" and "how to describe it" logic lives in one
    tested place alongside the upgrade logic itself.
    """
    vm = upgrade_victoria_metrics()

    if not vm.changed:
        _write_github_output({"updated": "false"})
        return

    title = f"build(deps): bump VictoriaMetrics to {vm.after}"
    workflow_url = (
        f"https://github.com/{os.environ.get('GITHUB_REPOSITORY', '')}"
        "/actions/workflows/dependabot-plus-plus.yml"
    )
    body = "\n".join(
        [
            "## Summary",
            f"Automated update of the default VictoriaMetrics version from `{vm.before}` to `{vm.after}`.",
            "",
            (
                "This PR updates `DEFAULT_VERSION` in "
                f"`{TASKS_PATH.relative_to(REPO_ROOT)}` to track the latest upstream VictoriaMetrics release."
            ),
            "",
            "## Changes",
            (
                f"- `{TASKS_PATH.relative_to(REPO_ROOT)}` / `README.md`: "
                f"`DEFAULT_VERSION` `{vm.before}` → `{vm.after}`"
            ),
            "- `CHANGELOG.md`: entry under `## [Unreleased]`",
            "",
            "## Release Notes",
            (
                f"See [VictoriaMetrics {vm.after} release notes]"
                f"(https://github.com/VictoriaMetrics/VictoriaMetrics/releases/tag/{vm.after})"
            ),
            "",
            "---",
            f"🤖 This PR was created automatically by the [Dependabot++ workflow]({workflow_url})",
        ]
    )
    commit_message = (
        f"{title}\n\nUpdates VictoriaMetrics from {vm.before} to {vm.after}"
    )

    _write_github_output(
        {
            "updated": "true",
            "title": title,
            "branch": f"automation-upgrade-{vm.after}",
            "commit_message": commit_message,
            "body": body,
        }
    )
