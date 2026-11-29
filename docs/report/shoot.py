#!/usr/bin/env python3
"""Take real terminal screenshots for the report appendix.

Each capture opens an interactive Git Bash window (mintty) in the repository root, types the
commands at its ordinary prompt, live against the minikube cluster, and saves the window with
Win32 PrintWindow. Nothing is redrawn: the PNG is the window as it appeared.

    python docs/report/shoot.py              # all captures, in order
    python docs/report/shoot.py F3 D1 D2     # only some (prefix match on the label)

Output: docs/report/shots/<label>.png and a plain-text log <label>.log of the same session.
Long output (a full trace record, the trace tool) is saved to a file once and paged with
`fold | sed -n` so no screenshot is cropped; each page shows the command that printed it.
"""

from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import math
import os
import re
import subprocess
import sys
import time
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent / "shots"
WORK = OUT / "_work"                       # session scripts, logs, paged files (gitignored)
MINTTY = r"C:\Program Files\Git\usr\bin\mintty.exe"


def bpath(p: Path) -> str:
    """Windows path -> Git Bash path."""
    s = str(p.resolve()).replace("\\", "/")
    return "/" + s[0].lower() + s[2:]


W = "docs/report/shots/_work"            # relative to the repo root (works for bash and Windows python)
ASK = 'scripts/release_demo.sh ask "What minimum CGPA is required to avoid academic warning?"'
NEWEST_API = ("$(kubectl get pods -n rahbar -l app=api --sort-by=.metadata.creationTimestamp "
              "-o jsonpath='{.items[-1:].metadata.name}')")

