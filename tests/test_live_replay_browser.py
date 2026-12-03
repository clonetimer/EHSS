"""Exercise completed and stopped native archives through the workbench."""

import json
import os
from pathlib import Path
import subprocess
import sys
import time
from urllib.error import URLError
from urllib.request import urlopen

from playwright.sync_api import expect, sync_playwright


ROOT = Path(__file__).resolve().parents[1]


def main():
    port = int(os.environ.get("EHSS_REPLAY_TEST_PORT", "18768"))
    base = f"http://127.0.0.1:{port}"
    build = Path(os.environ.get("EHSS_BUILD_DIR", ROOT / "build"))
    server = subprocess.Popen(
        [sys.executable, str(ROOT / "workbench/server.py"), "--port", str(port), "--build-dir", str(build)],
        stdout=subprocess.DEVNULL,
    )
    try:
        for _ in range(60):
            try:
                with urlopen(base + "/api/capabilities", timeout=1) as response:
                    assert json.load(response)["ready"]
                break
            except URLError:
                assert server.poll() is None
                time.sleep(0.2)
        else:
            raise AssertionError("Workbench did not start")

        with sync_playwright() as playwright:
            channel = os.environ.get("EHSS_BROWSER_CHANNEL")
            browser = playwright.chromium.launch(**({"channel": channel} if channel else {}))
            page = browser.new_page(viewport={"width": 1280, "height": 900}, accept_downloads=True)

            def run(status):
                response = page.request.post(base + "/api/live/start", data={
                    "profile": "simscape", "stop_time": 0.22 if status == "completed" else 5,
                    "speed": 1, "command_seed": 101, "command_start": 0.05,
                })
                assert response.ok, response.text()
                if status == "stopped":
                    time.sleep(0.15)
                    assert page.request.post(base + "/api/live/control", data={"action": "stop"}).ok
                for _ in range(60):
                    state = page.request.get(base + "/api/live/state").json()
                    if state.get("archive_ready"):
                        assert state["status"] == status
                        return state["archive_id"]
                    time.sleep(0.05)
                raise AssertionError("Native archive was not sealed")

            completed, stopped = run("completed"), run("stopped")
            page.goto(base)
            page.get_by_role("button", name="实验记录", exact=True).click()
            replay = page.get_by_role("region", name="实时归档回放")
            picker = replay.get_by_label("实时归档")
            for archive_id, label in ((completed, "已完成"), (stopped, "已停止")):
                picker.select_option(archive_id)
                expect(replay.locator("#liveReplayStatus")).to_contain_text(label)
                archived = page.request.get(base + f"/api/live/archives/{archive_id}").json()
                cursor = replay.get_by_role("slider", name="时间游标")
                cursor.press("Home")
                expect(cursor).to_have_value("0")
                cursor.press("End")
                expect(cursor).to_have_value(str(len(archived["frames"]) - 1))
                assert float(replay.locator('[data-channel="pressure_a"]').get_attribute("data-value")) == archived["frames"][-1]["pressure_a"]
                assert float(replay.locator('[data-channel="position"]').get_attribute("data-value")) == archived["frames"][-1]["position"]
                replay.get_by_role("button", name="上一帧").click()
                expect(cursor).to_have_value(str(len(archived["frames"]) - 2))
                replay.locator('[data-channel="position"] canvas').click(position={"x": 48, "y": 20})
                expect(cursor).to_have_value("0")
                with page.expect_download() as download:
                    replay.get_by_role("link", name="下载 JSON").click()
                assert json.loads(download.value.path().read_text(encoding="utf-8")) == archived
            page.set_viewport_size({"width": 375, "height": 812})
            expect(replay.get_by_role("slider")).to_be_visible()
            assert replay.evaluate("panel => panel.scrollWidth <= panel.clientWidth + 1")
            print("EHSS completed/stopped archive replay and JSON download: PASS")
    finally:
        server.terminate()
        server.wait(timeout=10)


if __name__ == "__main__":
    main()
