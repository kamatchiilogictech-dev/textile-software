"""Roles & permissions module. Hook-up: roles.init_app(app, get_db)."""
import re
import click
from flask import Blueprint, abort, g, jsonify, redirect, render_template, request, session, url_for
from flask.cli import with_appcontext
from werkzeug.security import check_password_hash, generate_password_hash

bp = Blueprint("roles", __name__, url_prefix="/roles")
_get_db = None
_ready = False
ACTIONS = ("read", "add", "edit", "delete")
SUPER_ROLE = "super admin"  # role name (case-insensitive) that gets full access

MENU_ITEMS = {
    "dashboard": ("Dashboard", "Dashboard"),
    "purchase": ("Transactions", "Purchase Management"),
    "sales": ("Transactions", "Sales Management"),
    "fabrics": ("Production", "Fabric Management"),
    "yarns": ("Production", "Yarn Management"),
    "production": ("Production", "Production"),
    "design": ("Production", "Fabric Design Preview"),
    "dyeing": ("Production", "Dyeing Management"),
    "inventory": ("Master", "Inventory"),
    "categories": ("Master", "Category Management"),
    "supplier": ("Master", "Supplier Management"),
    "customers": ("Master", "Customer Management"),
    "employee": ("Master", "Employee Management"),
    "orders": ("Transactions", "Tailor Orders"),
    "expense": ("Transactions", "Expense Management"),
    "reports": ("Reports", "Reports"),
    "gallery": ("Reports", "Gallery"),
    "settings": ("Settings", "Settings"),
}

# key: (group, label, url)
MODULES = {
    "dashboard": ("Dashboard", "Dashboard", "/textile/dashboard"),
    "purchase": ("Transactions", "Purchase", "/textile/purchases"),
    "sales": ("Transactions", "Sales", "/textile/sales"),
    "orders": ("Transactions", "Tailor Orders", "/orders"),
    "expense": ("Transactions", "Expense", "/expense"),
    "fabrics": ("Production", "Fabric", "/textile/m/fabrics"),
    "yarns": ("Production", "Yarn", "/textile/m/yarns"),
    "production": ("Production", "Production", "/textile/m/production"),
    "dyeing": ("Production", "Dyeing", "/textile/m/dyeing"),
    "design": ("Production", "Design Preview", "/textile/design-preview"),
    "inventory": ("Master", "Inventory", "/inventory"),
    "categories": ("Master", "Category", "/categories"),
    "supplier": ("Master", "Supplier", "/vendors"),
    "customers": ("Master", "Customer", "/customers"),
    "employee": ("Master", "Employee", "/tailors"),
    "reports": ("Reports", "Reports", "/reports"),
    "gallery": ("Reports", "Gallery", "/gallery"),
    "settings": ("Settings", "Settings", "/settings"),
}
# endpoint prefix -> module
PREFIXES = {
    "home": "dashboard", "dashboard": "dashboard", "textile.dashboard": "dashboard",
    "textile.purchase": "purchase", "textile.sales": "sales", "textile.design": "design",
    "order": "orders", "measurement": "orders", "expense": "expense", "inventory": "inventory",
    "categories": "categories", "vendors": "supplier", "customer": "customers",
    "customers_lookup": "customers", "customers_lookup_id": "customers",
    "tailor": "employee", "get_staff_name": "employee", "api_staff": "employee",
    "report": "reports", "gallery": "gallery", "settings": "settings",
}
# any logged-in user may call these
FREE = {"static", "login", "logout", "branding_asset", "serve_font_file", "uploaded_image",
        "req_icon_image", "roles.no_access"}
API_ENDPOINTS = {
    "dashboard_chart_data", "customers_lookup", "customers_lookup_id",
    "get_staff_name", "order_detail_lines",
}
READ_ONLY = {"report_generate", "reports_export_excel", "orders_download",
             "gallery_download", "order_print_all_direct", "order_print_a4",
             "order_print_thermal", "order_print_customer", "order_print_all_download"}


def init_app(app, get_db):
    global _get_db
    _get_db = get_db
    app.register_blueprint(bp)
    app.before_request(guard)
    app.cli.add_command(create_superadmin)
    app.context_processor(lambda: {
        "hidden_rules": hidden_rules(),
        "role_can": role_can,
        "role_preview": g.get("role_preview_perms") is not None,
        "role_preview_name": g.get("role_preview_name"),
        "role_preview_id": g.get("role_preview_id"),
        "role_home_url": role_home_url,
        "menu_admin": g.get("menu_admin", False),
        "menu_visible": menu_visible,
    })


