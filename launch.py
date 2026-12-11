"""Cross-platform double-click bootstrap for the private local instance."""
from contextlib import contextmanager
import hashlib
import os
from pathlib import Path
import socket
import subprocess
import sys
import time
import urllib.request
import venv
import webbrowser

HERE = Path(__file__).resolve().parent
ENV = HERE / ".venv"
WINDOWS = os.name == "nt"
VPY = ENV / ("Scripts/python.exe" if WINDOWS else "bin/python")
DATA_VALUE = os.getenv("VAULT_DATA") or str(HERE / "vault-data")
DATA = (HERE / DATA_VALUE).resolve()
REQ = HERE / "requirements.txt"
STAMP = ENV / ".reel-requirements"
OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


@contextmanager
def bootstrap_lock():
    with (HERE / ".launch.lock").open("a+b") as f:
        if f.tell() == 0:
            f.write(b"0")
            f.flush()
        until = time.monotonic() + 300
        shown = False
        while True:
            f.seek(0)
            try:
                if WINDOWS:
                    import msvcrt
                    msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except OSError:
                if not shown:
                    print("另一个启动窗口正在准备，请稍等。", flush=True)
                    shown = True
                if time.monotonic() > until:
                    raise RuntimeError("另一个启动进程尚未结束，请查看它的窗口。") from None
                time.sleep(0.5)
        try:
            yield
        finally:
            f.seek(0)
            if WINDOWS:
                msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(f.fileno(), fcntl.LOCK_UN)


def setup():
    if not VPY.is_file():
        print("首次启动：正在创建片库自己的 Python 环境。", flush=True)
        venv.EnvBuilder(with_pip=True).create(ENV)
    tag = hashlib.sha256(REQ.read_bytes()).hexdigest()
    probe = [str(VPY), "-c", "import flask, waitress; from PIL import Image"]
    if not STAMP.is_file() or STAMP.read_text().strip() != tag or subprocess.run(
        probe, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
    ).returncode != 0:
        print("正在准备依赖。首次运行需要联网，请不要关闭窗口。", flush=True)
        subprocess.run([str(VPY), "-m", "pip", "--disable-pip-version-check", "install", "-r", str(REQ)],
                       cwd=HERE, check=True)
        subprocess.run(probe, cwd=HERE, check=True)
        STAMP.write_text(tag, encoding="ascii")


def ready(url):
    key = "reel-vault-v1:" + hashlib.sha256(os.fsencode(DATA)).hexdigest()[:24]
    try:
        with OPENER.open(url + "/_launcher_health", timeout=0.7) as response:
            return response.status == 200 and response.read(128).decode("ascii") == key
    except (OSError, ValueError):
        return False


def open_browser(url):
    print(f"片库已启动：{url}\n此窗口请留着，关闭后服务会停止。", flush=True)
    if "--no-browser" not in sys.argv:
        try:
            if WINDOWS:
                os.startfile(url)
            elif sys.platform == "darwin":
                subprocess.Popen(["/usr/bin/open", url])
            else:
                webbrowser.open(url)
        except (OSError, webbrowser.Error):
            print("未能自动打开浏览器，可以把上面的地址粘贴到浏览器。", flush=True)


def main():
    if sys.version_info[:2] not in ((3, 12), (3, 13)):
        raise RuntimeError("需要 Python 3.12 或 3.13。")
    port = int(os.getenv("VAULT_PORT", "8769"))
    if not 1 <= port <= 65535:
        raise RuntimeError("VAULT_PORT 必须在 1–65535 之间。")
    url = f"http://127.0.0.1:{port}"
    proc = None
    try:
        with bootstrap_lock():
            if "--check" in sys.argv:
                setup()
                print("启动器环境检查通过。", flush=True)
                return
            if ready(url):
                open_browser(url)
                return
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
                sock.settimeout(0.5)
                if sock.connect_ex(("127.0.0.1", port)) == 0:
                    raise RuntimeError(f"{port} 端口已被其他程序或另一份片库占用。请关闭已运行的窗口后重试。")
            setup()
            env = {**os.environ, "VAULT_HOST":"127.0.0.1", "VAULT_PORT":str(port),
                   "VAULT_DATA":str(DATA), "VAULT_HTTPS":"0", "PYTHONUNBUFFERED":"1"}
            proc = subprocess.Popen([str(VPY), str(HERE / "app.py")], cwd=HERE, env=env)
            until = time.monotonic() + 25
            while not ready(url):
                if proc.poll() is not None:
                    raise RuntimeError(f"片库服务未能启动（退出码 {proc.returncode}），请查看窗口上方的错误。")
                if time.monotonic() > until:
                    raise RuntimeError("片库服务在 25 秒内未就绪，请查看窗口上方的错误。")
                time.sleep(0.25)
            open_browser(url)
        return proc.wait()
    except KeyboardInterrupt:
        return 0
    finally:
        if proc is not None and proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=4)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError, RuntimeError, subprocess.CalledProcessError) as error:
        print(f"启动失败：{error}", file=sys.stderr, flush=True)
        raise SystemExit(1)
