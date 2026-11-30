/* DOU Assess çok dillilik motoru: Türkçe kaynak metin -> hedef dil sözlüğü (kod değişikliği gerektirmez).
   - Kapsam: metin düğümleri ve placeholder/title/aria-label öznitelikleri; dinamik eklenen içerik MutationObserver ile çevrilir.
   - Sözlükte olmayan metin Türkçe kalır (geri dönüş). confirm()/alert()/prompt() metinleri sözlükten geçer; sunucu hata mesajları toast olarak DOM'a düştüğü için çevrilir.
   - Tercih localStorage 'douLang' içinde tutulur. Sözlükler i18n-<dil>.js dosyalarında I18N.register ile eklenir. */
(function(){
  const LS='douLang', ATTRS=['placeholder','title','aria-label'];
  const dict={}, patterns={}, origText=new WeakMap(), origAttr=new WeakMap();
  const SKIP=new Set(['SCRIPT','STYLE','CODE','PRE','TEXTAREA','NOSCRIPT']);
  let lang='tr';
  try{lang=localStorage.getItem(LS)||'tr';}catch(e){}
  const norm=s=>s.replace(/\s+/g,' ').trim();
  function lookup(text){
    if(lang==='tr')return null;
    const key=norm(text);if(!key)return null;
    const d=dict[lang];if(!d)return null;
    if(Object.prototype.hasOwnProperty.call(d,key))return d[key];
    for(const [re,rep] of (patterns[lang]||[])){const m=key.match(re);if(m)return key.replace(re,rep);}
    if(key.includes(' / ')){ // gezinti yolu (breadcrumb): her bölümü ayrı çevir
      const parts=key.split(' / '),out=parts.map(x=>Object.prototype.hasOwnProperty.call(d,x)?d[x]:x);
      if(out.some((x,i)=>x!==parts[i]))return out.join(' / ');
    }
    return null;
  }
  function textNode(n){
    if(!n.parentElement||SKIP.has(n.parentElement.tagName))return;
    if(lang==='tr'){if(origText.has(n)){n.nodeValue=origText.get(n);origText.delete(n);}return;}
    const src=origText.has(n)?origText.get(n):n.nodeValue;
    const t=lookup(src);
    if(t!=null){if(!origText.has(n))origText.set(n,n.nodeValue);const lead=src.match(/^\s*/)[0],trail=src.match(/\s*$/)[0];const nv=lead+t+trail;if(n.nodeValue!==nv)n.nodeValue=nv;}
  }
  function attrs(el){
    for(const a of ATTRS){
      if(!el.hasAttribute||!el.hasAttribute(a))continue;
      let store=origAttr.get(el);if(!store){store={};origAttr.set(el,store);}
      if(lang==='tr'){if(a in store){el.setAttribute(a,store[a]);delete store[a];}continue;}
      const src=(a in store)?store[a]:el.getAttribute(a);const t=lookup(src);
      if(t!=null){if(!(a in store))store[a]=el.getAttribute(a);if(el.getAttribute(a)!==t)el.setAttribute(a,t);}
    }
  }
  function walk(root){
    if(!root)return;
    if(root.nodeType===3){textNode(root);return;}
    if(root.nodeType!==1&&root.nodeType!==9&&root.nodeType!==11)return;
    if(root.nodeType===1){if(SKIP.has(root.tagName))return;attrs(root);}
    const tw=document.createTreeWalker(root,NodeFilter.SHOW_TEXT|NodeFilter.SHOW_ELEMENT,{acceptNode(n){return n.nodeType===1&&SKIP.has(n.tagName)?NodeFilter.FILTER_REJECT:NodeFilter.FILTER_ACCEPT;}});
    let n;while((n=tw.nextNode())){if(n.nodeType===3)textNode(n);else attrs(n);}
  }
  let obs=null;
  function observe(){
    if(obs)obs.disconnect();
    obs=new MutationObserver(muts=>{for(const m of muts){if(m.type==='childList')m.addedNodes.forEach(walk);else if(m.type==='characterData')textNode(m.target);else if(m.type==='attributes')attrs(m.target);}});
    obs.observe(document.documentElement,{childList:true,subtree:true,characterData:true,attributes:true,attributeFilter:ATTRS});
  }
  const I18N={
    get lang(){return lang;},
    languages:['tr','en'],
    register(l,map,pats){dict[l]=Object.assign(dict[l]||{},map||{});if(pats)patterns[l]=(patterns[l]||[]).concat(pats);if(l===lang&&document.body)walk(document.body);},
    t(text){const r=lookup(text);return r==null?text:r;},
    set(l){
      if(!this.languages.includes(l))return;lang=l;try{localStorage.setItem(LS,l);}catch(e){}
      document.documentElement.lang=l;walk(document.body);
      document.querySelectorAll('[data-lang-switch]').forEach(b=>{b.textContent=l==='tr'?'EN':'TR';b.setAttribute('aria-label',l==='tr'?'Switch to English':"Türkçe'ye geç");});
    },
    toggle(){this.set(lang==='tr'?'en':'tr');},
    coverage(){return {lang,entries:Object.keys(dict[lang]||{}).length};}
  };
  window.I18N=I18N;
  // Tarayıcı diyalogları (confirm/alert/prompt) da seçili dile çevrilir; sözlükte yoksa Türkçe kalır.
  ['confirm','alert','prompt'].forEach(fn=>{const orig=window[fn];if(typeof orig!=='function')return;window[fn]=function(msg,...rest){return orig.call(window,typeof msg==='string'?I18N.t(msg):msg,...rest);};});
  function start(){
    document.documentElement.lang=lang;observe();if(lang!=='tr')walk(document.body);
    document.querySelectorAll('[data-lang-switch]').forEach(b=>{b.textContent=lang==='tr'?'EN':'TR';b.setAttribute('aria-label',lang==='tr'?'Switch to English':"Türkçe'ye geç");});
    document.addEventListener('click',e=>{const b=e.target.closest('[data-lang-switch]');if(b)I18N.toggle();});
  }
  if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',start);else start();
})();