def query(sql, args=(), commit=False):
    conn = _get_db()
    try:
        cur = conn.execute(sql, args)
        if commit:
            conn.commit()
            return []
        return cur.fetchall()
    finally:
        conn.close()


def ensure_tables():
    global _ready
    if _ready:
        return
    for name, cols in (
        ("erp_roles", "id INT IDENTITY(1,1) PRIMARY KEY, name NVARCHAR(80) NOT NULL UNIQUE"),
        ("erp_role_perms", "role_id INT NOT NULL, module NVARCHAR(40) NOT NULL, can_read INT, "
                           "can_add INT, can_edit INT, can_delete INT"),
        ("erp_users", "id INT IDENTITY(1,1) PRIMARY KEY, username NVARCHAR(80) NOT NULL UNIQUE, "
                      "password_hash NVARCHAR(300) NOT NULL, role_id INT NOT NULL"),
    ):
        query(f"IF OBJECT_ID('{name}') IS NULL CREATE TABLE {name} ({cols})", commit=True)
    query(
        "IF OBJECT_ID('erp_user_menu_preferences') IS NULL "
        "CREATE TABLE erp_user_menu_preferences "
        "(id INT IDENTITY(1,1) PRIMARY KEY, user_id INT NOT NULL, "
        "menu_key NVARCHAR(40) NOT NULL, is_visible INT NOT NULL "
        "CONSTRAINT DF_erp_menu_visible DEFAULT (1), "
        "created_at DATETIME2 NOT NULL CONSTRAINT DF_erp_menu_created DEFAULT SYSUTCDATETIME(), "
        "updated_at DATETIME2 NOT NULL CONSTRAINT DF_erp_menu_updated DEFAULT SYSUTCDATETIME())",
        commit=True,
    )
    query(
        "IF NOT EXISTS (SELECT 1 FROM sys.indexes "
        "WHERE name='UX_erp_user_menu_preferences_user_key' "
        "AND object_id=OBJECT_ID('erp_user_menu_preferences')) "
        "CREATE UNIQUE INDEX UX_erp_user_menu_preferences_user_key "
        "ON erp_user_menu_preferences(user_id, menu_key)",
        commit=True,
    )
    _ready = True


def perms_of(role_id):
    rows = query("SELECT * FROM erp_role_perms WHERE role_id = ?", (role_id,))
    return {r["module"]: {a for a in ACTIONS if r["can_" + a]} for r in rows}


def menu_admin_identity():
    if not session.get("is_authenticated"):
        return None
    if not session.get("user_id"):
        return 0
    user = query(
        "SELECT r.name AS role_name FROM erp_users u "
        "JOIN erp_roles r ON r.id=u.role_id WHERE u.id=?",
        (session["user_id"],),
    )
    if not user:
        return None
    role_name = str(user[0]["role_name"] or "").strip().lower()
    if "super admin" in role_name or "admin" in role_name:
        return int(session["user_id"])
    return None


def is_super_user():
    """True for a staff user whose role is named 'Super Admin'."""
    if not session.get("is_authenticated") or not session.get("user_id"):
        return False
    rows = query(
        "SELECT r.name AS role_name FROM erp_users u "
        "JOIN erp_roles r ON r.id=u.role_id WHERE u.id=?",
        (session["user_id"],),
    )
    return bool(rows) and str(rows[0]["role_name"] or "").strip().lower() == SUPER_ROLE


def load_preview():
    """Load the 'preview as role' state into g (main admin and super admin only)."""
    preview_id = session.get("role_preview_id")
    if preview_id:
        role = query("SELECT id, name FROM erp_roles WHERE id = ?", (preview_id,))
        if role:
            g.role_preview_id = role[0]["id"]
            g.role_preview_name = role[0]["name"]
            g.role_preview_perms = perms_of(preview_id)
        else:
            session.pop("role_preview_id", None)


def menu_preferences(user_id):
    ensure_tables()
    rows = query(
        "SELECT menu_key, is_visible FROM erp_user_menu_preferences WHERE user_id=?",
        (user_id,),
    )
    saved = {str(r["menu_key"]): bool(r["is_visible"]) for r in rows}
    return {key: saved[key] if key in saved else True for key in MENU_ITEMS}


def menu_visible(module):
    if g.get("role_preview_perms") is not None:
        return True
    if not g.get("menu_admin", False):
        return True
    prefs = g.get("menu_preferences")
    if prefs is None:
        return True
    return prefs.get(module, True)


