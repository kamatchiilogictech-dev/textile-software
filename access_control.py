"""Role, workspace, and audit support for the ERP."""

from __future__ import annotations

import hashlib
import json
import secrets
from datetime import datetime
from urllib.parse import urlsplit

from flask import Blueprint, abort, g, jsonify, redirect, render_template, request, session, url_for
from werkzeug.exceptions import HTTPException
from werkzeug.security import check_password_hash, generate_password_hash

bp = Blueprint("access_control", __name__, url_prefix="/admin/access")


@bp.errorhandler(HTTPException)
def handle_access_error(error):
    return jsonify({"message": error.description}), error.code

WORKSPACES = {
    "textile": "Textile Manufacturing",
    "showroom": "Textile Showroom",
}


MODULES = {
    "textile": {
        "dashboard": ("Dashboard", ["dashboard"]),
        "purchase": ("Purchase", ["purchase_orders", "suppliers"]),
        "yarn": ("Yarn", ["yarn_master", "yarn_stock"]),
        "fabric": ("Fabric", ["fabric_master", "design_preview"]),
        "production": ("Production", ["production_orders"]),
        "dyeing": ("Dyeing", ["dyeing_orders"]),
        "quality": ("Quality", ["inspections"]),
        "inventory": ("Inventory", ["stock", "stock_adjustments"]),
        "warehouse": ("Warehouse", ["warehouses"]),
        "sales": ("Sales", ["sales_orders"]),
        "pos": ("POS", ["terminal", "discounts"]),
        "customers": ("Customers", ["customer_records"]),
        "finance": ("Finance", ["expenses", "payments"]),
        "hr": ("HR", ["employees", "attendance"]),
        "payroll": ("Payroll", ["payroll_records"]),
        "reports": ("Reports", ["business_reports"]),
    },
    "showroom": {
        "dashboard": ("Dashboard", ["dashboard"]),
        "purchase": ("Purchase", ["purchase_orders", "suppliers"]),
        "sales": ("Sales", ["tailoring_orders", "categories"]),
        "pos": ("POS", ["terminal", "discounts"]),
        "customers": ("Customers", ["customer_records"]),
        "inventory": ("Inventory", ["stock", "stock_adjustments", "gallery"]),
        "warehouse": ("Warehouse", ["warehouses"]),
        "finance": ("Finance", ["expenses", "payments"]),
        "hr": ("HR", ["employees", "attendance"]),
        "payroll": ("Payroll", ["payroll_records"]),
        "reports": ("Reports", ["business_reports"]),
    },
}

ROLE_TABS = ("General", "Mobile App Roles", "POS Roles", "Dashboard Roles", "Reports for Users")
SENSITIVE_MODULES = {"purchase", "pos", "inventory", "finance", "payroll"}
MUTATING_ACTIONS = {"add", "edit", "delete"}

_get_db = None
_schema_ready = False


def _db():
    if _get_db is None:
        raise RuntimeError("Access control has not been initialized.")
    return _get_db()


def _audit(conn, event: str, details: dict | None = None, user_id=None) -> None:
    conn.execute(
        "INSERT INTO erp_access_audit (user_id, username, event, details_json, created_at) "
        "VALUES (?, ?, ?, ?, ?)",
        (
            user_id or session.get("access_user_id"),
            session.get("username", "system"),
            event,
            json.dumps(details or {}, ensure_ascii=True, sort_keys=True),
            datetime.now(),
        ),
    )


