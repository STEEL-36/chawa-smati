import sqlite3
from pathlib import Path
for p in ["biztrack.db", "zenith.db"]:
    if not Path(p).exists():
        print(p, "MISSING_FILE")
        continue
    c = sqlite3.connect(p)
    tables = [r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY 1")]
    platform = [t for t in tables if "platform" in t or t in ("plans","subscriptions","tenant_status","tenant_usage","tenant_billing_profiles","payments")]
    print("FILE", p, "total_tables", len(tables))
    print("platform_related", platform)
    for t in platform:
        try:
            n = c.execute(f"SELECT COUNT(*) FROM [{t}]").fetchone()[0]
            print(" ", t, "rows", n)
        except Exception as e:
            print(" ", t, "ERR", e)
