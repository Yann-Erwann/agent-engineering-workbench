"""Keep dashboard data outside Git's versionable paths."""

import os
from pathlib import Path
import subprocess


def require_private_paths(path: Path, *companions: str) -> None:
    """Allow an output outside Git or ignored along with all its companion files."""
    directory = path.parent.resolve()
    root = next(
        (parent for parent in (directory, *directory.parents)
         if (parent / ".git").is_file() or (parent / ".git" / "HEAD").is_file()),
        None,
    )
    if root is None:
        return

    relative = {
        os.fsencode(f"./{(directory / name).relative_to(root).as_posix()}")
        for name in (path.name, *companions)
    }
    try:
        result = subprocess.run(
            ["git", "-C", str(root), "check-ignore", "-z", "--stdin"],
            input=b"\0".join(sorted(relative)) + b"\0",
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=5,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        raise ValueError("Impossible de vérifier que Git ignore les données du dashboard.") from error
    if result.returncode not in (0, 1):
        raise ValueError("Impossible de vérifier que Git ignore les données du dashboard.")
    if set(result.stdout.split(b"\0")) - {b""} != relative:
        raise ValueError("Choisissez un emplacement hors du dépôt ou ignoré par Git, comme .workbench/.")