def ensure_schema() -> None:
    global _schema_ready
    if _schema_ready:
        return
    conn = _db()
    statements = [
        """IF OBJECT_ID(N'erp_access_groups', N'U') IS NULL
        CREATE TABLE erp_access_groups (
          id INT IDENTITY(1,1) PRIMARY KEY,
          name NVARCHAR(120) NOT NULL UNIQUE,
          description NVARCHAR(500) NULL,
          created_at DATETIME2 NOT NULL DEFAULT SYSUTCDATETIME()
        )""",
        """IF OBJECT_ID(N'erp_access_users', N'U') IS NULL
        CREATE TABLE erp_access_users (
          id INT IDENTITY(1,1) PRIMARY KEY,
          username NVARCHAR(120) NOT NULL UNIQUE,
          display_name NVARCHAR(200) NOT NULL,
          password_hash NVARCHAR(255) NOT NULL,
          group_id INT NULL,
          is_active BIT NOT NULL DEFAULT 1,
          created_at DATETIME2 NOT NULL DEFAULT SYSUTCDATETIME(),
          updated_at DATETIME2 NOT NULL DEFAULT SYSUTCDATETIME()
        )""",
        """IF OBJECT_ID(N'erp_access_roles', N'U') IS NULL
        CREATE TABLE erp_access_roles (
          id INT IDENTITY(1,1) PRIMARY KEY,
          name NVARCHAR(160) NOT NULL,
          workspace NVARCHAR(30) NOT NULL,
          role_type NVARCHAR(40) NOT NULL DEFAULT 'General',
          description NVARCHAR(500) NULL,
          template_key NVARCHAR(80) NULL,
          created_at DATETIME2 NOT NULL DEFAULT SYSUTCDATETIME(),
          CONSTRAINT uq_erp_access_role UNIQUE(name, workspace, role_type)
        )""",
        """IF OBJECT_ID(N'erp_access_user_roles', N'U') IS NULL
        CREATE TABLE erp_access_user_roles (
          user_id INT NOT NULL,
          role_id INT NOT NULL,
          PRIMARY KEY(user_id, role_id)
        )""",
        """IF OBJECT_ID(N'erp_access_user_workspaces', N'U') IS NULL
        CREATE TABLE erp_access_user_workspaces (
          user_id INT NOT NULL,
          workspace NVARCHAR(30) NOT NULL,
          PRIMARY KEY(user_id, workspace)
        )""",
        """IF OBJECT_ID(N'erp_access_permissions', N'U') IS NULL
        CREATE TABLE erp_access_permissions (
          id INT IDENTITY(1,1) PRIMARY KEY,
          role_id INT NOT NULL,
          module_key NVARCHAR(50) NOT NULL,
          screen_key NVARCHAR(80) NOT NULL,
          can_read BIT NOT NULL DEFAULT 0,
          can_edit BIT NOT NULL DEFAULT 0,
          can_add BIT NOT NULL DEFAULT 0,
          can_delete BIT NOT NULL DEFAULT 0,
          requires_approval BIT NOT NULL DEFAULT 0,
          can_approve BIT NOT NULL DEFAULT 0,
          CONSTRAINT uq_erp_access_permission UNIQUE(role_id, module_key, screen_key)
        )""",
        """IF OBJECT_ID(N'erp_access_branches', N'U') IS NULL
        CREATE TABLE erp_access_branches (
          id INT IDENTITY(1,1) PRIMARY KEY,
          name NVARCHAR(160) NOT NULL UNIQUE,
          is_active BIT NOT NULL DEFAULT 1,
          created_at DATETIME2 NOT NULL DEFAULT SYSUTCDATETIME()
        )""",
        """IF OBJECT_ID(N'erp_access_warehouses', N'U') IS NULL
        CREATE TABLE erp_access_warehouses (
          id INT IDENTITY(1,1) PRIMARY KEY,
          branch_id INT NOT NULL,
          name NVARCHAR(160) NOT NULL,
          is_active BIT NOT NULL DEFAULT 1,
          CONSTRAINT uq_erp_access_warehouse UNIQUE(branch_id, name)
        )""",
        """IF OBJECT_ID(N'erp_access_user_scopes', N'U') IS NULL
        CREATE TABLE erp_access_user_scopes (
          id INT IDENTITY(1,1) PRIMARY KEY,
          user_id INT NOT NULL,
          branch_id INT NOT NULL,
          warehouse_id INT NULL,
          CONSTRAINT uq_erp_access_scope UNIQUE(user_id, branch_id, warehouse_id)
        )""",
        """IF OBJECT_ID(N'erp_access_approvals', N'U') IS NULL
        CREATE TABLE erp_access_approvals (
          id INT IDENTITY(1,1) PRIMARY KEY,
          requester_id INT NOT NULL,
          workspace NVARCHAR(30) NOT NULL,
          module_key NVARCHAR(50) NOT NULL,
          action_key NVARCHAR(20) NOT NULL,
          endpoint NVARCHAR(200) NOT NULL,
          request_hash NVARCHAR(64) NOT NULL,
          request_json NVARCHAR(MAX) NOT NULL,
          status NVARCHAR(20) NOT NULL DEFAULT 'Pending',
          approver_id INT NULL,
          decision_note NVARCHAR(500) NULL,
          created_at DATETIME2 NOT NULL DEFAULT SYSUTCDATETIME(),
          decided_at DATETIME2 NULL
        )""",
        """IF OBJECT_ID(N'erp_access_audit', N'U') IS NULL
        CREATE TABLE erp_access_audit (
          id BIGINT IDENTITY(1,1) PRIMARY KEY,
          user_id INT NULL,
          username NVARCHAR(120) NOT NULL,
          event NVARCHAR(100) NOT NULL,
          details_json NVARCHAR(MAX) NOT NULL DEFAULT '{}',
          created_at DATETIME2 NOT NULL DEFAULT SYSUTCDATETIME()
        )""",
    ]
    try:
        for statement in statements:
            conn.execute(statement)
        conn.execute(
            "IF NOT EXISTS (SELECT 1 FROM erp_access_groups WHERE name = ?) "
            "INSERT INTO erp_access_groups (name, description) VALUES (?, ?)",
            ("Administrators", "Administrators", "Full system administrators"),
        )
        conn.execute(
            "IF NOT EXISTS (SELECT 1 FROM erp_access_groups WHERE name = ?) "
            "INSERT INTO erp_access_groups (name, description) VALUES (?, ?)",
            ("Manufacturing Team", "Manufacturing Team", "Textile manufacturing users"),
        )
        conn.execute(
            "IF NOT EXISTS (SELECT 1 FROM erp_access_groups WHERE name = ?) "
            "INSERT INTO erp_access_groups (name, description) VALUES (?, ?)",
            ("Showroom Team", "Showroom Team", "Textile showroom users"),
        )
        _merge_misnamed_seed_groups(conn)
        conn.execute(
            "IF NOT EXISTS (SELECT 1 FROM erp_access_branches WHERE name = ?) "
            "INSERT INTO erp_access_branches (name) VALUES (?)",
            ("Main Branch", "Main Branch"),
        )
        branch = conn.execute(
            "SELECT id FROM erp_access_branches WHERE name = ?", ("Main Branch",)
        ).fetchone()
        if branch:
            conn.execute(
                "IF NOT EXISTS (SELECT 1 FROM erp_access_warehouses WHERE branch_id = ? AND name = ?) "
                "INSERT INTO erp_access_warehouses (branch_id, name) VALUES (?, ?)",
                (branch["id"], "Main Warehouse", branch["id"], "Main Warehouse"),
            )
        _seed_role_templates(conn)
        conn.commit()
        _schema_ready = True
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _merge_misnamed_seed_groups(conn) -> None:
    legacy_groups = (
        ("Full system administrators", "Administrators", "Administrators"),
        ("Textile manufacturing users", "Manufacturing Team", "Manufacturing Team"),
        ("Textile showroom users", "Showroom Team", "Showroom Team"),
    )
    for old_name, old_description, target_name in legacy_groups:
        old_group = conn.execute(
            "SELECT id FROM erp_access_groups WHERE name = ? AND description = ?",
            (old_name, old_description),
        ).fetchone()
        target_group = conn.execute(
            "SELECT id FROM erp_access_groups WHERE name = ?", (target_name,)
        ).fetchone()
        if not old_group or not target_group:
            continue
        conn.execute(
            "UPDATE erp_access_users SET group_id = ? WHERE group_id = ?",
            (target_group["id"], old_group["id"]),
        )
        conn.execute(
            "DELETE FROM erp_access_groups WHERE id = ? AND NOT EXISTS "
            "(SELECT 1 FROM erp_access_users WHERE group_id = ?)",
            (old_group["id"], old_group["id"]),
        )


