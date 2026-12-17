"""Run the repository's checks with an isolated local lab server."""

import argparse
import importlib.util
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
from urllib.error import URLError
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parent
VIEWERS = ("check_browser.py", "check_hollow.py", "check_composite.py", "check_ductile.py",
           "check_structure.py", "check_brittle.py", "check_fatigue.py", "check_failure_modes.py")


def run(*args):
    subprocess.run([sys.executable, *args], cwd=ROOT, check=True)


def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def browser_checks(include_3d):
    if not importlib.util.find_spec("playwright"):
        raise SystemExit("Install Playwright and Chromium before running browser checks.")
    port = free_port()
    with tempfile.TemporaryFile(mode="w+b") as log:
        server = subprocess.Popen([sys.executable, "lab.py", "--port", str(port)], cwd=ROOT,
                                  stdout=log, stderr=log)
        try:
            for _ in range(100):
                if server.poll() is not None:
                    raise RuntimeError("Lab server exited before becoming ready.")
                try:
                    with urlopen(f"http://127.0.0.1:{port}/", timeout=1):
                        break
                except (URLError, TimeoutError):
                    time.sleep(.1)
            else:
                raise RuntimeError("Lab server did not become ready.")
            for script in VIEWERS + (("check_vessel3d.py", "check_sphere3d.py") if include_3d else ()):
                run(script, "--port", str(port))
            run("check_type.py")
        except BaseException:
            log.seek(0)
            print(log.read().decode("utf-8", errors="replace")[-6000:], file=sys.stderr)
            raise
        finally:
            server.terminate()
            try:
                server.wait(timeout=5)
            except subprocess.TimeoutExpired:
                server.kill()
                server.wait()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser", action="store_true", help="run Playwright viewer checks")
    parser.add_argument("--3d", dest="include_3d", action="store_true", help="require MuJoCo checks")
    parser.add_argument("--stress", type=int, default=0, help="number of randomized panel runs")
    args = parser.parse_args()
    if args.stress < 0:
        parser.error("--stress must be nonnegative")
    if args.include_3d and not importlib.util.find_spec("mujoco"):
        parser.error("install requirements-3d.txt to use --3d")
    run("-m", "unittest", "discover", "-v")
    if args.stress:
        run("stress.py", "--count", str(args.stress))
    if args.browser:
        browser_checks(args.include_3d)
    print("All requested checks passed.")
