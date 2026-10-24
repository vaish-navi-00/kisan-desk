import json, os, datetime
from playwright.sync_api import sync_playwright
import pathlib
ROOT=pathlib.Path(__file__).resolve().parent.parent
body=(ROOT/'dist'/'page.html').read_text(encoding='utf-8')
html='<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"></head><body>'+body+'</body></html>'
R=json.load(open(ROOT/'examples'/'refresh_2026-10-13.json',encoding='utf-8'))
qdocs=[dict(d,id=d['topic']) for d in R['queries']]
today=datetime.date.today()
reels=[]
# synthetic own API posts, only to exercise code paths
for i in range(10):
    reels.append(dict(id=f'ig-{1000000+i}',account='@ours',own=True,source='api',format='reel' if i%3 else 'carousel',postedAt=(today-datetime.timedelta(days=i*3)).isoformat(),reach=300+i*40,views=400+i*50,likes=20,comments=1,shares=1,saves=5,skipRate=0.62 if i%3 else None,avgWatchSec=3.1,hook='भावांतर पंजीयन' if i<2 else 'हुक %d'%i,caption='cap',hashtags=[],url='https://www.instagram.com/reel/x%d/'%i))
for i in range(6): reels.append(dict(id=f'a{i}',account='@a',own=False,views=10000,likes=400,comments=30,shares=300,saves=80,format='reel',clip='none',hook='h',hashtags=[],flags={}))
news=[dict(n,id=n['id']) for n in R['news'][:20]]
EV=dict(src='youtube',date='2026-10-13',n=12,med_views=5400,med_vpd=80,short=dict(n=3,med_vpd=120,med_views=4000),long=dict(n=9,med_vpd=60,med_views=5600),top=[dict(title='Test video',channel='Chan',views=90000,url='https://www.youtube.com/watch?v=abc',short=True)])
[pl['clusters'][0].__setitem__('evidence',EV) for pl in R['clusters']]
data=dict(press=[json.load(open(str(ROOT/'data'/'press'/'krishakdoot_2026-10-13.json'),encoding='utf-8'))],snapshots=[dict(id='2026-10-07',date='2026-10-07',followers=800,posts30=4,avgLikes=10.0,avgComments=1.0,er=0.0138,source='manual'),dict(id='2026-10-12',date='2026-10-12',followers=850,posts30=8,avgLikes=20.0,avgComments=2.0,er=0.0259,source='ig-api')],clusters=R['clusters'],queries=qdocs,reels=reels,news=news,schemes=[dict(id='s1',name='Bhavantar registration',deadline=(today+datetime.timedelta(days=4)).isoformat(),action='Register on the portal')],ideas=[dict(id='i1',date=today.isoformat(),format='reel',hook='हुक',script='स्क्रिप्ट',hook_en='Only 4 days left to register',script_en='0-3s: Hook',status='draft',keywords=['भावांतर'],hashtags=['#MPFarmers'])])
meta={'trends':R['trends'],'own':{'fetched':today.isoformat(),'account':{'username':'ours','followers':850,'reach28':{'follower':1500,'non_follower':500}}},'run':R['run']}
init="""window.__data=%s;window.__meta=%s;window.__writes=[];
function q(name){const mk=()=>({where(){return mk()},orderBy(){return mk()},limit(){return mk()},
 onSnapshot(cb){setTimeout(()=>cb({docs:(window.__data[name]||[]).map(d=>({id:d.id,data:()=>{const c={...d};delete c.id;return c}}))}),0);return()=>{}}});
 const c=mk();c.doc=()=>({});c.add=async()=>({});return c}
window.claude={use:async(n)=>{
 if(n==='db')return{collection:q,doc:(path)=>({onSnapshot(cb){const k=path.split('/')[1];setTimeout(()=>cb({exists:!!window.__meta[k],data:()=>window.__meta[k]}),0);return()=>{}},
   set:async(d)=>{window.__writes.push(['set',path])},update:async(d)=>{window.__writes.push(['update',path])}})};
 if(n==='user')return{can:async()=>true};
 if(n==='sample'){const f=async()=>({text:'ok reply',truncated:false});f.json=async()=>[{i:0,clip:'none',hookType:'news'}];return f}
 return null}};""" % (json.dumps(data),json.dumps(meta))
