from client import *
n=sys.argv[1]; t0=time.time()
r=api('filtering/add_url',{'name':'ng:'+n,'url':f'http://127.0.0.1:8080/{n}.txt','whitelist':False}); print('S3 add',n,f'{time.time()-t0:.1f}s',str(r).strip())
for _ in range(60):
    f={x['name']:x['rules_count'] for x in api('filtering/status')['filters']}
    if f.get('ng:'+n): break
    time.sleep(.5)
print('  counts',f)
