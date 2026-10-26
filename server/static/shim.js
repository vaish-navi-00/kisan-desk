/* Gives the page the same small database/user/Claude interface it had inside Claude Artifacts, but backed by this server. */
(function(){
  var listeners=[],admin=false,claudeOn=false,pollMs=60000;
  function err(r){var e=new Error('http '+r.status);e.code=(r.status===403||r.status===401)?'invalid_argument':'unavailable';return e}
  function api(method,path,body){
    return fetch(path,{method:method,credentials:'same-origin',headers:body?{'Content-Type':'application/json'}:{},body:body?JSON.stringify(body):undefined}).then(function(r){if(!r.ok)throw err(r);return r.json()});
  }
  function pump(){listeners.forEach(function(l){l.run()})}
  function listen(fetcher,make,cb,onErr){
    /* A failed load is retried after 3 seconds; only a second failure in a row is reported (one blip during a
       restart is normal). After a failure the next success is always delivered, even if the data did not change,
       so the page can clear its error message. */
    var last=null,retry=0,fails=0,l={run:function(){fetcher().then(function(j){var s=JSON.stringify(j);fails=0;if(s===last)return;last=s;cb(make(j))}).catch(function(e){
      fails++;last=null;if(onErr&&fails>=2)onErr(e);clearTimeout(retry);retry=setTimeout(function(){if(listeners.indexOf(l)>=0)l.run()},fails<2?3000:10000)})}};
    listeners.push(l);l.run();return function(){var i=listeners.indexOf(l);if(i>=0)listeners.splice(i,1)};
  }
  function colSnap(j){return{docs:j.docs.map(function(d){return{id:d.id,data:function(){return d.data}}})}}
  function docSnap(j){return{exists:!!j.exists,data:function(){return j.data}}}
  var pumpT=0;   // many writes in a row (an import, a calendar save) reload the lists once, not once per write
  function after(p){return p.then(function(x){clearTimeout(pumpT);pumpT=setTimeout(pump,150);return x})}
  function docRef(coll,id){return{
    onSnapshot:function(cb,e){return listen(function(){return api('GET','/api/doc/'+coll+'/'+encodeURIComponent(id))},docSnap,cb,e)},
    set:function(d){return after(api('PUT','/api/doc/'+coll+'/'+encodeURIComponent(id),d))},
    update:function(d){return after(api('PATCH','/api/doc/'+coll+'/'+encodeURIComponent(id),d))},
    delete:function(){return after(api('DELETE','/api/doc/'+coll+'/'+encodeURIComponent(id)))}}}
  function colRef(coll,o){o=o||{};return{
    orderBy:function(f,d){return colRef(coll,Object.assign({},o,{orderBy:f,dir:d||'asc'}))},
    limit:function(n){return colRef(coll,Object.assign({},o,{limit:n}))},
    onSnapshot:function(cb,e){var q='?'+(o.orderBy?'orderBy='+encodeURIComponent(o.orderBy)+'&dir='+(o.dir||'asc')+'&':'')+(o.limit?'limit='+o.limit:'');return listen(function(){return api('GET','/api/col/'+coll+q)},colSnap,cb,e)},
    doc:function(id){return docRef(coll,id)},
    add:function(d){return after(api('POST','/api/col/'+coll,d))}}}
  var db={collection:function(c){return colRef(c)},doc:function(p){var a=p.split('/');return docRef(a[0],a[1])}};
  function sample(prompt,opts){
    opts=opts||{};
    return fetch('/api/sample',{method:'POST',credentials:'same-origin',headers:{'Content-Type':'application/json'},body:JSON.stringify({prompt:prompt,system:opts.system||'',modelTier:opts.modelTier||'default'}),signal:opts.signal})
      .then(function(r){return r.json().then(function(j){if(!r.ok){var e=new Error(j.error||'AI error');e.code=j.error||'error';throw e}return j})})
      .then(function(j){if(opts.onText)opts.onText({text:j.text});return{text:j.text,truncated:!!j.truncated,provider:j.provider||'',fallback:j.fallback_reason||''}});
  }
  /* AI replies sometimes wrap the JSON in prose or code fences ("Here it is: {...} Hope this helps!"). Read the first
     complete JSON object or array: scan from each { or [ to its matching bracket (ignoring brackets inside strings). */
  function firstJSON(text){
    var t=String(text||'');
    for(var i=0;i<t.length;i++){
      var c=t[i];if(c!=='{'&&c!=='[')continue;
      var depth=0,inStr=false,esc=false;
      for(var j=i;j<t.length;j++){
        var d=t[j];
        if(inStr){if(esc)esc=false;else if(d==='\\')esc=true;else if(d==='"')inStr=false;continue}
        if(d==='"')inStr=true;else if(d==='{'||d==='[')depth++;else if(d==='}'||d===']'){depth--;if(depth===0){try{return JSON.parse(t.slice(i,j+1))}catch(e){break}}}
      }
    }
    var e=new Error('no JSON');e.code='the AI reply could not be read. It began: '+t.replace(/\s+/g,' ').trim().slice(0,140);throw e;
  }
  sample.json=function(prompt,opts){return sample(prompt,opts).then(function(r){var o=firstJSON(r.text);if(o&&typeof o==='object')Object.defineProperty(o,'_provider',{value:r.provider||'',enumerable:false});if(o&&typeof o==='object')Object.defineProperty(o,'_fallback',{value:r.fallback||'',enumerable:false});return o})};
  window.__kdFirstJSON=firstJSON;
  window.claude={use:function(n){
    if(n==='db')return Promise.resolve(db);
    if(n==='user')return window.__kdReady.then(function(){return{can:function(){return Promise.resolve(admin)}}});
    if(n==='sample')return window.__kdReady.then(function(){return claudeOn?sample:null});
    return Promise.resolve(null)}};
  window.__kdReady=fetch('/api/me',{credentials:'same-origin'}).then(function(r){return r.json()}).then(function(j){admin=!!j.admin;claudeOn=!!j.claude}).catch(function(){});
  setInterval(pump,pollMs);document.addEventListener('visibilitychange',function(){if(!document.hidden)pump()});
  /* Refresh now button (Research > News & schemes) */
  /* '2026-10-14T17:17+05:30' -> '14 Oct 2026, 5:17 pm IST' */
  function when(iso){
    var m=/^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})/.exec(String(iso||''));if(!m)return String(iso||'');
    var hr=+m[4],mon='Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec'.split(' ')[+m[2]-1];
    return(+m[3])+' '+mon+' '+m[1]+', '+(hr%12||12)+':'+m[5]+' '+(hr<12?'am':'pm')+' IST';
  }
  function wireRefresh(){
    var b=document.getElementById('btn-refresh'),s=document.getElementById('refresh-status');if(!b||!s)return;
    function show(j){
      if(j.state==='running'){s.textContent='Refreshing: '+(j.message||'working')+'…';b.disabled=true}
      else if(j.state==='done'){s.textContent='Last refreshed '+when(j.finished)+'. '+(j.message||'');b.disabled=false}
      else if(j.state==='error'){s.textContent='Last refresh failed'+(j.finished?' ('+when(j.finished)+')':'')+': '+(j.message||'error')+'. Try again.';b.disabled=false}
      else{s.textContent='Not refreshed from this button yet.';b.disabled=false}
    }
    function poll(){fetch('/api/refresh',{credentials:'same-origin'}).then(function(r){return r.json()}).then(function(j){show(j);if(j.state==='running')setTimeout(poll,5000);else pump()}).catch(function(){setTimeout(poll,8000)})}
    b.onclick=function(){
      b.disabled=true;s.textContent='Starting…';
      fetch('/api/refresh',{method:'POST',credentials:'same-origin'}).then(function(r){
        if(r.status===403){s.textContent='Sign in as team first (Team sign-in, bottom right).';b.disabled=false;return null}
        return r.json()}).then(function(j){if(j)poll()}).catch(function(){s.textContent='Could not start. Try again.';b.disabled=false});
    };
    poll();
  }
  if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',wireRefresh);else wireRefresh();
  /* team sign-in */
  function bar(){
    var b=document.createElement('div');b.style.cssText='position:fixed;right:12px;bottom:12px;z-index:50;font:13px system-ui,sans-serif';
    var btn=document.createElement('button');btn.type='button';btn.className='btn';btn.textContent=admin?'Team: sign out':'Team sign-in';
    btn.onclick=function(){
      if(admin){api('POST','/api/logout',{}).then(function(){location.reload()});return}
      var pw=window.prompt('Team password');if(!pw)return;
      api('POST','/api/login',{password:pw}).then(function(){location.reload()}).catch(function(){window.alert('That password was not accepted.')});
    };
    b.appendChild(btn);document.body.appendChild(b);
  }
  window.__kdReady.then(function(){if(document.body)bar();else document.addEventListener('DOMContentLoaded',bar)});
})();
