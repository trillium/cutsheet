"""Intent (the ask: a quick site that reads a photo by upload or camera, front and back, on a phone): a
person on a phone adds both sides, presses the button and gets the reading, and no photo leaves the phone.

Needs `uv sync --group browser`, `playwright install chromium webkit` and the network, for Pyodide; the
page workflow runs it. `make check` skips it.
"""

import json
import re
import sys
import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import cv2
import pytest
from shop import BACK_OFFSET, PLANTED

playwright_api = pytest.importorskip("playwright.sync_api")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

from build_site import build  # noqa: E402

LOAD_AND_READ_MS = 90_000  # Pyodide and OpenCV are about 20 MB on a first visit


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


@pytest.fixture(scope="module")
def site(tmp_path_factory):
    folder = tmp_path_factory.mktemp("site")
    build(folder)
    server = ThreadingHTTPServer(("127.0.0.1", 0), partial(QuietHandler, directory=folder))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}/"
    server.shutdown()


@pytest.fixture(scope="module")
def back_webp(shop_photos):
    """The back in a format the reader is not given as it is, as an iPhone's HEIC would be."""
    path = shop_photos / "back.webp"
    cv2.imwrite(str(path), cv2.imread(str(shop_photos / "back.jpg")), [cv2.IMWRITE_WEBP_QUALITY, 95])
    return path


@pytest.mark.parametrize("engine, phone", [("webkit", "iPhone 15"), ("chromium", "Pixel 7")])
def test_a_phone_reads_a_front_from_the_camera_and_a_back_from_a_file(
    site, shop_photos, back_webp, engine, phone
):
    with playwright_api.sync_playwright() as play:
        browser = getattr(play, engine).launch()
        context = browser.new_context(**play.devices[phone])
        sent = []
        context.on("request", lambda request: request.method != "GET" and sent.append(request.url))
        page = context.new_page()
        page.goto(site)
        page.get_by_label("What is in the photo?").select_option("cards 8.5x11_5r2c")

        camera = page.get_by_label("Take a photo of the front")
        assert camera.get_attribute("capture") == "environment"  # what makes a phone open its rear camera
        for button, photo in (
            (camera, shop_photos / "front.jpg"),
            (page.get_by_label("Choose a photo of the back"), back_webp),
        ):
            with page.expect_file_chooser() as chooser:
                button.click()
            chooser.value.set_files(photo)
        page.get_by_alt_text("Your photo of the back").wait_for()
        page.get_by_role("button", name="Check print area").click()

        page.get_by_role("heading", name="Your print area", exact=True).wait_for(timeout=LOAD_AND_READ_MS)
        assert "Front: 10 pieces read. Back: 10 pieces read." in page.locator("#result").inner_text()
        advice = page.locator("dt", has_text="To line up the back page").locator("+ dd").inner_text()
        move = re.search(r"move it (\S+) in right and (\S+) in down", advice, re.I)
        assert [float(n) for n in move.groups()] == pytest.approx(BACK_OFFSET, abs=0.01)
        assert page.locator("#overlays img").count() == 2
        with page.expect_download() as download:
            page.get_by_role("link", name="Save profile.json").click()
        profile = json.loads(Path(download.value.path()).read_text())
        assert profile["margin_x"] == pytest.approx(PLANTED["margin_x"], abs=0.01)
        assert sent == []
        browser.close()
