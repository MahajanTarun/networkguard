from client import *
import threading
lists(); S=random.sample(sorted(L['nsfw']),300)
async def m():
    # DNS while every list is re-downloaded and rebuilt
    ex=asyncio.get_running_loop().run_in_executor(None,lambda:(time.sleep(1),api('filtering/set_url',{'url':'http://127.0.0.1:8080/nsfw.txt','whitelist':False,'data':{'name':'ng:nsfw','url':'http://127.0.0.1:8080/nsfw.txt?v=2','enabled':True}}),api('filtering/refresh',{'whitelist':False}))[1:])
    e=await ep('10.231.20.5'); lost=un=n=0; ms=[]; t0=time.time()
    while time.time()-t0<12:
        r=await asyncio.gather(*(ask(e,random.choice(S),(n+k)%65000+1) for k in range(10))); n+=10
        for x,a in r:
            if a is None: lost+=1
            else:
                ms.append(x); un+=a!='0.0.0.0'
        await asyncio.sleep(.02)
    ms.sort(); print('during list swap + refresh:',f'sent={n} lost={lost} unblocked={un} p99={ms[int(len(ms)*.99)]:.1f} max={ms[-1]:.1f} ms',await ex)
asyncio.run(m())
