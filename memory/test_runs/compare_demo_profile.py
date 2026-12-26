"""Run the demo profiler on 5 sample companies and save results (before/after model move)."""
import json
import sys
import time

sys.path.insert(0, "/app/backend")
import re
import requests  # noqa: E402
from routes.demo_enrich import _extract_meta  # noqa: E402
from routes import demo_profile  # noqa: E402

COMPANIES = [("Freshworks", "freshworks.com"), ("Zerodha", "zerodha.com"), ("Notion", "notion.so"),
             ("Allbirds", "allbirds.com"), ("Practo", "practo.com")]

label = sys.argv[1]
out = {}
for name, domain in COMPANIES:
    try:
        html = requests.get(f"https://{domain}", timeout=8, headers={"User-Agent": "Mozilla/5.0"}).text[:400000]
    except Exception:
        html = ""
    meta = _extract_meta(html) if html else {}
    t0 = time.time()
    prof = demo_profile.build_profile(name, domain, meta.get("title"), meta.get("description"), re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", html or "", flags=re.S | re.I)))[:6000])
    secs = round(time.time() - t0, 1)
    out[domain] = {"seconds": secs, "profile": prof}
    print(domain, secs, (prof or {}).get("source"), (prof or {}).get("business_model"), (prof or {}).get("industry_label"))
json.dump(out, open(f"/app/memory/test_runs/demo_profile_{label}.json", "w"), indent=1)