def module_of(endpoint):
    if endpoint.startswith("textile.master"):
        kind = (request.view_args or {}).get("kind")
        return kind if kind in MODULES else None
    return next((m for p, m in PREFIXES.items() if endpoint.startswith(p)), None)


def action_of(endpoint):
    name = endpoint.lower() + " " + request.form.get("action", "").lower()
    if endpoint in READ_ONLY or "print" in endpoint or "download" in endpoint:
        return "read"
    if "delete" in name or "cancel" in name:
        return "delete"
    if re.search(r"_new|_add|\badd|import", name):
        return "add"
    if "_edit" in name or request.method == "POST":
        return "edit"
    return "read"


def first_allowed(perms=None):
    if perms is None:
        perms = g.get("perms")
    if perms is None:
        return MODULES["dashboard"][2]
    for key, (_, _, url) in MODULES.items():
        if "read" in perms.get(key, ()):
            return url
    return None


def preview_home_url():
    preview_perms = g.get("role_preview_perms")
    if preview_perms is not None:
        return first_allowed(preview_perms) or url_for("roles.manage")
    return first_allowed() or url_for("roles.no_access")


def role_home_url():
    if g.get("role_preview_perms") is not None:
        return preview_home_url()
    if g.get("perms") is None:
        return MODULES["dashboard"][2]
    return first_allowed() or url_for("roles.no_access")


def deny_request():
    message = "You do not have permission to access this feature."
    if request.endpoint in API_ENDPOINTS or request.is_json or request.headers.get("X-Requested-With") == "XMLHttpRequest":
        return jsonify(error=message), 403
    abort(403, description=message)


def guard():
    endpoint = request.endpoint or ""
    g.perms = None  # None = full access (main admin or Super Admin)
    g.role_preview_perms = None
    g.role_preview_id = None
    g.role_preview_name = None
    g.menu_admin = False
    g.menu_preferences = None
    if endpoint == "login" and request.method == "POST":
        return staff_login()
    if not session.get("is_authenticated"):
        return None
    if not session.get("user_id"):
        ensure_tables()
        g.menu_admin = True
        g.menu_preferences = menu_preferences(0)
        load_preview()
        return None
    ensure_tables()
    user = query("SELECT role_id FROM erp_users WHERE id = ?", (session["user_id"],))
    if not user:
        session.clear()
        return redirect(url_for("login"))
    if is_super_user():
        g.perms = None  # full access, same as the main admin
        g.menu_admin = True
        g.menu_preferences = menu_preferences(int(session["user_id"]))
        load_preview()  # lets the super admin preview any role
        return None
    g.perms = perms_of(user[0]["role_id"])
    menu_identity = menu_admin_identity()
    if menu_identity is not None:
        g.menu_admin = True
        g.menu_preferences = menu_preferences(menu_identity)
    if endpoint in FREE:
        return None
    module = module_of(endpoint)
    allowed = g.perms.get(module, ()) if module else ()
    action = action_of(endpoint)
    if not any("read" in permissions for permissions in g.perms.values()):
        if endpoint in {"home", "dashboard", "textile.dashboard"} and request.method in {"GET", "HEAD"}:
            return redirect(url_for("roles.no_access"))
        return deny_request()
    if module == "dashboard" and endpoint not in API_ENDPOINTS and request.method in {"GET", "HEAD"}:
        if "read" not in allowed:
            target = first_allowed()
            if target:
                return redirect(target)
    if endpoint == "dashboard_chart_data" and any(
        "read" not in g.perms.get(required, ())
        for required in ("orders", "expense", "employee", "supplier", "categories")
    ):
        return deny_request()
    if module and "read" in allowed and action in allowed:
        return None
    return deny_request()


def staff_login():
    ensure_tables()
    username = request.form.get("username", "").strip()
    rows = query("SELECT * FROM erp_users WHERE username = ?", (username,))
    if not rows or not check_password_hash(rows[0]["password_hash"], request.form.get("password", "")):
        return None  # fall through to the existing admin login
    session.clear()
    session.update(is_authenticated=True, username=username, user_id=rows[0]["id"])
    role = query("SELECT name FROM erp_roles WHERE id = ?", (rows[0]["role_id"],))
    if role and str(role[0]["name"] or "").strip().lower() == SUPER_ROLE:
        return redirect(MODULES["dashboard"][2])
    g.perms = perms_of(rows[0]["role_id"])
    target = first_allowed()
    if not target:
        return redirect(url_for("roles.no_access"))
    return redirect(target)


