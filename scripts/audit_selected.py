import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from scripts.check_streams import inspect_source
rows=json.loads(Path("research/selected-2026-12-01.json").read_text(encoding="utf-8"))["candidates"]
with ThreadPoolExecutor(max_workers=4) as pool:
    results=list(pool.map(inspect_source,rows))
for row,result in zip(rows,results):
    print(json.dumps({"name":row["name"],**result},ensure_ascii=False))
Path("reports").mkdir(exist_ok=True)
Path("reports/selected-channels.json").write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding="utf-8")
