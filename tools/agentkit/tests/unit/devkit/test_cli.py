from pathlib import Path

import pytest
from click.testing import CliRunner

from agentkit.cli import cli as agentkit_cli
from agentkit.devkit.cli import cli


@pytest.mark.parametrize(
    "args", [["--help"], ["copy-diff", "--help"], ["prompt", "--help"], ["prompt", "review", "--help"]]
)
def test_help_exits_successfully(args):
    result = CliRunner().invoke(cli, args)
    assert result.exit_code == 0, result.output
    assert "Error:" not in result.output


def test_agentkit_devkit_help():
    result = CliRunner().invoke(agentkit_cli, ["devkit", "--help"])
    assert result.exit_code == 0, result.output
    assert "copy-diff" in result.output
    assert "prompt" in result.output


def test_pyproject_exposes_only_agentkit_script():
    pyproject = Path(__file__).resolve().parents[3] / "pyproject.toml"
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
    assert scripts == {"agentkit": "agentkit.cli:main"}
