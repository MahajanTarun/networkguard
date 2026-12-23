from client import *
async def m(tag):
    for k in range(3): print(tag,'uncached',await load('10.231.10.5',[f'{tag}{k}-{i}.nolist.test' for i in range(6000)],1000,6))
asyncio.run(m(sys.argv[1]))