def hidden_rules():
    """(url, action) pairs the UI should hide for this user."""
    perms = g.get("perms")
    if perms is None:
        return []
    rules = [["/roles", "read"]]
    for key, (_, _, url) in MODULES.items():
        allowed = perms.get(key, ())
        if "read" not in allowed:
            rules.append([url, "read"])
        rules += [[url, a] for a in ACTIONS[1:] if "read" not in allowed or a not in allowed]
    return rules


def role_can(module, action="read"):
    """Return whether the current session may read a module and perform an action."""
    perms = g.get("role_preview_perms")
    if perms is None:
        perms = g.get("perms")
    if perms is None:
        return True
    allowed = perms.get(module, ())
    return "read" in allowed and action in allowed


def submitted_flag(form, key):
    return any(value.strip().lower() in {"1", "true", "on", "yes"} for value in form.getlist(key))


@click.command("create-superadmin")
@click.argument("username")
@click.password_option()
@with_appcontext
def create_superadmin(username, password):
    """Create (or promote) a Super Admin user. Usage: flask create-superadmin <username>"""
    ensure_tables()
    if not query("SELECT id FROM erp_roles WHERE name = ?", ("Super Admin",)):
        query("INSERT INTO erp_roles (name) VALUES (?)", ("Super Admin",), True)
    role_id = query("SELECT id FROM erp_roles WHERE name = ?", ("Super Admin",))[0]["id"]
    if query("SELECT id FROM erp_users WHERE username = ?", (username,)):
        query("UPDATE erp_users SET role_id = ?, password_hash = ? WHERE username = ?",
              (role_id, generate_password_hash(password), username), True)
        print("Existing user updated to Super Admin")
    else:
        query("INSERT INTO erp_users (username, password_hash, role_id) VALUES (?,?,?)",
              (username, generate_password_hash(password), role_id), True)
        print("Super Admin created")


@bp.route("/no-access")
def no_access():
    return render_template("no_access.html")


