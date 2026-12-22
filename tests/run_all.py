"""All checks at once: .venv\\Scripts\\python.exe tests\\run_all.py  [--no-net]

Each scenario is a separate process (with its own QApplication). Nothing is saved to the user's
settings (demo/readonly). Widget windows appear on the screen for a few seconds and the cursor
moves, which is expected. At the end the default look is compared with the reference image.
"""
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
PY = sys.executable
SCENARIOS = ["test_layers.py", "test_edit_bounds.py", "test_screens.py", "test_styles.py", "test_battery.py",
             "test_i18n.py"]
if "--no-net" not in sys.argv:
    SCENARIOS.append("test_lyrics_net.py")

env = dict(os.environ, PYTHONIOENCODING="utf-8")
failed = []
for name in SCENARIOS:
    r = subprocess.run([PY, os.path.join(HERE, name)], cwd=HERE, env=env, capture_output=True, timeout=300)
    out = r.stdout.decode("utf-8", "replace")
    total = [ln for ln in out.splitlines() if ln.startswith("TOTAL")]
    bad = [ln for ln in out.splitlines() if ln.startswith("FAIL")]
    print(f"{name:24} {total[-1] if total else 'did not finish'}")
    for ln in bad:
        print("    " + ln)
    if r.returncode != 0:
        failed.append(name)
        if not total:
            print(r.stderr.decode("utf-8", "replace")[-1500:])

shot = os.path.join(tempfile.mkdtemp(), "player.png")
subprocess.run([PY, os.path.join(ROOT, "widget.py"), "--demo", "--size", "1.25", "--screenshot", shot], env=env)
r = subprocess.run([PY, os.path.join(ROOT, "tools", "pixel_compare.py"),
                    os.path.join(HERE, "reference", "player_demo.png"), shot], env=env, capture_output=True)
print(f"{'default look':24} {r.stdout.decode('utf-8', 'replace').strip()}")
if r.returncode != 0:
    failed.append("default look")
print("\nALL PASSED" if not failed else f"\nFAILED: {', '.join(failed)}")
sys.exit(1 if failed else 0)
