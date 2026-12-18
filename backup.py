"""Consistent online SQLite backup. Run from this directory; keep copies private."""
import os, sqlite3, time
from pathlib import Path
base=Path(__file__).resolve().parent
data=Path(os.environ.get("CONTEST_DATA",base/"data"))
source=data/"contest.sqlite"
if not source.exists():raise SystemExit("Chưa có dữ liệu.")
dest=data/"backups"/time.strftime("contest-%Y%m%d-%H%M%S.sqlite")
dest.parent.mkdir(parents=True,exist_ok=True)
src=sqlite3.connect(source);out=sqlite3.connect(dest)
with out:src.backup(out)
assert out.execute("PRAGMA integrity_check").fetchone()[0]=="ok"
out.close();src.close()
print("Đã lưu bản sao:",dest)