@bp.route("/", methods=["GET", "POST"])
def manage():
    if not session.get("is_authenticated"):
        abort(403)
    ensure_tables()
    menu_identity = menu_admin_identity()
    # main admin (no user_id) and Super Admin both get full role management
    is_main_admin = not session.get("user_id") or is_super_user()
    if menu_identity is None and not is_main_admin:
        abort(403)
    role_values = request.form if request.method == "POST" else request.args
    role_id = role_values.get("role", type=int)
    msg = request.args.get("msg", "")
    if request.method == "POST":
        do, f = request.form.get("do"), request.form
        if do in {"save_menu", "reset_menu"}:
            menu_user_id = int(session["user_id"]) if session.get("user_id") else 0
            if do == "reset_menu":
                query(
                    "DELETE FROM erp_user_menu_preferences WHERE user_id=?",
                    (menu_user_id,),
                    True,
                )
                msg = "Your sidebar preferences have been saved successfully."
            else:
                expected = {
                    key: 1 if submitted_flag(f, "menu_" + key) else 0
                    for key in MENU_ITEMS
                }
                conn = _get_db()
                try:
                    for key, is_visible in expected.items():
                        conn.execute(
                            "MERGE erp_user_menu_preferences AS target "
                            "USING (SELECT ? AS user_id, ? AS menu_key, ? AS is_visible) AS source "
                            "ON target.user_id=source.user_id AND target.menu_key=source.menu_key "
                            "WHEN MATCHED THEN UPDATE SET is_visible=source.is_visible, "
                            "updated_at=SYSUTCDATETIME() "
                            "WHEN NOT MATCHED THEN INSERT "
                            "(user_id, menu_key, is_visible) "
                            "VALUES (source.user_id, source.menu_key, source.is_visible);",
                            (menu_user_id, key, is_visible),
                        )
                    rows = conn.execute(
                        "SELECT menu_key, is_visible "
                        "FROM erp_user_menu_preferences WHERE user_id=?",
                        (menu_user_id,),
                    ).fetchall()
                    actual = {str(r["menu_key"]): int(bool(r["is_visible"])) for r in rows}
                    if any(actual.get(key) != value for key, value in expected.items()):
                        raise RuntimeError("Saved menu preferences did not match the submitted values.")
                    conn.commit()
                    msg = "Your sidebar preferences have been saved successfully."
                except Exception:
                    conn.rollback()
                    msg = "Menu preferences could not be saved. Your previous sidebar configuration was retained."
                finally:
                    conn.close()
            return redirect(url_for("roles.manage", role=role_id, msg=msg))
        if not is_main_admin:
            abort(403)
        if do == "exit_preview":
            session.pop("role_preview_id", None)
            return redirect(url_for("roles.manage", role=role_id) if role_id else url_for("roles.manage"))
        if do == "preview":
            if not role_id or not query("SELECT id FROM erp_roles WHERE id = ?", (role_id,)):
                msg = "Select an existing role to preview."
            else:
                session["role_preview_id"] = role_id
                return redirect(url_for("roles.manage", role=role_id, msg="Previewing the selected role."))
        if do == "new_role":
            name = f.get("name", "").strip()
            if not name:
                msg = "Enter a role name."
            elif not query("SELECT id FROM erp_roles WHERE name = ?", (name,)):
                query("INSERT INTO erp_roles (name) VALUES (?)", (name,), True)
                role_id = query("SELECT id FROM erp_roles WHERE name = ?", (name,))[0]["id"]
                msg = "Role created. Select permissions and submit to save them."
            else:
                msg = "A role with that name already exists."
        elif do == "save" and role_id:
            if f.get("interface", "normal") != "normal":
                msg = "Permission saving is currently supported for Normal Textile only."
            elif not query("SELECT id FROM erp_roles WHERE id = ?", (role_id,)):
                msg = "The selected role no longer exists. Reload the page and select a role."
            else:
                expected = {}
                for key in MODULES:
                    flags = [int(submitted_flag(f, f"{key}:{action}")) for action in ACTIONS]
                    if not flags[0]:
                        flags[1:] = [0, 0, 0]
                    expected[key] = dict(zip(ACTIONS, flags))

                conn = _get_db()
                try:
                    conn.execute("DELETE FROM erp_role_perms WHERE role_id = ?", (role_id,))
                    for key, flags in expected.items():
                        conn.execute(
                            "INSERT INTO erp_role_perms "
                            "(role_id, module, can_read, can_add, can_edit, can_delete) "
                            "VALUES (?,?,?,?,?,?)",
                            (role_id, key, *(flags[action] for action in ACTIONS)),
                        )
                    rows = conn.execute(
                        "SELECT module, can_read, can_add, can_edit, can_delete "
                        "FROM erp_role_perms WHERE role_id = ?",
                        (role_id,),
                    ).fetchall()
                    actual = {
                        row["module"]: {
                            action: int(bool(row["can_" + action])) for action in ACTIONS
                        }
                        for row in rows
                    }
                    if len(rows) != len(MODULES) or actual != expected:
                        raise RuntimeError("Saved permissions did not match the submitted values.")
                    conn.commit()
                except Exception:
                    conn.rollback()
                    raise
                finally:
                    conn.close()
                msg = "Permissions saved and verified."
        elif do == "new_user" and role_id:
            name, password = f.get("username", "").strip(), f.get("password", "")
            if not query("SELECT id FROM erp_roles WHERE id = ?", (role_id,)):
                msg = "The selected role no longer exists. Reload the page and select a role."
            elif not name or not password:
                msg = "Enter both a username and password."
            elif not query("SELECT id FROM erp_users WHERE username = ?", (name,)):
                query("INSERT INTO erp_users (username, password_hash, role_id) VALUES (?,?,?)",
                      (name, generate_password_hash(password), role_id), True)
                msg = "User added."
            else:
                msg = "A user with that username already exists."
        elif do == "delete_user":
            user_id = f.get("user_id", type=int)
            if user_id and user_id == session.get("user_id"):
                msg = "You cannot remove your own account."
            elif role_id and user_id and query(
                "SELECT id FROM erp_users WHERE id = ? AND role_id = ?", (user_id, role_id)
            ):
                query("DELETE FROM erp_users WHERE id = ? AND role_id = ?", (user_id, role_id), True)
                msg = "User removed."
            else:
                msg = "That user is not assigned to the selected role."
        return redirect(url_for("roles.manage", role=role_id, msg=msg))
    roles = query("SELECT id, name FROM erp_roles ORDER BY name")
    role_id = role_id or (roles[0]["id"] if roles else None)
    menu_identity = menu_admin_identity()
    menu_prefs = menu_preferences(menu_identity) if menu_identity is not None else {}
    return render_template(
        "roles.html", roles=roles, role_id=role_id, msg=msg, modules=MODULES, actions=ACTIONS,
        perms=perms_of(role_id) if role_id and is_main_admin else {},
        users=query("SELECT id, username FROM erp_users WHERE role_id = ?", (role_id,)) if role_id and is_main_admin else [],
        menu_admin=True,
        is_main_admin=is_main_admin,
        menu_items=MENU_ITEMS,
        menu_prefs=menu_prefs)