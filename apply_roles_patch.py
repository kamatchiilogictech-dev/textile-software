"""Run once from the project folder: python apply_roles_patch.py"""
import re, shutil

def patch(path, marker, pattern, addition, before=False):
    text = open(path, encoding="utf-8", newline="").read()
    if marker in text:
        return print("already patched:", path)
    nl = "\r\n" if "\r\n" in text else "\n"
    m = re.search(pattern, text)
    if not m:
        raise SystemExit(f"Anchor not found in {path}")
    add = addition.replace("\n", nl)
    pos = m.start() if before else m.end()
    shutil.copy(path, path + ".bak_before_roles")
    open(path, "w", encoding="utf-8", newline="").write(text[:pos] + add + text[pos:])
    print("patched:", path)

patch("app.py", "roles.init_app", r"(?m)^textile\.init_app\(app, get_db\)", "\nimport roles\nroles.init_app(app, get_db)")
patch("templates/base.html", "roles_guard.html", r"</body>", '{% include "roles_guard.html" %}\n', before=True)
patch("templates/settings.html", "roles.manage", r'data-tab="branding">Branding</button>',
      "\n    <button class=\"tab-chip\" type=\"button\" onclick=\"location.href='{{ url_for('roles.manage') }}'\">Roles</button>")
