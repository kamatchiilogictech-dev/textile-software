# Project File Guide

This project is a Flask ERP with two workspaces: **Textile Showroom** and
**Textile Manufacturing**. The showroom app is primarily implemented in
`app.py`; manufacturing pages are grouped in `textile.py`.

## How a page is built

1. A route in `app.py` or `textile.py` handles the URL and loads or saves data.
2. The route renders a Jinja template from `templates/`.
3. `templates/base.html` provides the shared page shell and navigation.
4. Styles and browser-side behavior come from `static/` and inline scripts in
   templates.
5. Database access uses the connection factory in `app.py`; manufacturing
   tables are defined and initialized by `textile.py`.

## Main Python files

| File | Purpose |
|---|---|
| `app.py` | Main Flask application: showroom routes, database helpers, login, workspace selection, settings, orders, inventory, customers, staff, vendors, expenses, reports, and printing. It also registers the textile blueprint. |
| `textile.py` | Textile Manufacturing blueprint: manufacturing dashboard, sales and purchase workflows, fabric/yarn/production/dyeing pages, validation, and `tx_*` database schema. |
| `access_control.py` | Workspace roles, permissions, and access-control helpers used by the app. |
| `licence_manager.py` | Licence verification and licence-related application behavior. |
| `licence_generator.py` | Generates application licence files. |
| `machine_id.py` | Reads the machine identifier used by licence handling. |
| `check_db.py` | Database inspection/maintenance utility. |
| `apply_app_patch.py` | One-time integration patch helper for the textile module; inspect before running on another project copy. |

## Page and template map

### Shared and workspace entry points

| URL / feature | Route implementation | Template |
|---|---|---|
| `/` and `/dashboard` | `app.py` (`home`, `dashboard`); dashboard selection follows the active workspace | `dashboard.html` for the showroom; `textile_dashboard.html` through `textile.py` for manufacturing |
| Shared navigation and page layout | Shared by both blueprints | `base.html` |
| Login | `app.py` (`login`) | `login.html` |
| Workspace and user access settings | `app.py` / `access_control.py` | `workspace_settings.html`, `access_settings.html` |
| General settings, including GST defaults | `app.py` (`settings`) | `settings.html` |

### Textile Showroom

| Feature | Main implementation | Templates |
|---|---|---|
| Tailoring, alteration, and material orders | `app.py` (`order_new`, `order_new_alteration`, `order_new_material`) | `order_new.html`, `order_new_alteration.html`, `order_new_material.html` |
| Order list, details, edits, and printing | `app.py` order routes | `orders.html`, `order_detail.html`, `order_edit.html`, `customer_detail.html`, `order_print_thermal_vertical.html` |
| Customers | `app.py` customer routes | `customers.html`, `customer_detail.html` |
| Inventory and categories | `app.py` inventory/category routes | `inventory.html`, `inventory_add.html`, `inventory_edit.html`, `categories.html` |
| Vendors and vendor purchases | `app.py` vendor routes | `vendors*.html` |
| Tailors and attendance | `app.py` staff/attendance routes | `tailors.html`, `tailor_*.html`, `attendance.html`, `attendance_report.html` |
| Expenses and reports | `app.py` expense/report routes | `expense_*.html`, `reports.html` |
| Gallery | `app.py` gallery routes | `gallery*.html` |

### Textile Manufacturing

| URL / feature | Route implementation | Template |
|---|---|---|
| `/textile/dashboard` | `textile.py` (`dashboard`) | `textile_dashboard.html` |
| `/textile/sales` and sales order actions | `textile.py` sales routes | `tx_sales_orders.html`, `tx_sales_form.html`, `tx_sales_view.html` |
| `/textile/purchases` and purchase actions | `textile.py` purchase routes | `tx_purchase_list.html`, `tx_purchase_form.html`, `tx_purchase_view.html` |
| Fabrics, yarn, production, and dyeing (`/textile/m/<kind>`) | `textile.py` generic master routes; field definitions are in `MASTERS` | `tx_master_list.html`, `tx_master_form.html` |
| Fabric design preview | `textile.py` (`design_preview`) | `tx_design_preview.html` |

## Front-end assets

| File | Purpose |
|---|---|
| `static/style.css` | Main showroom and shared application styles. |
| `static/textile.css` | Textile Manufacturing dashboard, forms, tables, and design-preview styles. |
| `static/app.js` | Shared browser-side behavior. |
| `static/ilogic-theme.css` | Additional iLogic theme overrides. |
| `static/app1.js`, `static/style1.css` | Alternate/older front-end assets; check references before editing. |
| `static/` image and font files | Logos, icons, backgrounds, and other visual assets referenced by templates. |

## Tests and configuration

| Path | Purpose |
|---|---|
| `tests/` | Automated tests for app behavior, access control, textile workflows, and other focused areas. |
| `requirements.txt` | Python package dependencies. |
| `.env` | Local environment configuration; keep credentials and secrets private. |
| `app.spec`, `TailorWebApp.spec` | PyInstaller packaging definitions for Windows executable builds. |
| `README.md` | Existing setup and Textile module notes. |

## Where to start when changing something

- **Showroom page or business logic:** find the route in `app.py`, then edit the
  template named by its `render_template(...)` call.
- **Manufacturing page or business logic:** find the route in `textile.py`,
  then edit the corresponding `tx_*.html` template.
- **Shared navigation/layout:** edit `templates/base.html`.
- **Appearance:** edit the relevant stylesheet in `static/`.
- **GST settings:** the Settings form is in `templates/settings.html`; saving
  and server-side order calculations are in `app.py`; order-entry display and
  live calculations are in the active `order_new*.html` templates.
- **Database fields:** showroom schema and migrations live in `app.py`;
  manufacturing `tx_*` schema lives in `textile.py`.
