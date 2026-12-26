"""READ-ONLY preview: how normalize_channel() would relabel existing leads. Writes nothing.

Usage: python scripts/preview_channel_normalization.py [tenant_id]
"""
import sys
from collections import Counter

sys.path.insert(0, "/app/backend")
from deps import db  # noqa: E402
from services.lead_channels import normalize_channel  # noqa: E402

q = {"tenant_id": sys.argv[1]} if len(sys.argv) > 1 else {}
moves = Counter()
for lead in db["leads"].find(q, {"_id": 0, "source_channel": 1, "utm_source": 1, "utm_medium": 1, "attribution": 1}):
    a = lead.get("attribution") or {}
    new = normalize_channel(lead.get("utm_source") or a.get("utm_source"), lead.get("utm_medium") or a.get("utm_medium"),
                            a.get("gclid"), a.get("fbclid"), a.get("referrer"))["channel"]
    moves[(lead.get("source_channel") or "(none)", lead.get("utm_source") or "(none)", new)] += 1

print(f"{'current source_channel':28} {'raw utm_source':22} {'would become':18} leads")
for (cur, raw, new), n in moves.most_common():
    print(f"{cur[:28]:28} {raw[:22]:22} {new:18} {n}")
print("total leads:", sum(moves.values()))