def _seed_role_templates(conn) -> None:
    for workspace, modules in MODULES.items():
        for module_key, (module_label, screens) in modules.items():
            for suffix, role_type in (("Manager", "General"), ("Staff", "General")):
                role_name = f"{module_label} {suffix}"
                role = conn.execute(
                    "SELECT id FROM erp_access_roles WHERE name = ? AND workspace = ? AND role_type = ?",
                    (role_name, workspace, role_type),
                ).fetchone()
                if role:
                    continue
                conn.execute(
                    "INSERT INTO erp_access_roles (name, workspace, role_type, description, template_key) "
                    "VALUES (?, ?, ?, ?, ?)",
                    (role_name, workspace, role_type, f"Starter {suffix.lower()} permissions for {module_label}.", module_key),
                )
                role = conn.execute(
                    "SELECT id FROM erp_access_roles WHERE name = ? AND workspace = ? AND role_type = ?",
                    (role_name, workspace, role_type),
                ).fetchone()
                if not role:
                    continue
                manager = suffix == "Manager"
                for screen in screens:
                    conn.execute(
                        "INSERT INTO erp_access_permissions "
                        "(role_id, module_key, screen_key, can_read, can_edit, can_add, can_delete, requires_approval) "
                        "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                        (role["id"], module_key, screen, 1, int(manager), int(manager), int(manager), int(module_key in SENSITIVE_MODULES)),
                    )


def authenticate_user(username: str, password: str):
    ensure_schema()
    conn = _db()
    try:
        user = conn.execute(
            "SELECT id, username, display_name, password_hash, group_id, is_active "
            "FROM erp_access_users WHERE username = ?",
            (username,),
        ).fetchone()
        if not user or not user["is_active"] or not check_password_hash(user["password_hash"], password):
            return None
        user["workspaces"] = sorted(_user_workspace_keys(conn, user["id"]))
        return user
    finally:
        conn.close()


def _workspace_modules(workspace: str) -> dict:
    return MODULES.get(workspace, {})


def _positive_id(value, label: str) -> int:
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        abort(400, description=f"Invalid {label}.")
    if parsed < 1:
        abort(400, description=f"Invalid {label}.")
    return parsed


def _request_access():
    endpoint = request.endpoint or ""
    path = request.path
    args = request.view_args or {}
    if endpoint.startswith("access_control."):
        return ("shared", "access", "edit" if request.method == "POST" else "read")
    if endpoint in {"login", "logout", "static", "fonts", "branding_asset", "uploaded_image", "req_icon_image"}:
        return None

    workspace = "textile" if endpoint.startswith("textile.") else "showroom"
    module = None
    screen = None
    if workspace == "textile":
        if endpoint == "textile.dashboard":
            module, screen = "dashboard", "dashboard"
        elif endpoint.startswith("textile.purchase"):
            module, screen = "purchase", "purchase_orders"
        elif endpoint.startswith("textile.sales"):
            module, screen = "sales", "sales_orders"
        elif endpoint.startswith("textile.master"):
            kind = (args.get("kind") or request.args.get("kind") or "").lower()
            module, screen = {
                "fabrics": ("fabric", "fabric_master"),
                "yarns": ("yarn", "yarn_master"),
                "production": ("production", "production_orders"),
                "dyeing": ("dyeing", "dyeing_orders"),
            }.get(kind, (None, None))
        elif endpoint == "textile.design_preview":
            module, screen = "fabric", "design_preview"
        elif endpoint == "textile.seed_demo":
            module, screen = "admin", "seed_demo"
    else:
        if endpoint in {"home", "dashboard", "dashboard_chart_data"}:
            module, screen = "dashboard", "dashboard"
        elif path.startswith("/orders") or path.startswith("/categories") or path.startswith("/measurements"):
            module, screen = "sales", "tailoring_orders" if not path.startswith("/categories") else "categories"
        elif path.startswith("/customers"):
            module, screen = "customers", "customer_records"
        elif path.startswith("/inventory") or path.startswith("/gallery"):
            module, screen = "inventory", "stock" if path.startswith("/inventory") else "gallery"
        elif path.startswith("/vendors"):
            module, screen = "purchase", "suppliers"
        elif path.startswith("/expense"):
            module, screen = "finance", "expenses"
        elif path.startswith("/tailors"):
            module, screen = "hr", "employees"
        elif path.startswith("/attendance"):
            module, screen = "hr", "attendance"
        elif path.startswith("/api/staff"):
            module, screen = "finance", "expenses"
        elif path.startswith("/reports"):
            module, screen = "reports", "business_reports"
        elif path.startswith("/settings") or endpoint == "whoami":
            module, screen = "admin", "settings"

    if module is None:
        return ("shared", "unknown", "read")

    if module == "dashboard":
        action = "read"
    elif request.method in {"GET", "HEAD", "OPTIONS"}:
        action = "read"
    elif endpoint.endswith(("_delete", "delete")) or path.endswith(("/delete", "/cancel")):
        action = "delete"
    elif endpoint in {"order_new", "order_new_alteration", "order_new_material", "expense_add", "gallery_add"} or path.endswith(("/new", "/add")):
        action = "add"
    elif endpoint == "reports_import_pdf":
        action = "add"
    elif module == "reports" or path.endswith("/download") or endpoint.endswith("_download"):
        action = "read"
    else:
        action = "edit"
    active_workspace = request.args.get("workspace") or session.get("workspace_mode")
    if active_workspace in WORKSPACES and not endpoint.startswith("textile."):
        workspace = active_workspace
    return workspace, module, action, screen


