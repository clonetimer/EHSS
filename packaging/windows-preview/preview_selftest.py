import subprocess, sys, time, webbrowser, socket
from pathlib import Path
from urllib.request import urlopen
import json
ROOT = Path(__file__).resolve().parent
def main():
    if sys.version_info < (3, 11):
        raise RuntimeError("Bundled Python 3.11 or newer is required")
    for required in ("workbench/server.py", "workbench/parameters.py", "workbench/static/index.html", "schemas", "tests/test_workbench.py"):
        if not (ROOT / required).exists():
            raise RuntimeError("Package file missing: " + required)
    for name in ("ehss_tl_cli.exe", "ehss_dataset_cli.exe", "ehss.dll"):
        if not (ROOT / "build" / "bin" / name).is_file():
            raise RuntimeError("Missing native binary: " + name)
    sys.path.insert(0, str(ROOT / "workbench"))
    import parameters  # noqa: F401
    print("EHSS R2 Preview package layout: PASS")
    if "--check-only" in sys.argv:
        print("EHSS R2 Preview environment check: PASS")
        return 0
    if "--launch" not in sys.argv:
        return subprocess.call([sys.executable, str(ROOT / "tests/test_workbench.py")], cwd=ROOT)
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 8765))
    proc = subprocess.Popen([sys.executable, str(ROOT / "workbench/server.py"), "--build-dir", str(ROOT / "build"), "--host", "127.0.0.1", "--port", "8765"], cwd=ROOT)
    try:
        for _ in range(60):
            if proc.poll() is not None:
                raise RuntimeError("Server exited")
            try:
                with urlopen("http://127.0.0.1:8765/api/capabilities", timeout=2) as response:
                    if json.load(response).get("ready"):
                        webbrowser.open("http://127.0.0.1:8765")
                        return proc.wait()
            except OSError:
                pass
            time.sleep(0.5)
        raise RuntimeError("Server not ready")
    finally:
        if proc.poll() is None:
            proc.terminate()
            proc.wait()
if __name__ == "__main__":
    sys.exit(main())
