import json
# Streaming audit; never modify playlist or download the rate-limited primary guide.
from pathlib import Path
import scripts.check_metadata as m
try:
    result = m.alternate_epg()
except Exception as e:
    result = {"status":"error","error":str(e)}
print(json.dumps(result,ensure_ascii=False,indent=2))
Path("reports").mkdir(exist_ok=True)
Path("reports/alternate-epg.json").write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding="utf-8")
