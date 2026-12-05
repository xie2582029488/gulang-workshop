"""Export a sparse block canvas to Sponge v2, Litematica, or both."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory

if __package__:
    from .builder_core import VoxelCanvas
    from .nbt_io import read_litematic_with_version, read_schem_with_version, write_litematic, write_schem
    from .version_compat import DATA_VERSIONS, downgrade_blockstate
else:
    from builder_core import VoxelCanvas
    from nbt_io import read_litematic_with_version, read_schem_with_version, write_litematic, write_schem
    from version_compat import DATA_VERSIONS, downgrade_blockstate


_WRITERS = {"schem": write_schem, "litematic": write_litematic}


def _publish(source: Path, target: Path) -> None:
    if os.name != "nt":
        source.replace(target)
        return
    # A same-volume Windows rename retains the private staging directory's ACL.
    # Stage the finished bytes beside the destination so desktop readers inherit access.
    with NamedTemporaryFile(dir=target.parent, prefix=".mc-publish-", delete=False) as temp:
        publication = Path(temp.name)
    try:
        shutil.copyfile(source, publication)
        publication.replace(target)
    finally:
        publication.unlink(missing_ok=True)


def _load_design(path: Path, blocks_only: bool) -> tuple[VoxelCanvas, int | None]:
    suffix = path.suffix.lower()
    if suffix == ".schem":
        return read_schem_with_version(path, blocks_only=blocks_only)
    if suffix == ".litematic":
        return read_litematic_with_version(path, blocks_only=blocks_only)
    if suffix != ".json":
        raise ValueError(f"Expected a .json, .schem or .litematic input, got {path}")
    with path.open(encoding="utf-8-sig") as stream:
        design = json.load(stream)
    if not isinstance(design, dict) or not isinstance(design.get("blocks"), list):
        raise ValueError("Design JSON must be an object with a 'blocks' array")
    canvas = VoxelCanvas()
    for number, row in enumerate(design["blocks"], start=1):
        if (not isinstance(row, list) or len(row) != 4
                or any(type(coord) is not int for coord in row[:3])
                or not isinstance(row[3], str)):
            raise ValueError(f"Block row {number} must be [integer x, integer y, integer z, string state]")
        canvas.set_block(*row)
    return canvas, DATA_VERSIONS["1.21.4"]


def export_canvas(
    canvas: VoxelCanvas,
    output: str | Path,
    format: str = "both",
    mc_version: str = "1.21.4",
) -> dict[str, Path]:
    """Write the selected formats beside an output stem. Leave the source canvas intact."""
    if mc_version not in DATA_VERSIONS:
        raise ValueError(f"Unsupported Minecraft version {mc_version!r}")
    if format != "both" and format not in _WRITERS:
        raise ValueError(f"Unsupported export format {format!r}")

    stem = Path(output)
    if stem.suffix.lower() in {".schem", ".litematic"}:
        stem = stem.with_suffix("")
    formats = tuple(_WRITERS) if format == "both" else (format,)
    paths = {fmt: stem.with_name(f"{stem.name}.{fmt}") for fmt in formats}
    for path in paths.values():
        if path.is_dir():
            raise IsADirectoryError(str(path))

    converted = VoxelCanvas()
    palette = {state: downgrade_blockstate(state, mc_version) for state in set(canvas.blocks.values())}
    for (x, y, z), state in canvas.blocks.items():
        converted.set_block(x, y, z, palette[state])

    stem.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".mc-export-", dir=stem.parent) as temp:
        stage = Path(temp)
        backups: dict[Path, Path] = {}
        for fmt, path in paths.items():
            _WRITERS[fmt](stage / path.name, converted, DATA_VERSIONS[mc_version])
            if len(paths) > 1 and path.is_file():
                backup = stage / (path.name + ".original")
                shutil.copy2(path, backup)
                backups[path] = backup
        published: list[Path] = []
        try:
            for path in paths.values():
                _publish(stage / path.name, path)
                published.append(path)
        except OSError:
            for path in published:
                if path in backups:
                    _publish(backups[path], path)
                else:
                    path.unlink(missing_ok=True)
            raise
    return paths


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="Design JSON, Sponge v2 .schem or .litematic")
    parser.add_argument("--output", "-o", type=Path, required=True, help="Output path stem")
    parser.add_argument("--format", choices=(*_WRITERS, "both"), default="both")
    parser.add_argument("--mc-version", choices=tuple(DATA_VERSIONS),
                        help="Target release (default: input release, or 1.21.4 for design JSON)")
    parser.add_argument("--blocks-only", action="store_true",
                        help="Extract block geometry from a schematic containing entities, biomes or ticks")
    args = parser.parse_args(argv)
    try:
        canvas, source_version = _load_design(args.input, args.blocks_only)
        if source_version is None:
            raise ValueError("Input has no MinecraftDataVersion for version-aware conversion")
        target = args.mc_version
        if target is None:
            target = next((v for v, data in DATA_VERSIONS.items() if data == source_version), None)
            if target is None:
                raise ValueError(f"Input DataVersion {source_version} requires an explicit --mc-version")
        if source_version > DATA_VERSIONS["1.21.4"]:
            raise ValueError(f"Input DataVersion {source_version} is newer than the supported 1.21.4 palette")
        if DATA_VERSIONS[target] > source_version:
            raise ValueError(f"Target {target} requires upgrading input DataVersion {source_version}")
        paths = export_canvas(canvas, args.output, args.format, target)
    except (ValueError, OSError, EOFError) as exc:
        parser.exit(1, f"{parser.prog}: {exc}\n")
    for path in paths.values():
        print(path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