errs=[];out={}
with sync_playwright() as pw:
    b=pw.chromium.launch(executable_path=os.environ.get('CHROMIUM_PATH') or None)
    p=b.new_page(viewport={'width':1100,'height':900})
    p.on('pageerror',lambda e:errs.append('pageerror: '+str(e)))
    p.on('console',lambda m:errs.append('console: '+m.text) if m.type=='error' else None)
    tp=ROOT/'tests'/'_test_page.html'; tp.write_text(html,encoding='utf-8')
    p.add_init_script(init); p.goto('file://'+str(tp)); p.wait_for_timeout(1000)
    cnt=lambda s:len(p.query_selector_all(s))
    out['fresh']=p.inner_text('#fresh'); out['trends']=cnt('#trends .trend'); out['farm']=cnt('#trends .pill.new')
    p.evaluate("__kdTab('own')"); p.wait_for_timeout(200)
    out['kpis']=p.inner_text('#own-kpis'); out['finds']=[e.inner_text()[:90] for e in p.query_selector_all('#own-finds .find')]
    out['cov']=p.inner_text('#cov-table'); out['ownRows']=cnt('#own-table tbody tr')
    out['acct']=p.inner_text('#acct-kpis'); out['acctRows']=cnt('#acct-table tbody tr'); out['acctSvg']=cnt('#acct-chart svg')
    p.fill('#acct-rows','100 10 1000\n200 20'); p.click('#acct-save'); p.wait_for_timeout(300); out['acctSave']=p.inner_text('#acct-status'); out['acctWrites']=p.evaluate('window.__writes.filter(w=>w[1].startsWith("snapshots/"))')
    p.evaluate("__kdTab('press')"); p.wait_for_timeout(200); out['press']=p.inner_text('#press-kpis'); out['pressBars']=cnt('#press-topics .bar'); out['pressItems']=cnt('#press-list .row-link')
    p.select_option('#press-scope','mp'); p.wait_for_timeout(150); out['pressMp']=cnt('#press-list .row-link')
    p.evaluate("__kdTab('own')"); p.wait_for_timeout(150)
    p.click('#btn-diag'); p.wait_for_timeout(300); out['diag']=p.inner_text('#diag-out')
    p.click('#btn-tagown'); p.wait_for_timeout(300); out['tag']=p.inner_text('#tagown-status')
    p.evaluate("__kdTab('updates')"); out['newPills']=cnt('#news .pill.new')
    imp=ROOT/'tests'/'_imp.json'; json.dump(R,open(imp,'w',encoding='utf-8'),ensure_ascii=False)
    p.set_input_files('#imp-file',str(imp)); p.wait_for_timeout(500); out['impReady']=p.inner_text('#imp-status')
    p.click('#pane-updates .panel-head:has-text("Refresh data")'); p.click('#btn-imp'); p.wait_for_timeout(500); out['impDone']=p.inner_text('#imp-status'); out['writes']=p.evaluate('window.__writes.length')
    out['snap']=p.inner_text('#snap')
    p.click('#tab-today'); p.wait_for_timeout(500); p.screenshot(path=str(ROOT/'tests'/'shot_today.png'),full_page=True)
    p.evaluate("__kdTab('searches')"); p.wait_for_timeout(300); out['pillars']=cnt('#pillars .pillar'); out['clusterCards']=cnt('#clusters details.acc'); out['clusterFirst']=p.inner_text('#clusters details.acc')[:700]
    p.click('#pillars .pillar:nth-child(4)'); p.wait_for_timeout(200); out['afterPick']=cnt('#clusters details.acc'); out['evidShown']=p.evaluate("document.body.innerText.includes('What is working on YouTube')")
    p.click('#clusters details.acc:nth-child(2) summary'); p.wait_for_timeout(200)
    p.screenshot(path=str(ROOT/'tests'/'shot_searches.png'),full_page=True)
    p.evaluate("__kdTab('updates')"); p.wait_for_timeout(200); out['newsGroups']=cnt('#news details.acc'); out['schemeCards']=cnt('#schemes details.acc')
    p.evaluate("__kdTab('searches')"); p.wait_for_timeout(200); out['planGroups']=cnt('#plan details.acc'); out['briefBtns']=cnt('#clusters button:has-text("Write brief")')
    p.screenshot(path=str(ROOT/'tests'/'shot_updates.png'),full_page=True)
    p.evaluate("__kdTab('compare')"); p.wait_for_timeout(200); p.screenshot(path=str(ROOT/'tests'/'shot_compare.png'),full_page=True)
    p.evaluate("__kdTab('own')"); p.wait_for_timeout(200)
    p.click('#own-finds details.acc summary'); p.wait_for_timeout(200)
    p.screenshot(path=str(ROOT/'tests'/'shot_own.png'),full_page=True)
    p.click('#btn-explain'); p.wait_for_timeout(100); out['explainOn']=p.evaluate("document.body.classList.contains('explain')")
    p.click('#btn-explain')
    p.click('#tab-today')
    p.set_viewport_size({'width':400,'height':800})
    p.wait_for_timeout(300); p.screenshot(path=str(ROOT/'tests'/'shot_today_400.png'))
    for t in ['today','updates','own']:
        p.evaluate('__kdTab("'+t+'")'); out['ov400_'+t]=p.evaluate('document.documentElement.scrollWidth-document.documentElement.clientWidth')
    b.close()
print(json.dumps(out,ensure_ascii=False,indent=1)); print('errors:',errs)