# (label, title, commands, columns, rows)
CAPTURES: list[tuple[str, str, list[str], int, int]] = [
    ("A1", "A1 verification report for Batch B (pass/fail per check, with reasons)",
     ["kubectl exec -n rahbar datalake-shell -- ls /data/reports/ | tail -5",
      "kubectl exec -n rahbar datalake-shell -- cat /data/reports/20261127T003938Z/verification.md"],
     250, 76),
    ("A2", "A2 second ingestion run on an unchanged corpus: 0 chunks embedded",
     ["scripts/a2_demo.sh unchanged"], 200, 40),
    ("A2-counts", "A2 chunk count by document id (no orphans)",
     [f"scripts/a2_demo.sh counts > {W}/a2_counts.txt; wc -l {W}/a2_counts.txt"], 200, 30),
    ("B", "B evaluation summary, all three levels (baseline, two seeded runs)",
     ["cat eval/results/20261126T232355Z_baseline.md"], 200, 58),
    ("C-fail", "C2 release gate FAILING (bad candidate c60)",
     ["python eval/gate.py --candidate eval/results/20261127T001656Z_candidate-c60.json "
      "--baseline eval/results/baseline.json; echo \"exit status: $?\""], 170, 30),
    ("C-pass", "C2 release gate PASSING (released c250, live run after Batch B)",
     ["python eval/gate.py --candidate eval/results/20261127T010412Z_live.json "
      "--baseline eval/results/baseline.json; echo \"exit status: $?\""], 170, 30),
    ("F3-0-candidate", "F3 candidate: second Deployment with its own Service and collection",
     ["kubectl get deployment,service api-candidate -n rahbar",
      "kubectl describe deployment api-candidate -n rahbar | grep -A4 Environment:"], 200, 40),
    ("F4", "F4 metrics endpoint through kubectl port-forward",
     ["kubectl port-forward -n rahbar svc/api 8090:80 > /dev/null 2>&1 &", "sleep 4",
      f"curl -s localhost:8090/metrics > {W}/f4_metrics.txt; wc -l {W}/f4_metrics.txt; grep -c '^rahbar_' {W}/f4_metrics.txt", "kill %1"], 200, 40),
    ("F3-1-release", "F3 bad release (c60) rolled out with a rolling update, watched with rollout status",
     ["kubectl get deployment api -n rahbar -o jsonpath='{.spec.strategy}'; echo",
      "scripts/release_demo.sh release rahbar_v3_c60 v3-c60-bad"], 200, 50),
    ("F3-2-trace-bad", "F3 trace during the bad release (collection rahbar_v3_c60)",
     [ASK], 200, 58),
    ("F3-3-undo", "F3 kubectl rollout undo + kubectl rollout status",
     ["scripts/release_demo.sh undo"], 200, 45),
    ("F3-4-trace-after", "F3 trace after the undo: previous collection and embedding version",
     [ASK], 200, 58),
    ("D1", "D1 one full trace record (kubectl logs of an api pod, saved and paged)",
     [f"mkdir -p {W} && kubectl logs -n rahbar {NEWEST_API} --tail=200 | grep '\"kind\": \"trace\"' "
      f"| tail -1 | python -m json.tool > {W}/d1_trace.json && wc -l {W}/d1_trace.json"],
     230, 76),
    ("D2", "D2 trace tool rebuilding the exact context and prompt for a trace id",
     [f"TID=$(python -c \"import json;print(json.load(open('{W}/d1_trace.json'))['trace_id'])\"); echo trace_id=$TID",
      f"kubectl exec -n rahbar deploy/api -- python -m app.trace_tool $TID > {W}/d2_tool.txt; "
      f"echo \"exit status: $?\"; wc -l {W}/d2_tool.txt"],
     230, 76),
    ("E-before", "E2 coverage BEFORE adding the new golden questions (first 33 questions)",
     [f"mkdir -p {W} && head -33 eval/golden.jsonl > {W}/golden33.jsonl && wc -l {W}/golden33.jsonl",
      f"python eval/coverage.py --label before --golden {W}/golden33.jsonl --out-dir {W}/cov; "
      "echo \"exit status: $?\""], 200, 58),
    ("E-after", "E4 coverage AFTER adding 8 golden questions (41 questions)",
     ["wc -l eval/golden.jsonl",
      f"python eval/coverage.py --label after --out-dir {W}/cov; echo \"exit status: $?\""], 200, 58),
    ("F1", "F1 kubectl get all,pvc,configmap,cronjob,job in namespace rahbar",
     [f"kubectl get all,pvc,configmap,cronjob,job -n rahbar > {W}/f1_get_all.txt; echo \"exit status: $?\"; wc -l {W}/f1_get_all.txt"],
     250, 76),
    ("F2-ingest", "F2 logs of a completed ingestion Job (the only writer to Chroma)",
     [f"kubectl get job ingest-run -n rahbar; kubectl logs -n rahbar job/ingest-run > {W}/f2_ingest.txt; wc -l {W}/f2_ingest.txt"], 230, 76),
    ("F2-eval", "F2 logs of a completed evaluation Job (kubectl apply -f k8s/eval-job.yaml)",
     [f"kubectl get job eval -n rahbar; kubectl logs -n rahbar job/eval > {W}/f2_eval.txt; wc -l {W}/f2_eval.txt"], 230, 76),
    ("F2-configmap", "F2 gate result changes after a ConfigMap edit (same image, no rebuild)",
     ["kubectl get configmap rahbar-gate -n rahbar -o jsonpath='{.data.gate\\.yaml}' | grep citation",
      "kubectl patch configmap rahbar-gate -n rahbar --type merge -p \"$(kubectl get configmap rahbar-gate "
      "-n rahbar -o json | python -c \"import json,sys;d=json.load(sys.stdin)['data'];"
      "print(json.dumps({'data':{'gate.yaml':d['gate.yaml'].replace('min_citation_validity: 0.70',"
      "'min_citation_validity: 0.80')}}))\")\"",
      "scripts/k8s_job.sh k8s/jobs/gate-job.yaml",
      "kubectl patch configmap rahbar-gate -n rahbar --type merge -p \"$(kubectl get configmap rahbar-gate "
      "-n rahbar -o json | python -c \"import json,sys;d=json.load(sys.stdin)['data'];"
      "print(json.dumps({'data':{'gate.yaml':d['gate.yaml'].replace('min_citation_validity: 0.80',"
      "'min_citation_validity: 0.70')}}))\")\"",
      "scripts/k8s_job.sh k8s/jobs/gate-job.yaml"], 200, 76),
]
# Paged follow-ups: label -> (file in WORK, columns, rows per page)
PAGED = {"D1": ("d1_trace.json", 230, 76), "D2": ("d2_tool.txt", 230, 76),
         "F1": ("f1_get_all.txt", 250, 76),
         "A2-counts": ("a2_counts.txt", 200, 76), "F4": ("f4_metrics.txt", 200, 76),
         "F2-eval": ("f2_eval.txt", 230, 76), "F2-ingest": ("f2_ingest.txt", 230, 76)}

