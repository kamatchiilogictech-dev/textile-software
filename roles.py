"""Roles & permissions module. Hook-up: roles.init_app(app, get_db)."""
import re
from flask import Blueprint, abort, g, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

bp = Blueprint("roles", __name__, url_prefix="/roles")
_get_db = None
_ready = False
ACTIONS = ("read", "add", "edit", "delete")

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
}
# endpoint prefix -> module
PREFIXES = {
    "home": "dashboard", "dashboard": "dashboard", "textile.dashboard": "dashboard",
    "textile.purchase": "purchase", "textile.sales": "sales", "textile.design": "design",
    "order": "orders", "measurement": "orders", "expense": "expense", "inventory": "inventory",
    "categories": "categories", "vendors": "supplier", "customer": "customers",
    "tailor": "employee", "report": "reports", "gallery": "gallery",
}
# any logged-in user may call these
FREE = {"static", "login", "logout", "branding_asset", "serve_font_file", "uploaded_image",
        "req_icon_image", "customers_lookup", "customers_lookup_id", "get_staff_name"}
READ_ONLY = {"report_generate", "reports_export_excel", "orders_download",
             "gallery_download", "order_print_all_direct"}


def init_app(app, get_db):
    global _get_db
    _get_db = get_db
    app.register_blueprint(bp)
    app.before_request(guard)
    app.context_processor(lambda: {"hidden_rules": hidden_rules()})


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
    _ready = True


def perms_of(role_id):
    rows = query("SELECT * FROM erp_role_perms WHERE role_id = ?", (role_id,))
    return {r["module"]: {a for a in ACTIONS if r["can_" + a]} for r in rows}


def module_of(endpoint):
    if endpoint.startswith("textile.master"):
        return (request.view_args or {}).get("kind")
    return next((m for p, m in PREFIXES.items() if endpoint.startswith(p)), None)


def action_of(endpoint):
    name = endpoint + " " + request.form.get("action", "")
    if endpoint in READ_ONLY:
        return "read"
    if "delete" in name or "cancel" in name:
        return "delete"
    if re.search(r"_new|_add|\badd|import", name):
        return "add"
    if request.method == "POST" or "_edit" in name:
        return "edit"
    return "read"


def first_allowed():
    for key, (_, _, url) in MODULES.items():
        if "read" in g.perms.get(key, ()):
            return url
    return None


def guard():
    endpoint = request.endpoint or ""
    g.perms = None  # None = main admin (full access)
    if endpoint == "login" and request.method == "POST":
        return staff_login()
    if not session.get("is_authenticated") or not session.get("user_id"):
        return None
    ensure_tables()
    user = query("SELECT role_id FROM erp_users WHERE id = ?", (session["user_id"],))
    if not user:
        session.clear()
        return redirect(url_for("login"))
    g.perms = perms_of(user[0]["role_id"])
    if endpoint in FREE:
        return None
    module = module_of(endpoint)
    if module and action_of(endpoint) in g.perms.get(module, ()):
        return None
    if module == "dashboard" and first_allowed():
        return redirect(first_allowed())
    abort(403, "Indha feature-ku ungalukku access illa. Admin-a contact pannunga.")


def staff_login():
    ensure_tables()
    username = request.form.get("username", "").strip()
    rows = query("SELECT * FROM erp_users WHERE username = ?", (username,))
    if not rows or not check_password_hash(rows[0]["password_hash"], request.form.get("password", "")):
        return None  # fall through to the existing admin login
    session.clear()
    session.update(is_authenticated=True, username=username, user_id=rows[0]["id"])
    g.perms = perms_of(rows[0]["role_id"])
    target = first_allowed()
    if not target:
        session.clear()
        return render_template(
            "login.html",
            error="This user's role has no permissions yet. Ask the admin to tick features for the role in Roles and press Submit.",
            next_url=url_for("dashboard"),
        )
    return redirect(target)


def hidden_rules():
    """(url, action) pairs the UI should hide for this user."""
    perms = g.get("perms")
    if perms is None:
        return []
    rules = [["/settings", "read"], ["/roles", "read"]]
    for key, (_, _, url) in MODULES.items():
        rules += [[url, a] for a in ACTIONS if a not in perms.get(key, ())]
    return rules


@bp.route("/", methods=["GET", "POST"])
def manage():
    if session.get("user_id"):
        abort(403)  # only the main admin
    ensure_tables()
    role_id = request.values.get("role", type=int)
    msg = request.args.get("msg", "")
    if request.method == "POST":
        do, f = request.form.get("do"), request.form
        if do == "new_role":
            name = f.get("name", "").strip()
            if name and not query("SELECT id FROM erp_roles WHERE name = ?", (name,)):
                query("INSERT INTO erp_roles (name) VALUES (?)", (name,), True)
                role_id = query("SELECT id FROM erp_roles WHERE name = ?", (name,))[0]["id"]
                msg = "Role created. Features select panni Submit pannunga."
            else:
                msg = "Role name kaali-a irukku, illa already irukku."
        elif do == "save" and role_id:
            query("DELETE FROM erp_role_perms WHERE role_id = ?", (role_id,), True)
            for key in MODULES:
                flags = [int(f"{key}:{a}" in f) for a in ACTIONS]
                if any(flags):
                    flags[0] = 1  # add/edit/delete needs read
                    query("INSERT INTO erp_role_perms VALUES (?,?,?,?,?,?)", (role_id, key, *flags), True)
            msg = "Permissions saved."
        elif do == "new_user" and role_id:
            name, password = f.get("username", "").strip(), f.get("password", "")
            if name and password and not query("SELECT id FROM erp_users WHERE username = ?", (name,)):
                query("INSERT INTO erp_users (username, password_hash, role_id) VALUES (?,?,?)",
                      (name, generate_password_hash(password), role_id), True)
                msg = "User added."
            else:
                msg = "Username/password check pannunga (duplicate aaga koodadhu)."
        elif do == "delete_user":
            query("DELETE FROM erp_users WHERE id = ?", (f.get("user_id"),), True)
            msg = "User removed."
        return redirect(url_for("roles.manage", role=role_id, msg=msg))
    roles = query("SELECT id, name FROM erp_roles ORDER BY name")
    role_id = role_id or (roles[0]["id"] if roles else None)
    return render_template(
        "roles.html", roles=roles, role_id=role_id, msg=msg, modules=MODULES, actions=ACTIONS,
        perms=perms_of(role_id) if role_id else {},
        users=query("SELECT id, username FROM erp_users WHERE role_id = ?", (role_id,)) if role_id else [])