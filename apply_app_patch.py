"""
One-time patcher: wires the Textile module into your existing app.py.

Usage (run from the folder that contains app.py and textile.py):
    python apply_app_patch.py            # patches ./app.py  (backup: app.py.bak_before_textile)
    python apply_app_patch.py path\to\app.py

It makes exactly two small edits and is safe to run twice:
  1. registers the blueprint just before the `if __name__ == "__main__":` startup block
  2. makes the old Tailor `dashboard()` view redirect to the new Textile dashboard
     (so "/", "/dashboard" and the post-login redirect all land on the Textile dashboard)
"""
import shutil, sys

path = sys.argv[1] if len(sys.argv) > 1 else "app.py"
src = open(path, encoding="utf-8").read()

REG_MARK = "textile.init_app(app, get_db)"
ANCHOR = "load_dotenv()  # ensure .env is loaded before reading vars"
DASH_SIG = '@app.route("/dashboard")\ndef dashboard():\n'
DASH_NEW = DASH_SIG + '    return redirect(url_for("textile.dashboard"))  # Textile dashboard replaces the Tailor one\n'

changed = False
if REG_MARK not in src:
    if ANCHOR not in src:
        sys.exit("Could not find the startup anchor line in app.py - see README for the manual edit.")
    src = src.replace(ANCHOR, "# ---- Textile module ----\nimport textile\n" + REG_MARK + "\n\n" + ANCHOR, 1)
    changed = True
if 'url_for("textile.dashboard"))  # Textile dashboard' not in src:
    if DASH_SIG not in src:
        sys.exit("Could not find def dashboard() in app.py - see README for the manual edit.")
    src = src.replace(DASH_SIG, DASH_NEW, 1)
    changed = True

if changed:
    shutil.copyfile(path, path + ".bak_before_textile")
    open(path, "w", encoding="utf-8").write(src)
    print("app.py patched. Backup saved as", path + ".bak_before_textile")
else:
    print("app.py already patched - nothing to do.")
