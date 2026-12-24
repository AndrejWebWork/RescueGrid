"""Lucide drawings stored with the interface. Python reads the SVG files on disk."""

from pathlib import Path

PACK = Path(__file__).resolve().parents[2] / "frontend" / "node_modules" / "lucide-static" / "icons"


def icon_path(name: str) -> Path:
    path = (PACK / f"{name}.svg").resolve()
    if path.parent != PACK.resolve() or not path.is_file():
        raise FileNotFoundError(name)
    return path


def icon_names() -> list[str]:
    return sorted(path.stem for path in PACK.glob("*.svg"))
