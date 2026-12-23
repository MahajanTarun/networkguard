from client import *
new='brand-new-domain.test'; url='http://127.0.0.1:8080/nsfw.txt?v=2'
async def m():
    e=await ep('10.231.20.5'); print('before',(await ask(e,new,1))[1])
    fut=asyncio.get_running_loop().run_in_executor(None,lambda:(time.time(),api('filtering/refresh',{'whitelist':False}),time.time()))
    n=lost=0;t0=time.time();seen=None
    while time.time()-t0<15:
        x,a=await ask(e,new,n%60000+2); n+=1; lost+=a is None
        if a=='0.0.0.0' and not seen: seen=time.time()-t0
        await asyncio.sleep(.01)
    r=await fut; print('refresh result',r[1],f'api {r[2]-r[0]:.1f}s; new rule active after {seen and round(seen,1)}s; queries={n} lost={lost}')
asyncio.run(m())