def _is_super_admin() -> bool:
    return bool(session.get("is_super_admin"))


def _user_workspace_keys(conn, user_id: int) -> set[str]:
    rows = conn.execute(
        "SELECT workspace FROM erp_access_user_workspaces WHERE user_id = ?", (user_id,)
    ).fetchall()
    return {row["workspace"] for row in rows}


def _assigned_permissions(conn, user_id: int, workspace: str, module: str, screen: str):
    return conn.execute(
        "SELECT p.can_read, p.can_edit, p.can_add, p.can_delete, p.requires_approval "
        "FROM erp_access_user_roles ur "
        "JOIN erp_access_roles r ON r.id = ur.role_id "
        "JOIN erp_access_permissions p ON p.role_id = r.id "
        "WHERE ur.user_id = ? AND r.workspace = ? AND p.module_key = ? "
        "AND p.screen_key IN (?, '*')",
        (user_id, workspace, module, screen),
    ).fetchall()


def _request_fingerprint() -> tuple[str, str]:
    files = []
    for field, upload in request.files.items(multi=True):
        position = upload.stream.tell()
        content = upload.stream.read(5 * 1024 * 1024 + 1)
        upload.stream.seek(position)
        if len(content) > 5 * 1024 * 1024:
            abort(413, description="Approval file is too large.")
        files.append(
            [field, upload.filename or "", hashlib.sha256(content).hexdigest()]
        )
    payload = {
        "method": request.method,
        "path": request.path,
        "view_args": request.view_args or {},
        "form": sorted((key, value) for key, value in request.form.items()),
        "query": sorted((key, value) for key, value in request.args.items()),
        "json": request.get_json(silent=True),
        "files": files,
    }
    encoded = json.dumps(payload, ensure_ascii=True, separators=(",", ":"), sort_keys=True)
    if len(encoded) > 65536:
        abort(413, description="Approval request is too large.")
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest(), encoded


def _handle_approval(conn, user_id: int, workspace: str, module: str, action: str) -> bool:
    if request.method != "POST" or action not in MUTATING_ACTIONS:
        return False
    fingerprint, payload = _request_fingerprint()
    approved = conn.execute(
        "SELECT TOP 1 id FROM erp_access_approvals WHERE requester_id = ? AND workspace = ? "
        "AND module_key = ? AND action_key = ? AND endpoint = ? AND request_hash = ? "
        "AND status = 'Approved' ORDER BY created_at DESC",
        (user_id, workspace, module, action, request.endpoint or "", fingerprint),
    ).fetchone()
    if approved:
        conn.execute(
            "UPDATE erp_access_approvals SET status = 'Executing' WHERE id = ? AND status = 'Approved'",
            (approved["id"],),
        )
        conn.commit()
        g.approved_approval_id = approved["id"]
        return False
    pending = conn.execute(
        "SELECT TOP 1 id FROM erp_access_approvals WHERE requester_id = ? AND workspace = ? "
        "AND module_key = ? AND action_key = ? AND endpoint = ? AND request_hash = ? "
        "AND status = 'Pending'",
        (user_id, workspace, module, action, request.endpoint or "", fingerprint),
    ).fetchone()
    if not pending:
        conn.execute(
            "INSERT INTO erp_access_approvals "
            "(requester_id, workspace, module_key, action_key, endpoint, request_hash, request_json) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (user_id, workspace, module, action, request.endpoint or "", fingerprint, payload),
        )
        _audit(conn, "approval.requested", {"module": module, "action": action})
        conn.commit()
    abort(403, description="This operation requires administrator approval. Re-submit the same action after approval.")


def _before_request():
    endpoint = request.endpoint or ""
    if endpoint.startswith("static") or endpoint in {
        "fonts", "branding_asset", "uploaded_image", "req_icon_image"
    }:
        return None
    ensure_schema()
    if request.endpoint and request.endpoint.startswith("access_control.") and request.method in {"POST", "PUT", "PATCH", "DELETE"}:
        submitted_token = request.headers.get("X-CSRF-Token") or request.form.get("csrf_token")
        expected_token = session.get("access_csrf_token")
        if not expected_token or not secrets.compare_digest(submitted_token or "", expected_token):
            abort(400, description="Invalid or missing request token.")
    if not session.get("is_authenticated"):
        return None
    if not session.get("is_super_admin") and not session.get("access_user_id"):
        session["is_super_admin"] = True
    if _is_super_admin():
        return None
    access = _request_access()
    if access is None:
        return None
    if request.endpoint == "access_control.set_workspace":
        return None
    if access[0] == "shared":
        abort(403, description="This page is available to system administrators.")
    workspace, module, action, screen = access
    user_id = session.get("access_user_id")
    if not user_id:
        abort(403, description="No user access profile is attached to this session.")
    conn = _db()
    try:
        account = conn.execute(
            "SELECT is_active FROM erp_access_users WHERE id = ?", (user_id,)
        ).fetchone()
        if not account or not account["is_active"]:
            session.clear()
            abort(403, description="This user account is inactive.")
        workspaces = _user_workspace_keys(conn, user_id)
        if workspace not in workspaces:
            _audit(conn, "access.denied.workspace", {"workspace": workspace, "path": request.path}, user_id)
            conn.commit()
            abort(403, description="Your account does not have access to this workspace.")
        scopes = conn.execute(
            "SELECT s.branch_id, s.warehouse_id FROM erp_access_user_scopes s "
            "JOIN erp_access_branches b ON b.id = s.branch_id AND b.is_active = 1 "
            "WHERE s.user_id = ?",
            (user_id,),
        ).fetchall()
        if not scopes:
            abort(403, description="Your account has no active branch access. Ask an administrator to assign your branch.")
        main_branch = conn.execute(
            "SELECT id FROM erp_access_branches WHERE name = ?", ("Main Branch",)
        ).fetchone()
        if main_branch and not any(
            row["branch_id"] == main_branch["id"] and row["warehouse_id"] is None
            for row in scopes
        ):
            abort(403, description="Existing ERP records are assigned to Main Branch. Assign full Main Branch access to use these records.")
        if module == "admin":
            if endpoint == "settings" and request.method == "GET":
                return None
            abort(403, description="This page is available to system administrators.")
        rows = _assigned_permissions(conn, user_id, workspace, module, screen)
        allowed = any(bool(row.get("can_" + action)) for row in rows)
        if not allowed:
            _audit(conn, "access.denied.permission", {"workspace": workspace, "module": module, "screen": screen, "action": action}, user_id)
            conn.commit()
            abort(403, description="Your role does not allow this action.")
        if action in MUTATING_ACTIONS and (
            action == "delete" or any(bool(row["requires_approval"]) for row in rows)
        ):
            _handle_approval(conn, user_id, workspace, module, action)
        if action in MUTATING_ACTIONS:
            g.access_action_details = {
                "workspace": workspace,
                "module": module,
                "action": action,
                "endpoint": request.endpoint,
                "path": request.path,
            }
        g.access_workspaces = workspaces
        g.access_permissions = rows
        return None
    finally:
        conn.close()


