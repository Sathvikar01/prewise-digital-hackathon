"""Display filter for the recording: masks contact identifiers (as the repo's dashboard does) and fits lines to the
terminal. Reads stdin, writes stdout. Not part of the application."""
import re
import sqlite3
import sys

WIDTH = 196
known = set()
for db in ("runs/demo/crm.sqlite", "runs/server/crm.sqlite"):
    try:
        con = sqlite3.connect(db)
        for tbl in [r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")]:
            cols = [r[1] for r in con.execute(f"PRAGMA table_info({tbl})")]
            for c in ("email", "phone", "ig_handle", "value"):
                if c in cols:
                    known |= {r[0] for r in con.execute(f"SELECT {c} FROM {tbl}") if isinstance(r[0], str) and r[0]}
    except sqlite3.Error:
        pass


def m(a: str) -> str:
    if "@" in a:
        loc, dom = a.split("@", 1)
        return loc[:1] + "***@" + dom
    return a[:2] + "***"


known = {k for k in known if len(k) >= 5 and not k.startswith(("{", "[")) and " " not in k}
EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
PHONE = re.compile(r"(?<![\w-])\+?\d[\d -]{8,}\d(?![\w-])")
for line in sys.stdin:
    line = line.rstrip("\n")
    for k in sorted(known, key=len, reverse=True):
        line = line.replace(k, m(k).ljust(len(k)))
    line = EMAIL.sub(lambda x: x.group() if "***@" in x.group() else m(x.group()).ljust(len(x.group())), line)
    line = PHONE.sub(lambda x: x.group()[:3] + "*******" + x.group()[-2:] if not re.match(r"\d{4}-\d\d", x.group()) else x.group(), line)
    print(line if len(line) <= WIDTH else line[:WIDTH - 1] + "…")
