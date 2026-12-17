# Tailor → Textile conversion

Your Tailor app (Flask + SQL Server) keeps its theme (maroon/dark sidebar, same cards, buttons, fonts).
The Textile screens from your 4 mockups are added as a separate module, so `app.py` needs only 2 tiny edits.

## Files to update

Copy these into your project (same folder layout as your zip):

| File | Action | What it is |
|---|---|---|
| `textile.py` | **NEW** (next to `app.py`) | All Textile routes, DB tables, dashboard queries |
| `apply_app_patch.py` | run once, then delete | Makes the 2 edits in `app.py` for you |
| `app.py` | **EDIT** (2 small edits, done by the patch script) | Registers the module; old Tailor dashboard redirects to the Textile one |
| `templates/base.html` | **REPLACE** | New Textile sidebar (same order as your mockups), CSS link, footer text |
| `static/textile.css` | **NEW** | Styles for the new screens (uses your existing theme colours) |
| `templates/textile_dashboard.html` | **NEW** | Dashboard (banner, KPIs, purchase chart, stock donut, recent orders, quick actions) |
| `templates/tx_sales_orders.html` | **NEW** | Sales Orders list (search, status filter, paging, view/edit/delete) |
| `templates/tx_sales_form.html` | **NEW** | New / edit sales order |
| `templates/tx_sales_view.html` | **NEW** | Sales order detail + change status + print |
| `templates/tx_purchase_form.html` | **NEW** | Purchase Order screen (supplier, invoice no, items, total, Save/Cancel/Print) |
| `templates/tx_purchase_list.html` | **NEW** | "View Orders" and "Purchase Report" |
| `templates/tx_purchase_view.html` | **NEW** | Saved purchase + Print |
| `templates/tx_master_list.html`, `tx_master_form.html` | **NEW** | One list/form pair reused by Fabric, Yarn, Production, Dyeing |
| `templates/tx_design_preview.html` | **NEW** | Fabric Design Preview (fabric, pattern, colour, Shirt/Saree/Dress/Kurti) |

Nothing else changes: `style.css`, `app.js`, all other templates and your existing tables are untouched.

## Steps

1. Copy the files above into the project.
2. In the project folder run `python apply_app_patch.py` (backup is saved as `app.py.bak_before_textile`).
   Manual alternative: add `import textile` and `textile.init_app(app, get_db)` just above the line
   `load_dotenv()  # ensure .env is loaded before reading vars`, and make `def dashboard():` start with
   `return redirect(url_for("textile.dashboard"))`.
3. Restart the app and open any Textile page once; the `tx_*` tables are created automatically.
4. Optional demo data: add `TEXTILE_DEMO=1` to `.env`, open `/textile/seed-demo` once, then remove the setting.
5. If you build the `.exe` with PyInstaller, make sure `static/textile.css` and the new templates are included in your spec's `datas`.

## How the mockups map to your app

| Mockup screen / menu | Where it lives |
|---|---|
| Dashboard | `/textile/dashboard` (also `/` and `/dashboard`) |
| Purchase Management | `/textile/purchases/new`, `/textile/purchases` (View Orders), `?report=1` (Purchase Report) |
| Sales Management | `/textile/sales` and `/textile/sales/new` |
| Fabric / Yarn / Production / Dyeing | `/textile/m/fabrics`, `/yarns`, `/production`, `/dyeing` |
| Fabric Design Preview | `/textile/design-preview` |
| Inventory, Supplier, Employee, Reports, Gallery, Settings | Your existing screens (Supplier = `vendors`, Employee = `tailors`) |

New tables: `tx_products`, `tx_purchases`, `tx_purchase_items`, `tx_sales_orders`, `tx_sales_items`, `tx_yarns`, `tx_production`, `tx_dyeing`.

## Things to know

- **Sidebar:** New Order, Order List, Items/Categories and Expense are no longer in the menu (your mockups don't have them). The pages still work by URL; re-add a link in `base.html` if you want any back.
- **Stock:** saving a purchase adds to fabric stock. Sales orders do not deduct stock yet.
- **Dashboard numbers:** "Tax Collected" = this month's sales × `GST_PERCENT` (5, top of `textile.py`). "This Month / Last Month" bars compare each month with the one before it.
- **Design Preview:** uses drawn garment shapes with pattern and colour, since there are no model photos in the project.
- **Not tested here:** I ran every page and form against a stubbed database, but not against your real SQL Server or in a browser. Please check the layout once on your side.

## Workspaces, users, and roles

- The configured login in Settings remains the bootstrap Super Admin. Use **Settings → User Roles & Access** to create individual accounts, groups, workspace assignments, and roles.
- The workspace selector is in Settings, not at the top of the sidebar. Users assigned both workspaces can choose Textile Manufacturing, Textile Showroom, or both. Role permissions are stored separately per workspace.
- Access-control tables use the existing SQL Server connection and are created additively on the first login. Existing business tables and records are not rewritten.
- Role templates include per-screen Read, Edit, Add, Delete, and approval settings, plus role copy/reset, search, bulk selection, approval queue, and audit history. Backend routes deny missing permissions; the browser hiding a menu item is not the security boundary.
- Sensitive writes can be held for Super Admin approval. After approval, the user must resubmit the same form unchanged.
- The legacy ERP has no branch keys on business records. Existing records remain unmodified and are treated as Main Branch for access setup. Accounts scoped only to a new branch or a single warehouse are intentionally blocked from legacy records until the business data layer is migrated to enforce row-level branch/warehouse filtering.
