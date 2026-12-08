"""Generate and read the workshop's executable skill guidance."""

import json
import os
import re
from pathlib import Path
from tempfile import NamedTemporaryFile

_CONFIG_BLOCK = re.compile(r"^```json[ \t]*\n(.*?)^```[ \t]*$", re.MULTILINE | re.DOTALL)
_SKILL_NAME = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")


def _read_configuration(path: Path) -> tuple[dict, str]:
    markdown = path.read_text(encoding="utf-8")
    blocks = list(_CONFIG_BLOCK.finditer(markdown))
    if len(blocks) != 1:
        raise ValueError(f"{path} must contain exactly one fenced JSON configuration")

    block = blocks[0]
    try:
        configuration = json.loads(block.group(1))
    except json.JSONDecodeError as error:
        raise ValueError(f"{path} contains invalid configuration JSON: {error}") from error
    if not isinstance(configuration, dict):
        raise ValueError(f"{path} configuration must be a JSON object")

    prose = markdown[:block.start()] + markdown[block.end():]
    return configuration, prose.strip()


def _read_strategy(configuration: dict, path: Path) -> str:
    if configuration.get("strategy") != "projection":
        raise ValueError(f'{path} must use the "projection" strategy')
    return configuration["strategy"]


def read_skill_strategy(skill_path: Path) -> str:
    """Return the supported strategy in a generated skill."""
    configuration, _ = _read_configuration(skill_path)
    return _read_strategy(configuration, skill_path)


def build_skill(spec_path: Path, skill_path: Path) -> Path:
    """Generate SKILL.md while preserving the operating rules in the spec."""
    if spec_path.resolve() == skill_path.resolve():
        raise ValueError("The spec and skill must use different paths")

    configuration, prose = _read_configuration(spec_path)
    strategy = _read_strategy(configuration, spec_path)
    name = configuration.get("name")
    if not isinstance(name, str) or len(name) > 64 or not _SKILL_NAME.fullmatch(name):
        raise ValueError(f"{spec_path} must define a valid lowercase skill name")
    description = configuration.get("description")
    if not isinstance(description, str) or not description.strip() or len(description) > 1024:
        raise ValueError(f"{spec_path} must define a description of at most 1024 characters")

    markdown = (
        "---\n"
        f"name: {name}\n"
        f"description: {json.dumps(description, ensure_ascii=False)}\n"
        "---\n\n"
        f"{prose}\n\n"
        "## Configuration\n\n"
        "```json\n"
        f"{json.dumps({'strategy': strategy}, indent=2)}\n"
        "```\n"
    )
    skill_path.parent.mkdir(parents=True, exist_ok=True)
    temporary = NamedTemporaryFile(mode="w", encoding="utf-8", dir=skill_path.parent, delete=False)
    temporary_path = Path(temporary.name)
    try:
        with temporary:
            temporary.write(markdown)
        os.replace(temporary_path, skill_path)
    finally:
        temporary_path.unlink(missing_ok=True)
    return skill_path
