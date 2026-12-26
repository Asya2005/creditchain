"""Знімає «екрани терміналу»: запускає РЕАЛЬНІ команди проєкту й малює їхній вивід як вікно PowerShell.
   python tools/make_term_screens.py   -> docs/screens/term-*.png
(Потрібні: Node.js, залежності npm, Slither у PATH.)"""
import os
import re
import subprocess
import sys

sys.stdout.reconfigure(encoding="utf-8")
from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "docs", "screens")
os.makedirs(OUT, exist_ok=True)
os.chdir(ROOT)
ENV = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUTF8="1", NO_COLOR="1", FORCE_COLOR="0")
FONT = ImageFont.truetype(r"C:\Windows\Fonts\consola.ttf", 20)
BOLD = ImageFont.truetype(r"C:\Windows\Fonts\consolab.ttf", 20)
UI = ImageFont.truetype(r"C:\Windows\Fonts\segoeui.ttf", 17)
W_CHARS = 120
LH = 27
ANSI = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")


def run(cmd):
    r = subprocess.run(cmd, shell=True, capture_output=True, text=True, encoding="utf-8", errors="replace", env=ENV, cwd=ROOT)
    text = ANSI.sub("", (r.stdout or "") + (r.stderr or ""))
    lines = [l for l in text.splitlines() if "injected env" not in l]
    return lines


def wrap(lines):
    out = []
    for ln in lines:
        ln = ln.rstrip("\r\n").replace("\t", "    ")
        if not ln:
            out.append("")
        while ln:
            out.append(ln[:W_CHARS])
            ln = ln[W_CHARS:]
            if ln:
                ln = "  " + ln
    return out


def color(line):
    l = line.lower()
    if "√" in line or "passing" in l or "0 result(s)" in l or "компільовано" in l or "compiled" in l:
        return (120, 220, 120)
    if "failing" in l or "error" in l or "✖" in line:
        return (240, 100, 100)
    if line.startswith("Detector:") or "high" in l and "detector" in l:
        return (255, 190, 90)
    if line.startswith("-") or line.startswith("=") or line.startswith("File ") or line.startswith("All files"):
        return (110, 190, 255)
    return (215, 215, 215)


def render(name, command, lines, title="Windows PowerShell"):
    body = wrap([f"PS C:\\creditchain> {command}", ""] + lines)
    h = 40 + LH * len(body) + 24
    w = 24 + int(FONT.getlength("M") * W_CHARS) + 24
    img = Image.new("RGB", (w, h), (30, 30, 34))
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, w, 36], fill=(52, 52, 58))
    for i, c in enumerate([(255, 95, 86), (255, 189, 46), (39, 201, 63)]):
        d.ellipse([14 + i * 22, 11, 26 + i * 22, 23], fill=c)
    d.text((100, 7), title, font=UI, fill=(200, 200, 200))
    y = 48
    for i, ln in enumerate(body):
        d.text((14, y), ln, font=BOLD if i == 0 else FONT, fill=(255, 224, 130) if i == 0 else color(ln))
        y += LH
    img.save(os.path.join(OUT, name + ".png"))
    print("збережено", name, len(body), "рядків")


def read(path):
    raw = open(os.path.join(ROOT, path), "rb").read()
    # Tee-Object у Windows PowerShell 5.1 пише UTF-16 (з BOM), звіт газу - UTF-8
    enc = "utf-16" if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8-sig"
    return raw.decode(enc, errors="replace").splitlines()


def clean_slither(lines):
    # прибираємо службові рядки PowerShell (NativeCommandError) і повідомлення hardhat clean/compile
    drop = ("'npx hardhat", "slither :", "At line", "+", "INFO:Detectors:", "CategoryInfo", "FullyQualifiedErrorId")
    body = [l for l in lines if l.strip() and not l.strip().startswith(drop)]
    return body


if __name__ == "__main__":
    t = [l for l in run("npx hardhat test") if l.strip()]
    cuts = [0]
    for target in (len(t) // 3, 2 * len(t) // 3):
        cuts.append(next(i for i in range(target, len(t)) if not t[i].startswith("    ")))
    cuts.append(len(t))
    for k in range(3):
        render(f"term-tests-{k+1}", "npx hardhat test" + ("" if k == 0 else f"  (продовження {k})"), t[cuts[k]:cuts[k + 1]])

    cov = [l for l in run("npx hardhat coverage") if l.strip()]
    start = next(i for i, l in enumerate(cov) if l.startswith("----") and "|" in l)
    render("term-coverage", "npx hardhat coverage", cov[start - 1 : start + 14])

    render("term-slither-before", "slither .   (до виправлень і пояснень)", clean_slither(read("docs/slither-before.txt")))
    sl = run('slither . --filter-paths "node_modules|contracts/test"')
    render("term-slither-after", "slither .   (після)", [l for l in sl if l.strip() and "npx hardhat" not in l][-6:])

    gr = read("docs/gas-report.txt")
    render("term-gas-report", "REPORT_GAS=true npx hardhat test   (hardhat-gas-reporter)", gr[:44])
    b0, b1 = read("docs/gas-bench-before.txt"), read("docs/gas-bench-after.txt")
    render("term-bench", "npx hardhat run bench/gas.js   (до -> після)", ["ДО оптимізацій (v1):"] + [l for l in b0 if "deploy" in l or "(" in l or "СЦЕН" in l or l.split()[0] in ("registerVersion", "fund", "repay", "cancel", "markDefault", "pause", "replaceOracle", "submitScoreSigned")][:18] + ["", "ПІСЛЯ оптимізацій (v2):"] + [l for l in b1 if l.strip()][:18])
    render("term-deploy-local", "npx hardhat run scripts/deploy.js --network localhost", read("docs/deploy-localhost-output.txt")[:9])
    render("term-scenario", "npx hardhat run scripts/scenario.js --network localhost  (сценарій із заглушкою оракула)", read("docs/scenario-output.txt"))
    render("term-integrity", "npx hardhat test test/integration_security.test.js --grep \"Цілісність\"", [l for l in run('npx hardhat test test/integration_security.test.js --grep "Цілісність"') if l.strip()])
    render("term-api-tests", "python -m pytest api/tests oracle/tests -q", [l for l in run("python -m pytest api/tests oracle/tests -q -p no:warnings") if l.strip()][-8:])
