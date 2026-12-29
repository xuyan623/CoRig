"""A single worker keeps its identity while replacing actual hidden WebView2 surfaces."""
from contextlib import closing
import os
from pathlib import Path
import sys
import evidence

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "sdk"))
from runtime_ops.desktop_surface import DesktopSurface


def read(pipe, replies):
    for line in pipe:
        replies.put(line.decode().strip())
    replies.put("closed")


def main():
    work = evidence.workspace()
    os.environ["CORIG_PROFILE"] = str(work / "browser")
    exe = ROOT / "build/host/Release/corig.exe"
    result = []
    for _ in range(2):
        with closing(DesktopSurface(exe, True, read)) as desktop:
            desktop.exchange(f"init {ROOT / 'web/controls.html'}", "ready")
            _, hwnd, visible, _, shows, activations = desktop.exchange("state", "state").split()
            assert visible == shows == activations == "0"
            desktop.exchange("palette choices=dark&theme=dark&mode=dark&locale=en&size=14", "painted")
            desktop.exchange("frame Surface|kind%3Dbutton%26name%3Dgo%26parent%3D-1%26label%3DGo||", "painted")
            result.append((os.getpid(), desktop.process.pid, int(hwnd)))
        assert desktop.process.returncode == 0 and not desktop.reader.is_alive()
    assert result[0][0] == result[1][0] and result[0][1] != result[1][1]
    print("PASS (worker, surface, hwnd):", result)


if __name__ == "__main__":
    main()
