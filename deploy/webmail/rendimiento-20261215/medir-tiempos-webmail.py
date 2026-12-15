import sys,re,gzip,collections
pat=re.compile(r'\[(\d+)/(\w+)/\d+:(\d+):[^\]]*\] "(\w+) ([^ ?"]*)[^"]*" (\d+) .* rt=([\d.]+) urt=([\d.\-]+)')
def cat(u):
    u=re.sub(r'/\d+','/N',u); u=re.sub(r'/[0-9a-f-]{20,}','/ID',u)
    return '/'.join(u.split('/')[:4])
for f in sys.argv[1:]:
    op=gzip.open if f.endswith('.gz') else open
    d=collections.defaultdict(list)
    for l in op(f,'rt',errors='replace'):
        m=pat.search(l)
        if not m: continue
        h=int(m.group(3))
        if h<8 or h>17: continue
        u=m.group(5)
        if not u.startswith('/api'): continue
        d[m.group(4)+' '+cat(u)].append(float(m.group(7)))
    allv=sorted(v for x in d.values() for v in x)
    def p(a,q): return a[min(len(a)-1,int(len(a)*q))] if a else 0
    print(f"== {f.split('/')[-1]}  peticiones API 08-18h: {len(allv)}  p50 {p(allv,.5):.2f}s p95 {p(allv,.95):.2f}s p99 {p(allv,.99):.2f}s  >3s: {sum(1 for v in allv if v>3)}")
    top=sorted(d.items(), key=lambda kv: -sum(1 for v in kv[1] if v>1))[:8]
    for k,v in top:
        v.sort(); print(f"   {k[:60]:60} n={len(v):6} p50={p(v,.5):.2f} p95={p(v,.95):.2f} max={v[-1]:.1f} >1s={sum(1 for x in v if x>1)}")
