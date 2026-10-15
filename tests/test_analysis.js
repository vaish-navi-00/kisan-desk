const fs=require('fs');
const A=new Function(fs.readFileSync(process.argv[2]||require('path').join(__dirname,'..','page','analysis.js'),'utf8')+';return A;')();
// Synthetic test rows only, used to check the maths. Not shown anywhere on the page.
const mk=(account,views,clip,extra={})=>Object.assign({account,views,likes:views*0.05,comments:views*0.005,shares:views*(clip==='politician'?0.03:0.005),saves:views*0.01,format:'reel',clip,hook:'x',flags:{}},extra);
const R=[];
for(let i=0;i<6;i++)R.push(mk('@a',8000+i*500,'none'));
for(let i=0;i<3;i++)R.push(mk('@a',60000+i*5000,'politician',{hook:'मंत्री जी ने बताया भावांतर'}));
for(let i=0;i<5;i++)R.push(mk('@b',3000+i*200,'text'));
for(let i=0;i<2;i++)R.push(mk('@b',40000+i*9000,'politician',{hook:'मुख्यमंत्री भावांतर घोषणा'}));
const I=A.withIndex(R);
console.log('idx sample',I.slice(0,2).map(r=>r.idx.toFixed(2)),I[6].idx.toFixed(2));
console.log('features',A.featureStats(I).slice(0,3).map(r=>[r.label,r.nWith,r.lift.toFixed(1)]));
const b=A.breakoutStats(I,50000);
console.log('breakouts',b.B.length,b.N.length,b.rows.slice(0,2).map(r=>[r.label,r.inB+'/'+r.nB,r.inN+'/'+r.nN,r.diff.toFixed(2)]));
console.log('keywords',A.keywordStats(I).slice(0,3).map(r=>[r.term,r.nWith,r.lift.toFixed(1)]));
console.log('terms',A.terms('भावांतर योजना का पंजीयन 17 अक्टूबर Bhavantar'));
// own diagnostics + coverage
const own=[];for(let i=0;i<10;i++)own.push({account:'@ours',format:i%3?'reel':'carousel',reach:300+i*40,views:400+i*50,likes:20,comments:1,shares:1,saves:5,skipRate:0.62,hook:'हुक '+i,postedAt:'2026-10-0'+(i%9+1)});
const oth=[];for(let i=0;i<6;i++)oth.push({views:10000,shares:300});
const D=A.ownDiagnostics(own,{followers:850,reach28:{follower:1500,non_follower:500}},oth);
console.log('diag',D.findings.map(f=>f.tone+': '+f.title));
const cov=A.coverage([{topic:'bhavantar',seeds:['भावांतर योजना'],items:Array.from({length:20},()=>({kind:'question',src:['google','youtube']}))},{topic:'wheat',seeds:['गेहूं बुवाई'],items:[]}],[{date:'2026-10-12',title:'भावांतर के लिए पंजीयन'}],[{postedAt:'2026-10-10',hook:'गेहूं बुवाई',caption:''}],'2026-10-13');
console.log('cov',JSON.stringify(cov));
const pr=A.parseRows('120 8 3.4k\n1,234 20\nbad line\n2L 5 1');console.log('parse',JSON.stringify(pr));
const sf=A.snapshotFromRows(A.parseRows('100 10 1000\n200 20').rows,500,'2026-10-14');console.log('manualsnap',sf.posts30,sf.avgLikes,sf.avgViews,sf.er.toFixed(3));
// dates must not shift with the viewer's timezone (run with TZ=Asia/Kolkata and TZ=UTC)
const assert=require('assert');
assert.strictEqual(A.addDays('2026-10-13',-14),'2026-09-29');assert.strictEqual(A.addDays('2026-03-01',-1),'2026-02-28');
assert.match(A.istToday(),/^\d{4}-\d{2}-\d{2}$/);
const realNow=Date.now;Date.now=()=>Date.parse('2026-10-13T20:00:00Z');assert.strictEqual(A.istToday(),'2026-10-14');Date.now=realNow;   // 1:30 am IST is already the 14th
const edge=A.coverage([{topic:'wheat',seeds:['गेहूं बुवाई'],items:[]}],[{date:'2026-10-10',title:'गेहूं बुवाई'}],[{postedAt:'2026-09-28',hook:'गेहूं बुवाई'}],'2026-10-13')[0];
assert.strictEqual(edge.ours,0);assert.strictEqual(edge.news,1);   // 15 days old is outside the 14-day window; 3 days old is inside the 3-day window
console.log('dates ok',process.env.TZ||'local');
// broad words and word fragments must not tie unrelated news to a topic
const irr={topic:'irrigation-subsidy',seeds:['ड्रिप सिंचाई सब्सिडी','कृषि यंत्र अनुदान'],items:[]},rabi={topic:'wheat-rabi',seeds:['गेहूं बुवाई','चना'],items:[]};
const nws=[{date:'2026-10-14',title:'कृषि मंत्री ने पराली पर चिंता जताई'},{date:'2026-10-14',title:'बैतूल कृषि उपज मंडी भाव'},{date:'2026-10-15',title:'बुरहानपुर: ड्रिप सिंचाई से किसान ने कमाए'},{date:'2026-10-15',title:'किसानों के लिए जरूरी सूचना'}];
const cv=A.coverage([irr,rabi],nws,[],'2026-10-15');
assert.strictEqual(cv.find(c=>c.topic==='irrigation-subsidy').news,1);   // only the drip-irrigation item, not the two कृषि headlines
assert.strictEqual(cv.find(c=>c.topic==='wheat-rabi').news,0);           // सूचना is not चना
console.log('coverage matching ok');
