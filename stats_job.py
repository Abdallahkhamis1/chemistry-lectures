import json, os, re, datetime, urllib.request
T = os.environ["CF_API_TOKEN"]
A = "cde110be53192edf63053e8a216ef442"
URL = "https://api.cloudflare.com/client/v4/graphql"
F = "datetime_geq:$s,datetime_leq:$e,requestPath_notlike:\"%ev-%\""
Q = """query($a:String!,$s:Time!,$e:Time!){viewer{accounts(filter:{accountTag:$a}){
total:rumPageloadEventsAdaptiveGroups(filter:{%(F)s},limit:1){count sum{visits}}
pages:rumPageloadEventsAdaptiveGroups(filter:{%(F)s},limit:10,orderBy:[count_DESC]){count sum{visits} dimensions{requestPath}}
refs:rumPageloadEventsAdaptiveGroups(filter:{%(F)s},limit:10,orderBy:[count_DESC]){count sum{visits} dimensions{refererHost}}
countries:rumPageloadEventsAdaptiveGroups(filter:{%(F)s},limit:10,orderBy:[count_DESC]){count sum{visits} dimensions{countryName}}
days:rumPageloadEventsAdaptiveGroups(filter:{%(F)s},limit:10,orderBy:[date_ASC]){count sum{visits} dimensions{date}}
evs:rumPageloadEventsAdaptiveGroups(filter:{datetime_geq:$s,datetime_leq:$e,requestPath_like:"%%ev-%%"},limit:50){count dimensions{requestPath}}
}}}""" % {"F": F}
def run(s, e):
    body = json.dumps({"query": Q, "variables": {"a": A, "s": s, "e": e}}).encode()
    r = urllib.request.Request(URL, data=body, headers={"Authorization": "Bearer " + T, "Content-Type": "application/json"})
    d = json.load(urllib.request.urlopen(r, timeout=60))
    if d.get("errors"):
        raise SystemExit("API error: " + json.dumps(d["errors"])[:300])
    a = d["data"]["viewer"]["accounts"][0]
    t = (a["total"] or [{"count": 0, "sum": {"visits": 0}}])[0]
    row = lambda g, k: [{"name": x["dimensions"][k] or "", "views": x["count"], "visits": x["sum"]["visits"]} for x in g]
    ev = {}
    for x in a["evs"]:
        m = re.search(r"ev-([pf])([1-4])\.html", x["dimensions"]["requestPath"] or "")
        if m:
            ev[m.group(1) + m.group(2)] = ev.get(m.group(1) + m.group(2), 0) + x["count"]
    return {"views": t["count"], "visits": t["sum"]["visits"],
            "pages": row(a["pages"], "requestPath"), "referrers": row(a["refs"], "refererHost"),
            "countries": row(a["countries"], "countryName"), "days": row(a["days"], "date")}, ev
now = datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0)
f = lambda d: d.strftime("%Y-%m-%dT%H:%M:%SZ")
h24, e24 = run(f(now - datetime.timedelta(hours=24)), f(now))
d7, e7 = run(f(now - datetime.timedelta(days=7)), f(now))
# release download counts (cumulative) from GitHub
rq = urllib.request.Request("https://api.github.com/repos/Abdallahkhamis1/chemistry-lectures/releases",
                            headers={"Authorization": "Bearer " + os.environ["GH_TOKEN"], "Accept": "application/vnd.github+json"})
tot = {str(i): 0 for i in range(1, 5)}
for rel in json.load(urllib.request.urlopen(rq, timeout=60)):
    for asset in rel.get("assets", []):
        m = re.fullmatch(r"lecture([1-4])\.mp4", asset["name"])
        if m:
            tot[m.group(1)] += asset["download_count"]
path = "stats-data.json"
old = json.load(open(path)) if os.path.exists(path) else {}
hist = (old.get("dl") or {}).get("hist") or []
parse = lambda s: datetime.datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=datetime.timezone.utc)
if not hist or hist[-1][1] != tot or (now - parse(hist[-1][0])) > datetime.timedelta(hours=6):
    hist.append([f(now), tot])
hist = [h for h in hist if now - parse(h[0]) <= datetime.timedelta(days=9)]
def base(delta):
    cut = now - delta
    older = [h for h in hist if parse(h[0]) <= cut]
    return (older[-1] if older else hist[0])[1]
def lect(ev, delta):
    b = base(delta)
    return {str(i): {"plays": ev.get("p%d" % i, 0), "dlv": max(tot[str(i)] - b.get(str(i), 0), 0),
                     "dlv_clicks": ev.get("d%d" % i, 0), "pdf": ev.get("f%d" % i, 0)} for i in range(1, 5)}
h24["lectures"] = lect(e24, datetime.timedelta(hours=24))
d7["lectures"] = lect(e7, datetime.timedelta(days=7))
out = {"h24": h24, "d7": d7, "dl": {"total": tot, "since": hist[0][0], "hist": hist}}
prev = dict(old); prev.pop("updated", None)
if prev != out:
    out["updated"] = f(now)
    json.dump(out, open(path, "w"), ensure_ascii=False, indent=1)
    print("updated")
else:
    print("no change")
