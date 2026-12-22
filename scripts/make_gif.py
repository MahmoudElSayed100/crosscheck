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
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).parent.parent
URL = "http://127.0.0.1:8000/"
SECONDS, FPS = 16, 8


def main() -> None:
    index = json.loads((ROOT / "crosscheck/recordings/index.json").read_text())
    if not index:
        sys.exit("No recordings yet. Run `crosscheck record` first.")
    best = max(index, key=lambda r: (r["disputed"], r["unsupported"]))
    run_id = sys.argv[1] if len(sys.argv) > 1 else best["run_id"]
    with tempfile.TemporaryDirectory() as tmp, sync_playwright() as p:
        browser = p.chromium.launch(executable_path=os.environ.get("CHROME_PATH"))
        page = browser.new_page(viewport={"width": 1100, "height": 720})
        page.goto(URL)
        page.wait_for_selector("select")
        page.locator(".picker select").select_option(run_id)
        page.wait_for_selector(".scrub")
        page.get_by_label("Replay position").wait_for()
        page.locator(".question").scroll_into_view_if_needed()
        total = int(page.get_by_label("Replay position").get_attribute("max"))
        page.get_by_role("button", name="Pause replay").click()
        frames = SECONDS * FPS
        slider = page.get_by_label("Replay position")
        first = min(8, total)  # skip the empty board at the start
        for i in range(frames):
            share = min(1.0, i / (frames - 4 * FPS))
            position = first + round((total - first) * share)
            slider.fill(str(position))
            # follow the action: the newest lane (the rechecks appear below), then back to the report
            page.evaluate("""(done) => {
                const target = done ? document.querySelector('.pipeline')
                                    : [...document.querySelectorAll('.lane')].at(-1);
                target?.scrollIntoView({ block: done ? 'center' : 'end' });
            }""", position == total)
            page.wait_for_timeout(420)  # let cards and stamps finish animating
            page.screenshot(path=f"{tmp}/{i:04d}.jpg", type="jpeg", quality=90)
        browser.close()
        out = ROOT / "docs" / "demo.gif"
        palette = "scale=880:-1:flags=lanczos,split[a][b];[a]palettegen[p];[b][p]paletteuse=dither=bayer"
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(FPS), "-i", f"{tmp}/%04d.jpg",
                        "-vf", palette, str(out)], check=True)
        print(f"wrote {out} ({out.stat().st_size // 1024} KB) from run {run_id}")


if __name__ == "__main__":
    main()
