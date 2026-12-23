import asyncio,json,random,struct,sys,time,urllib.request,base64,os,socket
A='10.231.0.2'; PW=os.environ['PW']; random.seed(7)
def api(p,b=None,t=170):
    r=urllib.request.Request(f'http://{A}:3000/control/{p}',data=None if b is None else json.dumps(b).encode(),headers={'Content-Type':'application/json','Authorization':'Basic '+base64.b64encode(f'admin:{PW}'.encode()).decode()})
    try:
        x=urllib.request.urlopen(r,timeout=t).read()
    except urllib.error.HTTPError as e: raise SystemExit(f'{p}: {e.code} {e.read()[:300]}')
    try: return json.loads(x)
    except ValueError: return x.decode()
def q(n,i): return struct.pack('>HHHHHH',i,0x100,1,0,0,0)+b''.join(bytes([len(l)])+l.encode() for l in n.split('.'))+b'\0\0\1\0\1'
class P(asyncio.DatagramProtocol):
    def __init__(s): s.w={}
    def datagram_received(s,d,a):
        f=s.w.pop(struct.unpack('>H',d[:2])[0],None)
        if f and not f.done(): f.set_result((time.perf_counter(),d))
async def ep(src): return await asyncio.get_running_loop().create_datagram_endpoint(P,local_addr=(src,0),remote_addr=(A,53))
async def ask(e,n,i,to=3):
    t,p=e; f=asyncio.get_running_loop().create_future(); p.w[i]=f; t0=time.perf_counter(); t.sendto(q(n,i))
    try: t1,d=await asyncio.wait_for(f,to)
    except asyncio.TimeoutError: p.w.pop(i,None); return None,None
    rc=d[3]&15; ip='.'.join(map(str,d[-4:])) if struct.unpack('>H',d[6:8])[0] else f'none/{rc}'
    return (t1-t0)*1e3,ip
async def many(src,names,conc=32):
    e=await ep(src); sem=asyncio.Semaphore(conc)
    async def one(i,n):
        async with sem: return await ask(e,n,i)
    r=await asyncio.gather(*(one(i+1,n) for i,n in enumerate(names))); e[0].close(); return r
async def load(src,names,qps,secs):
    e=await ep(src); ts=[]; t0=time.perf_counter(); N=qps*secs
    for i in range(N):
        d=t0+i/qps-time.perf_counter()
        if d>0: await asyncio.sleep(d)
        ts.append(asyncio.create_task(ask(e,names[i%len(names)],i%65535+1)))
    r=await asyncio.gather(*ts); el=time.perf_counter()-t0; e[0].close()
    l=sorted(x for x,_ in r if x is not None); g=lambda p:l[min(len(l)-1,int(len(l)*p))]
    return f'sent={N} lost={N-len(l)} qps={N/el:.0f} p50={g(.5):.2f} p95={g(.95):.2f} p99={g(.99):.2f} max={l[-1]:.1f} ms'
L={}
def lists():
    for n in ('baseline','nsfw','gambling','bypass'): L[n]={l[2:l.index('^')] for l in open(f'/lists/{n}.txt') if l[0]=='|'}
def hit(d,cats):
    p=d.split('.'); return any('.'.join(p[i:]) in L[c] for c in cats for i in range(len(p)))
