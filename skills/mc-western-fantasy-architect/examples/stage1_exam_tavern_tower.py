"""The Gilded Tankard, a jettied coaching inn with an attached wizard's tower.

The common room and the lower tower share a floor at y=2. A straight stair
serves the guest gallery at y=7. Two return stairs inside the tower reach the
library at y=14 and the observatory at y=26. The street is to the south (+Z).
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SKILL_DIR / "scripts"))

from builder_core import AIR, VoxelCanvas, WeatheringPalette
from exporter import export_canvas
from fantasy_kit import (
    build_flying_buttress, build_pitched_roof, build_plinth, build_pointed_arch,
    build_rose_window, build_round_tower, build_timber_wall, load_fittings, load_palette,
    with_properties,
)
from preview_render import render_preview
from validator import validate


INN = load_fittings("medieval_half_timber")
WIZARD = load_fittings("arcane_wizard")
OAK = INN["floor"]
SPRUCE = INN["boarding"]
POST = with_properties(INN["post"], axis="y")
BEAM_X = with_properties(POST, axis="x")
BEAM_Z = with_properties(POST, axis="z")
SLATE = WIZARD["base"]
STONE = INN["walkway"]
LAMP = with_properties(INN["lamp"], hanging="true")
CHAIN = INN["chain"]


def _storey(c, west, north, east, south, y, palette):
    for length, turns, x, z in [
        (east - west + 1, 0, west, south), (east - west + 1, 2, east, north),
        (south - north + 1, 1, west, north), (south - north + 1, 3, east, south),
    ]:
        wall = build_timber_wall(length, 6, palette=palette, seed=x + z + y)
        c.paste(wall.rotate_y(turns), (x, y, z))


def _gable(width, rise, palette):
    """Infill and queen posts behind the tile verge on the plane z=0."""
    gable = VoxelCanvas()
    weather = WeatheringPalette(seed=12, scale=4)
    half = width // 2
    for x in range(width):
        height = ((half + 1 - abs(x - half)) * rise + (half + 1) // 2) // (half + 1)
        for y in range(height):
            state = weather.choose(x, y, 0, palette["upper_wall"])
            if y in (0, 3):
                state = BEAM_X
            elif x == half or (abs(x - half) == 3 and y <= 3):
                state = POST
            elif abs(x - half) == y + 2:
                state = BEAM_X
            gable.set_block(x, y, 0, state)
    return gable


def _crossed_roofs(c, palette):
    long_roof = build_pitched_roof(15, 29, 9, palette=palette, seed=16)
    wing_roof = build_pitched_roof(13, 13, 8, palette=palette, seed=23)
    main, wing = VoxelCanvas(), VoxelCanvas()
    main.paste(long_roof.rotate_y(1), (28, 12, 0))
    wing.paste(wing_roof, (8, 12, 8))
    roofs = [main, wing]
    # Small paired street dormers light the long guest gallery. Their cheeks
    # spring from the main roof. Each dormer has a framed two-light window.
    for west in (2, 22):
        cap = VoxelCanvas()
        cap.paste(build_pitched_roof(5, 6, 3, palette=palette, seed=west), (west, 16, 8))
        roofs.append(cap)
        c.paste(_gable(5, 3, palette), (west, 16, 13))
        for x in (west, west + 4):
            c.fill((x, 14, 10), (x, 16, 13), POST)
        c.fill((west + 1, 14, 13), (west + 3, 16, 13), INN["loft_glass"])
        c.fill((west + 2, 14, 13), (west + 2, 17, 13), POST)
        c.fill((west, 16, 13), (west + 4, 16, 13), BEAM_X)

    # Keep the higher roof in each column of the valley. Both attics then
    # share one open volume without a second sheet of buried stair blocks.
    def tops(roof):
        heights = {}
        for x, y, z in roof.blocks:
            heights[x, z] = max(y, heights.get((x, z), y))
        return heights

    heights = [tops(roof) for roof in roofs]
    highest = {}
    for top in heights:
        for point, y in top.items():
            highest[point] = max(y, highest.get(point, y))
    for roof, own in zip(roofs, heights):
        for (x, y, z), state in roof.blocks.items():
            if own[x, z] == highest[x, z]:
                c.set_block(x, y, z, state)


def _tavern_shell(c, palette):
    lower = dict(palette, upper_wall=palette["wall"])
    c.paste(build_plinth(31, 17, 3, palette="castle_fortress", seed=4), (-1, 0, -1))
    c.paste(build_plinth(15, 10, 3, palette="castle_fortress", seed=9), (7, 0, 12))
    for y, west, north, east, south, wing_west, wing_east, materials in [
        (2, 1, 1, 27, 13, 9, 19, lower), (7, 0, 0, 28, 14, 8, 20, palette),
    ]:
        c.fill((west, y, north), (east, y, south), OAK)
        c.fill((wing_west, y, 12), (wing_east, y, 20), OAK)
        _storey(c, west, north, east, south, y, materials)
        _storey(c, wing_west, 12, wing_east, 20, y, materials)
        c.fill((11, y + 1, 10), (17, y + 4, 15), AIR)
        c.fill((10, y + 5, 13), (18, y + 5, 13), BEAM_X)

    # The gables are the end walls below each roof. The projecting street
    # gable holds a hayloft shutter above the double entrance.
    end = _gable(15, 9, palette)
    c.paste(end.rotate_y(1), (0, 12, 0))
    c.paste(end.rotate_y(3), (28, 12, 14))
    c.paste(_gable(13, 8, palette), (8, 12, 20))
    for x in (13, 15):
        c.fill((x, 14, 20), (x, 16, 20), INN["loft_glass"])
    c.fill((12, 13, 20), (16, 13, 20), BEAM_X)
    c.fill((12, 17, 20), (16, 17, 20), BEAM_X)
    for x in (4, 14, 24):
        c.fill((x, 12, 1), (x, 12, 13), BEAM_Z)
        c.fill((x, 12, 7), (x, 20, 7), POST)
    _crossed_roofs(c, palette)


def _street(c):
    # Slightly proud of the front frame, the doors meet a stone landing and
    # two outward steps. Their hinges open toward opposite jambs.
    c.fill((13, 3, 17), (16, 6, 21), AIR)
    c.fill((12, 2, 19), (17, 2, 21), STONE)
    for x in (13, 16):
        c.fill((x, 3, 20), (x, 5, 21), POST)
    c.fill((13, 5, 21), (16, 5, 21), BEAM_X)
    c.fill((13, 5, 18), (16, 6, 20), BEAM_X)
    for x, hinge in [(14, "left"), (15, "right")]:
        for y, half in ((3, "lower"), (4, "upper")):
            c.set_block(x, y, 21, with_properties(INN["door"], facing="south", half=half, hinge=hinge, open="false", powered="false"))
    for y, z in ((1, 22), (0, 23)):
        c.fill((12, 0, z), (17, y, z), STONE)
        c.fill((12, y, z), (17, y, z), with_properties(INN["doorstep"], facing="north"))

    for x in (11, 18):
        c.fill((x, 6, 20), (x, 6, 21), BEAM_Z)
        c.set_block(x, 5, 21, LAMP)

    # The pub sign is a golden tankard, visible without a sign block entity.
    c.fill((24, 9, 14), (24, 9, 21), BEAM_Z)
    c.fill((24, 7, 14), (24, 8, 14), POST)
    c.line((24, 7, 14), (24, 9, 16), SPRUCE)
    for z in (16, 20):
        c.set_block(24, 8, z, CHAIN)
    c.fill((24, 4, 16), (24, 7, 20), INN["sign_board"])
    for row, glyph in enumerate(("WWW..", "GGGgg", "GGG.g", "GGGgg")):
        for col, pixel in enumerate(glyph):
            material = {"W": "sign_froth", "G": "sign_ale", "g": "sign_rim"}.get(pixel)
            if material:
                c.set_block(24, 7 - row, 16 + col, INN[material])


def _taproom(c):
    # The bar backs onto the west wall. Tables and benches flank a clear
    # central route between the vestibule, stair and tower passage.
    c.fill((4, 3, 6), (4, 3, 11), with_properties(INN["storage"], facing="east"))
    c.fill((4, 4, 6), (4, 4, 11), with_properties(INN["counter"], type="bottom"))
    for z in (6, 8, 10):
        c.set_block(6, 3, z, with_properties(INN["seat"], facing="east"))
    for x0, z in ((9, 9), (19, 9)):
        c.fill((x0, 3, z), (x0 + 3, 3, z), with_properties(INN["table"], type="top"))
        for x, face in ((x0, "west"), (x0 + 3, "east")):
            c.set_block(x, 3, z, with_properties(INN["bench"], half="top", facing=face))
        for side, facing in ((-1, "north"), (1, "south")):
            c.fill((x0, 3, z + side), (x0 + 3, 3, z + side), with_properties(INN["bench"], facing=facing))
        c.set_block(x0 + 1, 4, z, with_properties(INN["wax_candle"], candles="2", lit="true", waterlogged="false"))

    c.fill((5, 7, 3), (10, 7, 4), AIR)
    for i in range(5):
        x, y = 6 + i, 3 + i
        c.fill((x, y - 1, 3), (x, y - 1, 4), SPRUCE)
        c.fill((x, y, 3), (x, y, 4), with_properties(INN["seat"], facing="east"))
    for x in range(6, 10):
        c.set_block(x, 8, 5, with_properties(INN["railing"], east="true", west="true"))
    for x in (3, 6, 9):
        for z, part in [(9, "foot"), (10, "head")]:
            c.set_block(x, 8, z, with_properties(INN["bed"], facing="south", part=part, occupied="false"))
        c.set_block(x, 8, 11, with_properties(INN["storage"], facing="up"))
    for x, z in ((7, 7), (17, 16), (23, 10)):
        c.set_block(x, 6, z, LAMP)

    # The hearth is stone-lined on five sides. Its two flues visibly break
    # through the back pitch of the roof.
    c.fill((12, 2, 2), (16, 6, 4), STONE)
    c.fill((13, 3, 3), (15, 4, 4), AIR)
    c.fill((13, 2, 3), (15, 2, 5), INN["hearth"])
    c.set_block(14, 3, 3, with_properties(INN["hearth_fire"], facing="south", lit="true", signal_fire="false", waterlogged="false"))
    c.fill((13, 7, 2), (15, 22, 3), INN["hearth"])
    c.fill((12, 22, 1), (16, 22, 4), with_properties(INN["chimney_cap"], type="top"))
    for x, height in ((13, 25), (15, 24)):
        c.fill((x, 23, 2), (x, height, 2), INN["flue"])
        c.set_block(x, height + 1, 2, INN["chimney_pot"])


def _tower(c):
    wizard = load_palette("arcane_wizard")
    copper = load_palette("elven_fantasy")
    for role in ("roof", "roof_stair", "roof_slab"):
        wizard[role] = copper[role]
    tower = build_round_tower(9, 25, shape="octagonal", roof_height=14, roof_style="spire",
                              palette=wizard, seed=17)
    for x, y, z in tower.blocks:
        if y == 0:
            c.fill((35 + x, 0, 2 + z), (35 + x, 1, 2 + z), SLATE)
    c.paste(tower, (35, 2, 2))
    # A narrow belt picks out the library floor. The slits beneath the belt
    # remain open. An amber lantern at the top continues the pub's sign color.
    masonry_band = WeatheringPalette(seed=3)
    for x, y, z in tower.blocks:
        if y == 24 and tower.get_block(x, 8, z) == AIR:
            c.set_block(35 + x, 14, 2 + z, masonry_band.choose(x, y, z, wizard["masonry_slab"]))
        if 27 <= y <= 29 and abs(x) <= 1 and abs(z) >= 4:
            c.set_block(35 + x, 2 + y, 2 + z, INN["loft_glass"])
    for u in range(-2, 3):
        for w in range(-2, 3):
            if abs(u) + abs(w) <= 3:
                c.set_block(35 + u, 36, 2 + w, WIZARD["crown_trim"])
                c.set_block(35 + u, 40, 2 + w, WIZARD["crown_trim"])
    for u in (-1, 0, 1):
        for w in (-1, 0, 1):
            material = WIZARD["crown_glass"]
            if u and w:
                material = WIZARD["crown_frame"]
            elif u == w == 0:
                material = WIZARD["crown_light"]
            c.fill((35 + u, 37, 2 + w), (35 + u, 39, 2 + w), material)
            c.set_block(35 + u, 41, 2 + w, WIZARD["crown_trim"])
    c.set_block(35, 42, 2, WIZARD["crown_trim"])
    c.set_block(35, 43, 2, with_properties(WIZARD["lightning_rod"], facing="up"))

    # Set the deepest glass flush to the shaft and remove the stone behind
    # it. Frames and the plate around each opening continue to carry load.
    for shape, turns, x, y, z, dx, dz in [
        (build_rose_window(4, 2, palette=wizard), 0, 35, 20, 10, 0, 1),
        (build_pointed_arch(5, 6, glazed=True, palette=wizard), 0, 35, 9, 10, 0, 1),
        (build_pointed_arch(7, 8, glazed=True, palette=wizard), 3, 43, 16, 2, 1, 0),
        (build_pointed_arch(5, 8, glazed=True, palette=wizard), 2, 35, 16, -6, 0, -1),
    ]:
        window = shape.rotate_y(turns)
        for (u, v, w), state in window.blocks.items():
            if "glass" in state:
                c.fill((x + u - 2 * dx, y + v, z + w - 2 * dz),
                       (x + u, y + v, z + w), AIR)
        c.paste(window, (x, y, z))
    flyer = build_flying_buttress(6, 15, 3, palette=wizard, seed=5)
    c.paste(flyer.rotate_y(3), (43, 0, 2))
    c.paste(flyer, (39, 0, 10))

    # The common room enters through a transverse arch in the shared wall.
    c.fill((25, 3, 3), (31, 6, 5), AIR)
    c.fill((25, 2, 3), (31, 2, 5), STONE)
    c.paste(build_pointed_arch(5, 6, 1, palette=wizard).rotate_y(1), (28, 3, 4))
    c.fill((34, 3, 8), (36, 6, 11), AIR)
    c.paste(build_pointed_arch(5, 6, 2, palette=wizard), (35, 3, 10))
    c.fill((33, 2, 9), (37, 2, 12), STONE)
    for z, y in ((13, 1), (14, 0)):
        c.fill((33, 0, z), (37, y, z), STONE)
        c.fill((33, y, z), (37, y, z), with_properties(WIZARD["stair"], facing="north"))

    for level in (14, 26):
        for u in range(-7, 8):
            for w in range(-7, 8):
                if abs(u) + abs(w) <= 10:
                    c.set_block(35 + u, level, 2 + w, WIZARD["floor"])
        c.fill((32, level, -1), (33, level, 4), AIR)
        c.set_block(31, level + 1, 1, with_properties(WIZARD["lamp"], hanging="false"))
        # Both flights have a solid stringer below their paired treads.
        for i in range(6):
            for x, y, z, face in [(38, level - 11 + i, 4 - i, "north"),
                                  (32, level - 5 + i, -1 + i, "south")]:
                c.fill((x, y - 1, z), (x + 1, y - 1, z), SLATE)
                c.fill((x, y, z), (x + 1, y, z), with_properties(WIZARD["stair"], facing=face))
        c.fill((32, level - 6, -3), (39, level - 6, -2), WIZARD["landing"])
    c.fill((32, 15, -4), (37, 16, -4), WIZARD["books"])
    c.set_block(34, 15, 6, with_properties(WIZARD["reading_stand"], facing="north"))
    c.set_block(36, 15, 6, WIZARD["enchanting_table"])
    # The observatory has a map desk and an inlaid compass beneath two
    # glazed roof lights, with a pale north marker in the copper cross.
    c.fill((35, 26, 0), (35, 26, 4), WIZARD["crown_trim"])
    c.fill((34, 26, 2), (37, 26, 2), WIZARD["crown_trim"])
    c.set_block(35, 26, 0, WIZARD["crown_light"])
    c.set_block(35, 27, -2, WIZARD["desk"])
    c.fill((33, 3, 7), (37, 4, 7), WIZARD["books"])
    c.fill((34, 3, 7), (36, 4, 7), AIR)
    c.set_block(36, 3, -2, WIZARD["desk"])


def build_exam() -> VoxelCanvas:
    """Build the furnished inn and connected tower on a fresh canvas."""
    canvas = VoxelCanvas()
    _tavern_shell(canvas, load_palette("medieval_half_timber"))
    _street(canvas)
    _taproom(canvas)
    _tower(canvas)
    return canvas


def write_exam(output_dir: Path) -> dict[str, Path]:
    """Write both current formats, the 1.20.1 schematic and the QA sheet."""
    output_dir = Path(output_dir)
    canvas = build_exam()
    paths = list(export_canvas(canvas, output_dir / "exam").values())
    paths += list(export_canvas(canvas, output_dir / "exam_1_20_1",
                                format="schem", mc_version="1.20.1").values())
    validation_path = output_dir / "validation.json"
    validation_path.write_text(json.dumps(validate(canvas), indent=2) + "\n", encoding="utf-8")
    paths.extend([validation_path, render_preview(canvas, output_dir / "preview.png")])
    return {path.name: path for path in paths}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path,
                        default=SKILL_DIR.parents[1] / "forge" / "runs" / "stage1_exam")
    for path in write_exam(parser.parse_args().output_dir).values():
        print(path)
