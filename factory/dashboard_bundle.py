"""Render the dashboard for the live server and for standalone snapshots."""

import json
from base64 import b64encode
from pathlib import Path
from tempfile import NamedTemporaryFile
from uuid import uuid4

from .dashboard_privacy import require_private_paths

_ASSETS = Path(__file__).with_name("dashboard_ui")
_STYLE_TAG = '<link rel="stylesheet" href="/styles.css">'
_APP_TAG = '<script type="module" src="/app.js"></script>'
_APP_IMPORT = 'import { renderCampaign, renderProcess } from "./details.js";'
_DETAIL_EXPORTS = ("export function renderCampaign(", "export function renderProcess(")


def _literal(value: object) -> str:
    # HTML parses script contents before JavaScript parses strings or JSON.
    return (
        json.dumps(value, ensure_ascii=False, separators=(",", ":"))
        .replace("<", "\\u003c")
        .replace("\u2028", "\\u2028")
        .replace("\u2029", "\\u2029")
    )


def _asset_path(name: str) -> Path:
    asset = _ASSETS / name
    if asset.is_symlink() or not asset.is_file():
        raise ValueError(f"Ressource du dashboard indisponible : {name}")
    return asset


def _asset(name: str) -> str:
    return _asset_path(name).read_text(encoding="utf-8")


def render_dashboard(snapshot: dict | None = None) -> str:
    """Render the same assets inline with either a live API or a local snapshot."""
    page = _asset("page.html")
    for name, mime in (("aew.webp", "image/webp"), ("favicon.png", "image/png")):
        encoded = b64encode(_asset_path(name).read_bytes()).decode("ascii")
        page = page.replace(f'"/{name}"', f'"data:{mime};base64,{encoded}"')
    stylesheet = _asset("styles.css")
    local_script = _asset("local.js") if snapshot is not None else ""
    app = _asset("app.js")
    details = _asset("details.js")
    if (
        page.count(_STYLE_TAG) != 1 or page.count(_APP_TAG) != 1 or page.count("</body>") != 1
        or app.count(_APP_IMPORT) != 1 or any(details.count(marker) != 1 for marker in _DETAIL_EXPORTS)
    ):
        raise ValueError("Le document du dashboard ne déclare pas les ressources attendues.")
    if "</style" in stylesheet.lower() or any(
        "</script" in source.lower() for source in (local_script, app, details)
    ):
        raise ValueError("Une ressource du dashboard ne peut pas être intégrée.")
    for marker in _DETAIL_EXPORTS:
        details = details.replace(marker, marker.removeprefix("export "), 1)

    scripts = ""
    if snapshot is not None:
        scripts = f'''<script id="workbench-snapshot" type="application/json">{_literal(snapshot)}</script>
  <script>{local_script}</script>
  '''
    scripts += f'''<script>
    (() => {{
      "use strict";
      const {{ renderCampaign, renderProcess }} = (() => {{
        {details}
        return {{ renderCampaign, renderProcess }};
      }})();
      {app.replace(_APP_IMPORT, "", 1)}
    }})();
  </script>'''
    return (
        page.replace(_STYLE_TAG, f"<style>\n{stylesheet}\n</style>", 1)
        .replace(_APP_TAG, "", 1)
        .replace("</body>", f"{scripts}\n</body>", 1)
    )


def export_dashboard(workspace: Path, output: Path) -> Path:
    """Write a self-contained snapshot without copying campaign data into source files."""
    from .dashboard import get_campaign, get_workspace

    output = output.absolute()
    if output.is_symlink():
        raise ValueError("La copie du dashboard doit être exportée dans un fichier ordinaire.")
    require_private_paths(output)
    campaigns = [get_campaign(workspace, row["id"]) for row in get_workspace(workspace)["campaigns"]]
    page = render_dashboard({"id": uuid4().hex, "campaigns": campaigns})
    output.parent.mkdir(parents=True, exist_ok=True)
    handle = NamedTemporaryFile(mode="w", encoding="utf-8", dir=output.parent, delete=False)
    staged = Path(handle.name)
    try:
        with handle:
            require_private_paths(staged)
            handle.write(page)
        staged.replace(output)
    finally:
        staged.unlink(missing_ok=True)
    return output