# ---------------------------------------------------------------- Win32 window capture
user32 = ctypes.windll.user32
gdi32 = ctypes.windll.gdi32
try:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
except Exception:
    user32.SetProcessDPIAware()


def find_window(pid: int) -> int:
    found: list[int] = []

    @ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
    def cb(hwnd, _):
        owner = wt.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
        if owner.value == pid and user32.IsWindowVisible(hwnd):
            found.append(hwnd)
        return True

    user32.EnumWindows(cb, 0)
    return found[0] if found else 0


def grab(hwnd: int) -> Image.Image:
    r = wt.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(r))
    w, h = r.right - r.left, r.bottom - r.top
    hdc = user32.GetWindowDC(hwnd)
    mdc = gdi32.CreateCompatibleDC(hdc)
    bmp = gdi32.CreateCompatibleBitmap(hdc, w, h)
    gdi32.SelectObject(mdc, bmp)
    user32.PrintWindow(hwnd, mdc, 2)           # PW_RENDERFULLCONTENT

    class BMI(ctypes.Structure):
        _fields_ = [("biSize", wt.DWORD), ("biWidth", wt.LONG), ("biHeight", wt.LONG),
                    ("biPlanes", wt.WORD), ("biBitCount", wt.WORD), ("biCompression", wt.DWORD),
                    ("biSizeImage", wt.DWORD), ("biXPelsPerMeter", wt.LONG),
                    ("biYPelsPerMeter", wt.LONG), ("biClrUsed", wt.DWORD), ("biClrImportant", wt.DWORD)]

    bmi = BMI(ctypes.sizeof(BMI), w, -h, 1, 32, 0, 0, 0, 0, 0, 0)
    buf = ctypes.create_string_buffer(w * h * 4)
    gdi32.GetDIBits(mdc, bmp, 0, h, buf, ctypes.byref(bmi), 0)
    gdi32.DeleteObject(bmp)
    gdi32.DeleteDC(mdc)
    user32.ReleaseDC(hwnd, hdc)
    return Image.frombuffer("RGB", (w, h), buf, "raw", "BGRX", 0, 1)


# ---------------------------------------------------------------- one terminal session
RC = """export MSYS_NO_PATHCONV=1 PYTHONIOENCODING=utf-8 HISTFILE=/dev/null
source /etc/profile.d/git-prompt.sh 2>/dev/null
cd '{root}'
__n=0
__tick() {{ echo $__n > '{tick}'; __n=$((__n+1)); }}
PROMPT_COMMAND=__tick
"""


def type_line(hwnd: int, text: str) -> None:
    """Type a command into the terminal window, one WM_CHAR per character, then Enter."""
    for ch in text + "\r":
        user32.PostMessageW(hwnd, 0x0102, ord(ch), 0)
        time.sleep(0.004)


def clean(raw: str) -> str:
    raw = re.sub(r"\x1b\][^\x07\x1b]*(\x07|\x1b\\)", "", raw)
    raw = re.sub(r"\x1b[\[(][0-9;?]*[A-Za-z]", "", raw)
    return raw.replace("\r", "").replace("\x07", "")


