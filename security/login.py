import json
import os
import urllib.request

BASE = f"http://127.0.0.1:{os.environ.get('PORT', '4200')}"
sessions = {}
for user in json.loads(os.environ["REPLICAS_APP_USERS"]):
    req = urllib.request.Request(f"{BASE}/login", json.dumps({"email": user["email"], "password": user["password"]}).encode(), {"content-type": "application/json"})
    with urllib.request.urlopen(req) as res:
        cookie = res.headers["set-cookie"].split(";")[0].split("=", 1)
    sessions[user["key"]] = {"cookies": {cookie[0]: cookie[1]}}
print(json.dumps(sessions))
