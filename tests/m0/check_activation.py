"""How long after the API reports a list does AdGuard Home enforce it? Is any update lost?"""
from client import *
lists(); C=['baseline','nsfw','gambling','bypass']; N=int(sys.argv[1]) if len(sys.argv)>1 else 6
def only(c):
    o=[x for x in C if x!=c]
    return next(d for d in sorted(L[c])[500:] if not hit(d,o))
D={c:only(c) for c in C}
def add(c): api('filtering/add_url',{'name':'ng:'+c,'url':f'http://127.0.0.1:8080/{c}.txt','whitelist':False})
async def m():
    e=await ep('10.231.30.5'); i=0; loop=asyncio.get_running_loop()
    for k in range(N):
        for f in api('filtering/status')['filters'] or []: api('filtering/remove_url',{'url':f['url'],'whitelist':False})
        for _ in range(400):                                   # wait until nothing is enforced
            i+=1
            if not any([(await ask(e,D[c],(i*4+j)%65000+1))[1]=='0.0.0.0' for j,c in enumerate(C)]): break
            await asyncio.sleep(.05)
        else: print('old rules never left'); return
        ret={};act={};t0=time.time()
        def run():
            for c in C: add(c); ret[c]=time.time()-t0
        fut=loop.run_in_executor(None,run)
        while len(act)<4 and time.time()-t0<30:
            for c in C:
                if c in act: continue
                i+=1
                if (await ask(e,D[c],i%65000+1))[1]=='0.0.0.0': act[c]=time.time()-t0
            await asyncio.sleep(.02)
        await fut
        print(f'round {k+1}:',', '.join(f'{c} reported {ret[c]:.1f}s enforced '+(f'{act[c]:.1f}s' if c in act else 'NEVER (30s)') for c in C))
asyncio.run(m())
