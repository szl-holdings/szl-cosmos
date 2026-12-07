"""Public-only Cosmos showcase. No credentials or private data required."""
import datetime, hashlib, json, pathlib, re, threading, time, urllib.parse, urllib.request, urllib.error

ROOT = pathlib.Path(__file__).resolve().parent
HUB = "https://huggingface.co"
KINDS = ("models", "datasets", "spaces")
ASSETS = {"/": ("index.html","text/html; charset=utf-8"),
           "/app.js": ("app.js","text/javascript; charset=utf-8"),
           "/style.css": ("style.css","text/css; charset=utf-8")}
MAX_ROWS = 1000
MAX_PAGES = 10
MAX_BYTES = 8_000_000
TTL = 30
COOLDOWN = 60
SECURITY = [("Cache-Control","no-store"),("X-Content-Type-Options","nosniff"),
            ("Referrer-Policy","no-referrer"),
            ("Content-Security-Policy","default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src 'self' data:; object-src 'none'; base-uri 'none'; form-action 'none'")]

def checked_url(url, kind):
    p = urllib.parse.urlsplit(url)
    if p.scheme != "https" or p.netloc != "huggingface.co" or p.path != "/api/" + kind or p.fragment:
        raise ValueError("unexpected upstream URL")
    return url

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        raise ValueError("unexpected upstream redirect")

def fetch(url,kind):
    checked_url(url,kind)
    req=urllib.request.Request(url,headers={"Accept":"application/json","User-Agent":"SZL-Cosmos-Public-Inventory/2.0"})
    with urllib.request.build_opener(NoRedirect()).open(req,timeout=8) as r:
        checked_url(r.geturl(),kind)
        raw=r.read(MAX_BYTES+1)
        if len(raw)>MAX_BYTES: raise ValueError("upstream size cap")
        return json.loads(raw),r.headers.get("Link","")

def sanitize(row,kind):
    if not isinstance(row,dict) or row.get("private") is not False:
        raise ValueError("public visibility not established")
    ident=row.get("id")
    rev=row.get("sha")
    if not isinstance(ident,str) or not re.fullmatch(r"SZLHOLDINGS/[A-Za-z0-9_.-]+",ident):
        raise ValueError("invalid identity")
    if not isinstance(rev,str) or not re.fullmatch(r"[a-f0-9]{40}",rev):
        raise ValueError("unbound revision")
    d=row.get("downloads")
    if type(d) is not int or d<0: d=None
    stamp=row.get("lastModified")
    if stamp is not None:
        if not isinstance(stamp,str) or datetime.datetime.fromisoformat(stamp.replace("Z","+00:00")).tzinfo is None:
            raise ValueError("invalid timestamp")
    return {"kind":kind,"id":ident,"revision":rev,"updated":stamp,"downloads":d,"visibility":"public"}

def inventory(reader=fetch):
    rows=[]
    for kind in KINDS:
        url=HUB+"/api/"+kind+"?"+urllib.parse.urlencode({"author":"SZLHOLDINGS","full":"true","limit":"100"})
        seen=set();visited=set()
        for page in range(MAX_PAGES):
            checked_url(url,kind)
            if url in visited:raise ValueError("pagination loop")
            visited.add(url)
            batch,link=reader(url,kind)
            if not isinstance(batch,list):raise ValueError("unexpected list")
            for item in batch:
                row=sanitize(item,kind)
                if row["id"] in seen:raise ValueError("duplicate identity")
                seen.add(row["id"]);rows.append(row)
                if len(seen)>MAX_ROWS:raise ValueError("row cap")
            nxt=re.findall(r'<([^>]+)>\s*;\s*rel\s*=\s*"?next"?',link,re.I)
            if not nxt:
                if re.search(r'\bnext\b',link,re.I):raise ValueError("unparsed pagination")
                break
            if len(nxt)!=1:raise ValueError("ambiguous pagination")
            url=urllib.parse.urljoin(url,nxt[0])
        else:raise ValueError("page cap")
    rows.sort(key=lambda x:(x["kind"],x["id"]))
    return {"schema":"szl.cosmos.public-inventory/v2",
            "observed_at":datetime.datetime.now(datetime.timezone.utc).isoformat(),
            "scope":"Anonymous Hub list endpoints; repository counts, not trained or qualified models. Org cards not returned by the list are excluded.",
            "counts":{k:sum(r["kind"]==k for r in rows) for k in KINDS},"rows":rows}

class PublicCache:
    def __init__(self,loader=inventory,clock=time.monotonic):
        self.loader=loader;self.clock=clock;self.lock=threading.Lock()
        self.data=None;self.until=0;self.blocked_until=0
    def read(self):
        with self.lock:
            now=self.clock()
            if self.data is not None and now<self.until:return self.data
            self.data=None
            if now<self.blocked_until:raise RuntimeError("upstream cooldown")
            try: self.data=self.loader()
            except Exception:
                self.blocked_until=self.clock()+COOLDOWN
                raise
            self.until=self.clock()+TTL
            return self.data

CACHE=PublicCache()
SOURCE_FILES=("app.py","index.html","app.js","style.css","requirements.txt","Dockerfile")
def file_hashes():
    return {n:hashlib.sha256((ROOT/n).read_bytes()).hexdigest() for n in SOURCE_FILES}

def response(start,status,content,ctype):
    start(status,SECURITY+[("Content-Type",ctype),("Content-Length",str(len(content)))])
    return [content]

def jsonify(start,status,data):
    return response(start,status,json.dumps(data,ensure_ascii=True,allow_nan=False,separators=(",",":")).encode(),"application/json; charset=utf-8")

def app(environ,start):
    if environ.get("REQUEST_METHOD")!="GET":
        return jsonify(start,"405 Method Not Allowed",{"error":"method_not_allowed"})
    path=environ.get("PATH_INFO","")
    if path=="/healthz":
        return jsonify(start,"200 OK",{"status":"serving","source_files":file_hashes(),"inventory_health":"separate API"})
    if path=="/api/inventory":
        try:return jsonify(start,"200 OK",CACHE.read())
        except Exception:return jsonify(start,"503 Service Unavailable",{"error":"public_inventory_unavailable","rows":[]})
    if path in ASSETS:
        name,ctype=ASSETS[path]
        return response(start,"200 OK",(ROOT/name).read_bytes(),ctype)
    return jsonify(start,"404 Not Found",{"error":"not_found"})