def _context():
    if not session.get("is_authenticated"):
        return {}
    if _is_super_admin():
        workspaces = set(WORKSPACES)
        allowed_modules = {workspace: set(modules) for workspace, modules in MODULES.items()}
    else:
        ensure_schema()
        conn = _db()
        try:
            user_id = session.get("access_user_id") or -1
            workspaces = _user_workspace_keys(conn, user_id)
            rows = conn.execute(
                "SELECT r.workspace, p.module_key FROM erp_access_user_roles ur "
                "JOIN erp_access_roles r ON r.id = ur.role_id "
                "JOIN erp_access_permissions p ON p.role_id = r.id "
                "WHERE ur.user_id = ? AND p.can_read = 1",
                (user_id,),
            ).fetchall()
            allowed_modules = {workspace: set() for workspace in WORKSPACES}
            for row in rows:
                allowed_modules.setdefault(row["workspace"], set()).add(row["module_key"])
        finally:
            conn.close()
    active = session.get("workspace_mode", "both")
    if active == "both" and len(workspaces) < 2:
        active = next(iter(sorted(workspaces)), "showroom")
    elif active != "both" and active not in workspaces:
        active = next(iter(sorted(workspaces)), "showroom")
    return {
        "access_workspaces": workspaces,
        "workspace_mode": active,
        "workspace_names": WORKSPACES,
        "allowed_access_modules": allowed_modules,
        "is_super_admin": _is_super_admin(),
        "access_csrf_token": session.setdefault("access_csrf_token", secrets.token_urlsafe(32)),
    }


def _after_request(response):
    approval_id = getattr(g, "approved_approval_id", None)
    action_details = getattr(g, "access_action_details", None)
    if approval_id is None and (not action_details or response.status_code >= 400):
        return response
    conn = _db()
    try:
        if approval_id is not None and response.status_code < 400:
            conn.execute(
                "UPDATE erp_access_approvals SET status = 'Executed' WHERE id = ? AND status = 'Executing'",
                (approval_id,),
            )
            _audit(conn, "approval.executed", {"approval_id": approval_id})
        elif approval_id is not None:
            conn.execute(
                "UPDATE erp_access_approvals SET status = 'Approved' WHERE id = ? AND status = 'Executing'",
                (approval_id,),
            )
        if action_details and response.status_code < 400:
            _audit(conn, "access.write", action_details)
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
    return response


@bp.route("/settings")
def settings():
    if not _is_super_admin():
        abort(403)
    ensure_schema()
    return render_template("access_settings.html", role_tabs=ROLE_TABS, workspaces=WORKSPACES)


@bp.route("/data")
def data():
    if not _is_super_admin():
        abort(403)
    ensure_schema()
    conn = _db()
    try:
        groups = conn.execute("SELECT id, name, description FROM erp_access_groups ORDER BY name").fetchall()
        users = conn.execute(
            "SELECT u.id, u.username, u.display_name, u.group_id, u.is_active, g.name AS group_name "
            "FROM erp_access_users u LEFT JOIN erp_access_groups g ON g.id = u.group_id ORDER BY u.display_name"
        ).fetchall()
        roles = conn.execute("SELECT id, name, workspace, role_type, description, template_key FROM erp_access_roles ORDER BY workspace, role_type, name").fetchall()
        permissions = conn.execute(
            "SELECT p.role_id, p.module_key, p.screen_key, p.can_read, p.can_edit, p.can_add, "
            "p.can_delete, p.requires_approval, p.can_approve FROM erp_access_permissions p"
        ).fetchall()
        links = conn.execute("SELECT user_id, role_id FROM erp_access_user_roles").fetchall()
        workspaces = conn.execute("SELECT user_id, workspace FROM erp_access_user_workspaces").fetchall()
        branches = conn.execute("SELECT id, name, is_active FROM erp_access_branches ORDER BY name").fetchall()
        warehouses = conn.execute("SELECT id, branch_id, name, is_active FROM erp_access_warehouses ORDER BY name").fetchall()
        scopes = conn.execute("SELECT user_id, branch_id, warehouse_id FROM erp_access_user_scopes").fetchall()
        approvals = conn.execute(
            "SELECT TOP 100 id, requester_id, workspace, module_key, action_key, endpoint, request_json, status, "
            "created_at, decision_note FROM erp_access_approvals WHERE status IN ('Pending','Approved') ORDER BY created_at DESC"
        ).fetchall()
        audit = conn.execute(
            "SELECT TOP 100 id, username, event, details_json, created_at FROM erp_access_audit ORDER BY created_at DESC"
        ).fetchall()
        module_data = {
            workspace: [
                {"key": key, "name": label, "screens": screens}
                for key, (label, screens) in modules.items()
            ]
            for workspace, modules in MODULES.items()
        }
        return jsonify({
            "groups": groups, "users": users, "roles": roles, "permissions": permissions,
            "user_roles": links, "user_workspaces": workspaces, "branches": branches,
            "warehouses": warehouses, "user_scopes": scopes, "approvals": approvals,
            "audit": audit, "modules": module_data, "workspaces": WORKSPACES,
            "role_tabs": ROLE_TABS,
        })
    finally:
        conn.close()


