import re,sys,os
raw,out=sys.argv[1:3]; os.makedirs(out,exist_ok=True)
def load(*fs):
    s=set()
    for f in fs:
        for l in open(f'{raw}/{f}.txt',errors='ignore'):
            m=re.match(r'^\|\|([a-z0-9._-]+)\^$',l.strip())
            if m: s.add(m[1])
    return {x for x in s if not any('.'.join(x.split('.')[i:]) in s for i in range(1,x.count('.')+1))}
T=0
for n,fs,tag in (('baseline',('multi','tif.mini'),None),('nsfw',('nsfw',),'user_child'),('gambling',('gambling',),'user_regular'),('bypass',('doh-vpn-proxy-bypass',),'user_admin')):
    s=sorted(load(*fs)); T+=len(s)
    suf='^'+(f'$ctag={tag}' if tag else '')+'\n'
    with open(f'{out}/{n}.txt','w') as f:
        f.write(f'! Title: ng {n}\n'); f.writelines('||'+d+suf for d in s)
    print(n,len(s),os.path.getsize(f'{out}/{n}.txt'))
print('total',T)
