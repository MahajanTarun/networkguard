from client import *
def main():
    api('install/configure',{'web':{'ip':'0.0.0.0','port':3000},'dns':{'ip':'0.0.0.0','port':53},'username':'admin','password':PW}); time.sleep(2)
    print('version',api('status')['version'],'default ratelimit',api('dns_info')['ratelimit'])
    api('dns_config',{'upstream_dns':['127.0.0.1:5399'],'ratelimit':0})
    for f in api('filtering/status').get('filters') or []: api('filtering/remove_url',{'url':f['url'],'whitelist':False})
    cl=[('basic',['10.231.10.0/24'],[]),('family',['10.231.20.0/24'],['user_child']),('strict',['10.231.30.0/24'],['user_child','user_regular','user_admin']),
        ('wideA',['10.231.48.0/20'],['user_child']),('narrowA',['10.231.50.0/24'],['user_regular']),
        ('narrowB',['10.231.66.0/24'],['user_regular']),('wideB',['10.231.64.0/20'],['user_child']),('ipA',['10.231.50.9'],['user_admin'])]
    for n,i,t in cl: api('clients/add',{'name':'ng:'+n,'ids':i,'tags':t,'use_global_settings':True,'filtering_enabled':True,'use_global_blocked_services':True,'upstreams':[],'blocked_services':[]})
    print('S2 stored tags',{c['name']:c['tags'] for c in api('clients')['clients']})
    print('empty: uncached',asyncio.run(load('10.231.10.5',[f'u{i}.nolist.test' for i in range(10000)],1000,8)))
main()
