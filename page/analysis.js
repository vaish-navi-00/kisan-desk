var A=(function(){
  function num(v){var n=Number(v);return isFinite(n)?n:0}
  function arr(v){return Array.isArray(v)?v.map(String):[]}
  function median(a){if(!a.length)return 0;var s=a.slice().sort(function(x,y){return x-y}),m=Math.floor(s.length/2);return s.length%2?s[m]:(s[m-1]+s[m])/2}
  var STOP={};
  'का की के में है हैं से को पर और या यह वह एक भी नहीं तो ही कर करें लिए जो जब तक अब आप हम इस उस था थी थे हो गया जी the a an of to in is and for on with your you how what mp'.split(' ').forEach(function(w){STOP[w]=1});
  function terms(text){
    var m=String(text||'').toLowerCase().match(/[ऀ-ॿ]+|[a-z]+/g)||[];
    var out={};m.forEach(function(w){if(w.length>1&&!STOP[w])out[w]=1});return Object.keys(out);
  }
  function acct(r){return String(r.account||'?').toLowerCase().replace(/^@/,'').trim()||'?'}
  function rate(r,k){var v=num(r.views);return v>0?num(r[k])/v:0}
  /* Performance index: a post's views divided by that account's own median views.
     Accounts with fewer than 3 logged posts fall back to the median of all posts. */
  function withIndex(R){
    var by={};R.forEach(function(r){(by[acct(r)]=by[acct(r)]||[]).push(num(r.views))});
    var all=median(R.map(function(r){return num(r.views)}));
    var base={};Object.keys(by).forEach(function(a){base[a]=by[a].length>=3?median(by[a]):all});
    return R.map(function(r){var b=base[acct(r)]||all;return Object.assign({},r,{idx:b>0?num(r.views)/b:0})});
  }
  var CLIP={politician:'Politician clip',officer:'Minister or officer clip',farmer:'Farmer on camera',expert:'Expert or scientist',anchor:'Voiceover or anchor',text:'Text and graphics only'};
  var FLAGS=[['scheme','Names a scheme'],['amount','Shows a rupee amount'],['date','Shows a date or deadline'],['place','Names a district or mandi'],['overlay','Has on-screen text'],['cta','Asks to save, share or follow'],['dm','Asks to comment a word (sent by DM)']];
  function featuresOf(r){
    var f=[];
    if(r.clip&&CLIP[r.clip])f.push(['clip:'+r.clip,CLIP[r.clip]]);
    if(r.lang)f.push(['lang:'+r.lang,'Language: '+r.lang]);
    if(r.hookType)f.push(['hook:'+r.hookType,'Hook: '+r.hookType]);
    if(r.emotion)f.push(['emo:'+r.emotion,'Emotion: '+r.emotion]);
    var fl=r.flags||{};
    FLAGS.forEach(function(p){if(fl[p[0]])f.push(['flag:'+p[0],p[1]])});
    f.push(['fmt:'+(r.format||'reel'),'Format: '+(r.format||'reel')]);
    var d=num(r.duration);
    if(d>0){var b=d<15?0:d<30?1:d<60?2:3;f.push(['dur:'+b,'Length: '+['under 15s','15 to 30s','30 to 60s','over 60s'][b]])}
    return f;
  }
  /* Compare median performance of posts with a factor against posts without it. R must come from withIndex. */
  function featureStats(R){
    var map={};
    R.forEach(function(r,i){featuresOf(r).forEach(function(p){var e=map[p[0]]||(map[p[0]]={label:p[1],ids:{}});e.ids[i]=1})});
    var rows=[];
    Object.keys(map).forEach(function(k){
      var w=[],o=[],ws=[],os=[];
      R.forEach(function(r,i){var has=map[k].ids[i];(has?w:o).push(r.idx);(has?ws:os).push(rate(r,'shares'))});
      if(w.length<2||o.length<2)return;
      var mo=median(o);
      rows.push({label:map[k].label,nWith:w.length,nWithout:o.length,mWith:median(w),mWithout:mo,lift:mo>0?median(w)/mo:0,shareWith:median(ws),shareWithout:median(os)});
    });
    return rows.sort(function(a,b){return b.lift-a.lift});
  }
  /* Which factors are over-represented among posts at or above thr views. */
  function breakoutStats(R,thr){
    var B=R.filter(function(r){return num(r.views)>=thr}),N=R.filter(function(r){return num(r.views)<thr});
    if(B.length<3||N.length<3)return{B:B,N:N,rows:[]};
    function cnt(list){var c={},lab={};list.forEach(function(r){featuresOf(r).forEach(function(p){c[p[0]]=(c[p[0]]||0)+1;lab[p[0]]=p[1]})});return{c:c,lab:lab}}
    var cb=cnt(B),cn=cnt(N),rows=[];
    Object.keys(cb.c).forEach(function(k){
      rows.push({label:cb.lab[k],inB:cb.c[k],nB:B.length,inN:cn.c[k]||0,nN:N.length,diff:cb.c[k]/B.length-(cn.c[k]||0)/N.length});
    });
    return{B:B,N:N,rows:rows.filter(function(r){return r.inB>=2}).sort(function(a,b){return b.diff-a.diff}).slice(0,8)};
  }
  /* Words in hook, caption, topic and hashtags, by median performance with vs without. */
  function keywordStats(R){
    var m={};
    R.forEach(function(r,i){terms([r.hook,r.caption,r.topic,arr(r.hashtags).join(' ')].join(' ')).forEach(function(t){(m[t]=m[t]||{})[i]=1})});
    var rows=[];
    Object.keys(m).forEach(function(t){
      var w=[],o=[];R.forEach(function(r,i){(m[t][i]?w:o).push(r.idx)});
      if(w.length<3||o.length<3)return;
      var mo=median(o);rows.push({term:t,nWith:w.length,mWith:median(w),mWithout:mo,lift:mo>0?median(w)/mo:0});
    });
    return rows.sort(function(a,b){return b.lift-a.lift});
  }
  function pctS(x){return(x*100).toFixed(1)+'%'}
  /* Rule-based read of our own account's insights. Thresholds are rules of thumb and are labelled as such in the text. */
  function ownDiagnostics(P,acct,others){
    var rr=P.filter(function(p){return num(p.reach)>0});
    if(rr.length<3)return{findings:[{tone:'note',title:'Not enough posts with insights yet',detail:'At least 3 of our posts need reach numbers. Run refresh.py with --ig and import the file.',n:rr.length}],stats:{n:rr.length}};
    var F=[],med=function(f){return median(rr.map(f))};
    var st={n:rr.length,reach:med(function(p){return num(p.reach)}),views:med(function(p){return num(p.views)}),
      sharesPerReach:med(function(p){return num(p.shares)/num(p.reach)}),savesPerReach:med(function(p){return num(p.saves)/num(p.reach)}),likesPerReach:med(function(p){return num(p.likes)/num(p.reach)}),
      followers:num(acct&&acct.followers)};
    st.reachPerFollower=st.followers>0?st.reach/st.followers:null;
    var sk=rr.filter(function(p){return p.skipRate!=null}).map(function(p){return num(p.skipRate)});st.skip=sk.length?median(sk):null;st.skipN=sk.length;
    var aw=rr.filter(function(p){return p.avgWatchSec!=null}).map(function(p){return num(p.avgWatchSec)});st.avgWatch=aw.length?median(aw):null;
    var rc=acct&&acct.reach28;if(rc){var f=num(rc.follower),nf=num(rc.non_follower);if(f+nf>0)st.nonFollowerShare=nf/(f+nf)}
    if(st.nonFollowerShare!=null){
      if(st.nonFollowerShare<0.4)F.push({tone:'issue',n:rr.length,title:'Reach comes mostly from existing followers',detail:pctS(st.nonFollowerShare)+' of the last 28 days\' reach was people who do not follow us. Content is not travelling to new audiences. Look at the first 3 seconds, how shareable the topic is, and whether captions and on-screen text carry searchable words.'});
      else if(st.nonFollowerShare>=0.6)F.push({tone:'good',n:rr.length,title:'Most reach is new people',detail:pctS(st.nonFollowerShare)+' of the last 28 days\' reach was non-followers, so distribution is working. The open question is turning them into followers.'});
      else F.push({tone:'note',n:rr.length,title:'Reach is split between followers and new people',detail:pctS(st.nonFollowerShare)+' of the last 28 days\' reach was non-followers.'});
    }
    if(st.reachPerFollower!=null){
      if(st.reachPerFollower<0.5)F.push({tone:'issue',n:rr.length,title:'A typical post reaches fewer people than we have followers',detail:'Median reach '+Math.round(st.reach)+' against '+st.followers+' followers (ratio '+st.reachPerFollower.toFixed(2)+'). Posts are not even getting to the existing audience, which often points at weak early engagement or low posting consistency.'});
      else if(st.reachPerFollower>=1)F.push({tone:'good',n:rr.length,title:'A typical post reaches more people than we have followers',detail:'Median reach '+Math.round(st.reach)+' against '+st.followers+' followers (ratio '+st.reachPerFollower.toFixed(2)+').'});
    }
    if(st.skip!=null){
      if(st.skip>=0.5)F.push({tone:'issue',n:st.skipN,title:'Many plays are skipped almost at once',detail:'Median estimated skip rate is '+pctS(st.skip)+' across '+st.skipN+' reels. Meta labels this metric estimated, and the 50% line is a rule of thumb. Read it as a hook problem: the opening seconds do not give a reason to stay.'});
      else if(st.skip<0.3)F.push({tone:'good',n:st.skipN,title:'Hooks hold viewers',detail:'Median estimated skip rate is '+pctS(st.skip)+' across '+st.skipN+' reels.'});
    }
    if(others&&others.length>=5){
      var os=median(others.map(function(r){return rate(r,'shares')})),ours=median(rr.map(function(p){return num(p.views)>0?num(p.shares)/num(p.views):0}));
      if(os>0&&ours<os*0.5)F.push({tone:'issue',n:rr.length,title:'Our posts are shared far less than other MP accounts\' posts',detail:'Shares per view: ours '+pctS(ours)+', others '+pctS(os)+' (median of '+others.length+' logged posts). Shares are what carry a post to new people.'});
      else if(os>0&&ours>=os*1.2)F.push({tone:'good',n:rr.length,title:'Our posts are shared more than other MP accounts\' posts',detail:'Shares per view: ours '+pctS(ours)+', others '+pctS(os)+'.'});
    }
    var ss=st.sharesPerReach,sv=st.savesPerReach;
    if(ss>0||sv>0)F.push({tone:'note',n:rr.length,title:sv>ss*1.5?'People save more than they share':ss>sv*1.5?'People share more than they save':'Saves and shares are about equal',detail:'Median per reach: shares '+pctS(ss)+', saves '+pctS(sv)+'. Saves usually mean "useful, I will need this" (checklists, deadlines). Shares usually mean "others should see this" (news, authority, emotion).'});
    var byF={};rr.forEach(function(p){(byF[p.format||'reel']=byF[p.format||'reel']||[]).push(num(p.reach))});
    var fr=Object.keys(byF).filter(function(k){return byF[k].length>=2}).map(function(k){return{k:k,m:median(byF[k]),n:byF[k].length}}).sort(function(a,b){return b.m-a.m});
    if(fr.length>=2&&fr[fr.length-1].m>0&&fr[0].m/fr[fr.length-1].m>=1.5)F.push({tone:'note',n:rr.length,title:fr[0].k+' posts reach more people than '+fr[fr.length-1].k+' posts',detail:'Median reach '+Math.round(fr[0].m)+' ('+fr[0].n+' posts) vs '+Math.round(fr[fr.length-1].m)+' ('+fr[fr.length-1].n+' posts).'});
    var cutIso=addDays(istToday(),-28);
    var recent=P.filter(function(p){return String(p.postedAt||'')>=cutIso}).length;
    if(recent<8)F.push({tone:'issue',n:recent,title:'Few posts in the last 4 weeks',detail:'We posted '+recent+' times in 28 days. Accounts that post rarely give the system little to learn from. This is a rule of thumb, not a Meta threshold.'});
    var sorted=rr.slice().sort(function(a,b){return num(b.reach)-num(a.reach)}),q=Math.max(1,Math.floor(sorted.length/4));
    var top=sorted.slice(0,q),bot=sorted.slice(-q);
    F.push({tone:'note',n:rr.length,title:'Best vs weakest posts',detail:'Top '+q+' median reach '+Math.round(median(top.map(function(p){return num(p.reach)})))+', bottom '+q+' median reach '+Math.round(median(bot.map(function(p){return num(p.reach)})))+'.\nBest hooks: '+top.map(function(p){return '"'+String(p.hook||'').slice(0,60)+'"'}).join('; ')+'\nWeakest hooks: '+bot.map(function(p){return '"'+String(p.hook||'').slice(0,60)+'"'}).join('; ')});
    return{findings:F,stats:st};
  }
  /* Words in almost every farm headline; matching on them would tie unrelated news to a topic (e.g. कृषि put most news under irrigation). */
  var GENERIC={};'योजना किसान मध्य प्रदेश एमपी भाव मंडी कृषि फसल पीएम कमी'.split(' ').forEach(function(w){GENERIC[w]=1});
  /* For each search topic: how many questions people ask, how many fresh news items, and how many of our posts in the last 14 days. */
  function coverage(topicDocs,news,own,today){
    var c14=addDays(today,-14),c3=addDays(today,-3);
    return topicDocs.filter(function(d){return d.topic!=='discovered'}).map(function(d){   // discovered searches are not one topic, so they have no gap status
      var seeds=terms((d.seeds||[]).join(' ')).filter(function(w){return w.length>=3&&!GENERIC[w]});
      var has=function(txt){var t={};terms(txt).forEach(function(w){t[w]=1});return seeds.some(function(w){return t[w]})};   // whole words: चना must not match सूचना
      var qs=(d.items||[]).filter(function(i){return i.kind==='question'&&arr(i.src).length>1}).length;
      var nw=(news||[]).filter(function(n){return String(n.date||'')>=c3&&has(n.title)}).length;
      var ours=(own||[]).filter(function(p){return String(p.postedAt||'')>=c14&&has([p.hook,p.caption,p.topic].join(' '))}).length;
      var status=ours>0?'covered':(qs>=15||nw>=2)?'gap':'quiet';
      return{topic:d.topic,questions:qs,news:nw,ours:ours,status:status,score:qs+nw*5};
    }).sort(function(a,b){var o={gap:0,quiet:1,covered:2};return o[a.status]-o[b.status]||b.score-a.score});
  }

  /* Own-account snapshot: window of the last 30 days up to `today` (YYYY-MM-DD). Public-style ER: (likes+comments per post) / followers. */
  /* Dates are India dates whatever the viewer's clock says (the team and the data are in MP). */
  function istToday(){return new Date(Date.now()+330*60000).toISOString().slice(0,10)}
  function addDays(iso,d){var t=new Date(iso+'T00:00:00Z');t.setUTCDate(t.getUTCDate()+d);return t.toISOString().slice(0,10)}
  function avg(a){return a.length?a.reduce(function(x,y){return x+y},0)/a.length:null}
  function snapshotOf(P,followers,today,source){
    var from=addDays(today,-29),W=(P||[]).filter(function(p){var d=String(p.postedAt||'').slice(0,10);return d>=from&&d<=today});
    var f=followers==null||followers===''?null:num(followers),n=W.length;
    var likes=avg(W.map(function(p){return num(p.likes)})),com=avg(W.map(function(p){return num(p.comments)}));
    var views=W.filter(function(p){return num(p.views)>0}),reach=W.filter(function(p){return num(p.reach)>0});
    return{date:today,followers:f,posts30:n,avgLikes:likes,avgComments:com,
      avgViews:avg(views.map(function(p){return num(p.views)})),viewsN:views.length,
      avgReach:avg(reach.map(function(p){return num(p.reach)})),reachN:reach.length,
      er:(n&&f>0)?(likes+com)/f:null,source:source||'ig-api'};
  }
  /* Sort snapshots by date and add the change since the previous one. Needs at least 2 points to call it a trend. */
  function snapshotTrend(S){
    var a=(S||[]).filter(function(s){return s&&/^\d{4}-\d{2}-\d{2}$/.test(String(s.date))}).sort(function(x,y){return x.date<y.date?-1:1});
    var out=a.map(function(s,i){var pv=i?a[i-1]:null;return Object.assign({},s,{dFollowers:pv&&s.followers!=null&&pv.followers!=null?s.followers-pv.followers:null})});
    var first=out.length?out[0]:null,last=out.length?out[out.length-1]:null;
    return{rows:out,enough:out.length>=2,days:first&&last?Math.round((new Date(last.date)-new Date(first.date))/864e5):0,
      growth:first&&last&&first.followers!=null&&last.followers!=null&&out.length>=2?last.followers-first.followers:null};
  }

  /* Typed-in numbers from the public profile. One post per line: likes comments [views]. Accepts 1,234 / 1.2k / 2L. Returns rows and the lines skipped. */
  function parseNum(t){var m=String(t).trim().toLowerCase().replace(/,/g,'').match(/^(\d+(?:\.\d+)?)([kl]?)$/);if(!m)return null;var v=parseFloat(m[1]);return Math.round(m[2]==='k'?v*1e3:m[2]==='l'?v*1e5:v)}
  function parseRows(text){
    var rows=[],bad=[];
    String(text||'').split(/\r?\n/).forEach(function(line,i){
      if(!line.trim())return;
      var parts=line.trim().split(/[\s;|]+/).map(parseNum);
      if(parts.length<2||parts.length>3||parts.some(function(x){return x==null})){bad.push(i+1);return}
      rows.push({likes:parts[0],comments:parts[1],views:parts.length>2?parts[2]:null});
    });
    return{rows:rows,bad:bad};
  }
  function snapshotFromRows(rows,followers,today){
    var d=snapshotOf(rows.map(function(r){return{postedAt:today,likes:r.likes,comments:r.comments,views:r.views}}),followers,today,'manual');return d;
  }
  /* Apify Instagram scraper output (reel or post scraper) -> posts in the same shape as "Log a post".
     Keeps the numbers, caption, hashtags, length, date and a link built from the post code. Leaves out commenters,
     tagged people, owner names and media links (they expire and are not needed). Flags "comment a word" asks (dm). */
  var DM_ASK=/(comment|कमेंट|कॉमेंट)[^\n]{0,25}?["\u201c\u201d'\u2018\u2019][^"\u201c\u201d'\u2018\u2019\n]{1,30}["\u201c\u201d'\u2018\u2019]/i;
  function istStamp(ts){var d=new Date(String(ts||''));if(isNaN(d))return null;d=new Date(d.getTime()+330*60000);var iso=d.toISOString();return{date:iso.slice(0,10),time:iso.slice(11,16)}}
  function fromApify(items,today){
    var posts=[],accounts={},skipped=0,seen={};
    (Array.isArray(items)?items:[]).slice(0,1000).forEach(function(it){
      if(!it||typeof it!=='object'){skipped++;return}
      var code=String(it.shortCode||''),user=String(it.ownerUsername||'').replace(/^@/,'').trim().toLowerCase();
      if(!/^[\w-]{5,40}$/.test(code)||!/^[\w.]{1,40}$/.test(user)||seen[code]){skipped++;return}
      seen[code]=1;
      var video=it.productType==='clips'||it.type==='Video',fmt=video?'reel':it.type==='Sidecar'?'carousel':'post';
      var cap=String(it.caption||'').slice(0,1500),hook=(cap.split('\n').map(function(x){return x.trim()}).filter(Boolean)[0]||'').slice(0,140);
      var when=istStamp(it.timestamp),views=num(it.videoPlayCount)||num(it.videoViewCount)||num(it.playsCount);
      var song=it.musicInfo&&typeof it.musicInfo==='object'?String(it.musicInfo.song_name||'').slice(0,80):'';
      var notes=[it.coauthorProducers&&it.coauthorProducers.length?'Collab post.':'',it.paidPartnership===true?'Paid partnership.':'',it.isPinned===true?'Pinned.':''].filter(Boolean).join(' ');
      var doc={account:'@'+user,url:'https://www.instagram.com/'+(video?'reel':'p')+'/'+code+'/',format:fmt,postedAt:when?when.date:'',postedTime:when?when.time:'',
        likes:num(it.likesCount),comments:num(it.commentsCount),duration:Math.round(num(it.videoDuration)),caption:cap,hook:hook,
        hashtags:arr(it.hashtags).slice(0,30).map(function(t){return'#'+t.replace(/^#/,'')}),audio:song,notes:notes,
        flags:{dm:DM_ASK.test(cap)},own:false,source:'apify',loggedAt:today};
      if(views>0)doc.views=views;   // photo posts have no view count: left out rather than counted as 0
      accounts[user]=(accounts[user]||0)+1;
      posts.push({id:'ap-'+code,doc:doc});
    });
    return{posts:posts,accounts:accounts,skipped:skipped};
  }
  /* One row per account: medians, and views per follower so big and small accounts compare fairly. */
  function accountStats(rows){
    var by={};
    rows.forEach(function(r){var a=acct(r);(by[a]=by[a]||[]).push(r)});
    return Object.keys(by).map(function(a){
      var l=by[a],v=l.filter(function(r){return num(r.views)>0}),f=l.map(function(r){return num(r.followers)}).filter(function(x){return x>0});
      var fol=f.length?f[f.length-1]:0,mv=median(v.map(function(r){return num(r.views)}));
      return{account:'@'+a,own:l.some(function(r){return r.own}),n:l.length,nViews:v.length,followers:fol,medViews:mv,
        viewsPerFollower:fol&&v.length?mv/fol:null,likeRate:median(v.map(function(r){return rate(r,'likes')})),commentRate:median(v.map(function(r){return rate(r,'comments')})),
        dm:l.filter(function(r){return r.flags&&r.flags.dm}).length};
    }).sort(function(x,y){return y.medViews-x.medViews});
  }
  /* Hashtags measured on logged and imported posts: for each tag, posts, accounts and the median performance index
     (views / that account's median, so big accounts do not win by size). Tags on fewer than minN posts are left out. */
  function hashtagStats(rows,minN){
    var I=withIndex(rows.filter(function(r){return num(r.views)>0})),by={};
    I.forEach(function(r){var seen={};arr(r.hashtags).forEach(function(t){t=String(t).trim().toLowerCase().replace(/^#*/,'#');if(t.length<2||seen[t])return;seen[t]=1;(by[t]=by[t]||[]).push(r)})});
    var base=median(I.map(function(r){return r.idx}));
    return Object.keys(by).filter(function(t){return by[t].length>=(minN||3)}).map(function(t){
      var l=by[t],acc={};l.forEach(function(r){acc[acct(r)]=1});
      return{tag:t,n:l.length,accounts:Object.keys(acc).length,medIdx:median(l.map(function(r){return r.idx})),base:base};
    }).sort(function(a,b){return b.medIdx-a.medIdx||b.n-a.n});
  }
  return{hashtagStats:hashtagStats,fromApify:fromApify,accountStats:accountStats,istToday:istToday,addDays:addDays,parseRows:parseRows,snapshotFromRows:snapshotFromRows,snapshotOf:snapshotOf,snapshotTrend:snapshotTrend,num:num,arr:arr,median:median,terms:terms,rate:rate,withIndex:withIndex,featuresOf:featuresOf,featureStats:featureStats,breakoutStats:breakoutStats,keywordStats:keywordStats,ownDiagnostics:ownDiagnostics,coverage:coverage,CLIP:CLIP,FLAGS:FLAGS};
})();
