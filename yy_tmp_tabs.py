import json, urllib.request
lst = json.loads(urllib.request.urlopen("http://127.0.0.1:9334/json/list", timeout=10).read())
for t in lst:
    if t.get("type") == "page":
        print(t.get("id"), t.get("url")[:100], t.get("title")[:40])
