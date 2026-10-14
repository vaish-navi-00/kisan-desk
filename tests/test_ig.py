import json, importlib.util, sys
spec=importlib.util.spec_from_file_location('refresh',__import__('os').path.join(__import__('os').path.dirname(__file__),'..','refresh.py')); R=importlib.util.module_from_spec(spec); spec.loader.exec_module(R)
# Canned responses shaped like Meta's documented ones. This checks our parsing only, not Meta's behaviour.
def fake(path, token, **p):
    if path=='me': return {'user_id':'1','username':'mp_krishi','followers_count':850,'media_count':40,'account_type':'BUSINESS'},None
    if path=='me/media':
        return {'data':[{'id':'111','caption':'भावांतर पंजीयन 17 अक्टूबर तक\n#भावांतर #सोयाबीन','media_type':'VIDEO','media_product_type':'REELS','permalink':'https://instagram.com/reel/x','timestamp':'2026-10-10T08:00:00+0000','like_count':30,'comments_count':2},
                {'id':'222','caption':'carousel','media_type':'CAROUSEL_ALBUM','media_product_type':'FEED','permalink':'https://instagram.com/p/y','timestamp':'2026-10-08T08:00:00+0000'}]},None
    if path=='111/insights':
        if p['metric'].startswith('reach'): return {'data':[{'name':n,'values':[{'value':v}]} for n,v in [('reach',2400),('views',3100),('likes',30),('comments',2),('shares',11),('saved',19),('total_interactions',62)]]},None
        return {'data':[{'name':p['metric'],'values':[{'value':7400 if 'watch' in p['metric'] else 0.31}]}]},None
    if path=='222/insights': return None,'Media insights are not available for this media'
    if path=='me/insights':
        if p['metric']=='reach': return {'data':[{'name':'reach','total_value':{'value':9000,'breakdowns':[{'results':[{'dimension_values':['FOLLOWER'],'value':1500},{'dimension_values':['NON_FOLLOWER'],'value':7500}]}]}}]},None
        return None,'(#100) not available'
    return None,'unexpected '+path
R.ig_get=fake
own,err=R.fetch_instagram('SECRET_TOKEN_VALUE',days=3650)
print(err, json.dumps(own,ensure_ascii=False,indent=1)[:1800])
assert 'SECRET_TOKEN_VALUE' not in json.dumps(own)
