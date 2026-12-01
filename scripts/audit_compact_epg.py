import collections, concurrent.futures, datetime, gzip, json, re, unicodedata, urllib.request, xml.etree.ElementTree as ET
from pathlib import Path
cfg=json.loads(Path("channels.json").read_text(encoding="utf-8"))
channels=[c for c in cfg["channels"] if any(s["role"]=="primary" for s in c["sources"])]
extra={1:["Первый","Первый HD","Первый канал HD"],2:["Россия 1 (+2)","Россия-1 +2","Россия 1 +2","Россия 1 HD (+2)","Россия1 (+2)"],3:["Россия-24","Россия 24 HD"],4:["Рен ТВ HD","РЕН-ТВ","РЕН"],5:["Известия","Известия HD"],6:["Звезда HD"],7:["ТВЦ","ТВЦ HD","ТВ Центр HD"],8:["Мир HD"],9:["ОТВ (Челябинск)","ОТВ Челябинск","ОТВ HD (Челябинск)"],10:["РБК HD"],11:["Москва-24","Москва 24 HD"],12:["360","360 HD","360° Подмосковье"],15:["Культура","Россия К","Россия Культура","Россия К HD"],20:["Матч!","Матч! HD","Матч ТВ HD"],21:["RTД","RT Д Русский","RTД Русский","RTД HD"],24:["Nano HD","Нано HD"],27:["НТВ Неизвестная Россия"],29:["Советское кино HD"],30:["Неизвестная Планета HD"]}
def norm(s): return re.sub(r"[^\w]+","",unicodedata.normalize("NFKC",s or "").casefold().replace("ё","е"))
aliases={c["position"]:{norm(x) for x in [c["name"],*c.get("epg_aliases",[]),*extra.get(c["position"],[])]} for c in channels}
# Preserve Russia 1 +2; do not match unshifted federal schedule.
aliases[2]={x for x in aliases[2] if "2" in x}
sources=[("epgone-lite","https://epg.one/epg2.xml"),("epgone-ru","https://epg.one/ru2.xml.gz"),("freeepg-ru","https://free-epg.de/api/epg/ru.xml.gz"),("epgpw-ru","https://epg.pw/xmltv/epg_RU.xml.gz")]
def check(item):
    key,url=item
    try:
        matched={}; counts=collections.Counter(); ends={}
        req=urllib.request.Request(url,headers={"User-Agent":"Personal-IPTV-monitor/0.5"})
        with urllib.request.urlopen(req,timeout=35) as res:
            size=res.headers.get("Content-Length")
            import io
            buf=io.BufferedReader(res)
            stream=gzip.GzipFile(fileobj=buf) if buf.peek(2)[:2]==b"\x1f\x8b" else buf
            class Reader:
                def __init__(self): self.total=0
                def read(self,n=-1):
                    data=stream.read(min(n if n>=0 else 65536,65536))
                    self.total+=len(data)
                    if self.total>400_000_000: raise ValueError("decompressed limit")
                    return data
            reader=Reader()
            it=ET.iterparse(reader,events=("start","end")); _,root=next(it)
            if root.tag!="tv": raise ValueError("not XMLTV")
            depth=1
            for event,e in it:
                if event=="start": depth+=1; continue
                if depth==2:
                    if e.tag=="channel":
                        names=[x.text or "" for x in e.findall("display-name")]
                        ps=[p for p,a in aliases.items() if any(norm(n) in a for n in names)]
                        if ps: matched[e.get("id")]=(ps,names)
                    elif e.tag=="programme":
                        ident=e.get("channel")
                        if ident in matched:
                            counts[ident]+=1
                            ends[ident]=max(ends.get(ident,""),e.get("stop",""))
                    root.remove(e)
                depth-=1
        today=datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%d")
        result=[{"position":c["position"],"name":c["name"],"matches":[{"id":i,"names":names,"programmes":counts[i],"last_stop":ends.get(i,"")} for i,(ps,names) in matched.items() if c["position"] in ps and counts[i] and ends.get(i,"")[:8]>=today]} for c in channels]
        return {"source":key,"url":url,"status":"parsed","content_length":size,"decompressed_bytes":reader.total,"coverage":sum(bool(x["matches"]) for x in result),"channels":result}
    except Exception as e: return {"source":key,"url":url,"status":"error","error":str(e)}
with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool: results=list(pool.map(check,sources))
for result in results: print(json.dumps(result,ensure_ascii=False))
Path("reports").mkdir(exist_ok=True)
Path("reports/compact-epg.json").write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding="utf-8")
