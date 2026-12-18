# from __future__ import annotations

# import os
# import sqlite3
# import uuid

# from datetime import datetime, timedelta

# from flask import Flask, redirect, render_template, request, url_for
# from werkzeug.utils import secure_filename

# from reportlab.lib.units import mm
# from reportlab.pdfgen import canvas

# from reportlab.lib.units import mm # type: ignore
# from reportlab.pdfgen import canvas # type: ignore
# from reportlab.lib.styles import ParagraphStyle # type: ignore

# from reportlab.platypus import SimpleDocTemplate, Preformatted # type: ignore
# from reportlab.lib.styles import getSampleStyleSheet # type: ignore

# import io
# import zipfile
# import csv
# from flask import send_file, Response

# APP_DIR = os.path.dirname(os.path.abspath(__file__))
# # DB_PATH = os.path.join(APP_DIR, "tailor.db")
# THERMAL_WIDTH = 80 * mm   # 80mm paper width

# APP_DIR = os.path.dirname(os.path.abspath(__file__))

# REPORT_DIR = os.path.join(APP_DIR, "static", "reports")
# os.makedirs(REPORT_DIR, exist_ok=True)

# app = Flask(__name__)
# _db_ready = False

# GALLERY_FOLDER = os.path.join(APP_DIR, "static", "uploads", "gallery")
# os.makedirs(GALLERY_FOLDER, exist_ok=True)
# app.config["GALLERY_FOLDER"] = GALLERY_FOLDER

# UPLOAD_FOLDER = os.path.join(APP_DIR, "static", "uploads")
# os.makedirs(UPLOAD_FOLDER, exist_ok=True)
# app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER

# REQ_ICON_FOLDER = os.path.join(APP_DIR, "static", "req_icons")
# os.makedirs(REQ_ICON_FOLDER, exist_ok=True)
# app.config["REQ_ICON_FOLDER"] = REQ_ICON_FOLDER


# # def get_db() -> sqlite3.Connection:
# #     conn = sqlite3.connect(DB_PATH, timeout=30, check_same_thread=False)
# #     conn.row_factory = sqlite3.Row
# #     conn.execute("PRAGMA foreign_keys = ON")
# #     conn.execute("PRAGMA journal_mode = WAL")
# #     conn.execute("PRAGMA synchronous = NORMAL")
# #     conn.execute("PRAGMA busy_timeout = 30000")
# #     return conn

# import os
# import pyodbc
# from dotenv import load_dotenv

# load_dotenv()


from __future__ import annotations
import os
import sys
import sqlite3
from datetime import datetime
from cryptography.fernet import Fernet
from machine_id import get_machine_id
from flask import Flask, render_template

from dotenv import load_dotenv
import os
import re
import unicodedata

load_dotenv(override=True)
import pyodbc

import os
import sqlite3
import uuid
from datetime import date, datetime, timedelta

from flask import Flask, redirect, render_template, request, url_for, send_from_directory, jsonify, session, g, has_app_context, abort
from werkzeug.utils import secure_filename

from reportlab.lib.units import mm
from reportlab.pdfgen import canvas

from reportlab.lib.units import mm # type: ignore
from reportlab.pdfgen import canvas # type: ignore
from reportlab.lib.styles import ParagraphStyle # type: ignore
from reportlab.lib.pagesizes import A4 # type: ignore
from reportlab.pdfbase import pdfmetrics # type: ignore
from reportlab.pdfbase.ttfonts import TTFont # type: ignore

from reportlab.platypus import SimpleDocTemplate, Preformatted, Table, TableStyle, Paragraph, Spacer # type: ignore
from reportlab.lib.styles import getSampleStyleSheet # type: ignore
from reportlab.lib import colors # type: ignore

import io
import zipfile
import csv
import math
import shutil
import subprocess
import tempfile
import html
import json
from functools import lru_cache
from flask import send_file, Response
from PIL import Image, ImageDraw, ImageFont, features
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
try:
    from docx import Document  # type: ignore
    from docx.shared import Pt, Mm  # type: ignore
    from docx.oxml.ns import qn  # type: ignore
    from docx.enum.text import WD_ALIGN_PARAGRAPH  # type: ignore
    from docx.enum.section import WD_ORIENTATION  # type: ignore
except Exception:
    Document = None
    Pt = None
    Mm = None
    qn = None
    WD_ALIGN_PARAGRAPH = None
    WD_ORIENTATION = None

def get_app_dir():
    if getattr(sys, 'frozen', False):
        return sys._MEIPASS
    return os.path.dirname(os.path.abspath(__file__))

APP_DIR = get_app_dir()

APP_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(APP_DIR, "tailor.db")
THERMAL_WIDTH = 80 * mm   # 80mm paper width

APP_DIR = os.path.dirname(os.path.abspath(__file__))

REPORT_DIR = os.path.join(APP_DIR, "static", "reports")
os.makedirs(REPORT_DIR, exist_ok=True)

app = Flask(__name__)
# app = Flask(
#     __name__,
#     template_folder=os.path.join(APP_DIR, "templates"),
#     static_folder=os.path.join(APP_DIR, "static")
# )
app.config["SECRET_KEY"] = os.getenv("FLASK_SECRET_KEY", "ilogictech-admin-session-key")
app.config["TEMPLATES_AUTO_RELOAD"] = True
app.jinja_env.auto_reload = True
_db_ready = False


@app.context_processor
def inject_static_version():
    try:
        assets = ("app.js", "style.css", "textile.css")
        stamp = str(int(max(os.path.getmtime(os.path.join(APP_DIR, "static", asset)) for asset in assets)))
    except Exception:
        stamp = "1"
    return {"static_version": stamp}

# PyInstaller extracts bundled assets to a temporary folder in one-file mode.
# Branding changes must survive an app restart, so store uploaded branding next
# to the executable (or in the project folder while developing).
BRANDING_DATA_DIR = (
    os.path.dirname(sys.executable)
    if getattr(sys, "frozen", False)
    else os.path.dirname(os.path.abspath(__file__))
)
BRANDING_UPLOAD_FOLDER = os.path.join(BRANDING_DATA_DIR, "branding")
os.makedirs(BRANDING_UPLOAD_FOLDER, exist_ok=True)
app.config["BRANDING_UPLOAD_FOLDER"] = BRANDING_UPLOAD_FOLDER

# ---------------------------------------------------------------------------
# Permanent image storage.
# The .exe (PyInstaller one-file) runs from a temporary _MEIxxxx folder that
# Windows deletes, so images saved under APP_DIR/static vanished after a while.
# All uploaded images now live inside the permanent "branding" folder next to
# the executable (or the project folder while developing):
#   branding\            -> logos / branding images
#   branding\uploads\    -> order, customer and purchase images
#   branding\uploads\gallery\ -> gallery images
#   branding\req_icons\  -> category / requirement icons
# ---------------------------------------------------------------------------
UPLOAD_FOLDER = os.path.join(BRANDING_UPLOAD_FOLDER, "uploads")
GALLERY_FOLDER = os.path.join(UPLOAD_FOLDER, "gallery")
REQ_ICON_FOLDER = os.path.join(BRANDING_UPLOAD_FOLDER, "req_icons")
for _folder in (UPLOAD_FOLDER, GALLERY_FOLDER, REQ_ICON_FOLDER):
    os.makedirs(_folder, exist_ok=True)
app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER
app.config["GALLERY_FOLDER"] = GALLERY_FOLDER
app.config["REQ_ICON_FOLDER"] = REQ_ICON_FOLDER

_LEGACY_UPLOAD_FOLDER = os.path.join(APP_DIR, "static", "uploads")
_LEGACY_REQ_ICON_FOLDER = os.path.join(APP_DIR, "static", "req_icons")
# Folders used by the previous build (next to the .exe, outside "branding").
_PREV_UPLOAD_FOLDER = os.path.join(BRANDING_DATA_DIR, "uploads")
_PREV_REQ_ICON_FOLDER = os.path.join(BRANDING_DATA_DIR, "req_icons")


def _copy_missing_files(src_root: str, dst_root: str, skip_dirs: tuple[str, ...] = ()) -> int:
    """Copy files from src_root into dst_root (keeping sub-folders) without overwriting."""
    copied = 0
    if not os.path.isdir(src_root) or os.path.abspath(src_root) == os.path.abspath(dst_root):
        return 0
    for cur_dir, dirs, files in os.walk(src_root):
        dirs[:] = [d for d in dirs if d not in skip_dirs]
        rel = os.path.relpath(cur_dir, src_root)
        target_dir = dst_root if rel == "." else os.path.join(dst_root, rel)
        for name in files:
            target = os.path.join(target_dir, name)
            if os.path.exists(target):
                continue
            try:
                os.makedirs(target_dir, exist_ok=True)
                shutil.copy2(os.path.join(cur_dir, name), target)
                copied += 1
            except Exception:
                pass
    return copied


def migrate_legacy_images() -> None:
    """One-way, non-destructive copy of old images into the permanent folders.

    - Images under the old static/uploads and static/req_icons folders.
    - When running as the .exe, images still left in older _MEIxxxx temp folders
      (recovers anything Windows has not cleaned up yet).
    """
    sources = [
        (_PREV_UPLOAD_FOLDER, _PREV_REQ_ICON_FOLDER),
        (_LEGACY_UPLOAD_FOLDER, _LEGACY_REQ_ICON_FOLDER),
    ]
    if getattr(sys, "frozen", False):
        try:
            temp_root = tempfile.gettempdir()
            for name in os.listdir(temp_root):
                if name.startswith("_MEI"):
                    base = os.path.join(temp_root, name, "static")
                    sources.append((os.path.join(base, "uploads"), os.path.join(base, "req_icons")))
        except Exception:
            pass
    for old_uploads, old_icons in sources:
        _copy_missing_files(old_uploads, UPLOAD_FOLDER, skip_dirs=("branding",))
        _copy_missing_files(old_icons, REQ_ICON_FOLDER)


try:
    migrate_legacy_images()
except Exception:
    pass


def _send_stored_image(folders: list[str], filename: str):
    safe = str(filename or "").replace("\\", "/").lstrip("/")
    if not safe or ".." in safe.split("/"):
        abort(404)
    for folder in folders:
        if os.path.isfile(os.path.join(folder, *safe.split("/"))):
            resp = send_from_directory(folder, safe, max_age=60 * 60 * 24 * 30)
            return resp
    abort(404)


# These rules are more specific than Flask's /static/<path:filename>, so every
# existing url_for('static', filename='uploads/...') or 'req_icons/...' in the
# templates is served from the permanent folders without changing templates.
@app.route("/static/uploads/<path:filename>")
def uploaded_image(filename):
    if filename.startswith("branding/"):
        return _send_stored_image([BRANDING_UPLOAD_FOLDER, os.path.join(_LEGACY_UPLOAD_FOLDER, "branding")], filename[len("branding/"):])
    return _send_stored_image([UPLOAD_FOLDER, _PREV_UPLOAD_FOLDER, _LEGACY_UPLOAD_FOLDER], filename)


@app.route("/static/req_icons/<path:filename>")
def req_icon_image(filename):
    return _send_stored_image([REQ_ICON_FOLDER, _PREV_REQ_ICON_FOLDER, _LEGACY_REQ_ICON_FOLDER], filename)

FONTS_FOLDER = os.path.join(APP_DIR, "fonts")

_REPORTLAB_FONT_CACHE: tuple[str, str] | None = None
_TAMIL_FONT_CANDIDATE_CACHE: dict[str, list[str]] = {"regular": [], "bold": []}


def _unicode_tamil_font_candidates(kind: str = "regular") -> list[str]:
    key = "bold" if str(kind).strip().lower() == "bold" else "regular"
    cached = _TAMIL_FONT_CANDIDATE_CACHE.get(key)
    if cached:
        return cached

    if key == "bold":
        bundled_names = [
            "NotoSansTamil-Bold.ttf",
            "NotoSerifTamil-Bold.ttf",
            "NirmalaB.ttf",
            "Nirmala.ttf",
            "Latha.ttf",
            "Vijaya.ttf",
        ]
        windows_names = [
            "NirmalaB.ttf",
            "Nirmala.ttf",
            "Latha.ttf",
            "Vijaya.ttf",
            "NotoSansTamil-Bold.ttf",
            "NotoSerifTamil-Bold.ttf",
        ]
    else:
        bundled_names = [
            "NotoSansTamil-Regular.ttf",
            "NotoSerifTamil-Regular.ttf",
            "Nirmala.ttf",
            "Latha.ttf",
            "Vijaya.ttf",
        ]
        windows_names = [
            "Nirmala.ttf",
            "Latha.ttf",
            "Vijaya.ttf",
            "NotoSansTamil-Regular.ttf",
            "NotoSerifTamil-Regular.ttf",
        ]

    candidates: list[str] = []
    for name in bundled_names:
        candidates.append(os.path.join(FONTS_FOLDER, name))
        candidates.append(os.path.join(APP_DIR, "fonts", name))
    for name in windows_names:
        candidates.append(os.path.join(r"C:\Windows\Fonts", name))

    # Preserve order while removing duplicates.
    seen: set[str] = set()
    unique_candidates: list[str] = []
    for path in candidates:
        normalized = os.path.normcase(path)
        if normalized in seen:
            continue
        seen.add(normalized)
        unique_candidates.append(path)
    _TAMIL_FONT_CANDIDATE_CACHE[key] = unique_candidates
    return unique_candidates


def has_tamil_chars(text: str | None) -> bool:
    return any(0x0B80 <= ord(ch) <= 0x0BFF for ch in str(text or ""))


def get_reportlab_tamil_fonts() -> tuple[str, str]:
    global _REPORTLAB_FONT_CACHE
    if _REPORTLAB_FONT_CACHE is not None:
        return _REPORTLAB_FONT_CACHE

    regular_font = "Helvetica"
    bold_font = "Helvetica-Bold"
    regular_candidates = _unicode_tamil_font_candidates("regular")
    bold_candidates = _unicode_tamil_font_candidates("bold")

    for font_path in regular_candidates:
        if not os.path.exists(font_path):
            continue
        try:
            pdfmetrics.registerFont(TTFont("TamilFont", font_path))
            regular_font = "TamilFont"
            break
        except Exception:
            continue

    for font_path in bold_candidates:
        if not os.path.exists(font_path):
            continue
        try:
            pdfmetrics.registerFont(TTFont("TamilFont-Bold", font_path))
            bold_font = "TamilFont-Bold"
            break
        except Exception:
            continue

    if bold_font == "Helvetica-Bold" and regular_font != "Helvetica":
        bold_font = regular_font

    _REPORTLAB_FONT_CACHE = (regular_font, bold_font)
    return _REPORTLAB_FONT_CACHE

# ---------------- APP PATH ----------------

def init_license_db():
    con = sqlite3.connect(DB_FILE)
    cur = con.cursor()

    cur.execute("""
        CREATE TABLE IF NOT EXISTS licenses (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            license_code TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
    """)

    con.commit()
    con.close()

def get_app_dir():
    if getattr(sys, 'frozen', False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))

APP_DIR = get_app_dir()

DB_FILE = os.path.join(APP_DIR, "license_db.sqlite")
print("APP DB PATH:", DB_FILE)
init_license_db()

def get_secret_key():
    secret = os.getenv("FERNET_SECRET")
    if not secret:
        raise Exception("FERNET_SECRET not found in .env")
    return secret.encode()

def get_license_from_db():
    con = sqlite3.connect(DB_FILE)
    cur = con.cursor()
    cur.execute("SELECT license_code FROM licenses ORDER BY id DESC LIMIT 1")
    row = cur.fetchone()
    con.close()
    return row[0] if row else None

def validate_license():
    license_code = get_license_from_db()

    if not license_code:
        return False, "License not found. Please contact the administrator.", None

    try:
        secret = get_secret_key()
        fernet = Fernet(secret)

        decrypted = fernet.decrypt(license_code.encode()).decode()

        machine_id, expiry_date = decrypted.split("|")

        if machine_id != get_machine_id():
            return False, "Invalid machine ID", None

        expiry_dt = datetime.fromisoformat(expiry_date)
        now = datetime.now()

        if expiry_dt < now:
            return False, "License expired", None

        # ðŸ”” Calculate remaining days
        remaining_days = (expiry_dt - now).days

        if remaining_days <= 30:
            warning = f"Your license will expire in {remaining_days} days. Please contact administrator."
            return True, "Valid license", warning

        return True, "Valid license", None

    except Exception as e:
        return False, f"Invalid license: {str(e)}", None

from flask import render_template

@app.before_request
def check_license():
    # valid, message = validate_license()
    valid, message, warning = validate_license()

    if not valid:
        return render_template("licence_error.html", message=message)


class SqlRow(dict):
    def __getitem__(self, key):
        if isinstance(key, int):
            return list(self.values())[key]
        return super().__getitem__(key)


def _sqlserverize(sql: str) -> str:
    q = sql
    q = q.replace(" NULLS LAST", "")
    q = q.replace("||", "+")
    q = re.sub(r"\bdate\(([^)]+)\)", r"CAST(\1 AS DATE)", q, flags=re.IGNORECASE)
    q = re.sub(
        r"GROUP_CONCAT\s*\(\s*DISTINCT\s+([^)]+)\)",
        r"STRING_AGG(\1, ',')",
        q,
        flags=re.IGNORECASE,
    )
    q = re.sub(
        r"GROUP_CONCAT\s*\(\s*([^)]+)\)",
        r"STRING_AGG(\1, ',')",
        q,
        flags=re.IGNORECASE,
    )
    q = re.sub(
        r"strftime\('%H',\s*([^)]+)\)",
        r"FORMAT(\1, 'HH')",
        q,
        flags=re.IGNORECASE,
    )
    q = re.sub(
        r"strftime\('%Y-%m',\s*([^)]+)\)",
        r"FORMAT(\1, 'yyyy-MM')",
        q,
        flags=re.IGNORECASE,
    )
    q = re.sub(
        r"strftime\('%Y-%m-%d',\s*([^)]+)\)",
        r"CONVERT(VARCHAR(10), \1, 23)",
        q,
        flags=re.IGNORECASE,
    )
    m = re.search(r"\bLIMIT\s+(\d+)\s*$", q, flags=re.IGNORECASE)
    if m and re.match(r"^\s*SELECT\b", q, flags=re.IGNORECASE):
        limit_n = m.group(1)
        q = re.sub(r"\bLIMIT\s+\d+\s*$", "", q, flags=re.IGNORECASE)
        q = re.sub(r"^\s*SELECT\s+", f"SELECT TOP {limit_n} ", q, count=1, flags=re.IGNORECASE)
    return q


class CompatCursor:
    def __init__(self, cursor):
        self._cursor = cursor
        self.lastrowid = None

    def execute(self, sql, params=()):
        query = _sqlserverize(sql)
        self.lastrowid = None
        if sql.lstrip().upper().startswith("INSERT"):
            # Keep identity lookup in the same batch as INSERT.
            self._cursor.execute(f"{query}; SELECT CAST(SCOPE_IDENTITY() AS INT)", params)
            row = None
            # Advance to first result set that actually returns rows.
            while True:
                if self._cursor.description:
                    row = self._cursor.fetchone()
                    break
                if not self._cursor.nextset():
                    break
            self.lastrowid = int(row[0]) if row and row[0] is not None else None
            return self
        self._cursor.execute(query, params)
        return self

    def fetchone(self):
        row = self._cursor.fetchone()
        if row is None:
            return None
        columns = [c[0] for c in self._cursor.description]
        return SqlRow({columns[i]: row[i] for i in range(len(columns))})

    def fetchall(self):
        rows = self._cursor.fetchall()
        if not rows:
            return []
        columns = [c[0] for c in self._cursor.description]
        return [SqlRow({columns[i]: row[i] for i in range(len(columns))}) for row in rows]


class CompatConnection:
    def __init__(self, conn):
        self._conn = conn

    def cursor(self):
        return CompatCursor(self._conn.cursor())

    def execute(self, sql, params=()):
        cur = CompatCursor(self._conn.cursor())
        cur.execute(sql, params)
        return cur

    def commit(self):
        self._conn.commit()

    def rollback(self):
        self._conn.rollback()

    def close(self):
        self._conn.close()


def db_table_exists(conn, table_name: str) -> bool:
    row = conn.execute(
        "SELECT 1 AS found FROM sys.tables WHERE name = ?",
        (table_name,),
    ).fetchone()
    return bool(row)


def get_db():
    driver = (os.getenv("DB_DRIVER") or "ODBC Driver 17 for SQL Server").strip()
    server = (os.getenv("DB_SERVER") or "").strip()
    database = (os.getenv("DB_DATABASE") or "").strip()
    user = (os.getenv("DB_USERNAME") or "").strip()
    password = os.getenv("DB_PASSWORD") or ""
    trusted_value = (os.getenv("DB_TRUSTED_CONNECTION") or "").strip().lower()
    use_trusted = trusted_value in {"1", "true", "yes", "on"} and not (user and password)

    if not server or not database:
        raise RuntimeError("Database configuration is incomplete. Set DB_SERVER and DB_DATABASE in .env.")

    conn_parts = [
        f"DRIVER={{{driver}}}",
        f"SERVER={server}",
        f"DATABASE={database}",
    ]
    auth_mode = "Windows authentication"

    if use_trusted:
        conn_parts.append("Trusted_Connection=yes")
    else:
        if not user:
            raise RuntimeError(
                "Database configuration is incomplete. Set DB_USERNAME/DB_PASSWORD or enable DB_TRUSTED_CONNECTION."
            )
        conn_parts.append(f"UID={user}")
        conn_parts.append(f"PWD={password}")
        auth_mode = f"SQL login '{user}'"

    conn_str = ";".join(conn_parts) + ";"

    try:
        return CompatConnection(pyodbc.connect(conn_str))
    except pyodbc.Error as exc:
        raise RuntimeError(
            f"Database connection failed for '{database}' on '{server}' using {auth_mode}. "
            "Verify the .env values, SQL Server auth mode, and that the database exists."
        ) from exc


def reseed_identity_if_empty(conn, table_name: str, seed: int = 0) -> None:
    allowed_tables = {"customers"}
    if table_name not in allowed_tables:
        return
    row = conn.execute(f"SELECT COUNT(*) AS c FROM {table_name}").fetchone()
    total = int(row["c"] or 0) if row else 0
    if total != 0:
        return
    ident_row = conn.execute(f"SELECT IDENT_CURRENT('{table_name}') AS current_ident").fetchone()
    current_ident = ident_row["current_ident"] if ident_row else None
    if current_ident is None:
        return
    try:
        ident_num = int(float(current_ident))
    except (TypeError, ValueError):
        return
    if ident_num <= seed + 1:
        return
    conn.execute(f"DBCC CHECKIDENT ('{table_name}', RESEED, {int(seed)})")
    conn.commit()


def reseed_identity_to_max(conn, table_name: str, id_column: str = "id") -> None:
    allowed_tables = {"customers"}
    if table_name not in allowed_tables:
        return
    row = conn.execute(f"SELECT ISNULL(MAX({id_column}), 0) AS max_id FROM {table_name}").fetchone()
    max_id = int(row["max_id"] or 0) if row else 0
    conn.execute(f"DBCC CHECKIDENT ('{table_name}', RESEED, {max_id})")


def reseed_customers_identity_to_small_namespace(conn) -> None:
    """
    If the customers table has both legacy IDs (<1000) and seeded IDs (>=1000),
    prefer continuing inserts in the <1000 range by reseeding the IDENTITY to
    the max existing <1000 value.

    This avoids confusing jumps like 8 -> 1003 when inserting a new customer.
    """
    try:
        row = conn.execute(
            """
            SELECT
                ISNULL(MIN(id), 0) AS min_id,
                ISNULL(MAX(id), 0) AS max_id,
                ISNULL(MAX(CASE WHEN id < 1000 THEN id END), 0) AS max_small_id
            FROM customers
            """
        ).fetchone()
        if not row:
            return
        min_id_val = int(row["min_id"] or 0)
        max_id_val = int(row["max_id"] or 0)
        max_small_id_val = int(row["max_small_id"] or 0)
        if not (min_id_val > 0 and min_id_val < 1000 and max_id_val >= 1000 and max_small_id_val > 0):
            return
        ident_row = conn.execute("SELECT IDENT_CURRENT('customers') AS current_ident").fetchone()
        current_ident = ident_row["current_ident"] if ident_row else None
        if current_ident is None:
            return
        try:
            ident_num = int(float(current_ident))
        except (TypeError, ValueError):
            return
        # Only reseed when the identity is currently in the 1000+ range.
        if ident_num >= 1000:
            conn.execute(f"DBCC CHECKIDENT ('customers', RESEED, {max_small_id_val})")
            conn.commit()
    except Exception:
        return

def extract_requirements(notes: str | None) -> list[str]:
    if not notes:
        return []
    for line in notes.splitlines():
        cleaned = str(line or "").strip()
        if not cleaned or not cleaned.lower().startswith("requirement"):
            continue
        raw = re.sub(r"^\s*requirements?\s*[:\-]?\s*", "", cleaned, flags=re.IGNORECASE).strip()
        parts = re.split(r"[,;|]", raw)
        values = [item.strip() for item in parts if item.strip()]
        if values:
            return values
    return []


def extract_payment_mode(notes: str | None) -> str:
    if not notes:
        return "Not Paid"
    for line in str(notes).splitlines():
        clean = line.strip()
        if not clean.lower().startswith("payment method:"):
            continue
        raw = clean.split(":", 1)[1].strip()
        if not raw:
            return "Not Paid"
        low = raw.lower()
        if low == "not paid":
            return "Not Paid"
        if low == "cash":
            return "Cash"
        if low == "gpay":
            return "GPay"
        if low == "card":
            return "Card"
        return raw
    return "Not Paid"


def fetch_order_measurements(
    conn,
    customer_id: int,
    order_id: int,
    order_created_at: str | None,
):
    direct_rows = conn.execute(
        "SELECT * FROM measurements WHERE order_id = ? ORDER BY created_at DESC, id DESC",
        (order_id,),
    ).fetchall()
    # if direct_rows:
    #     return direct_rows
    return direct_rows

    if not order_created_at:
        return []

    orders = conn.execute(
        """
        SELECT id, created_at
        FROM orders
        WHERE customer_id = ?
        ORDER BY created_at DESC
        """,
        (customer_id,),
    ).fetchall()

    selected_index = None
    for idx, row in enumerate(orders):
        if int(row["id"]) == int(order_id):
            selected_index = idx
            break

    next_older_created_at = None
    if selected_index is not None and (selected_index + 1) < len(orders):
        next_older_created_at = orders[selected_index + 1]["created_at"]

    if next_older_created_at:
        rows = conn.execute(
            """
            SELECT * FROM measurements
            WHERE customer_id = ?
              AND created_at <= ?
              AND created_at > ?
            ORDER BY created_at DESC
            """,
            (customer_id, order_created_at, next_older_created_at),
        ).fetchall()
    else:
        rows = conn.execute(
            """
            SELECT * FROM measurements
            WHERE customer_id = ?
              AND created_at <= ?
            ORDER BY created_at DESC
            """,
            (customer_id, order_created_at),
        ).fetchall()

    if rows:
        return rows
    return []


def _kind_to_category_subcategory(kind_text: str | None) -> tuple[str, str]:
    text = str(kind_text or "").strip()
    if not text:
        return "", ""
    if "-" in text:
        category_name, subcategory_name = text.split("-", 1)
        return category_name.strip().lower(), subcategory_name.strip().lower()
    return text.lower(), ""


def build_measurement_allowed_map(conn, measurement_rows) -> dict[int, dict]:
    """
    Returns a mapping {measurement_id: {"keys": [...], "labels": [...], "label_map": {...}}} based on the
    configured measurement fields for that measurement's kind (category/subcategory).

    When no config exists for a measurement kind, the ID is omitted so templates/PDF
    can fall back to showing all stored values.
    """
    try:
        rows = conn.execute(
            """
            SELECT
                c.name AS category_name,
                s.name AS subcategory_name,
                f.field_key,
                f.field_label
            FROM measurement_fields f
            JOIN subcategories s ON s.id = f.subcategory_id
            JOIN categories c ON c.id = s.category_id
            ORDER BY c.name, s.name, f.sort_order, f.id
            """
        ).fetchall()
    except Exception:
        rows = []

    group_to_cfg: dict[str, dict] = {}
    sub_to_groups: dict[str, set[str]] = {}
    for row in rows:
        category_name = str(row["category_name"] or "").strip().lower()
        subcategory_name = str(row["subcategory_name"] or "").strip().lower()
        if not subcategory_name:
            continue
        field_key = str(row["field_key"] or "").strip().lower()
        field_label = str(row["field_label"] or "").strip().lower()
        group_key = f"{category_name}::{subcategory_name}"
        cfg = group_to_cfg.setdefault(group_key, {"keys": [], "labels": [], "label_map": {}, "ordered": []})
        if field_key and field_key not in cfg["keys"]:
            cfg["keys"].append(field_key)
        if field_key and field_label and field_key not in cfg["label_map"]:
            cfg["label_map"][field_key] = str(row["field_label"] or "").strip()
        if field_label and field_label not in cfg["labels"]:
            cfg["labels"].append(field_label)
        if field_key:
            existing_keys = {str(item.get("key") or "").strip().lower() for item in (cfg.get("ordered") or [])}
            if field_key not in existing_keys:
                cfg["ordered"].append({"key": field_key, "label": str(row["field_label"] or "").strip()})
        sub_to_groups.setdefault(subcategory_name, set()).add(group_key)

    # Fallback for cases where `kind` has only subcategory text and it is unique.
    for sub_key, group_keys in sub_to_groups.items():
        if len(group_keys) == 1:
            only_key = next(iter(group_keys))
            group_to_cfg[f"*::{sub_key}"] = group_to_cfg[only_key]

    allowed_by_id: dict[int, dict[str, list[str]]] = {}
    for m in measurement_rows or []:
        try:
            mid = int(m["id"])
        except Exception:
            continue
        kind_value = m["kind"] if hasattr(m, "keys") and ("kind" in m.keys()) else ""
        category_key, subcategory_key = _kind_to_category_subcategory(kind_value)
        if not subcategory_key:
            continue
        cfg = (
            group_to_cfg.get(f"{category_key}::{subcategory_key}")
            or group_to_cfg.get(f"*::{subcategory_key}")
        )
        if cfg:
            allowed_by_id[mid] = cfg
    return allowed_by_id


def is_valid_phone(phone: str | None) -> bool:
    text = str(phone or "").strip()
    return bool(re.fullmatch(r"\+?[0-9]+", text))


_UNICODE_FRACTIONS = {
    "\u00bd": "1/2", "\u00bc": "1/4", "\u00be": "3/4",
    "\u2153": "1/3", "\u2154": "2/3",
    "\u215b": "1/8", "\u215c": "3/8", "\u215d": "5/8", "\u215e": "7/8",
}


def parse_measure_value(raw_value: str | None) -> float | None:
    """Accepts decimals (1.5, .5, 1,5) and fractions (1/2, 1 1/2, 1-1/2, 1\u00bd, 21/4)."""
    text = str(raw_value or "").strip()
    if not text:
        return None
    for symbol, frac in _UNICODE_FRACTIONS.items():
        text = text.replace(symbol, " " + frac)
    # ignore trailing inch marks / unit words
    text = re.sub(r"\s*(?:\"|\u2033|\u201d|''|inches|inch|in)\s*$", "", text, flags=re.I)
    normalized = re.sub(r"\s+", " ", text.replace(",", ".")).strip()
    normalized = re.sub(r"^(-?\d+)-(\d+/\d+)$", r"\1 \2", normalized)  # 1-1/2 -> 1 1/2
    if re.fullmatch(r"-?(?:\d+(?:\.\d+)?|\.\d+)", normalized):
        return float(normalized)
    if re.fullmatch(r"-?\d+\s+\d+/\d+|-?\d+/\d+", normalized):
        sign = -1 if normalized.startswith("-") else 1
        body = normalized[1:] if sign < 0 else normalized
        if " " in body:
            whole_text, frac_text = body.split(" ", 1)
            whole = int(whole_text)
        else:
            whole = 0
            frac_text = body
        num_text, den_text = frac_text.split("/", 1)
        den = int(den_text)
        if den == 0:
            return None
        return sign * (whole + int(num_text) / den)
    return None


def norm_phone_digits(value: str | None) -> str:
    return "".join(ch for ch in (value or "") if ch.isdigit())


def normalize_customer_name(value: str | None) -> str:
    text = unicodedata.normalize("NFKC", str(value or ""))
    text = re.sub(r"\s+", " ", text).strip().casefold()
    return text


def find_customer_by_phone(conn, raw_phone: str | None):
    phone_text = str(raw_phone or "").strip()
    if not phone_text:
        return None

    exact = conn.execute(
        "SELECT id, name, phone FROM customers WHERE phone = ?",
        (phone_text,),
    ).fetchone()
    if exact:
        return exact

    target_norm = norm_phone_digits(phone_text)
    if not target_norm:
        return None

    rows = conn.execute("SELECT id, name, phone FROM customers").fetchall()
    full_matches = [row for row in rows if norm_phone_digits(row["phone"]) == target_norm]
    if full_matches:
        return full_matches[0]

    if len(target_norm) >= 10:
        target_last10 = target_norm[-10:]
        last10_matches = [
            row
            for row in rows
            if len(norm_phone_digits(row["phone"])) >= 10
            and norm_phone_digits(row["phone"])[-10:] == target_last10
        ]
        if len(last10_matches) == 1:
            return last10_matches[0]
    return None


def find_customer_by_identity(conn, raw_name: str | None, raw_phone: str | None):
    phone_match = find_customer_by_phone(conn, raw_phone)
    if not phone_match:
        return None

    target_name = normalize_customer_name(raw_name)
    matched_name = normalize_customer_name(phone_match["name"])
    if target_name and matched_name and target_name == matched_name:
        return phone_match

    if target_name:
        exact = conn.execute(
            "SELECT id, name, phone FROM customers WHERE phone = ? AND name = ?",
            (str(raw_phone or "").strip(), str(raw_name or "").strip()),
        ).fetchone()
        if exact:
            return exact

    return phone_match


def fmt_measure(raw_value) -> str:
    """Show a measurement exactly as entered. Fractions/typed text are kept untouched;
    decimals are NOT converted to fractions (0.5 stays 0.5)."""
    text = str(raw_value or "").strip()
    if not text:
        return ""
    if isinstance(raw_value, (int, float)) and not isinstance(raw_value, bool):
        value = float(raw_value)
        out = f"{value:.3f}".rstrip("0").rstrip(".")
        return "0" if out in ("", "-0") else out
    return text


@app.template_filter("fmt_measure")
def jinja_fmt_measure(raw_value) -> str:
    return fmt_measure(raw_value)


QTY_QUANT = Decimal("0.001")


def parse_qty(raw_value, *, default: Decimal | None = Decimal("0")) -> Decimal | None:
    text = str(raw_value or "").strip()
    if not text:
        return default
    try:
        value = Decimal(text)
    except (InvalidOperation, ValueError, TypeError):
        return default
    if value.is_nan() or value.is_infinite():
        return default
    if value < 0:
        value = Decimal("0")
    return value.quantize(QTY_QUANT, rounding=ROUND_HALF_UP)


def fmt_qty(raw_value, *, max_dp: int = 3) -> str:
    if raw_value is None:
        return "-"
    try:
        value = Decimal(str(raw_value).strip())
    except (InvalidOperation, ValueError, TypeError):
        return str(raw_value)
    if value.is_nan() or value.is_infinite():
        return "-"
    if max_dp < 0:
        max_dp = 0
    quant = Decimal("1") if max_dp == 0 else Decimal("1").scaleb(-max_dp)
    value = value.quantize(quant, rounding=ROUND_HALF_UP)
    text = format(value, "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text


@app.template_filter("fmt_qty")
def jinja_fmt_qty(raw_value, max_dp: int = 3) -> str:
    return fmt_qty(raw_value, max_dp=max_dp)


def date_only(value) -> str:
    if value is None:
        return "-"
    if isinstance(value, datetime):
        return value.strftime("%d/%m/%Y")
    if hasattr(value, "year") and hasattr(value, "month") and hasattr(value, "day"):
        try:
            return f"{int(value.day):02d}/{int(value.month):02d}/{int(value.year):04d}"
        except Exception:
            pass
    text = str(value).strip()
    if not text:
        return "-"
    m = re.match(r"^(\d{4}-\d{2}-\d{2})", text)
    if m:
        try:
            return datetime.fromisoformat(m.group(1)).strftime("%d/%m/%Y")
        except ValueError:
            return m.group(1)
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00")).strftime("%d/%m/%Y")
    except ValueError:
        pass
    plain = text.split(" ", 1)[0]
    dmy = re.match(r"^(\d{2})/(\d{2})/(\d{4})$", plain)
    if dmy:
        return plain
    return plain


@app.template_filter("date_only")
def jinja_date_only(value) -> str:
    return date_only(value)


def datetime_display(value) -> str:
    if value is None:
        return "-"
    if isinstance(value, datetime):
        return value.strftime("%d/%m/%Y %H:%M")
    text = str(value).strip()
    if not text:
        return "-"
    m = re.match(r"^(\d{4}-\d{2}-\d{2})[ T](\d{2}:\d{2})", text)
    if m:
        try:
            return datetime.fromisoformat(f"{m.group(1)}T{m.group(2)}").strftime("%d/%m/%Y %H:%M")
        except ValueError:
            return f"{m.group(1)} {m.group(2)}"
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00")).strftime("%d/%m/%Y %H:%M")
    except ValueError:
        pass
    d = date_only(text)
    return d if d != "-" else text


def date_input_value(value) -> str:
    if value is None:
        return ""
    if isinstance(value, datetime):
        return value.strftime("%Y-%m-%d")
    text = str(value).strip()
    if not text:
        return ""
    m = re.match(r"^(\d{4}-\d{2}-\d{2})", text)
    if m:
        return m.group(1)
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00")).strftime("%Y-%m-%d")
    except ValueError:
        return ""


@app.template_filter("date_input")
def jinja_date_input(value) -> str:
    return date_input_value(value)


@app.template_filter("datetime_display")
def jinja_datetime_display(value) -> str:
    return datetime_display(value)


def normalize_payment_mode(mode: str | None, default: str = "Cash") -> str:
    allowed = {"Cash", "GPay", "Card"}
    text = str(mode or "").strip()
    return text if text in allowed else default


def customer_display_id(raw_id: int | None) -> int:
    if not raw_id or raw_id <= 0:
        return 0
    # Some deployments historically started the SQL Server IDENTITY seed at 1000+.
    # Only apply the "-1000" display offset when the table uses the 1000+ namespace
    # exclusively; if both namespaces exist, showing the raw ID avoids duplicates
    # (e.g. id=3 and id=1003 would both render as "3").
    mode = None
    if has_app_context():
        mode = getattr(g, "_customer_id_display_mode", None)
    if mode is None:
        try:
            conn = get_db()
            try:
                row = conn.execute(
                    "SELECT ISNULL(MIN(id), 0) AS min_id, ISNULL(MAX(id), 0) AS max_id FROM customers"
                ).fetchone()
            finally:
                conn.close()
            min_val = int(row["min_id"] or 0) if row else 0
            max_val = int(row["max_id"] or 0) if row else 0
        except Exception:
            min_val = 0
            max_val = 0

        if min_val >= 1000:
            mode = "offset1000"
        elif min_val > 0 and max_val >= 1000:
            mode = "mixed"
        else:
            mode = "raw"

        if has_app_context():
            g._customer_id_display_mode = mode

    if mode == "offset1000" and 1000 <= raw_id < 10000:
        return raw_id - 1000
    return raw_id


@app.route("/customers/lookup")
def customers_lookup():
    phone = request.args.get("phone", "").strip()
    if not phone or not is_valid_phone(phone):
        return jsonify({"found": False})

    conn = get_db()
    row = find_customer_by_phone(conn, phone)
    if not row:
        conn.close()
        return jsonify({"found": False})

    cid = int(row["id"])
    disp_id = customer_display_id(cid)
    next_order_no = generate_order_no(conn, cid)
    conn.close()

    return jsonify(
        {
            "found": True,
            "id": cid,
            "display_id": disp_id,
            "name": row["name"] or "",
            "phone": row["phone"] or "",
            "address": row["address"] or "",
            "notes": row["notes"] or "",
            "next_order_no": next_order_no,
        }
    )


@app.route("/customers/lookup_id")
def customers_lookup_id():
    cid_str = request.args.get("customer_id", "").strip()
    if not cid_str or not cid_str.isdigit():
        return jsonify({"found": False})

    cid = int(cid_str)
    conn = get_db()
    try:
        row = conn.execute(
            "SELECT id, name, phone, address, notes FROM customers WHERE id = ?",
            (cid,),
        ).fetchone()

        if not row and cid < 1000:
            row = conn.execute(
                "SELECT id, name, phone, address, notes FROM customers WHERE id = ?",
                (cid + 1000,),
            ).fetchone()

        if row:
            real_id = int(row["id"])
            disp_id = customer_display_id(real_id)
            next_order_no = generate_order_no(conn, real_id)
            return jsonify(
                {
                    "found": True,
                    "id": real_id,
                    "display_id": disp_id,
                    "name": row["name"] or "",
                    "phone": row["phone"] or "",
                    "address": row["address"] or "",
                    "notes": row["notes"] or "",
                    "next_order_no": next_order_no,
                }
            )
        else:
            next_order_no = generate_order_no(conn, cid)
            return jsonify(
                {
                    "found": False,
                    "customer_id": cid,
                    "next_order_no": next_order_no,
                }
            )
    finally:
        conn.close()


def fmt_id(raw_id: int | str | None, width: int = 4) -> str:
    try:
        value = int(raw_id or 0)
    except (TypeError, ValueError):
        value = 0
    if value <= 0:
        return "-"
    return f"{value:0{width}d}"


@app.template_filter("fmt_id")
def jinja_fmt_id(raw_id: int | str | None, width: int = 4) -> str:
    return fmt_id(raw_id, width)


def fmt_order_id(raw_id: int | str | None, order_type: str | None = None) -> str:
    order_key = str(order_type or "").strip().lower()
    if order_key in {"material", "alteration"}:
        return fmt_id(raw_id, 4)
    return fmt_id(raw_id, 6)


@app.template_filter("fmt_order_id")
def jinja_fmt_order_id(raw_id: int | str | None, order_type: str | None = None) -> str:
    return fmt_order_id(raw_id, order_type)


_PLACEHOLDER_PHONE_RE = re.compile(r"^9\d{17}$")


def display_phone(raw_phone: int | str | None, order_type: str | None = None) -> str:
    phone = str(raw_phone or "").strip()
    if not phone:
        return "-"
    # Hide internal placeholder phone values (used when material purchases are saved without a real mobile).
    # We hide this regardless of order type because the placeholder is unambiguously synthetic.
    if _PLACEHOLDER_PHONE_RE.fullmatch(phone):
        return "-"
    key = str(order_type or "").strip().lower()
    return phone


@app.template_filter("display_phone")
def jinja_display_phone(raw_phone: int | str | None, order_type: str | None = None) -> str:
    return display_phone(raw_phone, order_type)


@app.template_filter("customer_public_id")
def jinja_customer_public_id(raw_id: int | str | None) -> str:
    try:
        value = int(str(raw_id or "").strip())
    except (TypeError, ValueError):
        value = 0
    return str(customer_display_id(value)) if value > 0 else ""



# def init_db() -> None:
#     conn = get_db()
#     cur = conn.cursor()

#     # ---------- Gallery ----------
#     cur.execute("""
#         CREATE TABLE IF NOT EXISTS gallery_categories (
#             id INTEGER PRIMARY KEY AUTOINCREMENT,
#             name TEXT NOT NULL UNIQUE
#         )
#     """)

#     cur.execute("""
#         CREATE TABLE IF NOT EXISTS gallery_items (
#             id INTEGER PRIMARY KEY AUTOINCREMENT,
#             category_id INTEGER NOT NULL,
#             item_name TEXT NOT NULL,
#             image_filename TEXT NOT NULL,
#             created_at TEXT NOT NULL,
#             FOREIGN KEY (category_id) REFERENCES gallery_categories (id)
#         )
#     """)

#     # ---------- Expenses / Salary ----------
#     cur.execute("""
#         CREATE TABLE IF NOT EXISTS expenses (
#             id INTEGER PRIMARY KEY AUTOINCREMENT,
#             expense_no TEXT UNIQUE,
#             expense_name TEXT NOT NULL,
#             amount REAL NOT NULL,
#             created_at TEXT NOT NULL
#         )
#     """)

#     cur.execute("""
#         CREATE TABLE IF NOT EXISTS salaries (
#             id INTEGER PRIMARY KEY AUTOINCREMENT,
#             expense_id INTEGER NOT NULL,
#             staff_no TEXT NOT NULL,
#             shift_no TEXT NOT NULL,
#             salary_amount REAL NOT NULL,
#             created_at TEXT NOT NULL,
#             FOREIGN KEY (expense_id) REFERENCES expenses (id)
#         )
#     """)

#     # ---------- Customers ----------
#     cur.execute("""
#         CREATE TABLE IF NOT EXISTS customers (
#             id INTEGER PRIMARY KEY AUTOINCREMENT,
#             name TEXT NOT NULL,
#             phone TEXT NOT NULL UNIQUE,
#             address TEXT,
#             notes TEXT,
#             created_at TEXT NOT NULL
#         )
#     """)

#     cur.execute("PRAGMA table_info(customers)")
#     if "address" not in [r[1] for r in cur.fetchall()]:
#         cur.execute("ALTER TABLE customers ADD COLUMN address TEXT")

#     # ---------- Orders ----------
#     cur.execute("""
#         CREATE TABLE IF NOT EXISTS orders (
#             id INTEGER PRIMARY KEY AUTOINCREMENT,
#             customer_id INTEGER NOT NULL,
#             due_date TEXT,
#             status TEXT NOT NULL,
#             priority TEXT NOT NULL,
#             assigned_team TEXT,
#             assigned_tailor TEXT,
#             notes TEXT,
#             advance_amount REAL,
#             total_amount REAL,
#             paid_amount REAL,
#             order_type TEXT,
#             order_material_source TEXT,
#             inventory_applied INTEGER,
#             paid_at TEXT,
#             delivered_at TEXT,
#             completed_at TEXT,
#             picked_up_at TEXT,
#             cancelled_at TEXT,
#             created_at TEXT NOT NULL,
#             FOREIGN KEY (customer_id) REFERENCES customers (id)
#         )
#     """)

#     cur.execute("""
#         CREATE TABLE IF NOT EXISTS order_items (
#             id INTEGER PRIMARY KEY AUTOINCREMENT,
#             order_id INTEGER NOT NULL,
#             item_type TEXT NOT NULL,
#             qty INTEGER NOT NULL,
#             notes TEXT,
#             FOREIGN KEY (order_id) REFERENCES orders (id)
#         )
#     """)

#     cur.execute("""
#         CREATE TABLE IF NOT EXISTS order_images (
#             id INTEGER PRIMARY KEY AUTOINCREMENT,
#             order_id INTEGER NOT NULL,
#             filename TEXT NOT NULL,
#             label TEXT,
#             item_type TEXT,
#             FOREIGN KEY (order_id) REFERENCES orders (id)
#         )
#     """)

#     # ---------- Measurements ----------
#     cur.execute("""
#         CREATE TABLE IF NOT EXISTS measurements (
#             id INTEGER PRIMARY KEY AUTOINCREMENT,
#             customer_id INTEGER NOT NULL,
#             kind TEXT NOT NULL,
#             neck REAL,
#             chest REAL,
#             waist REAL,
#             hip REAL,
#             shoulder REAL,
#             sleeve REAL,
#             length REAL,
#             cuff REAL,
#             inseam REAL,
#             outseam REAL,
#             thigh REAL,
#             knee REAL,
#             bottom REAL,
#             assigned_tailor TEXT,
#             notes TEXT,
#             created_at TEXT NOT NULL,
#             FOREIGN KEY (customer_id) REFERENCES customers (id)
#         )
#     """)

#     # ---------- Tailors ----------
#     cur.execute("""
#         CREATE TABLE IF NOT EXISTS tailors (
#             id INTEGER PRIMARY KEY AUTOINCREMENT,
#             tailor_code TEXT UNIQUE,
#             name TEXT NOT NULL,
#             role TEXT NOT NULL,
#             phone TEXT NOT NULL,
#             status TEXT NOT NULL,
#             team TEXT
#         )
#     """)

#     # ---------- Inventory ----------
#     cur.execute("""
#         CREATE TABLE IF NOT EXISTS inventory (
#             id INTEGER PRIMARY KEY AUTOINCREMENT,
#             inventory_code TEXT UNIQUE,
#             name TEXT NOT NULL,
#             supplier TEXT,
#             qty INTEGER NOT NULL DEFAULT 0,
#             updated_at TEXT,
#             uom_id INTEGER
#         )
#     """)
#     cur.execute("PRAGMA table_info(inventory)")
#     inv_cols = [r[1] for r in cur.fetchall()]
#     if "cost_price" not in inv_cols:
#         cur.execute("ALTER TABLE inventory ADD COLUMN cost_price REAL")
#     if "selling_price" not in inv_cols:
#         cur.execute("ALTER TABLE inventory ADD COLUMN selling_price REAL")

#     # ---------- Categories ----------
#     cur.execute("""
#         CREATE TABLE IF NOT EXISTS categories (
#             id INTEGER PRIMARY KEY AUTOINCREMENT,
#             name TEXT NOT NULL UNIQUE,
#             measurement_type TEXT NOT NULL
#         )
#     """)

#     cur.execute("""
#         CREATE TABLE IF NOT EXISTS subcategories (
#             id INTEGER PRIMARY KEY AUTOINCREMENT,
#             category_id INTEGER NOT NULL,
#             name TEXT NOT NULL,
#             UNIQUE(category_id, name),
#             FOREIGN KEY (category_id) REFERENCES categories (id)
#         )
#     """)

#     cur.execute("""
#         CREATE TABLE IF NOT EXISTS measurement_labels (
#             id INTEGER PRIMARY KEY AUTOINCREMENT,
#             category_id INTEGER NOT NULL,
#             subcategory_id INTEGER NOT NULL,
#             label TEXT NOT NULL
#         )
#     """)

#     cur.execute("""
#         CREATE TABLE IF NOT EXISTS measurement_fields (
#             id INTEGER PRIMARY KEY AUTOINCREMENT,
#             subcategory_id INTEGER NOT NULL,
#             field_key TEXT NOT NULL,
#             field_label TEXT NOT NULL,
#             sort_order INTEGER NOT NULL DEFAULT 0,
#             UNIQUE(subcategory_id, field_key)
#         )
#     """)

#     # ---------- Vendors ----------
#     cur.execute("""
#         CREATE TABLE IF NOT EXISTS vendors (
#             id INTEGER PRIMARY KEY AUTOINCREMENT,
#             vendor_code TEXT UNIQUE,
#             name TEXT NOT NULL,
#             phone TEXT,
#             email TEXT,
#             address TEXT,
#             created_at TEXT NOT NULL
#         )
#     """)

#     cur.execute("""
#         CREATE TABLE IF NOT EXISTS vendor_purchase_orders (
#             id INTEGER PRIMARY KEY AUTOINCREMENT,
#             vendor_id INTEGER NOT NULL,
#             total_amount REAL NOT NULL,
#             paid_amount REAL NOT NULL DEFAULT 0,
#             status TEXT NOT NULL,
#             notes TEXT,
#             purchased_at TEXT NOT NULL,
#             created_at TEXT NOT NULL
#         )
#     """)

#     cur.execute("""
#         CREATE TABLE IF NOT EXISTS vendor_purchase_items (
#             id INTEGER PRIMARY KEY AUTOINCREMENT,
#             purchase_id INTEGER NOT NULL,
#             inventory_id INTEGER NOT NULL,
#             uom_id INTEGER,
#             qty REAL NOT NULL,
#             unit_price REAL NOT NULL,
#             line_total REAL NOT NULL
#         )
#     """)
#     cur.execute("PRAGMA table_info(vendor_purchase_items)")
#     vpi_cols = [r[1] for r in cur.fetchall()]
#     if "selling_price" not in vpi_cols:
#         cur.execute("ALTER TABLE vendor_purchase_items ADD COLUMN selling_price REAL")

#     cur.execute("""
#         CREATE TABLE IF NOT EXISTS vendor_purchase_images (
#             id INTEGER PRIMARY KEY AUTOINCREMENT,
#             purchase_id INTEGER NOT NULL,
#             filename TEXT NOT NULL
#         )
#     """)

#     # ---------- UOM ----------
#     cur.execute("""
#         CREATE TABLE IF NOT EXISTS uoms (
#             id INTEGER PRIMARY KEY AUTOINCREMENT,
#             name TEXT NOT NULL UNIQUE
#         )
#     """)

#     # ---------- Requirement Icons ----------
#     # cur.execute("""
#     #     CREATE TABLE IF NOT EXISTS requirement_icons (
#     #         id INTEGER PRIMARY KEY AUTOINCREMENT,
#     #         name TEXT NOT NULL,
#     #         icon TEXT NOT NULL
#     #     )
#     # """)

#     cur.execute("""
#         CREATE TABLE IF NOT EXISTS requirement_icons (
#             id INTEGER PRIMARY KEY AUTOINCREMENT,
#             name TEXT NOT NULL,
#             filename TEXT NOT NULL
#         )
#     """)

#     cur.execute("""
#         CREATE TABLE IF NOT EXISTS app_settings (
#             id INTEGER PRIMARY KEY AUTOINCREMENT,
#             key TEXT NOT NULL UNIQUE,
#             value TEXT
#         )
#     """)
    
#     cur.execute("""
#         CREATE TABLE IF NOT EXISTS order_material_items (
#             id INTEGER PRIMARY KEY AUTOINCREMENT,
#             order_id INTEGER NOT NULL,
#             inventory_id INTEGER NOT NULL,
#             uom_id INTEGER,
#             qty REAL NOT NULL,
#             unit_price REAL,
#             notes TEXT,
#             FOREIGN KEY (order_id) REFERENCES orders (id),
#             FOREIGN KEY (inventory_id) REFERENCES inventory (id),
#             FOREIGN KEY (uom_id) REFERENCES uoms (id)
#         )
#     """)


#     cur.execute("PRAGMA table_info(requirement_icons)")
#     cols = [r[1] for r in cur.fetchall()]
#     if "icon" in cols and "filename" not in cols:
#         cur.execute("ALTER TABLE requirement_icons ADD COLUMN filename TEXT")

#     cur.execute("PRAGMA table_info(order_material_items)")
#     cols = [r[1] for r in cur.fetchall()]
#     if "uom_id" not in cols:
#         cur.execute("ALTER TABLE order_material_items ADD COLUMN uom_id INTEGER")
#     if "unit_price" not in cols:
#         cur.execute("ALTER TABLE order_material_items ADD COLUMN unit_price REAL")
#     if "line_total" not in cols:
#         cur.execute("ALTER TABLE order_material_items ADD COLUMN line_total REAL")

#     cur.execute("PRAGMA table_info(orders)")
#     cols = [r[1] for r in cur.fetchall()]
#     if "customer_display_id" not in cols:
#         cur.execute("ALTER TABLE orders ADD COLUMN customer_display_id INTEGER")

#     def seed_category_with_fields(
#         name: str,
#         measurement_type: str,
#         subcategories: list[str],
#         fields: list[tuple[str, str]],
#     ) -> None:
#         cur.execute(
#             "INSERT OR IGNORE INTO categories (name, measurement_type) VALUES (?, ?)",
#             (name, measurement_type),
#         )
#         row = cur.execute("SELECT id FROM categories WHERE name = ?", (name,)).fetchone()
#         if not row:
#             return
#         category_id = row["id"]
#         for sub_name in subcategories:
#             cur.execute(
#                 "INSERT OR IGNORE INTO subcategories (category_id, name) VALUES (?, ?)",
#                 (category_id, sub_name),
#             )
#             sub_row = cur.execute(
#                 "SELECT id FROM subcategories WHERE category_id = ? AND name = ?",
#                 (category_id, sub_name),
#             ).fetchone()
#             if not sub_row:
#                 continue
#             sub_id = sub_row["id"]
#             for idx, (field_key, field_label) in enumerate(fields):
#                 cur.execute(
#                     """
#                     INSERT OR IGNORE INTO measurement_fields
#                         (subcategory_id, field_key, field_label, sort_order)
#                     VALUES (?, ?, ?, ?)
#                     """,
#                     (sub_id, field_key, field_label, idx),
#                 )

#     coat_subcategories = [
#         "Single Breasted Coat",
#         "Double Breasted Coat",
#         "Blazer",
#         "Long Coat",
#         "Short Coat",
#         "Formal Coat",
#         "Party Wear Coat",
#         "Winter Coat",
#         "Designer Coat",
#     ]
#     safari_subcategories = [
#         "Safari Suit",
#         "Safari Shirt",
#         "Safari Pant",
#         "Full Safari Set",
#         "Half Sleeve Safari",
#         "Full Sleeve Safari",
#         "Formal Safari",
#         "Cotton Safari",
#         "Khaki Safari",
#     ]
#     default_fields = [
#         ("height", "Height"),
#         ("body", "Body"),
#         ("shoulder", "Shoulder"),
#         ("chest", "Chest"),
#         ("waist", "Waist"),
#         ("hip", "Hip"),
#         ("sleeve_length", "Sleeve Length"),
#         ("length", "Length"),
#         ("neck", "Neck"),
#         ("collar", "Collar"),
#     ]

#     seed_category_with_fields("Coat", "Coat", coat_subcategories, default_fields)
#     seed_category_with_fields("Safari", "Safari", safari_subcategories, default_fields)

#     conn.commit()
#     conn.close()
#     conn = get_db()
#     tailor_rows = conn.execute("SELECT id, name FROM tailors").fetchall()
#     conn.close()
#     tailor_map = {row["name"]: row["id"] for row in tailor_rows}

def init_db():
    conn = get_db()
    cur = conn.cursor()

    def create(sql):
        cur.execute(sql)

    # ---------- Helper ----------
    def table_not_exists(name):
        return f"""
        IF NOT EXISTS (SELECT * FROM sys.tables WHERE name = '{name}')
        BEGIN
        """

    def end():
        return "END"

    # ---------- Gallery ----------
    create(f"""
    {table_not_exists('gallery_categories')}
        CREATE TABLE gallery_categories (
            id INT IDENTITY(1,1) PRIMARY KEY,
            name NVARCHAR(255) NOT NULL UNIQUE
        )
    {end()}
    """)

    create(f"""
    {table_not_exists('gallery_items')}
        CREATE TABLE gallery_items (
            id INT IDENTITY(1,1) PRIMARY KEY,
            category_id INT NOT NULL,
            item_name NVARCHAR(255) NOT NULL,
            image_filename NVARCHAR(255) NOT NULL,
            created_at DATETIME2 NOT NULL,
            FOREIGN KEY (category_id) REFERENCES gallery_categories(id)
        )
    {end()}
    """)

    # ---------- Expenses ----------
    create(f"""
    {table_not_exists('expenses')}
        CREATE TABLE expenses (
            id INT IDENTITY(1,1) PRIMARY KEY,
            expense_no NVARCHAR(100) UNIQUE,
            expense_name NVARCHAR(255) NOT NULL,
            amount DECIMAL(10,2) NOT NULL,
            created_at DATETIME2 NOT NULL,
            workspace NVARCHAR(20) NOT NULL CONSTRAINT DF_expenses_workspace DEFAULT 'showroom',
            paid_to NVARCHAR(255) NULL
        )
    {end()}
    """)

    create(f"""
    {table_not_exists('salaries')}
        CREATE TABLE salaries (
            id INT IDENTITY(1,1) PRIMARY KEY,
            expense_id INT NOT NULL,
            staff_no NVARCHAR(100) NOT NULL,
            shift_no NVARCHAR(100) NOT NULL,
            salary_amount DECIMAL(10,2) NOT NULL,
            created_at DATETIME2 NOT NULL,
            FOREIGN KEY (expense_id) REFERENCES expenses(id)
        )
    {end()}
    """)

    # ---------- Customers ----------
    create(f"""
    {table_not_exists('customers')}
        CREATE TABLE customers (
            id INT IDENTITY(1,1) PRIMARY KEY,
            customer_code NVARCHAR(20) NULL,
            name NVARCHAR(255) NOT NULL,
            phone NVARCHAR(50) NOT NULL UNIQUE,
            address NVARCHAR(MAX),
            notes NVARCHAR(MAX),
            created_at DATETIME2 NOT NULL
        )
    {end()}
    """)

    # ---------- Orders ----------
    create(f"""
    {table_not_exists('orders')}
        CREATE TABLE orders (
            id INT IDENTITY(1,1) PRIMARY KEY,
            customer_id INT NOT NULL,
            due_date DATETIME2,
            status NVARCHAR(50) NOT NULL,
            priority NVARCHAR(50) NOT NULL,
            assigned_team NVARCHAR(100),
            assigned_tailor NVARCHAR(100),
            notes NVARCHAR(MAX),
            advance_amount DECIMAL(10,2),
            discount_amount DECIMAL(10,2),
            total_amount DECIMAL(10,2),
            taxable_amount DECIMAL(10,2),
            gst_percent DECIMAL(10,2),
            gst_amount DECIMAL(10,2),
            cgst_percent DECIMAL(10,2),
            cgst_amount DECIMAL(10,2),
            sgst_percent DECIMAL(10,2),
            sgst_amount DECIMAL(10,2),
            paid_amount DECIMAL(10,2),
            order_type NVARCHAR(50),
            order_material_source NVARCHAR(50),
            inventory_applied BIT,
            paid_at DATETIME2,
            delivered_at DATETIME2,
            completed_at DATETIME2,
            picked_up_at DATETIME2,
            cancelled_at DATETIME2,
            created_at DATETIME2 NOT NULL,
            customer_display_id INT,
            invoice_id NVARCHAR(20),
            FOREIGN KEY (customer_id) REFERENCES customers(id)
        )
    {end()}
    """)

    # ---------- Order Items ----------
    create(f"""
    {table_not_exists('order_items')}
        CREATE TABLE order_items (
            id INT IDENTITY(1,1) PRIMARY KEY,
            order_id INT NOT NULL,
            item_type NVARCHAR(100) NOT NULL,
            qty INT NOT NULL,
            unit_price DECIMAL(10,2) NULL,
            line_total DECIMAL(10,2) NULL,
            notes NVARCHAR(MAX),
            FOREIGN KEY (order_id) REFERENCES orders(id)
        )
    {end()}
    """)

    create(f"""
    {table_not_exists('order_images')}
        CREATE TABLE order_images (
            id INT IDENTITY(1,1) PRIMARY KEY,
            order_id INT NOT NULL,
            filename NVARCHAR(255) NOT NULL,
            label NVARCHAR(255),
            item_type NVARCHAR(100),
            FOREIGN KEY (order_id) REFERENCES orders(id)
        )
    {end()}
    """)

    # ---------- Measurements ----------
    create(f"""
    {table_not_exists('measurements')}
        CREATE TABLE measurements (
            id INT IDENTITY(1,1) PRIMARY KEY,
            customer_id INT NOT NULL,
            order_id INT NULL,
            measure_status NVARCHAR(50),
            kind NVARCHAR(100) NOT NULL,
            neck FLOAT,
            chest FLOAT,
            waist FLOAT,
            hip FLOAT,
            shoulder FLOAT,
            sleeve FLOAT,
            length FLOAT,
            cuff FLOAT,
            inseam FLOAT,
            outseam FLOAT,
            thigh FLOAT,
            knee FLOAT,
            bottom FLOAT,
            assigned_tailor NVARCHAR(100),
            notes NVARCHAR(MAX),
            created_at DATETIME2 NOT NULL,
            FOREIGN KEY (customer_id) REFERENCES customers(id)
        )
    {end()}
    """)

    # ---------- Tailors ----------
    create(f"""
    {table_not_exists('tailors')}
        CREATE TABLE tailors (
            id INT IDENTITY(1,1) PRIMARY KEY,
            tailor_code NVARCHAR(50) UNIQUE,
            name NVARCHAR(255) NOT NULL,
            role NVARCHAR(100) NOT NULL,
            phone NVARCHAR(50) NOT NULL,
            status NVARCHAR(50) NOT NULL,
            team NVARCHAR(100),
            workspace NVARCHAR(20) NOT NULL CONSTRAINT DF_tailors_workspace DEFAULT 'showroom',
            staff_type NVARCHAR(20) NOT NULL CONSTRAINT DF_tailors_staff_type DEFAULT 'Full Time',
            initial_salary DECIMAL(12,2) NOT NULL CONSTRAINT DF_tailors_initial_salary DEFAULT (0),
            joining_date DATE NULL
        )
    {end()}
    """)

    create(f"""
    {table_not_exists('staff_attendance')}
        CREATE TABLE staff_attendance (
            id INT IDENTITY(1,1) PRIMARY KEY,
            staff_id INT NOT NULL,
            attendance_date DATE NOT NULL,
            status NVARCHAR(10) NOT NULL,
            deduction_applied BIT NOT NULL CONSTRAINT DF_staff_attendance_deduction DEFAULT 0,
            deduction_amount DECIMAL(12,2) NOT NULL CONSTRAINT DF_staff_attendance_deduction_amount DEFAULT (0),
            created_at DATETIME2 NOT NULL CONSTRAINT DF_staff_attendance_created DEFAULT SYSDATETIME(),
            CONSTRAINT UQ_staff_attendance_staff_date UNIQUE (staff_id, attendance_date),
            CONSTRAINT CK_staff_attendance_status CHECK (status IN ('Present', 'Absent')),
            FOREIGN KEY (staff_id) REFERENCES tailors(id)
        )
    {end()}
    """)

    # ---------- Inventory ----------
    create(f"""
    {table_not_exists('inventory')}
        CREATE TABLE inventory (
            id INT IDENTITY(1,1) PRIMARY KEY,
            inventory_code NVARCHAR(50) UNIQUE,
            name NVARCHAR(255) NOT NULL,
            category_id INT,
            supplier NVARCHAR(255),
            qty DECIMAL(18,3) NOT NULL CONSTRAINT DF_inventory_qty DEFAULT (0),
            updated_at DATETIME2,
            uom_id INT,
            is_deleted BIT NOT NULL DEFAULT 0,
            cost_price DECIMAL(10,2),
            selling_price DECIMAL(10,2)
        )
    {end()}
    """)

    create("""
    IF OBJECT_ID('inventory', 'U') IS NOT NULL
    BEGIN
        IF EXISTS (
            SELECT 1
            FROM INFORMATION_SCHEMA.COLUMNS
            WHERE TABLE_NAME = 'inventory'
              AND COLUMN_NAME = 'qty'
              AND (
                    DATA_TYPE NOT IN ('decimal', 'numeric')
                    OR ISNULL(NUMERIC_SCALE, 0) < 3
                  )
        )
        BEGIN
            DECLARE @df sysname;
            SELECT @df = dc.name
            FROM sys.default_constraints dc
            JOIN sys.columns c ON c.default_object_id = dc.object_id
            JOIN sys.tables t ON t.object_id = c.object_id
            WHERE t.name = 'inventory' AND c.name = 'qty';

            IF @df IS NOT NULL
                EXEC('ALTER TABLE [inventory] DROP CONSTRAINT [' + @df + ']');

            ALTER TABLE [inventory] ALTER COLUMN [qty] DECIMAL(18,3) NOT NULL;

            IF NOT EXISTS (
                SELECT 1
                FROM sys.default_constraints dc
                JOIN sys.columns c ON c.default_object_id = dc.object_id
                JOIN sys.tables t ON t.object_id = c.object_id
                WHERE t.name = 'inventory' AND c.name = 'qty'
            )
                ALTER TABLE [inventory] ADD CONSTRAINT [DF_inventory_qty] DEFAULT (0) FOR [qty];
        END
    END
    """)

    # ---------- Categories ----------
    create(f"""
    {table_not_exists('categories')}
        CREATE TABLE categories (
            id INT IDENTITY(1,1) PRIMARY KEY,
            name NVARCHAR(255) NOT NULL UNIQUE,
            measurement_type NVARCHAR(100) NOT NULL,
            sort_order INT NOT NULL DEFAULT 0
        )
    {end()}
    """)

    create(f"""
    {table_not_exists('subcategories')}
        CREATE TABLE subcategories (
            id INT IDENTITY(1,1) PRIMARY KEY,
            category_id INT NOT NULL,
            name NVARCHAR(255) NOT NULL,
            CONSTRAINT uq_sub UNIQUE(category_id, name),
            FOREIGN KEY (category_id) REFERENCES categories(id)
        )
    {end()}
    """)

    create(f"""
    {table_not_exists('measurement_fields')}
        CREATE TABLE measurement_fields (
            id INT IDENTITY(1,1) PRIMARY KEY,
            subcategory_id INT NOT NULL,
            field_key NVARCHAR(100) NOT NULL,
            field_label NVARCHAR(255) NOT NULL,
            sort_order INT NOT NULL DEFAULT 0,
            CONSTRAINT uq_fields UNIQUE(subcategory_id, field_key)
        )
    {end()}
    """)

    create(f"""
    {table_not_exists('requirement_icons')}
        CREATE TABLE requirement_icons (
            id INT IDENTITY(1,1) PRIMARY KEY,
            name NVARCHAR(255) NOT NULL UNIQUE,
            category_id INT NULL,
            filename NVARCHAR(255) NOT NULL,
            sort_order INT NOT NULL DEFAULT 0
        )
    {end()}
    """)

    # ---------- Vendors ----------
    create(f"""
    {table_not_exists('vendors')}
        CREATE TABLE vendors (
            id INT IDENTITY(1,1) PRIMARY KEY,
            vendor_code NVARCHAR(50) UNIQUE,
            name NVARCHAR(255) NOT NULL,
            phone NVARCHAR(50),
            email NVARCHAR(255),
            address NVARCHAR(MAX),
            created_at DATETIME2 NOT NULL
        )
    {end()}
    """)

    # ---------- UOM ----------
    create(f"""
    {table_not_exists('uoms')}
        CREATE TABLE uoms (
            id INT IDENTITY(1,1) PRIMARY KEY,
            name NVARCHAR(100) NOT NULL UNIQUE
        )
    {end()}
    """)

    create(f"""
    {table_not_exists('order_material_items')}
        CREATE TABLE order_material_items (
            id INT IDENTITY(1,1) PRIMARY KEY,
            order_id INT NOT NULL,
            inventory_id INT NOT NULL,
            uom_id INT NULL,
            qty DECIMAL(18,3) NOT NULL,
            unit_price DECIMAL(10,2) NULL,
            line_total DECIMAL(10,2) NULL,
            notes NVARCHAR(MAX) NULL,
            CONSTRAINT FK_order_material_items_orders
                FOREIGN KEY (order_id) REFERENCES orders(id),
            CONSTRAINT FK_order_material_items_inventory
                FOREIGN KEY (inventory_id) REFERENCES inventory(id),
            CONSTRAINT FK_order_material_items_uoms
                FOREIGN KEY (uom_id) REFERENCES uoms(id)
        )
    {end()}
    """)

    create(f"""
    {table_not_exists('vendor_purchase_orders')}
        CREATE TABLE vendor_purchase_orders (
            id INT IDENTITY(1,1) PRIMARY KEY,
            purchase_no NVARCHAR(20) NULL,
            vendor_id INT NOT NULL,
            total_amount DECIMAL(10,2) NOT NULL,
            paid_amount DECIMAL(10,2) NOT NULL CONSTRAINT DF_vendor_purchase_orders_paid DEFAULT (0),
            status NVARCHAR(20) NOT NULL,
            payment_mode NVARCHAR(20) NULL,
            notes NVARCHAR(MAX) NULL,
            purchased_at DATETIME2 NOT NULL,
            created_at DATETIME2 NOT NULL,
            CONSTRAINT FK_vendor_purchase_orders_vendors
                FOREIGN KEY (vendor_id) REFERENCES vendors(id)
        )
    {end()}
    """)

    create(f"""
    {table_not_exists('vendor_purchase_items')}
        CREATE TABLE vendor_purchase_items (
            id INT IDENTITY(1,1) PRIMARY KEY,
            purchase_id INT NOT NULL,
            inventory_id INT NOT NULL,
            uom_id INT NULL,
            qty DECIMAL(18,3) NOT NULL,
            unit_price DECIMAL(10,2) NOT NULL,
            selling_price DECIMAL(10,2) NULL,
            line_total DECIMAL(10,2) NOT NULL,
            item_name_snapshot NVARCHAR(255) NULL,
            CONSTRAINT FK_vendor_purchase_items_orders
                FOREIGN KEY (purchase_id) REFERENCES vendor_purchase_orders(id),
            CONSTRAINT FK_vendor_purchase_items_inventory
                FOREIGN KEY (inventory_id) REFERENCES inventory(id),
            CONSTRAINT FK_vendor_purchase_items_uoms
                FOREIGN KEY (uom_id) REFERENCES uoms(id)
        )
    {end()}
    """)

    create(f"""
    {table_not_exists('vendor_purchase_images')}
        CREATE TABLE vendor_purchase_images (
            id INT IDENTITY(1,1) PRIMARY KEY,
            purchase_id INT NOT NULL,
            filename NVARCHAR(255) NOT NULL,
            CONSTRAINT FK_vendor_purchase_images_orders
                FOREIGN KEY (purchase_id) REFERENCES vendor_purchase_orders(id)
        )
    {end()}
    """)

    # ---------- App Settings ----------
    create(f"""
    {table_not_exists('app_settings')}
        CREATE TABLE app_settings (
            id INT IDENTITY(1,1) PRIMARY KEY,
            [key] NVARCHAR(100) NOT NULL UNIQUE,
            value NVARCHAR(MAX)
        )
    {end()}
    """)

    create(f"""
    {table_not_exists('order_notifications')}
        CREATE TABLE order_notifications (
            id INT IDENTITY(1,1) PRIMARY KEY,
            order_id INT NOT NULL,
            event_type NVARCHAR(50) NOT NULL,
            message NVARCHAR(255),
            event_time DATETIME2 NOT NULL,
            is_read BIT NOT NULL DEFAULT 0,
            created_at DATETIME2 NOT NULL,
            CONSTRAINT uq_order_notifications UNIQUE(order_id, event_type),
            FOREIGN KEY (order_id) REFERENCES orders(id)
        )
    {end()}
    """)

    # ---------- Category name normalization ----------
    # Keep user-defined names (e.g. Shirt, Pant) instead of numeric IDs.
    create("""
    UPDATE categories
    SET name = 'Shirt'
    WHERE UPPER(LTRIM(RTRIM(name))) = 'S001'
    """)

    create("""
    UPDATE categories
    SET name = 'Pant'
    WHERE UPPER(LTRIM(RTRIM(name))) = 'P001'
    """)

    create("""
    UPDATE order_items
    SET item_type = REPLACE(
        REPLACE(
            REPLACE(
                REPLACE(item_type, 'S001 -', 'Shirt -'),
                'P001 -', 'Pant -'
            ),
            'S001', 'Shirt'
        ),
        'P001', 'Pant'
    )
    WHERE item_type LIKE '%S001%' OR item_type LIKE '%P001%'
    """)

    create("""
    UPDATE measurements
    SET kind = REPLACE(
        REPLACE(
            REPLACE(
                REPLACE(kind, 'S001 -', 'Shirt -'),
                'P001 -', 'Pant -'
            ),
            'S001', 'Shirt'
        ),
        'P001', 'Pant'
    )
    WHERE kind LIKE '%S001%' OR kind LIKE '%P001%'
    """)

    create("""
    UPDATE order_images
    SET item_type = REPLACE(
        REPLACE(
            REPLACE(
                REPLACE(item_type, 'S001 -', 'Shirt -'),
                'P001 -', 'Pant -'
            ),
            'S001', 'Shirt'
        ),
        'P001', 'Pant'
    )
    WHERE item_type LIKE '%S001%' OR item_type LIKE '%P001%'
    """)

    # ---------- Schema updates ----------
    create("""
    IF COL_LENGTH('customers', 'customer_code') IS NULL
    BEGIN
        ALTER TABLE customers ADD customer_code NVARCHAR(20) NULL
    END
    """)

    create("""
    IF COL_LENGTH('tailors', 'workspace') IS NULL
    BEGIN
        ALTER TABLE tailors ADD workspace NVARCHAR(20) NOT NULL
            CONSTRAINT DF_tailors_workspace DEFAULT 'showroom'
    END
    """)

    create("""
    IF COL_LENGTH('tailors', 'staff_type') IS NULL
    BEGIN
        ALTER TABLE tailors ADD staff_type NVARCHAR(20) NOT NULL
            CONSTRAINT DF_tailors_staff_type DEFAULT 'Full Time'
    END
    """)

    create("""
    IF COL_LENGTH('tailors', 'initial_salary') IS NULL
    BEGIN
        ALTER TABLE tailors ADD initial_salary DECIMAL(12,2) NOT NULL
            CONSTRAINT DF_tailors_initial_salary DEFAULT (0)
    END
    """)

    create("""
    IF COL_LENGTH('tailors', 'joining_date') IS NULL
    BEGIN
        ALTER TABLE tailors ADD joining_date DATE NULL
    END
    """)

    create("""
    IF COL_LENGTH('expenses', 'workspace') IS NULL
    BEGIN
        ALTER TABLE expenses ADD workspace NVARCHAR(20) NOT NULL
            CONSTRAINT DF_expenses_workspace DEFAULT 'showroom'
    END
    """)

    create("""
    IF COL_LENGTH('expenses', 'paid_to') IS NULL
    BEGIN
        ALTER TABLE expenses ADD paid_to NVARCHAR(255) NULL
    END
    """)

    create("""
    IF COL_LENGTH('customers', 'customer_code') IS NOT NULL
    BEGIN
        EXEC('UPDATE customers SET customer_code = CAST(id AS NVARCHAR(20)) WHERE customer_code IS NULL')
    END
    """)

    create("""
    IF COL_LENGTH('measurements', 'raw_values') IS NULL
    BEGIN
        ALTER TABLE measurements ADD raw_values NVARCHAR(MAX) NULL
    END
    """)

    create("""
    IF COL_LENGTH('orders', 'order_no') IS NULL
    BEGIN
        ALTER TABLE orders ADD order_no NVARCHAR(20) NULL
    END
    """)

    create("""
    IF COL_LENGTH('orders', 'order_type_seq') IS NULL
    BEGIN
        ALTER TABLE orders ADD order_type_seq INT NULL
    END
    """)

    create("""
    IF COL_LENGTH('orders', 'invoice_id') IS NULL
    BEGIN
        ALTER TABLE orders ADD invoice_id NVARCHAR(20) NULL
    END
    """)

    create("""
    IF COL_LENGTH('orders', 'customer_display_id') IS NULL
    BEGIN
        ALTER TABLE orders ADD customer_display_id INT NULL
    END
    """)

    create("""
    IF COL_LENGTH('orders', 'discount_amount') IS NULL
    BEGIN
        ALTER TABLE orders ADD discount_amount DECIMAL(10,2) NULL
    END
    """)

    create("""
    IF COL_LENGTH('orders', 'taxable_amount') IS NULL
    BEGIN
        ALTER TABLE orders ADD taxable_amount DECIMAL(10,2) NULL
    END
    """)

    create("""
    IF COL_LENGTH('orders', 'gst_percent') IS NULL
    BEGIN
        ALTER TABLE orders ADD gst_percent DECIMAL(10,2) NULL
    END
    """)

    create("""
    IF COL_LENGTH('orders', 'gst_amount') IS NULL
    BEGIN
        ALTER TABLE orders ADD gst_amount DECIMAL(10,2) NULL
    END
    """)

    create("""
    IF COL_LENGTH('orders', 'cgst_percent') IS NULL
    BEGIN
        ALTER TABLE orders ADD cgst_percent DECIMAL(10,2) NULL
    END
    """)

    create("""
    IF COL_LENGTH('orders', 'cgst_amount') IS NULL
    BEGIN
        ALTER TABLE orders ADD cgst_amount DECIMAL(10,2) NULL
    END
    """)

    create("""
    IF COL_LENGTH('orders', 'sgst_percent') IS NULL
    BEGIN
        ALTER TABLE orders ADD sgst_percent DECIMAL(10,2) NULL
    END
    """)

    create("""
    IF COL_LENGTH('orders', 'sgst_amount') IS NULL
    BEGIN
        ALTER TABLE orders ADD sgst_amount DECIMAL(10,2) NULL
    END
    """)

    create("""
    IF COL_LENGTH('inventory', 'category_id') IS NULL
    BEGIN
        ALTER TABLE inventory ADD category_id INT NULL
    END
    """)

    create("""
    IF COL_LENGTH('inventory', 'is_deleted') IS NULL
    BEGIN
        ALTER TABLE inventory ADD is_deleted BIT NOT NULL DEFAULT 0
    END
    """)

    create("""
    IF COL_LENGTH('order_items', 'unit_price') IS NULL
    BEGIN
        ALTER TABLE order_items ADD unit_price DECIMAL(10,2) NULL
    END
    """)

    create("""
    IF COL_LENGTH('order_items', 'line_total') IS NULL
    BEGIN
        ALTER TABLE order_items ADD line_total DECIMAL(10,2) NULL
    END
    """)

    create("""
    UPDATE orders
    SET customer_display_id = CASE
        WHEN customer_display_id IS NULL THEN CASE WHEN customer_id >= 1000 THEN customer_id - 1000 ELSE customer_id END
        WHEN customer_display_id >= 1000 THEN customer_display_id - 1000
        ELSE customer_display_id
    END
    WHERE customer_display_id IS NULL OR customer_display_id >= 1000
    """)

    create("""
    ;WITH ranked AS (
        SELECT id,
               ROW_NUMBER() OVER (
                   PARTITION BY LOWER(ISNULL(order_type, ''))
                   ORDER BY id ASC
               ) AS rn
        FROM orders
    )
    UPDATE o
    SET order_type_seq = r.rn
    FROM orders o
    JOIN ranked r ON r.id = o.id
    WHERE o.order_type_seq IS NULL
    """)

    # Normalize order numbers per order type:
    # - Tailoring: 1,2,3...
    # - Alteration: 1,2,3... (separate sequence from tailoring)
    # - Material: M1,M2...
    create("""
    UPDATE o
    SET o.order_no = CASE
        WHEN LOWER(ISNULL(o.order_type, '')) = 'material'
            THEN 'M' + CAST(o.order_type_seq AS NVARCHAR(20))
        ELSE CAST(o.order_type_seq AS NVARCHAR(20))
    END
    FROM orders o
    WHERE o.order_type_seq IS NOT NULL
      AND (
          o.order_no IS NULL
          OR LTRIM(RTRIM(o.order_no)) = ''
          OR (
              LOWER(ISNULL(o.order_type, '')) = 'material'
              AND LTRIM(RTRIM(ISNULL(o.order_no, ''))) <> ('M' + CAST(o.order_type_seq AS NVARCHAR(20)))
          )
          OR (
              LOWER(ISNULL(o.order_type, '')) IN ('tailoring', 'alteration')
              AND LTRIM(RTRIM(ISNULL(o.order_no, ''))) <> CAST(o.order_type_seq AS NVARCHAR(20))
          )
      )
    """)

    create("""
    IF COL_LENGTH('measurements', 'order_id') IS NULL
    BEGIN
        ALTER TABLE measurements ADD order_id INT NULL
    END
    """)

    create("""
    IF COL_LENGTH('measurements', 'measure_status') IS NULL
    BEGIN
        ALTER TABLE measurements ADD measure_status NVARCHAR(50) NULL
    END
    """)

    create("""
    UPDATE m
    SET m.measure_status = ISNULL(NULLIF(LTRIM(RTRIM(o.status)), ''), 'In-Progress')
    FROM measurements m
    JOIN orders o ON o.id = m.order_id
    WHERE m.measure_status IS NULL
    """)

    create("""
    IF COL_LENGTH('categories', 'sort_order') IS NULL
    BEGIN
        ALTER TABLE categories ADD sort_order INT NOT NULL DEFAULT 0
    END
    """)

    create("""
    IF OBJECT_ID('requirement_icons', 'U') IS NOT NULL
       AND COL_LENGTH('requirement_icons', 'sort_order') IS NULL
    BEGIN
        ALTER TABLE requirement_icons ADD sort_order INT NOT NULL DEFAULT 0
    END
    """)

    create("""
    IF OBJECT_ID('requirement_icons', 'U') IS NOT NULL
       AND COL_LENGTH('requirement_icons', 'category_id') IS NULL
    BEGIN
        ALTER TABLE requirement_icons ADD category_id INT NULL
    END
    """)

    create("""
    IF COL_LENGTH('categories', 'sort_order') IS NOT NULL
    BEGIN
        ;WITH ordered AS (
            SELECT id, ROW_NUMBER() OVER (ORDER BY ISNULL(sort_order, 0), id) - 1 AS rn
            FROM categories
        )
        UPDATE c
        SET sort_order = o.rn
        FROM categories c
        JOIN ordered o ON o.id = c.id
    END
    """)

    create("""
    IF OBJECT_ID('requirement_icons', 'U') IS NOT NULL
       AND COL_LENGTH('requirement_icons', 'sort_order') IS NOT NULL
    BEGIN
        ;WITH ordered AS (
            SELECT id, ROW_NUMBER() OVER (ORDER BY ISNULL(sort_order, 0), id) - 1 AS rn
            FROM requirement_icons
        )
        UPDATE r
        SET sort_order = o.rn
        FROM requirement_icons r
        JOIN ordered o ON o.id = r.id
    END
    """)

    create("""
    ;WITH base AS (
        SELECT 'T' AS pfx,
               ISNULL(MAX(
                   CASE
                       WHEN order_no LIKE 'T%' THEN TRY_CAST(SUBSTRING(order_no, 2, 20) AS INT)
                       ELSE TRY_CAST(order_no AS INT)
                   END
               ), 0) AS max_num
        FROM orders
        WHERE LOWER(ISNULL(order_type, '')) = 'tailoring'
          AND (
              order_no LIKE 'T%'
              OR TRY_CAST(order_no AS INT) IS NOT NULL
          )
        UNION ALL
        SELECT 'A' AS pfx, ISNULL(MAX(TRY_CAST(SUBSTRING(order_no, 2, 20) AS INT)), 0) AS max_num
        FROM orders WHERE order_no LIKE 'A%'
        UNION ALL
        SELECT 'M' AS pfx, ISNULL(MAX(TRY_CAST(SUBSTRING(order_no, 2, 20) AS INT)), 0) AS max_num
        FROM orders WHERE order_no LIKE 'M%'
    ),
    pending AS (
        SELECT
            o.id,
            CASE
                WHEN LOWER(ISNULL(o.order_type, '')) = 'tailoring' THEN 'T'
                WHEN LOWER(ISNULL(o.order_type, '')) = 'alteration' THEN 'A'
                ELSE 'M'
            END AS pfx,
            ROW_NUMBER() OVER (
                PARTITION BY
                    CASE
                        WHEN LOWER(ISNULL(o.order_type, '')) = 'tailoring' THEN 'T'
                        WHEN LOWER(ISNULL(o.order_type, '')) = 'alteration' THEN 'A'
                        ELSE 'M'
                    END
                ORDER BY o.created_at, o.id
            ) AS rn
        FROM orders o
        WHERE o.order_no IS NULL OR LTRIM(RTRIM(o.order_no)) = ''
    )
    UPDATE o
    SET o.order_no = CASE
        WHEN p.pfx = 'T' THEN RIGHT('000000' + CAST((b.max_num + p.rn) AS VARCHAR(10)), 6)
        ELSE p.pfx + RIGHT('0000' + CAST((b.max_num + p.rn) AS VARCHAR(10)), 4)
    END
    FROM orders o
    JOIN pending p ON p.id = o.id
    JOIN base b ON b.pfx = p.pfx
    """)

    create("""
    IF OBJECT_ID('vendor_purchase_orders', 'U') IS NOT NULL
       AND COL_LENGTH('vendor_purchase_orders', 'purchase_no') IS NULL
    BEGIN
        ALTER TABLE vendor_purchase_orders ADD purchase_no NVARCHAR(20) NULL
    END
    """)

    create("""
    IF OBJECT_ID('vendor_purchase_orders', 'U') IS NOT NULL
       AND COL_LENGTH('vendor_purchase_orders', 'payment_mode') IS NULL
    BEGIN
        ALTER TABLE vendor_purchase_orders ADD payment_mode NVARCHAR(20) NULL
    END
    """)

    create("""
    IF OBJECT_ID('vendor_purchase_items', 'U') IS NOT NULL
       AND COL_LENGTH('vendor_purchase_items', 'item_name_snapshot') IS NULL
    BEGIN
        ALTER TABLE vendor_purchase_items ADD item_name_snapshot NVARCHAR(255) NULL
    END
    """)

    create("""
    IF OBJECT_ID('vendor_purchase_orders', 'U') IS NOT NULL
    BEGIN
        ;WITH base AS (
            SELECT ISNULL(MAX(TRY_CAST(SUBSTRING(purchase_no, 2, 20) AS INT)), 0) AS max_num
            FROM vendor_purchase_orders
            WHERE purchase_no LIKE 'M%'
        ),
        pending AS (
            SELECT
                vpo.id,
                ROW_NUMBER() OVER (ORDER BY vpo.purchased_at, vpo.id) AS rn
            FROM vendor_purchase_orders vpo
            WHERE vpo.purchase_no IS NULL OR LTRIM(RTRIM(vpo.purchase_no)) = ''
        )
        UPDATE vpo
        SET vpo.purchase_no = 'M' + RIGHT('0000' + CAST((b.max_num + p.rn) AS VARCHAR(10)), 4)
        FROM vendor_purchase_orders vpo
        JOIN pending p ON p.id = vpo.id
        CROSS JOIN base b
    END
    """)

    create("""
    IF OBJECT_ID('vendor_purchase_orders', 'U') IS NOT NULL
    BEGIN
        UPDATE vendor_purchase_orders
        SET payment_mode = 'Cash'
        WHERE payment_mode IS NULL OR LTRIM(RTRIM(payment_mode)) = ''
    END
    """)

    create("""
    IF OBJECT_ID('vendor_purchase_items', 'U') IS NOT NULL
       AND OBJECT_ID('inventory', 'U') IS NOT NULL
    BEGIN
        UPDATE vpi
        SET item_name_snapshot = i.name
        FROM vendor_purchase_items vpi
        LEFT JOIN inventory i ON i.id = vpi.inventory_id
        WHERE vpi.item_name_snapshot IS NULL OR LTRIM(RTRIM(vpi.item_name_snapshot)) = ''
    END
    """)

    create("""
    IF OBJECT_ID('order_notifications', 'U') IS NOT NULL
    BEGIN
        INSERT INTO order_notifications (order_id, event_type, message, event_time, created_at)
        SELECT
            o.id,
            'completed',
            'Order completed',
            ISNULL(o.completed_at, o.created_at),
            ISNULL(o.completed_at, o.created_at)
        FROM orders o
        WHERE LOWER(ISNULL(o.status, '')) = 'completed'
          AND NOT EXISTS (
              SELECT 1
              FROM order_notifications n
              WHERE n.order_id = o.id
                AND n.event_type = 'completed'
          )
    END
    """)

    conn.commit()
    conn.close()


@app.before_request
def ensure_db_ready() -> None:
    global _db_ready
    if not _db_ready:
        init_db()
        # Migrate any legacy plain-integer order_no values to CustomerID/N format.
        try:
            _mig_conn = get_db()
            migrate_order_nos_to_customer_based(_mig_conn)
            _mig_conn.close()
        except Exception:
            pass
        _db_ready = True


@app.before_request
def require_login():
    public_endpoints = {"login", "logout", "static", "fonts", "branding_asset"}
    endpoint = request.endpoint or ""
    if endpoint in public_endpoints:
        return None
    if endpoint.startswith("static"):
        return None
    if session.get("is_authenticated"):
        return None
    return redirect(url_for("login", next=request.path))


@app.route("/_whoami")
def whoami():
    """Diagnostic: shows which app.py / folders the RUNNING app is using."""
    lines = [
        "app.py file      : " + os.path.abspath(__file__),
        "APP_DIR          : " + str(APP_DIR),
        "frozen (.exe)    : " + str(bool(getattr(sys, "frozen", False))),
        "templates folder : " + str(app.template_folder and os.path.join(app.root_path, app.template_folder)),
        "static folder    : " + str(app.static_folder),
        "fmt_measure(0.5) : " + fmt_measure(0.5) + "   (new version prints 0.5)",
        "measure_text     : " + ("yes" if "measure_text" in app.jinja_env.globals else "NO"),
    ]
    return Response("\n".join(lines), mimetype="text/plain")


@app.route("/login", methods=["GET", "POST"])
def login():
    if session.get("is_authenticated"):
        return redirect(url_for("dashboard"))

    error = None
    next_url = request.args.get("next", url_for("dashboard"))
    login_username = get_setting("login_username", "admin").strip() or "admin"
    login_password = get_setting("login_password", "123")
    if request.method == "POST":
        username = (request.form.get("username") or "").strip()
        password = request.form.get("password") or ""
        next_url = (request.form.get("next") or url_for("dashboard")).strip() or url_for("dashboard")
        if username == login_username and password == login_password:
            session.clear()
            session["is_authenticated"] = True
            session["username"] = login_username
            session["is_super_admin"] = True
            session["workspace_mode"] = "both"
            if (
                not next_url.startswith("/")
                or next_url.startswith("//")
                or next_url == url_for("login")
            ):
                next_url = url_for("dashboard")
            return redirect(next_url)
        access_user = access_control.authenticate_user(username, password)
        if access_user:
            session.clear()
            session["is_authenticated"] = True
            session["username"] = access_user["username"]
            session["access_user_id"] = access_user["id"]
            session["is_super_admin"] = False
            user_workspaces = access_user["workspaces"]
            session["workspace_mode"] = "both" if len(user_workspaces) > 1 else (user_workspaces[0] if user_workspaces else "showroom")
            if (
                not next_url.startswith("/")
                or next_url.startswith("//")
                or next_url == url_for("login")
            ):
                next_url = url_for("dashboard")
            return redirect(next_url)
        error = "Invalid username or password."

    return render_template("login.html", error=error, next_url=next_url)


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


def now_str() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M")


def normalize_order_datetime(raw: str | None) -> str | None:
    text = str(raw or "").strip()
    if not text:
        return None
    try:
        # Accept both "YYYY-MM-DD HH:MM" and HTML `datetime-local` "YYYY-MM-DDTHH:MM".
        dt = datetime.fromisoformat(text.replace(" ", "T"))
        return dt.strftime("%Y-%m-%d %H:%M")
    except Exception:
        return None


def create_completed_notification(conn, order_id: int, event_time: str | None = None) -> None:
    if not order_id:
        return
    existing = conn.execute(
        """
        SELECT TOP 1 id
        FROM order_notifications
        WHERE order_id = ? AND event_type = 'completed'
        """,
        (order_id,),
    ).fetchone()
    if existing:
        return
    stamp = event_time or now_str()
    conn.execute(
        """
        INSERT INTO order_notifications (order_id, event_type, message, event_time, created_at)
        VALUES (?, 'completed', ?, ?, ?)
        """,
        (order_id, "Order completed", stamp, stamp),
    )


def sync_completed_notification(conn, order_id: int, previous_status: str, new_status: str, completed_at: str | None = None) -> None:
    if not order_id:
        return
    if new_status == "Completed":
        if previous_status != "Completed":
            create_completed_notification(conn, order_id, completed_at)
        return
    conn.execute(
        """
        DELETE FROM order_notifications
        WHERE order_id = ? AND event_type = 'completed'
        """,
        (order_id,),
    )

def generate_expense_no(conn: sqlite3.Connection) -> str:
    cur = conn.cursor()
    cur.execute("SELECT expense_no FROM expenses ORDER BY id DESC LIMIT 1")
    row = cur.fetchone()

    if row:
        last_num = int(row["expense_no"].split("-")[1])
        return f"EXP-{last_num + 1:04d}"

    return "EXP-0001"


def _order_type_prefix(order_type: str | None) -> str:
    key = (order_type or "").strip().lower()
    if key == "tailoring":
        return "T"
    if key == "alteration":
        return "A"
    return "M"


def generate_order_type_seq(conn, order_type: str) -> int:
    row = conn.execute(
        """
        SELECT ISNULL(MAX(order_type_seq), 0) AS max_seq
        FROM orders
        WHERE LOWER(ISNULL(order_type, '')) = LOWER(?)
        """,
        (order_type,),
    ).fetchone()
    max_seq = int(row["max_seq"] or 0) if row else 0
    return max_seq + 1


def resequence_orders(conn) -> None:
    """
    Rebuild per-customer order sequences after hard deletes so the displayed order IDs
    use the format CustomerID/N (e.g. 100/1, 100/2) and remain contiguous per customer.

    - Tailoring & Alteration: order_no = '{customer_display_id}/{N}'
    - Material: order_no = 'M{N}' (global material sequence)
    """
    try:
        # Resequence non-material orders per customer using CustomerID/N format.
        conn.execute(
            """
            ;WITH ranked AS (
                SELECT
                    o.id,
                    LOWER(ISNULL(o.order_type, '')) AS order_type_key,
                    ISNULL(o.customer_display_id, o.customer_id) AS cust_disp_id,
                    ROW_NUMBER() OVER (
                        PARTITION BY ISNULL(o.customer_display_id, o.customer_id)
                        ORDER BY ISNULL(o.created_at, ''), o.id
                    ) AS rn,
                    ROW_NUMBER() OVER (
                        PARTITION BY LOWER(ISNULL(o.order_type, ''))
                        ORDER BY ISNULL(o.created_at, ''), o.id
                    ) AS type_rn
                FROM orders o
                WHERE LOWER(ISNULL(o.order_type, '')) IN ('tailoring', 'alteration')
            )
            UPDATE o
            SET
                o.order_type_seq = r.type_rn,
                o.order_no = CAST(r.cust_disp_id AS NVARCHAR(20)) + '/' + CAST(r.rn AS NVARCHAR(20))
            FROM orders o
            JOIN ranked r ON r.id = o.id
            """
        )
        # Material orders keep their own global M-sequence.
        conn.execute(
            """
            ;WITH ranked AS (
                SELECT
                    o.id,
                    ROW_NUMBER() OVER (
                        ORDER BY ISNULL(o.created_at, ''), o.id
                    ) AS rn
                FROM orders o
                WHERE LOWER(ISNULL(o.order_type, '')) = 'material'
            )
            UPDATE o
            SET
                o.order_type_seq = r.rn,
                o.order_no = 'M' + CAST(r.rn AS NVARCHAR(20))
            FROM orders o
            JOIN ranked r ON r.id = o.id
            """
        )
    except Exception:
        # Best-effort: don't block delete on resequencing failures.
        pass


def migrate_order_nos_to_customer_based(conn) -> None:
    """
    One-time idempotent migration: convert any order_no values that are plain integers
    (legacy format) into the CustomerID/N format expected by the display layer.
    Orders that already have the correct format (contain '/') are left unchanged.
    """
    try:
        # Fetch all non-material orders ordered per customer by age.
        rows = conn.execute(
            """
            SELECT id, customer_id, customer_display_id, order_no, created_at
            FROM orders
            WHERE LOWER(ISNULL(order_type, '')) IN ('tailoring', 'alteration')
            ORDER BY customer_id, created_at, id
            """
        ).fetchall()

        # Group orders by customer_id.
        from collections import defaultdict
        customer_orders: dict = defaultdict(list)
        for row in rows:
            customer_orders[int(row["customer_id"])].append(row)

        updates = []
        for cid, cust_rows in customer_orders.items():
            # Compute the display id for this customer (may differ from raw id if 1000+ offset)
            cust_disp = int(cust_rows[0]["customer_display_id"] or cid)
            for seq, row in enumerate(cust_rows, start=1):
                old_no = str(row["order_no"] or "").strip().replace("\\", "/")
                # Only migrate rows that don't already have a slash (legacy plain-int format).
                if "/" not in old_no:
                    updates.append((f"{cust_disp}/{seq}", int(row["id"])))

        for new_no, order_id in updates:
            conn.execute(
                "UPDATE orders SET order_no = ? WHERE id = ?",
                (new_no, order_id),
            )
        if updates:
            conn.commit()
    except Exception:
        # Non-fatal: if migration fails the display layer handles legacy formats gracefully.
        pass


# def generate_order_no(conn: sqlite3.Connection, order_type: str) -> str:
#     prefix = _order_type_prefix(order_type)
#     if prefix == "T":
#         row = conn.execute(
#             """
#             SELECT MAX(
#                 CASE
#                     WHEN order_no LIKE 'T%' THEN TRY_CAST(SUBSTRING(order_no, 2, 20) AS INT)
#                     ELSE TRY_CAST(order_no AS INT)
#                 END
#             ) AS max_num
#             FROM orders
#             WHERE LOWER(ISNULL(order_type, '')) = 'tailoring'
#               AND (
#                   order_no LIKE 'T%'
#                   OR TRY_CAST(order_no AS INT) IS NOT NULL
#               )
#             """
#         ).fetchone()
#         max_num = int(row["max_num"] or 0) if row else 0
#         return f"{max_num + 1:06d}"
#     row = conn.execute(
#         """
#         SELECT MAX(TRY_CAST(SUBSTRING(order_no, 2, 20) AS INT)) AS max_num
#         FROM orders
#         WHERE order_no LIKE ?
#         """,
#         (f"{prefix}%",),
#     ).fetchone()
#     max_num = int(row["max_num"] or 0) if row else 0
#     return f"{prefix}{max_num + 1:04d}"

def generate_order_no(conn: sqlite3.Connection, customer_id: int) -> str:
    customer_part = str(customer_display_id(customer_id))
    disp_id = customer_display_id(customer_id)
    rows = conn.execute(
        """
        SELECT order_no
        FROM orders
        WHERE customer_id = ? OR customer_display_id = ?
        """,
        (customer_id, disp_id),
    ).fetchall()

    used_numbers = set()
    for row in rows:
        val = str(row["order_no"] or "").strip().replace("\\", "/")
        if "/" in val:
            _, suffix = val.rsplit("/", 1)
            suffix_clean = suffix.strip()
            if suffix_clean.isdigit():
                used_numbers.add(int(suffix_clean))

    next_order = 1
    while next_order in used_numbers:
        next_order += 1

    return f"{customer_part}/{next_order}"


def preview_order_no(conn, raw_customer_id: int | str | None, next_customer_id: int) -> str:
    raw_text = str(raw_customer_id or "").strip()
    if raw_text.isdigit():
        return generate_order_no(conn, int(raw_text))
    return f"{customer_display_id(next_customer_id)}/1"


def parse_manual_order_no(raw_value, customer_id, order_type: str = "Tailoring"):
    """Validate a manually typed order number.
    Returns (normalized_order_no, error_message). Exactly one of them is None.
    Tailoring / Alteration: '<CustomerID>/<N>' (typing only '<N>' is accepted too).
    Material: 'M<N>' (typing only '<N>' is accepted too)."""
    text = str(raw_value or "").strip().replace("\\", "/")
    if not text:
        return None, "Order No cannot be empty."
    if str(order_type or "").strip().lower() == "material":
        m = re.fullmatch(r"[Mm]?\s*(\d+)", text)
        if not m or int(m.group(1)) <= 0:
            return None, "Material Order No must look like M12."
        return f"M{int(m.group(1))}", None
    cust_part = str(customer_display_id(int(customer_id or 0)))
    m = re.fullmatch(r"(?:(\d+)\s*/\s*)?(\d+)", text)
    if not m or int(m.group(2)) <= 0:
        return None, f"Order No must look like {cust_part}/5 (or just the number 5)."
    if m.group(1) and str(int(m.group(1))) != cust_part:
        return None, f"Order No must start with this customer's ID ({cust_part}/...)."
    return f"{cust_part}/{int(m.group(2))}", None


def order_no_in_use(conn, order_no: str, exclude_order_id: int | None = None) -> bool:
    """True if another order already uses this order number (slash / backslash safe)."""
    value = str(order_no or "").strip()
    if not value:
        return False
    rows = conn.execute(
        "SELECT id FROM orders WHERE order_no = ? OR order_no = ?",
        (value, value.replace("/", "\\")),
    ).fetchall()
    for row in rows:
        try:
            rid = int(row["id"])
        except (TypeError, ValueError, KeyError, IndexError):
            rid = int(row[0])
        if exclude_order_id is None or rid != int(exclude_order_id):
            return True
    return False


def customer_order_no_for_display(order, fallback_sequence: int | None = None) -> str:
    if hasattr(order, "keys"):
        getter = order.get
    elif isinstance(order, dict):
        getter = order.get
    else:
        getter = lambda key, default=None: default

    raw_customer_id = getter("customer_display_id") or getter("customer_id") or 0
    try:
        customer_part = str(customer_display_id(int(raw_customer_id)))
    except (TypeError, ValueError):
        customer_part = ""

    raw_order_no = str(getter("order_no") or "").strip().replace("\\", "/")
    if raw_order_no and "/" in raw_order_no and customer_part:
        # New format: CustomerID/N — extract and return the proper prefix/suffix.
        parts = raw_order_no.split("/", 1)
        suffix = parts[1].strip() if len(parts) > 1 else ""
        if suffix.isdigit():
            return f"{customer_part}/{suffix}"

    if fallback_sequence and customer_part:
        return f"{customer_part}/{int(fallback_sequence)}"

    # Legacy format: plain integer order_no without slash — use fallback sequence 1
    # since we cannot compute the per-customer rank without a DB query here.
    if customer_part:
        return f"{customer_part}/1"

    return raw_order_no or display_order_no(order)


def generate_invoice_id(conn: sqlite3.Connection) -> str:
    row = conn.execute(
        """
        SELECT ISNULL(MAX(TRY_CAST(SUBSTRING(invoice_id, 4, 20) AS INT)), 0) AS max_num
        FROM orders
        WHERE invoice_id LIKE 'INV%'
        """
    ).fetchone()
    next_num = (int(row["max_num"] or 0) if row else 0) + 1
    return f"INV{next_num:03d}"

def display_order_no(order: dict) -> str:
    existing = str(order.get("order_no") or "").strip()
    prefix = _order_type_prefix(order.get("order_type"))
    if existing:
        if prefix == "T":
            if existing.isdigit():
                return str(int(existing))
            if existing.upper().startswith("T") and existing[1:].isdigit():
                return str(int(existing[1:]))
            normalized = existing.replace("\\", "/")
            if "/" in normalized:
                first, rest = normalized.split("/", 1)
                if first.isdigit():
                    return f"{customer_display_id(int(first))}/{rest}"
        return existing
    try:
        base_id = int(order.get("id") or 0)
    except (TypeError, ValueError):
        base_id = 0
    if prefix == "T":
        return str(base_id) if base_id > 0 else "1"
    return f"{prefix}{base_id:04d}" if base_id > 0 else f"{prefix}NEW"


def order_display_id(order) -> str:
    """Return the user-facing order identifier in CustomerID/N format.
    For Material orders returns M{seq}. Delegates to customer_order_no_for_display
    for Tailoring/Alteration orders."""
    order_type_raw = ""
    if hasattr(order, "keys") and "order_type" in order.keys():
        order_type_raw = str(order["order_type"] or "").strip()
    elif isinstance(order, dict):
        order_type_raw = str(order.get("order_type") or "").strip()

    order_type_key = order_type_raw.strip().lower()

    if order_type_key == "material":
        # Material orders use a global M-sequence.
        def _parse_positive_int(value) -> int:
            try:
                num = int(str(value).strip())
            except (TypeError, ValueError):
                return 0
            return num if num > 0 else 0

        order_no = ""
        if hasattr(order, "keys") and "order_no" in order.keys():
            order_no = str(order.get("order_no") or "").strip()
        elif isinstance(order, dict):
            order_no = str(order.get("order_no") or "").strip()
        if order_no and order_no.upper().startswith("M") and order_no[1:].isdigit():
            return order_no.upper()
        seq_val = _parse_positive_int(order.get("order_type_seq") if isinstance(order, dict) else (order["order_type_seq"] if hasattr(order, "keys") and "order_type_seq" in order.keys() else 0))
        if not seq_val:
            seq_val = _parse_positive_int(order.get("id") if isinstance(order, dict) else (order["id"] if hasattr(order, "keys") and "id" in order.keys() else 0))
        return f"M{seq_val or 1}"

    # For Tailoring and Alteration use CustomerID/N format.
    return customer_order_no_for_display(order)


def order_display_label(order) -> str:
    return "Order ID"


@app.template_global("order_display_id")
def jinja_order_display_id(order) -> str:
    return order_display_id(order)


@app.template_global("order_display_label")
def jinja_order_display_label(order) -> str:
    return order_display_label(order)


def generate_purchase_no(conn: sqlite3.Connection) -> str:
    row = conn.execute(
        """
        SELECT MAX(TRY_CAST(SUBSTRING(purchase_no, 2, 20) AS INT)) AS max_num
        FROM vendor_purchase_orders
        WHERE purchase_no LIKE 'M%'
        """
    ).fetchone()
    max_num = int(row["max_num"] or 0) if row else 0
    return f"M{max_num + 1:04d}"

def generate_expense_pdf_80mm(
    expense_no: str,
    name: str,
    amount: float,
    created_at: str,
    is_salary: bool = False,
    staff_no: str | None = None
):
    folder = os.path.join(APP_DIR, "static", "expense_pdfs")
    os.makedirs(folder, exist_ok=True)

    file_path = os.path.join(folder, f"{expense_no}.pdf")

    height = 140 * mm
    pdf = canvas.Canvas(file_path, pagesize=(THERMAL_WIDTH, height))
    regular_font, bold_font = get_reportlab_tamil_fonts()

    y = height - 10 * mm

    # def line(text, bold=False):
    #     nonlocal y
    #     pdf.setFont("Helvetica-Bold" if bold else "Helvetica", 9)
    #     pdf.drawString(5 * mm, y, text)
    #     y -= 5 * mm
    def line(text, bold=False):
        nonlocal y
        pdf.setFont(bold_font if bold else regular_font, 9)
        pdf.drawString(5 * mm, y, text)
        y -= 5 * mm

    # HEADER
    line("iLogic Tech", bold=True)
    line("Salary Receipt" if is_salary else "Expense Receipt", bold=True)
    line("-" * 32)

    # INFO
    line(f"Receipt No : {expense_no}")
    line(f"Date       : {date_only(created_at)}")

    if is_salary and staff_no:
        line(f"Staff No   : {staff_no}")

    line("-" * 32)

    # BODY
    if is_salary:
        line("Salary Paid To:")
        line(name)
        line(f"Salary Amount : â‚¹ {amount}", bold=True)
    else:
        line("Expense:")
        line(name)
        line(f"Amount : â‚¹ {amount}", bold=True)

    line("-" * 32)
    line("Thank you", bold=True)
    line("System Generated")

    pdf.showPage()
    pdf.save()


# def generate_order_pdf_80mm(order, measurements, order_items, mode: str = "tailor") -> str:
#     folder = os.path.join(APP_DIR, "static", "order_pdfs")
#     os.makedirs(folder, exist_ok=True)
#     file_path = os.path.join(folder, f"order_{order['id']}.pdf")

#     label_map = {
#         "neck": "Neck",
#         "chest": "Chest",
#         "waist": "Waist",
#         "hip": "Hip",
#         "shoulder": "Shoulder",
#         "sleeve": "Sleeve",
#         "length": "Length",
#         "cuff": "Cuff",
#         "inseam": "Inseam",
#         "outseam": "Outseam",
#         "thigh": "Thigh",
#         "knee": "Knee",
#         "bottom": "Bottom",
#     }

#     mode = mode.lower().strip() if mode else "tailor"
#     assigned_tailor = order["assigned_tailor"] or "Tailor"
#     if mode == "customer":
#         lines = [
#             "Customer Order Slip",
#             f"Order ID: #{order['id']}",
#             f"Customer: {order['name']}",
#             f"Phone: {order['phone']}",
#             f"Address: {order['address'] or '-'}",
#             f"Order Date: {order['created_at'] or '-'}",
#             f"Delivery Date: {order['due_date'] or '-'}",
#             "",
#         ]
#         total_amount = float(order.get("total_amount") or 0)
#         advance_amount = float(order.get("advance_amount") or 0)
#         paid_amount = float(order.get("paid_amount") or 0)
#         due_amount = max(total_amount - advance_amount - paid_amount, 0)
#         lines.extend(
#             [
#                 "Payment:",
#                 f"Total: â‚¹ {total_amount:.2f}",
#                 f"Advance: â‚¹ {advance_amount:.2f}",
#                 f"Paid: â‚¹ {paid_amount:.2f}",
#                 f"Due: â‚¹ {due_amount:.2f}",
#             ]
#         )
#     else:
#         lines = []

#     if mode != "customer":
#         for m in measurements:
#             kind = m["kind"] or "Measurement"
#             lines.append(f"[KIND]{kind}")
#             for key, label in label_map.items():
#                 value = m[key]
#                 if value:
#                     lines.append((label, str(value)))
#             if m["notes"]:
#                 lines.append(("Notes", m["notes"]))

#     line_height = 4 * mm
#     if mode == "customer":
#         line_count = len(lines)
#     else:
#         line_count = 3  # header + divider
#         if order_items:
#             line_count += 2 + len(order_items) + 1  # title + header + rows + divider
#         line_count += 2  # measurements title + header
#         for line in lines:
#             line_count += 1
#     height = max(80 * mm, (line_count + 6) * line_height)
#     pdf = canvas.Canvas(file_path, pagesize=(THERMAL_WIDTH, height))
#     y = height - 6 * mm

#     def draw(text, bold=False):
#         nonlocal y
#         pdf.setFont("Helvetica-Bold" if bold else "Helvetica", 9)
#         pdf.drawString(5 * mm, y, text)
#         y -= line_height

#     if mode == "customer":
#         for i, line in enumerate(lines):
#             draw(line, bold=(i == 0))
#     else:
#         left_x = 5 * mm
#         right_x = THERMAL_WIDTH - (5 * mm)
#         col_item = left_x
#         col_mid = 50 * mm
#         col_right = right_x

#         pdf.setFont("Helvetica-Bold", 9)
#         pdf.drawCentredString(THERMAL_WIDTH / 2, y, f"{assigned_tailor} Order Slip")
#         y -= line_height
#         pdf.setFont("Helvetica", 9)
#         pdf.drawString(left_x, y, f"Order ID: #{order['id']}")
#         customer_text = f"Customer: {order['name']}"
#         pdf.drawString(right_x - pdf.stringWidth(customer_text, "Helvetica", 9), y, customer_text)
#         y -= line_height
#         pdf.line(left_x, y + 2, right_x, y + 2)

#         if order_items:
#             y -= line_height
#             pdf.setFont("Helvetica-Bold", 9)
#             pdf.drawString(left_x, y, "Items")
#             pdf.drawString(col_mid, y, "Qty")
#             y -= line_height
#             pdf.setFont("Helvetica", 9)
#             for item in order_items:
#                 item_type = item["item_type"] or "Item"
#                 qty = str(item["qty"] or 0)
#                 pdf.drawString(left_x, y, item_type)
#                 pdf.drawRightString(right_x, y, qty)
#                 y -= line_height
#             pdf.line(left_x, y + 2, right_x, y + 2)

#         y -= line_height
#         pdf.setFont("Helvetica-Bold", 9)
#         pdf.drawString(left_x, y, "Measurements")
#         y -= line_height
#         pdf.drawString(left_x, y, "Field")
#         pdf.drawRightString(right_x, y, "Value")
#         y -= line_height
#         pdf.setFont("Helvetica", 9)
#         for line in lines:
#             if isinstance(line, tuple):
#                 label, value = line
#                 pdf.drawString(left_x, y, label)
#                 pdf.drawRightString(right_x, y, value)
#                 y -= line_height
#             else:
#                 if line.startswith("[KIND]"):
#                     kind = line.replace("[KIND]", "", 1)
#                     pdf.setFont("Helvetica-Bold", 9)
#                     pdf.drawString(left_x, y, kind)
#                     y -= line_height
#                     pdf.setFont("Helvetica", 9)
#                 else:
#                     draw(line)

#     pdf.showPage()
#     pdf.save()
#     return file_path

def generate_order_pdf_80mm(
    order,
    measurements,
    order_items,
    mode: str = "tailor",
    landscape: bool = False,
    tailor_paper: str = "a4",
) -> str:
    def format_print_date(value) -> str:
        iso = date_only(value)
        if not iso or iso == "-":
            return "-"
        m = re.match(r"^(\d{4})-(\d{2})-(\d{2})$", str(iso))
        if m:
            return f"{m.group(3)}-{m.group(2)}-{m.group(1)}"
        return str(iso)

    def ensure_rupee_font() -> tuple[str, str, str, str]:
        # Use only Unicode Tamil fonts to avoid legacy glyph maps (Bamini/SunTommy) breaking text.
        regular_candidates = _unicode_tamil_font_candidates("regular")
        tamil_candidates = _unicode_tamil_font_candidates("regular")
        bold_candidates = _unicode_tamil_font_candidates("bold")
        brand_candidates = [
            os.path.join(APP_DIR, "fonts", "DS-DIGIB.TTF"),
            os.path.join(APP_DIR, "fonts", "DS-DIGI.TTF"),
            os.path.join(APP_DIR, "static", "fonts", "DS-DIGI.TTF"),
            os.path.join(APP_DIR, "static", "fonts", "ds-digi.ttf"),
            os.path.join(APP_DIR, "digital-7.ttf"),
            os.path.join(APP_DIR, "static", "fonts", "digital-7.ttf"),
            r"C:\Windows\Fonts\segoesc.ttf",
            r"C:\Windows\Fonts\Segoe Script.ttf",
            r"C:\Windows\Fonts\LucidaHandwritingItalic.ttf",
        ]

        regular_font_name = "Helvetica"
        bold_font_name = "Helvetica-Bold"
        brand_font_name = "Helvetica-Bold"
        tamil_font_name = "Helvetica"

        for reg_path in regular_candidates:
            if not os.path.exists(reg_path):
                continue
            try:
                pdfmetrics.registerFont(TTFont("Thermal-Regular", reg_path))
                regular_font_name = "Thermal-Regular"
                break
            except Exception:
                continue

        for bold_path in bold_candidates:
            if not os.path.exists(bold_path):
                continue
            try:
                pdfmetrics.registerFont(TTFont("Thermal-Bold", bold_path))
                bold_font_name = "Thermal-Bold"
                break
            except Exception:
                continue

        if bold_font_name == "Helvetica-Bold" and regular_font_name == "Thermal-Regular":
            bold_font_name = regular_font_name

        for tamil_path in tamil_candidates:
            if not os.path.exists(tamil_path):
                continue
            try:
                pdfmetrics.registerFont(TTFont("Thermal-Tamil", tamil_path))
                tamil_font_name = "Thermal-Tamil"
                break
            except Exception:
                continue

        if tamil_font_name == "Helvetica" and regular_font_name != "Helvetica":
            tamil_font_name = regular_font_name

        for brand_path in brand_candidates:
            if not os.path.exists(brand_path):
                continue
            try:
                pdfmetrics.registerFont(TTFont("Thermal-Brand", brand_path))
                brand_font_name = "Thermal-Brand"
                break
            except Exception:
                continue

        return regular_font_name, bold_font_name, brand_font_name, tamil_font_name

    folder = os.path.join(APP_DIR, "static", "order_pdfs")
    os.makedirs(folder, exist_ok=True)
    file_path = os.path.join(folder, f"order_{order['id']}.pdf")

    value_keys = [
        "neck", "chest", "waist", "hip", "shoulder",
        "sleeve", "length", "cuff",
        "inseam", "outseam", "thigh",
        "knee", "bottom",
    ]

    measurement_label_map = {
        "neck": "Neck",
        "chest": "Chest",
        "waist": "Waist",
        "hip": "Hip",
        "shoulder": "Shoulder",
        "sleeve": "Sleeve",
        "length": "Length",
        "cuff": "Cuff",
        "inseam": "Inseam",
        "outseam": "Outseam",
        "thigh": "Thigh",
        "knee": "Knee",
        "bottom": "Bottom",
    }

    measurement_allowed_map: dict[int, dict] = {}
    _cfg_conn = None
    try:
        _cfg_conn = get_db()
        measurement_allowed_map = build_measurement_allowed_map(_cfg_conn, measurements)
    except Exception:
        measurement_allowed_map = {}
    finally:
        if _cfg_conn is not None:
            try:
                _cfg_conn.close()
            except Exception:
                pass

    # Canonical tailor-slip labels (Tamil) for clean, consistent printing.
    tailor_label_corrections = {
        # neck
        "neck": "\u0b95\u0bb4\u0bc1\u0ba4\u0bcd\u0ba4\u0bc1",
        "\u0b95\u0bb4\u0bc1\u0ba4\u0bcd\u0ba4\u0bc1": "\u0b95\u0bb4\u0bc1\u0ba4\u0bcd\u0ba4\u0bc1",
        "\u0b95\u0bb4\u0bc1\u0ba4\u0bcd\u0ba4": "\u0b95\u0bb4\u0bc1\u0ba4\u0bcd\u0ba4\u0bc1",
        "\u0b95\u0bb3\u0bc1\u0ba4\u0bcd\u0ba4\u0bc1": "\u0b95\u0bb4\u0bc1\u0ba4\u0bcd\u0ba4\u0bc1",
        # shoulder
        "shoulder": "\u0ba4\u0bcb\u0bb3\u0bcd",
        "\u0ba4\u0bcb\u0bb3\u0bcd": "\u0ba4\u0bcb\u0bb3\u0bcd",
        "\u0ba4\u0bcb\u0bb2": "\u0ba4\u0bcb\u0bb3\u0bcd",
        # chest
        "chest": "\u0bae\u0bbe\u0bb0\u0bcd\u0baa\u0bc1",
        "\u0bae\u0bbe\u0bb0\u0bcd\u0baa\u0bc1": "\u0bae\u0bbe\u0bb0\u0bcd\u0baa\u0bc1",
        "\u0b89\u0b9f\u0bb2\u0bcd": "\u0bae\u0bbe\u0bb0\u0bcd\u0baa\u0bc1",
        # collar
        "collar": "\u0b95\u0bbe\u0bb2\u0bb0\u0bcd",
        "\u0b95\u0bbe\u0bb2\u0bb0\u0bcd": "\u0b95\u0bbe\u0bb2\u0bb0\u0bcd",
        "\u0b95\u0ba9\u0bc8": "\u0b95\u0bbe\u0bb2\u0bb0\u0bcd",
        # cuff size
        "cuff": "\u0b95\u0baa\u0bcd \u0b85\u0bb3\u0bb5\u0bc1",
        "cubsize": "\u0b95\u0baa\u0bcd \u0b85\u0bb3\u0bb5\u0bc1",
        "cuffsize": "\u0b95\u0baa\u0bcd \u0b85\u0bb3\u0bb5\u0bc1",
        "\u0b95\u0baa\u0bcd\u0b85\u0bb3\u0bb5\u0bc1": "\u0b95\u0baa\u0bcd \u0b85\u0bb3\u0bb5\u0bc1",
        "\u0b95\u0baa\u0bcd\u0baa\u0bb3\u0bb5\u0bc1": "\u0b95\u0baa\u0bcd \u0b85\u0bb3\u0bb5\u0bc1",
        "\u0b95\u0baa\u0bb3\u0bb5\u0bc1": "\u0b95\u0baa\u0bcd \u0b85\u0bb3\u0bb5\u0bc1",
        "\u0b95\u0baa\u0bcd \u0b85\u0bb3\u0bb5\u0bc1": "\u0b95\u0baa\u0bcd \u0b85\u0bb3\u0bb5\u0bc1",
        # design
        "design": "\u0bb5\u0b9f\u0bbf\u0bb5\u0bae\u0bc8\u0baa\u0bcd\u0baa\u0bc1",
        "\u0bb5\u0b9f\u0bbf\u0bb5\u0bae\u0bc8\u0baa\u0bcd\u0baa\u0bc1": "\u0bb5\u0b9f\u0bbf\u0bb5\u0bae\u0bc8\u0baa\u0bcd\u0baa\u0bc1",
        "\u0bb5\u0b9f\u0bbf\u0bae\u0bc8\u0baa\u0bcd\u0baa\u0bc1": "\u0bb5\u0b9f\u0bbf\u0bb5\u0bae\u0bc8\u0baa\u0bcd\u0baa\u0bc1",
        # sleeve length
        "sleeve": "\u0b95\u0bc8 \u0ba8\u0bc0\u0bb3\u0bae\u0bcd",
        "handlength": "\u0b95\u0bc8 \u0ba8\u0bc0\u0bb3\u0bae\u0bcd",
        "\u0b95\u0bc8\u0ba8\u0bc0\u0bb3\u0bae\u0bcd": "\u0b95\u0bc8 \u0ba8\u0bc0\u0bb3\u0bae\u0bcd",
        "\u0b95\u0bc8 \u0ba8\u0bc0\u0bb3\u0bae\u0bcd": "\u0b95\u0bc8 \u0ba8\u0bc0\u0bb3\u0bae\u0bcd",
        "\u0b95\u0ba9\u0bc8\u0bb3\u0bae\u0bcd": "\u0b95\u0bc8 \u0ba8\u0bc0\u0bb3\u0bae\u0bcd",
        "\u0b95\u0ba9\u0bc8\u0bb2\u0bae\u0bcd": "\u0b95\u0bc8 \u0ba8\u0bc0\u0bb3\u0bae\u0bcd",
        # hand size
        "handsize": "\u0b95\u0bc8 \u0b85\u0bb3\u0bb5\u0bc1",
        "\u0b95\u0bc8\u0b85\u0bb3\u0bb5\u0bc1": "\u0b95\u0bc8 \u0b85\u0bb3\u0bb5\u0bc1",
        "\u0b95\u0bc8 \u0b85\u0bb3\u0bb5\u0bc1": "\u0b95\u0bc8 \u0b85\u0bb3\u0bb5\u0bc1",
        # height
        "height": "\u0b89\u0baf\u0bb0\u0bae\u0bcd",
        "\u0b89\u0baf\u0bb0\u0bae\u0bcd": "\u0b89\u0baf\u0bb0\u0bae\u0bcd",
        # M size
        "msize": "M \u0b85\u0bb3\u0bb5\u0bc1",
        "m\u0b85\u0bb3\u0bb5\u0bc1": "M \u0b85\u0bb3\u0bb5\u0bc1",
        "m \u0b85\u0bb3\u0bb5\u0bc1": "M \u0b85\u0bb3\u0bb5\u0bc1",
        "\u0b8e\u0bae\u0bcd\u0b85\u0bb3\u0bb5\u0bc1": "M \u0b85\u0bb3\u0bb5\u0bc1",
        "M \u0b85\u0bb3\u0bb5\u0bc1": "M \u0b85\u0bb3\u0bb5\u0bc1",
        # pocket
        "pocket": "\u0baa\u0bbe\u0b95\u0bcd\u0b95\u0bc6\u0b9f\u0bcd",
        "\u0b95\u0bc8\u0baa\u0bcd\u0baa\u0bc8": "\u0baa\u0bbe\u0b95\u0bcd\u0b95\u0bc6\u0b9f\u0bcd",
        "\u0baa\u0bbe\u0b95\u0bcd\u0b95\u0bc6\u0b9f\u0bcd": "\u0baa\u0bbe\u0b95\u0bcd\u0b95\u0bc6\u0b9f\u0bcd",
        # side size
        "sidesize": "\u0baa\u0b95\u0bcd\u0b95 \u0b85\u0bb3\u0bb5\u0bc1",
        "\u0baa\u0b95\u0bcd\u0b95\u0b85\u0bb3\u0bb5\u0bc1": "\u0baa\u0b95\u0bcd\u0b95 \u0b85\u0bb3\u0bb5\u0bc1",
        "\u0baa\u0b95\u0bcd\u0b95 \u0b85\u0bb3\u0bb5\u0bc1": "\u0baa\u0b95\u0bcd\u0b95 \u0b85\u0bb3\u0bb5\u0bc1",
    }

    def parse_measurement_note_pairs(notes_text: str | None) -> list[tuple[str, str]]:
        pairs: list[tuple[str, str]] = []
        ignore_labels = {
            "label",
            "requirements",
            "requirement",
            "payment method",
            "worker delivery date",
            "completed date",
            "delivery date",
            "notes",
            "note",
        }
        for raw_line in str(notes_text or "").splitlines():
            clean = raw_line.strip()
            if not clean or ":" not in clean:
                continue
            p_label, p_value = clean.split(":", 1)
            label = p_label.strip()
            value = p_value.strip()
            if not label or not value:
                continue
            if label.lower() in ignore_labels:
                continue
            pairs.append((label, value))
        return pairs

    def _normalize_label_token(text: str | None) -> str:
        return "".join(ch for ch in str(text or "").strip().lower() if ch.isalnum())

    def canonical_measure_label(text: str | None) -> str:
        raw = str(text or "").strip()
        if not raw:
            return ""
        # Keep Tamil labels exactly as entered in measurement values.
        # This avoids forced replacements like "கைப்பை" -> "பாக்கெட்" in tailor slips.
        if has_tamil_chars(raw):
            return raw
        return tailor_label_corrections.get(_normalize_label_token(raw), raw)

    def _kind_to_keys(kind_text: str | None) -> tuple[str, str]:
        text = str(kind_text or "").strip()
        if not text:
            return "", ""
        if "-" in text:
            category_name, subcategory_name = text.split("-", 1)
            return category_name.strip().lower(), subcategory_name.strip().lower()
        return text.lower(), ""

    def _build_measurement_field_order_map() -> dict[str, list[str]]:
        order_map: dict[str, list[str]] = {}
        conn = None
        try:
            conn = get_db()
            rows = conn.execute(
                """
                SELECT
                    c.name AS category_name,
                    s.name AS subcategory_name,
                    f.field_key,
                    f.field_label
                FROM measurement_fields f
                JOIN subcategories s ON s.id = f.subcategory_id
                JOIN categories c ON c.id = s.category_id
                ORDER BY c.name, s.name, f.sort_order, f.id
                """
            ).fetchall()
        except Exception:
            rows = []
        finally:
            if conn is not None:
                try:
                    conn.close()
                except Exception:
                    pass

        grouped: dict[str, list[str]] = {}
        for row in rows:
            category_name = str(row["category_name"] or "").strip()
            subcategory_name = str(row["subcategory_name"] or "").strip()
            field_key = str(row["field_key"] or "").strip().lower()
            field_label = str(row["field_label"] or "").strip()
            if not subcategory_name:
                continue
            group_key = f"{category_name.lower()}::{subcategory_name.lower()}"
            # Keep PDF wording exactly as configured in Measurement fields UI.
            display_label = field_label or measurement_label_map.get(field_key, field_key.title())
            if not display_label:
                continue
            grouped.setdefault(group_key, []).append(display_label)

        sub_to_group_keys: dict[str, set[str]] = {}
        for group_key in grouped.keys():
            sub_key = group_key.split("::", 1)[1]
            sub_to_group_keys.setdefault(sub_key, set()).add(group_key)

        for group_key, labels in grouped.items():
            order_map[group_key] = labels

        # Fallback for cases where `kind` has only subcategory text and it is unique.
        for sub_key, group_keys in sub_to_group_keys.items():
            if len(group_keys) == 1:
                only_key = next(iter(group_keys))
                order_map[f"*::{sub_key}"] = grouped[only_key]

        return order_map

    measurement_field_order_map = _build_measurement_field_order_map()

    def measurement_values(row) -> list[tuple[str, str]]:
        values: list[tuple[str, str]] = []

        allowed = None
        row_id = None
        if hasattr(row, "keys") and ("id" in row.keys()) and row["id"] is not None:
            try:
                row_id = int(row["id"])
            except Exception:
                row_id = None
        if row_id is not None:
            allowed = measurement_allowed_map.get(row_id)
        restrict_fields = allowed is not None
        allowed_keys = {str(k).strip().lower() for k in (allowed.get("keys") or [])} if restrict_fields else set()
        allowed_labels = {str(l).strip().lower() for l in (allowed.get("labels") or [])} if restrict_fields else set()
        allowed_label_map = allowed.get("label_map") if restrict_fields else {}

        for key in value_keys:
            value = row[key]
            if value or measurement_raw_map(row).get(key):
                val = measurement_value_text(row, key)
                if val:
                    display_label = measurement_label_map.get(key, key.title())
                    if allowed_label_map and key in allowed_label_map:
                        display_label = str(allowed_label_map.get(key) or display_label).strip() or display_label
                    if restrict_fields and not (key.lower() in allowed_keys or display_label.strip().lower() in allowed_labels):
                        continue
                    values.append((display_label, val))

        notes = row["notes"] if "notes" in row.keys() else None
        for label, value in parse_measurement_note_pairs(notes):
            if label.strip().lower() == "label":
                continue
            clean_value = measurement_note_value_text(value)
            if clean_value:
                display_label = canonical_measure_label(label.strip())
                if restrict_fields and display_label.strip().lower() not in allowed_labels:
                    continue
                values.append((display_label, clean_value))

        kind_value = row["kind"] if hasattr(row, "keys") and ("kind" in row.keys()) else ""
        category_key, subcategory_key = _kind_to_keys(kind_value)
        expected_order = (
            measurement_field_order_map.get(f"{category_key}::{subcategory_key}")
            or measurement_field_order_map.get(f"*::{subcategory_key}")
            or []
        )
        if not expected_order:
            return values

        grouped_values: dict[str, list[tuple[str, str]]] = {}
        for label, value in values:
            grouped_values.setdefault(_normalize_label_token(label), []).append((label, value))

        ordered_values: list[tuple[str, str]] = []
        used_tokens: set[str] = set()
        for expected_label in expected_order:
            token = _normalize_label_token(expected_label)
            entries = grouped_values.get(token, [])
            if not entries:
                continue
            ordered_values.extend(entries)
            used_tokens.add(token)

        for label, value in values:
            token = _normalize_label_token(label)
            if token in used_tokens:
                continue
            ordered_values.append((label, value))

        return ordered_values

    def wrap_comma_values(values: list[str], max_chars: int = 35) -> list[str]:
        if not values:
            return []
        tokens = [str(v).strip() for v in values if str(v).strip()]
        if not tokens:
            return []
        lines: list[str] = []
        current_tokens: list[str] = []
        for token in tokens:
            current = ",".join(current_tokens)
            candidate = token if not current else f"{current},{token}"
            if len(candidate) <= max_chars:
                current_tokens.append(token)
            else:
                if current_tokens:
                    lines.append(",".join(current_tokens))
                current_tokens = [token]
        if current_tokens:
            lines.append(",".join(current_tokens))

        # Avoid orphan last line with a single value by balancing with previous line.
        if len(lines) >= 2:
            tail_tokens = [t for t in lines[-1].split(",") if t]
            prev_tokens = [t for t in lines[-2].split(",") if t]
            while len(tail_tokens) == 1 and len(prev_tokens) > 2:
                tail_tokens.insert(0, prev_tokens.pop())
                if len(",".join(tail_tokens)) > max_chars:
                    prev_tokens.append(tail_tokens.pop(0))
                    break
                lines[-2] = ",".join(prev_tokens)
                lines[-1] = ",".join(tail_tokens)
        return lines

    def wrap_text(text: str, max_chars: int = 44) -> list[str]:
        clean = " ".join((text or "").split())
        if not clean:
            return []
        words = clean.split(" ")
        lines: list[str] = []
        current = ""
        for word in words:
            candidate = word if not current else f"{current} {word}"
            if len(candidate) <= max_chars:
                current = candidate
            else:
                if current:
                    lines.append(current)
                current = word
        if current:
            lines.append(current)
        return lines

    def extract_tailor_notes(notes_text: str) -> list[str]:
        lines: list[str] = []
        for raw_line in str(notes_text or "").splitlines():
            clean = raw_line.strip()
            if not clean:
                continue
            low = clean.lower()
            if low.startswith("invalid measurement values"):
                continue
            if low.startswith("payment method:"):
                continue
            if low.startswith("worker delivery date:"):
                continue
            if low.startswith("completed date:"):
                continue
            if low.startswith("delivery date:"):
                continue
            if low.startswith("qty:"):
                continue
            lines.extend(wrap_text(clean, 42))
        return lines

    def extract_item_notes(notes_text: str | None) -> list[str]:
        lines: list[str] = []
        text = str(notes_text or "").strip()
        if not text:
            return lines
        measurement_note_labels = {
            label.strip().lower() for label, _ in parse_measurement_note_pairs(text)
        }
        for raw_line in text.splitlines():
            clean = raw_line.strip()
            if not clean:
                continue
            low = clean.lower()
            if low.startswith("label:"):
                continue
            if low.startswith("requirements:"):
                continue
            if ":" in clean:
                key = clean.split(":", 1)[0].strip().lower()
                if key in measurement_note_labels:
                    continue
            lines.extend(extract_tailor_notes(clean))
        return lines

    mode = mode.lower().strip() if mode else "tailor"
    tailor_paper = (tailor_paper or "a4").strip().lower()
    if tailor_paper not in {"a4", "thermal"}:
        tailor_paper = "a4"
    # Thermal tailor slips must stay unrotated so page height can grow with content.
    # Rotating to landscape constrains usable vertical space to paper width and
    # forces unwanted multi-page breaks for orders with many measurement fields.
    is_thermal_tailor = mode == "tailor" and tailor_paper == "thermal"
    if is_thermal_tailor:
        landscape = False
    assigned_tailor_raw = str(order["assigned_tailor"] or "").strip()
    assigned_tailor = "-" if not assigned_tailor_raw or assigned_tailor_raw.lower() == "tailor" else assigned_tailor_raw

    line_height = 4.8 * mm if mode == "customer" else 4 * mm

    # Estimate height safely
    base_lines = 15
    matched_measurements: list = []
    measurements_by_kind: dict[str, list] = {}
    measurements_by_type: dict[str, list] = {}

    def normalize_measure_type(raw_value: str | None) -> str:
        text = (raw_value or "").strip().lower()
        if not text:
            return ""
        base = text.split("-", 1)[0].strip()
        if base in {"s001", "shirt"}:
            return "shirt"
        if base in {"p001", "pant", "trouser", "jean", "jeans"}:
            return "pant"
        if base in {"coat", "blazer", "safari"}:
            return "coat"
        return base or text

    def measurement_row_key(row) -> int:
        if hasattr(row, "keys") and "id" in row.keys() and row["id"] is not None:
            try:
                return int(row["id"])
            except (TypeError, ValueError):
                pass
        return id(row)

    for m in measurements:
        kind = (m["kind"] or "").strip().lower()
        if not kind:
            continue
        measurements_by_kind.setdefault(kind, []).append(m)
        kind_norm = normalize_measure_type(kind)
        if kind_norm:
            measurements_by_type.setdefault(kind_norm, []).append(m)

    seen_item_kinds: set[str] = set()
    used_measurement_keys: set[int] = set()
    for item in order_items:
        item_kind = (item["item_type"] or "").strip().lower()
        if not item_kind:
            continue
        if item_kind in seen_item_kinds:
            continue
        seen_item_kinds.add(item_kind)
        item_kind_norm = normalize_measure_type(item_kind)

        candidates = []
        candidates.extend(measurements_by_kind.get(item_kind) or [])
        if item_kind_norm:
            candidates.extend(measurements_by_type.get(item_kind_norm) or [])
            candidates.extend(
                row for row in measurements
                if item_kind_norm in ((row["kind"] or "").strip().lower())
            )

        for row in candidates:
            row_key = measurement_row_key(row)
            if row_key in used_measurement_keys:
                continue
            used_measurement_keys.add(row_key)
            matched_measurements.append(row)
            break

    if mode == "customer":
        address_preview_lines = get_company_address_lines()
        company_phone_preview = get_setting("company_phone", "").strip()
        gst_no_preview = get_setting("gst_no", "").strip()
        header_lines = 1  # company title
        if gst_no_preview:
            header_lines += 1
        if address_preview_lines:
            header_lines += len(address_preview_lines)
        if company_phone_preview:
            header_lines += 1
        billing_preview = get_setting("sms_order_content", "").strip() or "Thank you for your order. Visit Again"
        footer_preview = get_setting("billing_footer_text", "").strip()
        if not footer_preview:
            powered_match_preview = re.search(r"(powered\s+by\s+@?[^\s].*)$", billing_preview, flags=re.IGNORECASE)
            if powered_match_preview:
                billing_preview = billing_preview[:powered_match_preview.start()].strip()
                footer_preview = powered_match_preview.group(1).strip()
        # Be generous for customer slips: font width varies by language/font and can produce more lines.
        footer_lines = max(2, len(wrap_text(billing_preview, 34)) or 1) + (1 if footer_preview else 0) + 1
        order_type_preview = ((order["order_type"] if "order_type" in order.keys() else "") or "").strip().lower()
        delivery_line_count = 1 if order_type_preview == "tailoring" else 0
        if order_type_preview == "alteration":
            detail_lines = 1
        else:
            tailoring_count = 0
            material_count = 0
            for item in order_items:
                item_group = ""
                if hasattr(item, "keys") and ("item_group" in item.keys()):
                    item_group = str(item["item_group"] or "").strip().lower()
                if not item_group:
                    uom_text = str(item["uom_name"] or "").strip().lower() if hasattr(item, "keys") and ("uom_name" in item.keys()) else ""
                    if order_type_preview == "material" or uom_text:
                        item_group = "material"
                    else:
                        item_group = "tailoring"
                if item_group.startswith("material"):
                    material_count += 1
                else:
                    tailoring_count += 1
            section_lines = (1 if tailoring_count > 0 else 0) + (1 if material_count > 0 else 0)
            extra_order_type_lines = 1 if (tailoring_count > 0 and material_count > 0) else 0
            detail_lines = len(order_items) + section_lines + extra_order_type_lines
        customer_lines = header_lines + detail_lines + footer_lines + 22 + delivery_line_count
        height = max(78 * mm, customer_lines * line_height) + (10 * mm)
    else:
        order_notes_raw = (order["notes"] or "").strip()
        global_requirements = extract_requirements(order_notes_raw)
        measurement_line_count = 0.0
        for m in matched_measurements:
            measurement_line_count += 1  # item title line
            clean_pairs = [
                (str(lbl).strip(), str(val).strip())
                for lbl, val in measurement_values(m)
                if str(lbl).strip() and str(val).strip()
            ]
            max_stack_rows = 1
            if clean_pairs:
                split_counts = []
                for _, raw_value in clean_pairs:
                    parts = [p.strip() for p in str(raw_value).split(",") if p and p.strip()]
                    split_counts.append(max(1, len(parts)))
                max_stack_rows = max(1, max(split_counts) if split_counts else 1)
            # 1 line labels + N stacked value lines
            measurement_line_count += (1 + max_stack_rows)
            m_notes = (m["notes"] or "").strip() if "notes" in m.keys() else ""
            req_lines = extract_requirements(m_notes) or global_requirements
            if req_lines:
                measurement_line_count += 1  # "Requirements" heading
                measurement_line_count += sum(len(wrap_text(req, 42)) or 1 for req in req_lines)
            note_lines = extract_item_notes(m_notes)
            if note_lines:
                measurement_line_count += 1  # "Notes" heading
                measurement_line_count += len(note_lines)
        extra_lines = len(order_items) + measurement_line_count + 16
        height = max(100 * mm, (base_lines + extra_lines) * line_height)

    # Default margins for customer slips and non-thermal A4 slips.
    LEFT_MARGIN = 10 * mm
    RIGHT_MARGIN = 10 * mm
    TOP_MARGIN = 10 * mm if mode != "customer" else 6 * mm
    if mode == "customer":
        content_width = 72 * mm
        canvas_width = content_width
        canvas_height = height
        # Ctrl+P customer slips should align to the top-left of the thermal roll.
        LEFT_MARGIN = 0 * mm
        RIGHT_MARGIN = 0 * mm
        TOP_MARGIN = 4 * mm
    else:
        # if tailor_paper == "thermal":
        #     # Tailor slip on thermal paper: dynamic height based on content.
        #     canvas_width = 80 * mm
        #     canvas_height = height
        # if tailor_paper == "thermal":
        #     canvas_width = 80 * mm
        #     canvas_height = 210 * mm   # FIXED HEIGHT
        #     content_width = 72 * mm
        if tailor_paper == "thermal":
            # Keep thermal width fixed and increase only height for clearer slip layout.
            canvas_width = 72 * mm
            canvas_height = 210 * mm   # FIXED HEIGHT
            # For thermal slips, prefer one continuous page (no internal PDF page breaks).
            # Increase canvas height based on measured row density + a large safe buffer.
            extra_density_buffer = 0.0
            try:
                extra_density_buffer = max(0.0, float(measurement_line_count) * line_height * 1.2)
            except Exception:
                extra_density_buffer = 0.0
            thermal_height_buffer = max(320 * mm, extra_density_buffer)
            canvas_height = max(1200 * mm, height + thermal_height_buffer)

            LEFT_MARGIN = 2 * mm
            RIGHT_MARGIN = 2 * mm

            # content_width = canvas_width - LEFT_MARGIN - RIGHT_MARGIN
            # if landscape:
            #     # In landscape text mode, use the long side for content.
            #     content_width = canvas_height - (14 * mm)
            # else:
            #     content_width = 72 * mm

            content_width = canvas_width - LEFT_MARGIN - RIGHT_MARGIN
        else:
            # Tailor slip on A4 sheet.
            if landscape:
                canvas_width, canvas_height = (A4[1], A4[0])
            else:
                canvas_width, canvas_height = A4
            content_width = canvas_width - (20 * mm)
    pdf = canvas.Canvas(file_path, pagesize=(canvas_width, canvas_height))
    
    regular_font, bold_font = get_reportlab_tamil_fonts()
    tamil_font = regular_font
    rotated_landscape_tailor = False
    logical_width = canvas_width
    logical_height = canvas_height
    if landscape and mode == "customer":
        pdf.setPageRotation(90)
    if landscape and mode == "tailor":
        rotated_landscape_tailor = True
        logical_width = canvas_height
        logical_height = canvas_width
        pdf.saveState()
        pdf.translate(0, canvas_height)
        pdf.rotate(-90)
    y = logical_height - TOP_MARGIN

    # left_x = ((logical_width - content_width) / 2) + (5 * mm)
    # right_x = left_x + content_width - (10 * mm)
    left_x = LEFT_MARGIN
    right_x = logical_width - RIGHT_MARGIN
    content_width = right_x - left_x
    center_x = (left_x + right_x) / 2
    regular_font, bold_font, brand_font, tamil_font = ensure_rupee_font()
    tamil_draw_font_path = None
    for tamil_candidate in _unicode_tamil_font_candidates("regular"):
        if os.path.exists(tamil_candidate):
            tamil_draw_font_path = tamil_candidate
            break
    can_shape_tamil_text = bool(tamil_draw_font_path and features.check_feature("raqm"))
    image_scale = 3

    @lru_cache(maxsize=2048)
    def _render_tamil_text_image(text: str, font_size: float) -> tuple[Image.Image, float, float]:
        if not can_shape_tamil_text:
            raise ValueError("Tamil shaping engine unavailable")
        px_font_size = max(12, int(round(float(font_size) * image_scale)))
        font_obj = ImageFont.truetype(
            tamil_draw_font_path,
            px_font_size,
            layout_engine=ImageFont.Layout.RAQM,
        )
        probe_img = Image.new("RGBA", (1, 1), (255, 255, 255, 0))
        probe_draw = ImageDraw.Draw(probe_img)
        x0, y0, x1, y1 = probe_draw.textbbox((0, 0), text, font=font_obj)
        pad = max(2, int(round(image_scale * 1.2)))
        width_px = max(2, (x1 - x0) + (pad * 2))
        height_px = max(2, (y1 - y0) + (pad * 2))
        text_img = Image.new("RGBA", (width_px, height_px), (255, 255, 255, 0))
        draw_obj = ImageDraw.Draw(text_img)
        draw_obj.text((pad - x0, pad - y0), text, font=font_obj, fill=(0, 0, 0, 255))
        return text_img, (width_px / float(image_scale)), (height_px / float(image_scale))

    def draw_string_safe(x: float, base_y: float, text: str, font_name: str, font_size: float):
        text = str(text or "")
        if text and has_tamil_chars(text) and can_shape_tamil_text:
            try:
                text_img, width_pt, height_pt = _render_tamil_text_image(text, font_size)
                # drawString uses baseline; image draw uses bottom-left. Apply a baseline offset.
                y_offset = max(0.0, (0.25 * float(font_size)))
                pdf.drawInlineImage(text_img, x, base_y - y_offset, width=width_pt, height=height_pt)
                return
            except Exception:
                pass
        pdf.setFont(font_name, font_size)
        pdf.drawString(x, base_y, text)

    def string_width_safe(text: str, font_name: str, font_size: float) -> float:
        text = str(text or "")
        if text and has_tamil_chars(text) and can_shape_tamil_text:
            try:
                _, width_pt, _ = _render_tamil_text_image(text, font_size)
                return width_pt
            except Exception:
                pass
        return pdf.stringWidth(text, font_name, font_size)

    def draw(text, bold=False, center=False, brand=False, size=11):
        nonlocal y
        if brand:
            pdf.setFont(brand_font, size)
        else:
            pdf.setFont(bold_font if bold else regular_font, size)
        if center:
            pdf.drawCentredString(center_x, y, text)
        else:
            pdf.drawString(left_x, y, text)
        y -= line_height

    def draw_pair(left: str, right: str | None = None, bold=False):
        nonlocal y
        pdf.setFont(bold_font if bold else regular_font, 11)
        pdf.drawString(left_x, y, left)
        if right is not None:
            pdf.drawRightString(right_x, y, right)
        y -= line_height

    def draw_rule(gap_before: float = 0.8 * mm, gap_after: float = 1.2 * mm):
        nonlocal y
        y -= gap_before
        pdf.setLineWidth(0.6)
        pdf.line(left_x, y, right_x, y)
        y -= gap_after

    def draw_kv(label: str, value: str | None, bold=False):
        nonlocal y
        font_name = bold_font if bold else regular_font
        font_size = 9
        label_x = left_x
        label_width = string_width_safe(label, font_name, font_size)
        min_colon_x = left_x + (21 * mm)
        colon_x = max(min_colon_x, label_x + label_width + (1.2 * mm))
        value_x = colon_x + (2.2 * mm)
        draw_string_safe(label_x, y, label, font_name, font_size)
        draw_string_safe(colon_x, y, ":", font_name, font_size)
        text = str(value).strip() if value is not None else ""
        draw_string_safe(value_x, y, text or "-", font_name, font_size)
        y -= line_height

    def draw_logo_watermark():
        print_logo_path = (
            get_setting("dashboard_header_logo", get_setting("print_logo_path", "Premier-Logo.png")).strip()
            or get_setting("print_logo_path", "").strip()
            or "Premier-Logo.png"
        ) if mode == "customer" else (get_setting("print_logo_path", "").strip() or "Premier-Logo.png")
        logo_abs_path = branding_file_path(print_logo_path, "Premier-Logo.png")
        if not os.path.exists(logo_abs_path):
            return
        if mode == "tailor":
            # Keep tailor watermark fully visible and centered on compact/rotated slips.
            base_w = (right_x - left_x) * 0.42
            watermark_w = min(base_w, logical_width * 0.46, logical_height * 0.46)
        else:
            watermark_w = (right_x - left_x) * 0.62
        watermark_h = watermark_w
        watermark_x = center_x - (watermark_w / 2)
        watermark_y = (logical_height - watermark_h) / 2
        try:
            pdf.saveState()
            try:
                pdf.setFillAlpha(0.08)
            except Exception:
                pass
            pdf.drawImage(
                logo_abs_path,
                watermark_x,
                watermark_y,
                width=watermark_w,
                height=watermark_h,
                preserveAspectRatio=True,
                mask="auto",
            )
        except Exception:
            pass
        finally:
            try:
                pdf.restoreState()
            except Exception:
                pass

    draw_logo_watermark()

    # =========================
    # CUSTOMER COPY
    # =========================
    if mode == "customer":

        # Customer copies intentionally match the dashboard identity.
        company_name = get_setting(
            "dashboard_company_name",
            get_setting("company_name", get_setting("branch_name", "Premier Tailors")),
        ).strip()
        company_address_lines = get_company_address_lines()
        company_phone = get_setting("company_phone", "").strip()
        gst_no = get_setting("gst_no", "").strip()
        print_logo_path = (
            get_setting("dashboard_header_logo", get_setting("print_logo_path", "Premier-Logo.png")).strip()
            or get_setting("print_logo_path", "").strip()
            or "Premier-Logo.png"
        )
        logo_abs_path = branding_file_path(print_logo_path, "Premier-Logo.png")
        customer_step = 4.1 * mm
        content_left_x = left_x + (1.0 * mm)
        content_right_x = right_x - (1.0 * mm)
        label_col_x = content_left_x
        colon_col_x = content_left_x + (31 * mm)
        value_col_x = colon_col_x + (2 * mm)
        amount_right_x = content_right_x - (1.0 * mm)
        qty_col_x = content_right_x - (29 * mm)
        dash_line = "-" * 70

        def draw_dash_rule():
            nonlocal y
            pdf.setFont(regular_font, 9)
            pdf.drawString(content_left_x, y, dash_line)
            y -= customer_step

        def draw_customer_kv(label: str, value: str | None):
            nonlocal y
            pdf.setFont(regular_font, 10)
            pdf.drawString(label_col_x, y, label)
            pdf.drawString(colon_col_x, y, ":")
            text = str(value).strip() if value is not None else ""
            pdf.drawString(value_col_x, y, text or "-")
            y -= customer_step

        def draw_customer_kv_wrapped(label: str, value: str | None, wrap_width: int = 26):
            nonlocal y
            text = str(value).strip() if value is not None else ""
            lines = wrap_text(text or "-", wrap_width) or ["-"]
            pdf.setFont(regular_font, 10)
            pdf.drawString(label_col_x, y, label)
            pdf.drawString(colon_col_x, y, ":")
            pdf.drawString(value_col_x, y, lines[0])
            y -= customer_step
            for line in lines[1:]:
                pdf.drawString(value_col_x, y, line)
                y -= customer_step

        def draw_customer_kv_lines(label: str, lines: list[str] | None):
            nonlocal y
            values = [str(v).strip() for v in (lines or []) if str(v).strip()]
            if not values:
                values = ["-"]
            pdf.setFont(regular_font, 10)
            pdf.drawString(label_col_x, y, label)
            pdf.drawString(colon_col_x, y, ":")
            pdf.drawString(value_col_x, y, values[0])
            y -= customer_step
            for line in values[1:]:
                pdf.drawString(value_col_x, y, line)
                y -= customer_step

        def draw_amount_row(label: str, amount: float, bold=False):
            nonlocal y
            font_name = bold_font if bold else regular_font
            font_size = 10
            pdf.setFont(font_name, font_size)
            pdf.drawString(label_col_x, y, label)
            pdf.drawRightString(amount_right_x, y, f"{amount:.2f}")
            y -= customer_step

        # Keep the dashboard logo compact and aligned beside the company name.
        logo_w = 12 * mm
        logo_h = 12 * mm
        has_logo = os.path.exists(logo_abs_path)
        title_y = y - (1.0 * mm)
        company_name_width = string_width_safe(company_name, "Times-Bold", 17) if company_name else 0

        if company_name:
            pdf.setFont("Times-Bold", 17)
            # Align title start with address lines for a cleaner header edge.
            pdf.drawString(content_left_x, title_y, company_name)

        addr_start_y = title_y - (customer_step + 0.9 * mm)
        address_lines: list[str] = []
        if company_address_lines:
            address_lines.extend(company_address_lines)
        if company_phone:
            address_lines.append(f"Phone: {company_phone}")
        if gst_no:
            address_lines.append(f"GST NO: {gst_no}")

        # Place the logo immediately after the company name, without allowing it
        # to run outside the printable header area.
        logo_x = min(content_left_x + company_name_width + (3 * mm), content_right_x - logo_w)
        address_line_count = max(1, len(address_lines))
        logo_y = title_y - (logo_h * 0.64)

        header_bottom_y = title_y
        if has_logo:
            try:
                pdf.drawImage(
                    logo_abs_path,
                    logo_x,
                    logo_y,
                    width=logo_w,
                    height=logo_h,
                    preserveAspectRatio=True,
                    mask="auto",
                )
            except Exception:
                pass
            header_bottom_y = min(header_bottom_y, logo_y)

        if address_lines:
            addr_y = addr_start_y
            for line in address_lines:
                pdf.setFont(regular_font, 10)
                pdf.drawString(content_left_x, addr_y, line)
                header_bottom_y = min(header_bottom_y, addr_y - customer_step)
                addr_y -= customer_step

        y = header_bottom_y - (1.0 * mm)
        draw_dash_rule()

        order_type_value = ((order["order_type"] if "order_type" in order.keys() else "") or "").strip()
        is_tailoring_order = order_type_value.lower() == "tailoring"

        draw_customer_kv("Customer Name", order["name"])
        customer_order_type_label = " ".join(order_type_value.lower().split())
        id_label = order_display_label(order)
        id_value = order_display_id(order)
        draw_customer_kv(id_label, id_value)
        draw_customer_kv("Phone Number", display_phone(order["phone"], order_type_value))
        draw_customer_kv("Order Date", format_print_date(order["created_at"]))
        if is_tailoring_order:
            draw_customer_kv("Delivery Date", format_print_date(order["due_date"]))

        y -= 0.2 * mm
        draw_dash_rule()

        order_type = order_type_value or "-"
        draw_customer_kv("Order Type", order_type)
        y -= 0.3 * mm

        material_line_total_sum = 0.0
        tailoring_charge_amount = 0.0
        if order_type_value.lower() == "alteration":
            note_lines = []
            for raw_line in str(order.get("notes") or "").splitlines():
                cleaned = raw_line.strip()
                if not cleaned:
                    continue
                if cleaned.lower().startswith("payment method"):
                    continue
                note_lines.append(cleaned)
            note_value = note_lines[0] if note_lines else "-"
            draw_customer_kv_wrapped("Order Notes", note_value)
        else:
            tailoring_items: list = []
            material_items: list = []
            if order_items:
                for item in order_items:
                    item_group = ""
                    if "item_group" in item.keys():
                        item_group = str(item["item_group"] or "").strip().lower()
                    if not item_group:
                        uom_text = str(item["uom_name"] or "").strip().lower() if "uom_name" in item.keys() else ""
                        if order_type_value.lower() == "material" or uom_text:
                            item_group = "material"
                        else:
                            item_group = "tailoring"
                    if item_group.startswith("material"):
                        material_items.append(item)
                    else:
                        tailoring_items.append(item)

            def draw_items_section(
                title: str,
                rows: list,
                split_header: bool = False,
                show_title: bool = True,
                include_amount: bool = False,
                trim_subcategory: bool = False,
                title_bold: bool = True,
            ):
                nonlocal y, material_line_total_sum
                if not rows:
                    return
                pdf.setFont(bold_font, 11)
                if split_header:
                    if show_title:
                        pdf.setFont(bold_font if title_bold else regular_font, 11)
                        pdf.drawString(label_col_x, y, title)
                        y -= customer_step
                        pdf.setFont(bold_font, 11)
                    pdf.drawString(label_col_x, y, "Items")
                    pdf.drawString(qty_col_x, y, "Qty")
                    if include_amount:
                        pdf.drawRightString(amount_right_x, y, "Amount")
                    y -= customer_step
                else:
                    pdf.setFont(bold_font if title_bold else regular_font, 11)
                    pdf.drawString(label_col_x, y, title)
                    pdf.drawString(qty_col_x, y, "Qty")
                    if include_amount:
                        pdf.drawRightString(amount_right_x, y, "Amount")
                    y -= customer_step
                pdf.setFont(regular_font, 11)
                for row in rows:
                    item_type = (row["item_type"] or "Item").strip() or "Item"
                    if trim_subcategory and "-" in item_type:
                        row_group = str(row["item_group"] or "").strip().lower() if "item_group" in row.keys() else ""
                        if not row_group.startswith("material"):
                            item_type = item_type.split("-", 1)[0].strip() or item_type
                    qty_value = float(row["qty"] or 0)
                    qty = f"{qty_value:.2f}".rstrip("0").rstrip(".")
                    uom_name = (row["uom_name"] or "").strip() if "uom_name" in row.keys() else ""
                    if uom_name.lower() in {"meter", "meters", "mtr", "mtrs"}:
                        uom_name = "MTRS"
                    qty_text = f"{qty} {uom_name}".strip()
                    item_lines = wrap_text(item_type, 24) or ["Item"]
                    pdf.drawString(label_col_x, y, item_lines[0])
                    pdf.drawString(qty_col_x, y, qty_text)
                    if include_amount:
                        line_total = row["line_total"] if "line_total" in row.keys() else None
                        if line_total is None:
                            unit_price = float(row["unit_price"] or 0) if "unit_price" in row.keys() else 0
                            line_total = qty_value * unit_price
                        if "item_group" in row.keys() and str(row["item_group"] or "").strip().lower().startswith("material"):
                            material_line_total_sum += float(line_total or 0)
                        pdf.drawRightString(amount_right_x, y, f"{float(line_total or 0):.2f}")
                    y -= customer_step
                    for line in item_lines[1:]:
                        pdf.drawString(label_col_x, y, line)
                        y -= customer_step

            if is_tailoring_order:
                if tailoring_items:
                    draw_items_section("Items", tailoring_items, trim_subcategory=True)
                if material_items:
                    if tailoring_items:
                        draw_dash_rule()
                    draw_items_section(
                        "Materials",
                        material_items,
                        split_header=True,
                        show_title=True,
                        include_amount=True,
                        title_bold=False,
                    )
                elif matched_measurements:
                    pdf.setFont(bold_font, 11)
                    pdf.drawString(label_col_x, y, "Items")
                    pdf.drawString(qty_col_x, y, "Qty")
                    y -= customer_step
                    pdf.setFont(regular_font, 11)
                    for m in matched_measurements:
                        full_kind = (m["kind"] or "Item").strip() or "Item"
                        item_type = full_kind.split("-", 1)[0].strip() if "-" in full_kind else full_kind
                        pdf.drawString(label_col_x, y, item_type)
                        pdf.drawString(qty_col_x, y, "1")
                        y -= customer_step
            elif tailoring_items or material_items:
                if tailoring_items:
                    draw_items_section("Items", tailoring_items)
                if material_items:
                    draw_items_section(
                        "Material Purchase",
                        material_items,
                        split_header=True,
                        show_title=False,
                        include_amount=True,
                    )
            elif is_tailoring_order and matched_measurements:
                for m in matched_measurements:
                    full_kind = (m["kind"] or "Item").strip() or "Item"
                    item_type = full_kind.split("-", 1)[0].strip() if "-" in full_kind else full_kind
                    item_lines = wrap_text(item_type, 24) or ["Item"]
                    pdf.drawString(label_col_x, y, item_lines[0])
                    pdf.drawString(qty_col_x, y, "1")
                    y -= customer_step
                    for line in item_lines[1:]:
                        pdf.drawString(label_col_x, y, line)
                        y -= customer_step

        draw_dash_rule()

        total_amount = float(order["total_amount"] or 0)
        advance_amount = float(order["advance_amount"] or 0)
        paid_amount = float(order["paid_amount"] or 0)
        due_amount = max(total_amount - advance_amount - paid_amount, 0)
        gst_amount = float(order["gst_amount"] or 0)
        gst_percent = float(order["gst_percent"] or 0)
        taxable_amount = float(order["taxable_amount"] or max(total_amount - gst_amount, 0))
        # GST fields are read-only here: use saved values only (no recalculation/splitting).
        cgst_amount = float(order["cgst_amount"] or 0)
        sgst_amount = float(order["sgst_amount"] or 0)
        cgst_percent = float(order["cgst_percent"] or 0)
        sgst_percent = float(order["sgst_percent"] or 0)

        stored_discount = float(order["discount_amount"] or 0) if "discount_amount" in order.keys() else 0.0
        discount_amount = max(stored_discount, 0)
        sub_total = max(taxable_amount + discount_amount, 0)
        total_amount_display = total_amount
        customer_order_type = " ".join(order_type_value.lower().split())
        if customer_order_type == "material" and material_line_total_sum > 0:
            sub_total = max(material_line_total_sum, 0)
            total_amount_display = max(sub_total - discount_amount + gst_amount, 0)
        due_amount = max(total_amount_display - advance_amount - paid_amount, 0)
        gst_pct_text = f"{gst_percent:.2f}".rstrip("0").rstrip(".")
        cgst_pct_text = f"{cgst_percent:.2f}".rstrip("0").rstrip(".")
        sgst_pct_text = f"{sgst_percent:.2f}".rstrip("0").rstrip(".")

        pdf.setFont(bold_font, 12)
        payment_title = "Payment Summary - Rs." if customer_order_type == "tailoring" else "Payment Summary"
        pdf.drawString(label_col_x, y, payment_title)
        y -= customer_step

        draw_amount_row("Sub Total", sub_total)
        draw_amount_row("Discount", discount_amount)
        if gst_amount > 0:
            cgst_label = f"CGST ({cgst_pct_text}%)" if cgst_percent > 0 else "CGST"
            sgst_label = f"SGST ({sgst_pct_text}%)" if sgst_percent > 0 else "SGST"
            draw_amount_row(cgst_label, cgst_amount)
            draw_amount_row(sgst_label, sgst_amount)
            draw_amount_row("Total GST", gst_amount)
        elif gst_percent > 0:
            draw_amount_row(f"GST ({gst_pct_text}%)", gst_amount)
        hide_payment_rows = ("alteration" in customer_order_type) or ("material" in customer_order_type)
        show_advance_balance = not hide_payment_rows
        draw_dash_rule()
        if show_advance_balance:
            draw_amount_row("Advance", advance_amount)
            draw_amount_row("Paid", paid_amount)
            draw_amount_row("Balance", due_amount)
            draw_dash_rule()
        draw_amount_row("Total Amount", total_amount_display, bold=True)

        billing_message = get_setting("sms_order_content", "").strip() or "Thank you for your order. Visit Again"
        footer_text = get_setting("billing_footer_text", "").strip()
        if billing_message or footer_text:
            y -= 2.8 * mm
            footer_center_x = (content_left_x + content_right_x) / 2
            message_part = " ".join((billing_message or "").split())
            powered_part = " ".join((footer_text or "").split())
            if not powered_part:
                powered_match = re.search(r"(powered\s+by\s+@?[^\s].*)$", message_part, flags=re.IGNORECASE)
                if powered_match:
                    message_part = message_part[:powered_match.start()].strip()
                    powered_part = powered_match.group(1).strip()

            def wrap_text_to_width(text: str, font_name: str, font_size: float, max_width: float) -> list[str]:
                clean = " ".join((text or "").split())
                if not clean:
                    return []
                words = clean.split(" ")
                lines: list[str] = []
                current = ""
                for word in words:
                    candidate = word if not current else f"{current} {word}"
                    if pdf.stringWidth(candidate, font_name, font_size) <= max_width:
                        current = candidate
                        continue
                    if current:
                        lines.append(current)
                        current = word
                        continue
                    # Single long token: hard-split to fit the width.
                    chunk = ""
                    for ch in word:
                        cand = f"{chunk}{ch}"
                        if pdf.stringWidth(cand, font_name, font_size) <= max_width:
                            chunk = cand
                        else:
                            if chunk:
                                lines.append(chunk)
                            chunk = ch
                    current = chunk
                if current:
                    lines.append(current)
                return lines

            if message_part:
                message_font_size = 11
                pdf.setFont(bold_font, message_font_size)
                max_footer_width = max(1.0, (content_right_x - content_left_x) - (2.0 * mm))
                for line in wrap_text_to_width(message_part, bold_font, message_font_size, max_footer_width):
                    pdf.drawCentredString(footer_center_x, y, line)
                    y -= customer_step

            if powered_part:
                # Keep "Powered by ..." on its own centered line with slightly smaller text.
                pdf.setFont(regular_font, 8)
                pdf.drawCentredString(footer_center_x, y, powered_part)
                y -= customer_step


    # =========================
    # TAILOR SLIP (CLEAN VERSION)
    # =========================
    else:
        tailor_left_x = left_x
        tailor_right_x = right_x
        tailor_center_x = (tailor_left_x + tailor_right_x) / 2
        tailor_colon_x = tailor_left_x + (22 * mm)
        tailor_value_x = tailor_colon_x + (3.2 * mm)
        wrap_len = 88 if mode != "customer" else (42 if not landscape else 72)
        dash_rule = "-" * 150
        max_measure_fields = 0
        for _row in matched_measurements:
            try:
                field_count = len(
                    [
                        (str(lbl).strip(), str(val).strip())
                        for lbl, val in measurement_values(_row)
                        if str(lbl).strip() and str(val).strip()
                    ]
                )
            except Exception:
                field_count = 0
            if field_count > max_measure_fields:
                max_measure_fields = field_count

        # Thermal slips with many measurement columns need slightly tighter typography.
        if is_thermal_tailor:
            density_steps = max(0, max_measure_fields - 8)
            tailor_font_size = max(8.2, 9.8 - (0.16 * float(density_steps)))
            line_height = max(3.2 * mm, min(line_height, tailor_font_size + 0.8))
        else:
            tailor_font_size = 10.0

        # Boost label sizes on tailor slips for readability.
        # User request: bump by ~+2pt overall.
        tailor_font_size = min(13.5, float(tailor_font_size) + 2.0)
        heading_item_font_size = max(9.2, tailor_font_size)
        # Slightly smaller font for Requirements/Notes block to match slip density.
        req_note_font_size = max(9, float(tailor_font_size) - 1.4)
        min_tailor_y = 12 * mm if mode != "customer" else 6 * mm
        page_state_active = bool(rotated_landscape_tailor)
        tailor_page_no = 1
        req_note_label_col_width = 0.0
        tailor_header_invoice = order_display_id(order)
        tailor_header_date = format_print_date(order["created_at"])
        tailor_header_delivery = format_print_date(order["due_date"]) if "due_date" in order.keys() and order["due_date"] else "-"
        row_delivery_values: list[str] = []
        for _row in matched_measurements:
            notes_text = str(_row["notes"] if hasattr(_row, "keys") and "notes" in _row.keys() else "")
            row_delivery = ""
            for raw_line in notes_text.splitlines():
                line = raw_line.strip()
                if not line.lower().startswith("delivery date:"):
                    continue
                row_delivery = format_print_date(line.split(":", 1)[1].strip())
                break
            if row_delivery and row_delivery != "-":
                row_delivery_values.append(row_delivery)
        unique_row_deliveries = [value for value in dict.fromkeys(row_delivery_values) if value]
        if len(unique_row_deliveries) == 1:
            tailor_header_delivery = unique_row_deliveries[0]

        # Reuse header column positions to keep "Qty" at a fixed place (Items stays fixed left).
        header_col_gap = 2.2 * mm
        header_total_width = max(1.0, tailor_right_x - tailor_left_x)
        header_col_width = max(1.0, (header_total_width - (2.0 * header_col_gap)) / 3.0)
        header_col1_x = tailor_left_x
        header_col2_x = header_col1_x + header_col_width + header_col_gap
        header_col3_x = header_col2_x + header_col_width + header_col_gap

        try:
            req_note_label_col_width = max(
                pdf.stringWidth("Requirements", bold_font, req_note_font_size),
                pdf.stringWidth("Notes", bold_font, req_note_font_size),
            )
        except Exception:
            req_note_label_col_width = 22 * mm

        def _fit_tailor_header_text(text: str, max_width: float, font_name: str, font_size: float) -> str:
            value = str(text or "").strip()
            if max_width <= 0:
                return value
            while value and pdf.stringWidth(value, font_name, font_size) > max_width:
                value = value[:-1]
            return value

        def draw_tailor_page_header(include_rule: bool = True):
            nonlocal y
            header_font_size = max(7.8, float(tailor_font_size) + 0.2)
            inv_text = _fit_tailor_header_text(f"{order_display_label(order).upper()}: {tailor_header_invoice or '-'}", header_col_width, bold_font, header_font_size)
            order_text = _fit_tailor_header_text(f"ORDER DATE: {tailor_header_date or '-'}", header_col_width, bold_font, header_font_size)
            delivery_text = _fit_tailor_header_text(f"DELIVERY DATE: {tailor_header_delivery or '-'}", header_col_width, bold_font, header_font_size)
            pdf.setFont(bold_font, header_font_size)
            pdf.drawString(header_col1_x, y, inv_text)
            pdf.drawString(header_col2_x, y, order_text)
            pdf.drawString(header_col3_x, y, delivery_text)
            y -= line_height
            if include_rule:
                draw_tailor_rule(allow_page_break=False)
                draw_tailor_gap(1.0)

        def ensure_tailor_space(lines_needed: int = 1):
            nonlocal y, page_state_active
            if is_thermal_tailor:
                # Keep thermal slip as one continuous page; rely on tall canvas height.
                return
            required = max(1, lines_needed) * line_height
            if (y - required) >= min_tailor_y:
                return
            draw_tailor_page_footer()
            if rotated_landscape_tailor and page_state_active:
                pdf.restoreState()
                page_state_active = False
            pdf.showPage()
            if rotated_landscape_tailor:
                pdf.saveState()
                pdf.translate(0, canvas_height)
                pdf.rotate(-90)
                page_state_active = True
            elif landscape and mode == "customer":
                pdf.setPageRotation(90)
            draw_logo_watermark()
            y = logical_height - 6 * mm
            draw_tailor_page_header(include_rule=True)

        def draw_tailor_line(text: str, bold: bool = False):
            nonlocal y
            ensure_tailor_space(1)
            draw_size = heading_item_font_size if bold else tailor_font_size
            pdf.setFont(bold_font if bold else regular_font, draw_size)
            pdf.drawString(tailor_left_x, y, text)
            y -= line_height

        def draw_tailor_rule(allow_page_break: bool = True):
            nonlocal y
            if allow_page_break:
                ensure_tailor_space(1)
            elif (y - line_height) < min_tailor_y:
                return
            pdf.setFont("Courier", tailor_font_size)
            pdf.drawString(tailor_left_x, y, dash_rule)
            y -= line_height

        def draw_tailor_gap(multiplier: float = 1.0):
            nonlocal y
            y -= (line_height * multiplier)

        def align_tailor_requirements_start():
            # Keep natural flow so slip height adapts to content length.
            return

        def draw_tailor_page_footer():
            nonlocal tailor_page_no
            if is_thermal_tailor:
                return
            pdf.setFont(regular_font, 8)
            pdf.drawCentredString(logical_width / 2, 4 * mm, f"Page {tailor_page_no}")
            tailor_page_no += 1

        def draw_tailor_kv(label: str, value: str | None):
            nonlocal y
            ensure_tailor_space(1)
            pdf.setFont(bold_font, tailor_font_size)
            pdf.drawString(tailor_left_x, y, label)
            pdf.drawString(tailor_colon_x, y, ":")
            text = str(value).strip() if value is not None else ""
            pdf.drawString(tailor_value_x, y, text or "-")
            y -= line_height

        def draw_tailor_item(item_name: str, qty_value: int):
            nonlocal y
            item_lines = wrap_text(item_name or "Item", max(20, wrap_len - 18)) or ["Item"]
            pdf.setFont(bold_font, tailor_font_size)
            pdf.drawString(tailor_left_x, y, item_lines[0])
            qty_text = _fit_tailor_header_text(f"Qty: {qty_value}", header_col_width, bold_font, float(tailor_font_size))
            pdf.drawString(header_col3_x, y, qty_text)
            y -= line_height
            for extra in item_lines[1:]:
                pdf.drawString(tailor_left_x, y, extra)
                y -= line_height

        def draw_tailor_labeled_value(
            label: str,
            value_text: str | None,
            single_line: bool = False,
            font_size: float | None = None,
        ):
            nonlocal y
            def has_tamil_chars(text: str) -> bool:
                return any(0x0B80 <= ord(ch) <= 0x0BFF for ch in str(text or ""))
            def wrap_by_width(text: str, font_name: str, font_size: float, max_width: float) -> list[str]:
                raw = str(text or "").strip() or "-"
                if max_width <= 0:
                    return [raw]
                # Prefer word wrapping when possible.
                tokens = [t for t in raw.split(" ") if t]
                if len(tokens) <= 1:
                    # Fallback: hard wrap by character width.
                    lines: list[str] = []
                    current = ""
                    for ch in raw:
                        probe = (current + ch) if current else ch
                        if string_width_safe(probe, font_name, font_size) <= max_width:
                            current = probe
                        else:
                            lines.append(current or ch)
                            current = ch if string_width_safe(ch, font_name, font_size) <= max_width else ""
                    if current:
                        lines.append(current)
                    return lines or ["-"]
                lines: list[str] = []
                current = ""
                for token in tokens:
                    probe = (current + " " + token) if current else token
                    if string_width_safe(probe, font_name, font_size) <= max_width:
                        current = probe
                    else:
                        if current:
                            lines.append(current)
                        current = token
                if current:
                    lines.append(current)
                return lines or ["-"]
            text_font_size = float(font_size if font_size is not None else tailor_font_size)
            text = str(value_text or "").strip()
            max_width = max(0.0, tailor_right_x - value_x)
            value_font_name = tamil_font if has_tamil_chars(text) else bold_font
            if "\n" in text:
                # Preserve explicit line breaks and wrap each line by width.
                lines = []
                for raw in text.splitlines():
                    clean = raw.strip()
                    if not clean:
                        continue
                    lines.extend(wrap_by_width(clean, value_font_name, text_font_size, max_width))
                if not lines:
                    lines = ["-"]
            else:
                lines = wrap_by_width(text or "-", value_font_name, text_font_size, max_width) or ["-"]
            # Keep label/colon/value columns fixed for equal alignment.
            colon_x = max(tailor_colon_x, tailor_left_x + req_note_label_col_width + (1.5 * mm))
            value_x = colon_x + (2.5 * mm)
            label_font_name = tamil_font if has_tamil_chars(label) else bold_font
            if single_line:
                one_line = lines[0]
                max_width = max(0.0, tailor_right_x - value_x)
                one_font_name = tamil_font if has_tamil_chars(one_line) else bold_font
                while one_line and string_width_safe(one_line, one_font_name, text_font_size) > max_width:
                    one_line = one_line[:-1]
                if one_line != lines[0]:
                    while one_line and string_width_safe(one_line + "...", one_font_name, text_font_size) > max_width:
                        one_line = one_line[:-1]
                    one_line = one_line.rstrip() + "..."
                lines = [one_line or "-"]
            ensure_tailor_space(len(lines))
            draw_string_safe(tailor_left_x, y, label, label_font_name, text_font_size)
            draw_string_safe(colon_x, y, ":", bold_font, text_font_size)
            value_first_font = tamil_font if has_tamil_chars(lines[0]) else bold_font
            draw_string_safe(value_x, y, lines[0], value_first_font, text_font_size)
            y -= line_height
            for extra in lines[1:]:
                ensure_tailor_space(1)
                extra_font_name = tamil_font if has_tamil_chars(extra) else bold_font
                draw_string_safe(value_x, y, extra, extra_font_name, text_font_size)
                y -= line_height

        def draw_tailor_item_labeled(item_name: str, qty_value: int):
            nonlocal y
            def has_tamil_chars(text: str) -> bool:
                return any(0x0B80 <= ord(ch) <= 0x0BFF for ch in str(text or ""))
            text = str(item_name or "").strip() or "Item"
            lines = wrap_text(text, max(12, wrap_len - 24)) or ["Item"]
            ensure_tailor_space(len(lines))
            draw_string_safe(tailor_left_x, y, "Items", bold_font, heading_item_font_size)
            draw_string_safe(tailor_colon_x, y, ":", regular_font, heading_item_font_size)
            first_font_name = tamil_font if has_tamil_chars(lines[0]) else bold_font
            draw_string_safe(tailor_value_x, y, lines[0], first_font_name, heading_item_font_size)
            pdf.setFont(bold_font, heading_item_font_size)
            qty_text = _fit_tailor_header_text(f"Qty: {max(1, int(qty_value))}", header_col_width, bold_font, float(heading_item_font_size))
            pdf.drawString(header_col3_x, y, qty_text)
            y -= line_height
            for extra in lines[1:]:
                ensure_tailor_space(1)
                extra_font_name = tamil_font if has_tamil_chars(extra) else bold_font
                draw_string_safe(tailor_value_x, y, extra, extra_font_name, heading_item_font_size)
                y -= line_height

        def draw_tailor_measure_values(values: list[tuple[str, str]], is_shirt: bool = False):
            nonlocal y
            def has_tamil_chars(text: str) -> bool:
                return any(0x0B80 <= ord(ch) <= 0x0BFF for ch in str(text or ""))

            clean_pairs = [
                (str(label).strip(), str(value).strip())
                for label, value in values
                if str(label).strip() and str(value).strip()
            ]
            if not clean_pairs:
                draw_tailor_line("-")
                return
            columns: list[tuple[str, list[str]]] = []
            for label, raw_value in clean_pairs:
                parts = [p.strip() for p in str(raw_value).split(",") if p and p.strip()]
                if not parts:
                    continue
                # Keep PDF wording exactly as the incoming measurement label.
                display_label = str(label).strip()
                columns.append((display_label, parts))

            if not columns:
                draw_tailor_line("-")
                return

            available_width = max(0.0, tailor_right_x - tailor_left_x)
            # Compact measurement typography to avoid overlap/split on long slips.
            # Measurement labels should remain slightly smaller than values for clarity.
            label_font_size = max(6.8, float(req_note_font_size) - 3.0)
            value_font_size = max(8.4, float(tailor_font_size) - 1.2) + 2.0
            # Fixed spacing between measurement columns.
            column_gap = 5.0 * mm
            value_font_name = bold_font
            # Keep line spacing tight but readable for dense measurement rows.
            # Give Tamil glyphs and combining marks a little more vertical room.
            row_height = max(line_height * 1.08, value_font_size * 1.24)

            def wrap_token_lines(
                token: str,
                font_name: str,
                font_size: float,
                max_width: float,
                min_chars_before_split: int = 10,
            ) -> list[str]:
                text = str(token or "").strip() or "-"
                if max_width <= 0:
                    return [text]
                if pdf.stringWidth(text, font_name, font_size) <= max_width:
                    return [text]
                def split_clusters(value: str) -> list[str]:
                    clusters: list[str] = []
                    for ch in str(value or ""):
                        if not clusters:
                            clusters.append(ch)
                            continue
                        cp = ord(ch)
                        is_mark = unicodedata.combining(ch) != 0
                        is_joiner = ch in ("\u200c", "\u200d")
                        # Tamil dependent vowel signs and virama should stay with base glyph.
                        is_tamil_sign = 0x0BBE <= cp <= 0x0BCD
                        if is_mark or is_joiner or is_tamil_sign:
                            clusters[-1] += ch
                        else:
                            clusters.append(ch)
                    return clusters or ["-"]

                def slice_by_clusters(value: str, cluster_count: int) -> tuple[str, str]:
                    if cluster_count <= 0:
                        return "", value
                    clusters = split_clusters(value)
                    left = "".join(clusters[:cluster_count])
                    right = "".join(clusters[cluster_count:])
                    return left, right

                lines: list[str] = []
                remaining = text
                while remaining:
                    if pdf.stringWidth(remaining, font_name, font_size) <= max_width:
                        lines.append(remaining)
                        break
                    cut = len(remaining)
                    while cut > 0 and pdf.stringWidth(remaining[:cut], font_name, font_size) > max_width:
                        cut -= 1
                    if cut <= 0:
                        lines.append(remaining)
                        break
                    split_at = remaining.rfind(" ", 0, cut + 1)
                    if split_at > 0:
                        line_part = remaining[:split_at].rstrip()
                        remaining = remaining[split_at + 1 :].lstrip()
                    else:
                        remaining_clusters = split_clusters(remaining)
                        min_cut = min(len(remaining_clusters), max(1, int(min_chars_before_split)))
                        if cut < min_cut:
                            probe = min_cut
                            while probe > cut:
                                probe_text, _ = slice_by_clusters(remaining, probe)
                                if pdf.stringWidth(probe_text, font_name, font_size) <= max_width:
                                    cut = probe
                                    break
                                probe -= 1
                        line_part, remaining = slice_by_clusters(remaining, cut)
                        line_part = line_part.rstrip()
                        remaining = remaining.lstrip()
                    if line_part:
                        lines.append(line_part)
                    elif remaining:
                        first_cluster, rest_clusters = slice_by_clusters(remaining, 1)
                        lines.append(first_cluster)
                        remaining = rest_clusters.lstrip()
                return lines or ["-"]

            def draw_measure_columns(columns_slice: list[tuple[str, list[str]]]):
                nonlocal y
                if not columns_slice:
                    return
                count = len(columns_slice)
                total_gap = column_gap * float(max(0, count - 1))
                usable_width = max(1.0, available_width - total_gap)

                # Size each column by its content (header/value), then fit to available width.
                desired_widths: list[float] = []
                min_col_width = max(17.0 * mm, min_slot_width)
                for label, value_parts in columns_slice:
                    label_font_name = tamil_font if has_tamil_chars(label) else bold_font
                    label_w = string_width_safe(label, label_font_name, label_font_size)
                    value_w = 0.0
                    for token in value_parts:
                        token_font_name = tamil_font if has_tamil_chars(token) else value_font_name
                        value_w = max(value_w, string_width_safe(token, token_font_name, value_font_size))
                    content_w = max(label_w, value_w)
                    desired_widths.append(max(min_col_width, content_w + (3.5 * mm)))

                desired_sum = sum(desired_widths)
                if desired_sum <= 0:
                    slot_widths = [usable_width / float(max(1, count))] * count
                else:
                    scale = usable_width / desired_sum
                    slot_widths = [max(min_col_width, w * scale) for w in desired_widths]
                    fixed_sum = sum(slot_widths)
                    if fixed_sum > usable_width:
                        # If min-width clamp overflowed, rebalance equally to fit.
                        slot_widths = [usable_width / float(max(1, count))] * count
                    elif fixed_sum < usable_width:
                        # Distribute remaining width to keep right edge aligned.
                        slot_widths[-1] += (usable_width - fixed_sum)

                prepared_columns: list[tuple[float, float, float, list[tuple[str, str]], list[tuple[str, str]]]] = []
                max_label_lines = 1
                max_value_lines = 1

                run_x = tailor_left_x
                for idx, (label, value_parts) in enumerate(columns_slice):
                    slot_width = slot_widths[idx]
                    slot_left_x = run_x
                    slot_right_x = slot_left_x + slot_width
                    slot_center_x = slot_left_x + (slot_width / 2.0)
                    slot_inner_width = slot_width * 0.92

                    label_font_name = tamil_font if has_tamil_chars(label) else bold_font
                    label_lines = [
                        (token, label_font_name)
                        for token in wrap_token_lines(label, label_font_name, label_font_size, slot_inner_width)
                    ]
                    value_lines: list[tuple[str, str]] = []
                    for token in value_parts:
                        token_font_name = tamil_font if has_tamil_chars(token) else value_font_name
                        for wrapped in wrap_token_lines(token, token_font_name, value_font_size, slot_inner_width):
                            value_lines.append((wrapped, token_font_name))
                    if not value_lines:
                        value_lines = [("-", value_font_name)]

                    prepared_columns.append((slot_left_x, slot_right_x, slot_center_x, label_lines, value_lines))
                    max_label_lines = max(max_label_lines, len(label_lines))
                    max_value_lines = max(max_value_lines, len(value_lines))
                    run_x = slot_right_x + column_gap

                label_block_gap = max(1.2, row_height * 0.16)
                total_lines = max_label_lines + max_value_lines
                required_lines = max(1, int(math.ceil((row_height * total_lines) / line_height)))
                ensure_tailor_space(required_lines)

                def draw_aligned(token: str, line_index: int, font_name: str, font_size: float, slot_left_x: float, slot_right_x: float, slot_center_x: float):
                    text = str(token or "").strip() or "-"
                    token_width = string_width_safe(text, font_name, font_size)
                    draw_x = slot_center_x - (token_width / 2.0)
                    draw_x = max(slot_left_x, min(draw_x, slot_right_x - token_width))
                    draw_x = max(tailor_left_x, min(draw_x, tailor_right_x - token_width))
                    draw_y = y - (row_height * line_index)
                    if line_index >= max_label_lines:
                        draw_y -= label_block_gap
                    draw_string_safe(draw_x, draw_y, text, font_name, font_size)

                for slot_left_x, slot_right_x, slot_center_x, label_lines, value_lines in prepared_columns:
                    for idx_label, (token, token_font) in enumerate(label_lines):
                        draw_aligned(token, idx_label, token_font, label_font_size, slot_left_x, slot_right_x, slot_center_x)
                    for idx_value, (token, token_font) in enumerate(value_lines):
                        draw_aligned(
                            token,
                            max_label_lines + idx_value,
                            token_font,
                            value_font_size,
                            slot_left_x,
                            slot_right_x,
                            slot_center_x,
                        )

                y -= (row_height * total_lines) + label_block_gap

            # Wider slot avoids Tamil labels/values colliding in dense rows.
            min_slot_width = 24.0 * mm
            # Printing rule: exactly up to 6 measurements per row.
            max_cols_per_row = min(6, len(columns))
            if max_cols_per_row <= 0:
                max_cols_per_row = len(columns)

            start_idx = 0
            while start_idx < len(columns):
                draw_measure_columns(columns[start_idx:start_idx + max_cols_per_row])
                start_idx += max_cols_per_row
                if start_idx < len(columns):
                    draw_tailor_gap(1.0)

        def start_new_tailor_page():
            nonlocal y, page_state_active
            if is_thermal_tailor:
                return
            draw_tailor_page_footer()
            if rotated_landscape_tailor and page_state_active:
                pdf.restoreState()
                page_state_active = False
            pdf.showPage()
            if rotated_landscape_tailor:
                pdf.saveState()
                pdf.translate(0, canvas_height)
                pdf.rotate(-90)
                page_state_active = True
            draw_logo_watermark()
            y = logical_height - 6 * mm
            draw_tailor_page_header(include_rule=True)

        def measurement_item_for_row(row):
            row_kind = (row["kind"] or "").strip()
            row_kind_lower = row_kind.lower()
            row_kind_norm = normalize_measure_type(row_kind)
            for item in order_items:
                item_kind = (item["item_type"] or "").strip()
                if not item_kind:
                    continue
                item_kind_lower = item_kind.lower()
                item_kind_norm = normalize_measure_type(item_kind)
                if item_kind_lower == row_kind_lower:
                    return item
                if row_kind_norm and item_kind_norm and row_kind_norm == item_kind_norm:
                    return item
                if row_kind_norm and row_kind_norm in item_kind_lower:
                    return item
            return None

        y = logical_height - 6 * mm
        draw_tailor_page_header(include_rule=True)

        if matched_measurements:
            cur_order_no = customer_order_no_for_display(order)
            total_m = len(matched_measurements)
            prev_item_page_key = ""
            for idx, m in enumerate(matched_measurements, start=1):
                item_row = measurement_item_for_row(m)
                item_name = (m["kind"] or "Item").strip()
                qty_value = 1
                if item_row is not None:
                    item_name = (item_row["item_type"] or item_name).strip()
                    try:
                        qty_value = int(round(float(item_row["qty"] or 0)))
                    except Exception:
                        qty_value = 1
                qty_value = max(1, qty_value)
                item_page_key = normalize_measure_type(item_name) or item_name.lower()

                # Start a new page only when the item changes.
                if (not is_thermal_tailor) and idx > 1 and item_page_key != prev_item_page_key:
                    start_new_tailor_page()
                prev_item_page_key = item_page_key

                draw_tailor_item_labeled(item_name, qty_value)
                draw_tailor_gap(1.0)

                draw_tailor_line("Measurements", bold=True)
                draw_tailor_gap(1.0)
                cat_slip_num = f"{cur_order_no}/{idx}" if total_m > 1 else cur_order_no
                draw_tailor_line(f"{cat_slip_num} - {item_name}", bold=True)
                # Keep size row visually aligned with the measurement heading block.
                draw_tailor_gap(1.0)
                values = measurement_values(m)
                draw_tailor_measure_values(values, is_shirt=("shirt" in item_page_key))

                m_notes = (m["notes"] or "").strip() if "notes" in m.keys() else ""
                item_requirements = extract_requirements(m_notes) or global_requirements
                item_note_lines = extract_item_notes(m_notes)
                if item_requirements or item_note_lines:
                    align_tailor_requirements_start()

                if item_requirements:
                    req_text = ", ".join([str(r).strip() for r in item_requirements if str(r).strip()])
                    draw_tailor_labeled_value("Requirements", req_text, single_line=False, font_size=req_note_font_size)
                    draw_tailor_gap(1.0)

                if item_note_lines:
                    note_text = "\n".join([str(n).strip() for n in item_note_lines if str(n).strip()])
                    draw_tailor_labeled_value("Notes", note_text, single_line=False, font_size=req_note_font_size)
                    draw_tailor_gap(1.0)

                draw_tailor_gap(1.0)

        notes_lines: list[str] = []
        if order_notes_raw:
            for line in str(order_notes_raw).splitlines():
                if line.strip().lower().startswith("requirements:"):
                    continue
                notes_lines.extend(extract_tailor_notes(line))

        for item in order_items:
            item_note = (item["notes"] or "").strip() if "notes" in item.keys() else ""
            if item_note:
                notes_lines.extend(extract_tailor_notes(item_note))

        if not matched_measurements:
            if global_requirements:
                align_tailor_requirements_start()
                req_text = ", ".join([str(r).strip() for r in global_requirements if str(r).strip()])
                draw_tailor_labeled_value("Requirements", req_text, single_line=False, font_size=req_note_font_size)
                draw_tailor_gap(1.0)
                draw_tailor_gap(1.0)

            if notes_lines:
                note_text = "\n".join([str(n).strip() for n in notes_lines if str(n).strip()])
                draw_tailor_labeled_value("Notes", note_text, single_line=False, font_size=req_note_font_size)
                draw_tailor_gap(1.0)

        draw_tailor_page_footer()

    if rotated_landscape_tailor and page_state_active:
        pdf.restoreState()
    pdf.save()
    return file_path

def upsert_customer(
    conn_or_name: sqlite3.Connection | str,
    name: str | None = None,
    phone: str | None = None,
    notes: str | None = None,
    address: str | None = None
) -> int:
    owns_conn = False
    if isinstance(conn_or_name, sqlite3.Connection):
        conn = conn_or_name
    else:
        # Support legacy positional usage: upsert_customer(name, phone, notes, address)
        if address is None and notes is not None and phone is not None:
            address = notes
        name, phone, notes = conn_or_name, name, phone
        conn = get_db()
        owns_conn = True
    if name is None:
        raise ValueError("Customer name is required.")
    cur = conn.cursor()
    phone = str(phone or "").strip()
    if not phone:
        # Material purchases can be recorded without a real phone number.
        # Use a unique numeric placeholder to satisfy the DB UNIQUE constraint.
        for _ in range(12):
            candidate = "9" + datetime.now().strftime("%y%m%d%H%M%S%f")
            candidate = candidate[:18]
            if not find_customer_by_phone(conn, candidate):
                phone = candidate
                break
        if not phone:
            phone = str(uuid.uuid4().int)[:18]
    if not is_valid_phone(phone):
        raise ValueError("Phone number can contain only digits and leading +.")

    row = find_customer_by_identity(conn, name, phone)

    if row:
        cur.execute(
            "UPDATE customers SET name = ?, phone = ?, address = ?, notes = ? WHERE id = ?",
            (name, phone, address, notes, row["id"]),
        )
        if owns_conn:
            conn.commit()
            conn.close()
        return int(row["id"])
    else:
        reseed_customers_identity_to_small_namespace(conn)
        code_row = cur.execute("SELECT ISNULL(MAX(TRY_CAST(customer_code AS INT)), 0) + 1 AS next_code FROM customers").fetchone()
        next_code = int(code_row["next_code"] if code_row and code_row["next_code"] else 1)
        cur.execute(
            """
            INSERT INTO customers (customer_code, name, phone, address, notes, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (next_code, name, phone, address, notes, now_str()),
        )
        if owns_conn:
            conn.commit()
            conn.close()
        if cur.lastrowid is None:
            raise RuntimeError("Customer insert failed: could not read new ID from database.")
        return int(cur.lastrowid)


def compute_order_quantity_total(order, item_rows: list | None = None, material_rows: list | None = None) -> int:
    total = Decimal("0")

    def add_qty(raw_value) -> None:
        nonlocal total
        try:
            qty = Decimal(str(raw_value if raw_value is not None else 0))
        except Exception:
            qty = Decimal("0")
        if qty <= 0:
            return
        total += qty

    if item_rows:
        for row in item_rows:
            add_qty(row["qty"] if hasattr(row, "keys") else row.get("qty"))

    if material_rows:
        for row in material_rows:
            add_qty(row["qty"] if hasattr(row, "keys") else row.get("qty"))

    if total <= 0:
        raw_qty = None
        if hasattr(order, "keys"):
            raw_qty = order.get("quantity_total")
        elif isinstance(order, dict):
            raw_qty = order.get("quantity_total")
        add_qty(raw_qty)

    if total <= 0:
        return 1

    try:
        return int(total) if total == total.to_integral_value() else int(total.to_integral_value(rounding=ROUND_HALF_UP))
    except Exception:
        return max(int(float(total)), 1)


# def upsert_customer(name: str, phone: str, notes: str | None, address: str | None = None) -> int:
#     conn = get_db()
#     cur = conn.cursor()
#     cur.execute("SELECT id FROM customers WHERE phone = ?", (phone,))
#     row = cur.fetchone()
#     if row:
#         cur.execute(
#             "UPDATE customers SET name = ?, address = ?, notes = ? WHERE id = ?",
#             (name, address, notes, row["id"]),
#         )
#         customer_id = row["id"]
#     else:
#         cur.execute(
#             "INSERT INTO customers (name, phone, address, notes, created_at) VALUES (?, ?, ?, ?, ?)",
#             (name, phone, address, notes, now_str()),
#         )
#         customer_id = cur.lastrowid
#     conn.commit()
#     conn.close()
#     return int(customer_id)


def measurement_raw_map(row) -> dict[str, str]:
    """Measurement values exactly as typed (stored as JSON in measurements.raw_values)."""
    try:
        if row is None or not hasattr(row, "keys") or "raw_values" not in row.keys():
            return {}
        data = json.loads(row["raw_values"] or "{}")
        return {str(k).lower(): str(v) for k, v in data.items() if str(v or "").strip()} if isinstance(data, dict) else {}
    except Exception:
        return {}


def measurement_value_text(row, key: str) -> str:
    """Value to show/print for a measurement column: typed text first, number as fallback (old orders)."""
    raw = measurement_raw_map(row).get(str(key).lower())
    if raw:
        return raw.strip()
    try:
        value = row[key] if key in row.keys() else None
    except Exception:
        value = None
    return str(fmt_measure(value) or "").strip()


@app.template_global("measure_text")
def jinja_measure_text(row, key: str) -> str:
    """In templates: {{ measure_text(m, 'chest') }} prints the value exactly as typed."""
    return measurement_value_text(row, key)


def measurement_note_value_text(value) -> str:
    """Values kept in notes are already the typed text: print them unchanged."""
    return str(value or "").strip()


def create_measurement(
    customer_id: int,
    kind: str,
    fields: dict[str, str],
    allow_empty: bool = False,
    order_id: int | None = None,
    conn: sqlite3.Connection | None = None,
) -> None:
    numeric_keys = [
        "neck",
        "chest",
        "waist",
        "hip",
        "shoulder",
        "sleeve",
        "length",
        "cuff",
        "inseam",
        "outseam",
        "thigh",
        "knee",
        "bottom",
    ]
    invalid_lines: list[str] = []
    numeric_values: dict[str, float | None] = {}
    for key in numeric_keys:
        raw = str(fields.get(key) or "").strip()
        if not raw:
            numeric_values[key] = None
            continue
        parsed = parse_measure_value(raw)
        if parsed is None:
            numeric_values[key] = None
            invalid_lines.append(f"{key}: {raw}")
            continue
        numeric_values[key] = parsed

    notes_text = str(fields.get("notes") or "").strip()
    if invalid_lines:
        invalid_text = "Invalid measurement values:\n" + "\n".join(invalid_lines)
        notes_text = f"{notes_text}\n{invalid_text}".strip() if notes_text else invalid_text

    values = {
        "measure_status": (fields.get("measure_status") or "In-Progress"),
        "neck": numeric_values["neck"],
        "chest": numeric_values["chest"],
        "waist": numeric_values["waist"],
        "hip": numeric_values["hip"],
        "shoulder": numeric_values["shoulder"],
        "sleeve": numeric_values["sleeve"],
        "length": numeric_values["length"],
        "cuff": numeric_values["cuff"],
        "inseam": numeric_values["inseam"],
        "outseam": numeric_values["outseam"],
        "thigh": numeric_values["thigh"],
        "knee": numeric_values["knee"],
        "bottom": numeric_values["bottom"],
        "assigned_tailor": fields.get("assigned_tailor") or None,
        "notes": notes_text or None,
    }
    if not allow_empty and not any(values.values()):
        return
    # Keep exactly what was typed (e.g. "21/4", "1 1/2, 2 1/4") for the tailor copy.
    raw_typed = {key: str(fields.get(key) or "").strip() for key in numeric_keys if str(fields.get(key) or "").strip()}
    raw_values_json = json.dumps(raw_typed, ensure_ascii=False) if raw_typed else None

    owns_conn = conn is None
    conn = conn or get_db()
    conn.execute(
        """
        INSERT INTO measurements (
            customer_id, order_id, measure_status, kind, neck, chest, waist, hip, shoulder, sleeve, length, cuff,
            inseam, outseam, thigh, knee, bottom, assigned_tailor, notes, raw_values, created_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            customer_id,
            order_id,
            values["measure_status"],
            kind,
            values["neck"],
            values["chest"],
            values["waist"],
            values["hip"],
            values["shoulder"],
            values["sleeve"],
            values["length"],
            values["cuff"],
            values["inseam"],
            values["outseam"],
            values["thigh"],
            values["knee"],
            values["bottom"],
            values["assigned_tailor"],
            values["notes"],
            raw_values_json,
            now_str(),
        ),
    )
    if owns_conn:
        conn.commit()
        conn.close()


def generate_tailor_code(conn: sqlite3.Connection) -> str:
    return next_staff_code_for_role(conn, "S")


def _staff_prefix(role: str | None) -> str:
    role_text = (role or "").strip()
    if not role_text:
        return "S"
    first = role_text[0].upper()
    return first if first.isalpha() else "S"


def staff_code_from_role(role: str | None, staff_id: int) -> str:
    prefix = _staff_prefix(role)
    return f"{prefix}{int(staff_id):03d}"


def next_staff_code_for_role(conn: sqlite3.Connection, role: str | None) -> str:
    prefix = _staff_prefix(role)
    rows = conn.execute(
        "SELECT tailor_code FROM tailors WHERE tailor_code LIKE ?",
        (f"{prefix}%",),
    ).fetchall()
    max_num = 0
    for row in rows:
        value = str(row["tailor_code"] or "").strip()
        if not value.startswith(prefix):
            continue
        digits = value[1:]
        if digits.isdigit():
            max_num = max(max_num, int(digits))
    return f"{prefix}{(max_num + 1):03d}"


def clean_staff_name(name: str | None) -> str:
    text = (name or "").strip()
    if not text:
        return ""
    lowered = text.lower()
    prefixes = [
        "pant tailor ",
        "shirt tailor ",
        "tailor ",
    ]
    for p in prefixes:
        if lowered.startswith(p):
            return text[len(p):].strip() or text
    return text


def get_setting(key: str, default: str = "") -> str:
    conn = get_db()
    row = conn.execute("SELECT value FROM app_settings WHERE [key] = ?", (key,)).fetchone()
    conn.close()
    return row["value"] if row else default


def set_setting(key: str, value: str) -> None:
    conn = get_db()
    exists = conn.execute(
        "SELECT id FROM app_settings WHERE [key] = ?",
        (key,),
    ).fetchone()
    if exists:
        conn.execute(
            "UPDATE app_settings SET value = ? WHERE [key] = ?",
            (value, key),
        )
    else:
        conn.execute(
            "INSERT INTO app_settings ([key], value) VALUES (?, ?)",
            (key, value),
        )
    conn.commit()
    conn.close()


WA_DEFAULT_MESSAGES = {
    "new": (
        "Hello {customer_name}, your order {order_no} has been confirmed.\n"
        "Items: {items}\n"
        "Total: \u20b9{total}\n"
        "Advance: \u20b9{advance}\n"
        "Balance: \u20b9{balance}\n"
        "Delivery date: {due_date}\n"
        "Thank you for choosing {company_name}. We will keep you updated and have your order ready on time."
    ),
    "completed": (
        "Hello {customer_name}, your order {order_no} is completed.\n"
        "Items: {items}\n"
        "Total: \u20b9{total}\n"
        "Balance: \u20b9{balance}\n"
        "Thank you for choosing {company_name}. Please visit us at your convenience to collect your order."
    ),
    "delivered": (
        "Hello {customer_name}, your order {order_no} has been delivered.\n"
        "Thank you for choosing {company_name}. We hope you love your outfit and look forward to serving you again!"
    ),
}


def normalize_whatsapp_number(raw_phone: str | None) -> str:
    """Return the customer's mobile as international digits (e.g. 919876543210).

    Handles '+91 98765 43210', '098765-43210', '0091 9876543210' and fields that
    hold more than one number ('9876543210 / 9123456789' -> first number only).
    Returns '' when no usable mobile number is found.
    """
    text = str(raw_phone or "").strip()
    if not text or _PLACEHOLDER_PHONE_RE.fullmatch(text):
        return ""
    country = "".join(ch for ch in get_setting("wa_country_code", "91") if ch.isdigit()) or "91"
    for part in re.split(r"[,/;|&\n]+|\bor\b", text):
        digits = "".join(ch for ch in part if ch.isdigit()).lstrip("0")
        if len(digits) == 10:
            return country + digits
        if 11 <= len(digits) <= 15:
            return digits
    return ""


def build_whatsapp_share(order_id: int, kind: str) -> dict | None:
    """Build a WhatsApp chat link for an order. kind: new | completed | delivered."""
    from urllib.parse import quote
    if kind not in WA_DEFAULT_MESSAGES:
        return None
    if get_setting("wa_enabled", "1") != "1":
        return None
    conn = get_db()
    try:
        row = conn.execute(
            """
            SELECT o.*, c.name AS customer_name, c.phone AS customer_phone
            FROM orders o
            LEFT JOIN customers c ON c.id = o.customer_id
            WHERE o.id = ?
            """,
            (order_id,),
        ).fetchone()
        item_rows = conn.execute(
            "SELECT item_type, qty FROM order_items WHERE order_id = ? ORDER BY id ASC",
            (order_id,),
        ).fetchall() if row else []
    finally:
        conn.close()
    if not row:
        return None
    order = dict(row)

    # Items: "Shirt x2, Pant" (same item types are merged).
    item_counts: dict[str, int] = {}
    for it in item_rows:
        label = " ".join(str(it["item_type"] or "").split())
        if not label:
            continue
        try:
            qty = int(float(it["qty"] or 1))
        except (TypeError, ValueError):
            qty = 1
        item_counts[label] = item_counts.get(label, 0) + max(qty, 1)
    items_text = ", ".join(
        f"{label} x{qty}" if qty > 1 else label for label, qty in item_counts.items()
    ) or "-"

    number = normalize_whatsapp_number(order.get("customer_phone"))
    if not number:
        return {"error": "No valid mobile number on this customer, so WhatsApp can't be opened.", "kind": kind}

    def num(v) -> float:
        try:
            return float(v or 0)
        except (TypeError, ValueError):
            return 0.0

    def money(v: float) -> str:
        return f"{v:.2f}"

    total_num = num(order.get("total_amount"))
    advance_num = num(order.get("advance_amount"))
    paid_num = num(order.get("paid_amount"))
    # Same formula as the order detail page / bill.
    balance_num = max(total_num - advance_num - paid_num, 0)

    # Order number exactly as shown in the app (e.g. 1023/2 or M15), not the invoice id.
    try:
        order_no_text = str(order_display_id(order) or "").strip()
    except Exception:
        order_no_text = ""
    order_no_text = order_no_text or str(order.get("order_no") or order.get("invoice_id") or order_id)

    customer_name = " ".join(str(order.get("customer_name") or "").split()) or "Customer"
    try:
        customer_id_text = str(customer_display_id(int(order.get("customer_id") or 0)))
    except (TypeError, ValueError):
        customer_id_text = ""

    values = {
        "customer_name": customer_name,
        "name": customer_name,
        "customer_id": customer_id_text,
        "items": items_text,
        "order_no": order_no_text,
        "order_id": order_no_text,
        "invoice_id": str(order.get("invoice_id") or ""),
        "total": money(total_num),
        "amount": money(total_num),
        "advance": money(advance_num),
        "paid": money(paid_num),
        "balance": money(balance_num),
        "due_date": date_only(order.get("due_date")) if order.get("due_date") else "-",
        "company_name": (
            get_setting("dashboard_company_name", "iLogic Tech").strip()
            or get_setting("company_name", "").strip()
            or get_setting("branch_name", "").strip()
        ),
        "company_phone": get_setting("company_phone", "").strip(),
        "address": get_setting("address_name", "").strip(),
    }
    # Fixed (static) message format — not taken from Settings.
    template = WA_DEFAULT_MESSAGES[kind]
    template = template.replace("\r\n", "\n").replace("\r", "\n")
    message = re.sub(
        r"\{\s*([A-Za-z_]+)\s*\}",
        lambda m: values.get(m.group(1).lower(), m.group(0)),
        template,
    ).strip()
    text_param = quote(message, safe="")
    return {
        "kind": kind,
        # Desktop: WhatsApp Web. Phones: base.html swaps to mobile_url (opens the WhatsApp app).
        "url": f"https://web.whatsapp.com/send/?phone={number}&text={text_param}&type=phone_number&app_absent=0",
        "mobile_url": f"https://api.whatsapp.com/send/?phone={number}&text={text_param}&type=phone_number&app_absent=0",
        # WhatsApp Desktop app (Windows/Mac) if installed.
        "app_url": f"whatsapp://send?phone={number}&text={text_param}",
        "number": number,
        "message": message,
        "customer_name": customer_name,
        "order_id": order_id,
        # Customer copy PDF that is downloaded together with the WhatsApp chat (new orders only).
        "pdf_url": (url_for("order_print_customer", order_id=order_id, download=1, share=1) if kind == "new" else ""),
    }


@app.context_processor
def inject_app_setting():
    def branding_url(setting_key: str, fallback: str = "") -> str:
        """Return a static URL for a configured branding asset.

        Only relative paths inside static are accepted so a Settings value cannot
        turn an image element into a link to an arbitrary local file.
        """
        filename = (get_setting(setting_key, fallback) or fallback).strip().replace("\\", "/")
        filename = filename.lstrip("/")
        if not filename or ".." in filename.split("/"):
            filename = fallback
        if filename.startswith("uploads/branding/"):
            return url_for("branding_asset", filename=os.path.basename(filename))
        return url_for("static", filename=filename)

    wa_share = None
    try:
        wa_kind = (request.args.get("wa") or "").strip().lower()
        wa_order = (request.args.get("wa_order") or request.view_args.get("order_id") or "")
        if wa_kind and str(wa_order).isdigit():
            wa_share = build_whatsapp_share(int(wa_order), wa_kind)
    except Exception:
        wa_share = None

    return {"app_setting": get_setting, "branding_url": branding_url, "wa_share": wa_share}


def branding_file_path(filename: str, fallback: str = "") -> str:
    """Resolve a branding file for PDFs in development and packaged builds."""
    value = (filename or fallback).strip().replace("\\", "/").lstrip("/")
    if value.startswith("uploads/branding/"):
        return os.path.join(BRANDING_UPLOAD_FOLDER, os.path.basename(value))
    resource_dir = sys._MEIPASS if getattr(sys, "frozen", False) else APP_DIR
    return os.path.join(resource_dir, "static", value)


@app.route("/branding/<path:filename>")
def branding_asset(filename):
    return send_from_directory(BRANDING_UPLOAD_FOLDER, filename)


def parse_order_tax_payload(form, total_value: float | None) -> dict[str, float]:
    def to_float(name: str, default: float = 0.0) -> float:
        raw = (form.get(name) or "").strip()
        try:
            value = float(raw)
        except (TypeError, ValueError):
            return default
        return value if math.isfinite(value) else default

    taxable_amount = max(0.0, to_float("taxable_amount", 0.0))
    gst_percent = max(0.0, to_float("gst_percent", 0.0))
    gst_amount = max(0.0, to_float("gst_amount", 0.0))
    cgst_percent = max(0.0, to_float("cgst_percent", 0.0))
    cgst_amount = max(0.0, to_float("cgst_amount", 0.0))
    sgst_percent = max(0.0, to_float("sgst_percent", 0.0))
    sgst_amount = max(0.0, to_float("sgst_amount", 0.0))

    if taxable_amount <= 0 and total_value:
        taxable_amount = max(0.0, float(total_value) - gst_amount)

    if gst_amount <= 0 and taxable_amount > 0 and gst_percent > 0:
        gst_amount = taxable_amount * gst_percent / 100.0

    if gst_percent <= 0 and taxable_amount > 0 and gst_amount > 0:
        gst_percent = (gst_amount * 100.0) / taxable_amount

    if cgst_amount <= 0 and gst_amount > 0:
        cgst_amount = gst_amount / 2.0
    if sgst_amount <= 0 and gst_amount > 0:
        sgst_amount = gst_amount / 2.0
    if cgst_percent <= 0 and gst_percent > 0:
        cgst_percent = gst_percent / 2.0
    if sgst_percent <= 0 and gst_percent > 0:
        sgst_percent = gst_percent / 2.0

    return {
        "taxable_amount": round(taxable_amount, 2),
        "gst_percent": round(gst_percent, 2),
        "gst_amount": round(gst_amount, 2),
        "cgst_percent": round(cgst_percent, 2),
        "cgst_amount": round(cgst_amount, 2),
        "sgst_percent": round(sgst_percent, 2),
        "sgst_amount": round(sgst_amount, 2),
    }


def parse_order_discount_amount(form, taxable_amount: float) -> float:
    raw_discount = (form.get("discount") or "").strip()
    try:
        discount_value = float(raw_discount) if raw_discount else 0.0
    except (TypeError, ValueError):
        discount_value = 0.0
    if not math.isfinite(discount_value):
        discount_value = 0.0
    discount_value = max(0.0, discount_value)

    discount_mode = (form.get("discount_type") or "percent").strip().lower()
    if discount_mode == "amount":
        return round(discount_value, 2)

    if discount_value <= 0:
        return 0.0
    if discount_value >= 100:
        return 0.0
    subtotal = taxable_amount / (1.0 - (discount_value / 100.0))
    discount_amount = max(0.0, subtotal - taxable_amount)
    return round(discount_amount, 2)


def resolve_existing_order_discount_amount(raw_discount: str | None, discount_mode: str | None, subtotal_amount: float) -> float:
    try:
        discount_value = float((raw_discount or "").strip()) if str(raw_discount or "").strip() else 0.0
    except (TypeError, ValueError):
        discount_value = 0.0
    if not math.isfinite(discount_value):
        discount_value = 0.0
    discount_value = max(0.0, discount_value)
    subtotal_amount = max(0.0, float(subtotal_amount or 0))
    if subtotal_amount <= 0:
        return 0.0

    mode = (discount_mode or "percent").strip().lower()
    if mode == "amount":
        return round(min(discount_value, subtotal_amount), 2)

    percent_value = min(discount_value, 100.0)
    return round(subtotal_amount * (percent_value / 100.0), 2)


def build_order_financial_snapshot(subtotal_amount: float, discount_amount: float, gst_percent: float) -> dict[str, float]:
    subtotal_amount = max(0.0, float(subtotal_amount or 0))
    discount_amount = max(0.0, min(float(discount_amount or 0), subtotal_amount))
    gst_percent = max(0.0, float(gst_percent or 0))
    taxable_amount = max(0.0, subtotal_amount - discount_amount)
    gst_amount = round(taxable_amount * gst_percent / 100.0, 2) if gst_percent > 0 else 0.0
    total_amount = round(taxable_amount + gst_amount, 2)
    cgst_percent = round(gst_percent / 2.0, 2) if gst_percent > 0 else 0.0
    sgst_percent = round(gst_percent / 2.0, 2) if gst_percent > 0 else 0.0
    cgst_amount = round(gst_amount / 2.0, 2) if gst_amount > 0 else 0.0
    sgst_amount = round(gst_amount / 2.0, 2) if gst_amount > 0 else 0.0
    return {
        "subtotal_amount": round(subtotal_amount, 2),
        "discount_amount": round(discount_amount, 2),
        "taxable_amount": round(taxable_amount, 2),
        "gst_percent": round(gst_percent, 2),
        "gst_amount": gst_amount,
        "cgst_percent": cgst_percent,
        "cgst_amount": cgst_amount,
        "sgst_percent": sgst_percent,
        "sgst_amount": sgst_amount,
        "total_amount": total_amount,
    }


def is_gst_enabled_for_order_type(order_type: str) -> bool:
    key = (order_type or "").strip().lower()
    setting_map = {
        "tailoring": ("gst_enable_tailoring", "1"),
        "alteration": ("gst_enable_alteration", "0"),
        "material": ("gst_enable_material", "0"),
    }
    setting_key, default_value = setting_map.get(key, ("gst_enable_tailoring", "1"))
    return get_setting(setting_key, default_value).strip() == "1"


def apply_gst_toggle_to_tax_payload(
    tax_payload: dict[str, float],
    total_value: float | None,
    gst_enabled: bool,
) -> dict[str, float]:
    if gst_enabled:
        return tax_payload
    safe_total = max(0.0, float(total_value or 0.0))
    return {
        "taxable_amount": round(safe_total, 2),
        "gst_percent": 0.0,
        "gst_amount": 0.0,
        "cgst_percent": 0.0,
        "cgst_amount": 0.0,
        "sgst_percent": 0.0,
        "sgst_amount": 0.0,
    }


def get_installed_printer_names() -> list[str]:
    if os.name != "nt":
        return []
    try:
        import win32print  # type: ignore
    except Exception:
        return []
    try:
        flags = win32print.PRINTER_ENUM_LOCAL | win32print.PRINTER_ENUM_CONNECTIONS
        rows = win32print.EnumPrinters(flags)
        names = [str(row[2]).strip() for row in rows if len(row) > 2 and str(row[2]).strip()]
        return sorted(set(names), key=str.lower)
    except Exception:
        return []


def archive_print_softcopy(pdf_path: str, order_id: int, mode: str) -> str:
    if getattr(sys, "frozen", False):
        base_dir = os.path.dirname(sys.executable)
    else:
        base_dir = APP_DIR
    target_dir = os.path.join(base_dir, "print_softcopies")
    os.makedirs(target_dir, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    target_name = f"order_{order_id}_{mode}_{stamp}.pdf"
    target_path = os.path.join(target_dir, target_name)
    shutil.copy2(pdf_path, target_path)
    return target_path


def print_pdf_to_configured_printer(pdf_path: str, printer_name: str) -> tuple[bool, str]:
    if os.name != "nt":
        return False, "Auto print is supported on Windows only."
    clean_printer = printer_name.strip()
    errors: list[str] = []

    try:
        import win32api  # type: ignore
        try:
            if clean_printer:
                win32api.ShellExecute(0, "printto", pdf_path, f'"{clean_printer}"', ".", 0)
                return True, ""
        except Exception as ex:
            errors.append(f"win32 printto: {ex}")
        try:
            win32api.ShellExecute(0, "print", pdf_path, None, ".", 0)
            return True, ""
        except Exception as ex:
            errors.append(f"win32 print: {ex}")
    except Exception:
        errors.append("win32api not available")

    # Fallback path: use PowerShell print verbs.
    try:
        safe_pdf = pdf_path.replace("'", "''")
        if clean_printer:
            safe_printer = clean_printer.replace("'", "''")
            script = (
                f"Start-Process -FilePath '{safe_pdf}' "
                f"-Verb PrintTo -ArgumentList '\"{safe_printer}\"' -WindowStyle Hidden"
            )
        else:
            script = f"Start-Process -FilePath '{safe_pdf}' -Verb Print -WindowStyle Hidden"
        subprocess.run(
            ["powershell", "-NoProfile", "-Command", script],
            check=True,
            capture_output=True,
            text=True,
            timeout=20,
        )
        return True, ""
    except Exception as ex:
        errors.append(f"powershell print verb: {ex}")

    return False, "; ".join(errors)


def process_post_print_actions(pdf_path: str, order_id: int, mode: str) -> None:
    if not pdf_path or not os.path.exists(pdf_path):
        return
    try:
        archive_print_softcopy(pdf_path, order_id, mode)
    except Exception as ex:
        print(f"[PRINT] Softcopy save failed for order {order_id}: {ex}")
    if get_setting("auto_print_on_click", "0").strip() == "1":
        printer_name = get_setting("default_printer_name", "").strip()
        ok, err = print_pdf_to_configured_printer(pdf_path, printer_name)
        if not ok:
            print(f"[PRINT] Auto print failed for order {order_id}: {err}")


def force_print_to_selected_printer(pdf_path: str, order_id: int, mode: str) -> tuple[bool, str]:
    if not pdf_path or not os.path.exists(pdf_path):
        return False, "Print file not found."
    try:
        archive_print_softcopy(pdf_path, order_id, mode)
    except Exception as ex:
        print(f"[PRINT] Softcopy save failed for order {order_id}: {ex}")
    printer_name = get_setting("default_printer_name", "").strip()
    if not printer_name:
        return False, "Default printer is not configured in Settings."
    return print_pdf_to_configured_printer(pdf_path, printer_name)


def get_company_address_lines() -> list[str]:
    line1 = get_setting("address_line1", "").strip()
    line2 = get_setting("address_line2", "").strip()
    line3 = get_setting("address_line3", "").strip()
    lines = [line for line in (line1, line2, line3) if line]
    if lines:
        return lines

    # Backward compatibility for existing single-line address setting.
    fallback = get_setting("address_name", "").strip()
    if not fallback:
        return []
    parts = [part.strip() for part in re.split(r"[\r\n,]+", fallback) if part.strip()]
    return parts[:3]


def generate_inventory_code(conn: sqlite3.Connection, name: str) -> str:
    base = "".join(ch for ch in name.upper() if ch.isalnum())
    prefix = base[:3] if len(base) >= 3 else (base or "INV")
    cur = conn.cursor()
    cur.execute(
        "SELECT inventory_code FROM inventory WHERE inventory_code LIKE ? ORDER BY id DESC LIMIT 1",
        (f"{prefix}-%",),
    )
    row = cur.fetchone()
    if row and row["inventory_code"]:
        try:
            last_num = int(row["inventory_code"].split("-")[-1])
            return f"{prefix}-{last_num + 1:03d}"
        except ValueError:
            pass
    return f"{prefix}-001"


def generate_vendor_code(conn: sqlite3.Connection) -> str:
    cur = conn.cursor()
    cur.execute("SELECT vendor_code FROM vendors ORDER BY id DESC LIMIT 1")
    row = cur.fetchone()
    if row and row["vendor_code"] and row["vendor_code"].startswith("VND"):
        try:
            last_num = int(row["vendor_code"][3:])
            return f"VND{last_num + 1:04d}"
        except ValueError:
            pass
    cur.execute("SELECT COUNT(*) FROM vendors")
    count = cur.fetchone()[0] + 1
    return f"VND{count:04d}"

@app.route("/")
def home():
    if session.get("is_authenticated"):
        return redirect(url_for("dashboard"))
    return redirect(url_for("login"))


@app.route("/dashboard")
def dashboard():
    requested_workspace = request.args.get("workspace")
    if requested_workspace in {"textile", "showroom", "both"}:
        session["workspace_mode"] = requested_workspace
    if not session.get("is_super_admin") and session.get("workspace_mode") == "textile":
        return redirect(url_for("textile.dashboard"))
    if session.get("is_super_admin") and session.get("workspace_mode", "both") != "showroom":
        return redirect(url_for("textile.dashboard"))
    q = request.args.get("q", "").strip()
    profit_range = request.args.get("profit_range", "today").strip().lower()
    orders_range = request.args.get("orders_range", "today").strip().lower()
    from_date = request.args.get("from_date", "").strip()
    to_date = request.args.get("to_date", "").strip()
    inventory_category = request.args.get("inventory_category", "").strip()

    def _is_valid_iso_date(value: str) -> bool:
        try:
            datetime.strptime(value, "%Y-%m-%d")
            return True
        except ValueError:
            return False

    if from_date and not _is_valid_iso_date(from_date):
        from_date = ""
    if to_date and not _is_valid_iso_date(to_date):
        to_date = ""
    if from_date and to_date and from_date > to_date:
        from_date, to_date = to_date, from_date

    date_filter_active = bool(from_date and to_date)
    total_order_chip = "Range" if date_filter_active else "Today"
    conn = get_db()
    counts_sql = "SELECT orders.status, COUNT(*) as total FROM orders"
    counts_params = []
    if date_filter_active:
        counts_sql += " WHERE date(orders.created_at) BETWEEN ? AND ?"
        counts_params.extend([from_date, to_date])
    counts_sql += " GROUP BY orders.status"
    counts = {
        row["status"]: row["total"]
        for row in conn.execute(counts_sql, tuple(counts_params)).fetchall()
    }
    now_dt = datetime.now()
    today = now_dt.date()
    if date_filter_active:
        total_orders_today = conn.execute(
            """
            SELECT COUNT(*) AS total
            FROM orders
            WHERE date(created_at) BETWEEN ? AND ?
            """,
            (from_date, to_date),
        ).fetchone()
        total_items = conn.execute(
            """
            SELECT COUNT(*) AS total_items
            FROM orders
            WHERE order_type = 'Tailoring'
              AND status = 'Completed'
              AND date(created_at) BETWEEN ? AND ?
            """,
            (from_date, to_date),
        ).fetchone()
    else:
        total_orders_today = conn.execute(
            """
            SELECT COUNT(*) AS total
            FROM orders
            WHERE date(created_at) = ?
            """,
            (today.isoformat(),),
        ).fetchone()
        total_items = conn.execute(
            """
            SELECT COUNT(*) AS total_items
            FROM orders
            WHERE order_type = 'Tailoring' AND status = 'Completed'
            """
        ).fetchone()
    tomorrow = (today + timedelta(days=1)).isoformat()
    if date_filter_active:
        urgent_count = conn.execute(
            """
            SELECT COUNT(*) AS total
            FROM orders
            WHERE status NOT IN ('Cancelled', 'Delivered')
              AND due_date IS NOT NULL
              AND date(due_date) BETWEEN ? AND ?
            """,
            (from_date, to_date),
        ).fetchone()
    else:
        urgent_count = conn.execute(
            """
            SELECT COUNT(*) AS total
            FROM orders
            WHERE status NOT IN ('Cancelled', 'Delivered')
              AND due_date IS NOT NULL
              AND date(due_date) BETWEEN ? AND ?
            """,
            (today.isoformat(), tomorrow),
        ).fetchone()
    left2_date = (today + timedelta(days=2)).isoformat()
    if date_filter_active:
        left2_count = conn.execute(
            """
            SELECT COUNT(*) AS total
            FROM orders
            WHERE status != 'Cancelled'
              AND date(due_date) BETWEEN ? AND ?
            """,
            (from_date, to_date),
        ).fetchone()
    else:
        left2_count = conn.execute(
            """
            SELECT COUNT(*) AS total
            FROM orders
            WHERE status != 'Cancelled'
              AND date(due_date) = ?
            """,
            (left2_date,),
        ).fetchone()
    stock_units = conn.execute(
        "SELECT COALESCE(SUM(qty), 0) AS stock_units FROM inventory"
    ).fetchone()
    low_stock_count = conn.execute(
        "SELECT COUNT(*) AS low_stock FROM inventory WHERE qty <= 5"
    ).fetchone()

    if date_filter_active:
        recent_orders = conn.execute(
            """
            SELECT orders.*, customers.name, customers.phone
            FROM orders
            JOIN customers ON customers.id = orders.customer_id
            WHERE date(orders.created_at) BETWEEN ? AND ?
            ORDER BY orders.created_at DESC
            LIMIT 8
            """,
            (from_date, to_date),
        ).fetchall()

        active_orders = conn.execute(
            """
            SELECT orders.*, customers.name, customers.phone
            FROM orders
            JOIN customers ON customers.id = orders.customer_id
            WHERE orders.status != 'Delivered'
              AND date(orders.created_at) BETWEEN ? AND ?
            ORDER BY CASE WHEN orders.due_date IS NULL THEN 1 ELSE 0 END, orders.due_date ASC, orders.created_at DESC
            LIMIT 8
            """,
            (from_date, to_date),
        ).fetchall()
    else:
        recent_orders = conn.execute(
            """
            SELECT orders.*, customers.name, customers.phone
            FROM orders
            JOIN customers ON customers.id = orders.customer_id
            ORDER BY orders.created_at DESC
            LIMIT 8
            """
        ).fetchall()

        active_orders = conn.execute(
            """
            SELECT orders.*, customers.name, customers.phone
            FROM orders
            JOIN customers ON customers.id = orders.customer_id
            WHERE orders.status != 'Delivered'
            ORDER BY CASE WHEN orders.due_date IS NULL THEN 1 ELSE 0 END, orders.due_date ASC, orders.created_at DESC
            LIMIT 8
            """
        ).fetchall()

    completed_notifications = conn.execute(
        """
        SELECT n.order_id AS id,
               o.order_type,
               o.order_type_seq,
               o.order_no,
               o.due_date,
               ISNULL(o.completed_at, n.event_time) AS completed_at,
               o.created_at,
               c.name,
               c.phone
        FROM order_notifications n
        JOIN orders o ON o.id = n.order_id
        JOIN customers c ON c.id = o.customer_id
        WHERE n.event_type = 'completed'
          AND LOWER(ISNULL(o.status, '')) = 'completed'
        ORDER BY n.event_time DESC, n.id DESC
        LIMIT 12
        """
    ).fetchall()

    search_orders = []
    if q:
        q_like = f"%{q}%"
        q_numeric = q.replace("#", "").strip()
        q_numeric_value = int(q_numeric) if q_numeric.isdigit() else None
        prefixed_order_type = None
        prefixed_order_seq = None
        m = re.fullmatch(r"\s*([Mm])\s*#?\s*(\d+)\s*", q or "")
        if m:
            prefixed_order_seq = int(m.group(2))
            prefixed_order_type = "material"
        search_sql = """
            SELECT orders.*, customers.name, customers.phone
            FROM orders
            JOIN customers ON customers.id = orders.customer_id
            WHERE (
                customers.name LIKE ?
                OR customers.phone LIKE ?
                OR customers.address LIKE ?
                OR ISNULL(orders.invoice_id, '') LIKE ?
                OR ISNULL(orders.order_no, '') LIKE ?
                OR ISNULL(orders.assigned_tailor, '') LIKE ?
                OR EXISTS (
                    SELECT 1
                    FROM measurements m
                    WHERE m.order_id = orders.id
                      AND ISNULL(m.assigned_tailor, '') LIKE ?
                )
                OR (? IS NOT NULL AND (
                    LOWER(ISNULL(orders.order_type, '')) = ?
                    AND ISNULL(orders.order_type_seq, -1) = ?
                ))
                OR (? IS NOT NULL AND (
                    orders.id = ?
                    OR customers.id = ?
                    OR ISNULL(orders.customer_display_id, -1) = ?
                ))
            )
        """
        search_params = [
            q_like,
            q_like,
            q_like,
            q_like,
            q_like,
            q_like,
            q_like,
            prefixed_order_seq,
            prefixed_order_type,
            prefixed_order_seq,
            q_numeric_value,
            q_numeric_value,
            q_numeric_value,
            q_numeric_value,
        ]
        if date_filter_active:
            search_sql += " AND date(orders.created_at) BETWEEN ? AND ?"
            search_params.extend([from_date, to_date])
        search_sql += " ORDER BY orders.created_at DESC LIMIT 12"
        search_orders = conn.execute(
            search_sql,
            tuple(search_params),
        ).fetchall()

    low_stock = conn.execute(
        """
        SELECT * FROM inventory
        WHERE qty <= 5
        ORDER BY qty ASC
        LIMIT 6
        """
    ).fetchall()

    shirt_queue = conn.execute(
        """
        SELECT orders.id, orders.status, orders.due_date, customers.name, SUM(order_items.qty) as total_qty
        FROM orders
        JOIN customers ON customers.id = orders.customer_id
        JOIN order_items ON order_items.order_id = orders.id
        WHERE order_items.item_type = 'Shirt' AND orders.status != 'Delivered'
        GROUP BY orders.id, orders.status, orders.due_date, customers.name
        ORDER BY CASE WHEN orders.due_date IS NULL THEN 1 ELSE 0 END, orders.due_date ASC
        LIMIT 6
        """
    ).fetchall()

    pant_queue = conn.execute(
        """
        SELECT orders.id, orders.status, orders.due_date, customers.name, SUM(order_items.qty) as total_qty
        FROM orders
        JOIN customers ON customers.id = orders.customer_id
        JOIN order_items ON order_items.order_id = orders.id
        WHERE order_items.item_type = 'Pant' AND orders.status != 'Delivered'
        GROUP BY orders.id, orders.status, orders.due_date, customers.name
        ORDER BY CASE WHEN orders.due_date IS NULL THEN 1 ELSE 0 END, orders.due_date ASC
        LIMIT 6
        """
    ).fetchall()

    tailors = conn.execute(
        "SELECT * FROM tailors WHERE workspace = 'showroom' ORDER BY team, name"
    ).fetchall()

    if date_filter_active:
        tailoring_sales = conn.execute(
            """
            SELECT COALESCE(SUM(total_amount), 0) AS total
            FROM orders
            WHERE order_type IN ('Tailoring', 'Alteration')
              AND status != 'Cancelled'
              AND date(created_at) BETWEEN ? AND ?
            """,
            (from_date, to_date),
        ).fetchone()
        material_sales = conn.execute(
            """
            SELECT COALESCE(SUM(total_amount), 0) AS total
            FROM orders
            WHERE order_type = 'Material'
              AND status != 'Cancelled'
              AND date(created_at) BETWEEN ? AND ?
            """,
            (from_date, to_date),
        ).fetchone()
        total_expense = conn.execute(
            """
            SELECT COALESCE(SUM(amount), 0) AS total
            FROM expenses
            WHERE workspace = 'showroom'
              AND date(created_at) BETWEEN ? AND ?
            """,
            (from_date, to_date),
        ).fetchone()
    else:
        tailoring_sales = conn.execute(
            """
            SELECT COALESCE(SUM(total_amount), 0) AS total
            FROM orders
            WHERE order_type IN ('Tailoring', 'Alteration') AND status != 'Cancelled'
            """
        ).fetchone()
        material_sales = conn.execute(
            """
            SELECT COALESCE(SUM(total_amount), 0) AS total
            FROM orders
            WHERE order_type = 'Material' AND status != 'Cancelled'
            """
        ).fetchone()
        total_expense = conn.execute(
            "SELECT COALESCE(SUM(amount), 0) AS total FROM expenses "
            "WHERE workspace = 'showroom'"
        ).fetchone()
    total_salary = conn.execute(
        """
        SELECT COALESCE(SUM(s.salary_amount), 0) AS total
        FROM salaries s
        JOIN expenses e ON e.id = s.expense_id
        WHERE e.workspace = 'showroom'
        """
    ).fetchone()
    if date_filter_active:
        spent = conn.execute(
            """
            SELECT COALESCE(SUM(total_amount), 0) AS spent
            FROM vendor_purchase_orders
            WHERE date(purchased_at) BETWEEN ? AND ?
            """,
            (from_date, to_date),
        ).fetchone()
    else:
        spent = conn.execute(
            "SELECT COALESCE(SUM(total_amount), 0) AS spent FROM vendor_purchase_orders"
        ).fetchone()
    if date_filter_active:
        material_purchase_summary = conn.execute(
            """
            SELECT inventory.name AS material_name, COALESCE(SUM(order_material_items.qty), 0) AS total_qty
            FROM order_material_items
            JOIN inventory ON inventory.id = order_material_items.inventory_id
            JOIN orders ON orders.id = order_material_items.order_id
            WHERE orders.order_type = 'Material'
              AND orders.status != 'Cancelled'
              AND date(orders.created_at) BETWEEN ? AND ?
            GROUP BY inventory.name
            ORDER BY total_qty DESC, inventory.name ASC
            LIMIT 3
            """,
            (from_date, to_date),
        ).fetchall()
    else:
        material_purchase_summary = conn.execute(
            """
            SELECT inventory.name AS material_name, COALESCE(SUM(order_material_items.qty), 0) AS total_qty
            FROM order_material_items
            JOIN inventory ON inventory.id = order_material_items.inventory_id
            JOIN orders ON orders.id = order_material_items.order_id
            WHERE orders.order_type = 'Material' AND orders.status != 'Cancelled'
            GROUP BY inventory.name
            ORDER BY total_qty DESC, inventory.name ASC
            LIMIT 3
            """
        ).fetchall()
    tailoring_sales_value = float(tailoring_sales["total"] or 0)
    material_sales_value = float(material_sales["total"] or 0)
    total_profit = material_sales_value + tailoring_sales_value
    # `expenses` is the single source of truth for expense entries
    # (salary is also stored as an expense row). Do not add salary/purchase again.
    total_loss = float(total_expense["total"] or 0)
    revenue_value = total_profit - total_loss

    def month_start(d: datetime) -> datetime:
        return datetime(d.year, d.month, 1)

    def add_months(d: datetime, months: int) -> datetime:
        year = d.year + (d.month - 1 + months) // 12
        month = (d.month - 1 + months) % 12 + 1
        return datetime(year, month, 1)

    def normalize_range(key: str) -> str:
        if key in {"today", "yesterday", "week", "6month", "1year"}:
            return key
        return "today"

    def build_range_config(range_key: str):
        key = normalize_range(range_key)
        if key == "today":
            start = today
            end = today
            bucket = "hour"
            keys = [f"{h:02d}" for h in range(24)]
            labels = [f"{h:02d}:00" for h in range(24)]
        elif key == "yesterday":
            start = today - timedelta(days=1)
            end = start
            bucket = "hour"
            keys = [f"{h:02d}" for h in range(24)]
            labels = [f"{h:02d}:00" for h in range(24)]
        elif key == "week":
            start = today - timedelta(days=6)
            end = today
            bucket = "day"
            keys = [(start + timedelta(days=i)).isoformat() for i in range(7)]
            labels = [(start + timedelta(days=i)).strftime("%d %b") for i in range(7)]
        elif key == "6month":
            end_month = month_start(now_dt)
            start_month = add_months(end_month, -5)
            month_list = [add_months(start_month, i) for i in range(6)]
            start = start_month.date()
            end = (add_months(end_month, 1) - timedelta(days=1)).date()
            bucket = "month"
            keys = [f"{m.year:04d}-{m.month:02d}" for m in month_list]
            labels = [m.strftime("%b") for m in month_list]
        else:
            end_month = month_start(now_dt)
            start_month = add_months(end_month, -11)
            month_list = [add_months(start_month, i) for i in range(12)]
            start = start_month.date()
            end = (add_months(end_month, 1) - timedelta(days=1)).date()
            bucket = "month"
            keys = [f"{m.year:04d}-{m.month:02d}" for m in month_list]
            labels = [m.strftime("%b") for m in month_list]
        return key, start, end, bucket, keys, labels

    def bucket_format(bucket: str) -> str:
        if bucket == "hour":
            return "%H"
        if bucket == "month":
            return "%Y-%m"
        return "%Y-%m-%d"

    def sum_map(
        table: str,
        date_col: str,
        amount_col: str,
        start_date: str,
        end_date: str,
        fmt: str,
        workspace: str | None = None,
    ):
        workspace_filter = ""
        if workspace == "showroom" and table == "expenses":
            workspace_filter = " AND workspace = 'showroom'"
        elif workspace == "showroom" and table == "salaries":
            workspace_filter = (
                " AND expense_id IN "
                "(SELECT id FROM expenses WHERE workspace = 'showroom')"
            )
        rows = conn.execute(
            f"""
            SELECT strftime('{fmt}', {date_col}) AS bucket, COALESCE(SUM({amount_col}), 0) AS total
            FROM {table}
            WHERE date({date_col}) BETWEEN ? AND ?
            {workspace_filter}
            GROUP BY strftime('{fmt}', {date_col})
            """,
            (start_date, end_date),
        ).fetchall()
        return {row["bucket"]: float(row["total"] or 0) for row in rows}

    def orders_profit_map(start_date: str, end_date: str, fmt: str):
        rows = conn.execute(
            f"""
            SELECT strftime('{fmt}', created_at) AS bucket, COALESCE(SUM(total_amount), 0) AS total
            FROM orders
            WHERE status != 'Cancelled'
              AND order_type IN ('Material', 'Tailoring', 'Alteration')
              AND date(created_at) BETWEEN ? AND ?
            GROUP BY strftime('{fmt}', created_at)
            """,
            (start_date, end_date),
        ).fetchall()
        return {row["bucket"]: float(row["total"] or 0) for row in rows}

    profit_key, profit_start, profit_end, profit_bucket, profit_keys, profit_labels = build_range_config(profit_range)
    profit_fmt = bucket_format(profit_bucket)
    profit_orders_map = orders_profit_map(profit_start.isoformat(), profit_end.isoformat(), profit_fmt)
    expense_map = sum_map(
        "expenses", "created_at", "amount", profit_start.isoformat(), profit_end.isoformat(), profit_fmt, "showroom"
    )
    salary_map = sum_map(
        "salaries", "created_at", "salary_amount", profit_start.isoformat(), profit_end.isoformat(), profit_fmt, "showroom"
    )
    purchase_map = sum_map(
        "vendor_purchase_orders",
        "purchased_at",
        "total_amount",
        profit_start.isoformat(),
        profit_end.isoformat(),
        profit_fmt,
    )

    profit_values = [profit_orders_map.get(key, 0) for key in profit_keys]
    loss_values = [
        expense_map.get(key, 0) + salary_map.get(key, 0) + purchase_map.get(key, 0)
        for key in profit_keys
    ]

    orders_key, orders_start, orders_end, orders_bucket, orders_keys, orders_timeline_labels = build_range_config(orders_range)
    status_rows = conn.execute(
        """
        SELECT orders.status, COUNT(*) AS total
        FROM orders
        WHERE date(created_at) BETWEEN ? AND ?
        GROUP BY orders.status
        """,
        (orders_start.isoformat(), orders_end.isoformat()),
    ).fetchall()
    status_map = {row["status"]: int(row["total"] or 0) for row in status_rows}

    urgent_count_range = conn.execute(
        """
        SELECT COUNT(*) AS total
        FROM orders
        WHERE status != 'Cancelled'
          AND date(created_at) BETWEEN ? AND ?
          AND due_date IS NOT NULL
          AND DATEDIFF(day, CAST(created_at AS DATE), CAST(due_date AS DATE)) IN (0, 1)
        """,
        (orders_start.isoformat(), orders_end.isoformat()),
    ).fetchone()
    left2_count_range = conn.execute(
        """
        SELECT COUNT(*) AS total
        FROM orders
        WHERE status != 'Cancelled'
          AND date(due_date) BETWEEN ? AND ?
        """,
        (orders_start.isoformat(), orders_end.isoformat()),
    ).fetchone()

    orders_labels = ["Urgent", "In-Progress", "Completed", "Ready for Delivery", "Delivered", "Cancelled"]
    orders_values = [
        int(urgent_count_range["total"] or 0),
        status_map.get("In-Progress", 0),
        status_map.get("Completed", 0),
        int(left2_count_range["total"] or 0),
        status_map.get("Delivered", 0),
        status_map.get("Cancelled", 0),
    ]

    orders_fmt = bucket_format(orders_bucket)
    stitch_rows = conn.execute(
        f"""
        SELECT strftime('{orders_fmt}', orders.created_at) AS bucket,
               order_items.item_type AS item_type,
               COALESCE(SUM(order_items.qty), 0) AS total_qty
        FROM orders
        JOIN order_items ON order_items.order_id = orders.id
        WHERE LOWER(ISNULL(orders.order_type, '')) = 'tailoring'
          AND LOWER(ISNULL(orders.status, '')) != 'cancelled'
          AND date(orders.created_at) BETWEEN ? AND ?
        GROUP BY strftime('{orders_fmt}', orders.created_at), order_items.item_type
        """,
        (orders_start.isoformat(), orders_end.isoformat()),
    ).fetchall()

    category_rows = conn.execute(
        "SELECT name FROM categories ORDER BY name ASC"
    ).fetchall()
    category_names = [str(row["name"] or "").strip() for row in category_rows if str(row["name"] or "").strip()]
    stitched_by_type: dict[str, dict[str, float]] = {
        name: {} for name in category_names
    }

    def normalize_item_base(raw: str | None) -> str:
        text = str(raw or "").strip().lower()
        if not text:
            return ""
        if "-" in text:
            return text.split("-", 1)[0].strip()
        return text

    category_lookup = {name.lower(): name for name in category_names}
    for row in stitch_rows:
        item_type = str(row["item_type"] or "").strip()
        bucket = str(row["bucket"] or "")
        qty = float(row["total_qty"] or 0)
        base = normalize_item_base(item_type)
        key = category_lookup.get(base)
        if not key:
            for cat_name, label in category_lookup.items():
                if cat_name and cat_name in item_type.lower():
                    key = label
                    break
        if not key:
            continue
        stitched_by_type[key][bucket] = stitched_by_type[key].get(bucket, 0.0) + qty

    orders_stitching_series = [
        {
            "label": label,
            "data": [float(stitched_by_type[label].get(bucket, 0)) for bucket in orders_keys],
        }
        for label in stitched_by_type.keys()
    ]

    inventory_categories = conn.execute(
        "SELECT id, name FROM categories ORDER BY sort_order, name ASC"
    ).fetchall()
    valid_inventory_category_ids = {
        str(row["id"]) for row in inventory_categories if row["id"] is not None
    }
    if inventory_category not in valid_inventory_category_ids:
        inventory_category = ""

    inventory_all_rows = conn.execute(
        """
        SELECT inventory.name,
               inventory.category_id,
               COALESCE(SUM(inventory.qty), 0) AS qty
        FROM inventory
        GROUP BY inventory.name, inventory.category_id
        ORDER BY inventory.name
        """
    ).fetchall()
    inventory_by_category: dict[str, list[dict[str, object]]] = {"": []}
    for row in inventory_all_rows:
        row_payload = {
            "name": row["name"],
            "qty": float(row["qty"] or 0),
        }
        inventory_by_category[""].append(row_payload)
        category_key = str(row["category_id"] or "")
        inventory_by_category.setdefault(category_key, []).append(row_payload)

    inventory_rows = inventory_by_category.get(inventory_category, inventory_by_category[""])
    inventory_labels = [row["name"] for row in inventory_rows]
    inventory_values = [float(row["qty"] or 0) for row in inventory_rows]
    report_count = 0
    try:
        report_count = len(
            [
                name
                for name in os.listdir(REPORT_DIR)
                if name.lower().endswith(".pdf")
            ]
        )
    except OSError:
        report_count = 0

    if date_filter_active:
        advance_collection = conn.execute(
            """
            SELECT COALESCE(SUM(advance_amount), 0) AS total
            FROM orders
            WHERE date(created_at) BETWEEN ? AND ?
            """,
            (from_date, to_date),
        ).fetchone()["total"]
        delivery_collection = conn.execute(
            """
            SELECT COALESCE(SUM(paid_amount), 0) AS total
            FROM orders
            WHERE status = 'Delivered'
              AND date(created_at) BETWEEN ? AND ?
            """,
            (from_date, to_date),
        ).fetchone()["total"]
    else:
        advance_collection = conn.execute(
            "SELECT COALESCE(SUM(advance_amount), 0) AS total FROM orders"
        ).fetchone()["total"]
        delivery_collection = conn.execute(
            """
            SELECT COALESCE(SUM(paid_amount), 0) AS total
            FROM orders
            WHERE status = 'Delivered'
            """
        ).fetchone()["total"]
    cash_in_drawer = float(advance_collection or 0) + float(delivery_collection or 0)

    if date_filter_active:
        advance_orders = conn.execute(
            """
            SELECT
              orders.id AS order_id,
              customers.name AS customer_name,
              orders.due_date AS delivery_date,
              orders.status AS status,
              COALESCE(orders.total_amount, 0) AS total_amount,
              COALESCE(orders.advance_amount, 0) AS paid_amount,
              COALESCE(orders.total_amount, 0) - COALESCE(orders.advance_amount, 0) AS unpaid_amount
            FROM orders
            JOIN customers ON customers.id = orders.customer_id
            WHERE COALESCE(orders.advance_amount, 0) > 0
              AND date(orders.created_at) BETWEEN ? AND ?
            ORDER BY orders.created_at DESC
            LIMIT 25
            """,
            (from_date, to_date),
        ).fetchall()
    else:
        advance_orders = conn.execute(
            """
            SELECT
              orders.id AS order_id,
              customers.name AS customer_name,
              orders.due_date AS delivery_date,
              orders.status AS status,
              COALESCE(orders.total_amount, 0) AS total_amount,
              COALESCE(orders.advance_amount, 0) AS paid_amount,
              COALESCE(orders.total_amount, 0) - COALESCE(orders.advance_amount, 0) AS unpaid_amount
            FROM orders
            JOIN customers ON customers.id = orders.customer_id
            WHERE COALESCE(orders.advance_amount, 0) > 0
            ORDER BY orders.created_at DESC
            LIMIT 25
            """
        ).fetchall()

    if date_filter_active:
        delivery_orders = conn.execute(
            """
            SELECT
              orders.id AS order_id,
              customers.name AS customer_name,
              orders.due_date AS delivery_date,
              orders.status AS status,
              COALESCE(orders.total_amount, 0) AS total_amount,
              COALESCE(orders.paid_amount, 0) AS paid_amount,
              COALESCE(orders.total_amount, 0) - COALESCE(orders.paid_amount, 0) AS unpaid_amount
            FROM orders
            JOIN customers ON customers.id = orders.customer_id
            WHERE orders.status = 'Delivered'
              AND date(orders.created_at) BETWEEN ? AND ?
            ORDER BY orders.created_at DESC
            LIMIT 25
            """,
            (from_date, to_date),
        ).fetchall()
    else:
        delivery_orders = conn.execute(
            """
            SELECT
              orders.id AS order_id,
              customers.name AS customer_name,
              orders.due_date AS delivery_date,
              orders.status AS status,
              COALESCE(orders.total_amount, 0) AS total_amount,
              COALESCE(orders.paid_amount, 0) AS paid_amount,
              COALESCE(orders.total_amount, 0) - COALESCE(orders.paid_amount, 0) AS unpaid_amount
            FROM orders
            JOIN customers ON customers.id = orders.customer_id
            WHERE orders.status = 'Delivered'
            ORDER BY orders.created_at DESC
            LIMIT 25
            """
        ).fetchall()

    if date_filter_active:
        misc_expenses = conn.execute(
            """
            SELECT COALESCE(SUM(amount), 0) AS total
            FROM expenses
            WHERE workspace = 'showroom'
              AND date(created_at) BETWEEN ? AND ?
            """,
            (from_date, to_date),
        ).fetchone()["total"]
        salary_expenses = conn.execute(
            """
            SELECT COALESCE(SUM(salary_amount), 0) AS total
            FROM salaries s
            JOIN expenses e ON e.id = s.expense_id
            WHERE e.workspace = 'showroom'
              AND date(s.created_at) BETWEEN ? AND ?
            """,
            (from_date, to_date),
        ).fetchone()["total"]
    else:
        misc_expenses = conn.execute(
            "SELECT COALESCE(SUM(amount), 0) AS total FROM expenses "
            "WHERE workspace = 'showroom'"
        ).fetchone()["total"]
        salary_expenses = conn.execute(
            """
            SELECT COALESCE(SUM(s.salary_amount), 0) AS total
            FROM salaries s
            JOIN expenses e ON e.id = s.expense_id
            WHERE e.workspace = 'showroom'
            """
        ).fetchone()["total"]
    total_expenses = float(misc_expenses or 0) + float(salary_expenses or 0)

    tailoring_sales = tailoring_sales_value

    conn.close()
    return render_template(
        "dashboard.html",
        counts=counts,
        total_order_chip=total_order_chip,
        total_orders_today=int(total_orders_today["total"] or 0),
        total_items=int(total_items["total_items"]),
        urgent_count=int(urgent_count["total"] or 0),
        left2_count=int(left2_count["total"] or 0),
        stock_units=float(stock_units["stock_units"] or 0),
        low_stock_count=int(low_stock_count["low_stock"]),
        recent_orders=recent_orders,
        low_stock=low_stock,
        shirt_queue=shirt_queue,
        pant_queue=pant_queue,
        tailors=tailors,
        active_orders=active_orders,
        completed_notifications=completed_notifications,
        search_orders=search_orders,
        q=q,
        from_date=from_date,
        to_date=to_date,
        date_filter_active=date_filter_active,
        revenue=revenue_value,
        spent=float(spent["spent"]),
        material_sales=material_sales_value,
        total_profit=total_profit,
        total_loss=total_loss,
        profit_labels=profit_labels,
        profit_values=profit_values,
        loss_values=loss_values,
        profit_range=profit_key,
        orders_labels=orders_labels,
        orders_values=orders_values,
        orders_range=orders_key,
        orders_timeline_labels=orders_timeline_labels,
        orders_stitching_series=orders_stitching_series,
        inventory_labels=inventory_labels,
        inventory_values=inventory_values,
        inventory_categories=inventory_categories,
        inventory_category=inventory_category,
        inventory_by_category=inventory_by_category,
        material_purchase_summary=material_purchase_summary,
        inventory_rows=inventory_rows,
        report_count=int(report_count),
        advance_collection=float(advance_collection or 0),
        delivery_collection=float(delivery_collection or 0),
        cash_in_drawer=float(cash_in_drawer or 0),
        advance_orders=advance_orders,
        delivery_orders=delivery_orders,
        misc_expenses=float(misc_expenses or 0),
        salary_expenses=float(salary_expenses or 0),
        total_expenses=float(total_expenses or 0),
        tailoring_sales=tailoring_sales,
    )

@app.route("/dashboard/charts")
def dashboard_chart_data():
    profit_range = request.args.get("profit_range", "today").strip().lower()
    orders_range = request.args.get("orders_range", "today").strip().lower()
    conn = get_db()
    now_dt = datetime.now()
    today = now_dt.date()

    def month_start(d: datetime) -> datetime:
        return datetime(d.year, d.month, 1)

    def add_months(d: datetime, months: int) -> datetime:
        year = d.year + (d.month - 1 + months) // 12
        month = (d.month - 1 + months) % 12 + 1
        return datetime(year, month, 1)

    def normalize_range(key: str) -> str:
        if key in {"today", "yesterday", "week", "6month", "1year"}:
            return key
        return "today"

    def build_range_config(range_key: str):
        key = normalize_range(range_key)
        if key == "today":
            start = today
            end = today
            bucket = "hour"
            keys = [f"{h:02d}" for h in range(24)]
            labels = [f"{h:02d}:00" for h in range(24)]
        elif key == "yesterday":
            start = today - timedelta(days=1)
            end = start
            bucket = "hour"
            keys = [f"{h:02d}" for h in range(24)]
            labels = [f"{h:02d}:00" for h in range(24)]
        elif key == "week":
            start = today - timedelta(days=6)
            end = today
            bucket = "day"
            keys = [(start + timedelta(days=i)).isoformat() for i in range(7)]
            labels = [(start + timedelta(days=i)).strftime("%d %b") for i in range(7)]
        elif key == "6month":
            end_month = month_start(now_dt)
            start_month = add_months(end_month, -5)
            month_list = [add_months(start_month, i) for i in range(6)]
            start = start_month.date()
            end = (add_months(end_month, 1) - timedelta(days=1)).date()
            bucket = "month"
            keys = [f"{m.year:04d}-{m.month:02d}" for m in month_list]
            labels = [m.strftime("%b") for m in month_list]
        else:
            end_month = month_start(now_dt)
            start_month = add_months(end_month, -11)
            month_list = [add_months(start_month, i) for i in range(12)]
            start = start_month.date()
            end = (add_months(end_month, 1) - timedelta(days=1)).date()
            bucket = "month"
            keys = [f"{m.year:04d}-{m.month:02d}" for m in month_list]
            labels = [m.strftime("%b") for m in month_list]
        return key, start, end, bucket, keys, labels

    def bucket_format(bucket: str) -> str:
        if bucket == "hour":
            return "%H"
        if bucket == "month":
            return "%Y-%m"
        return "%Y-%m-%d"

    def sum_map(
        table: str,
        date_col: str,
        amount_col: str,
        start_date: str,
        end_date: str,
        fmt: str,
        workspace: str | None = None,
    ):
        workspace_filter = ""
        if workspace == "showroom" and table == "expenses":
            workspace_filter = " AND workspace = 'showroom'"
        elif workspace == "showroom" and table == "salaries":
            workspace_filter = (
                " AND expense_id IN "
                "(SELECT id FROM expenses WHERE workspace = 'showroom')"
            )
        rows = conn.execute(
            f"""
            SELECT strftime('{fmt}', {date_col}) AS bucket, COALESCE(SUM({amount_col}), 0) AS total
            FROM {table}
            WHERE date({date_col}) BETWEEN ? AND ?
            {workspace_filter}
            GROUP BY strftime('{fmt}', {date_col})
            """,
            (start_date, end_date),
        ).fetchall()
        return {row["bucket"]: float(row["total"] or 0) for row in rows}

    def orders_profit_map(start_date: str, end_date: str, fmt: str):
        rows = conn.execute(
            f"""
            SELECT strftime('{fmt}', created_at) AS bucket, COALESCE(SUM(total_amount), 0) AS total
            FROM orders
            WHERE status != 'Cancelled'
              AND order_type IN ('Material', 'Tailoring', 'Alteration')
              AND date(created_at) BETWEEN ? AND ?
            GROUP BY strftime('{fmt}', created_at)
            """,
            (start_date, end_date),
        ).fetchall()
        return {row["bucket"]: float(row["total"] or 0) for row in rows}

    profit_key, profit_start, profit_end, profit_bucket, profit_keys, profit_labels = build_range_config(profit_range)
    profit_fmt = bucket_format(profit_bucket)
    profit_orders_map = orders_profit_map(profit_start.isoformat(), profit_end.isoformat(), profit_fmt)
    expense_map = sum_map(
        "expenses", "created_at", "amount", profit_start.isoformat(), profit_end.isoformat(), profit_fmt, "showroom"
    )
    salary_map = sum_map(
        "salaries", "created_at", "salary_amount", profit_start.isoformat(), profit_end.isoformat(), profit_fmt, "showroom"
    )
    purchase_map = sum_map(
        "vendor_purchase_orders",
        "purchased_at",
        "total_amount",
        profit_start.isoformat(),
        profit_end.isoformat(),
        profit_fmt,
    )
    profit_values = [profit_orders_map.get(key, 0) for key in profit_keys]
    loss_values = [
        expense_map.get(key, 0) + salary_map.get(key, 0) + purchase_map.get(key, 0)
        for key in profit_keys
    ]

    orders_key, orders_start, orders_end, orders_bucket, orders_keys, orders_timeline_labels = build_range_config(orders_range)
    orders_fmt = bucket_format(orders_bucket)
    stitch_rows = conn.execute(
        f"""
        SELECT strftime('{orders_fmt}', orders.created_at) AS bucket,
               order_items.item_type AS item_type,
               COALESCE(SUM(order_items.qty), 0) AS total_qty
        FROM orders
        JOIN order_items ON order_items.order_id = orders.id
        WHERE LOWER(ISNULL(orders.order_type, '')) = 'tailoring'
          AND LOWER(ISNULL(orders.status, '')) != 'cancelled'
          AND date(orders.created_at) BETWEEN ? AND ?
        GROUP BY strftime('{orders_fmt}', orders.created_at), order_items.item_type
        """,
        (orders_start.isoformat(), orders_end.isoformat()),
    ).fetchall()
    category_rows = conn.execute(
        "SELECT name FROM categories ORDER BY name ASC"
    ).fetchall()
    category_names = [str(row["name"] or "").strip() for row in category_rows if str(row["name"] or "").strip()]
    stitched_by_type: dict[str, dict[str, float]] = {
        name: {} for name in category_names
    }

    def normalize_item_base(raw: str | None) -> str:
        text = str(raw or "").strip().lower()
        if not text:
            return ""
        if "-" in text:
            return text.split("-", 1)[0].strip()
        return text

    category_lookup = {name.lower(): name for name in category_names}
    for row in stitch_rows:
        item_type = str(row["item_type"] or "").strip()
        bucket = str(row["bucket"] or "")
        qty = float(row["total_qty"] or 0)
        base = normalize_item_base(item_type)
        key = category_lookup.get(base)
        if not key:
            for cat_name, label in category_lookup.items():
                if cat_name and cat_name in item_type.lower():
                    key = label
                    break
        if not key:
            continue
        stitched_by_type[key][bucket] = stitched_by_type[key].get(bucket, 0.0) + qty

    orders_stitching_series = [
        {
            "label": label,
            "data": [float(stitched_by_type[label].get(bucket, 0)) for bucket in orders_keys],
        }
        for label in stitched_by_type.keys()
    ]
    conn.close()
    return jsonify(
        {
            "profit": {
                "range": profit_key,
                "labels": profit_labels,
                "values": profit_values,
                "loss": loss_values,
            },
            "orders": {
                "range": orders_key,
                "labels": orders_timeline_labels,
                "series": orders_stitching_series,
            },
        }
    )

#gallery
@app.route("/gallery")
def gallery():
    conn = get_db()
    default_gallery_tabs = ["Coat", "Safari", "Shirt", "Pant", "Jeans", "Kurta"]
    existing_names = {
        str(row["name"]).strip().lower()
        for row in conn.execute("SELECT name FROM gallery_categories").fetchall()
    }
    for tab_name in default_gallery_tabs:
        if tab_name.strip().lower() in existing_names:
            continue
        conn.execute("INSERT INTO gallery_categories (name) VALUES (?)", (tab_name,))
    conn.commit()
    categories = conn.execute(
        "SELECT * FROM gallery_categories ORDER BY name"
    ).fetchall()
    preferred_tabs = ["coat", "safari", "shirt", "pant", "jeans", "kurta"]
    categories = sorted(
        categories,
        key=lambda c: (
            preferred_tabs.index(str(c["name"]).strip().lower())
            if str(c["name"]).strip().lower() in preferred_tabs
            else len(preferred_tabs) + 1,
            str(c["name"]).strip().lower(),
        ),
    )
    cover_rows = conn.execute(
        """
        SELECT gi.*
        FROM gallery_items gi
        JOIN (
            SELECT category_id, MAX(id) AS max_id
            FROM gallery_items
            GROUP BY category_id
        ) latest ON latest.category_id = gi.category_id AND latest.max_id = gi.id
        """
    ).fetchall()
    cover_map = {row["category_id"]: row for row in cover_rows}
    item_rows = conn.execute(
        """
        SELECT id, category_id, image_filename, item_name
        FROM gallery_items
        ORDER BY id DESC
        """
    ).fetchall()
    items_by_category: dict[int, list] = {}
    for row in item_rows:
        key = int(row["category_id"])
        items_by_category.setdefault(key, []).append(row)
    active_category_id = request.args.get("category_id", "").strip()
    if active_category_id.isdigit():
        active_category = int(active_category_id)
    else:
        active_category = int(categories[0]["id"]) if categories else None
    conn.close()
    return render_template(
        "gallery.html",
        categories=categories,
        cover_map=cover_map,
        items_by_category=items_by_category,
        active_category=active_category,
    )

@app.route("/gallery/<int:category_id>")
def gallery_view(category_id: int):
    conn = get_db()
    category = conn.execute(
        "SELECT * FROM gallery_categories WHERE id = ?",
        (category_id,),
    ).fetchone()
    if not category:
        conn.close()
        return redirect(url_for("gallery"))
    items = conn.execute(
        """
        SELECT * FROM gallery_items
        WHERE category_id = ?
        ORDER BY id DESC
        """,
        (category_id,),
    ).fetchall()
    conn.close()
    return render_template(
        "gallery_view.html",
        category=category,
        items=items,
    )

@app.route("/gallery/add", methods=["GET", "POST"])
def gallery_add():
    conn = get_db()
    categories = conn.execute(
        "SELECT * FROM gallery_categories ORDER BY name"
    ).fetchall()
    if request.method == "POST":
        category_id = request.form.get("category_id", "").strip()
        category_name = request.form.get("category_name", "").strip()
        base_name = request.form.get("item_name", "").strip()
        images = request.files.getlist("images")
        valid_images = [img for img in images if img and img.filename]
        if not (category_id or category_name) or not valid_images:
            conn.close()
            return render_template(
                "gallery_add.html",
                categories=categories,
                error="Category and at least one image are required.",
            )
        cat_row = None
        if category_id:
            cat_row = conn.execute(
                "SELECT id, name FROM gallery_categories WHERE id = ?",
                (int(category_id),),
            ).fetchone()
        if not cat_row and category_name:
            existing = conn.execute(
                "SELECT id, name FROM gallery_categories WHERE lower(name) = ?",
                (category_name.lower(),),
            ).fetchone()
            if existing:
                cat_row = existing
            else:
                cur = conn.cursor()
                cur.execute(
                    "INSERT INTO gallery_categories (name) VALUES (?)",
                    (category_name,),
                )
                cat_row = {"id": cur.lastrowid, "name": category_name}
        if not cat_row:
            conn.close()
            return render_template(
                "gallery_add.html",
                categories=categories,
                error="Selected category does not exist.",
            )
        for idx, image in enumerate(valid_images, start=1):
            filename = f"{uuid.uuid4().hex}_{secure_filename(image.filename)}"
            filepath = os.path.join(app.config["GALLERY_FOLDER"], filename)
            image.save(filepath)
            if base_name:
                item_name = f"{base_name} {idx}" if len(valid_images) > 1 else base_name
            else:
                original = os.path.splitext(secure_filename(image.filename))[0]
                item_name = original or cat_row["name"]
            conn.execute(
                """
                INSERT INTO gallery_items (category_id, item_name, image_filename, created_at)
                VALUES (?, ?, ?, ?)
                """,
                (int(cat_row["id"]), item_name, filename, now_str()),
            )
        conn.commit()
        conn.close()
        return redirect(url_for("gallery"))
    conn.close()
    return render_template(
        "gallery_add.html",
        categories=categories,
    )

def _gallery_items_by_ids(conn: sqlite3.Connection, ids: list[int]) -> list[sqlite3.Row]:
    if not ids:
        return []
    placeholders = ",".join("?" for _ in ids)
    query = f"SELECT id, image_filename, category_id FROM gallery_items WHERE id IN ({placeholders})"
    return conn.execute(query, ids).fetchall()

@app.route("/gallery/delete", methods=["POST"])
def gallery_delete():
    raw_ids = request.form.getlist("image_ids")
    category_id = request.form.get("category_id")
    ids = [int(x) for x in raw_ids if str(x).isdigit()]
    if not ids:
        if category_id and category_id.isdigit():
            return redirect(url_for("gallery", category_id=int(category_id)))
        return redirect(url_for("gallery"))
    conn = get_db()
    rows = _gallery_items_by_ids(conn, ids)
    for row in rows:
        filename = row["image_filename"]
        filepath = os.path.join(app.config["GALLERY_FOLDER"], filename)
        if os.path.exists(filepath):
            try:
                os.remove(filepath)
            except OSError:
                pass
    placeholders = ",".join("?" for _ in ids)
    conn.execute(f"DELETE FROM gallery_items WHERE id IN ({placeholders})", ids)
    conn.commit()
    conn.close()
    if category_id and category_id.isdigit():
        return redirect(url_for("gallery", category_id=int(category_id)))
    return redirect(url_for("gallery"))

@app.route("/gallery/download", methods=["POST"])
def gallery_download():
    raw_ids = request.form.getlist("image_ids")
    ids = [int(x) for x in raw_ids if str(x).isdigit()]
    if not ids:
        category_id = request.form.get("category_id")
        if category_id and category_id.isdigit():
            return redirect(url_for("gallery", category_id=int(category_id)))
        return redirect(url_for("gallery"))
    conn = get_db()
    rows = _gallery_items_by_ids(conn, ids)
    conn.close()
    memory_file = io.BytesIO()
    with zipfile.ZipFile(memory_file, "w", zipfile.ZIP_DEFLATED) as zipf:
        for row in rows:
            filename = row["image_filename"]
            filepath = os.path.join(app.config["GALLERY_FOLDER"], filename)
            if os.path.exists(filepath):
                zipf.write(filepath, arcname=filename)
    memory_file.seek(0)
    return send_file(
        memory_file,
        as_attachment=True,
        download_name="gallery_images.zip",
        mimetype="application/zip",
    )

# def generate_orders_report_80mm(from_date, to_date):
#     conn = get_db()
#     rows = conn.execute(
#         """
#         SELECT o.id, c.name, c.phone, o.total_amount, o.advance_amount, o.created_at
#         FROM orders o
#         JOIN customers c ON c.id = o.customer_id
#         WHERE date(o.created_at) BETWEEN ? AND ?
#         ORDER BY o.created_at
#         """,
#         (from_date, to_date),
#     ).fetchall()
#     conn.close()

#     # file_path = "static/reports/orders_report.pdf"
#     ts = datetime.now().strftime("%Y%m%d_%H%M%S")
#     # file_path = f"static/reports/orders_report_{ts}.pdf"
#     file_path = os.path.join(REPORT_DIR, f"orders_report_{ts}.pdf")
#     os.makedirs(os.path.dirname(file_path), exist_ok=True)

#     doc = SimpleDocTemplate(
#         file_path,
#         pagesize=(THERMAL_WIDTH, 500 * mm),
#         leftMargin=2,
#         rightMargin=2,
#         topMargin=3,
#         bottomMargin=3
#     )

#     styles = getSampleStyleSheet()
#     receipt_style = ParagraphStyle(
#         name="Receipt",
#         fontName="Courier",
#         fontSize=8,
#         leading=10
#     )

#     elements = []

#     elements.append(Preformatted("ORDERS REPORT", receipt_style))
#     elements.append(Preformatted(f"From {from_date} To {to_date}", receipt_style))
#     elements.append(Preformatted("_" * 42, receipt_style))
#     elements.append(Preformatted(
#         "ID  Name               Total   Adv    Date\n" +
#         "_" * 42,
#         receipt_style
#     ))

#     for r in rows:
#         line = (
#             str(r["id"]).ljust(3) + " "
#             + r["name"][:18].ljust(18) + " "
#             + f'{r["total_amount"]:.2f}'.rjust(6) + " "
#             + f'{r["advance_amount"]:.2f}'.rjust(6) + " "
#             + r["created_at"][:10]
#         )
#         elements.append(Preformatted(line, receipt_style))

#     elements.append(Preformatted("_" * 42, receipt_style))
#     doc.build(elements)
#     # return redirect("/" + file_path)
#     return redirect(url_for("static", filename=f"reports/orders_report_{ts}.pdf"))

def format_report_date(value):
    """Return YYYY-MM-DD for date-like values, or a safe string fallback."""
    if value is None:
        return ""
    if hasattr(value, "strftime"):
        try:
            return value.strftime("%Y-%m-%d")
        except Exception:
            pass
    return str(value)[:10]


def build_report_page_header():
    company_name = get_setting("company_name", "Premier Tailors").strip() or "Premier Tailors"
    company_address_lines = get_company_address_lines()
    company_phone = get_setting("company_phone", "").strip()
    print_logo_path = get_setting("print_logo_path", "").strip() or "Premier-Logo.png"
    logo_abs_path = branding_file_path(print_logo_path, "Premier-Logo.png")
    regular_font, bold_font = get_reportlab_tamil_fonts()

    def _draw(canvas_obj, doc_obj):
        canvas_obj.saveState()
        page_w, page_h = doc_obj.pagesize
        header_margin = 5
        header_padding = 5

        # Left: logo
        if os.path.exists(logo_abs_path):
            logo_w = 60
            logo_h = 60
            logo_x = doc_obj.leftMargin + header_margin
            logo_y = page_h - logo_h - header_margin
            try:
                canvas_obj.drawImage(
                    logo_abs_path,
                    logo_x,
                    logo_y,
                    width=logo_w,
                    height=logo_h,
                    preserveAspectRatio=True,
                    mask="auto",
                )
            except Exception:
                pass

        # Right: company name + address + phone
        text_right_x = page_w - doc_obj.rightMargin - header_margin
        name_font_size = 18
        detail_font_size = 10
        top_y = page_h - header_margin - name_font_size
        canvas_obj.setFillColor(colors.HexColor("#111111"))
        canvas_obj.setFont(bold_font if has_tamil_chars(company_name) else "Helvetica-Bold", name_font_size)
        canvas_obj.drawRightString(text_right_x, top_y, company_name)

        details = []
        details.extend(company_address_lines)
        if company_phone:
            details.append(f"Phone: {company_phone}")
        if details:
            detail_y = top_y - detail_font_size - header_padding
            for idx, line in enumerate(details):
                detail_font_name = regular_font if has_tamil_chars(line) else "Helvetica"
                canvas_obj.setFont(detail_font_name, detail_font_size)
                canvas_obj.drawRightString(text_right_x, detail_y, line)
                detail_y -= (detail_font_size + header_padding)
        canvas_obj.restoreState()

    return _draw


REPORT_TOP_MARGIN = 96


def generate_orders_report_80mm(from_date, to_date, payment_mode: str = ""):
    from_dt = from_date + " 00:00:00"
    to_dt = to_date + " 23:59:59"

    print("[ORDERS] From:", from_dt, "To:", to_dt)

    conn = get_db()
    params: list[str] = [from_dt, to_dt]
    payment_filter = ""
    if payment_mode:
        payment_filter = "AND LOWER(ISNULL(o.notes, '')) LIKE ?"
        params.append(f"%payment method: {payment_mode.lower()}%")
    rows = conn.execute(
        f"""
        SELECT
            o.id,
            o.order_type,
            c.name,
            c.phone,
            o.total_amount,
            o.advance_amount,
            o.paid_amount,
            o.created_at
        FROM orders o
        JOIN customers c ON c.id = o.customer_id
        WHERE o.created_at BETWEEN ? AND ?
        {payment_filter}
        ORDER BY o.created_at
        """,
        tuple(params),
    ).fetchall()
    conn.close()

    print("[ORDERS] Rows fetched:", len(rows))

    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    file_path = os.path.join(REPORT_DIR, f"orders_report_{ts}.pdf")
    os.makedirs(os.path.dirname(file_path), exist_ok=True)

    doc = SimpleDocTemplate(
        file_path,
        pagesize=A4,
        leftMargin=24,
        rightMargin=24,
        topMargin=REPORT_TOP_MARGIN,
        bottomMargin=24
    )

    regular_report_font, bold_report_font = get_reportlab_tamil_fonts()
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        name="ReportTitle",
        parent=styles["Heading2"],
        fontName=bold_report_font,
        fontSize=15,
        leading=18,
        spaceAfter=6,
    )
    subtitle_style = ParagraphStyle(
        name="ReportSubtitle",
        parent=styles["Normal"],
        fontName=regular_report_font,
        fontSize=10,
        textColor=colors.HexColor("#333333"),
        spaceAfter=12,
    )
    normal_style = ParagraphStyle(
        name="ReportNormalTamil",
        parent=styles["Normal"],
        fontName=regular_report_font,
    )

    elements = []
    elements.append(Paragraph("Orders Report", title_style))
    elements.append(Paragraph(f"From {from_date} To {to_date}", subtitle_style))

    table_data = [["ID", "Customer", "Total", "Paid", "Pay Status", "Date"]]
    for r in rows:
        total_amount = float(r["total_amount"] or 0)
        advance_amount = float(r["advance_amount"] or 0)
        paid_amount = float(r["paid_amount"] or 0)
        paid_total = advance_amount + paid_amount
        due_amount = max(total_amount - paid_total, 0)
        if due_amount <= 0:
            payment_status = "Paid"
        elif paid_total > 0:
            payment_status = "Partial"
        else:
            payment_status = "Unpaid"
        table_data.append(
            [
                fmt_order_id(r["id"], r["order_type"]),
                str(r["name"] or ""),
                f"{total_amount:.2f}",
                f"{paid_total:.2f}",
                payment_status,
                format_report_date(r["created_at"]),
            ]
        )

    if len(table_data) == 1:
        elements.append(Paragraph("No orders found for selected date range.", normal_style))
    else:
        col_widths = [45, 170, 70, 70, 80, 90]
        table = Table(table_data, colWidths=col_widths, repeatRows=1)
        table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#efefef")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.black),
                    ("FONTNAME", (0, 0), (-1, 0), bold_report_font),
                    ("FONTNAME", (0, 1), (-1, -1), regular_report_font),
                    ("FONTSIZE", (0, 0), (-1, -1), 10),
                    ("ALIGN", (2, 1), (3, -1), "RIGHT"),
                    ("ALIGN", (0, 0), (-1, 0), "CENTER"),
                    ("ALIGN", (0, 1), (0, -1), "CENTER"),
                    ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#b5b5b5")),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#fafafa")]),
                    ("LEFTPADDING", (0, 0), (-1, -1), 6),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                    ("TOPPADDING", (0, 0), (-1, -1), 6),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
                ]
            )
        )
        elements.append(table)
        elements.append(Spacer(1, 8))
    header_draw = build_report_page_header()
    doc.build(elements, onFirstPage=header_draw, onLaterPages=header_draw)

    print("[ORDERS] PDF generated:", file_path)

    return redirect(url_for("static", filename=f"reports/orders_report_{ts}.pdf"))

def generate_inventory_report_80mm():
    print("[INVENTORY] Generating inventory report")

    conn = get_db()
    rows = conn.execute(
        "SELECT inventory_code, name, qty FROM inventory ORDER BY name"
    ).fetchall()
    conn.close()

    print("[INVENTORY] Rows fetched:", len(rows))

    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    file_path = os.path.join(REPORT_DIR, f"inventory_report_{ts}.pdf")
    os.makedirs(os.path.dirname(file_path), exist_ok=True)

    doc = SimpleDocTemplate(
        file_path,
        pagesize=A4,
        leftMargin=24,
        rightMargin=24,
        topMargin=24,
        bottomMargin=24
    )

    receipt_style = ParagraphStyle(
        name="Receipt",
        fontName="Courier",
        fontSize=8,
        leading=10
    )

    elements = []
    elements.append(Preformatted("INVENTORY REPORT", receipt_style))
    elements.append(Preformatted("_" * 42, receipt_style))
    elements.append(Preformatted(
        "Code       Item               Qty\n" +
        "_" * 42,
        receipt_style
    ))

    if not rows:
        elements.append(Preformatted("No inventory items found", receipt_style))
    else:
        for r in rows:
            qty_text = fmt_qty(r["qty"])
            line = (
                r["inventory_code"][:10].ljust(10) + " "
                + r["name"][:20].ljust(20) + " "
                + str(qty_text).rjust(7)
            )
            elements.append(Preformatted(line, receipt_style))

    elements.append(Preformatted("_" * 42, receipt_style))
    doc.build(elements)

    print("[INVENTORY] PDF generated:", file_path)

    return redirect(url_for("static", filename=f"reports/inventory_report_{ts}.pdf"))

def generate_vendor_report_80mm(from_date, to_date):
    from_dt = from_date + " 00:00:00"
    to_dt = to_date + " 23:59:59"

    print("[VENDOR] From:", from_dt, "To:", to_dt)

    conn = get_db()
    rows = conn.execute("""
        SELECT
            v.name AS vendor_name,
            COALESCE(vpi.item_name_snapshot, i.name) AS material_name,
            vpi.qty,
            vpi.line_total AS total_price,
            vpo.purchased_at
        FROM vendor_purchase_orders vpo
        JOIN vendors v ON v.id = vpo.vendor_id
        JOIN vendor_purchase_items vpi ON vpi.purchase_id = vpo.id
        LEFT JOIN inventory i ON i.id = vpi.inventory_id
        WHERE vpo.purchased_at BETWEEN ? AND ?
        ORDER BY vpo.purchased_at
    """, (from_dt, to_dt)).fetchall()
    conn.close()

    print("[VENDOR] Rows fetched:", len(rows))

    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    file_path = os.path.join(REPORT_DIR, f"vendor_report_{ts}.pdf")
    os.makedirs(os.path.dirname(file_path), exist_ok=True)

    doc = SimpleDocTemplate(
        file_path,
        pagesize=A4,
        leftMargin=24,
        rightMargin=24,
        topMargin=24,
        bottomMargin=24
    )

    receipt_style = ParagraphStyle(
        name="Receipt",
        fontName="Courier",
        fontSize=8,
        leading=10
    )

    elements = []
    elements.append(Preformatted("VENDOR PURCHASE REPORT", receipt_style))
    elements.append(Preformatted(f"{from_date} to {to_date}", receipt_style))
    elements.append(Preformatted("_" * 42, receipt_style))
    elements.append(Preformatted(
        "Vendor      Material        Qty   Amt   Date\n" +
        "_" * 42,
        receipt_style
    ))

    if not rows:
        elements.append(Preformatted("No vendor purchases found", receipt_style))
    else:
        for r in rows:
            line = (
                r["vendor_name"][:10].ljust(10) + " "
                + r["material_name"][:14].ljust(14) + " "
                + str(r["qty"]).rjust(4) + " "
                + f'{r["total_price"]:.2f}'.rjust(7) + " "
                + format_report_date(r["purchased_at"])
            )
            elements.append(Preformatted(line, receipt_style))

    elements.append(Preformatted("_" * 42, receipt_style))
    doc.build(elements)

    print("[VENDOR] PDF generated:", file_path)

    return redirect(url_for("static", filename=f"reports/vendor_report_{ts}.pdf"))

def generate_expenses_report_80mm(from_date, to_date):
    workspace = selected_workspace()
    # expand date range to full day
    from_dt = from_date + " 00:00:00"
    to_dt = to_date + " 23:59:59"

    print("[EXPENSES] From:", from_dt, "To:", to_dt)

    conn = get_db()
    rows = conn.execute(
        """
        SELECT expense_name, amount, created_at
        FROM expenses
        WHERE workspace = ? AND created_at BETWEEN ? AND ?
        ORDER BY created_at
        """,
        (workspace, from_dt, to_dt),
    ).fetchall()
    conn.close()

    print("[EXPENSES] Rows fetched:", len(rows))

    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    file_path = os.path.join(REPORT_DIR, f"expenses_report_{ts}.pdf")
    os.makedirs(os.path.dirname(file_path), exist_ok=True)

    doc = SimpleDocTemplate(
        file_path,
        pagesize=A4,
        leftMargin=24,
        rightMargin=24,
        topMargin=REPORT_TOP_MARGIN,
        bottomMargin=24
    )

    receipt_style = ParagraphStyle(
        name="Receipt",
        fontName="Courier",
        fontSize=8,
        leading=10
    )

    elements = []

    elements.append(Preformatted("EXPENSE REPORT", receipt_style))
    elements.append(Preformatted(f"From {from_date} To {to_date}", receipt_style))
    elements.append(Preformatted("_" * 42, receipt_style))
    elements.append(Preformatted(
        "Expense               Amount   Date\n" +
        "_" * 42,
        receipt_style
    ))

    for r in rows:
        if hasattr(r, "keys"):
            expense_name = r["expense_name"]
            amount = r["amount"]
            created_at = r["created_at"]
        elif isinstance(r, (tuple, list)) and len(r) >= 3:
            expense_name, amount, created_at = r[0], r[1], r[2]
        else:
            # Fallback for unexpected row shapes
            expense_name, amount, created_at = "", 0, r

        date_text = format_report_date(created_at)
        line = (
            str(expense_name)[:22].ljust(22) + " "
            + f'{float(amount):.2f}'.rjust(7) + " "
            + date_text
        )
        elements.append(Preformatted(line, receipt_style))

    elements.append(Preformatted("_" * 42, receipt_style))
    header_draw = build_report_page_header()
    doc.build(elements, onFirstPage=header_draw, onLaterPages=header_draw)

    print("[EXPENSES] PDF generated:", file_path)

    return redirect(url_for("static", filename=f"reports/expenses_report_{ts}.pdf"))

@app.route("/reports", methods=["GET", "POST"])
def reports():
    workspace = selected_workspace()
    preview_data = None
    form_data = {}
    selected_range = ""
    payment_mode = ""
    selected_type = (request.args.get("type") or "").strip().lower()
    if selected_type not in {"orders", "expenses", "inventory", "vendors"}:
        selected_type = "orders"
    form_data = {"type": selected_type}
    conn = get_db()
    inventory_list = conn.execute(
        """
        SELECT inventory_code, name, qty
        FROM inventory
        ORDER BY name
        """
    ).fetchall()
    expense_list = conn.execute(
        """
        SELECT expense_no, expense_name, amount, created_at
        FROM expenses
        WHERE workspace = ?
        ORDER BY created_at DESC
        """,
        (workspace,),
    ).fetchall()
    orders_list = conn.execute(
        """
        SELECT o.id, o.order_type, o.created_at, c.name, o.total_amount, o.status, o.notes
        FROM orders o
        JOIN customers c ON c.id = o.customer_id
        ORDER BY o.created_at DESC
        LIMIT 50
        """
    ).fetchall()
    orders_list = [dict(row) for row in orders_list]
    for row in orders_list:
        row["payment_mode"] = extract_payment_mode(row.get("notes"))
    vendors_list = conn.execute(
        """
        SELECT v.id, v.vendor_code, v.name, v.phone, v.created_at
        FROM vendors v
        ORDER BY v.created_at DESC
        LIMIT 50
        """
    ).fetchall()

    if request.method == "POST":
        report_type = request.form["type"]
        from_date = request.form["from_date"]
        to_date = request.form["to_date"]
        selected_range = request.form.get("range", "").strip().lower()
        payment_mode = request.form.get("payment_mode", "").strip()

        form_data = request.form

        cur = conn.cursor()

        # if report_type == "expenses":
        #     cur.execute("""
        #         SELECT created_at, expense_name, amount
        #         FROM expenses
        #         WHERE date(created_at) BETWEEN ? AND ?
        #     """, (from_date, to_date))

        #     preview_data = cur.fetchall()

        if report_type == "expenses":
            cur.execute("""
                SELECT created_at, expense_name, amount
                FROM expenses
                WHERE workspace = ? AND date(created_at) BETWEEN ? AND ?
            """, (workspace, from_date, to_date))

        elif report_type == "orders":
            query = """
                SELECT o.created_at, c.name, o.total_amount, o.notes
                FROM orders o
                JOIN customers c ON c.id = o.customer_id
                WHERE date(o.created_at) BETWEEN ? AND ?
            """
            params: list[str] = [from_date, to_date]
            if payment_mode:
                query += " AND LOWER(ISNULL(o.notes, '')) LIKE ?"
                params.append(f"%payment method: {payment_mode.lower()}%")
            cur.execute(query, tuple(params))

        elif report_type == "inventory":
            cur.execute("""
                SELECT '', name, qty
                FROM inventory
                ORDER BY name
            """)

        elif report_type == "vendors":
            cur.execute("""
                SELECT
                    vpo.purchased_at,
                    v.name,
                    vpo.total_amount
                FROM vendor_purchase_orders vpo
                JOIN vendors v ON v.id = vpo.vendor_id
                WHERE date(vpo.purchased_at) BETWEEN ? AND ?
            """, (from_date, to_date))

        preview_data = cur.fetchall()

        if report_type == "orders":
            query = """
                SELECT o.id, o.order_type, o.created_at, c.name, o.total_amount, o.status, o.notes
                FROM orders o
                JOIN customers c ON c.id = o.customer_id
                WHERE date(o.created_at) BETWEEN ? AND ?
            """
            params: list[str] = [from_date, to_date]
            if payment_mode:
                query += " AND LOWER(ISNULL(o.notes, '')) LIKE ?"
                params.append(f"%payment method: {payment_mode.lower()}%")
            query += " ORDER BY o.created_at DESC LIMIT 200"
            cur.execute(
                query,
                tuple(params),
            )
            orders_list = cur.fetchall()
            orders_list = [dict(row) for row in orders_list]
            for row in orders_list:
                row["payment_mode"] = extract_payment_mode(row.get("notes"))

    report_files = []
    try:
        for name in os.listdir(REPORT_DIR):
            if name.lower().endswith(".pdf"):
                report_files.append(name)
    except Exception:
        report_files = []
    report_files.sort(reverse=True)

    conn.close()
    return render_template(
        "reports.html",
        preview_data=preview_data,
        form_data=form_data,
        selected_range=selected_range,
        inventory_list=inventory_list,
        expense_list=expense_list,
        orders_list=orders_list,
        vendors_list=vendors_list,
        report_files=report_files[:30],
        expense_workspace=workspace,
    )

@app.route("/reports/import_pdf", methods=["POST"])
def reports_import_pdf():
    upload = request.files.get("report_pdf")
    if not upload or not upload.filename:
        return redirect(url_for("reports"))
    filename = secure_filename(upload.filename)
    if not filename.lower().endswith(".pdf"):
        return redirect(url_for("reports"))
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    final_name = f"imported_{ts}_{filename}"
    save_path = os.path.join(REPORT_DIR, final_name)
    upload.save(save_path)
    return redirect(url_for("reports"))

@app.route("/reports/generate", methods=["POST"])
def report_generate():
    rtype = request.form.get("type")
    from_date = request.form.get("from_date")
    to_date = request.form.get("to_date")
    payment_mode = request.form.get("payment_mode", "").strip()

    if rtype == "orders":
        return generate_orders_report_80mm(from_date, to_date, payment_mode)

    if rtype == "expenses":
        return generate_expenses_report_80mm(from_date, to_date)

    if rtype == "inventory":
        return generate_inventory_report_80mm()

    if rtype == "vendors":
        return generate_vendor_report_80mm(from_date, to_date)

    return redirect(url_for("reports"))

@app.route("/reports/export_excel", methods=["POST"])
def reports_export_excel():
    workspace = selected_workspace()
    rtype = (request.form.get("type") or "orders").strip().lower()
    from_date = request.form.get("from_date")
    to_date = request.form.get("to_date")
    payment_mode = request.form.get("payment_mode", "").strip()

    if rtype in {"orders", "expenses", "vendors"} and (not from_date or not to_date):
        return redirect(url_for("reports"))

    conn = get_db()
    output = io.StringIO()
    writer = csv.writer(output, delimiter="\t")
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = f"{rtype}_report_{ts}.xls"

    if rtype == "orders":
        query = """
            SELECT o.id, o.order_no, o.order_type, o.created_at, c.name, o.total_amount, o.status, o.notes
            FROM orders o
            JOIN customers c ON c.id = o.customer_id
            WHERE date(o.created_at) BETWEEN ? AND ?
        """
        params: list[str] = [from_date, to_date]
        if payment_mode:
            query += " AND LOWER(IFNULL(o.notes, '')) LIKE ?"
            params.append(f"%payment method: {payment_mode.lower()}%")
        query += " ORDER BY o.created_at DESC"
        rows = conn.execute(query, tuple(params)).fetchall()

        writer.writerow(["Order ID", "Date", "Customer", "Total", "Status", "Payment Mode"])
        for row in rows:
            row_data = dict(row)
            writer.writerow(
                [
                    row_data.get("order_no") or display_order_no(row_data),
                    format_report_date(row_data.get("created_at")),
                    row_data.get("name") or "",
                    f'{float(row_data.get("total_amount") or 0):.2f}',
                    row_data.get("status") or "",
                    extract_payment_mode(row_data.get("notes")),
                ]
            )

    elif rtype == "expenses":
        rows = conn.execute(
            """
            SELECT expense_no, expense_name, amount, created_at
            FROM expenses
            WHERE workspace = ? AND date(created_at) BETWEEN ? AND ?
            ORDER BY created_at DESC
            """,
            (workspace, from_date, to_date),
        ).fetchall()
        writer.writerow(["No", "Expense", "Amount", "Date"])
        for row in rows:
            writer.writerow(
                [
                    row["expense_no"] or "",
                    row["expense_name"] or "",
                    f'{float(row["amount"] or 0):.2f}',
                    format_report_date(row["created_at"]),
                ]
            )

    elif rtype == "inventory":
        rows = conn.execute(
            """
            SELECT inventory_code, name, qty
            FROM inventory
            ORDER BY name
            """
        ).fetchall()
        writer.writerow(["Code", "Item", "Stock Quantity"])
        for row in rows:
            writer.writerow([row["inventory_code"] or "", row["name"] or "", row["qty"] or 0])

    elif rtype == "vendors":
        rows = conn.execute(
            """
            SELECT v.vendor_code, v.name, v.phone, vpo.total_amount, vpo.purchased_at
            FROM vendor_purchase_orders vpo
            JOIN vendors v ON v.id = vpo.vendor_id
            WHERE date(vpo.purchased_at) BETWEEN ? AND ?
            ORDER BY vpo.purchased_at DESC
            """,
            (from_date, to_date),
        ).fetchall()
        writer.writerow(["Vendor Code", "Name", "Phone", "Amount", "Date"])
        for row in rows:
            writer.writerow(
                [
                    row["vendor_code"] or "",
                    row["name"] or "",
                    row["phone"] or "",
                    f'{float(row["total_amount"] or 0):.2f}',
                    format_report_date(row["purchased_at"]),
                ]
            )
    else:
        conn.close()
        return redirect(url_for("reports"))

    conn.close()
    response = Response(output.getvalue(), mimetype="application/vnd.ms-excel")
    response.headers["Content-Disposition"] = f"attachment; filename={filename}"
    return response

def generate_expenses_report_80mm(from_date, to_date):
    workspace = selected_workspace()
    conn = get_db()
    rows = conn.execute(
        """
        SELECT expense_name, amount, created_at
        FROM expenses
        WHERE workspace = ? AND date(created_at) BETWEEN ? AND ?
        ORDER BY created_at
        """,
        (workspace, from_date, to_date),
    ).fetchall()
    conn.close()

    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    file_path = os.path.join(REPORT_DIR, f"expenses_report_{ts}.pdf")
    os.makedirs(os.path.dirname(file_path), exist_ok=True)

    doc = SimpleDocTemplate(
        file_path,
        pagesize=A4,
        leftMargin=24,
        rightMargin=24,
        topMargin=56,
        bottomMargin=24
    )
    regular_report_font, bold_report_font = get_reportlab_tamil_fonts()
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        name="ExpenseReportTitle",
        parent=styles["Heading2"],
        fontName=bold_report_font,
        fontSize=15,
        leading=18,
        spaceAfter=6,
    )
    subtitle_style = ParagraphStyle(
        name="ExpenseReportSubtitle",
        parent=styles["Normal"],
        fontName=regular_report_font,
        fontSize=10,
        textColor=colors.HexColor("#333333"),
        spaceAfter=12,
    )
    normal_style = ParagraphStyle(
        name="ExpenseReportNormalTamil",
        parent=styles["Normal"],
        fontName=regular_report_font,
    )

    elements = []
    elements.append(Paragraph("Expenses Report", title_style))
    elements.append(Paragraph(f"From {from_date} To {to_date}", subtitle_style))

    table_data = [["Expense", "Amount", "Date"]]
    for r in rows:
        table_data.append(
            [
                str(r["expense_name"] or ""),
                f'{float(r["amount"] or 0):.2f}',
                format_report_date(r["created_at"]),
            ]
        )

    if len(table_data) == 1:
        elements.append(Paragraph("No expenses found for selected date range.", normal_style))
    else:
        col_widths = [320, 110, 110]
        table = Table(table_data, colWidths=col_widths, repeatRows=1)
        table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#efefef")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.black),
                    ("FONTNAME", (0, 0), (-1, 0), bold_report_font),
                    ("FONTNAME", (0, 1), (-1, -1), regular_report_font),
                    ("FONTSIZE", (0, 0), (-1, -1), 10),
                    ("ALIGN", (1, 1), (1, -1), "RIGHT"),
                    ("ALIGN", (0, 0), (-1, 0), "CENTER"),
                    ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#b5b5b5")),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#fafafa")]),
                    ("LEFTPADDING", (0, 0), (-1, -1), 6),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                    ("TOPPADDING", (0, 0), (-1, -1), 6),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
                ]
            )
        )
        elements.append(table)
        elements.append(Spacer(1, 8))

    header_draw = build_report_page_header()
    doc.build(elements, onFirstPage=header_draw, onLaterPages=header_draw)

    return redirect(url_for("static", filename=f"reports/expenses_report_{ts}.pdf"))

def generate_inventory_report_80mm():
    conn = get_db()
    rows = conn.execute(
        "SELECT inventory_code, name, qty FROM inventory ORDER BY name"
    ).fetchall()
    conn.close()

    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    file_path = os.path.join(REPORT_DIR, f"inventory_report_{ts}.pdf")
    os.makedirs(os.path.dirname(file_path), exist_ok=True)

    doc = SimpleDocTemplate(
        file_path,
        pagesize=A4,
        leftMargin=24,
        rightMargin=24,
        topMargin=REPORT_TOP_MARGIN,
        bottomMargin=24
    )
    regular_report_font, bold_report_font = get_reportlab_tamil_fonts()
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        name="InventoryReportTitle",
        parent=styles["Heading2"],
        fontName=bold_report_font,
        fontSize=15,
        leading=18,
        spaceAfter=6,
    )
    subtitle_style = ParagraphStyle(
        name="InventoryReportSubtitle",
        parent=styles["Normal"],
        fontName=regular_report_font,
        fontSize=10,
        textColor=colors.HexColor("#333333"),
        spaceAfter=12,
    )
    normal_style = ParagraphStyle(
        name="InventoryReportNormalTamil",
        parent=styles["Normal"],
        fontName=regular_report_font,
    )

    elements = []
    elements.append(Paragraph("Inventory Report", title_style))
    elements.append(Paragraph("Current inventory snapshot", subtitle_style))

    table_data = [["Code", "Item", "Qty"]]
    for r in rows:
        table_data.append(
            [
                str(r["inventory_code"] or "-"),
                str(r["name"] or ""),
                str(r["qty"] if r["qty"] is not None else 0),
            ]
        )

    if len(table_data) == 1:
        elements.append(Paragraph("No inventory items found.", normal_style))
    else:
        col_widths = [110, 320, 110]
        table = Table(table_data, colWidths=col_widths, repeatRows=1)
        table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#efefef")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.black),
                    ("FONTNAME", (0, 0), (-1, 0), bold_report_font),
                    ("FONTNAME", (0, 1), (-1, -1), regular_report_font),
                    ("FONTSIZE", (0, 0), (-1, -1), 10),
                    ("ALIGN", (2, 1), (2, -1), "RIGHT"),
                    ("ALIGN", (0, 0), (-1, 0), "CENTER"),
                    ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#b5b5b5")),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#fafafa")]),
                    ("LEFTPADDING", (0, 0), (-1, -1), 6),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                    ("TOPPADDING", (0, 0), (-1, -1), 6),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
                ]
            )
        )
        elements.append(table)
        elements.append(Spacer(1, 8))

    header_draw = build_report_page_header()
    doc.build(elements, onFirstPage=header_draw, onLaterPages=header_draw)

    return redirect(url_for("static", filename=f"reports/inventory_report_{ts}.pdf"))

def generate_vendor_report_80mm(from_date, to_date):
    conn = get_db()
    rows = conn.execute(
        """
        SELECT
            v.name AS vendor_name,
            COALESCE(vpi.item_name_snapshot, i.name) AS material_name,
            vpi.qty,
            vpi.line_total AS total_price,
            vpo.purchased_at,
            vpo.status AS payment_status
        FROM vendor_purchase_orders vpo
        JOIN vendors v ON v.id = vpo.vendor_id
        JOIN vendor_purchase_items vpi ON vpi.purchase_id = vpo.id
        LEFT JOIN inventory i ON i.id = vpi.inventory_id
        WHERE date(vpo.purchased_at) BETWEEN ? AND ?
        ORDER BY vpo.purchased_at
        """,
        (from_date, to_date),
    ).fetchall()
    conn.close()

    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    file_path = os.path.join(REPORT_DIR, f"vendor_report_{ts}.pdf")
    os.makedirs(os.path.dirname(file_path), exist_ok=True)

    doc = SimpleDocTemplate(
        file_path,
        pagesize=A4,
        leftMargin=24,
        rightMargin=24,
        topMargin=REPORT_TOP_MARGIN,
        bottomMargin=24
    )
    regular_report_font, bold_report_font = get_reportlab_tamil_fonts()
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        name="VendorReportTitle",
        parent=styles["Heading2"],
        fontName=bold_report_font,
        fontSize=15,
        leading=18,
        spaceAfter=6,
    )
    subtitle_style = ParagraphStyle(
        name="VendorReportSubtitle",
        parent=styles["Normal"],
        fontName=regular_report_font,
        fontSize=10,
        textColor=colors.HexColor("#333333"),
        spaceAfter=12,
    )
    normal_style = ParagraphStyle(
        name="VendorReportNormalTamil",
        parent=styles["Normal"],
        fontName=regular_report_font,
    )

    elements = []
    elements.append(Paragraph("Vendor Purchase Report", title_style))
    elements.append(Paragraph(f"From {from_date} To {to_date}", subtitle_style))

    table_data = [["Vendor", "Material", "Qty", "Amount", "Pay Status", "Date"]]
    for r in rows:
        qty_value = float(r["qty"] or 0)
        qty_text = f"{qty_value:.2f}".rstrip("0").rstrip(".")
        table_data.append(
            [
                str(r["vendor_name"] or ""),
                str(r["material_name"] or ""),
                qty_text or "0",
                f'{float(r["total_price"] or 0):.2f}',
                str(r["payment_status"] or "Unpaid"),
                format_report_date(r["purchased_at"]),
            ]
        )

    if len(table_data) == 1:
        elements.append(Paragraph("No vendor purchases found for selected date range.", normal_style))
    else:
        col_widths = [100, 150, 55, 70, 80, 80]
        table = Table(table_data, colWidths=col_widths, repeatRows=1)
        table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#efefef")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.black),
                    ("FONTNAME", (0, 0), (-1, 0), bold_report_font),
                    ("FONTNAME", (0, 1), (-1, -1), regular_report_font),
                    ("FONTSIZE", (0, 0), (-1, -1), 10),
                    ("ALIGN", (2, 1), (3, -1), "RIGHT"),
                    ("ALIGN", (0, 0), (-1, 0), "CENTER"),
                    ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#b5b5b5")),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#fafafa")]),
                    ("LEFTPADDING", (0, 0), (-1, -1), 6),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                    ("TOPPADDING", (0, 0), (-1, -1), 6),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
                ]
            )
        )
        elements.append(table)
        elements.append(Spacer(1, 8))

    header_draw = build_report_page_header()
    doc.build(elements, onFirstPage=header_draw, onLaterPages=header_draw)

    return redirect(url_for("static", filename=f"reports/vendor_report_{ts}.pdf"))

# @app.route("/reports", methods=["GET", "POST"])
# def reports():
#     preview_data = None
#     form_data = {}

#     if request.method == "POST":
#         report_type = request.form["type"]
#         from_date = request.form["from_date"]
#         to_date = request.form["to_date"]

#         form_data = request.form

#         con = sqlite3.connect(DB_PATH)
#         cur = con.cursor()

#         if report_type == "expenses":
#             cur.execute("""
#                 SELECT created_at, expense_name, amount
#                 FROM expenses
#                 WHERE date(created_at) BETWEEN ? AND ?
#             """, (from_date, to_date))

#             preview_data = cur.fetchall()

#         con.close()

#     return render_template(
#         "reports.html",
#         preview_data=preview_data,
#         form_data=form_data
#     )

@app.route("/orders")
def orders():
    status = request.args.get("status", "").strip()
    conn = get_db()
    today = datetime.now().date()
    tomorrow = today + timedelta(days=1)
    left2_date = today + timedelta(days=2)
    if status in {"Urgent", "Ready for Delivery"}:
        date_filter = ""
        params: tuple = ()
        if status == "Urgent":
            date_filter = (
                "AND orders.status NOT IN ('Cancelled', 'Delivered') "
                "AND orders.due_date IS NOT NULL "
                "AND date(orders.due_date) BETWEEN ? AND ?"
            )
            params = (today.isoformat(), tomorrow.isoformat())
        else:
            date_filter = "AND date(orders.due_date) = ?"
            params = (left2_date.isoformat(),)
        rows = conn.execute(
            f"""
            SELECT orders.*,
                   customers.id AS customer_real_id,
                   customers.customer_code,
                   customers.name,
                   customers.phone,
                   (
                       SELECT GROUP_CONCAT(DISTINCT m.assigned_tailor)
                       FROM order_items oi
                       JOIN measurements m ON m.customer_id = orders.customer_id
                       WHERE oi.order_id = orders.id
                         AND m.assigned_tailor IS NOT NULL
                         AND m.assigned_tailor != ''
                         AND m.kind LIKE '%' || oi.item_type || '%'
                   ) AS assigned_tailors,
                   (
                       SELECT GROUP_CONCAT(DISTINCT oi.item_type)
                       FROM order_items oi
                       WHERE oi.order_id = orders.id
                   ) AS item_types
            FROM orders
            LEFT JOIN customers
              ON customers.id = COALESCE(NULLIF(orders.customer_id, 0), orders.customer_display_id)
            WHERE orders.status != 'Cancelled'
            {date_filter}
            ORDER BY orders.created_at DESC
            """,
            params,
        ).fetchall()
    elif status:
        rows = conn.execute(
            """
            SELECT orders.*,
                   customers.id AS customer_real_id,
                   customers.customer_code,
                   customers.name,
                   customers.phone,
                   (
                       SELECT GROUP_CONCAT(DISTINCT m.assigned_tailor)
                       FROM order_items oi
                       JOIN measurements m ON m.customer_id = orders.customer_id
                       WHERE oi.order_id = orders.id
                         AND m.assigned_tailor IS NOT NULL
                         AND m.assigned_tailor != ''
                         AND m.kind LIKE '%' || oi.item_type || '%'
                   ) AS assigned_tailors,
                   (
                       SELECT GROUP_CONCAT(DISTINCT oi.item_type)
                       FROM order_items oi
                       WHERE oi.order_id = orders.id
                   ) AS item_types
            FROM orders
            LEFT JOIN customers
              ON customers.id = COALESCE(NULLIF(orders.customer_id, 0), orders.customer_display_id)
            WHERE orders.status = ?
            ORDER BY orders.created_at DESC
            """,
            (status,),
        ).fetchall()
    else:
        rows = conn.execute(
            """
            SELECT orders.*,
                   customers.id AS customer_real_id,
                   customers.customer_code,
                   customers.name,
                   customers.phone,
                   (
                       SELECT GROUP_CONCAT(DISTINCT m.assigned_tailor)
                       FROM order_items oi
                       JOIN measurements m ON m.customer_id = orders.customer_id
                       WHERE oi.order_id = orders.id
                         AND m.assigned_tailor IS NOT NULL
                         AND m.assigned_tailor != ''
                         AND m.kind LIKE '%' || oi.item_type || '%'
                   ) AS assigned_tailors,
                   (
                       SELECT GROUP_CONCAT(DISTINCT oi.item_type)
                       FROM order_items oi
                       WHERE oi.order_id = orders.id
                   ) AS item_types
            FROM orders
            LEFT JOIN customers
              ON customers.id = COALESCE(NULLIF(orders.customer_id, 0), orders.customer_display_id)
            ORDER BY orders.created_at DESC
            """
        ).fetchall()
    conn.close()
    def parse_date(value) -> datetime.date | None:
        if not value:
            return None
        if isinstance(value, datetime):
            return value.date()
        if hasattr(value, "year") and hasattr(value, "month") and hasattr(value, "day"):
            try:
                return value
            except Exception:
                return None
        if not isinstance(value, str):
            return None
        try:
            return datetime.fromisoformat(value.strip()[:10]).date()
        except ValueError:
            return None
    def format_date_only(value) -> str:
        parsed = parse_date(value)
        return parsed.isoformat() if parsed else "-"
    def apply_delivery_display(order_rows: list[dict]) -> None:
        for row in order_rows:
            order_type = (row.get("order_type") or "").strip().lower()
            created_at = row.get("created_at")
            due_date = row.get("due_date")
            if order_type in {"material", "alteration"}:
                row["delivery_date_display"] = format_date_only(created_at or due_date)
                row["due_urgent"] = False
            else:
                row["delivery_date_display"] = format_date_only(due_date or created_at)
                due = parse_date(due_date)
                due_urgent = bool(due and today <= due <= left2_date)
                row["due_urgent"] = due_urgent

    rows = [dict(row) for row in rows]
    visit_index_by_order: dict[int, int] = {}
    per_customer_orders: dict[str, list[dict]] = {}
    for row in rows:
        group_key = str(row.get("customer_id") or row.get("customer_display_id") or "").strip()
        if not group_key:
            continue
        per_customer_orders.setdefault(group_key, []).append(row)
    for grouped_rows in per_customer_orders.values():
        ordered = sorted(
            grouped_rows,
            key=lambda value: (
                str(value.get("created_at") or ""),
                int(value.get("id") or 0),
            ),
        )
        for index, row in enumerate(ordered, start=1):
            oid = int(row.get("id") or 0)
            if oid > 0:
                visit_index_by_order[oid] = index
    for row in rows:
        cid = row.get("customer_id")
        if cid is None or str(cid).strip() == "" or cid == 0:
            cid = row.get("customer_real_id")
        if cid is None or str(cid).strip() == "" or cid == 0:
            cid = row.get("customer_display_id")
        try:
            cid_int = int(str(cid).strip())
        except (ValueError, TypeError):
            cid_int = 0

        if cid_int > 0:
            row["customer_id_display"] = str(customer_display_id(cid_int))
        elif cid is not None and str(cid).strip() != "":
            row["customer_id_display"] = str(cid).strip()
        else:
            row["customer_id_display"] = "-"
        row["order_no_display"] = display_order_no(row)
        row["customer_order_no_display"] = customer_order_no_for_display(row, visit_index_by_order.get(int(row["id"]), 1))
        row["status_display"] = row.get("status") or "-"
        row["status_display_lines"] = [row["status_display"]]
        row["status_detail_lines"] = [f"{row['order_no_display']}@@{row['status_display']}"]
        row["delivery_date_display_lines"] = [row.get("delivery_date_display") or "-"]
        row["delivery_detail_lines"] = [f"{row['order_no_display']}@@{(row.get('delivery_date_display') or '-')}"]
    apply_delivery_display(rows)
    order_ids = [int(row["id"]) for row in rows if row.get("id")]
    if order_ids:
        conn = get_db()
        placeholders = ",".join("?" for _ in order_ids)
        measure_rows = conn.execute(
            f"""
            SELECT order_id, kind, measure_status, notes
            FROM measurements
            WHERE order_id IN ({placeholders})
            ORDER BY id ASC
            """,
            tuple(order_ids),
        ).fetchall()
        conn.close()
        per_order_measure_status: dict[int, list[tuple[str, str, str]]] = {}
        for mrow in measure_rows:
            oid = int(mrow["order_id"]) if mrow["order_id"] is not None else 0
            if oid <= 0:
                continue
            kind_text = str(mrow["kind"] or "").strip() or "Item"
            status_text = str(mrow["measure_status"] or "").strip()
            delivery_text = ""
            notes_text = str(mrow["notes"] or "")
            for raw_line in notes_text.splitlines():
                clean = raw_line.strip()
                if clean.lower().startswith("delivery date:"):
                    delivery_text = clean.split(":", 1)[1].strip()
                    break
            per_order_measure_status.setdefault(oid, []).append((kind_text, status_text, delivery_text))
        for row in rows:
            oid = int(row["id"])
            pair_list = per_order_measure_status.get(oid) or []
            if not pair_list:
                continue
            seen_kinds: set[str] = set()
            status_parts: list[str] = []
            status_detail_parts: list[str] = []
            delivery_parts: list[str] = []
            delivery_detail_parts: list[str] = []
            fallback_status = str(row.get("status") or "In-Progress").strip() or "In-Progress"
            fallback_delivery = str(row.get("delivery_date_display") or "-").strip() or "-"
            cur_order_no = customer_order_no_for_display(row)
            unique_pairs: list[tuple[str, str, str]] = []
            for kind_text, status_text, delivery_text in pair_list:
                kind_key = kind_text.lower()
                if kind_key in seen_kinds:
                    continue
                seen_kinds.add(kind_key)
                unique_pairs.append((kind_text, status_text, delivery_text))
            total_unique = len(unique_pairs)
            display_index = 0
            order_status_values: list[str] = []
            for kind_text, status_text, delivery_text in unique_pairs:
                display_index += 1
                status_value = status_text or fallback_status
                order_status_values.append(status_value)
                status_parts.append(f"{display_index}-{status_value}")
                kind_main = kind_text.split("-", 1)[0].strip() if "-" in kind_text else kind_text
                cat_no = f"{cur_order_no}/{display_index}" if total_unique > 1 else cur_order_no
                detail_label = f"{cat_no} - {kind_main}"
                status_detail_parts.append(f"{detail_label}@@{status_value}")
                due_value = delivery_text or fallback_delivery
                delivery_parts.append(f"{display_index}-{due_value}")
                delivery_detail_parts.append(f"{detail_label}@@{due_value}")
            if status_parts:
                row["status_display"] = " ".join(status_parts)
                row["status_display_lines"] = status_parts
                normalized_statuses = [s for s in order_status_values if s in {"In-Progress", "Completed", "Delivered", "Cancelled"}]
                if "In-Progress" in normalized_statuses:
                    row["status"] = "In-Progress"
                else:
                    active_statuses = {s for s in normalized_statuses if s != "Cancelled"}
                    if not active_statuses and normalized_statuses:
                        row["status"] = "Cancelled"
                    elif active_statuses == {"Delivered"}:
                        row["status"] = "Delivered"
                    elif active_statuses and active_statuses.issubset({"Completed", "Delivered"}):
                        row["status"] = "Completed"
                    elif normalized_statuses:
                        row["status"] = "In-Progress"
            if status_detail_parts:
                row["status_detail_lines"] = status_detail_parts
            if delivery_parts:
                row["delivery_date_display_lines"] = delivery_parts
            if delivery_detail_parts:
                row["delivery_detail_lines"] = delivery_detail_parts
    customer_status_groups: dict[str, list[str]] = {}
    for row in rows:
        customer_group_key = str(
            row.get("customer_id")
            or row.get("customer_display_id")
            or row.get("phone")
            or row.get("name")
            or row.get("id")
            or ""
        ).strip()
        if not customer_group_key:
            continue
        customer_status_groups.setdefault(customer_group_key, []).append(str(row.get("status") or "").strip())
    for row in rows:
        customer_group_key = str(
            row.get("customer_id")
            or row.get("customer_display_id")
            or row.get("phone")
            or row.get("name")
            or row.get("id")
            or ""
        ).strip()
        group_statuses = [status for status in customer_status_groups.get(customer_group_key, []) if status]
        row["cancel_highlight"] = bool(group_statuses) and all(status == "Cancelled" for status in group_statuses)

    # Orders page should list all orders (not only the latest order per customer).
    rows = sorted(
        rows,
        key=lambda value: (
            str(value.get("created_at") or ""),
            int(value.get("id") or 0),
        ),
        reverse=True,
    )
    conn = get_db()
    customer_rows = conn.execute(
        """
        SELECT
            c.*,
            (
                SELECT MAX(o.created_at)
                FROM orders o
                WHERE o.customer_id = c.id
                   OR o.customer_display_id = c.id
            ) AS last_ordered,
            (
                SELECT TOP 1 o.order_no
                FROM orders o
                WHERE o.customer_id = c.id
                   OR o.customer_display_id = c.id
                ORDER BY o.created_at DESC, o.id DESC
            ) AS latest_order_no,
            (
                SELECT TOP 1 o.id
                FROM orders o
                WHERE o.customer_id = c.id
                   OR o.customer_display_id = c.id
                ORDER BY o.created_at DESC, o.id DESC
            ) AS latest_order_id,
            (
                SELECT TOP 1 o.order_type
                FROM orders o
                WHERE o.customer_id = c.id
                   OR o.customer_display_id = c.id
                ORDER BY o.created_at DESC, o.id DESC
            ) AS latest_order_type,
            (
                SELECT TOP 1 oi.filename
                FROM order_images oi
                JOIN orders o ON o.id = oi.order_id
                WHERE (o.customer_id = c.id OR o.customer_display_id = c.id)
                  AND (
                    LOWER(LTRIM(RTRIM(ISNULL(oi.item_type, '')))) = 'customer'
                    OR LOWER(LTRIM(RTRIM(ISNULL(oi.label, '')))) = 'customer'
                  )
                ORDER BY oi.id DESC
            ) AS customer_photo_filename,
            (
                SELECT COALESCE(SUM(o.total_amount), 0)
                FROM orders o
                WHERE o.customer_id = c.id
                   OR o.customer_display_id = c.id
                  AND ISNULL(o.status, '') != 'Cancelled'
            ) AS overall_total_amount,
            (
                SELECT GROUP_CONCAT(DISTINCT o.id)
                FROM orders o
                WHERE o.customer_id = c.id
                   OR o.customer_display_id = c.id
            ) AS order_ids
        FROM customers c
        ORDER BY last_ordered DESC
        """
    ).fetchall()
    conn.close()
    customer_rows = [dict(row) for row in customer_rows]
    for row in customer_rows:
        row["display_id"] = customer_display_id(int(row["id"]))
        if row.get("latest_order_no") or row.get("latest_order_id"):
            row["latest_order_no_display"] = display_order_no(
                {
                    "order_no": row.get("latest_order_no"),
                    "id": row.get("latest_order_id"),
                    "order_type": row.get("latest_order_type"),
                }
            )
        else:
            row["latest_order_no_display"] = "-"
    conn = get_db()
    tailor_rows = conn.execute(
        "SELECT id, name FROM tailors WHERE workspace = 'showroom'"
    ).fetchall()
    conn.close()
    tailor_map = {row["name"]: row["id"] for row in tailor_rows}
    return render_template(
        "orders.html",
        orders=rows,
        customers=customer_rows,
        status=status,
        tailor_map=tailor_map,
        auto_print_on_click=get_setting("auto_print_on_click", "0") == "1",
    )


@app.route("/orders/<int:order_id>/status", methods=["POST"])
def order_update_status(order_id: int):
    status = request.form.get("status", "").strip()
    if not status:
        return ("", 400)
    conn = get_db()
    current = conn.execute(
        "SELECT status, completed_at, delivered_at FROM orders WHERE id = ?",
        (order_id,),
    ).fetchone()
    previous_status = (current["status"] or "").strip() if current else ""
    if previous_status == "Cancelled" and status != "Cancelled":
        conn.close()
        return jsonify({"ok": False, "message": "Cancelled bills cannot be changed."}), 409
    completed_at = current["completed_at"] if current else None
    delivered_at = current["delivered_at"] if current else None
    if status == "Completed":
        completed_at = completed_at or now_str()
    if status == "Delivered":
        delivered_at = delivered_at or now_str()
        completed_at = completed_at or now_str()
    conn.execute(
        """
        UPDATE orders
        SET status = ?, completed_at = ?, delivered_at = ?
        WHERE id = ?
        """,
        (status, completed_at, delivered_at, order_id),
    )
    sync_completed_notification(conn, order_id, previous_status, status, completed_at)
    conn.commit()
    conn.close()
    return ("", 204)


@app.route("/orders/<int:order_id>/details/lines")
def order_detail_lines(order_id: int):
    conn = get_db()
    order = conn.execute(
        "SELECT id, customer_id, customer_display_id, order_no, invoice_id, order_type, status, due_date FROM orders WHERE id = ?",
        (order_id,),
    ).fetchone()
    if not order:
        conn.close()
        return jsonify({"ok": False, "message": "Order not found"}), 404

    measure_rows = conn.execute(
        """
        SELECT id, kind, measure_status, notes
        FROM measurements
        WHERE order_id = ?
        ORDER BY id ASC
        """,
        (order_id,),
    ).fetchall()
    conn.close()

    invoice_id = order_display_id(order)
    id_label = order_display_label(order)
    fallback_status = str(order["status"] or "In-Progress").strip() or "In-Progress"
    is_cancelled_order = fallback_status == "Cancelled"
    fallback_delivery = date_only(order["due_date"]) if order["due_date"] else "-"
    cur_order_no = customer_order_no_for_display(order)

    status_lines: list[str] = []
    delivery_lines: list[str] = []
    status_items: list[dict] = []
    seen_kinds: set[str] = set()
    unique_measure_rows = []
    for row in measure_rows:
        kind_text = str(row["kind"] or "").strip() or "Item"
        kind_key = kind_text.lower()
        if kind_key in seen_kinds:
            continue
        seen_kinds.add(kind_key)
        unique_measure_rows.append(row)
    total_unique = len(unique_measure_rows)
    display_index = 0
    for row in unique_measure_rows:
        measure_id = int(row["id"]) if row["id"] is not None else 0
        kind_text = str(row["kind"] or "").strip() or "Item"
        display_index += 1
        kind_main = kind_text.split("-", 1)[0].strip() if "-" in kind_text else kind_text
        cat_no = f"{cur_order_no}/{display_index}" if total_unique > 1 else cur_order_no
        label = f"{cat_no} - {kind_main}"
        status_value = str(row["measure_status"] or "").strip() or fallback_status
        delivery_value = ""
        for raw_line in str(row["notes"] or "").splitlines():
            clean = raw_line.strip()
            if clean.lower().startswith("delivery date:"):
                delivery_value = clean.split(":", 1)[1].strip()
                break
        if not delivery_value:
            delivery_value = fallback_delivery
        status_lines.append(f"{label}@@{status_value}")
        delivery_lines.append(f"{label}@@{delivery_value}")
        status_items.append(
            {
                "measurement_id": measure_id,
                "label": label,
                "status": status_value,
                "can_edit": not is_cancelled_order,
            }
        )

    if not status_lines:
        label = cur_order_no or str(order_id)
        status_lines = [f"{label}@@{fallback_status}"]
    if not delivery_lines:
        label = cur_order_no or str(order_id)
        delivery_lines = [f"{label}@@{fallback_delivery}"]

    return jsonify(
        {
            "ok": True,
            "invoice_id": invoice_id,
            "id_label": id_label,
            "order_no": cur_order_no,
            "status_lines": status_lines,
            "status_items": status_items,
            "delivery_lines": delivery_lines,
        }
    )


@app.route("/measurements/<int:measurement_id>/status", methods=["POST"])
def measurement_update_status(measurement_id: int):
    allowed_measure_statuses = {"In-Progress", "Completed", "Delivered"}
    status = (request.form.get("status") or "").strip()
    if status not in allowed_measure_statuses:
        return jsonify({"ok": False, "message": "Invalid status"}), 400

    conn = get_db()
    measurement = conn.execute(
        "SELECT id, order_id, notes FROM measurements WHERE id = ?",
        (measurement_id,),
    ).fetchone()
    if not measurement:
        conn.close()
        return jsonify({"ok": False, "message": "Measurement not found"}), 404

    order_id = int(measurement["order_id"]) if measurement["order_id"] is not None else 0
    if order_id > 0:
        parent_order = conn.execute(
            "SELECT status FROM orders WHERE id = ?",
            (order_id,),
        ).fetchone()
        parent_status = str(parent_order["status"] or "").strip() if parent_order else ""
        if parent_status == "Cancelled":
            conn.close()
            return jsonify({"ok": False, "message": "Cancelled bills cannot be changed."}), 409

    notes_text = str(measurement["notes"] or "")
    existing_completed = None
    existing_delivery = None
    for raw_line in notes_text.splitlines():
        clean = raw_line.strip()
        low = clean.lower()
        if low.startswith("completed date:"):
            existing_completed = clean.split(":", 1)[1].strip()
        elif low.startswith("delivery date:"):
            existing_delivery = clean.split(":", 1)[1].strip()

    today_date = datetime.now().date().isoformat()
    next_completed = existing_completed
    next_delivery = existing_delivery
    if status == "Completed":
        next_completed = today_date
    elif status == "Delivered":
        next_delivery = today_date

    kept_lines: list[str] = []
    for raw_line in notes_text.splitlines():
        clean = raw_line.strip()
        if not clean:
            continue
        low = clean.lower()
        if low.startswith("completed date:") or low.startswith("delivery date:"):
            continue
        kept_lines.append(clean)
    prefixed_lines: list[str] = []
    if next_completed:
        prefixed_lines.append(f"Completed date: {next_completed}")
    if next_delivery:
        prefixed_lines.append(f"Delivery date: {next_delivery}")
    updated_notes = "\n".join(prefixed_lines + kept_lines) if (prefixed_lines or kept_lines) else None

    conn.execute(
        "UPDATE measurements SET measure_status = ?, notes = ? WHERE id = ?",
        (status, updated_notes, measurement_id),
    )

    if order_id > 0:
        status_rows = conn.execute(
            """
            SELECT DISTINCT LTRIM(RTRIM(ISNULL(measure_status, '')))
            FROM measurements
            WHERE order_id = ?
            """,
            (order_id,),
        ).fetchall()
        status_set = {
            str(row[0]).strip()
            for row in status_rows
            if str(row[0] or "").strip() in allowed_measure_statuses
        }
        if not status_set:
            derived_order_status = "In-Progress"
        elif status_set == {"Delivered"}:
            derived_order_status = "Delivered"
        elif status_set.issubset({"Completed", "Delivered"}):
            derived_order_status = "Completed"
        else:
            derived_order_status = "In-Progress"

        current_order = conn.execute(
            "SELECT status, completed_at, delivered_at FROM orders WHERE id = ?",
            (order_id,),
        ).fetchone()
        previous_status = (current_order["status"] or "").strip() if current_order else ""
        completed_at = current_order["completed_at"] if current_order else None
        delivered_at = current_order["delivered_at"] if current_order else None
        if derived_order_status in {"Completed", "Delivered"}:
            status_now = now_str()
            completed_at = completed_at or status_now
            delivered_at = delivered_at or status_now
        conn.execute(
            """
            UPDATE orders
            SET status = ?, completed_at = ?, delivered_at = ?
            WHERE id = ?
            """,
            (derived_order_status, completed_at, delivered_at, order_id),
        )
        sync_completed_notification(conn, order_id, previous_status, derived_order_status, completed_at)

    conn.commit()
    conn.close()
    return jsonify({"ok": True})


@app.route("/orders/download")
def orders_download():
    conn = get_db()
    value_keys = [
        "neck", "chest", "waist", "hip", "shoulder",
        "sleeve", "length", "cuff",
        "inseam", "outseam", "thigh",
        "knee", "bottom",
    ]
    def extract_payment_method(notes_text: str | None) -> str:
        for raw in str(notes_text or "").splitlines():
            line = raw.strip()
            if line.lower().startswith("payment method:"):
                return line.split(":", 1)[1].strip() or "-"
        return "-"

    def extract_measurement_details(customer_id: int, order_id: int, created_at: str | None) -> str:
        try:
            ms = fetch_order_measurements(conn, int(customer_id), int(order_id), created_at)
        except Exception:
            return "-"
        chunks: list[str] = []
        for m in ms:
            kind = (m["kind"] or "Item").strip()
            vals: list[str] = []
            for key in value_keys:
                val = m[key] if key in m.keys() else None
                typed = measurement_raw_map(m).get(key)
                if typed or (val is not None and str(val).strip() != ""):
                    vals.append(measurement_value_text(m, key))
            if vals:
                chunks.append(f"{kind}: {', '.join(vals)}")
            else:
                chunks.append(f"{kind}: -")
        return " | ".join(chunks) if chunks else "-"

    def extract_category(order_id: int) -> str:
        rows = conn.execute(
            "SELECT item_type FROM order_items WHERE order_id = ?",
            (order_id,),
        ).fetchall()
        names = []
        for r in rows:
            item = str(r["item_type"] or "").strip()
            if not item:
                continue
            base = item.split("-", 1)[0].strip()
            if base and base.lower() not in [x.lower() for x in names]:
                names.append(base)
        return ", ".join(names) if names else "-"

    rows = conn.execute(
        """
        SELECT orders.*, customers.name, customers.phone,
               (
                   SELECT GROUP_CONCAT(DISTINCT m.assigned_tailor)
                   FROM order_items oi
                   JOIN measurements m ON m.customer_id = orders.customer_id
                   WHERE oi.order_id = orders.id
                     AND m.assigned_tailor IS NOT NULL
                     AND m.assigned_tailor != ''
                     AND m.kind LIKE '%' || oi.item_type || '%'
               ) AS assigned_tailors
        FROM orders
        JOIN customers ON (
            customers.id = orders.customer_id
            OR customers.id = orders.customer_display_id
        )
        ORDER BY orders.created_at DESC
        """
    ).fetchall()

    output = io.StringIO()
    writer = csv.writer(output, delimiter="\t")
    writer.writerow([
        "Order ID",
        "Customer",
        "Phone",
        "Type",
        "Status",
        "Tailor",
        "Total",
        "Delivery Date",
        "Order Date",
        "Measurement Details",
        "Order Status",
        "Payment Summary",
        "Payment Method",
        "Order Type",
        "Category",
    ])
    for row in rows:
        total_amount = float(row["total_amount"] or 0)
        advance_amount = float(row["advance_amount"] or 0)
        paid_amount = float(row["paid_amount"] or 0)
        balance_amount = max(total_amount - advance_amount - paid_amount, 0)
        measurement_details = extract_measurement_details(
            int(row["customer_id"]),
            int(row["id"]),
            row["created_at"] if "created_at" in row.keys() else None,
        )
        payment_summary = (
            f"Total: {total_amount:.2f}, "
            f"Advance: {advance_amount:.2f}, "
            f"Paid: {paid_amount:.2f}, "
            f"Balance: {balance_amount:.2f}"
        )
        writer.writerow([
            row.get("order_no") or display_order_no(dict(row)),
            row["name"],
            row["phone"],
            row["order_type"] or "-",
            row["status"] or "-",
            row["assigned_tailors"] or row["assigned_tailor"] or "-",
            f"{total_amount:.2f}",
            row["due_date"] or "-",
            row["created_at"] or "-",
            measurement_details,
            row["status"] or "-",
            payment_summary,
            extract_payment_method(row["notes"] if "notes" in row.keys() else None),
            row["order_type"] or "-",
            extract_category(int(row["id"])),
        ])
    conn.close()

    filename = f"order_list_{datetime.now().strftime('%Y%m%d')}.xls"
    response = Response(output.getvalue(), mimetype="application/vnd.ms-excel")
    response.headers["Content-Disposition"] = f"attachment; filename={filename}"
    return response


# @app.route("/orders/new", methods=["GET", "POST"])
# def order_new():
#     conn = get_db()
#     tailors = conn.execute("SELECT * FROM tailors ORDER BY team, name").fetchall()
#     categories = conn.execute(
#         "SELECT * FROM categories ORDER BY name"
#     ).fetchall()
#     subcategories = conn.execute(
#         "SELECT * FROM subcategories ORDER BY name"
#     ).fetchall()
#     measurement_fields = conn.execute(
#         "SELECT * FROM measurement_fields ORDER BY subcategory_id, sort_order, field_label"
#     ).fetchall()
#     requirement_icons = conn.execute(
#         "SELECT * FROM requirement_icons ORDER BY name"
#     ).fetchall()
#     inventory = conn.execute(
#         """
#         SELECT inventory.id, inventory.inventory_code, inventory.name, inventory.qty, inventory.uom_id,
#                uoms.name AS uom_name
#         FROM inventory
#         LEFT JOIN uoms ON uoms.id = inventory.uom_id
#         ORDER BY inventory.name ASC
#         """
#     ).fetchall()
#     uoms = conn.execute("SELECT * FROM uoms ORDER BY name").fetchall()
#     next_customer_display_id = conn.execute(
#         "SELECT COALESCE(MAX(customer_display_id), 100) + 1 FROM orders"
#     ).fetchone()[0]
#     next_order_id = conn.execute(
#         "SELECT COALESCE(MAX(id), 0) + 1 FROM orders"
#     ).fetchone()[0]
#     now_dt = datetime.now()
#     today_date = now_dt.strftime("%Y-%m-%d %H:%M")
#     base_date = now_dt.date()
#     worker_days = int(get_setting("worker_delivery_days", "0") or 0)
#     delivery_days = int(get_setting("delivery_days", "0") or 0)
#     worker_default = (base_date + timedelta(days=worker_days)).isoformat() if worker_days else ""
#     delivery_default = (base_date + timedelta(days=delivery_days)).isoformat() if delivery_days else ""
#     field_map = {}
#     for row in measurement_fields:
#         field_map.setdefault(str(row["subcategory_id"]), []).append(
#             {"key": row["field_key"], "label": row["field_label"]}
#         )
#     conn.close()

#     prefill_name = request.args.get("name", "").strip()
#     prefill_phone = request.args.get("phone", "").strip()
#     prefill_address = request.args.get("address", "").strip()
#     prefill_customer_id = request.args.get("customer_id", "").strip()
#     if prefill_customer_id.isdigit():
#         conn = get_db()
#         row = conn.execute(
#             "SELECT id, name, phone, address FROM customers WHERE id = ?",
#             (int(prefill_customer_id),),
#         ).fetchone()
#         conn.close()
#         if row:
#             prefill_name = row["name"] or prefill_name
#             prefill_phone = row["phone"] or prefill_phone
#             prefill_address = row["address"] or prefill_address
#             prefill_customer_id = str(row["id"])
#     display_customer_id = int(next_customer_display_id)

#     if request.method == "POST":
#         name = request.form.get("name", "").strip()
#         phone = request.form.get("phone", "").strip()
#         notes = request.form.get("customer_notes", "").strip()
#         address = request.form.get("address", "").strip()
#         material_source = request.form.get("material_source", "customer").strip().lower()
#         if not name or not phone:
#             return render_template(
#                 "order_new.html",
#                 tailors=tailors,
#                 categories=categories,
#                 subcategories=subcategories,
#                 measurement_fields=measurement_fields,
#                 measurement_field_map=field_map,
#                 requirement_icons=requirement_icons,
#                 inventory=inventory,
#                 uoms=uoms,
#                 next_order_id=next_order_id,
#                 display_customer_id=display_customer_id,
#                 today_date=today_date,
#                 worker_default=worker_default,
#                 delivery_default=delivery_default,
#                 error="Customer name and phone are required.",
#                 prefill_name=name,
#                 prefill_phone=phone,
#                 prefill_address=address,
#             )

#         customer_id = upsert_customer(name, phone, notes, address)
#         category_ids = request.form.getlist("measure_category_id")
#         subcategory_ids = request.form.getlist("measure_subcategory_id")
#         qty_values = request.form.getlist("measure_qty")
#         label_values = request.form.getlist("measure_label")
#         tailor_values = request.form.getlist("measure_assigned_tailor")
#         note_values = request.form.getlist("measure_notes")
#         known_fields = {
#             "neck",
#             "chest",
#             "waist",
#             "hip",
#             "shoulder",
#             "sleeve",
#             "length",
#             "cuff",
#             "inseam",
#             "outseam",
#             "thigh",
#             "knee",
#             "bottom",
#             "notes",
#         }
#         field_keys = [row["field_key"] for row in measurement_fields]
#         label_map = {row["field_key"]: row["field_label"] for row in measurement_fields}
#         values_by_field = {
#             key: request.form.getlist(f"measure_{key}") for key in field_keys
#         }

#         map_conn = get_db()
#         cat_rows = map_conn.execute("SELECT id, name FROM categories").fetchall()
#         sub_rows = map_conn.execute("SELECT id, name FROM subcategories").fetchall()
#         category_map = {str(row["id"]): row["name"] for row in cat_rows}
#         subcategory_map = {str(row["id"]): row["name"] for row in sub_rows}

#         max_len = max(
#             len(category_ids),
#             len(subcategory_ids),
#             len(qty_values),
#             len(label_values),
#             len(note_values),
#             max((len(items) for items in values_by_field.values()), default=0),
#         )
#         order_item_rows = []
#         for idx in range(max_len):
#             category_id = category_ids[idx].strip() if idx < len(category_ids) else ""
#             if not category_id:
#                 continue
#             subcategory_id = subcategory_ids[idx].strip() if idx < len(subcategory_ids) else ""
#             category_name = category_map.get(category_id, "Category")
#             subcategory_name = subcategory_map.get(subcategory_id, "")
#             kind = f"{category_name} - {subcategory_name}" if subcategory_name else category_name
#             qty_raw = qty_values[idx].strip() if idx < len(qty_values) and qty_values[idx] else ""
#             if qty_raw.isdigit():
#                 qty_value = max(int(qty_raw), 1)
#             else:
#                 qty_value = 1

#             payload = {}
#             extra_lines = []
#             for field_key in field_keys:
#                 items = values_by_field.get(field_key, [])
#                 value = items[idx].strip() if idx < len(items) and items[idx] else ""
#                 if not value:
#                     continue
#                 if field_key in known_fields:
#                     payload[field_key] = value
#                 else:
#                     label = label_map.get(field_key, field_key)
#                     extra_lines.append(f"{label}: {value}")

#             base_note = note_values[idx].strip() if idx < len(note_values) and note_values[idx] else ""
#             if extra_lines:
#                 extra_text = "\n".join(extra_lines)
#                 base_note = f"{base_note}\n{extra_text}".strip() if base_note else extra_text
#             if base_note:
#                 payload["notes"] = base_note

#             tailor_name = tailor_values[idx].strip() if idx < len(tailor_values) and tailor_values[idx] else ""
#             if tailor_name:
#                 payload["assigned_tailor"] = tailor_name

#             label = label_values[idx].strip() if idx < len(label_values) and label_values[idx] else ""
#             if label:
#                 notes = payload.get("notes") or ""
#                 label_note = f"Label: {label}"
#                 payload["notes"] = f"{label_note}\n{notes}".strip()

#             create_measurement(customer_id, kind, payload, map_conn)
#             order_item_rows.append((kind, qty_value))

#         map_conn.commit()
#         map_conn.close()

#         due_date = request.form.get("due_date", "").strip() or None
#         priority = "Normal"
#         status = request.form.get("status", "In-Progress")
#         assigned_tailor = request.form.get("assigned_tailor", "").strip() or None
#         order_notes = request.form.get("order_notes", "").strip() or None
#         worker_delivery_date = request.form.get("worker_delivery_date", "").strip()
#         extra_date_lines = []
#         if worker_delivery_date:
#             extra_date_lines.append(f"Worker delivery date: {worker_delivery_date}")
#         if extra_date_lines:
#             date_text = "\n".join(extra_date_lines)
#             order_notes = f"{order_notes}\n{date_text}".strip() if order_notes else date_text
#         requirements = [r.strip() for r in request.form.getlist("requirements") if r.strip()]
#         if requirements:
#             req_text = "Requirements: " + ", ".join(requirements)
#             order_notes = f"{req_text}\n{order_notes}" if order_notes else req_text
#         advance_amount = request.form.get("advance_amount", "").strip()
#         total_amount = request.form.get("total_amount", "").strip()
#         advance_value = float(advance_amount) if advance_amount else None
#         total_value = float(total_amount) if total_amount else None
#         if not total_value or total_value <= 0:
#             return render_template(
#                 "order_new.html",
#                 tailors=tailors,
#                 categories=categories,
#                 subcategories=subcategories,
#                 measurement_fields=measurement_fields,
#                 measurement_field_map=field_map,
#                 requirement_icons=requirement_icons,
#                 inventory=inventory,
#                 uoms=uoms,
#                 next_order_id=next_order_id,
#                 display_customer_id=display_customer_id,
#                 today_date=today_date,
#                 worker_default=worker_default,
#                 delivery_default=delivery_default,
#                 error="Total cost must be greater than 0.",
#                 prefill_name=name,
#                 prefill_phone=phone,
#                 prefill_address=address,
#             )

#         conn = get_db()
#         cur = conn.cursor()
#         cur.execute(
#             """
#             INSERT INTO orders (
#                 customer_id, customer_display_id, due_date, status, priority,
#                 assigned_team, assigned_tailor, notes,
#                 advance_amount, total_amount, order_type, order_material_source,
#                 inventory_applied, created_at
#             )
#             VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
#             """,
#             (
#                 customer_id,
#                 display_customer_id,
#                 due_date,
#                 status,
#                 priority,
#                 None,
#                 assigned_tailor,
#                 order_notes,
#                 advance_value,
#                 total_value,
#                 "Tailoring",
#                 "inventory" if material_source == "inventory" else "customer",
#                 1 if material_source == "inventory" else 0,
#                 now_str(),
#             ),
#         )
#         order_id = cur.lastrowid

#         for item_type, qty_value in order_item_rows:
#             cur.execute(
#                 "INSERT INTO order_items (order_id, item_type, qty, notes) VALUES (?, ?, ?, ?)",
#                 (order_id, item_type, qty_value, None),
#             )

#         if material_source == "inventory":
#             item_ids = request.form.getlist("material_item_id")
#             qty_values = request.form.getlist("material_qty")
#             price_values = request.form.getlist("material_price")
#             inv_rows = cur.execute(
#                 """
#                 SELECT inventory.id, inventory.name, inventory.qty, inventory.uom_id
#                 FROM inventory
#                 """
#             ).fetchall()
#             inv_map = {str(row["id"]): row for row in inv_rows}
#             had_item = False
#             for item_id, qty_raw, price_raw in zip(item_ids, qty_values, price_values, strict=False):
#                 if not item_id or item_id not in inv_map:
#                     continue
#                 try:
#                     qty = float(qty_raw)
#                     line_total = float(price_raw)
#                 except (TypeError, ValueError):
#                     continue
#                 if qty <= 0 or line_total < 0:
#                     continue
#                 inv_row = inv_map[item_id]
#                 unit_price = line_total / qty if qty else 0
#                 cur.execute(
#                     """
#                     INSERT INTO order_material_items
#                         (order_id, inventory_id, uom_id, qty, unit_price, line_total)
#                     VALUES (?, ?, ?, ?, ?, ?)
#                     """,
#                     (order_id, int(item_id), inv_row["uom_id"], qty, unit_price, line_total),
#                 )
#                 new_qty = max(float(inv_row["qty"] or 0) - qty, 0)
#                 cur.execute(
#                     "UPDATE inventory SET qty = ?, updated_at = ? WHERE id = ?",
#                     (new_qty, now_str(), int(item_id)),
#                 )
#                 had_item = True
#             if not had_item:
#                 conn.rollback()
#                 conn.close()
#                 return render_template(
#                     "order_new.html",
#                     tailors=tailors,
#                     categories=categories,
#                     subcategories=subcategories,
#                     measurement_fields=measurement_fields,
#                     measurement_field_map=field_map,
#                     requirement_icons=requirement_icons,
#                     inventory=inventory,
#                     uoms=uoms,
#                     next_order_id=next_order_id,
#                     display_customer_id=display_customer_id,
#                     today_date=today_date,
#                     worker_default=worker_default,
#                     delivery_default=delivery_default,
#                     error="Select at least one inventory item when using inventory materials.",
#                     prefill_name=name,
#                     prefill_phone=phone,
#                 )

#         files = request.files.getlist("order_images")
#         labels = request.form.getlist("image_labels")
#         item_types = request.form.getlist("image_item_types")
#         seen = set()
#         for i, file in enumerate(files):
#             if not file or not file.filename:
#                 continue
#             key = (file.filename, file.content_length)
#             if key in seen:
#                 continue
#             seen.add(key)
#             filename = f"{uuid.uuid4().hex}_{secure_filename(file.filename)}"
#             filepath = os.path.join(app.config["UPLOAD_FOLDER"], filename)
#             file.save(filepath)
#             label = labels[i] if i < len(labels) else ""
#             item_type = item_types[i] if i < len(item_types) else ""
#             cur.execute(
#                 "INSERT INTO order_images (order_id, filename, label, item_type) VALUES (?, ?, ?, ?)",
#                 (order_id, filename, label, item_type or None),
#             )

#         conn.commit()
#         conn.close()
#         return redirect(url_for("order_detail", order_id=order_id))

#     return render_template(
#         "order_new.html",
#         tailors=tailors,
#         categories=categories,
#         subcategories=subcategories,
#         measurement_fields=measurement_fields,
#         measurement_field_map=field_map,
#         requirement_icons=requirement_icons,
#         inventory=inventory,
#         uoms=uoms,
#         next_order_id=next_order_id,
#         display_customer_id=display_customer_id,
#         today_date=today_date,
#         worker_default=worker_default,
#         delivery_default=delivery_default,
#         prefill_name=prefill_name,
#         prefill_phone=prefill_phone,
#         prefill_address=prefill_address,
#     )

# @app.route("/orders/new", methods=["GET", "POST"])
# def order_new():
#     conn = get_db()
#     reseed_identity_if_empty(conn, "customers", seed=0)
#     tailors = conn.execute("SELECT * FROM tailors ORDER BY team, name").fetchall()
#     categories = conn.execute(
#         "SELECT * FROM categories ORDER BY sort_order, name"
#     ).fetchall()
#     subcategories = conn.execute(
#         "SELECT * FROM subcategories ORDER BY name"
#     ).fetchall()
#     measurement_fields = conn.execute(
#         "SELECT * FROM measurement_fields ORDER BY subcategory_id, sort_order, field_label"
#     ).fetchall()
#     requirement_icons = conn.execute(
#         "SELECT * FROM requirement_icons ORDER BY sort_order, name"
#     ).fetchall()
#     inventory = conn.execute(
#         """
#         SELECT inventory.id, inventory.inventory_code, inventory.name, inventory.qty,
#                inventory.selling_price, inventory.uom_id, uoms.name AS uom_name
#         FROM inventory
#         LEFT JOIN uoms ON uoms.id = inventory.uom_id
#         ORDER BY inventory.name ASC
#         """
#     ).fetchall()
#     uoms = conn.execute("SELECT * FROM uoms ORDER BY name").fetchall()
#     next_customer_display_id = conn.execute(
#         "SELECT COALESCE(MAX(id), 0) + 1 FROM customers"
#     ).fetchone()[0]
#     next_order_id = conn.execute(
#         "SELECT COALESCE(MAX(id), 0) + 1 FROM orders"
#     ).fetchone()[0]
#     next_order_code = generate_order_no(conn, "Tailoring")
#     now_dt = datetime.now()
#     order_date_offset_days = int(get_setting("order_date_offset_days", "0") or 0)
#     if order_date_offset_days:
#         now_dt = now_dt + timedelta(days=order_date_offset_days)
#     today_date = now_dt.strftime("%Y-%m-%d %H:%M")
#     base_date = now_dt.date()
#     worker_days = int(get_setting("worker_delivery_days", "0") or 0)
#     delivery_days = int(get_setting("delivery_days", "0") or 0)
#     worker_default = (base_date + timedelta(days=worker_days)).isoformat() if worker_days else ""
#     delivery_default = (base_date + timedelta(days=delivery_days)).isoformat() if delivery_days else ""
#     field_map = {}
#     for row in measurement_fields:
#         field_map.setdefault(str(row["subcategory_id"]), []).append(
#             {"key": row["field_key"], "label": row["field_label"]}
#         )
#     conn.close()

#     prefill_name = request.args.get("name", "").strip()
#     prefill_phone = request.args.get("phone", "").strip()
#     prefill_address = request.args.get("address", "").strip()
#     prefill_customer_id = request.args.get("customer_id", "").strip()
#     if prefill_customer_id.isdigit():
#         conn = get_db()
#         row = conn.execute(
#             "SELECT id, name, phone, address FROM customers WHERE id = ?",
#             (int(prefill_customer_id),),
#         ).fetchone()
#         conn.close()
#         if row:
#             prefill_name = row["name"] or prefill_name
#             prefill_phone = row["phone"] or prefill_phone
#             prefill_address = row["address"] or prefill_address
#             prefill_customer_id = str(row["id"])
#     display_customer_id = int(next_customer_display_id)

#     if request.method == "POST":
#         name = request.form.get("name", "").strip()
#         phone = request.form.get("phone", "").strip()
#         notes = request.form.get("customer_notes", "").strip()
#         address = request.form.get("address", "").strip()
#         material_source = request.form.get("material_source", "customer").strip().lower()
#         if not name or not phone:
#             return render_template(
#                 "order_new.html",
#                 tailors=tailors,
#                 categories=categories,
#                 subcategories=subcategories,
#                 measurement_fields=measurement_fields,
#                 measurement_field_map=field_map,
#                 requirement_icons=requirement_icons,
#                 inventory=inventory,
#                 uoms=uoms,
#                 next_order_id=next_order_id,
#                 next_order_code=next_order_code,
#                 display_customer_id=display_customer_id,
#                 today_date=today_date,
#                 worker_default=worker_default,
#                 delivery_default=delivery_default,
#                 error="Customer name and phone are required.",
#                 prefill_name=name,
#                 prefill_phone=phone,
#                 prefill_address=address,
#             )
#         if not is_valid_phone(phone):
#             return render_template(
#                 "order_new.html",
#                 tailors=tailors,
#                 categories=categories,
#                 subcategories=subcategories,
#                 measurement_fields=measurement_fields,
#                 measurement_field_map=field_map,
#                 requirement_icons=requirement_icons,
#                 inventory=inventory,
#                 uoms=uoms,
#                 next_order_id=next_order_id,
#                 next_order_code=next_order_code,
#                 display_customer_id=display_customer_id,
#                 today_date=today_date,
#                 worker_default=worker_default,
#                 delivery_default=delivery_default,
#                 error="Phone number can contain only digits and leading +.",
#                 prefill_name=name,
#                 prefill_phone=phone,
#                 prefill_address=address,
#             )
#         # Always resolve customer by phone first; reuse existing ID when matched.
#         customer_id = upsert_customer(name, phone, notes, address)

#         category_ids = request.form.getlist("measure_category_id")
#         subcategory_ids = request.form.getlist("measure_subcategory_id")
#         qty_values = request.form.getlist("measure_qty")
#         label_values = request.form.getlist("measure_label")
#         tailor_values = request.form.getlist("measure_assigned_tailor")
#         note_values = request.form.getlist("measure_notes")
#         requirement_values = request.form.getlist("measure_requirements")
#         known_fields = {
#             "neck",
#             "chest",
#             "waist",
#             "hip",
#             "shoulder",
#             "sleeve",
#             "length",
#             "cuff",
#             "inseam",
#             "outseam",
#             "thigh",
#             "knee",
#             "bottom",
#             "notes",
#         }
#         field_keys = [row["field_key"] for row in measurement_fields]
#         label_map = {row["field_key"]: row["field_label"] for row in measurement_fields}
#         subcategory_field_keys: dict[str, list[str]] = {}
#         for row in measurement_fields:
#             sub_key = str(row["subcategory_id"])
#             subcategory_field_keys.setdefault(sub_key, []).append(row["field_key"])
#         values_by_field = {
#             key: request.form.getlist(f"measure_{key}") for key in field_keys
#         }

#         map_conn = get_db()
#         cat_rows = map_conn.execute("SELECT id, name FROM categories").fetchall()
#         sub_rows = map_conn.execute("SELECT id, name FROM subcategories").fetchall()
#         category_map = {str(row["id"]): row["name"] for row in cat_rows}
#         subcategory_map = {str(row["id"]): row["name"] for row in sub_rows}

#         max_len = max(
#             len(category_ids),
#             len(subcategory_ids),
#             len(qty_values),
#             len(label_values),
#             len(tailor_values),
#             len(note_values),
#             len(requirement_values),
#             max((len(items) for items in values_by_field.values()), default=0),
#         )
#         pending_measurements: list[tuple[str, int, dict[str, str]]] = []
#         row_error = None
#         for idx in range(max_len):
#             category_id = category_ids[idx].strip() if idx < len(category_ids) else ""
#             subcategory_id = subcategory_ids[idx].strip() if idx < len(subcategory_ids) else ""
#             qty_raw = qty_values[idx].strip() if idx < len(qty_values) and qty_values[idx] else ""
#             note_raw = note_values[idx].strip() if idx < len(note_values) and note_values[idx] else ""
#             req_text_raw = requirement_values[idx].strip() if idx < len(requirement_values) and requirement_values[idx] else ""
#             tailor_name = tailor_values[idx].strip() if idx < len(tailor_values) and tailor_values[idx] else ""

#             has_measure_field_value = False
#             for items in values_by_field.values():
#                 if idx < len(items) and str(items[idx] or "").strip():
#                     has_measure_field_value = True
#                     break

#             has_row_input = any(
#                 [
#                     category_id,
#                     subcategory_id,
#                     note_raw,
#                     req_text_raw,
#                     tailor_name,
#                     has_measure_field_value,
#                     qty_raw and qty_raw != "1",
#                 ]
#             )
#             if not has_row_input:
#                 continue
#             if not category_id or not subcategory_id:
#                 row_error = (
#                     f"Measurement row {idx + 1} is incomplete. "
#                     "Select both Category and Sub category."
#                 )
#                 break

#             category_name = category_map.get(category_id, "Category")
#             subcategory_name = subcategory_map.get(subcategory_id, "")
#             kind = f"{category_name} - {subcategory_name}" if subcategory_name else category_name
#             if qty_raw.isdigit():
#                 qty_value = max(int(qty_raw), 1)
#             else:
#                 qty_value = 1

#             payload = {}
#             extra_lines = []
#             active_field_keys = subcategory_field_keys.get(subcategory_id, field_keys)
#             for field_key in active_field_keys:
#                 items = values_by_field.get(field_key, [])
#                 value = items[idx].strip() if idx < len(items) and items[idx] else ""
#                 if not value:
#                     continue
#                 if field_key in known_fields:
#                     payload[field_key] = value
#                 else:
#                     label = label_map.get(field_key, field_key)
#                     extra_lines.append(f"{label}: {value}")

#             base_note = note_raw
#             if req_text_raw:
#                 req_line = f"Requirements: {req_text_raw}"
#                 base_note = f"{req_line}\n{base_note}".strip() if base_note else req_line
#             if extra_lines:
#                 extra_text = "\n".join(extra_lines)
#                 base_note = f"{base_note}\n{extra_text}".strip() if base_note else extra_text
#             if base_note:
#                 payload["notes"] = base_note

#             if tailor_name:
#                 payload["assigned_tailor"] = tailor_name

#             label = label_values[idx].strip() if idx < len(label_values) and label_values[idx] else ""
#             if label:
#                 notes = payload.get("notes") or ""
#                 label_note = f"Label: {label}"
#                 payload["notes"] = f"{label_note}\n{notes}".strip()

#             pending_measurements.append((kind, qty_value, payload))

#         if row_error:
#             map_conn.close()
#             return render_template(
#                 "order_new.html",
#                 tailors=tailors,
#                 categories=categories,
#                 subcategories=subcategories,
#                 measurement_fields=measurement_fields,
#                 measurement_field_map=field_map,
#                 requirement_icons=requirement_icons,
#                 inventory=inventory,
#                 uoms=uoms,
#                 next_order_id=next_order_id,
#                 next_order_code=next_order_code,
#                 display_customer_id=display_customer_id,
#                 today_date=today_date,
#                 worker_default=worker_default,
#                 delivery_default=delivery_default,
#                 error=row_error,
#                 prefill_name=name,
#                 prefill_phone=phone,
#                 prefill_address=address,
#             )

#         if not pending_measurements:
#             map_conn.close()
#             return render_template(
#                 "order_new.html",
#                 tailors=tailors,
#                 categories=categories,
#                 subcategories=subcategories,
#                 measurement_fields=measurement_fields,
#                 measurement_field_map=field_map,
#                 requirement_icons=requirement_icons,
#                 inventory=inventory,
#                 uoms=uoms,
#                 next_order_id=next_order_id,
#                 next_order_code=next_order_code,
#                 display_customer_id=display_customer_id,
#                 today_date=today_date,
#                 worker_default=worker_default,
#                 delivery_default=delivery_default,
#                 error="Add at least one measurement row with Category and Sub category.",
#                 prefill_name=name,
#                 prefill_phone=phone,
#                 prefill_address=address,
#         )

#         map_conn.close()

#         due_date = request.form.get("due_date", "").strip() or None
#         priority = "Normal"
#         status = request.form.get("status", "In-Progress")
#         assigned_tailor = request.form.get("assigned_tailor", "").strip() or None
#         order_notes = request.form.get("order_notes", "").strip() or None
#         worker_delivery_date = request.form.get("worker_delivery_date", "").strip()
#         extra_date_lines = []
#         if worker_delivery_date:
#             extra_date_lines.append(f"Worker delivery date: {worker_delivery_date}")
#         if extra_date_lines:
#             date_text = "\n".join(extra_date_lines)
#             order_notes = f"{order_notes}\n{date_text}".strip() if order_notes else date_text
#         payment_method = request.form.get("payment_method", "Cash").strip()
#         allowed_payment_methods = {"Cash", "GPay", "Card"}
#         if payment_method not in allowed_payment_methods:
#             payment_method = "Cash"
#         payment_text = f"Payment method: {payment_method}"
#         order_notes = f"{payment_text}\n{order_notes}" if order_notes else payment_text
#         advance_amount = request.form.get("advance_amount", "").strip()
#         total_amount = request.form.get("total_amount", "").strip()
#         advance_value = float(advance_amount) if advance_amount else None
#         total_value = float(total_amount) if total_amount else None
#         if not total_value or total_value <= 0:
#             return render_template(
#                 "order_new.html",
#                 tailors=tailors,
#                 categories=categories,
#                 subcategories=subcategories,
#                 measurement_fields=measurement_fields,
#                 measurement_field_map=field_map,
#                 requirement_icons=requirement_icons,
#                 inventory=inventory,
#                 uoms=uoms,
#                 next_order_id=next_order_id,
#                 next_order_code=next_order_code,
#                 display_customer_id=display_customer_id,
#                 today_date=today_date,
#                 worker_default=worker_default,
#                 delivery_default=delivery_default,
#                 error="Total cost must be greater than 0.",
#                 prefill_name=name,
#                 prefill_phone=phone,
#                 prefill_address=address,
#             )

#         order_customer_display_id = customer_display_id(customer_id)
#         conn = get_db()
#         cur = conn.cursor()
#         order_no = generate_order_no(conn, "Tailoring")
#         cur.execute(
#             """
#             INSERT INTO orders (
#                 customer_id, customer_display_id, order_no, due_date, status, priority,
#                 assigned_team, assigned_tailor, notes,
#                 advance_amount, total_amount, order_type, order_material_source,
#                 inventory_applied, created_at
#             )
#             VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
#             """,
#             (
#                 customer_id,
#                 order_customer_display_id,
#                 order_no,
#                 due_date,
#                 status,
#                 priority,
#                 None,
#                 assigned_tailor,
#                 order_notes,
#                 advance_value,
#                 total_value,
#                 "Tailoring",
#                 "inventory" if material_source == "inventory" else "customer",
#                 1 if material_source == "inventory" else 0,
#                 now_str(),
#             ),
#         )
#         order_id = cur.lastrowid
#         if order_id is None:
#             conn.rollback()
#             conn.close()
#             return render_template(
#                 "order_new.html",
#                 tailors=tailors,
#                 categories=categories,
#                 subcategories=subcategories,
#                 measurement_fields=measurement_fields,
#                 measurement_field_map=field_map,
#                 requirement_icons=requirement_icons,
#                 inventory=inventory,
#                 uoms=uoms,
#                 next_order_id=next_order_id,
#                 next_order_code=next_order_code,
#                 display_customer_id=display_customer_id,
#                 today_date=today_date,
#                 worker_default=worker_default,
#                 delivery_default=delivery_default,
#                 error="Unable to save order. Please try again.",
#                 prefill_name=name,
#                 prefill_phone=phone,
#                 prefill_address=address,
#             )

#         for item_type, qty_value, payload in pending_measurements:
#             create_measurement(
#                 customer_id,
#                 item_type,
#                 payload,
#                 allow_empty=True,
#                 order_id=int(order_id),
#                 conn=conn,
#             )
#             cur.execute(
#                 "INSERT INTO order_items (order_id, item_type, qty, notes) VALUES (?, ?, ?, ?)",
#                 (order_id, item_type, qty_value, None),
#             )

#         if material_source == "inventory":
#             item_ids = request.form.getlist("material_item_id")
#             qty_values = request.form.getlist("material_qty")
#             price_values = request.form.getlist("material_price")
#             inv_rows = cur.execute(
#                 """
#                 SELECT inventory.id, inventory.name, inventory.qty, inventory.uom_id
#                 FROM inventory
#                 """
#             ).fetchall()
#             inv_map = {str(row["id"]): row for row in inv_rows}
#             had_item = False
#             for item_id, qty_raw, price_raw in zip(item_ids, qty_values, price_values, strict=False):
#                 if not item_id or item_id not in inv_map:
#                     continue
#                 try:
#                     qty = float(qty_raw)
#                     line_total = float(price_raw)
#                 except (TypeError, ValueError):
#                     continue
#                 if qty <= 0:
#                     continue
#                 inv_row = inv_map[item_id]
#                 cur.execute(
#                     """
#                     INSERT INTO order_material_items
#                         (order_id, inventory_id, uom_id, qty, unit_price, line_total)
#                     VALUES (?, ?, ?, ?, ?, ?)
#                     """,
#                     (
#                         order_id,
#                         int(item_id),
#                         inv_row["uom_id"],
#                         qty,
#                         line_total / qty if qty else 0,
#                         line_total,
#                     ),
#                 )
#                 new_qty = max(float(inv_row["qty"] or 0) - qty, 0)
#                 cur.execute(
#                     "UPDATE inventory SET qty = ?, updated_at = ? WHERE id = ?",
#                     (new_qty, now_str(), int(item_id)),
#                 )
#                 had_item = True
#             if not had_item:
#                 conn.rollback()
#                 conn.close()
#                 return render_template(
#                     "order_new.html",
#                     tailors=tailors,
#                     categories=categories,
#                     subcategories=subcategories,
#                     measurement_fields=measurement_fields,
#                     measurement_field_map=field_map,
#                     requirement_icons=requirement_icons,
#                     inventory=inventory,
#                     uoms=uoms,
#                     next_order_id=next_order_id,
#                     next_order_code=next_order_code,
#                     display_customer_id=display_customer_id,
#                     today_date=today_date,
#                     worker_default=worker_default,
#                     delivery_default=delivery_default,
#                     error="Add at least one valid inventory material row.",
#                     prefill_name=name,
#                     prefill_phone=phone,
#                     prefill_address=address,
#                 )

#         files = request.files.getlist("order_images")
#         image_item_types = request.form.getlist("image_item_types")
#         image_labels = request.form.getlist("image_labels")
#         for idx, file in enumerate(files):
#             if not file or not file.filename:
#                 continue
#             filename = f"{uuid.uuid4().hex}_{secure_filename(file.filename)}"
#             file.save(os.path.join(app.config["UPLOAD_FOLDER"], filename))
#             item_type = image_item_types[idx].strip() if idx < len(image_item_types) else ""
#             label = image_labels[idx].strip() if idx < len(image_labels) else ""
#             cur.execute(
#                 "INSERT INTO order_images (order_id, item_type, label, filename) VALUES (?, ?, ?, ?)",
#                 (order_id, item_type or None, label or None, filename),
#             )

#         conn.commit()
#         conn.close()
#         return redirect(url_for("order_detail", order_id=order_id))

#     return render_template(
#         "order_new.html",
#         tailors=tailors,
#         categories=categories,
#         subcategories=subcategories,
#         measurement_fields=measurement_fields,
#         measurement_field_map=field_map,
#         requirement_icons=requirement_icons,
#         inventory=inventory,
#         uoms=uoms,
#         next_order_id=next_order_id,
#         next_order_code=next_order_code,
#         display_customer_id=display_customer_id,
#         today_date=today_date,
#         worker_default=worker_default,
#         delivery_default=delivery_default,
#         prefill_name=prefill_name,
#         prefill_phone=prefill_phone,
#         prefill_address=prefill_address,
#         prefill_customer_id=prefill_customer_id,
#     )


@app.route("/orders/new", methods=["GET", "POST"])
def order_new():
    conn = get_db()
    reseed_identity_if_empty(conn, "customers", seed=0)
    tailors = conn.execute(
        "SELECT * FROM tailors WHERE workspace = 'showroom' ORDER BY team, name"
    ).fetchall()
    categories = conn.execute(
        "SELECT * FROM categories ORDER BY sort_order, name"
    ).fetchall()
    subcategories = conn.execute(
        "SELECT * FROM subcategories ORDER BY name"
    ).fetchall()
    measurement_fields = conn.execute(
        "SELECT * FROM measurement_fields ORDER BY subcategory_id, sort_order, field_label"
    ).fetchall()
    requirement_icons = conn.execute(
        "SELECT id, name, category_id, filename FROM requirement_icons ORDER BY sort_order, name"
    ).fetchall()
    inventory = conn.execute(
        """
        SELECT inventory.id, inventory.inventory_code, inventory.name, inventory.qty,
               inventory.selling_price, inventory.uom_id, uoms.name AS uom_name
        FROM inventory
        LEFT JOIN uoms ON uoms.id = inventory.uom_id
        WHERE ISNULL(inventory.is_deleted, 0) = 0
        ORDER BY inventory.name ASC
        """
    ).fetchall()
    uoms = conn.execute("SELECT * FROM uoms ORDER BY name").fetchall()
    cust_ns = conn.execute(
        """
        SELECT
            ISNULL(MIN(id), 0) AS min_id,
            ISNULL(MAX(id), 0) AS max_id,
            ISNULL(MAX(CASE WHEN id < 1000 THEN id END), 0) AS max_small_id
        FROM customers
        """
    ).fetchone()
    min_id_val = int(cust_ns["min_id"] or 0) if cust_ns else 0
    max_id_val = int(cust_ns["max_id"] or 0) if cust_ns else 0
    max_small_id_val = int(cust_ns["max_small_id"] or 0) if cust_ns else 0
    # If the table has both legacy (<1000) and seeded (>=1000) IDs, keep the
    # "next customer" placeholder in the <1000 namespace to avoid showing 1007, 1008, ...
    if min_id_val > 0 and min_id_val < 1000 and max_id_val >= 1000:
        next_customer_display_id = max_small_id_val + 1
    else:
        next_customer_display_id = max_id_val + 1
    next_order_id = conn.execute(
        "SELECT COALESCE(MAX(id), 0) + 1 FROM orders"
    ).fetchone()[0]
    next_invoice_id = generate_invoice_id(conn)
    now_dt = datetime.now()
    order_date_offset_days = int(get_setting("order_date_offset_days", "0") or 0)
    if order_date_offset_days:
        now_dt = now_dt + timedelta(days=order_date_offset_days)
    today_date = now_dt.strftime("%Y-%m-%d %H:%M")
    base_date = now_dt.date()
    worker_days = int(get_setting("worker_delivery_days", "0") or 0)
    delivery_days = int(get_setting("delivery_days", "0") or 0)
    worker_default = (base_date + timedelta(days=worker_days)).isoformat() if worker_days else ""
    delivery_default = (base_date + timedelta(days=delivery_days)).isoformat() if delivery_days else ""
    field_map: dict[str, list[dict[str, str]]] = {}
    for row in measurement_fields:
        sub_key = str(row["subcategory_id"])
        f_key = str(row["field_key"] or "").strip()
        f_label = str(row["field_label"] or "").strip()
        if not f_key:
            continue
        field_map.setdefault(sub_key, []).append({"key": f_key, "label": f_label})
    conn.close()

    prefill_name = request.args.get("name", "").strip()
    prefill_phone = request.args.get("phone", "").strip()
    prefill_address = request.args.get("address", "").strip()
    prefill_customer_id = request.args.get("customer_id", "").strip()
    if prefill_customer_id.isdigit():
        conn = get_db()
        row = conn.execute(
            "SELECT id, name, phone, address FROM customers WHERE id = ?",
            (int(prefill_customer_id),),
        ).fetchone()
        conn.close()
        if row:
            prefill_name = row["name"] or prefill_name
            prefill_phone = row["phone"] or prefill_phone
            prefill_address = row["address"] or prefill_address
            prefill_customer_id = str(row["id"])
    prefill_measurements: list[dict] = []
    source_order_id = request.args.get("source_order_id", "").strip()
    if source_order_id.isdigit():
        source_order_id_int = int(source_order_id)
        conn = get_db()
        source_order = conn.execute(
            """
            SELECT id, customer_id, order_type, created_at
            FROM orders
            WHERE id = ?
            """,
            (source_order_id_int,),
        ).fetchone()
        if source_order and str(source_order["order_type"] or "").strip().lower() == "tailoring":
            source_customer_id = int(source_order["customer_id"] or 0)
            if source_customer_id > 0:
                if not prefill_customer_id:
                    src_customer = conn.execute(
                        "SELECT id, name, phone, address FROM customers WHERE id = ?",
                        (source_customer_id,),
                    ).fetchone()
                    if src_customer:
                        prefill_customer_id = str(src_customer["id"])
                        prefill_name = src_customer["name"] or prefill_name
                        prefill_phone = src_customer["phone"] or prefill_phone
                        prefill_address = src_customer["address"] or prefill_address
                if prefill_customer_id and int(prefill_customer_id) == source_customer_id:
                    source_measurements = fetch_order_measurements(
                        conn,
                        source_customer_id,
                        source_order_id_int,
                        source_order["created_at"],
                    )
                    source_items = conn.execute(
                        "SELECT item_type, qty, unit_price, line_total FROM order_items WHERE order_id = ?",
                        (source_order_id_int,),
                    ).fetchall()
                    kind_qty_map: dict[str, int] = {}
                    kind_amount_map: dict[str, float] = {}
                    for item in source_items:
                        key = str(item["item_type"] or "").strip().lower()
                        if not key:
                            continue
                        if key in kind_qty_map:
                            continue
                        try:
                            kind_qty_map[key] = max(int(item["qty"] or 1), 1)
                        except Exception:
                            kind_qty_map[key] = 1
                        try:
                            line_total = float(item["line_total"] or 0)
                        except Exception:
                            line_total = 0.0
                        try:
                            unit_price = float(item["unit_price"] or 0)
                        except Exception:
                            unit_price = 0.0
                        if unit_price <= 0 and line_total > 0 and kind_qty_map[key] > 0:
                            unit_price = line_total / kind_qty_map[key]
                        kind_amount_map[key] = round(max(unit_price, 0.0), 2)

                    category_name_to_id = {
                        str(row["name"] or "").strip().lower(): int(row["id"])
                        for row in categories
                        if row["name"]
                    }
                    sub_by_cat_name: dict[tuple[str, str], int] = {}
                    for row in subcategories:
                        sub_name = str(row["name"] or "").strip().lower()
                        cat_id = int(row["category_id"]) if row["category_id"] is not None else 0
                        cat_name = ""
                        for cat_row in categories:
                            if int(cat_row["id"]) == cat_id:
                                cat_name = str(cat_row["name"] or "").strip().lower()
                                break
                        if cat_name and sub_name:
                            sub_by_cat_name[(cat_name, sub_name)] = int(row["id"])

                    fields_by_sub: dict[int, list[tuple[str, str]]] = {}
                    for row in measurement_fields:
                        sub_id = int(row["subcategory_id"]) if row["subcategory_id"] is not None else 0
                        if sub_id <= 0:
                            continue
                        f_key = str(row["field_key"] or "").strip()
                        f_label = str(row["field_label"] or "").strip()
                        if not f_key:
                            continue
                        fields_by_sub.setdefault(sub_id, []).append((f_key, f_label))

                    ignore_note_labels = {
                        "label",
                        "requirements",
                        "requirement",
                        "payment method",
                        "worker delivery date",
                        "completed date",
                        "delivery date",
                    }
                    numeric_keys = [
                        "neck",
                        "chest",
                        "waist",
                        "hip",
                        "shoulder",
                        "sleeve",
                        "length",
                        "cuff",
                        "inseam",
                        "outseam",
                        "thigh",
                        "knee",
                        "bottom",
                    ]

                    for row in source_measurements:
                        kind_text = str(row["kind"] or "").strip()
                        if not kind_text:
                            continue
                        if "-" in kind_text:
                            cat_name_raw, sub_name_raw = kind_text.split("-", 1)
                            cat_name = cat_name_raw.strip()
                            sub_name = sub_name_raw.strip()
                        else:
                            cat_name = kind_text.strip()
                            sub_name = ""
                        cat_id = category_name_to_id.get(cat_name.lower(), 0)
                        sub_id = sub_by_cat_name.get((cat_name.lower(), sub_name.lower()), 0) if sub_name else 0
                        if cat_id <= 0 or sub_id <= 0:
                            continue

                        completed_date = ""
                        delivery_date = ""
                        requirement_values: list[str] = []
                        note_lines: list[str] = []
                        note_pairs: list[tuple[str, str]] = []
                        notes_text = str(row["notes"] or "")
                        for raw_line in notes_text.splitlines():
                            clean = raw_line.strip()
                            if not clean:
                                continue
                            low = clean.lower()
                            if low.startswith("completed date:"):
                                completed_date = clean.split(":", 1)[1].strip()
                                continue
                            if low.startswith("delivery date:"):
                                delivery_date = clean.split(":", 1)[1].strip()
                                continue
                            if low.startswith("requirements:") or low.startswith("requirement:"):
                                req_raw = clean.split(":", 1)[1].strip() if ":" in clean else ""
                                for token in re.split(r"[,;|]", req_raw):
                                    req_name = token.strip()
                                    if req_name and req_name.lower() not in {x.lower() for x in requirement_values}:
                                        requirement_values.append(req_name)
                                continue
                            if ":" in clean:
                                p_label, p_value = clean.split(":", 1)
                                p_label = p_label.strip()
                                p_value = p_value.strip()
                                if not p_value:
                                    note_lines.append(clean)
                                    continue
                                if p_label.lower() in ignore_note_labels:
                                    if p_label.lower() not in {"label"}:
                                        note_lines.append(clean)
                                    continue
                                note_pairs.append((p_label, p_value))
                                continue
                            note_lines.append(clean)

                        field_values: dict[str, str] = {}
                        for key in numeric_keys:
                            clean_value = measurement_value_text(row, key)
                            if clean_value:
                                field_values[key] = clean_value

                        sub_fields = fields_by_sub.get(sub_id, [])
                        for pair_label, pair_value in note_pairs:
                            pair_label_lower = pair_label.lower()
                            matched_key = ""
                            for field_key, field_label in sub_fields:
                                if pair_label_lower == str(field_key or "").strip().lower():
                                    matched_key = field_key
                                    break
                                if pair_label_lower == str(field_label or "").strip().lower():
                                    matched_key = field_key
                                    break
                            if matched_key:
                                field_values[matched_key] = measurement_note_value_text(pair_value)
                            else:
                                note_lines.append(f"{pair_label}: {pair_value}")

                        customer_part = str(customer_display_id(source_customer_id))
                        prefill_measurements.append(
                            {
                                "category_id": cat_id,
                                "subcategory_id": sub_id,
                                "assigned_tailor": str(row["assigned_tailor"] or "").strip(),
                                "qty": kind_qty_map.get(kind_text.lower(), 1),
                                "amount": kind_amount_map.get(kind_text.lower(), 0),
                                "completed_date": completed_date,
                                "delivery_date": delivery_date,
                                "requirements": ", ".join(requirement_values),
                                "notes": "\n".join(note_lines).strip(),
                                "fields": field_values,
                                "order_no": f"{customer_part}/{len(prefill_measurements) + 1}",
                            }
                        )
    preview_conn = get_db()
    try:
        next_order_code = preview_order_no(preview_conn, prefill_customer_id, int(next_customer_display_id))
    finally:
        preview_conn.close()
    display_customer_id = customer_display_id(int(next_customer_display_id))

    if request.method == "POST":
        name = request.form.get("name", "").strip()
        phone = request.form.get("phone", "").strip()
        notes = request.form.get("customer_notes", "").strip()
        address = request.form.get("address", "").strip()
        material_source = request.form.get("material_source", "customer").strip().lower()
        if not name or not phone:
            return render_template(
                "order_new.html",
                tailors=tailors,
                categories=categories,
                subcategories=subcategories,
                measurement_fields=measurement_fields,
                measurement_field_map=field_map,
                requirement_icons=requirement_icons,
                inventory=inventory,
                uoms=uoms,
                next_order_id=next_order_id,
                next_order_code=next_order_code,
                next_invoice_id=next_invoice_id,
                display_customer_id=display_customer_id,
                today_date=today_date,
                worker_default=worker_default,
                delivery_default=delivery_default,
                error="Customer name and phone are required.",
                prefill_name=name,
                prefill_phone=phone,
                prefill_address=address,
            )
        if not is_valid_phone(phone):
            return render_template(
                "order_new.html",
                tailors=tailors,
                categories=categories,
                subcategories=subcategories,
                measurement_fields=measurement_fields,
                measurement_field_map=field_map,
                requirement_icons=requirement_icons,
                inventory=inventory,
                uoms=uoms,
                next_order_id=next_order_id,
                next_order_code=next_order_code,
                next_invoice_id=next_invoice_id,
                display_customer_id=display_customer_id,
                today_date=today_date,
                worker_default=worker_default,
                delivery_default=delivery_default,
                error="Phone number can contain only digits and leading +.",
                prefill_name=name,
                prefill_phone=phone,
                prefill_address=address,
            )
        entered_customer_id = (request.form.get("entered_customer_id") or request.form.get("customer_id") or "").strip()
        conn = get_db()
        cur = conn.cursor()
        customer_id = None
        if entered_customer_id and entered_customer_id.isdigit():
            target_id = int(entered_customer_id)
            existing = cur.execute("SELECT id, name, phone FROM customers WHERE id = ?", (target_id,)).fetchone()
            if not existing and target_id < 1000:
                existing = cur.execute("SELECT id, name, phone FROM customers WHERE id = ?", (target_id + 1000,)).fetchone()
            if existing:
                customer_id = int(existing["id"])
                cur.execute(
                    "UPDATE customers SET name = ?, address = ?, notes = ? WHERE id = ?",
                    (name, address, notes, customer_id),
                )
                cur.execute(
                    "UPDATE customers SET phone = ? WHERE id = ? AND NOT EXISTS (SELECT 1 FROM customers WHERE phone = ? AND id != ?)",
                    (phone, customer_id, phone, customer_id),
                )
                conn.commit()
            else:
                phone_row = cur.execute("SELECT id FROM customers WHERE phone = ?", (phone,)).fetchone()
                if phone_row:
                    customer_id = int(phone_row["id"])
                    cur.execute(
                        "UPDATE customers SET name = ?, address = ?, notes = ? WHERE id = ?",
                        (name, address, notes, customer_id),
                    )
                    conn.commit()
                else:
                    try:
                        cur.execute("SET IDENTITY_INSERT customers ON")
                        cur.execute(
                            """
                            INSERT INTO customers (id, customer_code, name, phone, address, notes, created_at)
                            VALUES (?, ?, ?, ?, ?, ?, GETDATE())
                            """,
                            (target_id, target_id, name, phone, address, notes),
                        )
                        cur.execute("SET IDENTITY_INSERT customers OFF")
                        conn.commit()
                        customer_id = target_id
                    except Exception:
                        try:
                            cur.execute("SET IDENTITY_INSERT customers OFF")
                        except Exception:
                            pass
                        conn.rollback()
                        customer_id = None
        conn.close()

        if not customer_id:
            customer_id = upsert_customer(name, phone, notes, address)

        # After resolving/creating the customer, ensure the page shows the actual
        # customer ID from the customers table.
        display_customer_id = customer_display_id(customer_id)
        preview_conn = get_db()
        try:
            next_order_code = generate_order_no(preview_conn, customer_id)
        finally:
            preview_conn.close()

        # Manual order number override (the field is auto-filled, the user may edit it).
        manual_order_no = None
        if request.form.get("order_no_manual", "0") == "1":
            _raw_manual_no = (request.form.getlist("measure_order_no") or [""])[0]
            manual_order_no, _manual_err = parse_manual_order_no(_raw_manual_no, customer_id)
            if not _manual_err and manual_order_no:
                _chk_conn = get_db()
                try:
                    if order_no_in_use(_chk_conn, manual_order_no):
                        _manual_err = f"Order No {manual_order_no} already exists. Please use a different number."
                finally:
                    _chk_conn.close()
            if _manual_err:
                return render_template(
                    "order_new.html",
                    tailors=tailors,
                    categories=categories,
                    subcategories=subcategories,
                    measurement_fields=measurement_fields,
                    measurement_field_map=field_map,
                    requirement_icons=requirement_icons,
                    inventory=inventory,
                    uoms=uoms,
                    next_order_id=next_order_id,
                    next_order_code=next_order_code,
                    next_invoice_id=next_invoice_id,
                    display_customer_id=display_customer_id,
                    today_date=today_date,
                    worker_default=worker_default,
                    delivery_default=delivery_default,
                    error=_manual_err,
                    prefill_name=name,
                    prefill_phone=phone,
                    prefill_address=address,
                )

        category_ids = request.form.getlist("measure_category_id")
        subcategory_ids = request.form.getlist("measure_subcategory_id")
        qty_values = request.form.getlist("measure_qty")
        amount_values = request.form.getlist("measure_amount")
        label_values = request.form.getlist("measure_label")
        tailor_values = request.form.getlist("measure_assigned_tailor")
        note_values = request.form.getlist("measure_notes")
        requirement_values = request.form.getlist("measure_requirements")
        measure_completed_dates = request.form.getlist("measure_completed_date")
        measure_delivery_dates = request.form.getlist("measure_delivery_date")
        known_fields = {
            "neck",
            "chest",
            "waist",
            "hip",
            "shoulder",
            "sleeve",
            "length",
            "cuff",
            "inseam",
            "outseam",
            "thigh",
            "knee",
            "bottom",
            "notes",
        }
        field_keys = [row["field_key"] for row in measurement_fields]
        label_map = {row["field_key"]: row["field_label"] for row in measurement_fields}
        subcategory_field_keys: dict[str, list[str]] = {}
        for row in measurement_fields:
            sub_key = str(row["subcategory_id"])
            subcategory_field_keys.setdefault(sub_key, []).append(row["field_key"])
        values_by_field = {
            key: request.form.getlist(f"measure_{key}") for key in field_keys
        }

        map_conn = get_db()
        cat_rows = map_conn.execute("SELECT id, name FROM categories").fetchall()
        sub_rows = map_conn.execute("SELECT id, name FROM subcategories").fetchall()
        category_map = {str(row["id"]): row["name"] for row in cat_rows}
        subcategory_map = {str(row["id"]): row["name"] for row in sub_rows}

        max_len = max(
            len(category_ids),
            len(subcategory_ids),
            len(qty_values),
            len(amount_values),
            len(label_values),
            len(tailor_values),
            len(note_values),
            len(requirement_values),
            len(measure_completed_dates),
            len(measure_delivery_dates),
            max((len(items) for items in values_by_field.values()), default=0),
        )
        pending_measurements: list[tuple[str, int, float, float, dict[str, str]]] = []
        row_error = None
        for idx in range(max_len):
            category_id = category_ids[idx].strip() if idx < len(category_ids) else ""
            subcategory_id = subcategory_ids[idx].strip() if idx < len(subcategory_ids) else ""
            qty_raw = qty_values[idx].strip() if idx < len(qty_values) and qty_values[idx] else ""
            amount_raw = amount_values[idx].strip() if idx < len(amount_values) and amount_values[idx] else ""
            note_raw = note_values[idx].strip() if idx < len(note_values) and note_values[idx] else ""
            req_text_raw = requirement_values[idx].strip() if idx < len(requirement_values) and requirement_values[idx] else ""
            completed_date_raw = (
                measure_completed_dates[idx].strip()
                if idx < len(measure_completed_dates) and measure_completed_dates[idx]
                else ""
            )
            delivery_date_raw = (
                measure_delivery_dates[idx].strip()
                if idx < len(measure_delivery_dates) and measure_delivery_dates[idx]
                else ""
            )
            tailor_name = tailor_values[idx].strip() if idx < len(tailor_values) and tailor_values[idx] else ""

            has_measure_field_value = False
            for items in values_by_field.values():
                if idx < len(items) and str(items[idx] or "").strip():
                    has_measure_field_value = True
                    break

            has_row_input = any(
                [
                    category_id,
                    subcategory_id,
                    note_raw,
                    req_text_raw,
                    completed_date_raw,
                    delivery_date_raw,
                    tailor_name,
                    amount_raw,
                    has_measure_field_value,
                    qty_raw and qty_raw != "1",
                ]
            )
            if not has_row_input:
                continue
            if not category_id or not subcategory_id:
                continue

            category_name = category_map.get(category_id, "Category")
            subcategory_name = subcategory_map.get(subcategory_id, "")
            kind = f"{category_name} - {subcategory_name}" if subcategory_name else category_name
            if qty_raw.isdigit():
                qty_value = max(int(qty_raw), 1)
            else:
                qty_value = 1
            try:
                unit_price_value = max(float(amount_raw or 0), 0.0)
            except Exception:
                unit_price_value = 0.0
            line_total_value = round(unit_price_value * qty_value, 2)

            payload = {}
            extra_lines = []
            active_field_keys = subcategory_field_keys.get(subcategory_id, field_keys)
            for field_key in active_field_keys:
                items = values_by_field.get(field_key, [])
                value = items[idx].strip() if idx < len(items) and items[idx] else ""
                if not value:
                    continue
                if field_key in known_fields:
                    payload[field_key] = value
                else:
                    label = label_map.get(field_key, field_key)
                    extra_lines.append(f"{label}: {value}")

            base_note = note_raw
            if req_text_raw:
                req_line = f"Requirements: {req_text_raw}"
                base_note = f"{req_line}\n{base_note}".strip() if base_note else req_line
            if completed_date_raw:
                completed_line = f"Completed date: {completed_date_raw}"
                base_note = f"{completed_line}\n{base_note}".strip() if base_note else completed_line
            if delivery_date_raw:
                delivery_line = f"Delivery date: {delivery_date_raw}"
                base_note = f"{delivery_line}\n{base_note}".strip() if base_note else delivery_line
            if extra_lines:
                extra_text = "\n".join(extra_lines)
                base_note = f"{base_note}\n{extra_text}".strip() if base_note else extra_text
            if base_note:
                payload["notes"] = base_note

            if tailor_name:
                payload["assigned_tailor"] = tailor_name

            label = label_values[idx].strip() if idx < len(label_values) and label_values[idx] else ""
            if label:
                notes = payload.get("notes") or ""
                label_note = f"Label: {label}"
                payload["notes"] = f"{label_note}\n{notes}".strip()

            pending_measurements.append((kind, qty_value, round(unit_price_value, 2), line_total_value, payload))

        if row_error:
            map_conn.close()
            return render_template(
                "order_new.html",
                tailors=tailors,
                categories=categories,
                subcategories=subcategories,
                measurement_fields=measurement_fields,
                measurement_field_map=field_map,
                requirement_icons=requirement_icons,
                inventory=inventory,
                uoms=uoms,
                next_order_id=next_order_id,
                next_order_code=next_order_code,
                next_invoice_id=next_invoice_id,
                display_customer_id=display_customer_id,
                today_date=today_date,
                worker_default=worker_default,
                delivery_default=delivery_default,
                error=row_error,
                prefill_name=name,
                prefill_phone=phone,
                prefill_address=address,
            )

        if False and not pending_measurements:
            map_conn.close()
            return render_template(
                "order_new.html",
                tailors=tailors,
                categories=categories,
                subcategories=subcategories,
                measurement_fields=measurement_fields,
                measurement_field_map=field_map,
                requirement_icons=requirement_icons,
                inventory=inventory,
                uoms=uoms,
                next_order_id=next_order_id,
                next_order_code=next_order_code,
                next_invoice_id=next_invoice_id,
                display_customer_id=display_customer_id,
                today_date=today_date,
                worker_default=worker_default,
                delivery_default=delivery_default,
                error="Add at least one measurement row with Category and Sub category.",
                prefill_name=name,
                prefill_phone=phone,
                prefill_address=address,
        )

        map_conn.close()

        due_date = request.form.get("due_date", "").strip() or None
        priority = "Normal"
        status = request.form.get("status", "In-Progress")
        assigned_tailor = request.form.get("assigned_tailor", "").strip() or None
        order_notes = request.form.get("order_notes", "").strip() or None
        worker_delivery_date = request.form.get("worker_delivery_date", "").strip()
        extra_date_lines = []
        if worker_delivery_date:
            extra_date_lines.append(f"Worker delivery date: {worker_delivery_date}")
        if extra_date_lines:
            date_text = "\n".join(extra_date_lines)
            order_notes = f"{order_notes}\n{date_text}".strip() if order_notes else date_text
        payment_method = request.form.get("payment_method", "Not Paid").strip()
        allowed_payment_methods = {"Not Paid", "Cash", "GPay", "Card"}
        if payment_method not in allowed_payment_methods:
            payment_method = "Not Paid"
        payment_text = f"Payment method: {payment_method}"
        order_notes = f"{payment_text}\n{order_notes}" if order_notes else payment_text
        advance_amount = request.form.get("advance_amount", "").strip()
        total_amount = request.form.get("total_amount", "").strip()
        advance_value = float(advance_amount) if advance_amount else None
        total_value = float(total_amount) if total_amount else None
        if total_value is None or total_value < 0:
            return render_template(
                "order_new.html",
                tailors=tailors,
                categories=categories,
                subcategories=subcategories,
                measurement_fields=measurement_fields,
                measurement_field_map=field_map,
                requirement_icons=requirement_icons,
                inventory=inventory,
                uoms=uoms,
                next_order_id=next_order_id,
                next_order_code=next_order_code,
                next_invoice_id=next_invoice_id,
                display_customer_id=display_customer_id,
                today_date=today_date,
                worker_default=worker_default,
                delivery_default=delivery_default,
                error="Total cost must be greater than 0.",
                prefill_name=name,
                prefill_phone=phone,
                prefill_address=address,
            )
        gst_enabled = is_gst_enabled_for_order_type("Tailoring")
        tax_payload = parse_order_tax_payload(request.form, total_value)
        tax_payload = apply_gst_toggle_to_tax_payload(tax_payload, total_value, gst_enabled)
        discount_amount = parse_order_discount_amount(request.form, tax_payload["taxable_amount"])

        order_customer_display_id = customer_display_id(customer_id)
        created_at_value = normalize_order_datetime(request.form.get("order_date")) or now_str()
        conn = get_db()
        cur = conn.cursor()
        order_type_seq = generate_order_type_seq(conn, "Tailoring")
        order_no = generate_order_no(conn, customer_id)
        if manual_order_no:
            if order_no_in_use(conn, manual_order_no):
                conn.close()
                return render_template(
                    "order_new.html",
                    tailors=tailors,
                    categories=categories,
                    subcategories=subcategories,
                    measurement_fields=measurement_fields,
                    measurement_field_map=field_map,
                    requirement_icons=requirement_icons,
                    inventory=inventory,
                    uoms=uoms,
                    next_order_id=next_order_id,
                    next_order_code=next_order_code,
                    next_invoice_id=next_invoice_id,
                    display_customer_id=display_customer_id,
                    today_date=today_date,
                    worker_default=worker_default,
                    delivery_default=delivery_default,
                    error=f"Order No {manual_order_no} already exists. Please use a different number.",
                    prefill_name=name,
                    prefill_phone=phone,
                    prefill_address=address,
                )
            order_no = manual_order_no
        invoice_id = fmt_id(order_customer_display_id, 6)
        cur.execute(
            """
            INSERT INTO orders (
                customer_id, customer_display_id, order_no, invoice_id, order_type_seq, due_date, status, priority,
                assigned_team, assigned_tailor, notes,
                advance_amount, discount_amount, total_amount, taxable_amount, gst_percent, gst_amount,
                cgst_percent, cgst_amount, sgst_percent, sgst_amount,
                order_type, order_material_source,
                inventory_applied, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                customer_id,
                order_customer_display_id,
                order_no,
                invoice_id,
                order_type_seq,
                due_date,
                status,
                priority,
                None,
                assigned_tailor,
                order_notes,
                advance_value,
                discount_amount,
                total_value,
                tax_payload["taxable_amount"],
                tax_payload["gst_percent"],
                tax_payload["gst_amount"],
                tax_payload["cgst_percent"],
                tax_payload["cgst_amount"],
                tax_payload["sgst_percent"],
                tax_payload["sgst_amount"],
                "Tailoring",
                "inventory" if material_source == "inventory" else "customer",
                1 if material_source == "inventory" else 0,
                created_at_value,
            ),
        )
        order_id = cur.lastrowid
        if order_id is None:
            conn.rollback()
            conn.close()
            return render_template(
                "order_new.html",
                tailors=tailors,
                categories=categories,
                subcategories=subcategories,
                measurement_fields=measurement_fields,
                measurement_field_map=field_map,
                requirement_icons=requirement_icons,
                inventory=inventory,
                uoms=uoms,
                next_order_id=next_order_id,
                next_order_code=next_order_code,
                next_invoice_id=next_invoice_id,
                display_customer_id=display_customer_id,
                today_date=today_date,
                worker_default=worker_default,
                delivery_default=delivery_default,
                error="Unable to save order. Please try again.",
                prefill_name=name,
                prefill_phone=phone,
                prefill_address=address,
            )

        for item_type, qty_value, unit_price_value, line_total_value, payload in pending_measurements:
            create_measurement(
                customer_id,
                item_type,
                payload,
                allow_empty=True,
                order_id=int(order_id),
                conn=conn,
            )
            cur.execute(
                "INSERT INTO order_items (order_id, item_type, qty, unit_price, line_total, notes) VALUES (?, ?, ?, ?, ?, ?)",
                (order_id, item_type, qty_value, unit_price_value, line_total_value, None),
            )

        if material_source == "inventory":
            item_ids = request.form.getlist("material_item_id")
            qty_values = request.form.getlist("material_qty")
            price_values = request.form.getlist("material_price")
            inv_rows = cur.execute(
                """
                SELECT inventory.id, inventory.name, inventory.qty, inventory.uom_id
                FROM inventory
                """
            ).fetchall()
            inv_map = {str(row["id"]): row for row in inv_rows}
            had_item = False
            for item_id, qty_raw, price_raw in zip(item_ids, qty_values, price_values, strict=False):
                if not item_id or item_id not in inv_map:
                    continue
                try:
                    qty = float(qty_raw)
                    line_total = float(price_raw)
                except (TypeError, ValueError):
                    continue
                if qty <= 0:
                    continue
                inv_row = inv_map[item_id]
                cur.execute(
                    """
                    INSERT INTO order_material_items
                        (order_id, inventory_id, uom_id, qty, unit_price, line_total)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        order_id,
                        int(item_id),
                        inv_row["uom_id"],
                        qty,
                        line_total / qty if qty else 0,
                        line_total,
                    ),
                )
                new_qty = max(float(inv_row["qty"] or 0) - qty, 0)
                cur.execute(
                    "UPDATE inventory SET qty = ?, updated_at = ? WHERE id = ?",
                    (new_qty, now_str(), int(item_id)),
                )
                had_item = True
            if not had_item:
                conn.rollback()
                conn.close()
                return render_template(
                    "order_new.html",
                    tailors=tailors,
                    categories=categories,
                    subcategories=subcategories,
                    measurement_fields=measurement_fields,
                    measurement_field_map=field_map,
                    requirement_icons=requirement_icons,
                    inventory=inventory,
                    uoms=uoms,
                    next_order_id=next_order_id,
                    next_order_code=next_order_code,
                    next_invoice_id=next_invoice_id,
                    display_customer_id=display_customer_id,
                    today_date=today_date,
                    worker_default=worker_default,
                    delivery_default=delivery_default,
                    error="Add at least one valid inventory material row.",
                    prefill_name=name,
                    prefill_phone=phone,
                    prefill_address=address,
                )

        files = request.files.getlist("order_images")
        image_item_types = request.form.getlist("image_item_types")
        image_labels = request.form.getlist("image_labels")
        for idx, file in enumerate(files):
            if not file or not file.filename:
                continue
            filename = f"{uuid.uuid4().hex}_{secure_filename(file.filename)}"
            file.save(os.path.join(app.config["UPLOAD_FOLDER"], filename))
            item_type = image_item_types[idx].strip() if idx < len(image_item_types) else ""
            label = image_labels[idx].strip() if idx < len(image_labels) else ""
            cur.execute(
                "INSERT INTO order_images (order_id, item_type, label, filename) VALUES (?, ?, ?, ?)",
                (order_id, item_type or None, label or None, filename),
            )

        customer_images = request.files.getlist("customer_images")
        for customer_file in customer_images:
            if not customer_file or not customer_file.filename:
                continue
            filename = f"{uuid.uuid4().hex}_{secure_filename(customer_file.filename)}"
            customer_file.save(os.path.join(app.config["UPLOAD_FOLDER"], filename))
            cur.execute(
                "INSERT INTO order_images (order_id, item_type, label, filename) VALUES (?, ?, ?, ?)",
                (order_id, "Customer", "Customer", filename),
            )

        conn.commit()
        conn.close()
        return redirect(url_for("order_detail", order_id=order_id, wa="new"))

    return render_template(
        "order_new.html",
        tailors=tailors,
        categories=categories,
        subcategories=subcategories,
        measurement_fields=measurement_fields,
        measurement_field_map=field_map,
        requirement_icons=requirement_icons,
        inventory=inventory,
        uoms=uoms,
        next_order_id=next_order_id,
        next_order_code=next_order_code,
        next_invoice_id=next_invoice_id,
        display_customer_id=display_customer_id,
        today_date=today_date,
        worker_default=worker_default,
        delivery_default=delivery_default,
        prefill_name=prefill_name,
        prefill_phone=prefill_phone,
        prefill_address=prefill_address,
        prefill_customer_id=prefill_customer_id,
        prefill_measurements=prefill_measurements,
    )
    
# @app.route("/orders/new/alteration", methods=["GET", "POST"])
# def order_new_alteration():
#     conn = get_db()
#     reseed_identity_if_empty(conn, "customers", seed=0)
#     next_order_id = conn.execute(
#         "SELECT COALESCE(MAX(id), 0) + 1 FROM orders"
#     ).fetchone()[0]
#     next_order_code = generate_order_no(conn, "Alteration")
#     next_customer_display_id = conn.execute(
#         "SELECT COALESCE(MAX(id), 0) + 1 FROM customers"
#     ).fetchone()[0]
#     now_dt = datetime.now()
#     order_date_offset_days = int(get_setting("order_date_offset_days", "0") or 0)
#     if order_date_offset_days:
#         now_dt = now_dt + timedelta(days=order_date_offset_days)
#     today_date = now_dt.strftime("%Y-%m-%d %H:%M")
#     base_date = now_dt.date()
#     worker_days = int(get_setting("worker_delivery_days", "0") or 0)
#     delivery_days = int(get_setting("delivery_days", "0") or 0)
#     worker_default = (base_date + timedelta(days=worker_days)).isoformat() if worker_days else ""
#     delivery_default = (base_date + timedelta(days=delivery_days)).isoformat() if delivery_days else ""

#     customer_id_param = request.args.get("customer_id", "").strip()
#     prefill_customer_id = None
#     prefill_name = ""
#     prefill_phone = ""
#     prefill_address = ""
#     prefill_notes = ""

#     if customer_id_param.isdigit():
#         prefill_customer_id = int(customer_id_param)
#         row = conn.execute(
#             "SELECT id, name, phone, address, notes FROM customers WHERE id = ?",
#             (prefill_customer_id,),
#         ).fetchone()
#         if row:
#             prefill_name = row["name"]
#             prefill_phone = row["phone"]
#             prefill_address = row["address"]
#             prefill_notes = row["notes"]
#     display_customer_id = int(next_customer_display_id)
#     conn.close()

#     if request.method == "POST":
#         name = request.form.get("name", "").strip()
#         phone = request.form.get("phone", "").strip()
#         notes = request.form.get("customer_notes", "").strip()
#         address = request.form.get("address", "").strip()
#         if not name or not phone:
#             return render_template(
#                 "order_new_alteration.html",
#                 next_order_id=next_order_id,
#                 next_order_code=next_order_code,
#                 display_customer_id=display_customer_id,
#                 today_date=today_date,
#                 worker_default=worker_default,
#                 delivery_default=delivery_default,
#                 prefill_customer_id=prefill_customer_id,
#                 prefill_name=name,
#                 prefill_phone=phone,
#                 prefill_address=address,
#                 prefill_notes=notes,
#                 error="Customer name and phone are required.",
#             )
#         if not is_valid_phone(phone):
#             return render_template(
#                 "order_new_alteration.html",
#                 next_order_id=next_order_id,
#                 next_order_code=next_order_code,
#                 display_customer_id=display_customer_id,
#                 today_date=today_date,
#                 worker_default=worker_default,
#                 delivery_default=delivery_default,
#                 prefill_customer_id=prefill_customer_id,
#                 prefill_name=name,
#                 prefill_phone=phone,
#                 prefill_address=address,
#                 prefill_notes=notes,
#                 error="Phone number can contain only digits and leading +.",
#             )

#         # Always resolve customer by phone first; reuse existing ID when matched.
#         customer_id = upsert_customer(name, phone, notes, address)
#         order_notes = request.form.get("order_notes", "").strip() or None
#         if not order_notes:
#             order_notes = request.form.get("customer_notes", "").strip() or None
#         payment_method = request.form.get("payment_method", "Cash").strip()
#         allowed_payment_methods = {"Cash", "GPay", "Card"}
#         if payment_method not in allowed_payment_methods:
#             payment_method = "Cash"
#         payment_text = f"Payment method: {payment_method}"
#         order_notes = f"{payment_text}\n{order_notes}" if order_notes else payment_text
#         due_date = None
#         advance_amount = request.form.get("advance_amount", "").strip()
#         total_amount = request.form.get("total_amount", "").strip()
#         advance_value = float(advance_amount) if advance_amount else None
#         total_value = float(total_amount) if total_amount else None
#         if not total_value or total_value <= 0:
#             return render_template(
#                 "order_new_alteration.html",
#                 next_order_id=next_order_id,
#                 next_order_code=next_order_code,
#                 display_customer_id=display_customer_id,
#                 today_date=today_date,
#                 worker_default=worker_default,
#                 delivery_default=delivery_default,
#                 prefill_customer_id=prefill_customer_id,
#                 prefill_name=prefill_name,
#                 prefill_phone=prefill_phone,
#                 prefill_address=prefill_address,
#                 prefill_notes=prefill_notes,
#                 error="Total cost must be greater than 0.",
#             )

#         order_customer_display_id = customer_display_id(customer_id)
#         conn = get_db()
#         cur = conn.cursor()
#         order_no = generate_order_no(conn, "Alteration")
#         cur.execute(
#             """
#             INSERT INTO orders (
#                 customer_id, customer_display_id, order_no, due_date, status, priority,
#                 assigned_team, assigned_tailor, notes,
#                 advance_amount, total_amount, order_type, order_material_source,
#                 inventory_applied, created_at
#             )
#             VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
#             """,
#             (
#                 customer_id,
#                 order_customer_display_id,
#                 order_no,
#                 due_date,
#                 "Delivered",
#                 "Normal",
#                 None,
#                 None,
#                 order_notes,
#                 advance_value,
#                 total_value,
#                 "Alteration",
#                 "customer",
#                 0,
#                 now_str(),
#             ),
#         )
#         order_id = cur.lastrowid
#         if order_id is None:
#             conn.rollback()
#             conn.close()
#             return render_template(
#                 "order_new_alteration.html",
#                 next_order_id=next_order_id,
#                 next_order_code=next_order_code,
#                 display_customer_id=display_customer_id,
#                 today_date=today_date,
#                 worker_default=worker_default,
#                 delivery_default=delivery_default,
#                 prefill_customer_id=prefill_customer_id,
#                 prefill_name=prefill_name,
#                 prefill_phone=prefill_phone,
#                 prefill_address=prefill_address,
#                 prefill_notes=prefill_notes,
#                 error="Unable to save order. Please try again.",
#             )
#         conn.commit()
#         conn.close()
#         return redirect(url_for("order_detail", order_id=order_id))

#     return render_template(
#         "order_new_alteration.html",
#         next_order_id=next_order_id,
#         next_order_code=next_order_code,
#         display_customer_id=display_customer_id,
#         today_date=today_date,
#         worker_default=worker_default,
#         delivery_default=delivery_default,
#         prefill_customer_id=prefill_customer_id,
#         prefill_name=prefill_name,
#         prefill_phone=prefill_phone,
#         prefill_address=prefill_address,
#         prefill_notes=prefill_notes,
#     )


@app.route("/orders/new/alteration", methods=["GET", "POST"])
def order_new_alteration():
    conn = get_db()
    reseed_identity_if_empty(conn, "customers", seed=0)
    next_order_id = conn.execute(
        "SELECT COALESCE(MAX(id), 0) + 1 FROM orders"
    ).fetchone()[0]
    cust_ns = conn.execute(
        """
        SELECT
            ISNULL(MIN(id), 0) AS min_id,
            ISNULL(MAX(id), 0) AS max_id,
            ISNULL(MAX(CASE WHEN id < 1000 THEN id END), 0) AS max_small_id
        FROM customers
        """
    ).fetchone()
    min_id_val = int(cust_ns["min_id"] or 0) if cust_ns else 0
    max_id_val = int(cust_ns["max_id"] or 0) if cust_ns else 0
    max_small_id_val = int(cust_ns["max_small_id"] or 0) if cust_ns else 0
    if min_id_val > 0 and min_id_val < 1000 and max_id_val >= 1000:
        next_customer_display_id = max_small_id_val + 1
    else:
        next_customer_display_id = max_id_val + 1
    now_dt = datetime.now()
    order_date_offset_days = int(get_setting("order_date_offset_days", "0") or 0)
    if order_date_offset_days:
        now_dt = now_dt + timedelta(days=order_date_offset_days)
    today_date = now_dt.strftime("%Y-%m-%d %H:%M")
    base_date = now_dt.date()
    worker_days = int(get_setting("worker_delivery_days", "0") or 0)
    delivery_days = int(get_setting("delivery_days", "0") or 0)
    worker_default = (base_date + timedelta(days=worker_days)).isoformat() if worker_days else ""
    delivery_default = (base_date + timedelta(days=delivery_days)).isoformat() if delivery_days else ""

    customer_id_param = request.args.get("customer_id", "").strip()
    prefill_customer_id = None
    prefill_name = ""
    prefill_phone = ""
    prefill_address = ""
    prefill_notes = ""

    if customer_id_param.isdigit():
        prefill_customer_id = int(customer_id_param)
        row = conn.execute(
            "SELECT id, name, phone, address, notes FROM customers WHERE id = ?",
            (prefill_customer_id,),
        ).fetchone()
        if row:
            prefill_name = row["name"]
            prefill_phone = row["phone"]
            prefill_address = row["address"]
            prefill_notes = row["notes"]
    next_order_code = preview_order_no(conn, prefill_customer_id, int(next_customer_display_id))
    display_customer_id = customer_display_id(int(next_customer_display_id))
    conn.close()

    if request.method == "POST":
        name = request.form.get("name", "").strip()
        phone = request.form.get("phone", "").strip()
        notes = request.form.get("customer_notes", "").strip()
        address = request.form.get("address", "").strip()
        if not name or not phone:
            return render_template(
                "order_new_alteration.html",
                next_order_id=next_order_id,
                next_order_code=next_order_code,
                display_customer_id=display_customer_id,
                today_date=today_date,
                worker_default=worker_default,
                delivery_default=delivery_default,
                prefill_customer_id=prefill_customer_id,
                prefill_name=name,
                prefill_phone=phone,
                prefill_address=address,
                prefill_notes=notes,
                error="Customer name and phone are required.",
            )
        if not is_valid_phone(phone):
            return render_template(
                "order_new_alteration.html",
                    next_order_id=next_order_id,
                    next_order_code=next_order_code,
                    display_customer_id=display_customer_id,
                today_date=today_date,
                worker_default=worker_default,
                delivery_default=delivery_default,
                prefill_customer_id=prefill_customer_id,
                prefill_name=name,
                prefill_phone=phone,
                prefill_address=address,
                prefill_notes=notes,
                error="Phone number can contain only digits and leading +.",
            )

        # Always resolve customer by phone first; reuse existing ID when matched.
        customer_id = upsert_customer(name, phone, notes, address)
        order_notes = request.form.get("order_notes", "").strip() or None
        if not order_notes:
            order_notes = request.form.get("customer_notes", "").strip() or None
        payment_method = request.form.get("payment_method", "Not Paid").strip()
        allowed_payment_methods = {"Not Paid", "Cash", "GPay", "Card"}
        if payment_method not in allowed_payment_methods:
            payment_method = "Not Paid"
        payment_text = f"Payment method: {payment_method}"
        order_notes = f"{payment_text}\n{order_notes}" if order_notes else payment_text
        due_date = None
        advance_amount = request.form.get("advance_amount", "").strip()
        total_amount = request.form.get("total_amount", "").strip()
        advance_value = float(advance_amount) if advance_amount else None
        total_value = float(total_amount) if total_amount else None
        if not total_value or total_value <= 0:
            return render_template(
                "order_new_alteration.html",
                next_order_id=next_order_id,
                next_order_code=next_order_code,
                display_customer_id=display_customer_id,
                today_date=today_date,
                worker_default=worker_default,
                delivery_default=delivery_default,
                prefill_customer_id=prefill_customer_id,
                prefill_name=prefill_name,
                prefill_phone=prefill_phone,
                prefill_address=prefill_address,
                prefill_notes=prefill_notes,
                error="Total cost must be greater than 0.",
            )
        gst_enabled = is_gst_enabled_for_order_type("Alteration")
        tax_payload = parse_order_tax_payload(request.form, total_value)
        tax_payload = apply_gst_toggle_to_tax_payload(tax_payload, total_value, gst_enabled)
        discount_amount = parse_order_discount_amount(request.form, tax_payload["taxable_amount"])

        order_customer_display_id = customer_display_id(customer_id)
        created_at_value = normalize_order_datetime(request.form.get("order_date")) or now_str()
        conn = get_db()
        cur = conn.cursor()
        order_type_seq = generate_order_type_seq(conn, "Alteration")
        order_no = generate_order_no(conn, customer_id)
        cur.execute(
            """
            INSERT INTO orders (
                customer_id, customer_display_id, order_no, order_type_seq, due_date, status, priority,
                assigned_team, assigned_tailor, notes,
                advance_amount, discount_amount, total_amount, taxable_amount, gst_percent, gst_amount,
                cgst_percent, cgst_amount, sgst_percent, sgst_amount,
                order_type, order_material_source,
                inventory_applied, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                customer_id,
                order_customer_display_id,
                order_no,
                order_type_seq,
                due_date,
                "Delivered",
                "Normal",
                None,
                None,
                order_notes,
                advance_value,
                discount_amount,
                total_value,
                tax_payload["taxable_amount"],
                tax_payload["gst_percent"],
                tax_payload["gst_amount"],
                tax_payload["cgst_percent"],
                tax_payload["cgst_amount"],
                tax_payload["sgst_percent"],
                tax_payload["sgst_amount"],
                "Alteration",
                "customer",
                0,
                created_at_value,
            ),
        )
        order_id = cur.lastrowid
        if order_id is None:
            conn.rollback()
            conn.close()
            return render_template(
                "order_new_alteration.html",
                next_order_id=next_order_id,
                next_order_code=next_order_code,
                display_customer_id=display_customer_id,
                today_date=today_date,
                worker_default=worker_default,
                delivery_default=delivery_default,
                prefill_customer_id=prefill_customer_id,
                prefill_name=prefill_name,
                prefill_phone=prefill_phone,
                prefill_address=prefill_address,
                prefill_notes=prefill_notes,
                error="Unable to save order. Please try again.",
            )
        conn.commit()
        conn.close()
        return redirect(url_for("order_detail", order_id=order_id, wa="new"))

    return render_template(
        "order_new_alteration.html",
        next_order_id=next_order_id,
        next_order_code=next_order_code,
        display_customer_id=display_customer_id,
        today_date=today_date,
        worker_default=worker_default,
        delivery_default=delivery_default,
        prefill_customer_id=prefill_customer_id,
        prefill_name=prefill_name,
        prefill_phone=prefill_phone,
        prefill_address=prefill_address,
        prefill_notes=prefill_notes,
    )
    
# @app.route("/orders/new/material", methods=["GET", "POST"])
# def order_new_material():
#     conn = get_db()
#     reseed_identity_if_empty(conn, "customers", seed=0)
#     next_order_id = conn.execute(
#         "SELECT COALESCE(MAX(id), 0) + 1 FROM orders"
#     ).fetchone()[0]
#     next_order_code = generate_order_no(conn, "Material")
#     next_customer_display_id = conn.execute(
#         "SELECT COALESCE(MAX(id), 0) + 1 FROM customers"
#     ).fetchone()[0]
#     now_dt = datetime.now()
#     order_date_offset_days = int(get_setting("order_date_offset_days", "0") or 0)
#     if order_date_offset_days:
#         now_dt = now_dt + timedelta(days=order_date_offset_days)
#     today_date = now_dt.strftime("%Y-%m-%d %H:%M")
#     base_date = now_dt.date()
#     worker_days = int(get_setting("worker_delivery_days", "0") or 0)
#     delivery_days = int(get_setting("delivery_days", "0") or 0)
#     worker_default = (base_date + timedelta(days=worker_days)).isoformat() if worker_days else ""
#     delivery_default = (base_date + timedelta(days=delivery_days)).isoformat() if delivery_days else ""
#     inventory = conn.execute(
#         """
#         SELECT inventory.id, inventory.inventory_code, inventory.name, inventory.qty,
#                inventory.selling_price, inventory.uom_id, uoms.name AS uom_name
#         FROM inventory
#         LEFT JOIN uoms ON uoms.id = inventory.uom_id
#         ORDER BY inventory.name ASC
#         """
#     ).fetchall()

#     customer_id_param = request.args.get("customer_id", "").strip()
#     prefill_customer_id = None
#     prefill_name = ""
#     prefill_phone = ""
#     prefill_address = ""
#     prefill_notes = ""

#     if customer_id_param.isdigit():
#         prefill_customer_id = int(customer_id_param)
#         row = conn.execute(
#             "SELECT id, name, phone, address, notes FROM customers WHERE id = ?",
#             (prefill_customer_id,),
#         ).fetchone()
#         if row:
#             prefill_name = row["name"]
#             prefill_phone = row["phone"]
#             prefill_address = row["address"]
#             prefill_notes = row["notes"]
#     display_customer_id = int(next_customer_display_id)
#     conn.close()

#     if request.method == "POST":
#         name = request.form.get("name", "").strip()
#         phone = request.form.get("phone", "").strip()
#         notes = request.form.get("customer_notes", "").strip()
#         address = request.form.get("address", "").strip()
#         if not name or not phone:
#             return render_template(
#                 "order_new_material.html",
#                 next_order_id=next_order_id,
#                 next_order_code=next_order_code,
#                 display_customer_id=display_customer_id,
#                 inventory=inventory,
#                 today_date=today_date,
#                 worker_default=worker_default,
#                 delivery_default=delivery_default,
#                 prefill_customer_id=prefill_customer_id,
#                 prefill_name=name,
#                 prefill_phone=phone,
#                 prefill_address=address,
#                 prefill_notes=notes,
#                 error="Customer name and phone are required.",
#             )
#         if not is_valid_phone(phone):
#             return render_template(
#                 "order_new_material.html",
#                 next_order_id=next_order_id,
#                 next_order_code=next_order_code,
#                 display_customer_id=display_customer_id,
#                 inventory=inventory,
#                 today_date=today_date,
#                 worker_default=worker_default,
#                 delivery_default=delivery_default,
#                 prefill_customer_id=prefill_customer_id,
#                 prefill_name=name,
#                 prefill_phone=phone,
#                 prefill_address=address,
#                 prefill_notes=notes,
#                 error="Phone number can contain only digits and leading +.",
#             )

#         # Always resolve customer by phone first; reuse existing ID when matched.
#         customer_id = upsert_customer(name, phone, notes, address)
#         order_notes = request.form.get("order_notes", "").strip() or None
#         payment_method = request.form.get("payment_method", "Cash").strip()
#         allowed_payment_methods = {"Cash", "GPay", "Card"}
#         if payment_method not in allowed_payment_methods:
#             payment_method = "Cash"
#         payment_text = f"Payment method: {payment_method}"
#         order_notes = f"{payment_text}\n{order_notes}" if order_notes else payment_text
#         due_date = None
#         advance_amount = request.form.get("advance_amount", "").strip()
#         total_amount = request.form.get("total_amount", "").strip()
#         advance_value = float(advance_amount) if advance_amount else None
#         total_value = float(total_amount) if total_amount else None
#         if not total_value or total_value <= 0:
#             return render_template(
#                 "order_new_material.html",
#                 next_order_id=next_order_id,
#                 next_order_code=next_order_code,
#                 display_customer_id=display_customer_id,
#                 inventory=inventory,
#                 today_date=today_date,
#                 worker_default=worker_default,
#                 delivery_default=delivery_default,
#                 prefill_customer_id=prefill_customer_id,
#                 prefill_name=prefill_name,
#                 prefill_phone=prefill_phone,
#                 prefill_address=prefill_address,
#                 prefill_notes=prefill_notes,
#                 error="Total cost must be greater than 0.",
#             )

#         item_ids = request.form.getlist("material_item_id")
#         qty_values = request.form.getlist("material_qty")
#         unit_price_values = request.form.getlist("material_unit_price")

#         order_customer_display_id = customer_display_id(customer_id)
#         conn = get_db()
#         cur = conn.cursor()
#         order_no = generate_order_no(conn, "Material")
#         cur.execute(
#             """
#             INSERT INTO orders (
#                 customer_id, customer_display_id, order_no, due_date, status, priority,
#                 assigned_team, assigned_tailor, notes,
#                 advance_amount, total_amount, order_type, order_material_source,
#                 inventory_applied, created_at
#             )
#             VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
#             """,
#             (
#                 customer_id,
#                 order_customer_display_id,
#                 order_no,
#                 due_date,
#                 "Delivered",
#                 "Normal",
#                 None,
#                 None,
#                 order_notes,
#                 advance_value,
#                 total_value,
#                 "Material",
#                 "inventory",
#                 1,
#                 now_str(),
#             ),
#         )
#         order_id = cur.lastrowid
#         if order_id is None:
#             conn.rollback()
#             conn.close()
#             return render_template(
#                 "order_new_material.html",
#                 next_order_id=next_order_id,
#                 next_order_code=next_order_code,
#                 display_customer_id=display_customer_id,
#                 inventory=inventory,
#                 today_date=today_date,
#                 worker_default=worker_default,
#                 delivery_default=delivery_default,
#                 prefill_customer_id=prefill_customer_id,
#                 prefill_name=prefill_name,
#                 prefill_phone=prefill_phone,
#                 prefill_address=prefill_address,
#                 prefill_notes=prefill_notes,
#                 error="Unable to save order. Please try again.",
#             )

#         inv_rows = cur.execute(
#             """
#             SELECT inventory.id, inventory.name, inventory.qty, inventory.uom_id,
#                    uoms.name AS uom_name
#             FROM inventory
#             LEFT JOIN uoms ON uoms.id = inventory.uom_id
#             """
#         ).fetchall()
#         inv_map = {str(row["id"]): row for row in inv_rows}

#         for item_id, qty_raw, unit_price_raw in zip(item_ids, qty_values, unit_price_values, strict=False):
#             if not item_id or item_id not in inv_map:
#                 continue
#             try:
#                 qty = float(qty_raw)
#                 unit_price = float(unit_price_raw)
#             except (TypeError, ValueError):
#                 continue
#             if qty <= 0 or unit_price < 0:
#                 continue
#             inv_row = inv_map[item_id]
#             line_total = unit_price * qty
#             cur.execute(
#                 """
#                 INSERT INTO order_material_items
#                     (order_id, inventory_id, uom_id, qty, unit_price, line_total)
#                 VALUES (?, ?, ?, ?, ?, ?)
#                 """,
#                 (order_id, int(item_id), inv_row["uom_id"], qty, unit_price, line_total),
#             )
#             new_qty = max(float(inv_row["qty"] or 0) - qty, 0)
#             cur.execute(
#                 "UPDATE inventory SET qty = ?, updated_at = ? WHERE id = ?",
#                 (new_qty, now_str(), int(item_id)),
#             )

#         conn.commit()
#         conn.close()
#         return redirect(url_for("order_detail", order_id=order_id))

#     return render_template(
#         "order_new_material.html",
#         next_order_id=next_order_id,
#         next_order_code=next_order_code,
#         display_customer_id=display_customer_id,
#         inventory=inventory,
#         today_date=today_date,
#         worker_default=worker_default,
#         delivery_default=delivery_default,
#         prefill_customer_id=prefill_customer_id,
#         prefill_name=prefill_name,
#         prefill_phone=prefill_phone,
#         prefill_address=prefill_address,
#         prefill_notes=prefill_notes,
#     )


@app.route("/orders/new/material", methods=["GET", "POST"])
def order_new_material():
    conn = get_db()
    reseed_identity_if_empty(conn, "customers", seed=0)
    next_order_id = conn.execute(
        "SELECT COALESCE(MAX(id), 0) + 1 FROM orders"
    ).fetchone()[0]
    next_material_seq = generate_order_type_seq(conn, "Material")
    next_order_code = f"M{next_material_seq}"
    cust_ns = conn.execute(
        """
        SELECT
            ISNULL(MIN(id), 0) AS min_id,
            ISNULL(MAX(id), 0) AS max_id,
            ISNULL(MAX(CASE WHEN id < 1000 THEN id END), 0) AS max_small_id
        FROM customers
        """
    ).fetchone()
    min_id_val = int(cust_ns["min_id"] or 0) if cust_ns else 0
    max_id_val = int(cust_ns["max_id"] or 0) if cust_ns else 0
    max_small_id_val = int(cust_ns["max_small_id"] or 0) if cust_ns else 0
    if min_id_val > 0 and min_id_val < 1000 and max_id_val >= 1000:
        next_customer_display_id = max_small_id_val + 1
    else:
        next_customer_display_id = max_id_val + 1
    now_dt = datetime.now()
    order_date_offset_days = int(get_setting("order_date_offset_days", "0") or 0)
    if order_date_offset_days:
        now_dt = now_dt + timedelta(days=order_date_offset_days)
    today_date = now_dt.strftime("%Y-%m-%d %H:%M")
    base_date = now_dt.date()
    worker_days = int(get_setting("worker_delivery_days", "0") or 0)
    delivery_days = int(get_setting("delivery_days", "0") or 0)
    worker_default = (base_date + timedelta(days=worker_days)).isoformat() if worker_days else ""
    delivery_default = (base_date + timedelta(days=delivery_days)).isoformat() if delivery_days else ""
    inventory = conn.execute(
        """
        SELECT inventory.id, inventory.inventory_code, inventory.name, inventory.qty,
               inventory.selling_price, inventory.uom_id, uoms.name AS uom_name
        FROM inventory
        LEFT JOIN uoms ON uoms.id = inventory.uom_id
        WHERE ISNULL(inventory.is_deleted, 0) = 0
        ORDER BY inventory.name ASC
        """
    ).fetchall()

    customer_id_param = request.args.get("customer_id", "").strip()
    prefill_customer_id = None
    prefill_name = ""
    prefill_phone = ""
    prefill_address = ""
    prefill_notes = ""

    if customer_id_param.isdigit():
        prefill_customer_id = int(customer_id_param)
        row = conn.execute(
            "SELECT id, name, phone, address, notes FROM customers WHERE id = ?",
            (prefill_customer_id,),
        ).fetchone()
        if row:
            prefill_name = row["name"]
            prefill_phone = row["phone"]
            prefill_address = row["address"]
            prefill_notes = row["notes"]
    display_customer_id = customer_display_id(int(next_customer_display_id))
    conn.close()

    if request.method == "POST":
        name = request.form.get("name", "").strip()
        phone = request.form.get("phone", "").strip()
        notes = request.form.get("customer_notes", "").strip()
        address = request.form.get("address", "").strip()
        if not name:
            return render_template(
                "order_new_material.html",
                next_order_id=next_order_id,
                next_order_code=next_order_code,
                display_customer_id=display_customer_id,
                inventory=inventory,
                today_date=today_date,
                worker_default=worker_default,
                delivery_default=delivery_default,
                prefill_customer_id=prefill_customer_id,
                prefill_name=name,
                prefill_phone=phone,
                prefill_address=address,
                prefill_notes=notes,
                error="Customer name is required.",
            )
        if phone and not is_valid_phone(phone):
            return render_template(
                "order_new_material.html",
                next_order_id=next_order_id,
                next_order_code=next_order_code,
                display_customer_id=display_customer_id,
                inventory=inventory,
                today_date=today_date,
                worker_default=worker_default,
                delivery_default=delivery_default,
                prefill_customer_id=prefill_customer_id,
                prefill_name=name,
                prefill_phone=phone,
                prefill_address=address,
                prefill_notes=notes,
                error="Phone number can contain only digits and leading +.",
            )

        # Always resolve customer by phone first; reuse existing ID when matched.
        customer_id = upsert_customer(name, phone, notes, address)
        order_notes = request.form.get("order_notes", "").strip() or None
        payment_method = request.form.get("payment_method", "Not Paid").strip()
        allowed_payment_methods = {"Not Paid", "Cash", "GPay", "Card"}
        if payment_method not in allowed_payment_methods:
            payment_method = "Not Paid"
        payment_text = f"Payment method: {payment_method}"
        order_notes = f"{payment_text}\n{order_notes}" if order_notes else payment_text
        due_date = None
        advance_amount = request.form.get("advance_amount", "").strip()
        total_amount = request.form.get("total_amount", "").strip()
        advance_value = float(advance_amount) if advance_amount else None
        total_value = float(total_amount) if total_amount else None
        if not total_value or total_value <= 0:
            return render_template(
                "order_new_material.html",
                next_order_id=next_order_id,
                next_order_code=next_order_code,
                display_customer_id=display_customer_id,
                inventory=inventory,
                today_date=today_date,
                worker_default=worker_default,
                delivery_default=delivery_default,
                prefill_customer_id=prefill_customer_id,
                prefill_name=prefill_name,
                prefill_phone=prefill_phone,
                prefill_address=prefill_address,
                prefill_notes=prefill_notes,
                error="Total cost must be greater than 0.",
            )
        gst_enabled = is_gst_enabled_for_order_type("Material")
        tax_payload = parse_order_tax_payload(request.form, total_value)
        tax_payload = apply_gst_toggle_to_tax_payload(tax_payload, total_value, gst_enabled)
        discount_amount = parse_order_discount_amount(request.form, tax_payload["taxable_amount"])

        item_ids = request.form.getlist("material_item_id")
        qty_values = request.form.getlist("material_qty")
        unit_price_values = request.form.getlist("material_unit_price")

        order_customer_display_id = customer_display_id(customer_id)
        created_at_value = normalize_order_datetime(request.form.get("order_date")) or now_str()
        conn = get_db()
        cur = conn.cursor()
        order_type_seq = generate_order_type_seq(conn, "Material")
        order_no = f"M{order_type_seq}"
        cur.execute(
            """
            INSERT INTO orders (
                customer_id, customer_display_id, order_no, order_type_seq, due_date, status, priority,
                assigned_team, assigned_tailor, notes,
                advance_amount, discount_amount, total_amount, taxable_amount, gst_percent, gst_amount,
                cgst_percent, cgst_amount, sgst_percent, sgst_amount,
                order_type, order_material_source,
                inventory_applied, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                customer_id,
                order_customer_display_id,
                order_no,
                order_type_seq,
                due_date,
                "Delivered",
                "Normal",
                None,
                None,
                order_notes,
                advance_value,
                discount_amount,
                total_value,
                tax_payload["taxable_amount"],
                tax_payload["gst_percent"],
                tax_payload["gst_amount"],
                tax_payload["cgst_percent"],
                tax_payload["cgst_amount"],
                tax_payload["sgst_percent"],
                tax_payload["sgst_amount"],
                "Material",
                "inventory",
                1,
                created_at_value,
            ),
        )
        order_id = cur.lastrowid
        if order_id is None:
            conn.rollback()
            conn.close()
            return render_template(
                "order_new_material.html",
                next_order_id=next_order_id,
                next_order_code=next_order_code,
                display_customer_id=display_customer_id,
                inventory=inventory,
                today_date=today_date,
                worker_default=worker_default,
                delivery_default=delivery_default,
                prefill_customer_id=prefill_customer_id,
                prefill_name=prefill_name,
                prefill_phone=prefill_phone,
                prefill_address=prefill_address,
                prefill_notes=prefill_notes,
                error="Unable to save order. Please try again.",
            )

        inv_rows = cur.execute(
            """
            SELECT inventory.id, inventory.name, inventory.qty, inventory.uom_id,
                   uoms.name AS uom_name
            FROM inventory
            LEFT JOIN uoms ON uoms.id = inventory.uom_id
            """
        ).fetchall()
        inv_map = {str(row["id"]): row for row in inv_rows}

        for item_id, qty_raw, unit_price_raw in zip(item_ids, qty_values, unit_price_values, strict=False):
            if not item_id or item_id not in inv_map:
                continue
            try:
                qty = float(qty_raw)
                unit_price = float(unit_price_raw)
            except (TypeError, ValueError):
                continue
            if qty <= 0 or unit_price < 0:
                continue
            inv_row = inv_map[item_id]
            line_total = unit_price * qty
            cur.execute(
                """
                INSERT INTO order_material_items
                    (order_id, inventory_id, uom_id, qty, unit_price, line_total)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (order_id, int(item_id), inv_row["uom_id"], qty, unit_price, line_total),
            )
            new_qty = max(float(inv_row["qty"] or 0) - qty, 0)
            cur.execute(
                "UPDATE inventory SET qty = ?, updated_at = ? WHERE id = ?",
                (new_qty, now_str(), int(item_id)),
            )

        conn.commit()
        conn.close()
        return redirect(url_for("order_detail", order_id=order_id, wa="new"))

    return render_template(
        "order_new_material.html",
        next_order_id=next_order_id,
        next_order_code=next_order_code,
        display_customer_id=display_customer_id,
        inventory=inventory,
        today_date=today_date,
        worker_default=worker_default,
        delivery_default=delivery_default,
        prefill_customer_id=prefill_customer_id,
        prefill_name=prefill_name,
        prefill_phone=prefill_phone,
        prefill_address=prefill_address,
        prefill_notes=prefill_notes,
    )

@app.route("/expense")
def expense_dashboard():
    filter_type = request.args.get("type", "all")  # all | expense | salary
    workspace = selected_workspace()
    conn = get_db()

    total_expense = conn.execute(
        "SELECT COALESCE(SUM(amount), 0) FROM expenses WHERE workspace = ?",
        (workspace,),
    ).fetchone()[0]

    base_query = """
        SELECT e.id,
               e.expense_no,
               e.expense_name,
               e.paid_to,
               e.amount,
               e.created_at,
               s.staff_no,
               s.shift_no,
               s.salary_amount
        FROM expenses e
        LEFT JOIN salaries s ON s.expense_id = e.id
        WHERE e.workspace = ?
    """
    params = [workspace]

    if filter_type == "salary":
        base_query += " AND s.id IS NOT NULL"
    elif filter_type == "expense":
        base_query += " AND s.id IS NULL"

    base_query += " ORDER BY e.created_at DESC"

    expenses = conn.execute(base_query, tuple(params)).fetchall()
    salary_employees = []
    attendance_month = ""
    if filter_type == "salary":
        employee_rows = conn.execute(
            """
            SELECT id, tailor_code, name, role, staff_type, initial_salary
            FROM tailors
            WHERE workspace = ?
            ORDER BY name
            """,
            (workspace,),
        ).fetchall()
        month_start, next_month_start = current_month_bounds()
        attendance_summary = workspace_attendance_summary(
            conn, workspace, month_start, next_month_start
        )
        salary_employees = enrich_staff_rows(employee_rows, attendance_summary)
        for employee in salary_employees:
            attendance = attendance_summary.get(int(employee["id"]), {})
            employee["present_days"] = int(attendance.get("present_days") or 0)
            employee["marked_days"] = int(attendance.get("marked_days") or 0)
        attendance_month = month_start.strftime("%B %Y")
    conn.close()

    return render_template(
        "expense_dashboard.html",
        total_expense=total_expense,
        expenses=expenses,
        salary_employees=salary_employees,
        attendance_month=attendance_month,
        filter_type=filter_type,
        expense_workspace=workspace,
        expense_workspace_label=workspace_display_name(workspace),
    )


@app.route("/settings", methods=["GET", "POST"])
def settings():
    if not session.get("is_super_admin"):
        return render_template("workspace_settings.html")

    active_tab = request.args.get("tab", "data-settings").strip() or "data-settings"
    status = request.args.get("status", "").strip()
    valid_tabs = {
        "data-settings", "billing-message", "gst-settings", "printer-settings", "login-settings",
        "branding", "whatsapp-settings",
    }
    if active_tab not in valid_tabs:
        active_tab = "data-settings"

    if request.method == "POST":
        if request.form.get("action") == "date_settings":
            set_setting("worker_delivery_days", request.form.get("worker_days", "0"))
            set_setting("delivery_days", request.form.get("delivery_days", "0"))
            set_setting("order_date_offset_days", request.form.get("order_date_offset_days", "0"))
            return redirect(url_for("settings", tab="data-settings", status="date_saved"))
        elif request.form.get("action") == "sms_settings":
            set_setting("sms_order_content", request.form.get("sms_order_content", "").strip())
            posted_company_name = request.form.get("company_name")
            if posted_company_name is None:
                company_name = get_setting("company_name", get_setting("branch_name", "")).strip()
            else:
                company_name = posted_company_name.strip()
            address_line1 = request.form.get("address_line1", "").strip()
            address_line2 = request.form.get("address_line2", "").strip()
            address_line3 = request.form.get("address_line3", "").strip()
            address_name = ", ".join([line for line in [address_line1, address_line2, address_line3] if line])
            company_phone = request.form.get("company_phone", "").strip()
            posted_print_logo_path = request.form.get("print_logo_path")
            print_logo_path = (
                get_setting("print_logo_path", "Premier-Logo.png").strip()
                if posted_print_logo_path is None
                else posted_print_logo_path.strip()
            )
            set_setting("company_name", company_name)
            if company_name:
                set_setting("branch_name", company_name)
            set_setting("address_line1", address_line1)
            set_setting("address_line2", address_line2)
            set_setting("address_line3", address_line3)
            set_setting("address_name", address_name)
            set_setting("company_phone", company_phone)
            set_setting("print_logo_path", print_logo_path)
            return redirect(url_for("settings", tab="billing-message", status="sms_saved"))
        elif request.form.get("action") == "whatsapp_settings":
            set_setting("wa_enabled", "1" if request.form.get("wa_enabled") == "1" else "0")
            country = "".join(ch for ch in request.form.get("wa_country_code", "91") if ch.isdigit()) or "91"
            set_setting("wa_country_code", country)
            set_setting("wa_msg_new", request.form.get("wa_msg_new", "").strip())
            set_setting("wa_msg_completed", request.form.get("wa_msg_completed", "").strip())
            set_setting("wa_msg_delivered", request.form.get("wa_msg_delivered", "").strip())
            return redirect(url_for("settings", tab="whatsapp-settings", status="wa_saved"))
        elif request.form.get("action") == "gst_settings":
            gst_no = request.form.get("gst_no", "").strip()
            gst_value_mode = request.form.get("gst_value_mode", "percent").strip().lower()
            if gst_value_mode not in {"percent", "amount"}:
                gst_value_mode = "percent"
            default_gst_percent = request.form.get("default_gst_percent", "0").strip()
            default_gst_amount = request.form.get("default_gst_amount", "0").strip()
            gst_enable_tailoring = "1" if request.form.get("gst_enable_tailoring") == "1" else "0"
            gst_enable_alteration = "1" if request.form.get("gst_enable_alteration") == "1" else "0"
            gst_enable_material = "1" if request.form.get("gst_enable_material") == "1" else "0"
            set_setting("gst_no", gst_no)
            set_setting("gst_value_mode", gst_value_mode)
            set_setting("default_gst_percent", default_gst_percent)
            set_setting("default_gst_amount", default_gst_amount)
            set_setting("gst_enable_tailoring", gst_enable_tailoring)
            set_setting("gst_enable_alteration", gst_enable_alteration)
            set_setting("gst_enable_material", gst_enable_material)
            return redirect(url_for("settings", tab="gst-settings", status="gst_saved"))
        elif request.form.get("action") == "printer_settings":
            default_printer_name = request.form.get("default_printer_name", "").strip()
            auto_print_on_click = "1" if request.form.get("auto_print_on_click") == "1" else "0"
            set_setting("default_printer_name", default_printer_name)
            set_setting("auto_print_on_click", auto_print_on_click)
            return redirect(url_for("settings", tab="printer-settings", status="printer_saved"))
        elif request.form.get("action") == "login_settings":
            current_username = get_setting("login_username", "admin").strip() or "admin"
            current_password = get_setting("login_password", "123")
            posted_username = (request.form.get("login_username") or "").strip()
            current_password_input = request.form.get("current_password") or ""
            new_password = request.form.get("new_password") or ""
            confirm_password = request.form.get("confirm_password") or ""

            if not posted_username:
                return redirect(url_for("settings", tab="login-settings", status="login_username_required"))
            if current_password_input != current_password:
                return redirect(url_for("settings", tab="login-settings", status="login_current_password_invalid"))
            if not new_password:
                return redirect(url_for("settings", tab="login-settings", status="login_new_password_required"))
            if new_password != confirm_password:
                return redirect(url_for("settings", tab="login-settings", status="login_password_mismatch"))

            set_setting("login_username", posted_username)
            set_setting("login_password", new_password)

            if session.get("is_authenticated"):
                session["username"] = posted_username

            if current_username != posted_username:
                return redirect(url_for("settings", tab="login-settings", status="login_saved_username_changed"))
            return redirect(url_for("settings", tab="login-settings", status="login_saved"))
        elif request.form.get("action") == "branding_settings":
            tab_name = "branding"
            fields = {
                "login_storefront_image": "OIL3.jpg",
                "login_background_image": "loginbg.jpg",
                "login_logo_image": "loginlogo4.jpeg",
                "login_accent_image": "nool.png",
                "dashboard_sidebar_logo": "width_550.webp",
                "dashboard_header_logo": "premier5.png",
                "dashboard_company_name": "iLogic Tech",
                "browser_tab_name": "iLogic Tech",
                "browser_tab_icon": "Premier2.png",
                "print_logo_path": "Premier-Logo.png",
            }
            for key, fallback in fields.items():
                if key.endswith("_image") or key.endswith("_logo") or key.endswith("_icon") or key == "print_logo_path":
                    upload = request.files.get(key)
                    if upload and upload.filename:
                        clean_name = secure_filename(upload.filename)
                        extension = os.path.splitext(clean_name)[1].lower()
                        if extension not in {".png", ".jpg", ".jpeg", ".webp", ".gif", ".ico", ".svg"}:
                            return redirect(url_for("settings", tab=tab_name, status="branding_invalid_image"))
                        filename = f"{uuid.uuid4().hex}_{clean_name}"
                        upload.save(os.path.join(app.config["BRANDING_UPLOAD_FOLDER"], filename))
                        set_setting(key, f"uploads/branding/{filename}")
                    elif key in request.form:
                        set_setting(key, (request.form.get(key) or fallback).strip() or fallback)
                else:
                    set_setting(key, (request.form.get(key) or fallback).strip() or fallback)
            return redirect(url_for("settings", tab=tab_name, status="branding_saved"))
        return redirect(url_for("settings", tab=active_tab))

    default_sms_order_content = "Thank you for your order. We appreciate your trust."
    address_lines = get_company_address_lines()
    address_line1 = address_lines[0] if len(address_lines) > 0 else ""
    address_line2 = address_lines[1] if len(address_lines) > 1 else ""
    address_line3 = address_lines[2] if len(address_lines) > 2 else ""
    status_messages = {
        "date_saved": "Data settings updated.",
        "sms_saved": "Thank you message settings updated.",
        "wa_saved": "WhatsApp message settings updated.",
        "gst_saved": "GST settings updated.",
        "printer_saved": "Printer settings updated.",
        "login_saved": "Login credentials updated.",
        "login_saved_username_changed": "Login credentials updated. Use the new username next time you sign in.",
        "login_username_required": "Username is required.",
        "login_current_password_invalid": "Current password is incorrect.",
        "login_new_password_required": "New password is required.",
        "login_password_mismatch": "New password and confirm password do not match.",
        "branding_saved": "Branding settings updated.",
        "branding_invalid_image": "Please upload a PNG, JPG, WEBP, GIF, ICO, or SVG image.",
    }

    return render_template(
        "settings.html",
        active_tab=active_tab,
        status_message=status_messages.get(status, ""),
        worker_days=get_setting("worker_delivery_days", "0"),
        delivery_days=get_setting("delivery_days", "0"),
        order_date_offset_days=get_setting("order_date_offset_days", "0"),
        sms_order_content=get_setting("sms_order_content", default_sms_order_content),
        wa_enabled=get_setting("wa_enabled", "1") == "1",
        wa_country_code=get_setting("wa_country_code", "91"),
        wa_msg_new=WA_DEFAULT_MESSAGES["new"],
        wa_msg_completed=WA_DEFAULT_MESSAGES["completed"],
        wa_msg_delivered=WA_DEFAULT_MESSAGES["delivered"],
        billing_footer_text=get_setting("billing_footer_text", ""),
        company_name=get_setting("company_name", get_setting("branch_name", "")),
        company_phone=get_setting("company_phone", ""),
        gst_no=get_setting("gst_no", ""),
        print_logo_path=get_setting("print_logo_path", "Premier-Logo.png"),
        gst_value_mode=get_setting("gst_value_mode", "percent"),
        default_gst_percent=get_setting("default_gst_percent", "0"),
        default_gst_amount=get_setting("default_gst_amount", "0"),
        gst_enable_tailoring=get_setting("gst_enable_tailoring", "1") == "1",
        gst_enable_alteration=get_setting("gst_enable_alteration", "0") == "1",
        gst_enable_material=get_setting("gst_enable_material", "0") == "1",
        address_name=", ".join([line for line in address_lines if line]),
        address_line1=address_line1,
        address_line2=address_line2,
        address_line3=address_line3,
        default_printer_name=get_setting("default_printer_name", ""),
        auto_print_on_click=get_setting("auto_print_on_click", "0") == "1",
        installed_printers=get_installed_printer_names(),
        login_username=get_setting("login_username", "admin"),
        login_storefront_image=get_setting("login_storefront_image", "OIL3.jpg"),
        login_background_image=get_setting("login_background_image", "loginbg.jpg"),
        login_logo_image=get_setting("login_logo_image", "loginlogo4.jpeg"),
        login_accent_image=get_setting("login_accent_image", "nool.png"),
        dashboard_sidebar_logo=get_setting("dashboard_sidebar_logo", "width_550.webp"),
        dashboard_header_logo=get_setting("dashboard_header_logo", "premier5.png"),
        dashboard_company_name=get_setting("dashboard_company_name", "iLogic Tech"),
        browser_tab_name=get_setting("browser_tab_name", "iLogic Tech"),
        browser_tab_icon=get_setting("browser_tab_icon", "Premier2.png"),
    )
    
    
@app.route("/orders/<int:order_id>/edit", methods=["GET", "POST"])
def order_edit(order_id):
    conn = get_db()

    order = conn.execute(
        "SELECT * FROM orders WHERE id = ?", (order_id,)
    ).fetchone()
    if not order:
        conn.close()
        return redirect(url_for("orders"))

    customer = conn.execute(
        "SELECT * FROM customers WHERE id = ?", (order["customer_id"],)
    ).fetchone()

    order_items = conn.execute(
        "SELECT * FROM order_items WHERE order_id = ?", (order_id,)
    ).fetchall()

    measurements = conn.execute(
        "SELECT * FROM measurements WHERE customer_id = ?", (customer["id"],)
    ).fetchall()

    images = conn.execute(
        "SELECT * FROM order_images WHERE order_id = ?", (order_id,)
    ).fetchall()

    images_by_item = {}
    for img in images:
        images_by_item.setdefault(img["item_type"], []).append(img)

    # ---------------- POST : UPDATE ONLY ----------------
    if request.method == "POST":

        status = request.form.get("order_status")
        due_date = request.form.get("due_date") or None
        advance_amount = request.form.get("advance_amount") or 0
        paid_amount = request.form.get("paid_amount") or 0

        # Manual order number fix (only when it was actually changed).
        new_order_no = None
        if "order_no" in request.form:
            raw_edit_no = request.form.get("order_no", "").strip()
            current_no = str(order["order_no"] or "").strip().replace("\\", "/")
            if raw_edit_no and raw_edit_no.replace("\\", "/") != current_no:
                parsed_no, edit_no_err = parse_manual_order_no(
                    raw_edit_no, order["customer_id"], order["order_type"]
                )
                if not edit_no_err and parsed_no != current_no:
                    if order_no_in_use(conn, parsed_no, exclude_order_id=order_id):
                        edit_no_err = f"Order No {parsed_no} already exists. Please use a different number."
                if edit_no_err:
                    conn.close()
                    return render_template(
                        "order_edit.html",
                        order=order,
                        customer=customer,
                        order_items=order_items,
                        measurements=measurements,
                        images_by_item=images_by_item,
                        error=edit_no_err,
                        order_no_input=raw_edit_no,
                    )
                if parsed_no != current_no:
                    new_order_no = parsed_no
            elif not raw_edit_no:
                conn.close()
                return render_template(
                    "order_edit.html",
                    order=order,
                    customer=customer,
                    order_items=order_items,
                    measurements=measurements,
                    images_by_item=images_by_item,
                    error="Order No cannot be empty.",
                    order_no_input=raw_edit_no,
                )

        # 1ï¸âƒ£ UPDATE ORDER TABLE
        conn.execute(
            """
            UPDATE orders
            SET status = ?, due_date = ?, advance_amount = ?, paid_amount = ?
            WHERE id = ?
            """,
            (status, due_date, advance_amount, paid_amount, order_id),
        )
        if new_order_no:
            conn.execute(
                "UPDATE orders SET order_no = ? WHERE id = ?",
                (new_order_no, order_id),
            )
        # 2ï¸âƒ£ UPDATE ORDER ITEMS (THIS IS WHAT YOU ASKED)
        item_ids = request.form.getlist("item_id[]")
        item_qtys = request.form.getlist("item_qty[]")

        for iid, qty in zip(item_ids, item_qtys):
            conn.execute(
                """
                UPDATE order_items
                SET qty = ?,
                    line_total = CASE
                        WHEN unit_price IS NULL THEN line_total
                        ELSE CAST(? AS DECIMAL(10,2)) * unit_price
                    END
                WHERE id = ?
                """,
                (qty, qty, iid)
            )

        conn.commit()
        conn.close()

        return redirect(
            url_for(
                "customer_detail",
                customer_id=customer["id"],
                order_id=order_id
            )
        )

    # ---------------- GET : LOAD EDIT PAGE ----------------
    conn.close()
    return render_template(
        "order_edit.html",
        order=order,
        customer=customer,
        order_items=order_items,
        measurements=measurements,
        images_by_item=images_by_item,
    )
    
@app.route("/expense/add", methods=["GET", "POST"])
def expense_add():
    workspace = selected_workspace()
    conn = get_db()
    expense_no = generate_expense_no(conn)
    vendor_names = expense_vendor_names(conn)
    staffs = conn.execute(
        "SELECT tailor_code, name FROM tailors "
        "WHERE status IN ('Active', 'Working') AND workspace = ? ORDER BY name",
        (workspace,),
    ).fetchall()

    if request.method == "POST":
        name = request.form.get("expense_name", "").strip()
        expense_amount = request.form.get("expense_amount", "").strip()
        salary_amount = request.form.get("salary_amount", "").strip()
        is_salary = request.form.get("is_salary") == "1"
        paid_to = request.form.get("paid_to", "").strip()
        if not name:
            conn.close()
            return render_template(
                "expense_add.html",
                error="Expense name is required.",
                expense_no=expense_no,
                staffs=staffs,
                expense_workspace=workspace,
                form_is_salary=is_salary,
                selected_staff_no=request.form.get("staff_no", ""),
                vendor_names=vendor_names,
                selected_paid_to=paid_to,
            )

        if is_salary:
            paid_to = ""
        elif paid_to and paid_to not in vendor_names:
            conn.close()
            return render_template(
                "expense_add.html",
                error="Select a vendor from the list.",
                expense_no=expense_no,
                staffs=staffs,
                expense_workspace=workspace,
                form_is_salary=False,
                selected_staff_no=request.form.get("staff_no", ""),
                vendor_names=vendor_names,
                selected_paid_to=paid_to,
            )

        staff_no = request.form.get("staff_no", "").strip()
        if is_salary:
            staff = conn.execute(
                "SELECT id, tailor_code, initial_salary FROM tailors "
                "WHERE tailor_code = ? AND workspace = ? AND status IN ('Active', 'Working')",
                (staff_no, workspace),
            ).fetchone()
            if not staff:
                conn.close()
                return render_template(
                    "expense_add.html",
                    error="Select an active employee from this workspace.",
                    expense_no=expense_no,
                    staffs=staffs,
                    expense_workspace=workspace,
                    form_is_salary=True,
                    selected_staff_no=staff_no,
                    vendor_names=vendor_names,
                    selected_paid_to="",
                )

            month_start, next_month_start = current_month_bounds()
            attendance = staff_month_attendance_summary(
                conn, staff["id"], month_start, next_month_start
            )
            final_amount = float(
                staff_compensation(
                    staff["initial_salary"], dict(attendance or {})
                )["final_salary"]
            )
        else:
            try:
                final_amount = float(expense_amount)
                if not math.isfinite(final_amount) or final_amount < 0:
                    raise ValueError
            except ValueError:
                conn.close()
                return render_template(
                    "expense_add.html",
                    error="Enter a valid non-negative amount.",
                    expense_no=expense_no,
                    staffs=staffs,
                    expense_workspace=workspace,
                    form_is_salary=False,
                    selected_staff_no=staff_no,
                    vendor_names=vendor_names,
                    selected_paid_to=paid_to,
                )

        created_at = now_str()
        cur = conn.cursor()
        cur.execute(
            """
            INSERT INTO expenses (
                expense_no, expense_name, amount, created_at, workspace, paid_to
            )
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                expense_no,
                name,
                final_amount,
                created_at,
                workspace,
                paid_to or None,
            ),
        )
        expense_id = cur.lastrowid

        if is_salary:
            shift_no = request.form.get("shift_no") or "-"
            cur.execute(
                """
                INSERT INTO salaries (
                    expense_id, staff_no, shift_no, salary_amount, created_at
                )
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    expense_id,
                    staff_no,
                    shift_no,
                    final_amount,
                    created_at,
                ),
            )

        conn.commit()
        conn.close()
        generate_expense_pdf_80mm(
            expense_no,
            name,
            final_amount,
            created_at,
            is_salary=is_salary,
            staff_no=staff_no if is_salary else None,
        )
        return redirect(url_for("expense_dashboard", workspace=workspace))

    conn.close()
    return render_template(
        "expense_add.html",
        expense_no=expense_no,
        staffs=staffs,
        expense_workspace=workspace,
        form_is_salary=False,
        selected_staff_no="",
        vendor_names=vendor_names,
        selected_paid_to="",
    )


@app.route("/expense/<int:expense_id>/edit", methods=["GET", "POST"])
def expense_edit(expense_id: int):
    workspace = selected_workspace()
    conn = get_db()
    expense = conn.execute(
        "SELECT * FROM expenses WHERE id = ? AND workspace = ?",
        (expense_id, workspace),
    ).fetchone()
    if not expense:
        conn.close()
        abort(404)

    vendor_names = expense_vendor_names(conn)
    salary = conn.execute(
        "SELECT * FROM salaries WHERE expense_id = ?",
        (expense_id,),
    ).fetchone()
    staffs = conn.execute(
        "SELECT tailor_code, name FROM tailors "
        "WHERE workspace = ? AND (status IN ('Active', 'Working') OR tailor_code = ?) ORDER BY name",
        (workspace, salary["staff_no"] if salary else ""),
    ).fetchall()

    if request.method == "POST":
        name = request.form.get("expense_name", "").strip()
        amount = request.form.get("expense_amount", "").strip()
        paid_to = request.form.get("paid_to", "").strip()
        try:
            amount_value = float(amount)
            if not math.isfinite(amount_value) or amount_value < 0:
                raise ValueError
        except ValueError:
            amount_value = None
        if not name or amount_value is None:
            conn.close()
            return render_template(
                "expense_edit.html",
                expense=expense,
                salary=salary,
                staffs=staffs,
                error="Enter a name and a valid non-negative amount.",
                expense_workspace=workspace,
                vendor_names=vendor_names,
                selected_paid_to=paid_to,
            )
        if salary:
            paid_to = ""
        elif paid_to and paid_to not in vendor_names:
            conn.close()
            return render_template(
                "expense_edit.html",
                expense=expense,
                salary=salary,
                staffs=staffs,
                error="Select a vendor from the list.",
                expense_workspace=workspace,
                vendor_names=vendor_names,
                selected_paid_to=paid_to,
            )
        staff_no = request.form.get("staff_no", "").strip()
        if salary:
            staff = conn.execute(
                "SELECT id, tailor_code FROM tailors "
                "WHERE tailor_code = ? AND workspace = ? "
                "AND (status = 'Active' OR tailor_code = ?)",
                (staff_no, workspace, salary["staff_no"] if salary else ""),
            ).fetchone()
            if not staff:
                conn.close()
                return render_template(
                    "expense_edit.html",
                    expense=expense,
                    salary=salary,
                    staffs=staffs,
                    error="Select an active employee from this workspace.",
                    expense_workspace=workspace,
                    vendor_names=vendor_names,
                    selected_paid_to=paid_to,
                )
        conn.execute(
            "UPDATE expenses SET expense_name = ?, amount = ?, paid_to = ? "
            "WHERE id = ? AND workspace = ?",
            (name, amount_value, paid_to or None, expense_id, workspace),
        )
        if salary:
            shift_no = salary["shift_no"] if salary["shift_no"] else "-"
            conn.execute(
                """
                UPDATE salaries
                SET staff_no = ?, shift_no = ?, salary_amount = ?
                WHERE expense_id = ?
                """,
                (staff_no, shift_no, amount_value, expense_id),
            )
            payment_period = expense["created_at"]
            if isinstance(payment_period, str):
                payment_period = datetime.strptime(
                    payment_period[:10], "%Y-%m-%d"
                ).date()
            recalculate_salary_expenses(
                conn,
                workspace,
                staff_codes=[salary["staff_no"], staff_no],
                attendance_period=payment_period,
            )
        conn.commit()
        conn.close()
        return redirect(url_for("expense_dashboard", workspace=workspace))

    conn.close()
    return render_template(
        "expense_edit.html",
        expense=expense,
        salary=salary,
        staffs=staffs,
        expense_workspace=workspace,
        vendor_names=vendor_names,
        selected_paid_to=expense["paid_to"] or "",
    )


@app.route("/expense/<int:expense_id>/delete", methods=["POST"])
def expense_delete(expense_id: int):
    workspace = selected_workspace()
    conn = get_db()
    expense = conn.execute(
        "SELECT id FROM expenses WHERE id = ? AND workspace = ?",
        (expense_id, workspace),
    ).fetchone()
    if expense:
        conn.execute("DELETE FROM salaries WHERE expense_id = ?", (expense_id,))
        conn.execute(
            "DELETE FROM expenses WHERE id = ? AND workspace = ?",
            (expense_id, workspace),
        )
    conn.commit()
    conn.close()
    return redirect(url_for("expense_dashboard", workspace=workspace))


@app.route("/categories", methods=["GET", "POST"])
def categories():
    if request.method == "POST":
        action = request.form.get("action", "")
        conn = get_db()
        cur = conn.cursor()

        if action == "add_category":
            name = request.form.get("category_name", "").strip()
            measurement_type = request.form.get("measurement_type", "Shirt").strip()
            if name:
                existing = cur.execute(
                    """
                    SELECT id
                    FROM categories
                    WHERE LOWER(LTRIM(RTRIM(name))) = LOWER(LTRIM(RTRIM(?)))
                    """,
                    (name,),
                ).fetchone()
                if not existing:
                    try:
                        next_sort = cur.execute(
                            "SELECT ISNULL(MAX(sort_order), -1) + 1 AS next_sort FROM categories"
                        ).fetchone()["next_sort"]
                        cur.execute(
                            "INSERT INTO categories (name, measurement_type, sort_order) VALUES (?, ?, ?)",
                            (name, measurement_type, int(next_sort)),
                        )
                    except pyodbc.IntegrityError:
                        # Another request inserted the same category concurrently.
                        pass

        elif action == "delete_category":
            category_id = request.form.get("category_id")
            if category_id:
                if db_table_exists(conn, "worker_work_salaries"):
                    cur.execute(
                        """
                        UPDATE worker_work_salaries
                        SET subcategory_id = NULL
                        WHERE subcategory_id IN (
                            SELECT id FROM subcategories WHERE category_id = ?
                        )
                        """,
                        (category_id,),
                    )
                if db_table_exists(conn, "subcategory_prices"):
                    cur.execute(
                        """
                        DELETE FROM subcategory_prices
                        WHERE subcategory_id IN (
                            SELECT id FROM subcategories WHERE category_id = ?
                        )
                        """,
                        (category_id,),
                    )
                if db_table_exists(conn, "work_salary_configs"):
                    cur.execute(
                        """
                        DELETE FROM work_salary_configs
                        WHERE subcategory_id IN (
                            SELECT id FROM subcategories WHERE category_id = ?
                        )
                        """,
                        (category_id,),
                    )
                cur.execute(
                    """
                    DELETE FROM measurement_fields
                    WHERE subcategory_id IN (
                        SELECT id FROM subcategories WHERE category_id = ?
                    )
                    """,
                    (category_id,),
                )
                # 4. Delete child subcategories
                cur.execute(
                    "DELETE FROM subcategories WHERE category_id = ?",
                    (category_id,),
                )
                # 5. Detach inventory items and requirement icons using this category
                cur.execute(
                    "UPDATE inventory SET category_id = NULL WHERE category_id = ?",
                    (category_id,),
                )
                cur.execute(
                    "UPDATE requirement_icons SET category_id = NULL WHERE category_id = ?",
                    (category_id,),
                )
                # 6. Delete category
                cur.execute("DELETE FROM categories WHERE id = ?", (category_id,))

        elif action == "add_subcategory":
            category_id = request.form.get("subcategory_category_id")
            name = request.form.get("subcategory_name", "").strip()
            if category_id and name:
                existing = cur.execute(
                    """
                    SELECT id
                    FROM subcategories
                    WHERE category_id = ?
                      AND LOWER(LTRIM(RTRIM(name))) = LOWER(LTRIM(RTRIM(?)))
                    """,
                    (category_id, name),
                ).fetchone()
                if not existing:
                    try:
                        cur.execute(
                            "INSERT INTO subcategories (category_id, name) VALUES (?, ?)",
                            (category_id, name),
                        )
                    except pyodbc.IntegrityError:
                        # Duplicate-race/case-space variant, ignore.
                        pass

        elif action == "delete_subcategory":
            subcategory_id = request.form.get("subcategory_id")
            if subcategory_id:
                if db_table_exists(conn, "worker_work_salaries"):
                    cur.execute(
                        "UPDATE worker_work_salaries SET subcategory_id = NULL WHERE subcategory_id = ?",
                        (subcategory_id,),
                    )
                if db_table_exists(conn, "subcategory_prices"):
                    cur.execute(
                        "DELETE FROM subcategory_prices WHERE subcategory_id = ?",
                        (subcategory_id,),
                    )
                if db_table_exists(conn, "work_salary_configs"):
                    cur.execute(
                        "DELETE FROM work_salary_configs WHERE subcategory_id = ?",
                        (subcategory_id,),
                    )
                cur.execute(
                    "DELETE FROM measurement_fields WHERE subcategory_id = ?",
                    (subcategory_id,),
                )
                # 4. Delete subcategory
                cur.execute("DELETE FROM subcategories WHERE id = ?", (subcategory_id,))

        elif action == "add_requirement":
            name = request.form.get("requirement_name", "").strip()
            category_id_raw = (request.form.get("requirement_category_id") or "").strip()
            icon = request.files.get("requirement_icon")
            if name and icon and icon.filename:
                filename = f"{uuid.uuid4().hex}_{secure_filename(icon.filename)}"
                filepath = os.path.join(app.config["REQ_ICON_FOLDER"], filename)
                icon.save(filepath)
                next_sort = cur.execute(
                    "SELECT ISNULL(MAX(sort_order), -1) + 1 AS next_sort FROM requirement_icons"
                ).fetchone()["next_sort"]
                category_id = int(category_id_raw) if category_id_raw.isdigit() else None
                cur.execute(
                    "INSERT INTO requirement_icons (name, category_id, filename, sort_order) VALUES (?, ?, ?, ?)",
                    (name, category_id, filename, int(next_sort)),
                )

        elif action == "delete_requirement":
            req_id = request.form.get("requirement_id")
            if req_id:
                row = cur.execute(
                    "SELECT filename FROM requirement_icons WHERE id = ?",
                    (req_id,),
                ).fetchone()
                if row:
                    try:
                        os.remove(os.path.join(app.config["REQ_ICON_FOLDER"], row["filename"]))
                    except OSError:
                        pass
                cur.execute("DELETE FROM requirement_icons WHERE id = ?", (req_id,))

        elif action == "add_uom":
            name = request.form.get("uom_name", "").strip()
            if name:
                existing = cur.execute("SELECT id FROM uoms WHERE name = ?", (name,)).fetchone()
                if not existing:
                    cur.execute("INSERT INTO uoms (name) VALUES (?)", (name,))

        elif action == "delete_uom":
            uom_id = request.form.get("uom_id")
            if uom_id:
                cur.execute("DELETE FROM uoms WHERE id = ?", (uom_id,))

        elif action == "save_fields":
            subcategory_id = request.form.get("fields_subcategory_id")
            field_keys = request.form.getlist("field_key")
            field_labels = request.form.getlist("field_label")
            if subcategory_id:
                cur.execute(
                    "DELETE FROM measurement_fields WHERE subcategory_id = ?",
                    (subcategory_id,),
                )
                used = set()
                for idx, (key, label) in enumerate(
                    zip(field_keys, field_labels, strict=False)
                ):
                    key = (key or "").strip()
                    label = (label or "").strip()
                    if label.lower() == "[object object]":
                        continue
                    if not label:
                        continue
                    base = "".join(ch for ch in (key or label).lower() if ch.isalnum())
                    base = base[:12] if base else "field"
                    key = base
                    counter = 2
                    while key.lower() in used:
                        key = f"{base}{counter}"
                        counter += 1
                    used.add(key.lower())
                    cur.execute(
                        """
                        INSERT INTO measurement_fields (subcategory_id, field_key, field_label, sort_order)
                        VALUES (?, ?, ?, ?)
                        """,
                        (subcategory_id, key, label, idx),
                    )

        elif action == "save_category_order":
            ordered_ids = request.form.getlist("category_order_ids")
            for idx, raw_id in enumerate(ordered_ids):
                if not str(raw_id).strip().isdigit():
                    continue
                cur.execute(
                    "UPDATE categories SET sort_order = ? WHERE id = ?",
                    (idx, int(raw_id)),
                )

        elif action == "save_requirement_order":
            ordered_ids = request.form.getlist("requirement_order_ids")
            for idx, raw_id in enumerate(ordered_ids):
                if not str(raw_id).strip().isdigit():
                    continue
                cur.execute(
                    "UPDATE requirement_icons SET sort_order = ? WHERE id = ?",
                    (idx, int(raw_id)),
                )

        active_tab = request.form.get("active_tab", "").strip()
        conn.commit()
        conn.close()
        if active_tab:
            return redirect(url_for("categories", tab=active_tab))
        return redirect(url_for("categories"))

    conn = get_db()
    categories = conn.execute(
        "SELECT * FROM categories ORDER BY sort_order, name"
    ).fetchall()
    subcategories = conn.execute(
        """
        SELECT s.*, c.name as category_name
        FROM subcategories s
        JOIN categories c ON c.id = s.category_id
        ORDER BY c.sort_order, c.name, s.name
        """
    ).fetchall()
    measurement_fields = conn.execute(
        """
        SELECT f.*, s.name as subcategory_name, c.name as category_name
        FROM measurement_fields f
        JOIN subcategories s ON s.id = f.subcategory_id
        JOIN categories c ON c.id = s.category_id
        ORDER BY c.name, s.name, f.sort_order
        """
    ).fetchall()
    requirement_icons = conn.execute(
        """
        SELECT r.*, c.name AS category_name
        FROM requirement_icons r
        LEFT JOIN categories c ON c.id = r.category_id
        ORDER BY r.sort_order, r.name
        """
    ).fetchall()
    uoms = conn.execute("SELECT * FROM uoms ORDER BY name").fetchall()
    field_map: dict[str, list[dict[str, str]]] = {}
    for row in measurement_fields:
        sub_key = str(row["subcategory_id"])
        f_key = str(row["field_key"] or "").strip()
        f_label = str(row["field_label"] or "").strip()
        if not f_key:
            continue
        field_map.setdefault(sub_key, []).append({"key": f_key, "label": f_label})
    conn.close()

    return render_template(
        "categories.html",
        categories=categories,
        subcategories=subcategories,
        measurement_fields=measurement_fields,
        measurement_field_map=field_map,
        requirement_icons=requirement_icons,
        uoms=uoms,
        active_tab=request.args.get("tab", "categories"),
    )

@app.route("/api/staff/<staff_code>")
def get_staff_name(staff_code):
    workspace = selected_workspace()
    conn = get_db()
    row = conn.execute(
        "SELECT id, name, phone, role, status, initial_salary FROM tailors "
        "WHERE tailor_code = ? AND workspace = ?",
        (staff_code, workspace),
    ).fetchone()

    if not row:
        conn.close()
        return {"name": "", "phone": "", "role": "", "status": ""}
    month_start, next_month_start = current_month_bounds()
    attendance = staff_month_attendance_summary(
        conn, row["id"], month_start, next_month_start
    )
    conn.close()
    monthly_salary = float(row["initial_salary"] or 0)
    compensation = staff_compensation(monthly_salary, dict(attendance or {}))
    return {
        "name": row["name"] or "",
        "phone": row["phone"] or "",
        "role": row["role"] or "",
        "status": row["status"] or "",
        "monthly_salary": monthly_salary,
        "monthly_deductions": compensation["monthly_deductions"],
        "attendance_percentage": compensation["attendance_percentage"],
        "net_salary": float(compensation["final_salary"]),
    }



@app.route("/orders/<int:order_id>", methods=["GET", "POST"])
def order_detail(order_id: int):
    conn = get_db()
    source = (request.args.get("source") or "").strip().lower()
    if source not in {"orders", "customers"}:
        source = ""
    if request.method == "POST":
        status = request.form.get("status", "In-Progress")
        assigned_tailor = request.form.get("assigned_tailor", "").strip() or None
        due_date = request.form.get("due_date", "").strip() or None
        notes = request.form.get("notes", "").strip() or None
        advance_amount = request.form.get("advance_amount", "").strip()
        total_amount = request.form.get("total_amount", "").strip()
        paid_flag = request.form.get("paid") == "1"
        picked_up_flag = request.form.get("picked_up") == "1"

        current = conn.execute(
            "SELECT status, paid_at, delivered_at, completed_at, picked_up_at FROM orders WHERE id = ?",
            (order_id,),
        ).fetchone()
        if not current:
            conn.close()
            return redirect(url_for("orders"))
        previous_status = (current["status"] or "").strip() if current else ""
        now = now_str()
        paid_at = current["paid_at"]
        completed_at = current["completed_at"]
        picked_up_at = current["picked_up_at"]
        if status == "Completed" and not completed_at:
            completed_at = now
        if status == "Delivered" and not completed_at:
            completed_at = now
        if paid_flag and not paid_at:
            paid_at = now
        if picked_up_flag and not picked_up_at:
            picked_up_at = now

        conn.execute(
            """
            UPDATE orders
            SET status = ?, assigned_tailor = ?, due_date = ?, notes = ?,
                advance_amount = ?, total_amount = ?, paid_at = ?,
                completed_at = ?, picked_up_at = ?
            WHERE id = ?
            """,
            (
                status,
                assigned_tailor,
                due_date,
                notes,
                float(advance_amount) if advance_amount else None,
                float(total_amount) if total_amount else None,
                paid_at,
                completed_at,
                picked_up_at,
                order_id,
            ),
        )
        sync_completed_notification(conn, order_id, previous_status, status, completed_at)
        conn.commit()
        row = conn.execute(
            "SELECT customer_id FROM orders WHERE id = ?",
            (order_id,),
        ).fetchone()
        if row:
            customer_id = row["customer_id"]
            conn.close()
            return redirect(url_for("customer_detail", customer_id=customer_id, order_id=order_id, source=source))

    order = conn.execute(
        """
        SELECT orders.*, customers.name, customers.phone, customers.notes AS customer_notes
        FROM orders
        JOIN customers ON customers.id = orders.customer_id
        WHERE orders.id = ?
        """,
        (order_id,),
    ).fetchone()
    if not order:
        conn.close()
        return redirect(url_for("orders"))
    if order and request.method == "GET":
        customer_id = order["customer_id"]
        conn.close()
        wa_kind = (request.args.get("wa") or "").strip().lower() or None
        return redirect(url_for(
            "customer_detail", customer_id=customer_id, order_id=order_id, source=source,
            wa=wa_kind, wa_order=(order_id if wa_kind else None),
        ))
    requirement_names = extract_requirements(order["notes"] if order else None)
    requirement_icons = []
    if requirement_names:
        placeholders = ",".join("?" for _ in requirement_names)
        requirement_icons = conn.execute(
            f"SELECT name, filename FROM requirement_icons WHERE name IN ({placeholders})",
            requirement_names,
        ).fetchall()
    items = conn.execute(
        "SELECT * FROM order_items WHERE order_id = ?", (order_id,)
    ).fetchall()
    material_items = conn.execute(
        """
        SELECT inventory.name AS item_name,
               order_material_items.qty,
               uoms.name AS uom_name,
               order_material_items.unit_price,
               order_material_items.line_total
        FROM order_material_items
        JOIN inventory ON inventory.id = order_material_items.inventory_id
        LEFT JOIN uoms ON uoms.id = order_material_items.uom_id
        WHERE order_material_items.order_id = ?
        """,
        (order_id,),
    ).fetchall()
    measurements = fetch_order_measurements(
        conn,
        int(order["customer_id"]),
        int(order["id"]),
        order["created_at"],
    )
    measurement_allowed = build_measurement_allowed_map(conn, measurements)
    # Show measurements exactly as typed (0.5 stays 0.5, 1 1/2 stays 1 1/2).
    for _m in list(measurements or []):
        try:
            for _k, _typed in measurement_raw_map(_m).items():
                if _k in _m.keys():
                    _m[_k] = _typed
        except Exception:
            pass
    tailors = conn.execute(
        "SELECT * FROM tailors WHERE workspace = 'showroom' ORDER BY team, name"
    ).fetchall()
    images = conn.execute(
        "SELECT filename, label, item_type FROM order_images WHERE order_id = ?",
        (order_id,),
    ).fetchall()
    images_by_item = {}
    customer_images = []
    for img in images:
        key = img["item_type"] or "Uncategorized"
        key_norm = (key or "").strip().lower()
        label_norm = str(img["label"] or "").strip().lower()
        if key_norm == "customer" or label_norm == "customer":
            customer_images.append(img)
            continue
        images_by_item.setdefault(key, []).append(img)
    if not customer_images:
        fallback_customer_photo = conn.execute(
            """
            SELECT oi.filename, oi.label, oi.item_type
            FROM order_images oi
            JOIN orders o ON o.id = oi.order_id
            WHERE o.customer_id = ?
              AND (
                LOWER(LTRIM(RTRIM(COALESCE(oi.item_type, '')))) = 'customer'
                OR LOWER(LTRIM(RTRIM(COALESCE(oi.label, '')))) = 'customer'
              )
            ORDER BY oi.id DESC
            LIMIT 1
            """,
            (int(order["customer_id"]),),
        ).fetchall()
        if fallback_customer_photo:
            customer_images = list(fallback_customer_photo)
    conn.close()

    worker_delivery_date = None
    if order and order["notes"]:
        for line in order["notes"].splitlines():
            if line.lower().startswith("worker delivery date:"):
                worker_delivery_date = date_only(line.split(":", 1)[1].strip())

    total_amount = float(order["total_amount"] or 0)
    advance_amount = float(order["advance_amount"] or 0)
    paid_amount = float(order["paid_amount"] or 0)
    gst_amount = float(order["gst_amount"] or 0)
    gst_percent = float(order["gst_percent"] or 0)
    taxable_amount = float(order["taxable_amount"] or max(total_amount - gst_amount, 0))
    stored_discount = float(order["discount_amount"] or 0) if "discount_amount" in order.keys() else 0.0
    cgst_amount = float(order["cgst_amount"] or (gst_amount / 2.0 if gst_amount > 0 else 0))
    sgst_amount = float(order["sgst_amount"] or (gst_amount / 2.0 if gst_amount > 0 else 0))
    cgst_percent = float(order["cgst_percent"] or (gst_percent / 2.0 if gst_percent > 0 else 0))
    sgst_percent = float(order["sgst_percent"] or (gst_percent / 2.0 if gst_percent > 0 else 0))
    discount_amount = max(stored_discount, 0)
    sub_total = max(taxable_amount + discount_amount, 0)
    due_amount = max(total_amount - advance_amount - paid_amount, 0)

    return render_template(
        "order_detail.html",
        order=order,
        items=items,
        material_items=material_items,
        tailors=tailors,
        images=images,
        images_by_item=images_by_item,
        customer_images=customer_images,
        worker_delivery_date=worker_delivery_date,
        sub_total=sub_total,
        discount_amount=discount_amount,
        gst_amount=gst_amount,
        cgst_amount=cgst_amount,
        sgst_amount=sgst_amount,
        gst_percent=gst_percent,
        cgst_percent=cgst_percent,
        sgst_percent=sgst_percent,
        paid_amount=paid_amount,
        due_amount=due_amount,
        measurements=measurements,
        measurement_allowed=measurement_allowed,
        requirement_icons=requirement_icons,
    )


def _docx_tamil_font_name() -> str:
    candidates = [
        ("Nirmala UI", r"C:\Windows\Fonts\Nirmala.ttf"),
        ("Latha", r"C:\Windows\Fonts\Latha.ttf"),
        ("Vijaya", r"C:\Windows\Fonts\Vijaya.ttf"),
        ("Noto Sans Tamil", os.path.join(FONTS_FOLDER, "NotoSansTamil-Regular.ttf")),
    ]
    for font_name, font_path in candidates:
        if os.path.exists(font_path):
            return font_name
    return "Nirmala UI"


def _set_docx_run_font(run, font_name: str, size_pt: float | None = None, bold: bool | None = None) -> None:
    if run is None:
        return
    run.font.name = font_name
    if bold is not None:
        run.bold = bold
    if size_pt is not None and Pt is not None:
        run.font.size = Pt(size_pt)
    if qn is not None:
        r_pr = run._element.get_or_add_rPr()
        r_fonts = r_pr.get_or_add_rFonts()
        r_fonts.set(qn("w:ascii"), font_name)
        r_fonts.set(qn("w:hAnsi"), font_name)
        r_fonts.set(qn("w:eastAsia"), font_name)
        r_fonts.set(qn("w:cs"), font_name)


def _fmt_measure_value_for_docx(value) -> str:
    return str(fmt_measure(value) or "").strip()


def _parse_measurement_note_pairs_for_docx(notes_text: str | None) -> list[tuple[str, str]]:
    pairs: list[tuple[str, str]] = []
    ignore_labels = {
        "label",
        "requirements",
        "requirement",
        "payment method",
        "worker delivery date",
        "completed date",
        "delivery date",
        "notes",
        "note",
    }
    for raw_line in str(notes_text or "").splitlines():
        clean = raw_line.strip()
        if not clean or ":" not in clean:
            continue
        left, right = clean.split(":", 1)
        label = left.strip()
        value = right.strip()
        if not label or not value:
            continue
        if label.lower() in ignore_labels:
            continue
        pairs.append((label, value))
    return pairs


def _word_order_no(order) -> str:
    if hasattr(order, "keys") or isinstance(order, dict):
        return order_display_id(order)
    try:
        return str(order)
    except Exception:
        return "-"


def _word_order_label(order) -> str:
    return order_display_label(order).upper()


def _word_delivery_date(order) -> str:
    if hasattr(order, "keys") and "delivery_date" in order.keys():
        text = str(order["delivery_date"] or "").strip()
        if text:
            return date_only(text)
    notes_text = str(order["notes"] if (hasattr(order, "keys") and "notes" in order.keys()) else "")
    for raw_line in notes_text.splitlines():
        line = raw_line.strip()
        low = line.lower()
        if low.startswith("worker delivery date:") or low.startswith("delivery date:"):
            return date_only(line.split(":", 1)[1].strip())
    return "-"


def _word_measure_dates(row, order=None) -> tuple[str, str]:
    completed_date = "-"
    delivery_date = "-"

    notes_text = str(row["notes"] if (row is not None and hasattr(row, "keys") and "notes" in row.keys()) else "")
    for raw_line in notes_text.splitlines():
        line = raw_line.strip()
        low = line.lower()
        if low.startswith("completed date:"):
            value = date_only(line.split(":", 1)[1].strip())
            if value and value != "-":
                completed_date = value
        elif low.startswith("delivery date:"):
            value = date_only(line.split(":", 1)[1].strip())
            if value and value != "-":
                delivery_date = value

    if delivery_date == "-" and order is not None:
        delivery_date = _word_delivery_date(order)
    return completed_date, delivery_date


def _word_date_ddmmyyyy(value) -> str:
    iso = date_only(value)
    if not iso or iso == "-":
        return "-"
    match = re.match(r"^(\d{4})-(\d{2})-(\d{2})$", iso)
    if match:
        return f"{match.group(3)}-{match.group(2)}-{match.group(1)}"
    return iso


def _word_items_text_and_qty(order_items) -> tuple[str, int]:
    item_names: list[str] = []
    total_qty = 0
    for item in order_items or []:
        name = str(item["item_type"] if "item_type" in item.keys() else "Item").strip() or "Item"
        item_names.append(name)
        qty_text = str(item["qty"] if "qty" in item.keys() else "1").strip() or "1"
        try:
            total_qty += max(0, int(float(qty_text)))
        except Exception:
            total_qty += 1
    if total_qty <= 0:
        total_qty = 1
    return " - ".join(item_names) if item_names else "-", total_qty


def _word_measure_pairs(row, allowed: dict | None = None) -> list[tuple[str, str]]:
    value_keys = [
        "neck", "chest", "waist", "hip", "shoulder",
        "sleeve", "length", "cuff",
        "inseam", "outseam", "thigh",
        "knee", "bottom",
    ]
    measurement_label_map = {
        "neck": "Neck",
        "chest": "Chest",
        "waist": "Waist",
        "hip": "Hip",
        "shoulder": "Shoulder",
        "sleeve": "Sleeve",
        "length": "Length",
        "cuff": "Cuff",
        "inseam": "Inseam",
        "outseam": "Outseam",
        "thigh": "Thigh",
        "knee": "Knee",
        "bottom": "Bottom",
    }
    pairs: list[tuple[str, str]] = []
    notes_text = row["notes"] if "notes" in row.keys() else None
    note_pairs = _parse_measurement_note_pairs_for_docx(notes_text)
    restrict_fields = bool(allowed)
    ordered = list((allowed or {}).get("ordered") or []) if restrict_fields else []
    label_map = (allowed or {}).get("label_map") or {}
    allowed_label_set = {str(l).strip().lower() for l in ((allowed or {}).get("labels") or [])} if restrict_fields else set()
    allowed_key_set = {str(k).strip().lower() for k in ((allowed or {}).get("keys") or [])} if restrict_fields else set()

    if restrict_fields and ordered:
        note_map: dict[str, str] = {}
        if note_pairs:
            for label, value in note_pairs:
                clean_value = measurement_note_value_text(value)
                if not clean_value:
                    continue
                token = str(label or "").strip().lower()
                if token:
                    note_map[token] = clean_value

        for item in ordered:
            key = str(item.get("key") or "").strip().lower()
            disp_label = str(item.get("label") or "").strip()
            if not key or not disp_label:
                continue
            raw_label_override = label_map.get(key)
            if raw_label_override:
                disp_label = str(raw_label_override).strip() or disp_label
            if allowed_label_set and (disp_label.strip().lower() not in allowed_label_set) and (key not in allowed_key_set):
                continue

            if key in row.keys():
                val_text = measurement_value_text(row, key)
                if val_text:
                    pairs.append((disp_label, val_text))
                    continue

            note_value = note_map.get(disp_label.strip().lower())
            if note_value:
                pairs.append((disp_label, note_value))
        return pairs

    if note_pairs:
        for label, value in note_pairs:
            clean_value = measurement_note_value_text(value)
            if clean_value:
                pairs.append((str(label).strip(), clean_value))
        return pairs
    for key in value_keys:
        if key not in row.keys():
            continue
        val_text = measurement_value_text(row, key)
        if val_text:
            pairs.append((measurement_label_map.get(key, key.title()), val_text))
    return pairs


def _word_requirements(measurements) -> str:
    for row in measurements or []:
        notes_text = str(row["notes"] if "notes" in row.keys() else "")
        for raw_line in notes_text.splitlines():
            line = raw_line.strip()
            if line.lower().startswith("requirements:"):
                value = line.split(":", 1)[1].strip()
                if value:
                    return value
    return ""


def _word_row_requirements(row, fallback_measurements=None) -> str:
    if row is not None and hasattr(row, "keys"):
        row_reqs = extract_requirements(row["notes"] if "notes" in row.keys() else None)
        if row_reqs:
            return ", ".join(str(req).strip() for req in row_reqs if str(req).strip())
    return _word_requirements(fallback_measurements or [])


def _word_row_notes(order, row, row_items) -> str:
    row_measurements = [row] if row is not None else []
    return _word_notes(order, row_measurements, row_items)


def _word_tailor_note_lines(notes_text: str | None, measurement_labels: set[str] | None = None) -> list[str]:
    lines: list[str] = []
    label_set = {str(label).strip().lower() for label in (measurement_labels or set()) if str(label).strip()}
    for raw_line in str(notes_text or "").splitlines():
        line = raw_line.strip()
        if not line:
            continue
        low = line.lower()
        if low.startswith("label:"):
            continue
        if low.startswith("invalid measurement values"):
            continue
        if low.startswith("requirements:") or low.startswith("requirement:"):
            continue
        if low.startswith("payment method:"):
            continue
        if low.startswith("worker delivery date:"):
            continue
        if low.startswith("completed date:"):
            continue
        if low.startswith("delivery date:"):
            continue
        if low.startswith("qty:"):
            continue
        if ":" in line:
            key = line.split(":", 1)[0].strip().lower()
            if key in label_set:
                continue
        lines.append(line)
    return lines


def _word_notes(order, measurements, order_items) -> str:
    merged: list[str] = []
    seen: set[str] = set()

    def add_lines(text_value: str | None, labels: set[str] | None = None) -> None:
        for line in _word_tailor_note_lines(text_value, labels):
            key = line.strip().lower()
            if not key or key in seen:
                continue
            seen.add(key)
            merged.append(line.strip())

    if hasattr(order, "keys") and "notes" in order.keys():
        add_lines(order["notes"])

    for row in measurements or []:
        notes_text = row["notes"] if "notes" in row.keys() else None
        measure_labels = {
            str(label).strip().lower()
            for label, _ in _parse_measurement_note_pairs_for_docx(notes_text)
            if str(label).strip()
        }
        add_lines(notes_text, measure_labels)

    for item in order_items or []:
        if hasattr(item, "keys") and "notes" in item.keys():
            add_lines(item["notes"])

    return " | ".join(merged)


def _chunk_pairs(pairs: list[tuple[str, str]], size: int = 9) -> list[list[tuple[str, str]]]:
    if size <= 0:
        size = 9
    return [pairs[i:i + size] for i in range(0, len(pairs), size)]


def _estimate_thermal_length_mm(order, measurements, order_items, notes_measurements=None, measurement_allowed=None) -> float:
    # 72mm roll width with dynamic length, so each order stays on a single page.
    base_mm = 92.0
    line_mm = 6.2
    lines = 0.0
    lines += 4.0  # header + rule + items + measurements title
    lines += max(1.0, float(len(order_items or [])) * 0.2)
    for row in measurements or []:
        lines += 1.2  # kind line
        allowed = None
        try:
            if measurement_allowed and hasattr(row, "keys") and ("id" in row.keys()) and row["id"] is not None:
                allowed = measurement_allowed.get(int(row["id"]))
        except Exception:
            allowed = None
        pairs = _word_measure_pairs(row, allowed=allowed)
        pair_count = len(pairs)
        # Thermal layout prints all measurement pairs in one compact row.
        lines += 2.2 if pair_count > 0 else 1.2
        if pair_count > 0:
            # Increase slip length for dense/long measurement labels so print stays clean.
            longest_label = max(len(str(label or "").strip()) for label, _ in pairs)
            total_label_chars = sum(len(str(label or "").strip()) for label, _ in pairs)
            lines += pair_count * 0.12
            if longest_label > 10:
                lines += (longest_label - 10) / 10.0
            if total_label_chars > 70:
                lines += (total_label_chars - 70) / 35.0
    source_for_footer = notes_measurements if notes_measurements is not None else measurements
    req = _word_requirements(source_for_footer)
    if req:
        lines += 1.1
    notes_text = _word_notes(order, source_for_footer, order_items)
    if notes_text:
        note_parts = [part.strip() for part in notes_text.split("|") if part.strip()]
        lines += 1.1 + (max(0, len(note_parts) - 1) * 0.8)
    # Keep extra trailing paper so long Tamil labels/values don't overflow into next page.
    paper_buffer_mm = 50.0
    total = base_mm + (lines * line_mm) + paper_buffer_mm
    return max(220.0, min(900.0, total))


def _build_order_word_html_tailor(order, measurements, order_items, paper: str = "a4", measurement_allowed=None) -> str:
    is_thermal = str(paper or "").strip().lower() == "thermal"
    tamil_font = _docx_tamil_font_name()
    invoice_no = _word_order_no(order)
    # Derive the customer prefix for per-slip category numbering (CustomerID/N).
    _html_cust_raw = order["customer_display_id"] if (hasattr(order, "keys") and "customer_display_id" in order.keys()) else (order.get("customer_display_id") if isinstance(order, dict) else 0)
    if not _html_cust_raw:
        _html_cust_raw = order["customer_id"] if (hasattr(order, "keys") and "customer_id" in order.keys()) else (order.get("customer_id") if isinstance(order, dict) else 0)
    try:
        _html_cust_prefix = str(customer_display_id(int(_html_cust_raw or 0)))
    except (TypeError, ValueError):
        _html_cust_prefix = str(_html_cust_raw or "")
    created_at_text = order["created_at"] if "created_at" in order.keys() else ""
    order_date = _word_date_ddmmyyyy(created_at_text)

    def _pick_item_notes_for_row(row_obj) -> list:
        if not row_obj:
            return list(order_items or [])
        row_kind = str(row_obj["kind"] if "kind" in row_obj.keys() else "").strip().lower()
        if not row_kind:
            return list(order_items or [])
        matched: list = []
        for item in order_items or []:
            item_kind = str(item["item_type"] if "item_type" in item.keys() else "").strip().lower()
            if not item_kind:
                continue
            if (item_kind in row_kind) or (row_kind in item_kind):
                matched.append(item)
        return matched if matched else list(order_items or [])

    if is_thermal:
        # Portrait 72.1mm roll. Length grows with the number of measurement lines
        # (one per line) plus a fixed drawing box for the tailor.
        _max_pairs = 0
        for _r in (measurements or []):
            try:
                _allowed = None
                if measurement_allowed and hasattr(_r, "keys") and ("id" in _r.keys()) and _r["id"] is not None:
                    _allowed = measurement_allowed.get(int(_r["id"]))
                _max_pairs = max(_max_pairs, len(_word_measure_pairs(_r, allowed=_allowed)))
            except Exception:
                pass
        thermal_len_mm = max(210.0, min(900.0, 146.0 + 7.5 * _max_pairs))
    elif measurements:
        thermal_len_mm = max(
            _estimate_thermal_length_mm(
                order,
                [row],
                order_items,
                notes_measurements=measurements,
                measurement_allowed=measurement_allowed,
            )
            for row in measurements
        )
    else:
        thermal_len_mm = 297.0
    page_w = "72.1mm" if is_thermal else "297mm"
    page_h = f"{thermal_len_mm:.0f}mm" if is_thermal else "210mm"
    page_margin = "0mm" if is_thermal else "2mm"
    # Slightly larger typography on thermal tailor slips (labels/readability).
    # Keep overall sizing bumps separate from measurement label/value tuning below.
    body_font_size = "8pt" if is_thermal else "12pt"
    # Key labels on the slip (Items/Qty/Requirements/Notes/Measurements heading) should be clearly larger.
    meta_font_size = "14pt" if is_thermal else body_font_size
    # User request: make measurement labels/values larger on tailor slip.
    label_font_size = "10pt" if is_thermal else "9pt"
    value_font_size = "14pt" if is_thermal else "12pt"

    parts: list[str] = []
    parts.append("<html><head><meta charset='utf-8'><style>")
    parts.append(f"@page Section1{{size:{page_w} {page_h};margin:{page_margin};mso-page-orientation:portrait;}}")
    parts.append("div.Section1{page:Section1;}")
    parts.append(f"body{{font-family:'{html.escape(tamil_font)}','Nirmala UI','Latha','Vijaya',sans-serif;font-size:{body_font_size};margin:0;letter-spacing:0;}}")
    parts.append(".head{width:calc(100% - 8px);max-width:calc(100% - 8px);border-collapse:separate;table-layout:auto;border-spacing:3px 0;margin:0 4px 1mm 4px;box-sizing:border-box;}")
    parts.append(".head td{padding:0 1px;vertical-align:middle;white-space:nowrap;overflow:hidden;text-overflow:ellipsis; width:33%; max-width:33%;}")
    parts.append(".head td:nth-child(1){text-align:left;}")
    parts.append(".head td:nth-child(2){text-align:center;}")
    parts.append(".head td:nth-child(3){text-align:right;padding-right:8px;}")
    parts.append(".rule{height:0;border-top:1px dashed #1f5f9c;margin:0.4mm 4px 0.8mm 4px;box-sizing:border-box;}")
    parts.append(".row2{width:calc(100% - 8px);max-width:calc(100% - 8px);border-collapse:separate;table-layout:fixed;border-spacing:3px 0;margin:0 4px 0.4mm 4px;box-sizing:border-box;}")
    parts.append(".row2 td{padding:0 1px;vertical-align:middle;white-space:nowrap;overflow:hidden;text-overflow:ellipsis; width:33%; max-width:33%;}")
    parts.append(".row2 td:first-child{text-align:left;}")
    parts.append(".row2 td.qty{text-align:left;padding-right:0;}")
    parts.append(f".row2{{font-size:{meta_font_size};}}")
    parts.append(f".kind{{font-size:{meta_font_size};margin:0 0 0.5mm 0;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;}}")
    parts.append(".mgrid{width:100%;border-collapse:collapse;table-layout:fixed;margin:0 0 1.2mm 0;}")
    parts.append(f".mgrid .lbl{{font-size:{label_font_size};text-align:center;padding:0 0.4mm;white-space:nowrap;}}")
    parts.append(f".mgrid .val{{font-size:{value_font_size};text-align:center;padding:0 0.4mm;white-space:nowrap;}}")
    parts.append(".mgrid-thermal{width:calc(100% - 8px);max-width:calc(100% - 8px);border-collapse:separate;table-layout:auto;border-spacing:3px 0;margin:0.4mm 4px 1.0mm 4px;box-sizing:border-box;}")
    parts.append(".mgrid-thermal td{width:1%;padding:0 2px;vertical-align:top;text-align:center;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;}")
    parts.append(f".mgrid-thermal .name{{display:block;font-size:{label_font_size};font-weight:700;line-height:1.34;padding-top:1px;padding-bottom:2px;white-space:nowrap;word-break:normal;overflow-wrap:normal;overflow:hidden;text-overflow:ellipsis;}}")
    parts.append(f".mgrid-thermal .value{{display:block;font-size:{value_font_size};font-weight:700;line-height:1.26;margin-top:5px;padding-bottom:1px;white-space:normal;overflow:hidden;text-overflow:ellipsis;}}")
    parts.append(".Section1{position:relative;page-break-inside:avoid;}")
    parts.append(f".section{{font-size:{meta_font_size};margin:1.2mm 4px 0.2mm 4px;width:calc(100% - 8px);max-width:calc(100% - 8px);}}")
    parts.append(".section-wrap{display:flex;flex-direction:row;flex-wrap:wrap;align-items:flex-start;margin:0.8mm 0;white-space:normal;word-break:break-word;width:100%;max-width:100%;page-break-inside:avoid;break-inside:avoid;}")
    parts.append(f".section-wrap .section-label{{font-size:{meta_font_size};font-weight:700;display:inline-block;white-space:nowrap;min-width:12mm;max-width:40%;margin-right:2mm;}}")
    parts.append(".section-wrap .section-value{display:inline-block;flex:1 1 1px;white-space:normal;word-break:break-word;}")
    parts.append(".tailor-footer{position:relative;left:auto;right:auto;bottom:auto;margin:1.2mm 4px 0.5mm 4px;width:calc(100% - 8px);max-width:calc(100% - 8px);max-height:70mm;overflow:visible;padding:2px 0;box-sizing:border-box;page-break-inside:avoid;break-inside:avoid;}")
    parts.append(".tailor-footer .section-wrap{display:flex;}")
    parts.append(".tailor-footer .section-value{display:inline-block;white-space:normal;word-break:break-word;overflow:visible;}")
    if is_thermal:
        parts.append(".tailor-footer .notes-value{font-size:12pt;}")
    parts.append("p{margin:0;line-height:1.12;}")
    parts.append("@media print{html,body{margin:0!important;padding:0!important;} .Section1{margin:0!important;padding:0!important;}}")
    if is_thermal:
        # Portrait 72.1mm thermal slip: no rotation, measurements one per line, drawing box at the end.
        parts.append(".head-v td{width:100%;max-width:100%;text-align:left!important;padding:0 1px!important;white-space:normal;font-size:11pt;line-height:1.5;}")
        parts.append(".row2 td{width:auto;max-width:none;white-space:normal;}")
        parts.append(".mlist{width:calc(100% - 8px);margin:0 4px;border-collapse:collapse;table-layout:auto;}")
        parts.append(".mlist td{padding:1px 0;border-bottom:1px dotted #999;vertical-align:top;font-weight:700;}")
        parts.append(f".mlist td.n{{font-size:11pt;text-align:left;padding-right:3mm;}}")
        parts.append(f".mlist td.v{{font-size:{value_font_size};text-align:right;white-space:nowrap;}}")
        parts.append(".draw-box{width:calc(100% - 8px);margin:3mm 4px 1mm 4px;height:60mm;border:1px dashed #000;box-sizing:border-box;page-break-inside:avoid;}")
        # Lay the slip out at roll width on screen too, so the measured height = printed height.
        parts.append("html,body{width:72.1mm;}")
        parts.append(".thermal-slip{display:flow-root;margin:0;padding:0;}")
        parts.append(".draw-title{font-size:9pt;font-weight:700;padding:1px 3px;border-bottom:1px dotted #999;}")
        parts.append(".thermal-slip{page-break-after:always;break-after:page;}")
        parts.append(".thermal-slip:last-child{page-break-after:auto;break-after:auto;}")
        parts.append(
            # Browser print: no forced page length. A page size different from the
            # printer's roll paper makes the driver centre the slip (blank space on
            # top). Using the printer's own paper keeps the text at the very top and
            # the roll driver cuts after the last printed line (the drawing box).
            "@media print{"
            "@page{margin:0!important;}"
            "html,body{margin:0!important;padding:0!important;width:72.1mm;}"
            ".Section1,div.Section1{page:auto!important;margin:0!important;padding:0!important;}"
            "}"
        )

    parts.append("</style></head><body>")

    def append_measurement_block(row, idx: int) -> None:
        kind_text = str(row["kind"] if "kind" in row.keys() else "").strip() or "Measurement"
        row_id_text = str(row["id"] if "id" in row.keys() else idx)
        if is_thermal:
            parts.append("<p class='kind'>&nbsp;</p>")
        else:
            parts.append(f"<p class='kind'><b>{html.escape(row_id_text)}/{idx} - {html.escape(kind_text)}</b></p>")
        allowed = None
        try:
            if measurement_allowed and hasattr(row, "keys") and ("id" in row.keys()) and row["id"] is not None:
                allowed = measurement_allowed.get(int(row["id"]))
        except Exception:
            allowed = None
        pairs = _word_measure_pairs(row, allowed=allowed)
        if not pairs:
            parts.append("<p class='section'>-</p>")
            return
        if is_thermal:
            # One measurement per line: name on the left, value on the right.
            parts.append("<table class='mlist'>")
            for label, value in pairs:
                # Print exactly what was typed in the measurement box.
                value_html = html.escape(str(value or "").strip() or "-")
                parts.append(
                    "<tr>"
                    f"<td class='n'>{html.escape(str(label))}</td>"
                    f"<td class='v'>{value_html}</td>"
                    "</tr>"
                )
            parts.append("</table>")
        else:
            chunk_size = 9
            for chunk in _chunk_pairs(pairs, chunk_size):
                parts.append("<table class='mgrid'><tr>")
                for label, _ in chunk:
                    parts.append(f"<td class='lbl'>{html.escape(str(label))}</td>")
                parts.append("</tr><tr>")
                for _, value in chunk:
                    parts.append(f"<td class='val'>{html.escape(str(value))}</td>")
                parts.append("</tr></table>")

    measurement_rows = list(measurements or [])
    if not measurement_rows:
        measurement_rows = [None]

    def _html_lines(text: str) -> str:
        parts_list = [html.escape(part.strip()) for part in str(text or "").split("|") if part.strip()]
        return "<br>".join(parts_list)

    for idx, row in enumerate(measurement_rows, start=1):
        row_items = _pick_item_notes_for_row(row)
        row_items_text, row_qty_total = _word_items_text_and_qty(row_items)
        row_req_text = _word_row_requirements(row, measurements)
        row_notes_text = _word_row_notes(order, row, row_items)
        _, row_delivery_date = _word_measure_dates(row, order)
        row_delivery_text = _word_date_ddmmyyyy(row_delivery_date)

        section_class = "Section1 thermal-vertical thermal-slip" if is_thermal else "Section1"
        parts.append(f"<div class='{section_class}'>")
        parts.append("<table class='head head-v'><tr>" if is_thermal else "<table class='head'><tr>")
        # Per-slip: show order number, or CustomerID/N/idx if order has multiple category slips.
        slip_invoice_no = f"{invoice_no}/{idx}" if len(measurements) > 1 else invoice_no
        parts.append(f"<td><b>{html.escape(_word_order_label(order))}:</b>&nbsp;{html.escape(slip_invoice_no)}</td>")
        parts.append("</tr><tr>" if is_thermal else "")
        parts.append(f"<td><b>ORDER DATE:</b>&nbsp;{html.escape(order_date)}</td>")
        parts.append("</tr><tr>" if is_thermal else "")
        parts.append(f"<td><b>DELIVERY DATE:</b>&nbsp;{html.escape(row_delivery_text)}</td>")
        parts.append("</tr></table>")
        parts.append("<div class='rule'></div>")

        parts.append("<table class='row2'><tr>")
        parts.append(f"<td colspan='2'><b>Items</b>&nbsp;:&nbsp;{html.escape(row_items_text)}</td>")
        parts.append(f"<td class='qty'><b>Qty:</b>&nbsp;{row_qty_total}</td>")
        parts.append("</tr></table>")

        parts.append("<p class='section'><b>Measurements</b></p>")
        if row is None:
            parts.append("<p class='section'>-</p>")
        else:
            append_measurement_block(row, idx)

        if row_req_text or row_notes_text:
            parts.append("<div class='tailor-footer'>")
            if row_req_text:
                parts.append(f"<p class='section-wrap'><span class='section-label'>Requirements&nbsp;:&nbsp;</span><span class='section-value'>{_html_lines(row_req_text)}</span></p>")
            if row_notes_text:
                parts.append(f"<p class='section-wrap'><span class='section-label'>Notes&nbsp;:&nbsp;</span><span class='section-value notes-value'>{_html_lines(row_notes_text)}</span></p>")
            parts.append("</div>")

        if is_thermal:
            # Empty space for the tailor to draw the design.
            parts.append("<div class='draw-box'><div class='draw-title'>Drawing / Design</div></div>")

        parts.append("</div>")

    parts.append("</body></html>")
    return "".join(parts)


def _generate_order_word_html_tailor(order, measurements, order_items, paper: str = "a4", measurement_allowed=None) -> str:
    folder = os.path.join(APP_DIR, "static", "order_docs")
    os.makedirs(folder, exist_ok=True)
    file_path = os.path.join(folder, f"order_{order['id']}_tailor.doc")
    html_text = _build_order_word_html_tailor(order, measurements, order_items, paper=paper, measurement_allowed=measurement_allowed)
    with open(file_path, "w", encoding="utf-8-sig") as handle:
        handle.write(html_text)
    return file_path


def generate_order_docx_tailor(order, measurements, order_items, paper: str = "a4", measurement_allowed=None) -> str:
    if Document is None:
        return _generate_order_word_html_tailor(order, measurements, order_items, paper=paper, measurement_allowed=measurement_allowed)

    folder = os.path.join(APP_DIR, "static", "order_docs")
    os.makedirs(folder, exist_ok=True)
    file_path = os.path.join(folder, f"order_{order['id']}_tailor.docx")

    is_thermal = str(paper or "").strip().lower() == "thermal"
    tamil_font = _docx_tamil_font_name()
    doc = Document()
    if is_thermal and measurements:
        thermal_len_mm = max(_estimate_thermal_length_mm(order, [row], order_items, measurement_allowed=measurement_allowed) for row in measurements)
    else:
        thermal_len_mm = _estimate_thermal_length_mm(order, measurements, order_items, measurement_allowed=measurement_allowed) if is_thermal else 297.0
    section = doc.sections[0]
    if Mm is not None:
        if is_thermal:
            if WD_ORIENTATION is not None:
                section.orientation = WD_ORIENTATION.PORTRAIT
            section.page_width = Mm(72)
            section.page_height = Mm(thermal_len_mm)
            section.top_margin = Mm(0)
            section.bottom_margin = Mm(1)
            section.left_margin = Mm(1)
            section.right_margin = Mm(1)
        else:
            if WD_ORIENTATION is not None:
                section.orientation = WD_ORIENTATION.LANDSCAPE
            section.page_width = Mm(297)
            section.page_height = Mm(210)
            section.top_margin = Mm(8)
            section.bottom_margin = Mm(8)
            section.left_margin = Mm(8)
            section.right_margin = Mm(8)

    normal_style = doc.styles["Normal"]
    if Pt is not None:
        normal_style.font.size = Pt(12 if is_thermal else 11)
    normal_style.font.name = tamil_font
    try:
        normal_style.paragraph_format.space_before = Pt(0)
        normal_style.paragraph_format.space_after = Pt(0)
        normal_style.paragraph_format.line_spacing = 1.0
    except Exception:
        pass
    if qn is not None:
        style_rpr = normal_style.element.get_or_add_rPr()
        style_rfonts = style_rpr.get_or_add_rFonts()
        style_rfonts.set(qn("w:ascii"), tamil_font)
        style_rfonts.set(qn("w:hAnsi"), tamil_font)
        style_rfonts.set(qn("w:eastAsia"), tamil_font)
        style_rfonts.set(qn("w:cs"), tamil_font)

    invoice_no = _word_order_no(order)
    # Derive customer prefix for per-slip category numbering (CustomerID/N format).
    _docx_cust_raw = order["customer_display_id"] if (hasattr(order, "keys") and "customer_display_id" in order.keys()) else (order.get("customer_display_id") if isinstance(order, dict) else 0)
    if not _docx_cust_raw:
        _docx_cust_raw = order["customer_id"] if (hasattr(order, "keys") and "customer_id" in order.keys()) else (order.get("customer_id") if isinstance(order, dict) else 0)
    try:
        docx_cust_prefix = str(customer_display_id(int(_docx_cust_raw or 0)))
    except (TypeError, ValueError):
        docx_cust_prefix = str(_docx_cust_raw or "")
    created_at_text = order["created_at"] if "created_at" in order.keys() else ""
    order_date = _word_date_ddmmyyyy(created_at_text)

    def _pick_item_notes_for_row(row_obj) -> list:
        if not row_obj:
            return list(order_items or [])
        row_kind = str(row_obj["kind"] if "kind" in row_obj.keys() else "").strip().lower()
        if not row_kind:
            return list(order_items or [])
        matched: list = []
        for item in order_items or []:
            item_kind = str(item["item_type"] if "item_type" in item.keys() else "").strip().lower()
            if not item_kind:
                continue
            if (item_kind in row_kind) or (row_kind in item_kind):
                matched.append(item)
        return matched if matched else list(order_items or [])

    body_size = 13 if is_thermal else 12
    label_size = 11 if is_thermal else 11
    value_size = 18 if is_thermal else 14

    if not is_thermal:
        delivery_date = _word_date_ddmmyyyy(_word_delivery_date(order))
        items_text, qty_total = _word_items_text_and_qty(order_items)
        req_text = _word_requirements(measurements)
        notes_text = _word_notes(order, measurements, order_items)
        head = doc.add_table(rows=1, cols=3)
        head.autofit = True
        head_cells = head.rows[0].cells
        _set_docx_run_font(head_cells[0].paragraphs[0].add_run(f"{_word_order_label(order)}:  {invoice_no}"), tamil_font, size_pt=body_size, bold=True)
        _set_docx_run_font(head_cells[1].paragraphs[0].add_run(f"ORDER  DATE:  {order_date}"), tamil_font, size_pt=body_size, bold=True)
        _set_docx_run_font(head_cells[2].paragraphs[0].add_run(f"DELIVERY  DATE:  {delivery_date}"), tamil_font, size_pt=body_size, bold=True)
        if WD_ALIGN_PARAGRAPH is not None:
            head_cells[0].paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.LEFT
            head_cells[1].paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER
            head_cells[2].paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.RIGHT

        rule = doc.add_paragraph()
        _set_docx_run_font(rule.add_run("-" * 90), tamil_font, size_pt=body_size)

        item_tbl = doc.add_table(rows=1, cols=2)
        item_cells = item_tbl.rows[0].cells
        _set_docx_run_font(item_cells[0].paragraphs[0].add_run(f"Items :  {items_text}"), tamil_font, size_pt=body_size, bold=True)
        _set_docx_run_font(item_cells[1].paragraphs[0].add_run(f"Qty:  {qty_total}"), tamil_font, size_pt=body_size, bold=True)
        if WD_ALIGN_PARAGRAPH is not None:
            item_cells[0].paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.LEFT
            item_cells[1].paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.RIGHT

        mtitle = doc.add_paragraph()
        _set_docx_run_font(mtitle.add_run("Measurements"), tamil_font, size_pt=body_size + 1, bold=True)

    for idx, row in enumerate(measurements, start=1):
        row_items = _pick_item_notes_for_row(row)
        row_items_text, row_qty_total = _word_items_text_and_qty(row_items)
        row_req_text = _word_row_requirements(row, measurements)
        row_notes_text = _word_row_notes(order, row, row_items)
        _, row_delivery_date = _word_measure_dates(row, order)
        row_delivery_text = _word_date_ddmmyyyy(row_delivery_date)

        if is_thermal:
            if idx > 1:
                doc.add_page_break()
            head = doc.add_table(rows=1, cols=3)
            head.autofit = True
            head_cells = head.rows[0].cells
            # Per-slip: show order number, or invoice_no/idx if multiple category slips.
            docx_slip_no = f"{invoice_no}/{idx}" if len(measurements) > 1 else invoice_no
            _set_docx_run_font(head_cells[0].paragraphs[0].add_run(f"{_word_order_label(order)}:  {docx_slip_no}"), tamil_font, size_pt=body_size, bold=True)
            _set_docx_run_font(head_cells[1].paragraphs[0].add_run(f"ORDER  DATE:  {order_date}"), tamil_font, size_pt=body_size, bold=True)
            _set_docx_run_font(head_cells[2].paragraphs[0].add_run(f"DELIVERY  DATE:  {row_delivery_text}"), tamil_font, size_pt=body_size, bold=True)
            if WD_ALIGN_PARAGRAPH is not None:
                head_cells[0].paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.LEFT
                head_cells[1].paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER
                head_cells[2].paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.RIGHT

            rule = doc.add_paragraph()
            _set_docx_run_font(rule.add_run("-" * 90), tamil_font, size_pt=body_size)

            item_tbl = doc.add_table(rows=1, cols=2)
            item_cells = item_tbl.rows[0].cells
            _set_docx_run_font(item_cells[0].paragraphs[0].add_run(f"Items :  {row_items_text}"), tamil_font, size_pt=body_size, bold=True)
            _set_docx_run_font(item_cells[1].paragraphs[0].add_run(f"Qty:  {row_qty_total}"), tamil_font, size_pt=body_size, bold=True)
            if WD_ALIGN_PARAGRAPH is not None:
                item_cells[0].paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.LEFT
                item_cells[1].paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.RIGHT

            mtitle = doc.add_paragraph()
            _set_docx_run_font(mtitle.add_run("Measurements"), tamil_font, size_pt=body_size + 1, bold=True)

        kind_text = str(row["kind"] if "kind" in row.keys() else "").strip()
        # Use order number (or invoice_no/idx if multiple category slips) as category line identifier.
        kind_id_text = f"{invoice_no}/{idx}" if len(measurements) > 1 else invoice_no
        kind_line = doc.add_paragraph()
        _set_docx_run_font(kind_line.add_run(f"{kind_id_text}  -  {kind_text or 'Measurement'}"), tamil_font, size_pt=body_size, bold=True)

        allowed = None
        try:
            if measurement_allowed and hasattr(row, "keys") and ("id" in row.keys()) and row["id"] is not None:
                allowed = measurement_allowed.get(int(row["id"]))
        except Exception:
            allowed = None
        pairs = _word_measure_pairs(row, allowed=allowed)
        if not pairs:
            empty_line = doc.add_paragraph()
            _set_docx_run_font(empty_line.add_run("-"), tamil_font, size_pt=body_size)
            continue

        chunk_size = max(1, len(pairs)) if is_thermal else 9
        for chunk in _chunk_pairs(pairs, chunk_size):
            table = doc.add_table(rows=2, cols=len(chunk))
            table.autofit = True
            label_cells = table.rows[0].cells
            value_cells = table.rows[1].cells
            for col_idx, (label, value) in enumerate(chunk):
                p_label = label_cells[col_idx].paragraphs[0]
                _set_docx_run_font(p_label.add_run(str(label)), tamil_font, size_pt=label_size, bold=True)
                p_value = value_cells[col_idx].paragraphs[0]
                _set_docx_run_font(p_value.add_run(str(value)), tamil_font, size_pt=value_size, bold=True)
                if WD_ALIGN_PARAGRAPH is not None:
                    p_label.alignment = WD_ALIGN_PARAGRAPH.CENTER
                    p_value.alignment = WD_ALIGN_PARAGRAPH.CENTER

        if is_thermal:
            if row_req_text:
                req_line = doc.add_paragraph()
                _set_docx_run_font(req_line.add_run(f"Requirements : {row_req_text}"), tamil_font, size_pt=body_size + 1, bold=True)
            if row_notes_text:
                notes_line = doc.add_paragraph()
                _set_docx_run_font(notes_line.add_run(f"Notes : {row_notes_text}"), tamil_font, size_pt=body_size + 1, bold=True)

    if is_thermal and not measurements:
        delivery_date = _word_date_ddmmyyyy(_word_delivery_date(order))
        items_text, qty_total = _word_items_text_and_qty(order_items)
        req_text = _word_requirements(measurements)
        notes_text = _word_notes(order, measurements, order_items)
        head = doc.add_table(rows=1, cols=3)
        head.autofit = True
        head_cells = head.rows[0].cells
        _set_docx_run_font(head_cells[0].paragraphs[0].add_run(f"{_word_order_label(order)}:  {invoice_no}"), tamil_font, size_pt=body_size, bold=True)
        _set_docx_run_font(head_cells[1].paragraphs[0].add_run(f"ORDER  DATE:  {order_date}"), tamil_font, size_pt=body_size, bold=True)
        _set_docx_run_font(head_cells[2].paragraphs[0].add_run(f"DELIVERY  DATE:  {delivery_date}"), tamil_font, size_pt=body_size, bold=True)
        if WD_ALIGN_PARAGRAPH is not None:
            head_cells[0].paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.LEFT
            head_cells[1].paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER
            head_cells[2].paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.RIGHT

        rule = doc.add_paragraph()
        _set_docx_run_font(rule.add_run("-" * 90), tamil_font, size_pt=body_size)

        item_tbl = doc.add_table(rows=1, cols=2)
        item_cells = item_tbl.rows[0].cells
        _set_docx_run_font(item_cells[0].paragraphs[0].add_run(f"Items :  {items_text}"), tamil_font, size_pt=body_size, bold=True)
        _set_docx_run_font(item_cells[1].paragraphs[0].add_run(f"Qty:  {qty_total}"), tamil_font, size_pt=body_size, bold=True)
        if WD_ALIGN_PARAGRAPH is not None:
            item_cells[0].paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.LEFT
            item_cells[1].paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.RIGHT
        mtitle = doc.add_paragraph()
        _set_docx_run_font(mtitle.add_run("Measurements"), tamil_font, size_pt=body_size + 1, bold=True)
        empty_line = doc.add_paragraph()
        _set_docx_run_font(empty_line.add_run("-"), tamil_font, size_pt=body_size)
        if req_text:
            req_line = doc.add_paragraph()
            _set_docx_run_font(req_line.add_run(f"Requirements : {req_text}"), tamil_font, size_pt=body_size + 1, bold=True)
        if notes_text:
            notes_line = doc.add_paragraph()
            _set_docx_run_font(notes_line.add_run(f"Notes : {notes_text}"), tamil_font, size_pt=body_size + 1, bold=True)

    if not is_thermal:
        if req_text:
            req_line = doc.add_paragraph()
            _set_docx_run_font(req_line.add_run(f"Requirements : {req_text}"), tamil_font, size_pt=body_size + 1, bold=True)
        if notes_text:
            notes_line = doc.add_paragraph()
            _set_docx_run_font(notes_line.add_run(f"Notes : {notes_text}"), tamil_font, size_pt=body_size + 1, bold=True)

    doc.save(file_path)
    return file_path


def _render_order_print_tailor(order_id: int, paper: str = "a4"):
    conn = get_db()
    order = conn.execute(
        """
        SELECT orders.*, customers.name, customers.phone, customers.address
        FROM orders
        JOIN customers ON customers.id = orders.customer_id
        WHERE orders.id = ?
        """,
        (order_id,),
    ).fetchone()
    if not order:
        conn.close()
        return redirect(url_for("orders"))
    measurements = fetch_order_measurements(
        conn,
        int(order["customer_id"]),
        int(order["id"]),
        order["created_at"],
    )
    measurement_allowed = build_measurement_allowed_map(conn, measurements)
    items = conn.execute(
        "SELECT * FROM order_items WHERE order_id = ?",
        (order_id,),
    ).fetchall()
    conn.close()
    selected_item_type = request.args.get("item_type", "").strip().lower()
    if selected_item_type:
        items = [
            item for item in items
            if (item["item_type"] or "").strip().lower() == selected_item_type
        ]
        measurements = [
            row for row in measurements
            if selected_item_type in (row["kind"] or "").strip().lower()
        ]
        order = dict(order)
        order["notes"] = ""
    # Tailor slip is fixed to landscape text orientation for direct printer flow.
    is_landscape = True

    if request.method == "POST" or request.args.get("direct", "").strip() == "1":
        pdf_path = generate_order_pdf_80mm(
            order,
            measurements,
            items,
            mode="tailor",
            landscape=is_landscape,
            tailor_paper=paper,
        )
        ok, err = force_print_to_selected_printer(pdf_path, order_id, "tailor")
        if not ok:
            return jsonify({"ok": False, "message": err}), 500
        return jsonify({"ok": True, "message": "Sent to selected printer."})

    try:
        docx_path = generate_order_docx_tailor(order, measurements, items, paper=paper, measurement_allowed=measurement_allowed)
    except Exception as exc:
        return jsonify({"ok": False, "message": f"Tailor Word document was not generated: {exc}"}), 500

    download_requested = request.args.get("download", "").strip() == "1"
    preview_requested = request.args.get("preview", "").strip()
    # Default browser view for tailor slip. Use ?download=1 for file download.
    show_preview = (preview_requested != "0") and (not download_requested)
    if show_preview:
        preview_html = _build_order_word_html_tailor(order, measurements, items, paper=paper, measurement_allowed=measurement_allowed)
        return Response(preview_html, mimetype="text/html; charset=utf-8")

    if os.path.exists(docx_path):
        is_docx = str(docx_path).lower().endswith(".docx")
        out_name = f"order_{order_id}_tailor.docx" if is_docx else f"order_{order_id}_tailor.doc"
        mime = (
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
            if is_docx
            else "application/msword"
        )
        return send_file(
            docx_path,
            as_attachment=download_requested,
            download_name=out_name,
            mimetype=mime,
        )
    return jsonify({"ok": False, "message": "Tailor Word document was not generated."}), 500


@app.route("/orders/<int:order_id>/print/a4", methods=["GET", "POST"])
def order_print_a4(order_id: int):
    return _render_order_print_tailor(order_id, paper="a4")


@app.route("/orders/<int:order_id>/print/thermal", methods=["GET", "POST"])
def order_print_thermal(order_id: int):
    return _render_order_print_tailor(order_id, paper="thermal")


@app.route("/orders/<int:order_id>/print/customer", methods=["GET", "POST"])
def order_print_customer(order_id: int):
    def normalize_measure_type(raw_value: str | None) -> str:
        text = (raw_value or "").strip().lower()
        if not text:
            return ""
        base = text.split("-", 1)[0].strip()
        if base in {"s001", "shirt"}:
            return "shirt"
        if base in {"p001", "pant", "trouser", "jean", "jeans"}:
            return "pant"
        if base in {"coat", "blazer", "safari"}:
            return "coat"
        return base or text

    conn = get_db()
    order = conn.execute(
        """
        SELECT orders.*, customers.name, customers.phone, customers.address
        FROM orders
        JOIN customers ON customers.id = orders.customer_id
        WHERE orders.id = ?
        """,
        (order_id,),
    ).fetchone()
    if not order:
        conn.close()
        return redirect(url_for("orders"))
    measurements = fetch_order_measurements(
        conn,
        int(order["customer_id"]),
        int(order["id"]),
        order["created_at"],
    )
    order_type_lower = (order["order_type"] or "").strip().lower()
    material_items = conn.execute(
        """
        SELECT inventory.name AS item_type,
               order_material_items.qty,
               uoms.name AS uom_name,
               order_material_items.unit_price,
               order_material_items.line_total,
               'material' AS item_group
        FROM order_material_items
        JOIN inventory ON inventory.id = order_material_items.inventory_id
        LEFT JOIN uoms ON uoms.id = order_material_items.uom_id
        WHERE order_material_items.order_id = ?
        """,
        (order_id,),
    ).fetchall()
    if order_type_lower == "material":
        items = material_items
    else:
        tailoring_items = conn.execute(
            "SELECT item_type, qty, NULL AS uom_name, unit_price, line_total, 'tailoring' AS item_group FROM order_items WHERE order_id = ?",
            (order_id,),
        ).fetchall()
        if order_type_lower == "tailoring":
            delivered_types = {
                normalize_measure_type(m["kind"] if "kind" in m.keys() else "")
                for m in measurements
                if str(m["measure_status"] if "measure_status" in m.keys() else "").strip().lower() == "delivered"
            }
            delivered_types = {x for x in delivered_types if x}
            if delivered_types:
                tailoring_items = [
                    item for item in tailoring_items
                    if normalize_measure_type(item["item_type"] if "item_type" in item.keys() else "") in delivered_types
                ]
        # Customer copy should include tailoring + material items for mixed bills.
        items = list(tailoring_items) + list(material_items)
    conn.close()
    layout_value = request.args.get("layout", "").strip().lower()
    if layout_value in {"portrait", "vertical", "0", "false", "no"}:
        is_landscape = False
    elif layout_value in {"landscape", "horizontal", "1", "true", "yes"}:
        is_landscape = True
    else:
        is_landscape = False
    thermal_style_value = request.args.get("thermal_style", "").strip().lower()
    use_thermal_style = thermal_style_value in {"1", "true", "yes", "thermal"}
    render_mode = "tailor" if use_thermal_style else "customer"
    pdf_path = generate_order_pdf_80mm(order, measurements, items, mode=render_mode, landscape=is_landscape)
    if request.method == "POST" or request.args.get("direct", "").strip() == "1":
        ok, err = force_print_to_selected_printer(pdf_path, order_id, "customer")
        if not ok:
            return jsonify({"ok": False, "message": err}), 500
        return jsonify({"ok": True, "message": "Sent to selected printer."})
    if request.args.get("share", "").strip() != "1":
        process_post_print_actions(pdf_path, order_id, "customer")
    download_requested = request.args.get("download", "").strip() == "1"
    if os.path.exists(pdf_path):
        return send_file(
            pdf_path,
            as_attachment=download_requested,
            download_name=f"order_{order_id}_customer.pdf",
            mimetype="application/pdf",
        )
    return jsonify({"ok": False, "message": "Customer PDF was not generated."}), 500


@app.route("/orders/<int:order_id>/print/all/download")
def order_print_all_download(order_id: int):
    def normalize_measure_type(raw_value: str | None) -> str:
        text = (raw_value or "").strip().lower()
        if not text:
            return ""
        base = text.split("-", 1)[0].strip()
        if base in {"s001", "shirt"}:
            return "shirt"
        if base in {"p001", "pant", "trouser", "jean", "jeans"}:
            return "pant"
        if base in {"coat", "blazer", "safari"}:
            return "coat"
        return base or text

    conn = get_db()
    order = conn.execute(
        """
        SELECT orders.*, customers.name, customers.phone, customers.address
        FROM orders
        JOIN customers ON customers.id = orders.customer_id
        WHERE orders.id = ?
        """,
        (order_id,),
    ).fetchone()
    if not order:
        conn.close()
        return redirect(url_for("orders"))

    order_type_lower = (order["order_type"] or "").strip().lower()
    tailoring_items = conn.execute(
        "SELECT item_type, qty, NULL AS uom_name, unit_price, line_total, 'tailoring' AS item_group FROM order_items WHERE order_id = ?",
        (order_id,),
    ).fetchall()
    material_items = conn.execute(
        """
        SELECT inventory.name AS item_type,
               order_material_items.qty,
               uoms.name AS uom_name,
               order_material_items.unit_price,
               order_material_items.line_total,
               'material' AS item_group
        FROM order_material_items
        JOIN inventory ON inventory.id = order_material_items.inventory_id
        LEFT JOIN uoms ON uoms.id = order_material_items.uom_id
        WHERE order_material_items.order_id = ?
        """,
        (order_id,),
    ).fetchall()
    measurements = fetch_order_measurements(
        conn,
        int(order["customer_id"]),
        int(order["id"]),
        order["created_at"],
    )
    conn.close()

    layout_value = request.args.get("layout", "").strip().lower()
    is_landscape = layout_value in {"landscape", "horizontal", "1", "true", "yes"}
    modes = ["tailor", "customer"] if order_type_lower == "tailoring" else ["customer"]
    generated_files: list[tuple[str, str]] = []

    try:
        for mode in modes:
            mode_items = tailoring_items
            if mode == "customer":
                if order_type_lower == "material":
                    mode_items = material_items
                else:
                    if order_type_lower == "tailoring":
                        delivered_types = {
                            normalize_measure_type(m["kind"] if "kind" in m.keys() else "")
                            for m in measurements
                            if str(m["measure_status"] if "measure_status" in m.keys() else "").strip().lower() == "delivered"
                        }
                        delivered_types = {x for x in delivered_types if x}
                        if delivered_types:
                            mode_items = [
                                item for item in tailoring_items
                                if normalize_measure_type(item["item_type"] if "item_type" in item.keys() else "") in delivered_types
                            ]
                    mode_items = list(mode_items) + list(material_items)

            mode_landscape = is_landscape
            pdf_path = generate_order_pdf_80mm(order, measurements, mode_items, mode=mode, landscape=mode_landscape)
            out_name = f"order_{order_id}_{mode}.pdf"
            out_path = os.path.join(APP_DIR, "static", "order_pdfs", out_name)
            os.makedirs(os.path.dirname(out_path), exist_ok=True)
            shutil.copy2(pdf_path, out_path)
            generated_files.append((out_name, out_path))
    except Exception:
        return redirect(url_for("orders"))

    if not generated_files:
        return redirect(url_for("orders"))

    if len(generated_files) == 1:
        customer_url_params = {
            "order_id": order_id,
            "download": 1,
            "v": int(datetime.now().timestamp() * 1000),
        }
        if is_landscape:
            customer_url_params["layout"] = "landscape"
        return redirect(url_for("order_print_customer", **customer_url_params))

    return Response(
        f"""<!doctype html>
<html>
<head><meta charset="utf-8"><title>Downloading bills...</title></head>
<body>
<script>
  const urls = [
    "/orders/{order_id}/print/thermal?download=1{('&layout=landscape' if is_landscape else '')}",
    "/orders/{order_id}/print/customer?download=1{('&layout=landscape' if is_landscape else '')}"
  ];
  urls.forEach((url, idx) => {{
    setTimeout(() => {{
      const a = document.createElement("a");
      a.href = url;
      a.download = "";
      document.body.appendChild(a);
      a.click();
      a.remove();
    }}, idx * 450);
  }});
  setTimeout(() => {{ window.close(); }}, 1800);
</script>
</body>
</html>""",
        mimetype="text/html",
    )


@app.route("/orders/<int:order_id>/print/all/direct", methods=["POST"])
def order_print_all_direct(order_id: int):
    def normalize_measure_type(raw_value: str | None) -> str:
        text = (raw_value or "").strip().lower()
        if not text:
            return ""
        base = text.split("-", 1)[0].strip()
        if base in {"s001", "shirt"}:
            return "shirt"
        if base in {"p001", "pant", "trouser", "jean", "jeans"}:
            return "pant"
        if base in {"coat", "blazer", "safari"}:
            return "coat"
        return base or text

    conn = get_db()
    order = conn.execute(
        """
        SELECT orders.*, customers.name, customers.phone, customers.address
        FROM orders
        JOIN customers ON customers.id = orders.customer_id
        WHERE orders.id = ?
        """,
        (order_id,),
    ).fetchone()
    if not order:
        conn.close()
        return jsonify({"ok": False, "message": "Order not found."}), 404

    order_type = (order["order_type"] or "").strip()
    items = conn.execute(
        "SELECT *, NULL AS uom_name, unit_price, line_total, 'tailoring' AS item_group FROM order_items WHERE order_id = ?",
        (order_id,),
    ).fetchall()
    material_items = conn.execute(
        """
        SELECT inventory.name AS item_type,
               order_material_items.qty,
               uoms.name AS uom_name,
               order_material_items.unit_price,
               order_material_items.line_total,
               'material' AS item_group
        FROM order_material_items
        JOIN inventory ON inventory.id = order_material_items.inventory_id
        LEFT JOIN uoms ON uoms.id = order_material_items.uom_id
        WHERE order_material_items.order_id = ?
        """,
        (order_id,),
    ).fetchall()
    tailor_measurements = fetch_order_measurements(
        conn,
        int(order["customer_id"]),
        int(order["id"]),
        order["created_at"],
    )
    customer_measurements = fetch_order_measurements(
        conn,
        int(order["customer_id"]),
        int(order["id"]),
        order["created_at"],
    )
    conn.close()

    layout_value = request.args.get("layout", "").strip().lower()
    is_landscape = layout_value in {"landscape", "horizontal", "1", "true", "yes"}
    modes = ["customer"] if order_type.lower() != "tailoring" else ["tailor", "customer"]
    errors: list[str] = []

    for mode in modes:
        temp_pdf_path = ""
        measurements = tailor_measurements if mode == "tailor" else customer_measurements
        mode_items = items
        if mode == "customer" and order_type.lower() == "tailoring":
            delivered_types = {
                normalize_measure_type(m["kind"] if "kind" in m.keys() else "")
                for m in measurements
                if str(m["measure_status"] if "measure_status" in m.keys() else "").strip().lower() == "delivered"
            }
            delivered_types = {x for x in delivered_types if x}
            if delivered_types:
                mode_items = [
                    item for item in items
                    if normalize_measure_type(item["item_type"] if "item_type" in item.keys() else "") in delivered_types
                ]
        if mode == "customer":
            mode_items = list(mode_items) + list(material_items)
        try:
            mode_landscape = is_landscape
            generated_path = generate_order_pdf_80mm(order, measurements, mode_items, mode=mode, landscape=mode_landscape)
            fd, temp_pdf_path = tempfile.mkstemp(prefix=f"order_{order_id}_{mode}_", suffix=".pdf")
            os.close(fd)
            shutil.copy2(generated_path, temp_pdf_path)
            ok, err = force_print_to_selected_printer(temp_pdf_path, order_id, mode)
            if not ok:
                errors.append(f"{mode}: {err}")
        except Exception as ex:
            errors.append(f"{mode}: {ex}")
        finally:
            try:
                if temp_pdf_path and os.path.exists(temp_pdf_path):
                    os.remove(temp_pdf_path)
            except Exception:
                pass

    if errors:
        return jsonify({"ok": False, "message": "Print failed.", "errors": errors}), 500
    return jsonify({"ok": True, "message": "Sent to selected printer."})


@app.route("/orders/<int:order_id>/cancel", methods=["POST"])
def order_cancel(order_id: int):
    wants_json = (
        request.headers.get("X-Requested-With", "").lower() == "xmlhttprequest"
        or "application/json" in (request.headers.get("Accept") or "").lower()
    )
    conn = get_db()
    order = conn.execute(
        "SELECT id, status, inventory_applied FROM orders WHERE id = ?",
        (order_id,),
    ).fetchone()
    def with_cancelled_flag(url_value: str, value: str = "1") -> str:
        base = (url_value or "").strip()
        if not base:
            base = url_for("orders")
        if "cancelled=" in base:
            return base
        joiner = "&" if "?" in base else "?"
        return f"{base}{joiner}cancelled={value}"

    if not order:
        conn.close()
        if wants_json:
            return jsonify({"ok": False, "message": "Order not found."}), 404
        return redirect(with_cancelled_flag(url_for("orders"), "0"))
    if order["status"] == "Cancelled":
        conn.close()
        if wants_json:
            return jsonify({"ok": True, "message": "Bill already cancelled.", "status": "Cancelled"})
        return redirect(with_cancelled_flag(request.form.get("next") or request.referrer or url_for("orders"), "1"))

    if order["inventory_applied"]:
        items = conn.execute(
            "SELECT inventory_id, qty FROM order_material_items WHERE order_id = ?",
            (order_id,),
        ).fetchall()
        for item in items:
            inv = conn.execute(
                "SELECT qty FROM inventory WHERE id = ?",
                (item["inventory_id"],),
            ).fetchone()
            current_qty = float(inv["qty"] or 0) if inv else 0
            new_qty = current_qty + float(item["qty"] or 0)
            conn.execute(
                "UPDATE inventory SET qty = ?, updated_at = ? WHERE id = ?",
                (new_qty, now_str(), item["inventory_id"]),
            )
        conn.execute(
            "UPDATE orders SET inventory_applied = 0 WHERE id = ?",
            (order_id,),
        )

    conn.execute(
        "UPDATE orders SET status = ?, cancelled_at = ? WHERE id = ?",
        ("Cancelled", now_str(), order_id),
    )
    conn.commit()
    conn.close()
    if wants_json:
        return jsonify({"ok": True, "message": "Bill successfully cancelled.", "status": "Cancelled"})
    return redirect(with_cancelled_flag(request.form.get("next") or request.referrer or url_for("orders"), "1"))

@app.route("/orders/<int:order_id>/delete", methods=["POST"])
def order_delete(order_id: int):
    wants_json = (
        request.headers.get("X-Requested-With", "").lower() == "xmlhttprequest"
        or "application/json" in (request.headers.get("Accept") or "").lower()
    )
    conn = get_db()
    order = conn.execute(
        "SELECT id, customer_id, customer_display_id FROM orders WHERE id = ?",
        (order_id,),
    ).fetchone()
    if not order:
        conn.close()
        if wants_json:
            return jsonify({"ok": False, "message": "Order not found."}), 404
        return redirect(url_for("orders"))

    def safe_delete(table_name: str):
        if not db_table_exists(conn, table_name):
            return
        try:
            conn.execute(f"DELETE FROM {table_name} WHERE order_id = ?", (order_id,))
        except Exception as inner_ex:
            app.logger.warning("order_delete: cannot delete %s row for order %s; %s", table_name, order_id, inner_ex)

    try:
        order_customer_id = int(order["customer_id"] or 0) if order and order["customer_id"] is not None else 0
        order_customer_display_id = int(order["customer_display_id"] or 0) if order and order["customer_display_id"] is not None else 0
        # delete order and related order-dependent records (referential cleanup)
        safe_delete("order_items")
        safe_delete("order_material_items")
        safe_delete("measurements")
        safe_delete("pickups")
        safe_delete("order_images")
        safe_delete("order_notifications")
        conn.execute("DELETE FROM orders WHERE id = ?", (order_id,))
        if order_customer_id > 0:
            remaining_row = conn.execute(
                """
                SELECT COUNT(*) AS remaining_count
                FROM orders
                WHERE customer_id = ?
                   OR customer_display_id = ?
                """,
                (order_customer_id, order_customer_display_id or order_customer_id),
            ).fetchone()
            remaining_count = int(remaining_row["remaining_count"] or 0) if remaining_row else 0
            if remaining_count == 0:
                conn.execute("DELETE FROM customers WHERE id = ?", (order_customer_id,))
                reseed_identity_to_max(conn, "customers")
        resequence_orders(conn)
        conn.commit()
    except Exception as ex:
        conn.rollback()
        app.logger.exception("order_delete failed for order_id=%s", order_id)
        conn.close()
        if wants_json:
            return jsonify({"ok": False, "message": f"Unable to delete order: {ex}", "error": str(ex)}), 500
        return redirect(url_for("orders"))
    finally:
        if conn:
            conn.close()

    if wants_json:
        return jsonify({"ok": True, "message": "Order successfully deleted."})
    return redirect(url_for("orders"))

@app.route("/orders/delete", methods=["POST"])
def orders_bulk_delete():
    wants_json = (
        request.headers.get("X-Requested-With", "").lower() == "xmlhttprequest"
        or "application/json" in (request.headers.get("Accept") or "").lower()
    )
    payload = request.form.get("order_ids") or request.json.get("order_ids") if request.json else None
    if not payload:
        if wants_json:
            return jsonify({"ok": False, "message": "No order IDs provided."}), 400
        return redirect(url_for("orders"))

    if isinstance(payload, str):
        try:
            order_ids = [int(x) for x in payload.split(",") if x.strip()]
        except ValueError:
            order_ids = []
    elif isinstance(payload, list):
        order_ids = [int(x) for x in payload if isinstance(x, (int, str)) and str(x).strip().isdigit()]
    else:
        order_ids = []

    if not order_ids:
        if wants_json:
            return jsonify({"ok": False, "message": "No valid order IDs provided."}), 400
        return redirect(url_for("orders"))

    conn = get_db()
    try:
        q = ",".join("?" for _ in order_ids)

        def safe_bulk_delete(table_name: str):
            if not db_table_exists(conn, table_name):
                return
            try:
                conn.execute(f"DELETE FROM {table_name} WHERE order_id IN ({q})", order_ids)
            except Exception as inner_ex:
                app.logger.warning(
                    "orders_bulk_delete: cannot delete %s rows for orders %s; %s",
                    table_name,
                    order_ids,
                    inner_ex,
                )

        safe_bulk_delete("order_items")
        safe_bulk_delete("order_material_items")
        safe_bulk_delete("measurements")
        safe_bulk_delete("pickups")
        safe_bulk_delete("order_images")
        safe_bulk_delete("order_notifications")
        conn.execute(f"DELETE FROM orders WHERE id IN ({q})", order_ids)
        resequence_orders(conn)
        conn.commit()
    except Exception as exc:
        conn.rollback()
        app.logger.exception("orders_bulk_delete failed: %s", exc)
        if wants_json:
            return jsonify({"ok": False, "message": f"Unable to delete orders: {exc}"}), 500
        return redirect(url_for("orders"))
    finally:
        conn.close()

    if wants_json:
        return jsonify({"ok": True, "message": "Orders successfully deleted."})
    return redirect(url_for("orders"))

STAFF_TYPES = ("Full Time", "Part Time")
STAFF_STATUSES = ("Active", "Working", "Inactive")


def selected_workspace() -> str:
    requested_workspace = request.args.get("workspace")
    if requested_workspace in {"textile", "showroom"}:
        return requested_workspace
    active_workspace = session.get("workspace_mode")
    if active_workspace in {"textile", "showroom"}:
        return active_workspace
    return "showroom"


def workspace_display_name(workspace: str) -> str:
    return "Textile Manufacturing" if workspace == "textile" else "Textile Showroom"


def expense_vendor_names(conn) -> list[str]:
    rows = conn.execute(
        "SELECT DISTINCT name FROM vendors "
        "WHERE name IS NOT NULL AND LTRIM(RTRIM(name)) <> '' ORDER BY name"
    ).fetchall()
    return [str(row["name"]) for row in rows]


def current_month_bounds():
    month_start = datetime.now().date().replace(day=1)
    if month_start.month == 12:
        next_month_start = month_start.replace(year=month_start.year + 1, month=1)
    else:
        next_month_start = month_start.replace(month=month_start.month + 1)
    return month_start, next_month_start


def staff_compensation(monthly_salary, attendance_summary):
    salary = Decimal(str(monthly_salary or 0))
    marked_days = int(attendance_summary.get("marked_days") or 0)
    present_days = int(attendance_summary.get("present_days") or 0)
    deductions = Decimal(str(attendance_summary.get("deductions") or 0))
    percentage = round(present_days * 100 / marked_days, 2) if marked_days else None
    prorated_salary = salary * present_days / marked_days if marked_days else salary
    final_salary = max(prorated_salary - deductions, Decimal("0"))
    return {
        "attendance_percentage": percentage,
        "present_days": present_days,
        "marked_days": marked_days,
        "monthly_deductions": float(deductions),
        "final_salary": final_salary.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP),
    }


def enrich_staff_rows(rows, attendance_summary):
    employees = []
    for row in rows:
        employee = dict(row)
        employee.update(
            staff_compensation(
                employee["initial_salary"],
                attendance_summary.get(int(employee["id"]), {}),
            )
        )
        employees.append(employee)
    return employees


def staff_month_attendance_summary(conn, staff_id: int, month_start, next_month_start):
    return conn.execute(
        """
        SELECT COUNT(*) AS marked_days,
               SUM(CASE WHEN status = 'Present' THEN 1 ELSE 0 END) AS present_days,
               SUM(CASE WHEN deduction_applied = 1 THEN deduction_amount ELSE 0 END) AS deductions
        FROM staff_attendance
        WHERE staff_id = ? AND attendance_date >= ? AND attendance_date < ?
        """,
        (staff_id, month_start, next_month_start),
    ).fetchone()


def salary_record_month(value):
    if isinstance(value, datetime):
        return date(value.year, value.month, 1)
    if isinstance(value, date):
        return date(value.year, value.month, 1)
    parsed_date = date.fromisoformat(str(value)[:10])
    return date(parsed_date.year, parsed_date.month, 1)


def month_bounds(month_start):
    if month_start.month == 12:
        return month_start, month_start.replace(year=month_start.year + 1, month=1)
    return month_start, month_start.replace(month=month_start.month + 1)


def recalculate_salary_expenses(
    conn,
    workspace: str,
    staff_ids=None,
    staff_codes=None,
    attendance_period=None,
):
    query = """
        SELECT s.expense_id, s.staff_no, e.created_at,
               t.id AS staff_id, t.initial_salary
        FROM salaries s
        JOIN expenses e ON e.id = s.expense_id
        JOIN tailors t
          ON t.tailor_code = s.staff_no AND t.workspace = e.workspace
        WHERE e.workspace = ?
    """
    params = [workspace]
    if staff_ids is not None:
        if not staff_ids:
            return
        query += " AND t.id IN ({})".format(", ".join("?" for _ in staff_ids))
        params.extend(staff_ids)
    if staff_codes is not None:
        if not staff_codes:
            return
        query += " AND s.staff_no IN ({})".format(", ".join("?" for _ in staff_codes))
        params.extend(staff_codes)

    month_filter = salary_record_month(attendance_period) if attendance_period else None
    salary_rows = conn.execute(query, tuple(params)).fetchall()
    attendance_cache = {}
    for row in salary_rows:
        payment_month = salary_record_month(row["created_at"])
        if month_filter and payment_month != month_filter:
            continue
        cache_key = (int(row["staff_id"]), payment_month)
        if cache_key not in attendance_cache:
            month_start, next_month_start = month_bounds(payment_month)
            attendance = staff_month_attendance_summary(
                conn, cache_key[0], month_start, next_month_start
            )
            attendance_cache[cache_key] = dict(attendance or {})
        salary_amount = staff_compensation(
            row["initial_salary"], attendance_cache[cache_key]
        )["final_salary"]
        conn.execute(
            "UPDATE expenses SET amount = ? WHERE id = ? AND workspace = ?",
            (salary_amount, row["expense_id"], workspace),
        )
        conn.execute(
            "UPDATE salaries SET salary_amount = ? WHERE expense_id = ?",
            (salary_amount, row["expense_id"]),
        )


def workspace_attendance_summary(conn, workspace: str, month_start, next_month_start):
    rows = conn.execute(
        """
        SELECT a.staff_id,
               COUNT(*) AS marked_days,
               SUM(CASE WHEN a.status = 'Present' THEN 1 ELSE 0 END) AS present_days,
               SUM(CASE WHEN a.deduction_applied = 1 THEN a.deduction_amount ELSE 0 END) AS deductions
        FROM staff_attendance a
        JOIN tailors t ON t.id = a.staff_id
        WHERE t.workspace = ? AND a.attendance_date >= ? AND a.attendance_date < ?
        GROUP BY a.staff_id
        """,
        (workspace, month_start, next_month_start),
    ).fetchall()
    return {int(row["staff_id"]): dict(row) for row in rows}


def validate_staff_form():
    fields = {
        "name": request.form.get("name", "").strip(),
        "role": request.form.get("role", "").strip(),
        "phone": request.form.get("phone", "").strip(),
        "status": request.form.get("status", "Active").strip() or "Active",
        "staff_type": request.form.get("staff_type", "").strip(),
        "initial_salary": request.form.get("initial_salary", "").strip(),
        "joining_date": request.form.get("joining_date", "").strip(),
    }
    if not fields["name"] or not fields["role"] or not fields["phone"]:
        return None, "Name, role, and phone are required."
    if len(fields["name"]) > 255 or len(fields["role"]) > 100 or len(fields["phone"]) > 50:
        return None, "Name, role, or phone exceeds the supported length."
    if not is_valid_phone(fields["phone"]):
        return None, "Phone number can contain only digits and leading +."
    if fields["status"] not in STAFF_STATUSES:
        return None, "Select a valid staff status."
    if fields["staff_type"] not in STAFF_TYPES:
        return None, "Select a valid staff type."
    try:
        salary = Decimal(fields["initial_salary"])
        if (
            not salary.is_finite()
            or salary < 0
            or salary > Decimal("9999999999.99")
            or salary != salary.quantize(Decimal("0.01"))
        ):
            raise InvalidOperation
    except (InvalidOperation, ValueError):
        return None, "Enter a valid non-negative initial salary."
    try:
        joining_date = datetime.strptime(fields["joining_date"], "%Y-%m-%d").date()
    except ValueError:
        return None, "Enter a valid joining date."
    fields["initial_salary"] = salary
    fields["joining_date"] = joining_date
    return fields, None


@app.route("/tailors")
def tailors():
    workspace = selected_workspace()
    conn = get_db()
    month_start, next_month_start = current_month_bounds()
    rows = conn.execute(
        """
        SELECT
            t.id,
            t.tailor_code,
            t.name,
            t.role,
            t.staff_type,
            t.initial_salary
        FROM tailors t
        WHERE t.workspace = ?
        ORDER BY t.id DESC
        """,
        (workspace,),
    ).fetchall()
    attendance_summary = workspace_attendance_summary(
        conn, workspace, month_start, next_month_start
    )
    conn.close()
    staff_rows = enrich_staff_rows(rows, attendance_summary)
    workspace_label = workspace_display_name(workspace)
    return render_template(
        "tailors.html",
        tailors=staff_rows,
        title="Employees",
        employee_workspace=workspace,
        employee_workspace_label=workspace_label,
        attendance_month=month_start.strftime("%B %Y"),
    )


def _attendance_page(workspace: str, attendance_date, saved: bool = False, error: str = ""):
    conn = get_db()
    rows = conn.execute(
        """
        SELECT t.id, t.tailor_code, t.name, t.role, t.staff_type,
               a.status, a.deduction_applied, a.deduction_amount
        FROM tailors t
        LEFT JOIN staff_attendance a
          ON a.staff_id = t.id AND a.attendance_date = ?
        WHERE t.workspace = ? AND t.status IN ('Active', 'Working')
        ORDER BY t.name
        """,
        (attendance_date, workspace),
    ).fetchall()
    conn.close()
    return render_template(
        "attendance.html",
        staff=rows,
        att_date=attendance_date.strftime("%Y-%m-%d"),
        today_iso=datetime.now().date().strftime("%Y-%m-%d"),
        saved=saved,
        error=error,
        employee_workspace=workspace,
        employee_workspace_label=workspace_display_name(workspace),
    )


@app.route("/attendance")
def attendance():
    workspace = selected_workspace()
    date_text = request.args.get("date", "").strip()
    try:
        attendance_date = datetime.strptime(date_text, "%Y-%m-%d").date() if date_text else datetime.now().date()
    except ValueError:
        return _attendance_page(
            workspace, datetime.now().date(), error="Select a valid attendance date."
        )
    if attendance_date > datetime.now().date():
        return _attendance_page(
            workspace, datetime.now().date(), error="Attendance cannot be recorded for a future date."
        )
    return _attendance_page(
        workspace,
        attendance_date,
        saved=request.args.get("saved") == "1",
    )


@app.route("/attendance/save", methods=["POST"])
def attendance_save():
    workspace = selected_workspace()
    try:
        attendance_date = datetime.strptime(
            request.form.get("attendance_date", ""), "%Y-%m-%d"
        ).date()
    except ValueError:
        return _attendance_page(
            workspace, datetime.now().date(), error="Select a valid attendance date."
        )
    if attendance_date > datetime.now().date():
        return _attendance_page(
            workspace, datetime.now().date(), error="Attendance cannot be recorded for a future date."
        )

    staff_ids = request.form.getlist("staff_ids")
    if not staff_ids:
        return _attendance_page(
            workspace, attendance_date, error="No employees were submitted for attendance."
        )
    try:
        normalized_staff_ids = [int(raw_staff_id) for raw_staff_id in staff_ids]
    except ValueError:
        return _attendance_page(
            workspace, attendance_date, error="Invalid employee selected."
        )
    if any(staff_id < 1 for staff_id in normalized_staff_ids):
        return _attendance_page(
            workspace, attendance_date, error="Invalid employee selected."
        )
    if len(set(normalized_staff_ids)) != len(normalized_staff_ids):
        return _attendance_page(
            workspace, attendance_date, error="An employee was submitted more than once."
        )

    conn = get_db()
    try:
        for staff_id in normalized_staff_ids:
            employee = conn.execute(
                "SELECT id FROM tailors WHERE id = ? AND workspace = ? "
                "AND status IN ('Active', 'Working')",
                (staff_id, workspace),
            ).fetchone()
            if not employee:
                conn.rollback()
                abort(400)

            status = request.form.get(f"status_{staff_id}", "")
            if status not in {"Present", "Absent"}:
                conn.rollback()
                return _attendance_page(
                    workspace, attendance_date, error="Select Present or Absent for every employee."
                )
            deduction_applied = request.form.get(f"deduction_applied_{staff_id}") == "1"
            raw_deduction = request.form.get(f"deduction_amount_{staff_id}", "0").strip() or "0"
            try:
                deduction = Decimal(raw_deduction)
                if (
                    not deduction.is_finite()
                    or deduction < 0
                    or deduction > Decimal("9999999999.99")
                    or deduction != deduction.quantize(Decimal("0.01"))
                ):
                    raise InvalidOperation
                if deduction_applied and deduction <= 0:
                    raise InvalidOperation
            except (InvalidOperation, ValueError):
                conn.rollback()
                return _attendance_page(
                    workspace, attendance_date, error="Enter a positive amount for each applied deduction."
                )
            if status == "Absent" and not deduction_applied:
                conn.rollback()
                return _attendance_page(
                    workspace,
                    attendance_date,
                    error="A deduction must be applied for an absent employee.",
                )
            conn.execute(
                """
                IF EXISTS (
                    SELECT 1 FROM staff_attendance WITH (UPDLOCK, HOLDLOCK)
                    WHERE staff_id = ? AND attendance_date = ?
                )
                BEGIN
                    UPDATE staff_attendance
                    SET status = ?, deduction_applied = ?, deduction_amount = ?
                    WHERE staff_id = ? AND attendance_date = ?
                END
                ELSE
                BEGIN
                    INSERT INTO staff_attendance (
                        staff_id, attendance_date, status, deduction_applied, deduction_amount
                    ) VALUES (?, ?, ?, ?, ?)
                END
                """,
                (
                    staff_id,
                    attendance_date,
                    status,
                    deduction_applied,
                    deduction if deduction_applied else Decimal("0"),
                    staff_id,
                    attendance_date,
                    staff_id,
                    attendance_date,
                    status,
                    deduction_applied,
                    deduction if deduction_applied else Decimal("0"),
                ),
            )
        recalculate_salary_expenses(
            conn,
            workspace,
            staff_ids=normalized_staff_ids,
            attendance_period=attendance_date,
        )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
    return redirect(
        url_for("attendance", workspace=workspace, date=attendance_date.isoformat(), saved=1)
    )


@app.route("/tailors/<int:tailor_id>")
def tailor_detail(tailor_id: int):
    workspace = selected_workspace()
    conn = get_db()
    tailor = conn.execute(
        "SELECT * FROM tailors WHERE id = ? AND workspace = ?",
        (tailor_id, workspace),
    ).fetchone()
    if not tailor:
        conn.close()
        abort(404)

    orders = []
    measurements = []
    month_start, next_month_start = current_month_bounds()
    attendance = staff_month_attendance_summary(
        conn, tailor["id"], month_start, next_month_start
    )
    compensation = staff_compensation(
        tailor["initial_salary"], dict(attendance or {})
    )
    if workspace == "showroom":
        orders = conn.execute(
            """
            SELECT DISTINCT o.*, c.name AS customer_name, c.phone AS customer_phone
            FROM orders o
            JOIN customers c ON c.id = o.customer_id
            JOIN order_items oi ON oi.order_id = o.id
            JOIN measurements m ON m.customer_id = o.customer_id
            WHERE m.assigned_tailor = ?
              AND m.assigned_tailor IS NOT NULL
              AND m.assigned_tailor != ''
              AND m.kind LIKE '%' || oi.item_type || '%'
            ORDER BY o.created_at DESC
            """,
            (tailor["name"],),
        ).fetchall()
        measurements = conn.execute(
            """
            SELECT m.*, c.name AS customer_name, c.phone AS customer_phone
            FROM measurements m
            JOIN customers c ON c.id = m.customer_id
            WHERE m.assigned_tailor = ?
            ORDER BY m.created_at DESC
            """,
            (tailor["name"],),
        ).fetchall()
    conn.close()
    return render_template(
        "tailor_detail.html",
        tailor=tailor,
        orders=orders,
        measurements=measurements,
        employee_compensation=compensation,
        employee_division=workspace_display_name(workspace),
        attendance_month=month_start.strftime("%B %Y"),
        title="Employee Details",
        employee_workspace=workspace,
    )


@app.route("/tailors/add", methods=["GET", "POST"])
def tailor_add():
    workspace = selected_workspace()
    if request.method == "POST":
        fields, error = validate_staff_form()
        if error:
            conn = get_db()
            tailor_code = generate_tailor_code(conn)
            conn.close()
            return render_template(
                "tailor_add.html",
                tailor_code=tailor_code,
                title="Add Employee",
                error=error,
                employee_workspace=workspace,
                staff_types=STAFF_TYPES,
                staff_type=request.form.get("staff_type", ""),
                initial_salary=request.form.get("initial_salary", ""),
                joining_date=request.form.get("joining_date", ""),
            )
        conn = get_db()
        try:
            cur = conn.execute(
                """
                INSERT INTO tailors (
                    tailor_code, name, role, phone, status, team, workspace,
                    staff_type, initial_salary, joining_date
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    None,
                    fields["name"],
                    fields["role"],
                    fields["phone"],
                    fields["status"],
                    fields["role"],
                    workspace,
                    fields["staff_type"],
                    fields["initial_salary"],
                    fields["joining_date"],
                ),
            )
            tailor_id = cur.lastrowid
            if tailor_id is None:
                raise ValueError("Failed to generate tailor ID.")
            tailor_code = next_staff_code_for_role(conn, fields["role"])
            conn.execute(
                "UPDATE tailors SET tailor_code = ? WHERE id = ? AND workspace = ?",
                (tailor_code, int(tailor_id), workspace),
            )
            conn.commit()
            return redirect(url_for("tailors", workspace=workspace))
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    conn = get_db()
    tailor_code = generate_tailor_code(conn)
    conn.close()
    return render_template(
        "tailor_add.html",
        tailor_code=tailor_code,
        title="Add Employee",
        employee_workspace=workspace,
        staff_types=STAFF_TYPES,
        staff_type="Full Time",
        initial_salary="",
        joining_date="",
    )


@app.route("/tailors/edit/<int:tailor_id>", methods=["GET", "POST"])
def tailor_edit(tailor_id):
    workspace = selected_workspace()
    conn = get_db()
    tailor = conn.execute(
        "SELECT * FROM tailors WHERE id = ? AND workspace = ?",
        (tailor_id, workspace),
    ).fetchone()
    if not tailor:
        conn.close()
        abort(404)

    if request.method == "POST":
        fields, error = validate_staff_form()
        if error:
            conn.close()
            return render_template(
                "tailor_edit.html",
                tailor=tailor,
                title="Edit Employee",
                error=error,
                employee_workspace=workspace,
                staff_types=STAFF_TYPES,
                staff_type=request.form.get("staff_type", tailor["staff_type"]),
                initial_salary=request.form.get("initial_salary", tailor["initial_salary"]),
                joining_date=request.form.get("joining_date", ""),
            )
        existing_code = str(tailor["tailor_code"] or "").strip()
        expected_prefix = _staff_prefix(fields["role"])
        staff_code = (
            existing_code
            if existing_code.startswith(expected_prefix)
            else next_staff_code_for_role(conn, fields["role"])
        )
        if existing_code and existing_code != staff_code:
            conn.execute(
                "UPDATE salaries SET staff_no = ? WHERE staff_no = ?",
                (staff_code, existing_code),
            )
        conn.execute(
            """
            UPDATE tailors
            SET tailor_code = ?, name = ?, role = ?, phone = ?, status = ?, team = ?,
                staff_type = ?, initial_salary = ?, joining_date = ?
            WHERE id = ? AND workspace = ?
            """,
            (
                staff_code,
                fields["name"],
                fields["role"],
                fields["phone"],
                fields["status"],
                fields["role"],
                fields["staff_type"],
                fields["initial_salary"],
                fields["joining_date"],
                tailor_id,
                workspace,
            ),
        )
        recalculate_salary_expenses(
            conn, workspace, staff_codes=[staff_code]
        )
        conn.commit()
        conn.close()
        return redirect(url_for("tailors", workspace=workspace))

    joining_date = tailor["joining_date"]
    return render_template(
        "tailor_edit.html",
        tailor=tailor,
        title="Edit Employee",
        employee_workspace=workspace,
        staff_types=STAFF_TYPES,
        staff_type=tailor["staff_type"],
        initial_salary=tailor["initial_salary"],
        joining_date=joining_date.strftime("%Y-%m-%d") if joining_date else "",
    )


@app.route("/tailors/delete/<int:tailor_id>", methods=["POST"])
def tailor_delete(tailor_id):
    workspace = selected_workspace()
    conn = get_db()
    try:
        conn.execute(
            """
            DELETE a
            FROM staff_attendance a
            WHERE a.staff_id = ?
              AND EXISTS (
                  SELECT 1 FROM tailors t
                  WHERE t.id = a.staff_id AND t.workspace = ?
              )
            """,
            (tailor_id, workspace),
        )
        conn.execute(
            "DELETE FROM tailors WHERE id = ? AND workspace = ?",
            (tailor_id, workspace),
        )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
    return redirect(url_for("tailors", workspace=workspace))


@app.route("/customers")
def customers():
    q = request.args.get("q", "").strip()
    sort = request.args.get("sort", "last_ordered").strip()
    direction = request.args.get("dir", "desc").strip().lower()
    direction = "asc" if direction == "asc" else "desc"
    sort_map = {
        "name": "c.name",
        "phone": "c.phone",
        "last_ordered": "last_ordered",
    }
    sort_col = sort_map.get(sort, "last_ordered")
    conn = get_db()
    base_sql = """
        SELECT
            c.*,
            (
                SELECT MAX(o.created_at)
                FROM orders o
                WHERE o.customer_id = c.id
                   OR o.customer_display_id = c.id
            ) AS last_ordered
        FROM customers c
    """
    params = []
    if q:
        base_sql += " WHERE c.name LIKE ? OR c.phone LIKE ?"
        params.extend([f"%{q}%", f"%{q}%"])
    if sort_col == "last_ordered":
        base_sql += f" ORDER BY last_ordered {direction} NULLS LAST"
    else:
        base_sql += f" ORDER BY {sort_col} {direction}"
    rows = conn.execute(base_sql, params).fetchall()
    conn.close()
    rows = [dict(row) for row in rows]
    for row in rows:
        row["display_id"] = customer_display_id(int(row["id"]))
    return render_template(
        "customers.html",
        customers=rows,
        q=q,
        sort=sort,
        direction=direction,
    )


@app.route("/customers/<int:customer_id>", methods=["GET", "POST"])
def customer_detail(customer_id: int):
    allowed_payment_methods = {"Not Paid", "Cash", "GPay", "Card"}
    allowed_measure_statuses = {"In-Progress", "Completed", "Delivered", "Cancelled"}

    def derive_order_status_from_measure_statuses(status_rows) -> str:
        status_set = {
            str(row[0]).strip()
            for row in status_rows
            if str(row[0] or "").strip() in allowed_measure_statuses
        }
        if not status_set:
            return "In-Progress"
        if "In-Progress" in status_set:
            return "In-Progress"
        active_set = {s for s in status_set if s != "Cancelled"}
        if not active_set:
            return "Cancelled"
        if active_set == {"Delivered"}:
            return "Delivered"
        if active_set.issubset({"Completed", "Delivered"}):
            return "Completed"
        return "In-Progress"

    def derive_order_status_from_status_values(status_values: list[str]) -> str:
        normalized = [str(value or "").strip() for value in status_values if str(value or "").strip() in allowed_measure_statuses]
        if not normalized:
            return "In-Progress"
        if "In-Progress" in normalized:
            return "In-Progress"
        active_set = {status for status in normalized if status != "Cancelled"}
        if not active_set:
            return "Cancelled"
        if active_set == {"Delivered"}:
            return "Delivered"
        if active_set.issubset({"Completed", "Delivered"}):
            return "Completed"
        return "In-Progress"

    def type_to_code(type_key: str, used_codes: set[str] | None = None) -> str:
        used_codes = used_codes or set()
        base = "".join(ch for ch in str(type_key or "").strip().title() if ch.isalnum())
        if not base:
            return ""
        if len(base) == 1:
            return base.upper()
        candidate_lengths = [2, 3, len(base)]
        for length in candidate_lengths:
            candidate = base[:length]
            if candidate not in used_codes:
                return candidate
        suffix = 2
        while f"{base[:2]}{suffix}" in used_codes:
            suffix += 1
        return f"{base[:2]}{suffix}"

    def with_payment_method(notes_text: str | None, method: str) -> str | None:
        cleaned = []
        for raw_line in str(notes_text or "").splitlines():
            line = raw_line.strip()
            if not line:
                continue
            if line.lower().startswith("payment method:"):
                continue
            cleaned.append(line)
        cleaned.insert(0, f"Payment method: {method}")
        return "\n".join(cleaned) if cleaned else None

    def with_measure_dates(notes_text: str | None, completed_date: str | None, delivery_date: str | None) -> str | None:
        kept: list[str] = []
        for raw_line in str(notes_text or "").splitlines():
            line = raw_line.strip()
            if not line:
                continue
            low = line.lower()
            if low.startswith("completed date:"):
                continue
            if low.startswith("delivery date:"):
                continue
            kept.append(line)
        prefix: list[str] = []
        if completed_date:
            prefix.append(f"Completed date: {completed_date}")
        if delivery_date:
            prefix.append(f"Delivery date: {delivery_date}")
        merged = prefix + kept
        return "\n".join(merged) if merged else None

    def extract_measure_dates(notes_text: str | None) -> tuple[str | None, str | None]:
        completed_date = None
        delivery_date = None
        for raw_line in str(notes_text or "").splitlines():
            line = raw_line.strip()
            if not line or ":" not in line:
                continue
            key, value = line.split(":", 1)
            key_low = key.strip().lower()
            val = value.strip()
            if not val:
                continue
            if key_low == "completed date":
                completed_date = val
            elif key_low == "delivery date":
                delivery_date = val
        return completed_date, delivery_date

    def apply_order_payment_updates(
        order_id_value: int,
        payment_method_value: str,
        payment_amount_value: float | None,
    ) -> None:
        current_payment = conn.execute(
            """
            SELECT paid_at, paid_amount, total_amount, advance_amount, notes,
                   discount_amount, taxable_amount, gst_amount, gst_percent
            FROM orders
            WHERE id = ?
              AND (customer_id = ? OR customer_display_id = ?)
            """,
            (order_id_value, customer_id, customer_id),
        ).fetchone()
        if not current_payment:
            return

        paid_at_value = current_payment["paid_at"]
        existing_paid_value = float(current_payment["paid_amount"] or 0)
        advance_amount_value = float(current_payment["advance_amount"] or 0)
        total_amount_value = float(current_payment["total_amount"] or 0)
        gst_amount_value = float(current_payment["gst_amount"] or 0)
        taxable_amount_value = float(current_payment["taxable_amount"] or max(total_amount_value - gst_amount_value, 0))
        stored_discount_value = float(current_payment["discount_amount"] or 0)
        gst_percent_value = float(current_payment["gst_percent"] or 0)
        subtotal_amount_value = max(taxable_amount_value + stored_discount_value, 0)

        next_financials = build_order_financial_snapshot(
            subtotal_amount_value,
            stored_discount_value,
            gst_percent_value,
        )
        if "discount" in request.form or "discount_type" in request.form:
            next_discount_amount = resolve_existing_order_discount_amount(
                request.form.get("discount"),
                request.form.get("discount_type"),
                subtotal_amount_value,
            )
            next_financials = build_order_financial_snapshot(
                subtotal_amount_value,
                next_discount_amount,
                gst_percent_value,
            )

        remaining_value = max(next_financials["total_amount"] - advance_amount_value - existing_paid_value, 0)

        normalized_payment_amount = payment_amount_value
        if normalized_payment_amount is not None and normalized_payment_amount < 0:
            normalized_payment_amount = None
        if normalized_payment_amount is not None:
            normalized_payment_amount = min(normalized_payment_amount, remaining_value)

        next_paid_amount = existing_paid_value + (normalized_payment_amount or 0)
        if normalized_payment_amount is not None and normalized_payment_amount > 0 and not paid_at_value:
            paid_at_value = now_str()

        updated_notes = with_payment_method(current_payment["notes"], payment_method_value)
        conn.execute(
            """
            UPDATE orders
            SET paid_amount = ?, paid_at = ?, notes = ?,
                discount_amount = ?, taxable_amount = ?, gst_amount = ?,
                cgst_amount = ?, sgst_amount = ?, total_amount = ?
            WHERE id = ?
              AND (customer_id = ? OR customer_display_id = ?)
            """,
            (
                next_paid_amount,
                paid_at_value,
                updated_notes,
                next_financials["discount_amount"],
                next_financials["taxable_amount"],
                next_financials["gst_amount"],
                next_financials["cgst_amount"],
                next_financials["sgst_amount"],
                next_financials["total_amount"],
                order_id_value,
                customer_id,
                customer_id,
            ),
        )

    conn = get_db()
    if request.method == "POST":
        source = (request.form.get("source") or request.args.get("source") or "").strip().lower()
        if source not in {"orders", "customers"}:
            source = ""
        order_status = request.form.get("order_status", "").strip()
        order_id = request.form.get("order_id", "").strip()
        measurement_save_id = request.form.get("measurement_save_id", "").strip()
        payment_method = request.form.get("payment_method", "").strip()
        if payment_method not in allowed_payment_methods:
            payment_method = "Not Paid"
        paid_amount_raw = request.form.get("paid_amount", "").strip()
        payment_amount = None
        if paid_amount_raw:
            try:
                payment_amount = float(paid_amount_raw)
            except ValueError:
                payment_amount = None
        measurement_cancel_id = request.form.get("measurement_cancel_id", "").strip()
        if measurement_cancel_id.isdigit() and order_id.isdigit():
            measurement_id = int(measurement_cancel_id)
            target_order_id = int(order_id)
            measurement_row = conn.execute(
                """
                SELECT id, order_id, notes
                FROM measurements
                WHERE id = ?
                  AND customer_id = ?
                """,
                (measurement_id, customer_id),
            ).fetchone()
            if measurement_row and (
                measurement_row["order_id"] is None or int(measurement_row["order_id"]) == target_order_id
            ):
                updated_measure_notes = with_measure_dates(
                    measurement_row["notes"] if measurement_row else None,
                    None,
                    None,
                )
                conn.execute(
                    "UPDATE measurements SET measure_status = ?, notes = ? WHERE id = ?",
                    ("Cancelled", updated_measure_notes, measurement_id),
                )
                status_rows = conn.execute(
                    """
                    SELECT DISTINCT LTRIM(RTRIM(ISNULL(measure_status, '')))
                    FROM measurements
                    WHERE order_id = ?
                    """,
                    (target_order_id,),
                ).fetchall()
                derived_order_status = derive_order_status_from_measure_statuses(status_rows)
                current_order = conn.execute(
                    "SELECT status, completed_at, delivered_at FROM orders WHERE id = ?",
                    (target_order_id,),
                ).fetchone()
                previous_status = (current_order["status"] or "").strip() if current_order else ""
                completed_at = current_order["completed_at"] if current_order else None
                delivered_at = current_order["delivered_at"] if current_order else None
                if derived_order_status in {"Completed", "Delivered"}:
                    status_now = now_str()
                    completed_at = completed_at or status_now
                    delivered_at = delivered_at or status_now
                conn.execute(
                    """
                    UPDATE orders
                    SET status = ?, completed_at = ?, delivered_at = ?
                    WHERE id = ?
                      AND (customer_id = ? OR customer_display_id = ?)
                    """,
                    (derived_order_status, completed_at, delivered_at, target_order_id, customer_id, customer_id),
                )
                sync_completed_notification(conn, target_order_id, previous_status, derived_order_status, completed_at)
                conn.commit()
            conn.close()
            return redirect(
                url_for(
                    "customer_detail",
                    customer_id=customer_id,
                    order_id=order_id,
                    saved="1",
                    source=source,
                )
            )
        if measurement_save_id.isdigit() and order_id.isdigit():
            measurement_id = int(measurement_save_id)
            target_order_id = int(order_id)
            current_order_status_row = conn.execute(
                "SELECT status FROM orders WHERE id = ? AND (customer_id = ? OR customer_display_id = ?)",
                (target_order_id, customer_id, customer_id),
            ).fetchone()
            if current_order_status_row and (str(current_order_status_row["status"] or "").strip() == "Cancelled"):
                conn.close()
                return redirect(
                    url_for(
                        "customer_detail",
                        customer_id=customer_id,
                        order_id=order_id,
                        cancelled="1",
                        source=source,
                    )
                )
            measurement_status = request.form.get(f"measurement_status_{measurement_id}", "").strip()
            if measurement_status not in allowed_measure_statuses:
                measurement_status = "In-Progress"
            measurement_row = conn.execute(
                """
                SELECT id, order_id
                FROM measurements
                WHERE id = ?
                  AND customer_id = ?
                """,
                (measurement_id, customer_id),
            ).fetchone()
            if measurement_row and (
                measurement_row["order_id"] is None or int(measurement_row["order_id"]) == target_order_id
            ):
                measurement_date = None
                if measurement_status in {"Completed", "Delivered"}:
                    measurement_date = datetime.now().date().isoformat()
                existing_measure = conn.execute(
                    "SELECT notes FROM measurements WHERE id = ?",
                    (measurement_id,),
                ).fetchone()
                current_completed_date, current_delivery_date = extract_measure_dates(
                    existing_measure["notes"] if existing_measure else None
                )
                next_completed_date = current_completed_date
                next_delivery_date = current_delivery_date
                if measurement_status == "Completed" and measurement_date:
                    next_completed_date = measurement_date
                if measurement_status == "Delivered" and measurement_date:
                    next_delivery_date = measurement_date
                updated_measure_notes = with_measure_dates(
                    existing_measure["notes"] if existing_measure else None,
                    next_completed_date,
                    next_delivery_date,
                )
                conn.execute(
                    "UPDATE measurements SET measure_status = ?, notes = ? WHERE id = ?",
                    (measurement_status, updated_measure_notes, measurement_id),
                )
                status_rows = conn.execute(
                    """
                    SELECT DISTINCT LTRIM(RTRIM(ISNULL(measure_status, '')))
                    FROM measurements
                    WHERE order_id = ?
                    """,
                    (target_order_id,),
                ).fetchall()
                derived_order_status = derive_order_status_from_measure_statuses(status_rows)

                current_order = conn.execute(
                    "SELECT status, completed_at, delivered_at FROM orders WHERE id = ?",
                    (target_order_id,),
                ).fetchone()
                previous_status = (current_order["status"] or "").strip() if current_order else ""
                completed_at = current_order["completed_at"] if current_order else None
                delivered_at = current_order["delivered_at"] if current_order else None
                if derived_order_status in {"Completed", "Delivered"}:
                    status_now = now_str()
                    completed_at = completed_at or status_now
                    delivered_at = delivered_at or status_now
                conn.execute(
                    """
                    UPDATE orders
                    SET status = ?, completed_at = ?, delivered_at = ?
                    WHERE id = ?
                      AND (customer_id = ? OR customer_display_id = ?)
                    """,
                    (derived_order_status, completed_at, delivered_at, target_order_id, customer_id, customer_id),
                )
                apply_order_payment_updates(target_order_id, payment_method, payment_amount)
                sync_completed_notification(conn, target_order_id, previous_status, derived_order_status, completed_at)
                conn.commit()
            conn.close()
            return redirect(
                url_for(
                    "customer_detail",
                    customer_id=customer_id,
                    order_id=order_id,
                    saved="1",
                    source=source,
                    wa=(measurement_status.lower() if measurement_status in {"Completed", "Delivered"} else None),
                    wa_order=(target_order_id if measurement_status in {"Completed", "Delivered"} else None),
                )
            )
        if order_status and order_id.isdigit():
            target_order_id = int(order_id)
            current = conn.execute(
                """
                SELECT status, completed_at, delivered_at
                FROM orders
                WHERE id = ?
                  AND (customer_id = ? OR customer_display_id = ?)
                """,
                (target_order_id, customer_id, customer_id),
            ).fetchone()
            previous_status = (current["status"] or "").strip() if current else ""
            if previous_status == "Cancelled" and order_status != "Cancelled":
                conn.close()
                return redirect(
                    url_for(
                        "customer_detail",
                        customer_id=customer_id,
                        order_id=target_order_id,
                        cancelled="1",
                        source=source,
                    )
                )
            completed_at = current["completed_at"] if current else None
            delivered_at = current["delivered_at"] if current else None
            if order_status in {"Completed", "Delivered"}:
                status_now = now_str()
                completed_at = completed_at or status_now
                delivered_at = delivered_at or status_now
            apply_order_payment_updates(target_order_id, payment_method, payment_amount)
            conn.execute(
                """
                UPDATE orders
                SET status = ?, completed_at = ?, delivered_at = ?
                WHERE id = ?
                  AND (customer_id = ? OR customer_display_id = ?)
                """,
                (
                    order_status,
                    completed_at,
                    delivered_at,
                    target_order_id,
                    customer_id,
                    customer_id,
                ),
            )
            sync_completed_notification(conn, target_order_id, previous_status, order_status, completed_at)
            conn.commit()
            conn.close()
            return redirect(url_for(
                "customer_detail", customer_id=customer_id, order_id=target_order_id, saved="1", source=source,
                wa=(order_status.lower() if order_status in {"Completed", "Delivered"} else None),
                wa_order=(target_order_id if order_status in {"Completed", "Delivered"} else None),
            ))
        name = request.form.get("name", "").strip()
        phone = request.form.get("phone", "").strip()
        address = request.form.get("address", "").strip()
        notes = request.form.get("notes", "").strip()
        if name and phone:
            if not is_valid_phone(phone):
                conn.close()
                return redirect(url_for("customer_detail", customer_id=customer_id, phone_error="1"))
            conn.execute(
                "UPDATE customers SET name = ?, phone = ?, address = ?, notes = ? WHERE id = ?",
                (name, phone, address, notes, customer_id),
            )
            conn.commit()

    customer = conn.execute(
        "SELECT * FROM customers WHERE id = ?", (customer_id,)
    ).fetchone()
    if customer:
        customer = dict(customer)
        customer["display_id"] = customer_display_id(int(customer["id"]))
    orders = conn.execute(
        """
        SELECT * FROM orders
        WHERE customer_id = ?
           OR customer_display_id = ?
        ORDER BY created_at DESC
        """,
        (customer_id, customer_id),
    ).fetchall()
    orders = [dict(row) for row in orders]
    customer_total_amount = sum(
        float(order.get("total_amount") or 0)
        for order in orders
        if str(order.get("status") or "").strip() != "Cancelled"
    )
    order_measure_counts: dict[int, int] = {}
    order_measure_ids: dict[int, list[int | None]] = {}
    order_measure_statuses: dict[int, list[str]] = {}
    order_short_categories: dict[int, str] = {}
    order_short_category_lists: dict[int, list[str]] = {}
    if orders:
        order_ids = [int(row["id"]) for row in orders if row["id"] is not None]
        if order_ids:
            placeholders = ",".join("?" for _ in order_ids)
            def normalize_item_type(raw_value: str | None) -> str:
                text = (raw_value or "").strip().lower()
                if not text:
                    return ""
                base = text.split("-", 1)[0].strip()
                if base in {"s001", "shirt"}:
                    return "shirt"
                if base in {"p001", "pant", "trouser", "jean", "jeans"}:
                    return "pant"
                if base == "safari":
                    return "safari"
                if base in {"coat", "blazer"}:
                    return "coat"
                return base or text

            # Build short category codes per order (Tailoring/Alteration only).
            order_types = {
                int(row["id"]): str(row.get("order_type") or "").strip().lower()
                for row in orders
                if row.get("id") is not None
            }
            type_keys_by_order: dict[int, list[str]] = {}

            item_rows = conn.execute(
                f"""
                SELECT order_id, item_type
                FROM order_items
                WHERE order_id IN ({placeholders})
                """,
                tuple(order_ids),
            ).fetchall()
            for row in item_rows:
                oid = int(row["order_id"]) if row["order_id"] is not None else 0
                if not oid:
                    continue
                if order_types.get(oid) == "material":
                    continue
                key = normalize_item_type(row["item_type"])
                if not key:
                    continue
                values = type_keys_by_order.setdefault(oid, [])
                if key not in values:
                    values.append(key)

            kind_rows = conn.execute(
                f"""
                SELECT order_id, kind
                FROM measurements
                WHERE order_id IN ({placeholders})
                """,
                tuple(order_ids),
            ).fetchall()
            for row in kind_rows:
                oid = int(row["order_id"]) if row["order_id"] is not None else 0
                if not oid:
                    continue
                if order_types.get(oid) == "material":
                    continue
                key = normalize_item_type(row["kind"])
                if not key:
                    continue
                values = type_keys_by_order.setdefault(oid, [])
                if key not in values:
                    values.append(key)

            measure_rows = conn.execute(
                f"""
                SELECT id, order_id, kind, measure_status
                FROM measurements
                WHERE order_id IN ({placeholders})
                ORDER BY created_at ASC, id ASC
                """,
                tuple(order_ids),
            ).fetchall()
            measure_row_map: dict[int, dict[str, tuple[int | None, str]]] = {}
            for row in measure_rows:
                oid = int(row["order_id"]) if row["order_id"] is not None else 0
                if not oid:
                    continue
                kind_key = normalize_item_type(row["kind"])
                if not kind_key:
                    continue
                scoped = measure_row_map.setdefault(oid, {})
                if kind_key in scoped:
                    continue
                scoped[kind_key] = (
                    int(row["id"]) if row["id"] is not None else None,
                    str(row["measure_status"] or "").strip() or "In-Progress",
                )

            for oid, type_keys in type_keys_by_order.items():
                used_codes: set[str] = set()
                cleaned: list[str] = []
                scoped_rows = measure_row_map.get(oid, {})
                order_measure_ids[oid] = []
                order_measure_statuses[oid] = []
                for type_key in type_keys:
                    code = type_to_code(type_key, used_codes)
                    if not code:
                        continue
                    used_codes.add(code)
                    cleaned.append(code)
                    match = scoped_rows.get(type_key)
                    order_measure_ids[oid].append(match[0] if match else None)
                    order_measure_statuses[oid].append(match[1] if match else "In-Progress")
                if cleaned:
                    order_measure_counts[oid] = len(cleaned)
                    order_short_categories[oid] = ",".join(cleaned)
                    order_short_category_lists[oid] = cleaned
    order_total_count_by_id: dict[int, int] = {}
    if orders:
        order_ids = [int(row["id"]) for row in orders if row.get("id") is not None]
        if order_ids:
            placeholders = ",".join("?" for _ in order_ids)
            qty_rows = conn.execute(
                f"""
                SELECT order_id, SUM(COALESCE(qty, 0)) AS qty_total
                FROM order_items
                WHERE order_id IN ({placeholders})
                GROUP BY order_id
                """,
                tuple(order_ids),
            ).fetchall()
            material_qty_rows = conn.execute(
                f"""
                SELECT order_id, SUM(COALESCE(qty, 0)) AS qty_total
                FROM order_material_items
                WHERE order_id IN ({placeholders})
                GROUP BY order_id
                """,
                tuple(order_ids),
            ).fetchall()
            for qty_row in qty_rows:
                oid = int(qty_row["order_id"] or 0)
                if oid > 0:
                    order_total_count_by_id[oid] = order_total_count_by_id.get(oid, 0) + compute_order_quantity_total({"quantity_total": qty_row["qty_total"]})
            for qty_row in material_qty_rows:
                oid = int(qty_row["order_id"] or 0)
                if oid > 0:
                    order_total_count_by_id[oid] = order_total_count_by_id.get(oid, 0) + compute_order_quantity_total({"quantity_total": qty_row["qty_total"]})
    for order in orders:
        oid = int(order["id"]) if order.get("id") is not None else 0
        order["customer_order_no_display"] = customer_order_no_for_display(order, order_total_count_by_id.get(oid, 1))
    selected_order_id = request.args.get("order_id", "").strip()
    selected_order = None
    if selected_order_id.isdigit():
        selected_id = int(selected_order_id)
        for order in orders:
            if order["id"] == selected_id:
                selected_order = order
                break
    measurements = []
    measurement_by_kind = []
    latest_order = orders[0] if orders else None
    if not selected_order:
        selected_order = latest_order
    latest_measure = None
    if selected_order:
        measurements = fetch_order_measurements(
            conn,
            int(customer_id),
            int(selected_order["id"]),
            selected_order["created_at"],
        )
        latest_measure = measurements[0] if measurements else None
    images = []
    images_by_item = {}
    customer_images = []
    requirement_icons = []
    order_items = []
    material_items = []
    worker_delivery_date = None
    if selected_order:
        if selected_order["notes"]:
            for line in selected_order["notes"].splitlines():
                if line.lower().startswith("worker delivery date:"):
                    worker_delivery_date = date_only(line.split(":", 1)[1].strip())
                    break
        images = conn.execute(
            "SELECT filename, label, item_type FROM order_images WHERE order_id = ?",
            (selected_order["id"],),
        ).fetchall()
        for img in images:
            key = img["item_type"] or "Uncategorized"
            key_norm = (key or "").strip().lower()
            label_norm = str(img["label"] or "").strip().lower()
            if key_norm == "customer" or label_norm == "customer":
                customer_images.append(img)
                continue
            images_by_item.setdefault(key, []).append(img)
        if not customer_images:
            fallback_customer_photo = conn.execute(
                """
                SELECT oi.filename, oi.label, oi.item_type
                FROM order_images oi
                JOIN orders o ON o.id = oi.order_id
                WHERE o.customer_id = ?
                  AND (
                    LOWER(LTRIM(RTRIM(COALESCE(oi.item_type, '')))) = 'customer'
                    OR LOWER(LTRIM(RTRIM(COALESCE(oi.label, '')))) = 'customer'
                  )
                ORDER BY oi.id DESC
                LIMIT 1
                """,
                (int(customer_id),),
            ).fetchall()
            if fallback_customer_photo:
                customer_images = list(fallback_customer_photo)
        material_items = conn.execute(
            """
            SELECT inventory.name AS item_name,
                   order_material_items.qty,
                   uoms.name AS uom_name,
                   order_material_items.unit_price,
                   order_material_items.line_total
            FROM order_material_items
            JOIN inventory ON inventory.id = order_material_items.inventory_id
            LEFT JOIN uoms ON uoms.id = order_material_items.uom_id
            WHERE order_material_items.order_id = ?
            """,
            (selected_order["id"],),
        ).fetchall()
        if selected_order["order_type"] == "Material":
            order_items = conn.execute(
                """
                SELECT inventory.name AS item_type, order_material_items.qty, uoms.name AS uom_name
                FROM order_material_items
                JOIN inventory ON inventory.id = order_material_items.inventory_id
                LEFT JOIN uoms ON uoms.id = order_material_items.uom_id
                WHERE order_material_items.order_id = ?
                """,
                (selected_order["id"],),
            ).fetchall()
        else:
            order_items = conn.execute(
                "SELECT item_type, qty, unit_price, line_total, NULL AS uom_name FROM order_items WHERE order_id = ?",
                (selected_order["id"],),
            ).fetchall()
        def normalize_measure_type(raw_value: str | None) -> str:
            text = (raw_value or "").strip().lower()
            if not text:
                return ""
            base = text.split("-", 1)[0].strip()
            if base in {"s001", "shirt"}:
                return "shirt"
            if base in {"p001", "pant", "trouser", "jean", "jeans"}:
                return "pant"
            if base in {"coat", "blazer", "safari"}:
                return "coat"
            return base or text

        allowed_types = {
            normalize_measure_type(item["item_type"])
            for item in order_items
            if item["item_type"]
        }
        allowed_types = {value for value in allowed_types if value}
        if allowed_types:
            seen_kinds = set()
            matched_types = set()
            for row in measurements:
                kind = row["kind"] or ""
                kind_lower = kind.lower()
                kind_norm = normalize_measure_type(kind)
                if kind_norm not in allowed_types and not any(t in kind_lower for t in allowed_types):
                    continue
                if kind in seen_kinds:
                    continue
                seen_kinds.add(kind)
                measurement_by_kind.append(row)
                if kind_norm:
                    matched_types.add(kind_norm)
        else:
            measurement_by_kind = []
        requirement_icons = conn.execute(
            "SELECT name, filename FROM requirement_icons"
        ).fetchall()
    due_amount = 0
    selected_payment_mode = "Not Paid"
    measurement_status_summary: list[str] = []
    completed_date_display = None
    delivery_date_display = None
    order_subtotal = 0.0
    order_discount_amount = 0.0
    order_gst_percent = 0.0
    order_gst_included = False
    discount_input_mode = "percent"
    discount_input_value = 0.0
    if selected_order:
        total_amount = float(selected_order["total_amount"] or 0)
        advance_amount = float(selected_order["advance_amount"] or 0)
        paid_amount = float(selected_order["paid_amount"] or 0)
        order_gst_percent = float(selected_order["gst_percent"] or 0)
        gst_amount = float(selected_order["gst_amount"] or 0)
        taxable_amount = float(selected_order["taxable_amount"] or max(total_amount - gst_amount, 0))
        # Inclusive-GST orders retain the GST breakdown, but their saved total is
        # the taxable amount (GST must not be added again on the detail page).
        order_gst_included = gst_amount > 0 and abs(total_amount - taxable_amount) < 0.01
        order_discount_amount = float(selected_order["discount_amount"] or 0) if "discount_amount" in selected_order.keys() else 0.0
        order_subtotal = max(taxable_amount + order_discount_amount, 0)
        discount_input_mode = "amount" if order_discount_amount > 0 else "percent"
        discount_input_value = order_discount_amount if order_discount_amount > 0 else 0.0
        due_amount = max(total_amount - advance_amount - paid_amount, 0)
        selected_payment_mode = extract_payment_mode(selected_order["notes"])
        if selected_payment_mode not in allowed_payment_methods:
            selected_payment_mode = "Not Paid"
        completed_date_display = selected_order["completed_at"] if "completed_at" in selected_order.keys() and selected_order["completed_at"] else worker_delivery_date
        delivery_date_display = selected_order["delivered_at"] if "delivered_at" in selected_order.keys() and selected_order["delivered_at"] else selected_order["due_date"]
        seen_status_kinds: set[str] = set()
        display_index = 0
        for mrow in measurement_by_kind:
            kind_text = str(mrow["kind"] or "").strip() or "Item"
            kind_key = kind_text.lower()
            if kind_key in seen_status_kinds:
                continue
            seen_status_kinds.add(kind_key)
            display_index += 1
            status_text = str(mrow["measure_status"] or "").strip() or str(selected_order["status"] or "In-Progress")
            measurement_status_summary.append(f"{display_index}-{status_text}")
        if not measurement_status_summary:
            measurement_status_summary.append(str(selected_order["status"] or "In-Progress"))

    measurement_allowed = build_measurement_allowed_map(conn, measurement_by_kind)
    # Show measurements exactly as typed (0.5 stays 0.5, 1 1/2 stays 1 1/2) on this page.
    for _m in list(measurement_by_kind or []) + ([latest_measure] if latest_measure else []):
        try:
            for _k, _typed in measurement_raw_map(_m).items():
                if _k in _m.keys():
                    _m[_k] = _typed
        except Exception:
            pass
    conn.close()
    return render_template(
        "customer_detail.html",
        customer=customer,
        orders=orders,
        order_measure_counts=order_measure_counts,
        order_measure_ids=order_measure_ids,
        order_measure_statuses=order_measure_statuses,
        order_short_categories=order_short_categories,
        order_short_category_lists=order_short_category_lists,
        latest_order=selected_order,
        customer_total_amount=customer_total_amount,
        selected_order_id=selected_order["id"] if selected_order else None,
        latest_measure=latest_measure,
        measurements=measurement_by_kind,
        measurement_allowed=measurement_allowed,
        images=images,
        images_by_item=images_by_item,
        customer_images=customer_images,
        due_amount=due_amount,
        requirement_icons=requirement_icons,
        order_items=order_items,
        material_items=material_items,
        worker_delivery_date=worker_delivery_date,
        order_subtotal=order_subtotal,
        order_discount_amount=order_discount_amount,
        order_gst_percent=order_gst_percent,
        order_gst_included=order_gst_included,
        discount_input_mode=discount_input_mode,
        discount_input_value=discount_input_value,
        completed_date_display=completed_date_display,
        delivery_date_display=delivery_date_display,
        selected_payment_mode=selected_payment_mode,
        measurement_status_summary=measurement_status_summary,
        auto_print_on_click=get_setting("auto_print_on_click", "0") == "1",
    )


@app.route("/inventory", methods=["GET", "POST"])
def inventory():
    conn = get_db()
    if request.method == "POST":
        if request.form.get("action") == "update":
            try:
                cost_price = max(float(request.form.get("cost_price", "0") or 0), 0.0)
            except (TypeError, ValueError):
                cost_price = 0.0
            try:
                selling_price = max(float(request.form.get("selling_price", "0") or 0), 0.0)
            except (TypeError, ValueError):
                selling_price = 0.0
            conn.execute(
                """
                UPDATE inventory
                SET qty = ?, category_id = ?, uom_id = ?, inventory_code = ?, cost_price = ?, selling_price = ?, updated_at = ?
                WHERE id = ?
                """,
                (
                    float(parse_qty(request.form.get("qty", "0")) or 0),
                    int(request.form.get("category_id") or 0) or None,
                    int(request.form.get("uom_id") or 0) or None,
                    request.form.get("inventory_code", "").strip() or None,
                    cost_price,
                    selling_price,
                    now_str(),
                    int(request.form.get("item_id")),
                ),
            )
        conn.commit()

    items = conn.execute(
        """
        SELECT inventory.*, uoms.name AS uom_name, categories.name AS category_name
        FROM inventory
        LEFT JOIN uoms ON uoms.id = inventory.uom_id
        LEFT JOIN categories ON categories.id = inventory.category_id
        WHERE ISNULL(inventory.is_deleted, 0) = 0
        ORDER BY inventory.name ASC
        """
    ).fetchall()

    # Filter dropdown values should come from existing inventory rows.
    vendor_map: dict[str, str] = {}
    category_map: dict[int, str] = {}
    for row in items:
        supplier = str(row["supplier"] or "").strip()
        if supplier:
            vendor_map.setdefault(supplier.lower(), supplier)
        category_id = row["category_id"]
        category_name = str(row["category_name"] or "").strip()
        if category_id and category_name:
            try:
                category_map.setdefault(int(category_id), category_name)
            except (TypeError, ValueError):
                pass

    vendor_options = [
        {"value": key, "label": vendor_map[key]}
        for key in sorted(vendor_map.keys(), key=lambda k: vendor_map[k].lower())
    ]
    category_options = [
        {"id": cid, "name": name}
        for cid, name in sorted(category_map.items(), key=lambda kv: kv[1].lower())
    ]
    conn.close()
    return render_template(
        "inventory.html",
        items=items,
        vendor_options=vendor_options,
        category_options=category_options,
    )


@app.route("/inventory/add", methods=["GET", "POST"])
def inventory_add():
    conn = get_db()
    uoms = conn.execute("SELECT * FROM uoms ORDER BY name ASC").fetchall()
    vendors = conn.execute("SELECT * FROM vendors ORDER BY name ASC").fetchall()
    categories = conn.execute("SELECT * FROM categories ORDER BY sort_order, name ASC").fetchall()
    if request.method == "POST":
        names = request.form.getlist("item_name")
        item_codes = request.form.getlist("item_code")
        categories_in = request.form.getlist("item_category_id")
        vendors_in = request.form.getlist("item_vendor")
        qtys = request.form.getlist("item_qty")
        uoms_in = request.form.getlist("item_uom_id")
        costs_in = request.form.getlist("item_cost_price")
        selling_in = request.form.getlist("item_selling_price")

        total_rows = max(
            len(names),
            len(item_codes),
            len(categories_in),
            len(vendors_in),
            len(qtys),
            len(uoms_in),
            len(costs_in),
            len(selling_in),
        )
        if total_rows <= 0:
            conn.close()
            return render_template(
                "inventory_add.html",
                uoms=uoms,
                vendors=vendors,
                categories=categories,
                error="Please fill all input boxes.",
            )

        def pick(values: list[str], idx: int) -> str:
            return values[idx] if idx < len(values) else ""

        used_codes = set()
        for idx in range(total_rows):
            name = pick(names, idx).strip()
            item_code = pick(item_codes, idx).strip()
            category_id = pick(categories_in, idx).strip()
            vendor = pick(vendors_in, idx).strip()
            qty = pick(qtys, idx).strip()
            uom_id = pick(uoms_in, idx).strip()
            cost_price = pick(costs_in, idx).strip()
            selling_price = pick(selling_in, idx).strip()

            if not all([name, item_code, category_id, vendor, qty, uom_id, cost_price, selling_price]):
                conn.close()
                return render_template(
                    "inventory_add.html",
                    uoms=uoms,
                    vendors=vendors,
                    categories=categories,
                    error=f"Please fill all input boxes for Item {idx + 1}.",
                )

            qty_dec = parse_qty(qty, default=None)
            if qty_dec is None:
                conn.close()
                return render_template(
                    "inventory_add.html",
                    uoms=uoms,
                    vendors=vendors,
                    categories=categories,
                    error=f"Invalid quantity for Item {idx + 1}.",
                )
            qty_value = float(qty_dec)
            if qty_value < 0:
                conn.close()
                return render_template(
                    "inventory_add.html",
                    uoms=uoms,
                    vendors=vendors,
                    categories=categories,
                    error=f"Quantity cannot be negative for Item {idx + 1}.",
                )
            try:
                cost_value = max(float(cost_price or 0), 0.0)
            except (TypeError, ValueError):
                conn.close()
                return render_template(
                    "inventory_add.html",
                    uoms=uoms,
                    vendors=vendors,
                    categories=categories,
                    error=f"Invalid cost value for Item {idx + 1}.",
                )
            try:
                selling_value = max(float(selling_price or 0), 0.0)
            except (TypeError, ValueError):
                conn.close()
                return render_template(
                    "inventory_add.html",
                    uoms=uoms,
                    vendors=vendors,
                    categories=categories,
                    error=f"Invalid selling value for Item {idx + 1}.",
                )
            inventory_code = item_code.upper()
            if inventory_code in used_codes:
                conn.close()
                return render_template(
                    "inventory_add.html",
                    uoms=uoms,
                    vendors=vendors,
                    categories=categories,
                    error=f"Duplicate inventory code in form: {inventory_code}",
                )
            exists = conn.execute(
                "SELECT id, ISNULL(is_deleted, 0) AS is_deleted FROM inventory WHERE inventory_code = ?",
                (inventory_code,),
            ).fetchone()
            if exists and int(exists["is_deleted"] or 0) == 0:
                conn.close()
                return render_template(
                    "inventory_add.html",
                    uoms=uoms,
                    vendors=vendors,
                    categories=categories,
                    error=f"Inventory code already exists: {inventory_code}",
                )

            used_codes.add(inventory_code)
            if exists and int(exists["is_deleted"] or 0) == 1:
                conn.execute(
                    """
                    UPDATE inventory
                    SET name = ?, category_id = ?, supplier = ?, qty = ?, uom_id = ?, cost_price = ?, selling_price = ?, updated_at = ?, is_deleted = 0
                    WHERE id = ?
                    """,
                    (
                        name,
                        int(category_id or 0) or None,
                        vendor,
                        qty_value,
                        int(uom_id or 0) or None,
                        cost_value,
                        selling_value,
                        now_str(),
                        int(exists["id"]),
                    ),
                )
            else:
                conn.execute(
                    """
                    INSERT INTO inventory (inventory_code, name, category_id, supplier, qty, uom_id, cost_price, selling_price, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        inventory_code,
                        name,
                        int(category_id or 0) or None,
                        vendor,
                        qty_value,
                        int(uom_id or 0) or None,
                        cost_value,
                        selling_value,
                        now_str(),
                    ),
                )

        conn.commit()
        conn.close()
        return redirect(url_for("inventory"))
    conn.close()
    return render_template("inventory_add.html", uoms=uoms, vendors=vendors, categories=categories)


@app.route("/inventory/<int:item_id>/edit", methods=["GET", "POST"])
def inventory_edit(item_id: int):
    view_only = request.args.get("mode", "").strip().lower() == "view"
    conn = get_db()
    item = conn.execute(
        """
        SELECT inventory.*, categories.name AS category_name
        FROM inventory
        LEFT JOIN categories ON categories.id = inventory.category_id
        WHERE inventory.id = ?
        """,
        (item_id,),
    ).fetchone()
    uoms = conn.execute("SELECT * FROM uoms ORDER BY name ASC").fetchall()
    vendors = conn.execute("SELECT * FROM vendors ORDER BY name ASC").fetchall()
    categories = conn.execute("SELECT * FROM categories ORDER BY sort_order, name ASC").fetchall()
    if not item:
        conn.close()
        return redirect(url_for("inventory"))
    if request.method == "POST":
        if view_only:
            conn.close()
            return redirect(url_for("inventory_edit", item_id=item_id, mode="view"))
        name = request.form.get("name", "").strip()
        if not name:
            conn.close()
            return render_template(
                "inventory_edit.html",
                item=item,
                uoms=uoms,
                vendors=vendors,
                categories=categories,
                view_only=view_only,
                error="Item name is required.",
            )
        try:
            cost_price = max(float(request.form.get("cost_price", "0") or 0), 0.0)
        except (TypeError, ValueError):
            cost_price = 0.0
        try:
            selling_price = max(float(request.form.get("selling_price", "0") or 0), 0.0)
        except (TypeError, ValueError):
            selling_price = 0.0
        conn.execute(
            """
            UPDATE inventory
            SET name = ?, category_id = ?, supplier = ?, qty = ?, uom_id = ?, cost_price = ?, selling_price = ?, updated_at = ?
            WHERE id = ?
            """,
            (
                name,
                int(request.form.get("category_id") or 0) or None,
                request.form.get("supplier", "").strip() or None,
                float(parse_qty(request.form.get("qty", "0")) or 0),
                int(request.form.get("uom_id") or 0) or None,
                cost_price,
                selling_price,
                now_str(),
                item_id,
            ),
        )
        conn.commit()
        conn.close()
        return redirect(url_for("inventory"))
    conn.close()
    return render_template("inventory_edit.html", item=item, uoms=uoms, vendors=vendors, categories=categories, view_only=view_only)


@app.route("/inventory/<int:item_id>/delete", methods=["POST"])
def inventory_delete(item_id: int):
    conn = get_db()
    usage_row = conn.execute(
        """
        SELECT
            (SELECT COUNT(*) FROM order_material_items WHERE inventory_id = ?) AS order_usage,
            (SELECT COUNT(*) FROM vendor_purchase_items WHERE inventory_id = ?) AS purchase_usage
        """,
        (item_id, item_id),
    ).fetchone() or {}
    order_usage = int(usage_row["order_usage"] or 0) if "order_usage" in usage_row else 0
    purchase_usage = int(usage_row["purchase_usage"] or 0) if "purchase_usage" in usage_row else 0
    if order_usage > 0 or purchase_usage > 0:
        # Keep history intact: hide the item but don't remove referenced rows.
        conn.execute("UPDATE inventory SET is_deleted = 1 WHERE id = ?", (item_id,))
    else:
        # Fully remove unused inventory items from the DB (SSMS) when possible.
        conn.execute("DELETE FROM inventory WHERE id = ?", (item_id,))
    conn.commit()
    conn.close()
    return redirect(url_for("inventory"))


@app.route("/vendors")
def vendors():
    conn = get_db()
    rows = conn.execute(
        """
        SELECT v.*,
               (SELECT MAX(purchased_at) FROM vendor_purchase_orders WHERE vendor_id = v.id) AS last_order_at,
               (SELECT COALESCE(SUM(total_amount), 0) FROM vendor_purchase_orders WHERE vendor_id = v.id) AS spent
        FROM vendors v
        ORDER BY v.created_at DESC
        """
    ).fetchall()
    purchases = conn.execute(
        """
        SELECT vpo.*,
               v.vendor_code,
               v.name AS vendor_name
        FROM vendor_purchase_orders vpo
        JOIN vendors v ON v.id = vpo.vendor_id
        ORDER BY vpo.purchased_at DESC
        """
    ).fetchall()
    conn.close()
    return render_template("vendors.html", vendors=rows, purchases=purchases)


@app.route("/vendors/<int:vendor_id>")
def vendors_detail(vendor_id: int):
    conn = get_db()
    vendor = conn.execute(
        "SELECT * FROM vendors WHERE id = ?",
        (vendor_id,),
    ).fetchone()
    if not vendor:
        conn.close()
        return redirect(url_for("vendors"))
    purchases = conn.execute(
        """
        SELECT
            vpo.id,
            vpo.purchase_no,
            vpo.total_amount,
            vpo.paid_amount,
            vpo.status,
            vpo.payment_mode,
            vpo.purchased_at
        FROM vendor_purchase_orders vpo
        WHERE vpo.vendor_id = ?
        ORDER BY vpo.purchased_at DESC, vpo.id DESC
        """,
        (vendor_id,),
    ).fetchall()
    conn.close()
    return render_template(
        "vendors_detail.html",
        vendor=vendor,
        purchases=purchases,
    )


@app.route("/vendors/add", methods=["GET", "POST"])
def vendors_add():
    conn = get_db()
    vendor_code = generate_vendor_code(conn)
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        phone = request.form.get("phone", "").strip()
        address = request.form.get("address", "").strip()
        if not name:
            conn.close()
            return render_template(
                "vendors_add.html",
                vendor_code=vendor_code,
                error="Vendor name is required.",
            )
        if not phone:
            conn.close()
            return render_template(
                "vendors_add.html",
                vendor_code=vendor_code,
                error="Phone number is required.",
            )
        if not address:
            conn.close()
            return render_template(
                "vendors_add.html",
                vendor_code=vendor_code,
                error="Address is required.",
            )
        if phone and not is_valid_phone(phone):
            conn.close()
            return render_template(
                "vendors_add.html",
                vendor_code=vendor_code,
                error="Phone number can contain only digits and leading +.",
            )
        conn.execute(
            """
            INSERT INTO vendors (vendor_code, name, phone, email, address, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                vendor_code,
                name,
                phone or None,
                request.form.get("email", "").strip() or None,
                address,
                now_str(),
            ),
        )
        conn.commit()
        conn.close()
        return redirect(url_for("vendors"))
    conn.close()
    return render_template("vendors_add.html", vendor_code=vendor_code)


@app.route("/vendors/<int:vendor_id>/edit", methods=["GET", "POST"])
def vendors_edit(vendor_id: int):
    conn = get_db()
    vendor = conn.execute(
        "SELECT * FROM vendors WHERE id = ?",
        (vendor_id,),
    ).fetchone()
    if not vendor:
        conn.close()
        return redirect(url_for("vendors"))
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        phone = request.form.get("phone", "").strip()
        if not name:
            name = str(vendor["name"] or "").strip()
        if phone and not is_valid_phone(phone):
            conn.close()
            return render_template(
                "vendors_edit.html",
                vendor=vendor,
                error="Phone number can contain only digits and leading +.",
            )
        conn.execute(
            """
            UPDATE vendors
            SET name = ?, phone = ?, email = ?, address = ?
            WHERE id = ?
            """,
            (
                name,
                phone or None,
                request.form.get("email", "").strip() or None,
                request.form.get("address", "").strip() or None,
                vendor_id,
            ),
        )
        conn.commit()
        conn.close()
        return redirect(url_for("vendors"))
    conn.close()
    return render_template("vendors_edit.html", vendor=vendor)


@app.route("/vendors/<int:vendor_id>/delete", methods=["POST"])
def vendors_delete(vendor_id: int):
    conn = get_db()
    purchase_ids = conn.execute(
        "SELECT id FROM vendor_purchase_orders WHERE vendor_id = ?",
        (vendor_id,),
    ).fetchall()
    for row in purchase_ids:
        conn.execute("DELETE FROM vendor_purchase_items WHERE purchase_id = ?", (row["id"],))
        conn.execute("DELETE FROM vendor_purchase_images WHERE purchase_id = ?", (row["id"],))
    conn.execute("DELETE FROM vendor_purchase_orders WHERE vendor_id = ?", (vendor_id,))
    conn.execute("DELETE FROM vendors WHERE id = ?", (vendor_id,))
    conn.commit()
    conn.close()
    return redirect(url_for("vendors"))


@app.route("/vendors/purchase", methods=["GET", "POST"])
def vendors_add_purchase():
    conn = get_db()
    vendors = conn.execute("SELECT * FROM vendors ORDER BY name ASC").fetchall()
    next_purchase_no = generate_purchase_no(conn)
    inventory = conn.execute(
        """
        SELECT inventory.id, inventory.name, inventory.qty, inventory.uom_id,
               uoms.name AS uom_name
        FROM inventory
        LEFT JOIN uoms ON uoms.id = inventory.uom_id
        ORDER BY inventory.name ASC
        """
    ).fetchall()
    if request.method == "POST":
        vendor_id = request.form.get("vendor_id")
        item_ids = request.form.getlist("purchase_item_id")
        qtys = request.form.getlist("purchase_qty")
        prices = request.form.getlist("purchase_unit_price")
        selling_prices = request.form.getlist("purchase_selling_price")
        paid_raw = request.form.get("paid_amount", "").strip()
        paid_amount = float(paid_raw) if paid_raw else 0
        payment_mode = normalize_payment_mode(request.form.get("payment_mode", "Cash"))

        if not vendor_id:
            conn.close()
            return render_template(
                "vendors_purchase_add.html",
                vendors=vendors,
                inventory=inventory,
                next_purchase_no=next_purchase_no,
                error="Vendor is required.",
            )

        has_item = any(item_id.strip() for item_id in item_ids)
        if not has_item:
            conn.close()
            return render_template(
                "vendors_purchase_add.html",
                vendors=vendors,
                inventory=inventory,
                next_purchase_no=next_purchase_no,
                error="At least one material is required.",
            )

        inv_rows = conn.execute("SELECT id, qty, uom_id, name FROM inventory").fetchall()
        inv_map = {str(row["id"]): row for row in inv_rows}

        items = []
        total_amount = 0
        for item_id, qty, price, sell_price in zip(item_ids, qtys, prices, selling_prices, strict=False):
            if not item_id or item_id not in inv_map:
                continue
            try:
                qty_val = float(qty or 0)
                price_val = float(price or 0)
                sell_val = float(sell_price or 0)
            except ValueError:
                continue
            if qty_val <= 0 or price_val < 0:
                continue
            line_total = qty_val * price_val
            total_amount += line_total
            items.append(
                (
                    int(item_id),
                    qty_val,
                    price_val,
                    sell_val,
                    line_total,
                    inv_map[item_id]["uom_id"],
                    (inv_map[item_id]["name"] or "").strip() or None,
                )
            )

        if not items or total_amount <= 0:
            conn.close()
            return render_template(
                "vendors_purchase_add.html",
                vendors=vendors,
                inventory=inventory,
                next_purchase_no=next_purchase_no,
                error="Enter valid items with quantity and unit price.",
            )

        if paid_amount < 0:
            paid_amount = 0
        status = "Unpaid"
        if paid_amount >= total_amount:
            paid_amount = total_amount
            status = "Paid"
        elif paid_amount > 0:
            status = "Partial"

        notes = request.form.get("notes", "").strip() or None
        created_at = now_str()
        cur = conn.cursor()
        purchase_no = generate_purchase_no(conn)
        cur.execute(
            """
            INSERT INTO vendor_purchase_orders
                (purchase_no, vendor_id, total_amount, paid_amount, status, payment_mode, notes, purchased_at, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                purchase_no,
                int(vendor_id),
                total_amount,
                paid_amount,
                status,
                payment_mode,
                notes,
                created_at,
                created_at,
            ),
        )
        purchase_id = cur.lastrowid
        if purchase_id is None:
            conn.rollback()
            conn.close()
            return render_template(
                "vendors_purchase_add.html",
                vendors=vendors,
                inventory=inventory,
                next_purchase_no=next_purchase_no,
                error="Failed to create purchase order. Please try again.",
            )
        for inventory_id, qty_val, price_val, sell_val, line_total, uom_id, item_name_snapshot in items:
            cur.execute(
                """
                INSERT INTO vendor_purchase_items
                    (purchase_id, inventory_id, uom_id, qty, unit_price, selling_price, line_total, item_name_snapshot)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (purchase_id, inventory_id, uom_id, qty_val, price_val, sell_val, line_total, item_name_snapshot),
            )
            inv_qty = inv_map[str(inventory_id)]["qty"]
            new_qty = float(inv_qty or 0) + qty_val
            cur.execute(
                "UPDATE inventory SET qty = ?, updated_at = ?, cost_price = ?, selling_price = ? WHERE id = ?",
                (new_qty, now_str(), price_val, sell_val, inventory_id),
            )

        files = request.files.getlist("bill_images")
        for file in files:
            if not file or not file.filename:
                continue
            filename = f"{uuid.uuid4().hex}_{secure_filename(file.filename)}"
            filepath = os.path.join(app.config["UPLOAD_FOLDER"], filename)
            file.save(filepath)
            cur.execute(
                "INSERT INTO vendor_purchase_images (purchase_id, filename) VALUES (?, ?)",
                (purchase_id, filename),
            )

        conn.commit()
        conn.close()
        return redirect(url_for("vendors"))

    conn.close()
    return render_template(
        "vendors_purchase_add.html",
        vendors=vendors,
        inventory=inventory,
        next_purchase_no=next_purchase_no,
    )


@app.route("/vendors/purchase/<int:purchase_id>")
def vendors_purchase_detail(purchase_id: int):
    conn = get_db()
    purchase = conn.execute(
        """
        SELECT vpo.*, v.vendor_code, v.name AS vendor_name
        FROM vendor_purchase_orders vpo
        JOIN vendors v ON v.id = vpo.vendor_id
        WHERE vpo.id = ?
        """,
        (purchase_id,),
    ).fetchone()
    if not purchase:
        conn.close()
        return redirect(url_for("vendors"))
    items = conn.execute(
        """
        SELECT
            vpi.inventory_id,
            COALESCE(vpi.item_name_snapshot, inventory.name) AS item_name,
            CAST(COALESCE(vpi.qty, 0) AS FLOAT) AS qty,
            uoms.name AS uom_name,
            CAST(COALESCE(vpi.unit_price, 0) AS FLOAT) AS unit_price,
            CAST(COALESCE(vpi.line_total, 0) AS FLOAT) AS line_total
        FROM vendor_purchase_items vpi
        LEFT JOIN inventory ON inventory.id = vpi.inventory_id
        LEFT JOIN uoms ON uoms.id = vpi.uom_id
        WHERE vpi.purchase_id = ?
        ORDER BY vpi.id ASC
        """,
        (purchase_id,),
    ).fetchall()
    images = conn.execute(
        "SELECT filename FROM vendor_purchase_images WHERE purchase_id = ?",
        (purchase_id,),
    ).fetchall()
    conn.close()
    return render_template(
        "vendors_purchase_detail.html",
        purchase=purchase,
        items=items,
        images=images,
    )

@app.route("/vendors/purchase/<int:purchase_id>/pay", methods=["POST"])
def vendors_purchase_pay(purchase_id: int):
    amount_raw = request.form.get("pay_amount", "").strip()
    payment_mode = normalize_payment_mode(request.form.get("payment_mode", "Cash"))
    try:
        pay_amount = float(amount_raw)
    except ValueError:
        pay_amount = 0
    if pay_amount <= 0:
        return redirect(url_for("vendors_purchase_detail", purchase_id=purchase_id))
    conn = get_db()
    purchase = conn.execute(
        "SELECT total_amount, paid_amount FROM vendor_purchase_orders WHERE id = ?",
        (purchase_id,),
    ).fetchone()
    if not purchase:
        conn.close()
        return redirect(url_for("vendors"))
    total_amount = float(purchase["total_amount"] or 0)
    paid_amount = float(purchase["paid_amount"] or 0)
    new_paid = min(total_amount, paid_amount + pay_amount)
    status = "Unpaid"
    if new_paid >= total_amount:
        status = "Paid"
    elif new_paid > 0:
        status = "Partial"
    conn.execute(
        "UPDATE vendor_purchase_orders SET paid_amount = ?, status = ?, payment_mode = ? WHERE id = ?",
        (new_paid, status, payment_mode, purchase_id),
    )
    conn.commit()
    conn.close()
    return redirect(url_for("vendors_purchase_detail", purchase_id=purchase_id))



@app.route("/vendors/purchase/<int:purchase_id>/delete", methods=["POST"])
def vendors_purchase_delete(purchase_id: int):
    conn = get_db()
    items = conn.execute(
        "SELECT inventory_id, qty FROM vendor_purchase_items WHERE purchase_id = ?",
        (purchase_id,),
    ).fetchall()
    for item in items:
        inv = conn.execute(
            "SELECT qty FROM inventory WHERE id = ?",
            (item["inventory_id"],),
        ).fetchone()
        current_qty = float(inv["qty"] or 0) if inv else 0
        new_qty = max(current_qty - float(item["qty"] or 0), 0)
        conn.execute(
            "UPDATE inventory SET qty = ?, updated_at = ? WHERE id = ?",
            (new_qty, now_str(), item["inventory_id"]),
        )
    conn.execute("DELETE FROM vendor_purchase_items WHERE purchase_id = ?", (purchase_id,))
    conn.execute("DELETE FROM vendor_purchase_images WHERE purchase_id = ?", (purchase_id,))
    conn.execute("DELETE FROM vendor_purchase_orders WHERE id = ?", (purchase_id,))
    conn.commit()
    conn.close()
    return redirect(url_for("vendors"))


import os
import threading
import webbrowser
from dotenv import load_dotenv


# if __name__ == "__main__":
#     init_db()
#     app.run(debug=True)
@app.route("/fonts/<path:filename>")
def serve_font_file(filename: str):
    return send_from_directory(FONTS_FOLDER, filename)

# ---- Textile and access-control modules ----
import textile
textile.init_app(app, get_db)
import access_control
access_control.init_app(app, get_db)

load_dotenv()  # ensure .env is loaded before reading vars

if __name__ == "__main__":

    init_license_db()

    valid, message, warning = validate_license()

    if not valid:
        import ctypes
        ctypes.windll.user32.MessageBoxW(
            0,
            message,
            "License Error",
            0
        )
        sys.exit()

    if warning:
        print(f"LICENSE WARNING: {warning}")
        if not os.getenv("NO_POPUP"):
            import ctypes
            ctypes.windll.user32.MessageBoxW(
                0,
                warning,
                "License Expiry Warning",
                0
            )

    

    # Get host/port from .env, with sensible defaults
    HOST = os.getenv("APP_HOST", "127.0.0.1")
    PORT = int(os.getenv("APP_PORT", 5000))

    def open_browser():
        webbrowser.open(f"http://{HOST}:{PORT}")

    threading.Timer(1.5, open_browser).start()

    # run flask
    app.run(host=HOST, port=PORT, debug=False)


# @app.route("/fonts/<path:filename>")
# def serve_font_file(filename: str):
#     return send_from_directory(FONTS_FOLDER, filename)

# load_dotenv()  # ensure .env is loaded before reading vars

# if __name__ == "__main__":

#     init_license_db()

#     RUN_MODE = os.getenv("RUN_MODE", "desktop")  # "desktop" or "server"

#     HOST = os.getenv("APP_HOST", "127.0.0.1")
#     PORT = int(os.getenv("APP_PORT", 5000))

#     if RUN_MODE == "desktop":
#         valid, message, warning = validate_license()

#         if not valid:
#             import ctypes
#             ctypes.windll.user32.MessageBoxW(0, message, "License Error", 0)
#             sys.exit()

#         if warning:
#             import ctypes
#             ctypes.windll.user32.MessageBoxW(0, warning, "License Expiry Warning", 0)

#         def open_browser():
#             webbrowser.open(f"http://{HOST}:{PORT}")

#         threading.Timer(1.5, open_browser).start()

#         # run flask (dev server — fine for local desktop use)
#         app.run(host=HOST, port=PORT, debug=False)

#     else:  # server mode — no popups, no browser, production WSGI server for IIS
#         from waitress import serve

#         valid, message, warning = validate_license()
#         if not valid:
#             print(f"LICENSE ERROR: {message}")
#             sys.exit(1)
#         if warning:
#             print(f"LICENSE WARNING: {warning}")

#         print(f"Serving on http://{HOST}:{PORT} (waitress)")
#         serve(app, host=HOST, port=PORT)