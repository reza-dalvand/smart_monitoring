import sys
import urllib.request

req = urllib.request.Request(
    "http://127.0.0.1:8010/healthz",
    headers={"Host": "school.rezadalvand.ir", "X-Forwarded-Proto": "https"},
)
try:
    with urllib.request.urlopen(req, timeout=5) as resp:
        sys.exit(0 if resp.status == 200 else 1)
except Exception:
    sys.exit(1)