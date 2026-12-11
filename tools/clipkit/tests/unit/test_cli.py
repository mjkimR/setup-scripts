from pathlib import Path

import pytest
from click.testing import CliRunner

from clipkit.cli import cli


@pytest.mark.parametrize(
    "args", [["--help"], ["copy-diff", "--help"], ["prompt", "--help"], ["prompt", "review", "--help"]]
)
def test_help_exits_successfully(args):
    result = CliRunner().invoke(cli, args)
    assert result.exit_code == 0, result.output
    assert "Error:" not in result.output


def test_pyproject_exposes_only_clipkit_script():
    # The `devkit` executable name belongs to the devkit monorepo's global tool.
    pyproject = Path(__file__).resolve().parents[2] / "pyproject.toml"
    scripts: dict[str, str] = {}
    in_scripts = False
    for raw_line in pyproject.read_text(encoding="utf-8").splitlines():
        line = raw_line.split("#", 1)[0].strip()
        if not line:
            continue
        if line.startswith("["):
            in_scripts = line == "[project.scripts]"
            continue
        if in_scripts and "=" in line:
            name, target = (part.strip() for part in line.split("=", 1))
            scripts[name.strip("\"'")] = target.strip("\"'")
    assert scripts == {"clipkit": "clipkit.cli:main"}
