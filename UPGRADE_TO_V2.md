# Upgrading an existing installation (v1 -> v2)

Your data (products, sales, users, forecasts) is **kept**. About 2 minutes.

1. **Stop the server** (`Ctrl + C` in the VS Code terminal).
2. **Copy the new files over the old project.** Extract this zip into your existing project folder and choose *Replace all*.
   The zip contains no `.env` and no `.venv`, so your settings and virtual environment are untouched.
3. In the VS Code terminal (with `(.venv)` active):
   ```powershell
   pip install -r requirements.txt          # installs openpyxl (Excel export)
   python -m scripts.migrate_v2             # adds the new tables/columns, keeps all data
   ```
   Expected output: `[OK] created table customers ...`, `[OK] added sale_items.unit_cost ...`, `Migration complete.`
   (Running it twice is harmless.)
4. *(optional)* add these lines to your `.env` to personalise invoices:
   ```ini
   SHOP_NAME=My Shop Name
   SHOP_ADDRESS=Karachi, Pakistan
   SHOP_PHONE=0300-0000000
   CURRENCY_SYMBOL=Rs
   ```
5. Start again: `python -m uvicorn app.main:app --reload`, then press `Ctrl + Shift + R` in the browser.

**Want fresh demo data (customers, returns, audit entries) too?** Run `python -m scripts.seed_data --reset`.
WARNING: this deletes ALL existing data and re-creates the demo data.