def session(label: str, title: str, cmds: list[str], cols: int, rows: int) -> Path:
    """Open an interactive Git Bash, type each command at its own prompt, capture the window."""
    WORK.mkdir(parents=True, exist_ok=True)
    tick, log, rc = WORK / f"{label}.tick", WORK / f"{label}.log", WORK / f"{label}.rc"
    for f in (tick, log):
        f.unlink(missing_ok=True)
    rc.write_text(RC.format(root=bpath(ROOT), tick=bpath(tick)), encoding="utf-8", newline="\n")
    font_h = 9 if (cols <= 200 and rows <= 58) else (8 if (cols <= 220 and rows <= 66) else 7)
    p = subprocess.Popen([MINTTY, "--nodaemon", "-p", "0,0", "-s", f"{cols},{rows}",
                          "-o", "Font=Consolas", "-o", f"FontHeight={font_h}",
                          "-o", "Scrollbar=none", "-o", "Padding=6", "-o", "BellType=0",
                          "-o", "BackgroundColour=12,12,12", "-o", "ForegroundColour=220,220,220",
                          "-o", "Locale=C", "-o", "Charset=UTF-8", "-l", bpath(log),
                          "-e", "/usr/bin/bash", "--rcfile", bpath(rc), "-i"],
                         env={**os.environ, "MSYSTEM": "MINGW64"})

    def wait(n: int) -> None:
        t0 = time.time()
        while not (tick.exists() and tick.read_text().strip() == str(n)):
            if p.poll() is not None or time.time() - t0 > 3 * 3600:
                raise RuntimeError(f"{label}: terminal exited or timed out")
            time.sleep(0.5)
        time.sleep(0.7)

    wait(0)
    hwnd = find_window(p.pid)
    if not hwnd:
        p.kill()
        raise RuntimeError(f"{label}: window not found")
    for i, c in enumerate(cmds, 1):
        type_line(hwnd, c)
        wait(i)
    time.sleep(1)
    img = grab(hwnd)
    OUT.mkdir(exist_ok=True)
    png = OUT / f"{label}.png"
    img.save(png)
    user32.PostMessageW(hwnd, 0x0010, 0, 0)   # WM_CLOSE
    time.sleep(0.5)
    if p.poll() is None:
        p.kill()
    text = clean(log.read_text(encoding="utf-8", errors="replace"))
    (OUT / f"{label}.txt").write_text(f"[{label}] {title}\n{text}", encoding="utf-8", newline="\n")
    used = sum(max(1, math.ceil(len(x) / cols)) for x in text.splitlines()) + 1
    flag = "  (check: may have scrolled; count is an upper bound)" if used > rows else ""
    print(f"{label}: {img.size[0]}x{img.size[1]}, {used}/{rows} rows{flag}", flush=True)
    return png


def main() -> int:
    want = sys.argv[1:]
    for label, title, cmds, cols, rows in CAPTURES:
        if want and not any(label.startswith(w) for w in want):
            continue
        for old in OUT.glob(f"{label}*.png"):
            old.unlink()
        if label in PAGED:
            session(label + "-0", title, cmds, cols, rows)
            fname, pc, pr = PAGED[label]
            f = WORK / fname
            n = sum(max(1, math.ceil(len(l) / pc)) for l in f.read_text(encoding="utf-8").splitlines())
            per = pr - 8
            pages = math.ceil(n / per)
            for i in range(pages):
                a, b = i * per + 1, (i + 1) * per
                session(f"{label}-{i + 1}", f"{title} - page {i + 1}/{pages}",
                        [f"fold -w {pc} {W}/{fname} | sed -n '{a},{b}p'"], pc, pr)
        else:
            session(label, title, cmds, cols, rows)
    return 0


if __name__ == "__main__":
    sys.exit(main())
