"""Regenerate the docs/demo*.gif files from the fake sessions: python docs/demo_gif.py

Needs Google Chrome (SVG -> PNG) and ImageMagick (pointer overlay, GIF).
"""

import asyncio  # noqa: I001 — screenshots must fake HOME before the app is imported
import re
import subprocess
import sys
import tempfile
from pathlib import Path

import screenshots  # noqa: F401 — builds the fake sessions and isolates HOME
from pi_sessions.ui.app import PiSessionsApp

DOCS = Path(__file__).resolve().parent
CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
SIZE = (110, 36)  # half a screen: the narrow layout
out = Path(tempfile.mkdtemp())
frames: list[tuple[Path, float, tuple[int, int] | None]] = []  # svg, seconds, pointer cell


def keys(text: str) -> list[str]:
    return ["space" if c == " " else c for c in text]


async def panes_and_settings(app, pilot, shot) -> None:
    await pilot.press("tab")  # focus the sessions pane
    await pilot.pause(0.3)
    shot(1.5)

    # drag the Projects | Sessions border right, then left, then back
    projects = app.query_one("#projects-table").region
    x, y = projects.right - 1, projects.y + projects.height // 2
    shot(0.4, (x, y))
    await pilot.mouse_down(offset=(x, y))
    for nx in [*range(x, 70, 3), *range(70, 25, -3), *range(25, x + 1, 3), x]:
        await pilot.hover(offset=(nx, y))
        await pilot.pause(0.05)
        shot(0.08, (nx, y))
    await pilot.mouse_up(offset=(x, y))
    await pilot.pause(0.2)
    shot(0.8)

    # settings: untick two sessions columns, then tick them back so the loop is seamless
    app.action_show_settings()
    await pilot.pause(0.5)
    shot(1.2)
    for ids in (["#show_tokens", "#show_modified"], ["#show_tokens", "#show_modified"]):
        for selector in ids:
            box = app.query_one(selector).region
            at = (box.x + 3, box.y + 1)  # inside the border, on the box
            shot(0.6, at)
            await pilot.click(offset=at)
            await pilot.pause(0.3)
            shot(1.2, at)
    app.action_hide_help_panel()
    await pilot.pause(0.3)
    shot(0.6)


async def themes(app, pilot, shot) -> None:
    shot(1.2)
    app.search_themes()
    await pilot.pause(0.5)
    shot(0.8)
    for _ in range(30):  # each highlighted theme is previewed live, down to foxberry
        await pilot.press("down")
        await pilot.pause(0.3)
        shot(0.6)
        if app.theme == "foxberry":
            break
    await pilot.press("enter")  # keep it; the loop restarts on the default theme
    await pilot.pause(0.8)
    shot(3.0)


async def find_and_resume(app, pilot, shot) -> None:
    shot(1.2)
    # sort Projects by Tokens: descending, ascending, default
    table = app.query_one("#projects-table")
    x = table.region.x + 1
    for key, column in table.columns.items():
        if key.value == "tokens":
            break
        x += column.get_render_width(table)
    at = (x + 2, table.region.y + 1)
    for _ in range(3):
        shot(0.5, at)
        await pilot.click(offset=at)
        await pilot.pause(0.3)
        shot(1.0, at)

    # filter projects, then rename the session
    await pilot.press("slash")
    await pilot.pause(0.2)
    shot(0.5)
    for k in keys("quant"):
        await pilot.press(k)
        await pilot.pause(0.1)
        shot(0.25)
    await pilot.press("enter")
    await pilot.pause(0.3)
    shot(1.0)
    await pilot.press("tab")
    await pilot.pause(0.3)
    shot(0.8)
    await pilot.press("n")
    await pilot.pause(0.3)
    shot(0.8)
    for k in keys("quant shootout"):
        await pilot.press(k)
        await pilot.pause(0.05)
        shot(0.1)
    shot(0.6)
    await pilot.press("enter")
    await pilot.pause(0.8)
    shot(3.0)  # no `c`: the copied command would show the temp HOME path


SCENARIOS = {"demo": panes_and_settings, "demo-themes": themes, "demo-resume": find_and_resume}


async def record(name: str) -> None:
    app = PiSessionsApp()
    async with app.run_test(size=SIZE) as pilot:

        def shot(seconds: float, pointer: tuple[int, int] | None = None) -> None:
            path = out / f"{name}-{len(frames):03d}.svg"
            path.write_text(app.export_screenshot())
            frames.append((path, seconds, pointer))

        await pilot.pause(1.5)
        await SCENARIOS[name](app, pilot, shot)


def to_png(svg: Path, pointer: tuple[int, int] | None) -> Path:
    w, h = re.search(r'viewBox="0 0 ([\d.]+) ([\d.]+)"', svg.read_text()).groups()  # type: ignore[union-attr]
    png = svg.with_suffix(".png")
    subprocess.run(
        [CHROME, "--headless", "--disable-gpu", "--hide-scrollbars", f"--screenshot={png}",
         f"--user-data-dir={out / png.stem}", "--use-mock-keychain",  # fresh profile, no keychain prompt
         f"--window-size={round(float(w))},{round(float(h))}", svg.as_uri()],
        check=True, capture_output=True,
    )  # fmt: skip
    if pointer:
        # Rich's SVG export: terminal at translate(9, 41), cells 12.2 x 24.4 px
        px, py = 9 + 12.2 * (pointer[0] + 0.5), 41 + 24.4 * (pointer[1] + 0.5)
        arrow = [(0, 0), (0, 26), (7, 20), (12, 31), (17, 29), (12, 18), (21, 18)]
        points = " ".join(f"{px + ax:.0f},{py + ay:.0f}" for ax, ay in arrow)
        subprocess.run(
            ["magick", png, "-fill", "white", "-stroke", "black", "-strokewidth", "2",
             "-draw", f"polygon {points}", png],
            check=True,
        )  # fmt: skip
    return png


for name in sys.argv[1:] or SCENARIOS:  # python docs/demo_gif.py [demo-themes ...]
    frames.clear()
    asyncio.run(record(name))
    args = [
        a for svg, sec, at in frames for a in ("-delay", str(round(sec * 100)), to_png(svg, at))
    ]
    subprocess.run(
        ["magick", *args, "-resize", "880x", "-dither", "None", "-colors", "128",
         "-layers", "Optimize", "-loop", "0", DOCS / f"{name}.gif"],
        check=True,
    )  # fmt: skip
    print(DOCS / f"{name}.gif")
