"""让她看见真屏幕：在登录会话里截图（她自己的进程在会话 0，截出来是黑的）。"""

from __future__ import annotations

import subprocess
import time
from pathlib import Path

SHOT = Path(r"C:\bot\home\screens\desk.png")
TXT = Path(r"C:\bot\home\screens\desk.txt")

SCRIPT = r"""
Add-Type -AssemblyName System.Drawing
Add-Type -AssemblyName System.Windows.Forms
$b = [System.Windows.Forms.Screen]::PrimaryScreen.Bounds
$bmp = New-Object System.Drawing.Bitmap $b.Width, $b.Height
$g = [System.Drawing.Graphics]::FromImage($bmp)
$g.CopyFromScreen($b.X, $b.Y, 0, 0, $bmp.Size)
$bmp.Save("C:\bot\home\screens\desk.png", [System.Drawing.Imaging.ImageFormat]::Png)
$g.Dispose(); $bmp.Dispose()
"$($b.Width)x$($b.Height)" | Out-File "C:\bot\home\screens\desk.txt" -Encoding UTF8
"""


def grab() -> Path | None:
    ps1 = Path(r"C:\bot\shot_desk.ps1")
    ps1.write_text(SCRIPT, encoding="utf-8")
    old = SHOT.stat().st_mtime if SHOT.exists() else 0
    subprocess.run(["schtasks", "/run", "/tn", "CapProbe"], capture_output=True, timeout=60)
    for _ in range(20):
        time.sleep(0.8)
        if SHOT.exists() and SHOT.stat().st_mtime > old:
            return SHOT
    return SHOT if SHOT.exists() else None


if __name__ == "__main__":
    p = grab()
    print("截图:", p, "|", TXT.read_text(encoding="utf-8").strip() if TXT.exists() else "")
