from client import *
lists(); d=sorted(L['nsfw'])[1000]
async def m():
    e=await ep('10.231.20.5'); t0=time.time(); first=blk=None; un=0; i=1
    print('ready',flush=True); down=None
    while time.time()-t0<25:
        x,a=await ask(e,d,i,.2); i+=1; now=time.time()
        if a is None:
            down=down or now
        elif down:
            first=first or now
            if a=='0.0.0.0': blk=now; break
            un+=1
        await asyncio.sleep(.02)
    print(f'restart: DNS back after {first-down:.1f}s, blocking after {blk-down:.1f}s, answered unfiltered in between: {un}')
asyncio.run(m())
