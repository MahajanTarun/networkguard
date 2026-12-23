from client import *
lists()
async def m():
    C={'baseline','nsfw','gambling','bypass'}
    S={c:random.sample(sorted(L[c]),400) for c in C}; clean=[f'c{i}.nolist.test' for i in range(400)]
    who={'10.231.10.5':['baseline'],'10.231.20.5':['baseline','nsfw'],'10.231.30.5':list(C),'10.231.99.5':['baseline']}
    for ip,cats in who.items():
        bad=[];tot=0;b=0
        for c,ds in [*S.items(),('clean',clean),('sub',['x.'+d for d in S['nsfw'][:200]])]:
            for d,(ms,a) in zip(ds,await many(ip,ds)):
                tot+=1; blocked=a=='0.0.0.0'; b+=blocked
                if a is None or blocked!=hit(d,cats): bad.append((c,d,a))
        print('S2 match',ip,sorted(cats),f'checked={tot} blocked={b} wrong={len(bad)}',bad[:4])
    only=lambda c:[d for d in S[c] if not any(hit(d,[o]) for o in C-{c})][:3]
    probe={c:only(c) for c in ('nsfw','gambling','bypass')}
    for ip,d in {'10.231.49.5':'wideA only','10.231.50.5':'wideA+narrowA, wide added first','10.231.66.5':'wideB+narrowB, narrow added first','10.231.50.9':'exact IP inside both'}.items():
        r=[c for c,ds in probe.items() if all(a=='0.0.0.0' for _,a in await many(ip,ds))]
        print('S2 overlap',d,'-> blocked categories',r)
    print('uncached',await load('10.231.10.5',[f'v{i}.nolist.test' for i in range(10000)],1000,8))
    await many('10.231.10.5',clean); print('cached  ',await load('10.231.10.5',clean,1000,8))
    print('blocked baseline',await load('10.231.10.5',S['baseline'],1000,8))
    print('blocked tagged  ',await load('10.231.30.5',[d for d in S['gambling']],1000,8))
asyncio.run(m())
