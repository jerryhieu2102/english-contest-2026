#!/usr/bin/env python3
"""Create the static upload bundle. Its only configuration is a public API origin."""
from pathlib import Path
from urllib.parse import urlsplit
import argparse, json, re, shutil
ROOT=Path(__file__).resolve().parent
parser=argparse.ArgumentParser(description="Tạo thư mục NETLIFY_UPLOAD (chỉ giao diện).")
parser.add_argument("backend", nargs="?", default="", help="HTTPS origin, ví dụ https://your-service.up.railway.app")
parser.add_argument("--output", type=Path, default=ROOT/"NETLIFY_UPLOAD")
a=parser.parse_args()
origin=a.backend.rstrip("/")
if origin:
    u=urlsplit(origin)
    if u.scheme!="https" or not re.fullmatch(r"[A-Za-z0-9.-]+(?::[0-9]{1,5})?",u.netloc) or u.path or u.query or u.fragment or not u.hostname:
        parser.error("Nhập HTTPS origin, không có path, query, credentials hoặc fragment.")
dest=a.output.resolve()
if dest in (ROOT,ROOT/"public") or ROOT/"public" in dest.parents:
    parser.error("Không ghi vào thư mục mã nguồn.")
dest.mkdir(parents=True,exist_ok=True)
static=dest/"static";static.mkdir(exist_ok=True)
shutil.copy2(ROOT/"public"/"index.html",dest/"index.html")
for file in ("app.js","styles.css"):shutil.copy2(ROOT/"public"/file,static/file)
shutil.copytree(ROOT/"public"/"assets",static/"assets",dirs_exist_ok=True)
(static/"config.js").write_text("// Public configuration only. Never put passwords/PIN here.\nwindow.CONTEST_CONFIG = "+json.dumps({"mode":"netlify","apiBase":origin})+";\n",encoding="utf8")
(dest/"_redirects").write_text("".join(f"/{p} /index.html 200\n/{p}/ /index.html 200\n" for p in ("organizer","contestant","stage")),encoding="utf8")
connect="'self'"+(" "+origin+" wss://"+urlsplit(origin).netloc if origin else "")
(dest/"_headers").write_text(f"""/*
  X-Content-Type-Options: nosniff
  Referrer-Policy: no-referrer
  X-Frame-Options: DENY
  Permissions-Policy: camera=(), microphone=(), geolocation=()
  Content-Security-Policy: default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; media-src 'self'; connect-src {connect}; frame-ancestors 'none'; base-uri 'none'; form-action 'self'
  Cache-Control: no-cache
/static/assets/*
  Cache-Control: public, max-age=3600, must-revalidate
""",encoding="utf8")
print(f"Netlify upload: {dest}")
print(f"Backend: {origin or 'CHƯA CẤU HÌNH — chỉ xem trang đầu, chưa thi được'}")
