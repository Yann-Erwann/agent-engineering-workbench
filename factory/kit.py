"""Install the Workbench's project-scoped Codex skills."""

import shutil
from pathlib import Path
from tempfile import TemporaryDirectory


_PROJECT_ROOT = Path(__file__).resolve().parents[1]
_SKILL_NAMES = ("skill-workshop", "silent-code-review")


def _check_directory(path: Path) -> None:
    if path.is_symlink() or (path.exists() and not path.is_dir()):
        raise ValueError(f"{path} doit être un dossier et ne peut pas être un lien symbolique")


def _read_files(root: Path) -> dict[Path, bytes]:
    _check_directory(root)
    files = {}
    for path in root.rglob("*"):
        relative = path.relative_to(root)
        if path.is_symlink() or not (path.is_dir() or path.is_file()):
            raise ValueError(f"{path} doit être un dossier ou un fichier ordinaire")
        if path.is_file() and not ("__pycache__" in relative.parts and path.suffix == ".pyc"):
            files[relative] = path.read_bytes()
    return files


def _already_installed(destination: Path, expected: dict[Path, bytes]) -> bool:
    _check_directory(destination)
    if not destination.exists():
        return False
    if _read_files(destination) != expected:
        raise ValueError(f"{destination} contient un skill différent. Installation interrompue.")
    return True


def install_kit(target: Path) -> list[Path]:
    """Install both skills together, leaving identical installations in place."""
    project = target.resolve()
    if not project.is_dir():
        raise ValueError(f"{target} doit être un dossier de projet existant")

    source = _PROJECT_ROOT / ".agents" / "skills"
    bundles = {name: _read_files(source / name) for name in _SKILL_NAMES}
    for name, files in bundles.items():
        if Path("SKILL.md") not in files:
            raise ValueError(f"{source / name / 'SKILL.md'} est requis pour installer le kit")
    scorer = _PROJECT_ROOT / "factory" / "shadow_review.py"
    bundles["skill-workshop"][Path("scripts/score.py")] = scorer.read_bytes()

    skills = project / ".agents" / "skills"
    _check_directory(skills.parent)
    _check_directory(skills)
    destinations = [skills / name for name in _SKILL_NAMES]
    pending = {
        path: bundles[path.name]
        for path in destinations
        if not _already_installed(path, bundles[path.name])
    }
    if not pending:
        return destinations

    skills.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".workbench-kit-", dir=skills) as staging:
        staging_root = Path(staging)
        for destination, files in pending.items():
            for relative_path, content in files.items():
                staged_file = staging_root / destination.name / relative_path
                staged_file.parent.mkdir(parents=True, exist_ok=True)
                staged_file.write_bytes(content)

        published = []
        try:
            for destination, files in pending.items():
                if _already_installed(destination, files):
                    continue
                try:
                    (staging_root / destination.name).rename(destination)
                except OSError:
                    if not _already_installed(destination, files):
                        raise
                else:
                    published.append(destination)
        except (OSError, ValueError, KeyboardInterrupt):
            for destination in published:
                # Another process may have changed a newly installed skill during publication.
                try:
                    if _already_installed(destination, pending[destination]):
                        shutil.rmtree(destination)
                except (OSError, ValueError):
                    pass
            raise

    return destinations
