"""Stdlib only, runs on the host: new input.json for a seed, keeping team/contact from the previous one.
Usage: python3 harness/init_input.py <seed> [input.json]"""
import json
import os
import sys

seed, path = sys.argv[1], (sys.argv[2] if len(sys.argv) > 2 else "input.json")
old = json.load(open(path, encoding="utf-8")) if os.path.exists(path) else {}
new = json.load(open(os.path.join(os.path.dirname(__file__), "..", "input.example.json"), encoding="utf-8"))
new.update(seed_domain=seed.strip().lower(), team=old.get("team", new["team"]), contact=old.get("contact", new["contact"]))
json.dump(new, open(path, "w", encoding="utf-8"), indent=2)
print(f"{path}: seed={new['seed_domain']} team={new['team']} (found_at and category_claim are filled automatically)")
