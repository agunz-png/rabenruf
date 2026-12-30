import os,json,subprocess
from pathlib import Path
from dzt_import import main,PROVIDER
os.environ["DZT_API_KEY"]=os.environ["DZT_TEST_API_KEY"]
path=Path("herold-funde.json")
old=json.loads(path.read_text())
ret=main()
new=json.loads(path.read_text())
assert set(e["id"] for e in old) <= set(e["id"] for e in new), "lost existing fund"
for e in new:
    if e.get("source_provider")==PROVIDER:
        print("DZT_CANDIDATE "+json.dumps({k:e.get(k) for k in ("id","name","city","start","end","source","source_license","postcode","venue","lat","lng","hoursReview")},ensure_ascii=False))
print("DZT_TEST_PRESERVED",len(old),len(new),ret)
raise SystemExit(ret)
