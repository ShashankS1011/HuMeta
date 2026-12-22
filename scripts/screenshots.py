"""Screenshots of the portal for reviewing a change: the About page and each module's opening screen, on a laptop-
sized and a phone-sized window. Used by .github/workflows/screenshots.yml; run it yourself with the app running:

    streamlit run openscience.py --server.headless true &
    pip install playwright && python -m playwright install chromium
    python scripts/screenshots.py http://localhost:8501 screenshots/
"""
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

PAGES = [("about", "")] + [(f"module-{n}", f"?module={n}") for n in range(1, 8)]
SIZES = {"laptop": (1280, 2000), "phone": (390, 2400)}


def main(base: str, out: str) -> None:
    folder = Path(out)
    folder.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch()
        for size, (w, h) in SIZES.items():
            for name, query in PAGES:
                page = browser.new_page(viewport={"width": w, "height": h})  # a fresh visit each time
                page.goto(base.rstrip("/") + "/" + query, wait_until="networkidle", timeout=90000)
                page.wait_for_selector("[data-testid=stHeading], h1, h2", timeout=90000)
                page.wait_for_timeout(2500)  # let Streamlit finish drawing
                page.screenshot(path=str(folder / f"{name}-{size}.png"))
                page.close()
        browser.close()


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