@bp.route("/action", methods=["POST"])
def action():
    if not _is_super_admin():
        abort(403)
    ensure_schema()
    payload = request.get_json(silent=False)
    if not isinstance(payload, dict):
        abort(400, description="A JSON object is required.")
    task = payload.get("action")
    conn = _db()
    try:
        if task == "create_group":
            name = str(payload.get("name", "")).strip()
            if not name or len(name) > 120:
                abort(400, description="Group name is required and must be at most 120 characters.")
            if conn.execute(
                "SELECT id FROM erp_access_groups WHERE name = ?", (name,)
            ).fetchone():
                abort(409, description="A group with this name already exists.")
            conn.execute("INSERT INTO erp_access_groups (name, description) VALUES (?, ?)", (name, str(payload.get("description", ""))[:500]))
        elif task == "create_role":
            name = str(payload.get("name", "")).strip()
            workspace = payload.get("workspace")
            role_type = payload.get("role_type", "General")
            if not name or len(name) > 160 or workspace not in WORKSPACES or role_type not in ROLE_TABS:
                abort(400, description="Role name, workspace, and role tab are required.")
            if conn.execute(
                "SELECT id FROM erp_access_roles WHERE name = ? AND workspace = ? AND role_type = ?",
                (name, workspace, role_type),
            ).fetchone():
                abort(409, description="A role with this name already exists in the selected workspace and category.")
            conn.execute(
                "INSERT INTO erp_access_roles (name, workspace, role_type, description) VALUES (?, ?, ?, ?)",
                (name, workspace, role_type, str(payload.get("description", ""))[:500]),
            )
        elif task == "create_branch":
            name = str(payload.get("name", "")).strip()
            if not name or len(name) > 160:
                abort(400, description="Branch name is required and must be at most 160 characters.")
            if conn.execute(
                "SELECT id FROM erp_access_branches WHERE name = ?", (name,)
            ).fetchone():
                abort(409, description="A branch with this name already exists.")
            conn.execute("INSERT INTO erp_access_branches (name) VALUES (?)", (name,))
        elif task == "create_warehouse":
            branch_id = _positive_id(payload.get("branch_id"), "branch")
            name = str(payload.get("name", "")).strip()
            if not name or len(name) > 160:
                abort(400, description="Warehouse name is required and must be at most 160 characters.")
            branch = conn.execute(
                "SELECT id FROM erp_access_branches WHERE id = ? AND is_active = 1",
                (branch_id,),
            ).fetchone()
            if not branch:
                abort(404, description="The selected branch is unavailable.")
            if conn.execute(
                "SELECT id FROM erp_access_warehouses WHERE branch_id = ? AND name = ?",
                (branch_id, name),
            ).fetchone():
                abort(409, description="A warehouse with this name already exists in the selected branch.")
            conn.execute(
                "INSERT INTO erp_access_warehouses (branch_id, name) VALUES (?, ?)",
                (branch_id, name),
            )
        elif task == "copy_role":
            role_id = _positive_id(payload.get("role_id"), "role")
            new_name = str(payload.get("name", "")).strip()
            if not new_name or len(new_name) > 160:
                abort(400, description="Enter a role name of at most 160 characters.")
            source = conn.execute("SELECT id, workspace, role_type, description FROM erp_access_roles WHERE id = ?", (role_id,)).fetchone()
            if not source:
                abort(404)
            if conn.execute(
                "SELECT id FROM erp_access_roles WHERE name = ? AND workspace = ? AND role_type = ?",
                (new_name, source["workspace"], source["role_type"]),
            ).fetchone():
                abort(409, description="A role with this name already exists in the selected workspace and category.")
            conn.execute(
                "INSERT INTO erp_access_roles (name, workspace, role_type, description) VALUES (?, ?, ?, ?)",
                (new_name, source["workspace"], source["role_type"], source["description"]),
            )
            target = conn.execute("SELECT id FROM erp_access_roles WHERE name = ? AND workspace = ? AND role_type = ?", (new_name, source["workspace"], source["role_type"])).fetchone()
            if target:
                conn.execute(
                    "INSERT INTO erp_access_permissions (role_id, module_key, screen_key, can_read, can_edit, can_add, can_delete, requires_approval, can_approve) "
                    "SELECT ?, module_key, screen_key, can_read, can_edit, can_add, can_delete, requires_approval, can_approve "
                    "FROM erp_access_permissions WHERE role_id = ?",
                    (target["id"], role_id),
                )
        elif task == "save_role":
            role_id = _positive_id(payload.get("role_id"), "role")
            role = conn.execute("SELECT id, workspace FROM erp_access_roles WHERE id = ?", (role_id,)).fetchone()
            if not role:
                abort(404)
            rows = payload.get("permissions")
            if not isinstance(rows, list) or len(rows) > 500:
                abort(400, description="Permissions must be a list with at most 500 entries.")
            allowed = {
                (module_key, screen)
                for module_key, (_, screens) in _workspace_modules(role["workspace"]).items()
                for screen in screens
            }
            conn.execute("DELETE FROM erp_access_permissions WHERE role_id = ?", (role_id,))
            for item in rows:
                if not isinstance(item, dict):
                    abort(400, description="Invalid permission entry.")
                key = (item.get("module"), item.get("screen"))
                if key not in allowed:
                    abort(400, description="Permission screen is outside the role workspace.")
                values = [int(bool(item.get(flag))) for flag in ("read", "edit", "add", "delete", "approval", "approve")]
                conn.execute(
                    "INSERT INTO erp_access_permissions "
                    "(role_id, module_key, screen_key, can_read, can_edit, can_add, can_delete, requires_approval, can_approve) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (role_id, key[0], key[1], *values),
                )
        elif task == "reset_role":
            role_id = _positive_id(payload.get("role_id"), "role")
            role = conn.execute("SELECT id, template_key, workspace FROM erp_access_roles WHERE id = ?", (role_id,)).fetchone()
            if not role:
                abort(404)
            conn.execute("DELETE FROM erp_access_permissions WHERE role_id = ?", (role_id,))
            template = role["template_key"]
            if template in _workspace_modules(role["workspace"]):
                screens = _workspace_modules(role["workspace"])[template][1]
                manager = "Manager" in conn.execute("SELECT name FROM erp_access_roles WHERE id = ?", (role_id,)).fetchone()["name"]
                for screen in screens:
                    conn.execute(
                        "INSERT INTO erp_access_permissions "
                        "(role_id, module_key, screen_key, can_read, can_edit, can_add, can_delete, requires_approval) "
                        "VALUES (?, ?, ?, 1, ?, ?, ?, ?)",
                        (role_id, template, screen, int(manager), int(manager), int(manager), int(template in SENSITIVE_MODULES)),
                    )
        elif task == "create_user":
            username = str(payload.get("username", "")).strip()
            display_name = str(payload.get("display_name", "")).strip()
            password = str(payload.get("password", ""))
            if not username or len(username) > 120 or not display_name or len(display_name) > 200 or len(password) < 12:
                abort(400, description="Username and display name are required; password must be at least 12 characters.")
            if conn.execute(
                "SELECT id FROM erp_access_users WHERE username = ?", (username,)
            ).fetchone():
                abort(409, description="A user with this username already exists.")
            raw_group_id = payload.get("group_id")
            group_id = _positive_id(raw_group_id, "user group") if raw_group_id else None
            if group_id and not conn.execute(
                "SELECT id FROM erp_access_groups WHERE id = ?", (group_id,)
            ).fetchone():
                abort(404, description="The selected user group does not exist.")
            workspaces = payload.get("workspaces", [])
            role_ids = payload.get("role_ids", [])
            if not isinstance(workspaces, list) or not workspaces or any(item not in WORKSPACES for item in workspaces):
                abort(400, description="Choose valid workspaces.")
            if not isinstance(role_ids, list):
                abort(400, description="Role assignments must be a list.")
            conn.execute(
                "INSERT INTO erp_access_users (username, display_name, password_hash, group_id) VALUES (?, ?, ?, ?)",
                (username, display_name, generate_password_hash(password), int(group_id) if group_id else None),
            )
            user = conn.execute("SELECT id FROM erp_access_users WHERE username = ?", (username,)).fetchone()
            for workspace in set(workspaces):
                conn.execute("INSERT INTO erp_access_user_workspaces (user_id, workspace) VALUES (?, ?)", (user["id"], workspace))
            for role_id in {_positive_id(value, "role") for value in role_ids}:
                role = conn.execute("SELECT id, workspace FROM erp_access_roles WHERE id = ?", (role_id,)).fetchone()
                if not role or role["workspace"] not in workspaces:
                    abort(400, description="A selected role is not in an enabled workspace.")
                conn.execute("INSERT INTO erp_access_user_roles (user_id, role_id) VALUES (?, ?)", (user["id"], role_id))
            scopes = payload.get("scopes", [])
            if not isinstance(scopes, list):
                abort(400, description="Branch assignments must be a list.")
            if not scopes:
                main_branch = conn.execute("SELECT id FROM erp_access_branches WHERE name = ?", ("Main Branch",)).fetchone()
                if main_branch:
                    scopes = [{"branch_id": main_branch["id"], "warehouse_id": None}]
            if not scopes or len(scopes) > 100:
                abort(400, description="Assign at least one branch or warehouse.")
            unique_scopes = set()
            for scope in scopes:
                if not isinstance(scope, dict):
                    abort(400, description="Invalid branch assignment.")
                branch_id = _positive_id(scope.get("branch_id"), "branch")
                warehouse_id = _positive_id(scope["warehouse_id"], "warehouse") if scope.get("warehouse_id") else None
                if (branch_id, warehouse_id) in unique_scopes:
                    continue
                unique_scopes.add((branch_id, warehouse_id))
                branch = conn.execute("SELECT id FROM erp_access_branches WHERE id = ? AND is_active = 1", (branch_id,)).fetchone()
                if not branch:
                    abort(400, description="An assigned branch is unavailable.")
                if warehouse_id is not None:
                    warehouse = conn.execute(
                        "SELECT id FROM erp_access_warehouses WHERE id = ? AND branch_id = ? AND is_active = 1",
                        (warehouse_id, branch_id),
                    ).fetchone()
                    if not warehouse:
                        abort(400, description="An assigned warehouse is not in the selected branch.")
                conn.execute("INSERT INTO erp_access_user_scopes (user_id, branch_id, warehouse_id) VALUES (?, ?, ?)", (user["id"], branch_id, warehouse_id))
            _audit(conn, "user.created", {"user_id": user["id"], "username": username})
        elif task == "update_user":
            user_id = _positive_id(payload.get("user_id"), "user")
            active = int(bool(payload.get("is_active")))
            raw_group_id = payload.get("group_id")
            group_id = _positive_id(raw_group_id, "user group") if raw_group_id else None
            workspaces = payload.get("workspaces", [])
            role_ids = payload.get("role_ids", [])
            if not isinstance(workspaces, list) or any(item not in WORKSPACES for item in workspaces):
                abort(400, description="Choose valid workspaces.")
            if not isinstance(role_ids, list):
                abort(400, description="Role assignments must be a list.")
            if not conn.execute("SELECT id FROM erp_access_users WHERE id = ?", (user_id,)).fetchone():
                abort(404, description="The selected user does not exist.")
            if group_id and not conn.execute(
                "SELECT id FROM erp_access_groups WHERE id = ?", (group_id,)
            ).fetchone():
                abort(404, description="The selected user group does not exist.")
            conn.execute("UPDATE erp_access_users SET is_active = ?, group_id = ?, updated_at = SYSUTCDATETIME() WHERE id = ?", (active, group_id, user_id))
            conn.execute("DELETE FROM erp_access_user_workspaces WHERE user_id = ?", (user_id,))
            conn.execute("DELETE FROM erp_access_user_roles WHERE user_id = ?", (user_id,))
            for workspace in set(workspaces):
                conn.execute("INSERT INTO erp_access_user_workspaces (user_id, workspace) VALUES (?, ?)", (user_id, workspace))
            for role_id in {_positive_id(value, "role") for value in role_ids}:
                role = conn.execute("SELECT id, workspace FROM erp_access_roles WHERE id = ?", (role_id,)).fetchone()
                if not role or role["workspace"] not in workspaces:
                    abort(400, description="A selected role is not in an enabled workspace.")
                conn.execute("INSERT INTO erp_access_user_roles (user_id, role_id) VALUES (?, ?)", (user_id, role_id))
            scopes = payload.get("scopes")
            if scopes is not None:
                if not isinstance(scopes, list) or not scopes or len(scopes) > 100:
                    abort(400, description="At least one valid branch or warehouse assignment is required.")
                conn.execute("DELETE FROM erp_access_user_scopes WHERE user_id = ?", (user_id,))
                unique_scopes = {
                    (_positive_id(scope.get("branch_id"), "branch"), _positive_id(scope["warehouse_id"], "warehouse") if scope.get("warehouse_id") else None)
                    for scope in scopes if isinstance(scope, dict)
                }
                for branch_id, warehouse_id in unique_scopes:
                    branch = conn.execute("SELECT id FROM erp_access_branches WHERE id = ? AND is_active = 1", (branch_id,)).fetchone()
                    if not branch:
                        abort(400, description="An assigned branch is unavailable.")
                    if warehouse_id is not None:
                        warehouse = conn.execute(
                            "SELECT id FROM erp_access_warehouses WHERE id = ? AND branch_id = ? AND is_active = 1",
                            (warehouse_id, branch_id),
                        ).fetchone()
                        if not warehouse:
                            abort(400, description="An assigned warehouse is not in the selected branch.")
                    conn.execute(
                        "INSERT INTO erp_access_user_scopes (user_id, branch_id, warehouse_id) VALUES (?, ?, ?)",
                        (user_id, branch_id, warehouse_id),
                    )
            _audit(conn, "user.updated", {"user_id": user_id, "active": active})
        elif task == "set_password":
            user_id = _positive_id(payload.get("user_id"), "user")
            password = str(payload.get("password", ""))
            if len(password) < 12:
                abort(400, description="Password must be at least 12 characters.")
            if not conn.execute(
                "SELECT id FROM erp_access_users WHERE id = ?", (user_id,)
            ).fetchone():
                abort(404, description="The selected user does not exist.")
            conn.execute("UPDATE erp_access_users SET password_hash = ?, updated_at = SYSUTCDATETIME() WHERE id = ?", (generate_password_hash(password), user_id))
            _audit(conn, "user.password_reset", {"user_id": user_id})
        elif task in {"approve", "reject"}:
            approval_id = _positive_id(payload.get("approval_id"), "approval")
            status = "Approved" if task == "approve" else "Rejected"
            conn.execute(
                "UPDATE erp_access_approvals SET status = ?, approver_id = ?, decision_note = ?, decided_at = SYSUTCDATETIME() "
                "WHERE id = ? AND status = 'Pending'",
                (status, session.get("access_user_id"), str(payload.get("note", ""))[:500], approval_id),
            )
            _audit(conn, "approval." + task, {"approval_id": approval_id})
        else:
            abort(400, description="Unknown access-control action.")
        conn.commit()
        _audit(conn, "admin." + str(task), {"actor": session.get("username")})
        conn.commit()
        return jsonify({"ok": True})
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


@bp.route("/workspace", methods=["POST"])
def set_workspace():
    if not session.get("is_authenticated"):
        abort(401)
    target = request.form.get("workspace", "")
    if _is_super_admin():
        allowed = set(WORKSPACES)
    else:
        ensure_schema()
        conn = _db()
        try:
            allowed = _user_workspace_keys(conn, session.get("access_user_id") or -1)
        finally:
            conn.close()
    if target not in {*allowed, "both"} or (target == "both" and not set(WORKSPACES).issubset(allowed)):
        abort(403, description="Workspace selection is not allowed.")
    session["workspace_mode"] = target
    if target == "textile":
        return redirect(url_for("textile.dashboard"))
    if target == "both":
        referrer = urlsplit(request.referrer or "")
        if referrer.netloc == request.host and referrer.path:
            return redirect(referrer.path)
    return redirect(url_for("dashboard", workspace=target))


def init_app(app, get_db) -> None:
    global _get_db
    _get_db = get_db
    app.register_blueprint(bp)
    app.before_request(_before_request)
    app.after_request(_after_request)
    app.context_processor(_context)
