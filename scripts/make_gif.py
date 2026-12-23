"""Film a recorded run in a real browser and save docs/demo.gif.

    pip install playwright && playwright install chromium   # once
    crosscheck demo &                                       # serves the recordings
    python scripts/make_gif.py [run_id]

Without a run_id it picks the recording with the most disputed and unsupported claims.
Needs ffmpeg on the PATH.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).parent.parent
URL = "http://127.0.0.1:8000/"
FPS = 8
HOLD = 3  # seconds on the finished report


def main() -> None:
    index = json.loads((ROOT / "crosscheck/recordings/index.json").read_text())
    if not index:
        sys.exit("No recordings yet. Run `crosscheck record` first.")
    best = max(index, key=lambda r: (r["disputed"], r["unsupported"]))
    run_id = sys.argv[1] if len(sys.argv) > 1 else best["run_id"]
    with tempfile.TemporaryDirectory() as tmp, sync_playwright() as p:
        browser = p.chromium.launch(executable_path=os.environ.get("CHROME_PATH"))
        page = browser.new_page(viewport={"width": 1140, "height": 800})
        page.goto(URL)
        page.get_by_label("Replay position").wait_for()
        page.add_style_tag(content="html { scroll-behavior: auto !important } .k-nav { display: none }")
        if len(index) > 1:
            page.locator(".picker select").select_option(run_id)
        page.locator(".console").evaluate("e => e.scrollIntoView({ block: 'center' })")
        page.wait_for_timeout(500)
        slider = page.get_by_label("Replay position")
        slider.fill("2")  # skip the empty board at the start
        page.get_by_role("button", name="Play replay").click()
        box = page.locator(".console").bounding_box()
        shots, end = [], None
        while end is None or time.monotonic() < end:
            shots.append((time.monotonic(), f"{tmp}/{len(shots):04d}.jpg"))
            page.screenshot(path=shots[-1][1], type="jpeg", quality=92, clip=box)
            if end is None and slider.input_value() == slider.get_attribute("max"):
                end = time.monotonic() + HOLD
        browser.close()
        times = [t for t, _ in shots] + [end]
        Path(f"{tmp}/list.txt").write_text("".join(
            f"file '{path}'\nduration {after - at:.3f}\n" for (at, path), after in zip(shots, times[1:], strict=True)))
        out = ROOT / "docs" / "demo.gif"
        palette = (f"fps={FPS},scale=900:-1:flags=lanczos,split[a][b];[a]palettegen=stats_mode=diff[p];"
                   "[b][p]paletteuse=dither=none:diff_mode=rectangle")
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", f"{tmp}/list.txt",
                        "-vf", palette, str(out)], check=True)
        print(f"wrote {out} ({out.stat().st_size // 1024} KB) from run {run_id}")


if __name__ == "__main__":
    main()
