(function(){
'use strict';
/* Data is injected by `qw build` (normalized and checked there). */
const DATA = /*QW_DATA*/null;
const PAGE = DATA.page, Q = DATA.cards, SECTIONS = PAGE.sections, TOTAL = Q.length;
const parts = q => [q].concat(q.parts || []);
const ALLQ = Q.flatMap(parts);
/*QW_PICTURES*/
/*QW_SOUNDS*/

/* ---------- state ---------- */
const answers = {}, pending = {};
let idx = 0, mode = '';
let db = null, user = null, meId = null;
/* What user.can('data.write') said: true, false, or null (not told / no user capability). */
let canWrite = null;
/* Why answers are not reaching the author (any entry = fail loud). */
const broken = new Set();
const AUTHOR = senderName(PAGE);
const LS = 'qw-' + PAGE.slug + '-answers-v1', LSPOS = 'qw-' + PAGE.slug + '-pos-v1', LSCLOCK = 'qw-' + PAGE.slug + '-clock-v1';
try{ const raw=localStorage.getItem(LS); if(raw) Object.assign(answers, JSON.parse(raw)); const p=parseInt(localStorage.getItem(LSPOS)||'0',10); if(p>=0&&p<=TOTAL+1) idx=p; }catch(e){}
function persistLocal(){ try{ localStorage.setItem(LS, JSON.stringify(answers)); localStorage.setItem(LSPOS,String(idx)); localStorage.setItem(LSCLOCK, JSON.stringify(clock)); }catch(e){} }

/* ---------- answering time ----------
   Counts only while a card is open and the page is in view. A stretch of AWAY_MS with the page hidden is time away:
   never counted, and the round was then not done in one go; the same goes for a page closed mid-round. The same
   stretch in view without any input is reading or time away, nobody knows which: no time is claimed after it. */
const AWAY_MS = 180000;
const clock = {ms:0, away:false, unsure:false, at:0, ids:[], noted:[]}; /* noted: questions whose note was typed in this browser */
try{ Object.assign(clock, JSON.parse(localStorage.getItem(LSCLOCK)||'{}')); }catch(e){}
let hiddenNow = true; /* until boot: the time since the last visit is time away */
function tick(){
  const now=Date.now(), gap=clock.at?now-clock.at:0, cardInView=!hiddenNow&&idx>=1&&idx<=TOTAL; clock.at=now;
  if(gap<=AWAY_MS){ if(cardInView) clock.ms+=gap; return gap; }
  if(answered()===TOTAL) return gap;
  if(clock.ms>0) clock.away=true;
  if(cardInView) clock.unsure=true;
  return gap;
}
function watchClock(){
  if((clock.ms>0||clock.unsure)&&answered()<TOTAL) clock.away=true;
  tick(); hiddenNow=!!document.hidden;
  ['pointerdown','pointermove','keydown','input','scroll'].forEach(t=>document.addEventListener(t,tick,{passive:true,capture:true}));
  document.addEventListener('visibilitychange',()=>{ const gap=tick(); hiddenNow=!!document.hidden; persistLocal(); if(hiddenNow){ flushNotes(); flushVisit(); } else if(gap>AWAY_MS){ openedAt=new Date().toISOString(); noteVisit(); } });
}

const $ = id => document.getElementById(id);
const nosave=$('nosave'), nosaveTxt=$('nosavetxt'), stage=$('stage'), chips=$('chips'), saveEl=$('save'), saveTxt=$('savetxt'), toastEl=$('toast');
let toastT; function toast(msg){ toastEl.textContent=msg; toastEl.classList.add('show'); clearTimeout(toastT); toastT=setTimeout(()=>toastEl.classList.remove('show'),2200); }
function setSave(state,text){ saveEl.className='save '+state; saveTxt.textContent=text; }
const WHY = {nodb:'this page could not open its answer store', listener:'this page could not reach its answer store', slow:'the answer store is not answering', write:'the last save was refused', perm:'your access to this page only lets you view it', refused:'the page refused the save; if you were shared as Viewer or Commenter, ask '+AUTHOR+' to make you a Contributor'};
/* A refused set() arrives as invalid_argument both for a viewer below Contributor and for a malformed write.
   Only claim view-only when the platform said so; if it said this viewer CAN write, it is a plain refused save. */
function saveFailReason(e, can){ return !(e&&e.code==='invalid_argument') || can===true ? 'write' : 'refused'; }
function fail(why,quiet){ broken.add(why); paintBroken(!quiet); }
function heal(...whys){ whys.forEach(w=>broken.delete(w)); paintBroken(false); }
function paintBroken(loud){
  const on=broken.size>0; nosave.hidden=!on;
  paintEndingNote();
  if(!on) return;
  const why=[...broken].map(w=>WHY[w]||w).join('; ');
  nosaveTxt.innerHTML=`<b>Your answers are NOT reaching ${esc(AUTHOR)}.</b> They are only kept in this browser (${esc(why)}). Tap “Copy all my answers” and paste the text to ${esc(AUTHOR)} in Slack or email.`;
  setSave('local','NOT sent to '+AUTHOR);
  if(loud) toast('Not sent to '+AUTHOR+'. Copy all your answers.');
}
/* A table cell: numbers and short ids never break across lines; a token too long for a phone (a record id, a
   range) breaks after its own - – — / first, and inside a piece only when that piece is long too. */
function cellHTML(s){
  const piece=t=>t.length>16?`<span class="lb">${esc(t)}</span>`:/\d/.test(t)?`<span class="nb">${esc(t)}</span>`:esc(t);
  return String(s==null?'':s).split(/(\s+)/).map(t=>t.length>16?t.match(/[–—/-]*[^–—/-]+[–—/-]*|[–—/-]+/g).map(piece).join('<wbr>'):piece(t)).join('');
}
const plural = (n, w) => n + ' ' + w + (n === 1 ? '' : 's');
const done1 = x => !!(answers[x.id] && answers[x.id].optionId);
const isDone = q => parts(q).every(done1);
const anyDone = q => parts(q).some(done1);
const answered = () => Q.filter(isDone).length;
const optOf = (q, a) => a && a.optionId ? q.options.find(o => o.id === a.optionId) : null;
const secName = k => (SECTIONS.find(s => s.id === k) || {label: k}).label;
const ext = (url, label) => `<a href="${esc(url)}" target="_blank" rel="noopener">${label}</a>`;

/* ---------- visuals ---------- */
const TONE = {yes:'var(--yes)', no:'var(--no)', discuss:'var(--discuss)', muted:'var(--p3)', accent:'var(--accent)'};
const V = {
  bars(v){
    const items=v.rows, W=380, rowH=30, pad=v.pad||132, room=v.room||92, H=items.length*rowH+6;
    const max=v.max||Math.max(...items.map(i=>i.value),1), scale=(W-pad-room)/max;
    let s=`<svg class="bar-grow" viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(items.map(i=>i.label+' '+(i.text||i.value)).join('; '))}">`;
    items.forEach((it,i)=>{ const y=i*rowH+4, w=Math.max(2,it.value*scale);
      s+=`<text class="l" x="${it.indent?12:0}" y="${y+15}" style="font-size:13px">${esc(it.label)}</text>`;
      s+=`<rect class="g" x="${pad}" y="${y}" width="${w}" height="20" rx="4" fill="${TONE[it.tone]||TONE.accent}" style="transition-delay:${i*0.12}s"/>`;
      s+=`<text class="cu" x="${pad+w+6}" y="${y+15}" style="font-size:13px">${esc(it.text!=null?it.text:it.value)}</text>`; });
    return s+'</svg>';
  },
  split(v){
    const tot=v.parts.reduce((a,p)=>a+p.value,0)||1;
    return `<div class="qv-split"><div class="qv-split-bar" role="img" aria-label="${esc(v.parts.map(p=>p.label+' '+p.value).join('; '))}">${v.parts.map(p=>`<i style="--w:${(p.value/tot*100).toFixed(1)}%;background:${TONE[p.tone]||TONE.accent}"></i>`).join('')}</div><div class="qv-legend">${v.parts.map(p=>`<span><i style="background:${TONE[p.tone]||TONE.accent}"></i><b class="num cu">${esc(p.text!=null?p.text:p.value)}</b> ${esc(p.label)}</span>`).join('')}</div></div>`;
  },
  flow(v){
    return `<ol class="qv-flow">${v.steps.map((s,i)=>`<li class="t-${esc(s.tone||'accent')}" style="--i:${i}"><b>${esc(s.label)}</b>${s.note?`<span>${esc(s.note)}</span>`:''}</li>`).join('')}</ol>`;
  },
  tree(v){
    let k=0;
    const node = n => typeof n === 'string' || !n.ask
      ? `<div class="qv-leaf t-${esc(n.tone||'accent')}">${esc(n.label||n)}</div>`
      : `<div class="qv-ask">${esc(n.ask)}</div><ul>${(n.branches||[]).map(b=>`<li style="--i:${++k}"><span class="qv-br">${esc(b.when)}</span>${node(b.then)}</li>`).join('')}</ul>`;
    return `<div class="qv-tree">${node(v.root)}</div>`;
  },
  beforeAfter(v){
    const col = (c, cls) => `<div class="qv-col ${cls}"><div class="qv-h">${esc(c.label)}</div><ul>${c.lines.map((l,i)=>`<li class="t-${esc(l.tone||'')}" style="--i:${i}">${esc(l.text||l)}</li>`).join('')}</ul></div>`;
    return `<div class="qv-ba">${col(v.before,'before')}<div class="qv-arrow" aria-hidden="true">→</div>${col(v.after,'after')}</div>`;
  },
  steps(v){
    return `<ol class="qv-steps">${v.items.map((s,i)=>`<li class="t-${esc(s.tone||'accent')}" style="--i:${i}"><span class="num">${esc(s.when||'')}</span><b>${esc(s.label)}</b>${s.note?`<span>${esc(s.note)}</span>`:''}</li>`).join('')}</ol>`;
  },
  table(v){
    return `<div class="qv-table"><table><thead><tr>${v.cols.map(c=>`<th>${esc(c)}</th>`).join('')}</tr></thead><tbody>${v.rows.map((r,i)=>`<tr style="--i:${i}"${(v.highlight||[]).includes(i)?' class="hl-row"':''}>${r.map(c=>`<td>${cellHTML(c)}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`;
  },
  image(v){ return `<img class="qv-img" src="${esc(v.src)}" alt="${esc(v.alt)}" loading="lazy">`; },
  pair(v){ return `<div class="two side">${visual(v.a)}${visual(v.b)}</div>`; },
  svg(v){ return v.svg; },
  stack(v){ return `<div class="two">${v.items.map(visual).join('')}</div>`; }
};
const visual = v => v && V[v.kind] ? V[v.kind](v) : '';

/* ---------- rendering ---------- */
function render(dir){
  const old=stage.querySelector('.screen:not(.leaving)');
  if(old){ old.classList.add('leaving'); if(dir<0) old.classList.add('back'); setTimeout(()=>old.remove(),320); }
  const el=document.createElement('section'); el.className='screen'+(dir<0?' back':'');
  el.innerHTML = idx===0 ? openingHTML() : idx>TOTAL ? summaryHTML() : questionHTML(Q[idx-1]);
  stage.appendChild(el);
  requestAnimationFrame(()=>requestAnimationFrame(()=>el.classList.add('ready')));
  wire(el); paintProgress(); persistLocal();
  countUp(el);
  if(idx>=1&&idx<=TOTAL) noteVisit();
  if(idx>TOTAL) fillSummary(el);
  window.scrollTo({top:0,behavior:'smooth'});
  const h=el.querySelector('h1,h2'); if(h){h.setAttribute('tabindex','-1'); h.focus({preventScroll:true});}
}
function paintProgress(){
  paintRound();
  chips.hidden = idx===0||SECTIONS.length<2; if(chips.hidden) return;
  const cur = idx>=1&&idx<=TOTAL ? Q[idx-1].section : null, focused=chips.contains&&chips.contains(document.activeElement)?document.activeElement.dataset.sec:null;
  chips.innerHTML = SECTIONS.map(s=>{
    const qs=Q.filter(q=>q.section===s.id); if(!qs.length) return '';
    const d=qs.filter(isDone).length;
    return `<button type="button" class="chip${cur===s.id?' on':''}${d===qs.length?' done':''}" data-sec="${esc(s.id)}">${esc(s.label)} <span class="num">${d}/${qs.length}</span></button>`;
  }).join('') + (idx>TOTAL?'<span class="chip on">Summary</span>':'');
  const on=chips.querySelector('.on'); if(on) chips.scrollLeft=on.offsetLeft-chips.offsetLeft-40;
  chips.querySelectorAll('[data-sec]').forEach(b=>b.addEventListener('click',()=>{
    const qs=Q.map((q,i)=>[q,i]).filter(([q])=>q.section===b.dataset.sec);
    const t=(qs.find(([q])=>!isDone(q))||qs[0]); go(t[1]+1); }));
  if(focused) [...chips.querySelectorAll('[data-sec]')].find(b=>b.dataset.sec===focused)?.focus({preventScroll:true});
}
function minutes(n){ return Math.max(1, Math.round(n*(PAGE.minutesPerCard||0.75))); }
function openingHTML(){
  const done=answered(), left=TOTAL-done, compact=TOTAL<=3;
  const urgent=Q.filter(q=>q.urgent&&!isDone(q)).length;
  const lr=PAGE.lastRound;
  const head = PAGE.heading || `${PAGE.audience?esc(PAGE.audience)+', ':''}${left?plural(left,'question')+(done?' left':''):'all done'}.${left?' About '+plural(minutes(left),'minute')+'.':''}`;
  const stats=(PAGE.stats||[]).map(s=>`<div class="stat"><span class="big num cu">${+s.value}</span><span class="what">${esc(s.what)}</span><span class="how">${esc(s.how||'')}</span></div>`).join('');
  const total=lr&&lr.decided?lr.decided+TOTAL:0;
  return `
  <div class="eyebrow"><span class="tick">${esc(PAGE.eyebrow||PAGE.title)}</span>${lr&&lr.url?`<span>·</span>${ext(lr.url, esc(lr.label||'last round'))}`:''}</div>
  <h1>${head}</h1>
  ${PAGE.lead?`<p class="lead">${esc(PAGE.lead)}</p>`:''}
  ${compact?'':`<div class="stats">${stats}
    <div class="stat you"><span class="big num cu">${left}</span><span class="what">need your answer</span><span class="how">${done?`<b>${done} done</b>`:''}${done&&urgent?' · ':''}${urgent?plural(urgent,'urgent one'):''}</span></div>
  </div>`}
  ${total?`<div class="split" aria-hidden="true"><i class="done" style="--w:${(lr.decided/total*100).toFixed(1)}%"></i><i class="you" style="--w:${(TOTAL/total*100).toFixed(1)}%"></i></div>
  <div class="legend"><span><b>${lr.decided}</b> ${esc(lr.decidedLabel||'decided')}</span><span><b>${TOTAL}</b> for you</span></div>`:''}
  ${compact?'':`<ol class="cards7">
    ${Q.map((q,i)=>{const d=isDone(q); return `<li class="${d?'done':''}" style="animation-delay:${Math.min(.6+i*.08,2)}s" data-go="${i+1}" tabindex="0" role="link"><span class="n">${d?'✓':i+1}</span><span>${SECTIONS.length>1?`<b>${esc(secName(q.section))}:</b> `:''}${esc(q.short)}${q.parts&&q.parts.length?` <span class="num" style="font-size:12px;color:var(--muted)">(${q.parts.length+1} parts)</span>`:''}${q.badge?` <span class="badge">${esc(q.badge)}</span>`:''}</span></li>`;}).join('')}
  </ol>`}
  <p class="whyline">${esc(PAGE.whyline||'The recommended answer is marked on each screen. “Let’s discuss” parks a question for a call. The text box under each question is always there for your own words.')}</p>
  <div class="nav"><span class="hint" style="margin:0"><kbd>1</kbd>–<kbd>4</kbd> pick · <kbd>→</kbd> next · <kbd>←</kbd> back</span>
    <span style="display:flex;gap:8px;flex-wrap:wrap;justify-content:flex-end">${urgent&&TOTAL>8?`<button class="btn" id="urgent">Urgent first (${urgent}) →</button>`:''}<button class="btn primary" data-go="${done&&left?Q.findIndex(q=>!isDone(q))+1:1}">${done?'Continue':'Start'} →</button></span></div>
  ${done?COPYROW:''}`;
}
const COPYROW = '<p class="copyrow"><button type="button" class="linkbtn" data-copyall>Copy all my answers</button></p>';
function nextLabel(q){
  if(isDone(q)) return idx===TOTAL?'See summary →':'Next →';
  if(anyDone(q)) return 'Part '+(parts(q).findIndex(x=>!done1(x))+1)+' still open ↓';
  return 'Skip for now →';
}
function questionHTML(q){
  const n=Q.indexOf(q)+1, ps=parts(q);
  const tick=q.tickets.map(t=>t.url?`<a class="tick" href="${esc(t.url)}" target="_blank" rel="noopener">${esc(t.label||t.id)}</a>`:`<span class="tick">${esc(t.label||t.id)}</span>`).join(', ');
  return `
  <div class="eyebrow"><span>Question <span class="num">${n}</span> of <span class="num">${TOTAL}</span></span>${SECTIONS.length>1?`<span>·</span><span>${esc(secName(q.section))}</span>`:''}${tick?`<span>·</span>${tick}`:''}${q.badge?`<span class="badge">${esc(q.badge)}</span>`:''}</div>
  ${ps.map((x,p)=>(p?`<div class="partsep">Part ${p+1} of ${ps.length}</div>`:'')+blockHTML(x,p)).join('')}
  <div class="nav">
    <button class="btn ghost" data-go="${idx-1}">← Back</button>
    <button class="btn ${isDone(q)?'primary':''}" id="next">${nextLabel(q)}</button>
  </div>
  <p class="hint"><kbd>1</kbd>–<kbd>${Math.min(9,q.options.length)}</kbd> pick${ps.length>1?' (keys set part 1)':''} · <kbd>→</kbd> next · <kbd>←</kbd> back · <kbd>Esc</kbd> overview</p>
  ${COPYROW}`;
}
function picksHTML(q,o,i,a,p){
  const pk=o.picks, sel=(a.optionId===o.id||pending[q.id]===i), on=sel?(a.picks||[]):[];
  const item = it => { const v=it.value||it, lbl=it.label||v;
    return pk.groups
      ? `<label class="urow"><span class="m">${esc(lbl)}</span><span class="z">${esc(it.detail||'')}</span><input type="checkbox" class="sw" data-pick="${i}" value="${esc(v)}" aria-label="${esc(lbl)}" ${on.includes(v)?'checked':''}></label>`
      : `<label><input type="checkbox" data-pick="${i}" value="${esc(v)}" ${on.includes(v)?'checked':''}>${esc(lbl)}${it.detail?` <span class="z">${esc(it.detail)}</span>`:''}</label>`; };
  const body = pk.groups
    ? `<div class="units">${pk.groups.map(g=>{const c=g.items.filter(it=>on.includes(it.value||it)).length;
        return `<details${c?' open':''}><summary><span>${esc(g.name)}</span><span class="cnt${c?' on':''}">${c?c+' on · ':''}${g.items.length}</span></summary>${g.items.map(item).join('')}</details>`;}).join('')}</div>`
    : `<div class="checks">${pk.items.map(item).join('')}</div>`;
  const short = pending[q.id]===i && on.length<pk.min;
  return `<div data-for="${i}" ${pk.always||sel?'':'hidden'}><label>${esc(pk.label)}</label>${body}<span aria-live="polite" class="uhint pickmsg${short?' warn':''}">${short?`Tick at least ${pk.min} to save this answer.`:esc(pk.hint||'')}</span></div>`;
}
function blockHTML(q,p){
  const a=answers[q.id]||{};
  const facts=(q.facts||[]).filter(f=>!f.verified);
  const contextLines=Object.entries(DATA.contextLabels).filter(([field])=>q.context&&q.context[field]!==undefined)
    .map(([field,label])=>`<p><b>${label}.</b> ${esc(q.context[field])}</p>`).join('');
  const contextHTML=contextLines?`<div class="ctx"><span class="lbl">Background</span>${contextLines}</div>`:'';
  return `<div class="part" data-part="${p}">
  ${contextHTML}<h2${q.question.length>LONG_QUESTION?' class="long"':''}>${esc(q.question)}</h2>
  <p class="recline"><b>We recommend:</b> ${esc(q.recommend)}</p>
  ${q.today?`<p class="today"><span class="lbl">${esc(q.today.label||'Today')}</span>${esc(q.today.text)}</p>`:''}
  ${q.after?`<p class="today"><span class="lbl">${esc(q.after.label||'After')}</span>${esc(q.after.text)}</p>`:''}
  ${q.visual||q.example||facts.length||(q.links&&q.links.length)?`<figure class="figure">${visual(q.visual)}<figcaption>${q.example?`<span class="lbl">Worked example</span>${esc(q.example)}`:''}${facts.map(f=>`<span class="ex ph">${esc(f.text)}</span>`).join('')}${q.links&&q.links.length?`<span class="links">${q.links.map(l=>`<a class="hub" href="${esc(l.url)}" target="_blank" rel="noopener">${esc(l.label)} <span aria-hidden="true">↗</span></a>`).join('')}</span>`:''}</figcaption></figure>`:''}
  <div class="ask">Your call</div>
  <div class="opts n${q.options.length}" role="radiogroup" aria-label="Decision">
    ${q.options.map((o,i)=>{ const sel=a.optionId===o.id||pending[q.id]===i;
      return `<button class="opt ${esc(o.tone)}${sel?' sel':''}${a.optionId===o.id?' decided':''}" role="radio" aria-checked="${sel}" data-opt="${i}" data-p="${p}">
        ${o.recommended?'<span class="rec">Recommended</span>':''}
        <span class="head"><span class="key">${i+1}</span><span class="name">${esc(o.name)}</span>
          <svg class="mark" viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="10"/><path d="M7 12.5l3.2 3.2L17 9"/></svg></span>
        <span class="sub">${esc(o.sub)}</span>
        ${o.impact?`<span class="impl">${o.impact}</span>`:''}
        <span class="stamp" aria-hidden="true">${o.tone==='discuss'?'To discuss':'Decided'}</span>
      </button>`;}).join('')}
  </div>
  <div class="extra">
    ${q.options.map((o,i)=>o.picks?picksHTML(q,o,i,a,p):'').join('')}
    <p class="then"${thenOf(q)?'':' hidden'}>${thenHTML(q)}</p>
    <div class="free"><label for="note-${esc(q.id)}">Your words (optional, saved with your answer)</label><textarea id="note-${esc(q.id)}" data-note data-p="${p}" placeholder="${esc(q.notePrompt||PAGE.notePrompt||'Anything we should know')}">${esc(a.note||'')}</textarea></div>
  </div></div>`;
}
const LONG_QUESTION = 140;
const thenOf = q => (optOf(q, answers[q.id])||{}).then || '';
const thenHTML = q => `<b>Then:</b> ${esc(thenOf(q))}`;
/* After a pick or an unpick: the stamp on the saved option and its "Then" line. */
function paintDecision(el,q){
  if(!el) return; const a=answers[q.id]||{};
  el.querySelectorAll('.opt').forEach((b,j)=>b.classList.toggle('decided', !!a.optionId&&q.options[j].id===a.optionId));
  const line=el.querySelector('.then'); if(line){ line.innerHTML=thenHTML(q); line.hidden=!thenOf(q); }
}

/* ---------- the round's picture (the band on top) and the receipt under the card ---------- */
const sceneEl = $('scene'), pictureEl = $('picture'), datesEl = document.querySelector&&document.querySelector('.page-dates');
const RECEIPT_SHOWN = 3, FLIGHT_MS = 680;
/* A long round has a picture per group, so its pieces stay large enough to see. */
const GROUP_PICTURES_FROM = 16, KINDS = Object.keys(PICTURES);
const GROUPS = (TOTAL>=GROUP_PICTURES_FROM&&SECTIONS.length>1 ? SECTIONS.map(s=>({label:s.label, cards:Q.filter(q=>q.section===s.id)})).filter(g=>g.cards.length) : [{label:'', cards:Q}])
  .map((g,i)=>({...g, answers:g.cards.flatMap(parts), kind:KINDS[(KINDS.indexOf(DATA.picture)+i)%KINDS.length]}));
const groupNow = () => (idx>=1&&idx<=TOTAL ? GROUPS.find(g=>g.cards.includes(Q[idx-1])) : GROUPS.find(g=>!g.cards.every(isDone))) || GROUPS[GROUPS.length-1];
const pictureLine = (g,count) => { const line=count===g.answers.length?`${g.label?'this':'your'} ${PICTURES[g.kind].name} is complete.`:`each answer adds ${PICTURES[g.kind].piece}.`;
  return g.label?`${g.label}: ${line}`:line.charAt(0).toUpperCase()+line.slice(1); };
function finishedPictureHTML(g){
  const count=g.answers.filter(done1).length;
  return count?`<div class="picturebox"><div class="picture ${g.kind}">${pictureSVG(g.kind, count, g.answers.length)}</div><p class="picturecap">${esc(pictureLine(g,count))}</p></div>`:'';
}
let drawn = {}, flyer = null, answersSeen = null, receiptKey = '', pickedOption = null, landing = null;
/* Draws the band for the open card: large at the top of the page, a strip once the page is scrolled or on the summary. */
function paintScene(){
  const g=groupNow(), count=g.answers.filter(done1).length, rest=idx>TOTAL;
  sceneEl.classList.toggle('rest',rest); // the summary's band is lower: measure the one this view has
  const band=sceneEl.offsetHeight||0, low=band>0&&band<80;
  const slim=rest||low||(window.scrollY||0)>band*.3;
  sceneEl.className=`scene ${g.kind}${slim?' slim':''}${rest?' rest':''}`;
  if(datesEl) datesEl.hidden=!(idx===0||rest);
  const width=pictureEl.clientWidth||0, height=pictureEl.clientHeight||0, progress=`${answered()} of ${TOTAL}`, key=[g.kind,g.label,count,progress,slim,rest,width,height].join();
  if(key===drawn.key) return;
  if(flyer){ flyer.remove(); flyer=null; }
  $('scenename').textContent=PAGE.title; $('scenenum').textContent=progress; $('sceneline').textContent=pictureLine(g,count);
  $('scenestrip').innerHTML=`<b>${rest?esc(PAGE.title):progress}</b>`;
  const grew=drawn.group===g&&count>drawn.count;
  pictureEl.className='picture '+g.kind;
  pictureEl.innerHTML=pictureSVG(g.kind, rest?0:count, g.answers.length, grew, pictureRoom(width,height,slim));
  drawn={key, group:g, count};
  if(grew&&pickedOption&&!reduced()) landing=flyIn(pickedOption);
}
/* The width in picture units and where the pieces may stand: right of the words when they are beside them. */
function pictureRoom(width,height,slim){
  if(!width||!height) return {};
  const units=PIC_H/height, left=pictureEl.getBoundingClientRect().left, words=$(slim?'scenestrip':'scenehead').getBoundingClientRect(), tools=$('scenetools').getBoundingClientRect(), beside=slim||width>=700;
  return {w:width*units, x0:(beside?words.right-left+24:12)*units, x1:(beside?tools.left-left-20:width-12)*units};
}
/* The new piece flies from the picked option up into the picture. Resolves when it lands; null when there is nothing to fly. */
function flyIn(from){
  const piece=pictureEl.querySelector('.piece.fresh'), shape=piece&&piece.querySelector('.star')||piece;
  if(piece) piece.classList.remove('fresh'); // its entrance starts small: measure it at full size
  const to=shape&&shape.getBoundingClientRect?shape.getBoundingClientRect():null; // a star flies without its line
  if(!to||!to.width) return null;
  const start=from.getBoundingClientRect(), under=sceneEl.getBoundingClientRect().bottom+80, box=shape.getBBox(), mine=flyer=document.createElementNS('http://www.w3.org/2000/svg','svg');
  flyer.setAttribute('class','flying'); flyer.setAttribute('aria-hidden','true'); flyer.setAttribute('viewBox',`${box.x} ${box.y} ${box.width} ${box.height}`); flyer.innerHTML=shape===piece?piece.innerHTML:shape.outerHTML;
  Object.assign(flyer.style,{left:to.left+'px', top:to.top+'px', width:to.width+'px', height:to.height+'px'});
  piece.style.visibility='hidden'; document.body.appendChild(flyer);
  const middleX=to.left+to.width/2, middleY=to.top+to.height/2, dx=start.right-50-middleX, dy=Math.min(Math.max(start.bottom,under),window.innerHeight-20)-middleY, large=Math.max(1.2,58/Math.max(to.width,to.height));
  flyer.animate([
    {transform:`translate(${dx}px,${dy}px) scale(${large*.3})`, opacity:0},
    {transform:`translate(${dx}px,${dy-34}px) scale(${large})`, opacity:1, offset:.24, easing:'cubic-bezier(.45,0,.3,1)'},
    {transform:'none', opacity:1}
  ], {duration:FLIGHT_MS, fill:'both'});
  return new Promise(done=>setTimeout(()=>{
    if(flyer!==mine){ done(); return; } // the band was drawn again on the way: the piece already stands there
    flyer.remove(); flyer=null; piece.style.visibility='';
    const ring=document.createElement('span'); ring.className='ring'; ring.style.left=middleX+'px'; ring.style.top=middleY+'px'; document.body.appendChild(ring); setTimeout(()=>ring.remove(),650);
    const count=$('scenecount'); count.classList.remove('bump'); void count.offsetWidth; count.classList.add('bump');
    done();
  }, FLIGHT_MS));
}
function paintRound(){
  paintScene();
  const given=ALLQ.filter(done1), count=given.length;
  $('round').hidden = count===0||idx>TOTAL;
  const newest=given.sort((a,b)=>(answers[b.id].at||'').localeCompare(answers[a.id].at||''));
  const key=JSON.stringify(newest.map(q=>[q.id, choiceName(q)]));
  if(key!==receiptKey){ const line=q=>`<li><span>${esc(receiptName(q))}</span><b>${esc(choiceName(q))}</b></li>`, older=newest.slice(RECEIPT_SHOWN);
    $('receipt').innerHTML = `<ul${answersSeen!==null&&count>answersSeen?' class="grew"':''}>${newest.slice(0,RECEIPT_SHOWN).map(line).join('')}</ul>${older.length?`<details><summary>${older.length} more</summary><ul>${older.map(line).join('')}</ul></details>`:''}`; }
  answersSeen=count; receiptKey=key;
}
const choiceName = q => (optOf(q, answers[q.id])||{}).name||'';
const partSuffix = pi => pi?` (part ${pi+1})`:'';
/* A question with parts gives one line per part. */
const receiptName = q => { const [,,pi,c]=rows().find(([x])=>x===q); return c.short+partSuffix(pi); };

/* ---------- the ending ---------- */
/* Pure. At most three true, kind facts. Time and "one go" only when every answer was given and timed in this
   browser; nothing here ever says that something is slow, late or missing. */
function endingFacts(f){
  const complete=f.done===f.total, spent=Math.max(1,Math.round(f.ms/60000)), out=[];
  if(complete&&f.timed&&!f.unsure&&f.ms>0&&(f.ms<60000||spent<f.estimate)) out.push(`Done in ${f.ms<60000?'under a minute':'about '+plural(spent,'minute')}. We had guessed ${plural(f.estimate,'minute')}.`);
  if(f.notes) out.push(`You wrote ${plural(f.notes,'note')} in your own words.`);
  if(f.own) out.push(`On ${plural(f.own,'question')} you saw it differently from us. That is why we asked you.`);
  if(complete&&f.timed&&!f.away&&f.total>1) out.push('All in one go, from the first question to the last.');
  if(f.talk) out.push(`You marked ${plural(f.talk,'question')} to talk through, so nobody has to guess.`);
  if(!out.length&&f.done) out.push(f.done===1?'One open question now has an answer.':`${f.done} open questions now have an answer.`);
  if(!out.length&&f.started) out.push('You have made a start, and every answer helps.');
  return out.slice(0,3);
}
function endingInput(){
  const mine=ALLQ.filter(q=>answers[q.id]&&(clock.ids.includes(q.id)||(meId&&answers[q.id].by===meId)));
  const picked=mine.map(q=>optOf(q, answers[q.id])).filter(Boolean);
  return {done:answered(), started:picked.length>0, total:TOTAL, ms:clock.ms, estimate:minutes(TOTAL), timed:ALLQ.every(q=>clock.ids.includes(q.id)), away:clock.away, unsure:clock.unsure,
    notes:mine.filter(q=>answers[q.id].note&&clock.noted.includes(q.id)).length, own:picked.filter(o=>!o.recommended&&o.tone!=='discuss').length, talk:picked.filter(o=>o.tone==='discuss').length};
}
function endingHTML(){
  const ending=PAGE.ending||{}, facts=endingFacts(endingInput()), complete=answered()===TOTAL, thens=ALLQ.map(thenOf).filter(Boolean);
  const more=thens.length-THENS_SHOWN;
  return `${facts.length?`<ul class="kind">${facts.map((f,i)=>`<li style="--i:${i}">${esc(f)}</li>`).join('')}</ul>`:''}
  ${complete&&ending.picture?surpriseHTML(ending.picture):''}
  ${complete||thens.length?`<section class="starts" id="starts"${delivery()==='ok'?'':' hidden'}><h3>${complete?'What starts now':'What your answers so far start'}</h3>
    ${complete?`<p>${esc(ending.starts||`Your answers are with ${AUTHOR}.`)}</p>`:''}
    ${thens.length?`<ul>${thens.slice(0,THENS_SHOWN).map(t=>`<li>${esc(t)}</li>`).join('')}${more>0?`<li>and ${more} more, one for each answer below</li>`:''}</ul>`:''}
    <p><b>${esc(hearBackText(complete?(ending.hearBack||{}).by:'', localDay(new Date()), AUTHOR))}</b></p></section>`:''}`;
}
const THENS_SHOWN = 6;
/* Nothing "starts now" until the store holds every answer as it is on this screen. `stored` keeps the time stamp of
   the version the store is known to hold; an answer that was refused before a reload is only in this browser. */
const stored={}; let storeRead=false;
function delivery(){
  if(broken.size) return 'failed';
  if(ALLQ.every(q=>!answers[q.id]||stored[q.id]===answers[q.id].at)) return 'ok';
  return !storeRead||Object.values(writing).some(Boolean) ? 'checking' : 'failed';
}
function paintEndingNote(){ const s=$('starts'), l=$('sumlead'); if(s) s.hidden=delivery()!=='ok'; if(l) l.textContent=summaryLead(); }
function summaryLead(){
  const state=delivery();
  if(state==='failed') return `Not every answer has reached ${AUTHOR}. Copy them below and send them in Slack or email.`;
  if(state==='checking') return 'One moment, saving your answers.';
  return answered()===TOTAL ? PAGE.thanks||'Everything is saved on this page.' : 'Everything picked so far is already saved. Tap “answer” on a row to add one whenever it suits you.';
}
function rows(){ return Q.flatMap((c,k)=>parts(c).map((q,pi)=>[q,k,pi,c])); }
function summaryHTML(){
  const done=answered();
  return `
  <div class="eyebrow"><span class="tick">Summary</span><span>·</span><span id="who">${done===TOTAL?`${done} of ${TOTAL} answered`:'Your answers so far'}</span></div>
  <h1>${done===TOTAL?`<span class="donecheck" aria-hidden="true"><svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="10"/><path d="M7 12.5l3.2 3.2L17 9"/></svg></span>All ${TOTAL} answered. Thank you.`:done?`${plural(done,'answer')} in. Thank you.`:'Your questions are here whenever it suits you.'}</h1>
  <p class="lead" id="sumlead" aria-live="polite">${esc(summaryLead())}</p>
  ${endingHTML()}
  ${Q.some(anyDone)?`<div class="pictures">${GROUPS.map(finishedPictureHTML).join('')}</div>`:''}
  <div class="sum${done===TOTAL?' all':''}">
    <div><h3>Your answers</h3><table>${rows().map(([q,k,pi,c],ri)=>{ const a=answers[q.id]||{}; const o=optOf(q,a);
      return `<tr style="--i:${Math.min(ri,14)}"><td>${c.tickets.length?c.tickets.map(t=>`<span class="tid">${esc(t.label||t.id)}</span>`).join(', '):esc(c.short)}${partSuffix(pi)}</td><td>${esc(q.question)}${a.picks&&a.picks.length?`<span class="note">${esc(a.picks.join(', '))}</span>`:''}${a.note?`<span class="note">Note: ${esc(a.note)}</span>`:''}</td><td>${o?`<span class="pill ${esc(o.tone)}">${esc(o.name)}</span>`:`<button class="jump" data-go="${k+1}">answer</button>`}</td></tr>`;}).join('')}</table></div>
    <div><h3>All my answers, as text</h3><textarea class="copybox" id="copybox" readonly>${esc(answersText())}</textarea></div>
  </div>
  <div class="nav">
    <button class="btn ghost" data-go="${TOTAL}">← Back</button>
    <span style="display:flex;gap:8px;flex-wrap:wrap;justify-content:flex-end"><button class="btn" data-go="0">Overview</button><button class="btn primary" data-copyall>Copy all my answers</button></span>
  </div>`;
}
/* Plain text, one line per question (and part), ready to paste in Slack or email. */
function answersText(){
  const flat=s=>String(s||'').replace(/\s+/g,' ').trim();
  const lines=[`${PAGE.title}: my answers (${answered()} of ${TOTAL} answered, ${new Date().toLocaleString()})`];
  rows().forEach(([q,k,pi,c])=>{const a=answers[q.id]||{}; const o=optOf(q,a); const t=c.tickets.map(x=>x.id).join(', ');
    lines.push(`${k+1}${pi?String.fromCharCode(97+pi):''}. ${flat(c.short)}${pi?` (part ${pi+1})`:''}${t?` [${t}]`:''}: ${o?flat(o.name):'not answered'}${a.picks&&a.picks.length?'. Ticked: '+a.picks.map(flat).join(', '):''}${a.note?'. Note: '+flat(a.note):''}`);});
  lines.push(`Page: ${PAGE.slug}`);
  return lines.join('\n');
}
async function fillSummary(el){
  if(!user) return;
  const ids=[...new Set(Object.values(answers).map(a=>a.by).filter(Boolean))];
  if(!ids.length) return;
  try{ const ps=await user.profiles(ids); const names=ids.map(i=>ps[i]&&ps[i].name).filter(Boolean);
    const who=el.querySelector('#who'); if(who&&names.length) who.textContent += ' · by '+names.join(', '); }catch(e){}
}
/* Numbers count up from 0 to the number already in the text ("$1,250", "38%", "12 of 40"): the
   text is right without JS and under reduced motion; only the first number in it moves. */
function countUp(el){
  if(reduced()) return;
  [...el.querySelectorAll('.cu')].slice(0,16).forEach((n,i)=>{
    const txt=n.textContent, m=/-?\d[\d,]*(\.\d+)?/.exec(txt); if(!m) return;
    const target=parseFloat(m[0].replace(/,/g,'')), dec=(m[1]||'').length-(m[1]?1:0), commas=m[0].includes(',');
    if(!isFinite(target)||target===0) return;
    const fmt=v=>{ const s=v.toFixed(dec); return commas?Number(s).toLocaleString('en-US',{minimumFractionDigits:dec,maximumFractionDigits:dec}):s; };
    const show=v=>{ n.textContent=txt.slice(0,m.index)+fmt(v)+txt.slice(m.index+m[0].length); };
    const t0=performance.now()+200+i*120, dur=800; show(0);
    const step=now=>{ if(!n.isConnected){ return; } const p=Math.min(1,Math.max(0,(now-t0)/dur)); show(p<1?target*(1-Math.pow(1-p,3)):target); if(p<1) requestAnimationFrame(step); else n.textContent=txt; };
    requestAnimationFrame(step);
  });
}

/* ---------- motion: celebrations and milestones (all off under reduced motion) ---------- */
function reduced(){ try{ const d=document.documentElement; return (d&&d.dataset&&d.dataset.motion==='reduce') || matchMedia('(prefers-reduced-motion: reduce)').matches; }catch(e){ return true; } }
/* Pure. Only a reader's own pick reaches this: answers restored from storage or the db never do. */
function celebrateKind(wasDone, nowDone, doneCount, total){ return wasDone||!nowDone ? null : doneCount>=total ? 'final' : 'card'; }
/* Pure. 'half' when a pick takes the count across half (4+ cards), 'done' at the last one. */
function milestoneAt(before, after, total){
  if(!(after>before) || total<1) return null;
  if(after>=total) return before<total ? 'done' : null;
  const half=Math.ceil(total/2);
  return total>=4 && before<half && after>=half ? 'half' : null;
}
function milestoneText(kind, n, total){ return kind==='done' ? `${n} of ${total}, all done` : `${n} of ${total}, ${n*2===total?'halfway there':'past halfway'}`; }
const celebrations=[], seenMs=new Set();
let msT;
/* small: the sound of a pick that finishes nothing. */
function afterPick(wasDone, before, card, from, small, name, then){
  const after=answered(), kind=celebrateKind(wasDone, isDone(card), after, TOTAL), ms=milestoneAt(before, after, TOTAL), newMs=ms&&!seenMs.has(ms), news=newMs?milestoneText(ms, after, TOTAL):`${after} of ${TOTAL} answered`;
  const sound=kind==='final' ? 'final' : ms==='half'&&newMs ? 'half' : kind ? 'decided' : small;
  /* The one announcement of an answer: the count with a new piece, else the picked option's name; then what happens now, if the option says so. */
  $('scenesay').textContent=(small==='piece'?`${news}. ${PICTURES[groupNow().kind].piece.replace(/^a/,'A')} was added to the picture. `:`${name}. `)+(then?`Then: ${then}`:'');
  /* With a flight the tap sounds now and the answer's sound comes with the landing, unless the reader moved on. */
  if(landing){ const at=idx; playSound('pick'); landing.then(()=>{ if(idx===at) playSound(sound); }); landing=null; } else playSound(sound);
  if(kind){ celebrations.push(kind);
    if(!reduced()){ const W=window.innerWidth||800, H=window.innerHeight||600, shells=kind==='final'?shellPlan(SHELLS, W, H, Math.random):[];
      confetti(kind==='final'?220:70, kind==='final'?null:from, shells); } }
  if(newMs){ seenMs.add(ms); const b=$('milestone'); if(b){ b.textContent=news; b.className='milestone show '+ms; clearTimeout(msT); msT=setTimeout(()=>{ b.className='milestone'; }, ms==='done'?3200:2400); } }
}
/* Pure. The last card's fireworks: n shells, launched one after another across the middle of the screen.
   at = launch delay (ms), rise = flight time (ms); each bursts at (x, y) after at+rise. Sound uses the same plan. */
const SHELLS=6;
function shellPlan(n, W, H, rnd){
  const out=[]; for(let i=0;i<n;i++){ const lane=(i+0.5)/n;
    out.push({at:i*260+Math.round(rnd()*80), rise:620+Math.round(rnd()*260), x:Math.round(W*(0.12+0.76*((lane+rnd()*0.16)%1))), y:Math.round(H*(0.14+0.26*rnd())), c:i}); }
  return out;
}
/* Canvas confetti and fireworks: one fixed canvas, pointer-events none, stops itself
   (about 1.5 s for a card; about 3.5 s for the last one: a two-sided confetti burst plus the shells). */
let cv=null, bits=[], raf=0;
function confetti(n, from, shells){
  if(!document.body || typeof window.innerWidth!=='number') return;
  if(!cv){ cv=document.createElement('canvas'); cv.className='confetti'; cv.setAttribute('aria-hidden','true'); document.body.appendChild(cv); }
  const g=cv.getContext&&cv.getContext('2d'); if(!g) return;
  const W=window.innerWidth, H=window.innerHeight, dpr=Math.min(2,window.devicePixelRatio||1);
  if(cv.width!==Math.round(W*dpr)||cv.height!==Math.round(H*dpr)){ cv.width=Math.round(W*dpr); cv.height=Math.round(H*dpr); }
  g.setTransform(dpr,0,0,dpr,0,0);
  const cs=getComputedStyle(document.documentElement), cols=['--yes','--accent','--discuss','--no'].map(v=>cs.getPropertyValue(v).trim()||'#1D5C8A');
  const r=from&&from.getBoundingClientRect?from.getBoundingClientRect():null, now=performance.now(), L=Math.max(W*0.08,W/2-440), R=Math.min(W*0.92,W/2+440);
  for(let i=0;i<n;i++){
    const big=!r, a=big?Math.PI*(1.15+0.7*Math.random()):Math.PI*(1.05+0.9*Math.random()), sp=big?10+Math.random()*10:6+Math.random()*7;
    const x=big?(i%2?L:R):r.right-24, y=big?H*0.95:r.top+20;
    bits.push({x, y, vx:Math.cos(a)*sp*(big&&i%2?-1:1), vy:Math.sin(a)*sp, w:8+Math.random()*8, h:5+Math.random()*5, rot:Math.random()*6, vr:(Math.random()-.5)*.4, c:cols[i%cols.length], t0:now, life:big?2200:1500});
  }
  (shells||[]).forEach(s=>bits.push({rocket:true, x:s.x, y0:H+8, y:H+8, ty:s.y, c:cols[s.c%cols.length], t0:now+s.at, life:s.rise}));
  if(!raf){ let last=now; const tick=t=>{ const dt=Math.min(2.5,(t-last)/16.7); last=t; g.clearRect(0,0,W,H);
      const keep=[]; bits.forEach(b=>{ const age=t-b.t0; if(age<0){ keep.push(b); return; }
        if(age>=b.life){ if(b.rocket) burst(b, t, keep); return; } keep.push(b);
        if(b.rocket){ const k=age/b.life, e=1-Math.pow(1-k,2.2); b.y=b.y0+(b.ty-b.y0)*e;
          g.globalAlpha=1; g.strokeStyle=b.c; g.lineWidth=2.5; g.beginPath(); g.moveTo(b.x,b.y); g.lineTo(b.x,Math.min(b.y0,b.y+34)); g.stroke();
          g.fillStyle=b.c; g.beginPath(); g.arc(b.x,b.y,3.5,0,7); g.fill(); return; }
        if(b.spark){ b.vy+=0.07*dt; b.vx*=Math.pow(0.965,dt); b.vy*=Math.pow(0.965,dt); b.x+=b.vx*dt; b.y+=b.vy*dt;
          g.globalAlpha=Math.max(0,1-Math.pow(age/b.life,2)); g.fillStyle=b.c; g.beginPath(); g.arc(b.x,b.y,b.s,0,7); g.fill(); return; }
        b.vy+=0.32*dt; b.vx*=Math.pow(0.985,dt); b.x+=b.vx*dt; b.y+=b.vy*dt; b.rot+=b.vr*dt;
        g.globalAlpha=Math.max(0,1-Math.pow(age/b.life,3)); g.save(); g.translate(b.x,b.y); g.rotate(b.rot); g.fillStyle=b.c; g.fillRect(-b.w/2,-b.h/2,b.w,b.h); g.restore(); });
      bits=keep; g.globalAlpha=1;
      if(bits.length) raf=requestAnimationFrame(tick); else { raf=0; g.clearRect(0,0,W,H); } };
    raf=requestAnimationFrame(tick); }
}
/* A rocket reached its height: a ring of 80 sparks in its colour, with a few white glints. */
function burst(b, t, into){
  const n=80, pow=5.5+Math.random()*2.5;
  for(let i=0;i<n;i++){ const a=(i/n)*Math.PI*2+Math.random()*0.08, sp=pow*(0.55+0.45*Math.random());
    into.push({spark:true, x:b.x, y:b.ty, vx:Math.cos(a)*sp, vy:Math.sin(a)*sp, s:i%9===0?2.6:2, c:i%9===0?'#fff':b.c, t0:t, life:1300+Math.random()*500}); }
}

/* ---------- sound: the engine and its sets are in sounds.mjs ----------
   Only after the reader's own tap, never in a hidden tab or under reduced motion, one event at a time, and a mute
   button in the top bar that this browser remembers. */
const SND='qw-sound-v1', sounds=[], heard=new Set(), player=soundPlayer(DATA.sounds);
let muted=false; try{ muted=localStorage.getItem(SND)==='off'; }catch(e){}
if(!muted && !reduced()) player.load();
document.addEventListener('visibilitychange',()=>{ if(document.hidden) player.stop(); });
function playSound(...events){
  if(muted || reduced() || document.hidden) return; sounds.push(...events);
  try{ player.play(events, ALLQ.filter(done1).length/ALLQ.length); }catch(e){ console.warn('sound', e); }
}
/* True the first time only: some sounds would tire on a second hearing. */
function firstTime(id){ if(heard.has(id)) return false; heard.add(id); return true; }
function stepSound(n, dir){
  const end=n===TOTAL+1, complete=answered()===TOTAL;
  if(end && complete && firstTime('ending')) playSound(...((PAGE.ending||{}).picture?['reveal']:[]), 'music', 'compliment');
  else if(end && !complete && endingFacts(endingInput()).length && firstTime('praise')) playSound('compliment');
  else playSound(dir<0 ? 'back' : n===TOTAL && TOTAL>1 && !isDone(Q[n-1]) && firstTime('last') ? 'last' : 'next');
}
function paintSound(){ const b=$('snd'); if(!b) return; b.classList.toggle('muted', muted); b.setAttribute('aria-pressed', String(!muted));
  b.setAttribute('aria-label', muted?'Sound off. Turn sound on':'Sound on. Mute'); b.title=muted?'Sound off':'Sound on'; }
function toggleSound(){ muted=!muted; try{ localStorage.setItem(SND, muted?'off':'on'); }catch(e){} paintSound(); toast(muted?'Sound off':'Sound on'); if(muted) player.stop(); else playSound('pick'); }
{ const b=$('snd'); if(b){ paintSound(); b.addEventListener('click', toggleSound); } }

/* ---------- interaction ---------- */
function wire(el){
  el.querySelectorAll('[data-go]').forEach(b=>{ b.addEventListener('click',()=>go(+b.dataset.go));
    if(b.tagName==='LI') b.addEventListener('keydown',e=>{ if(e.key==='Enter'||e.key===' '){ e.preventDefault(); go(+b.dataset.go);} }); });
  el.querySelectorAll('.opt').forEach(b=>b.addEventListener('click',()=>pick(+b.dataset.opt,+b.dataset.p)));
  el.querySelectorAll('[data-note]').forEach(note=>note.addEventListener('input',()=>noteTyped(note,+note.dataset.p)));
  el.querySelectorAll('.part').forEach(pe=>{ const p=+pe.dataset.part;
    pe.querySelectorAll('[data-pick]').forEach(c=>c.addEventListener('change',()=>picksChanged(pe,p,+c.dataset.pick,c.checked))); });
  const nx=el.querySelector('#next'); if(nx) nx.addEventListener('click',next);
  const ur=el.querySelector('#urgent'); if(ur) ur.addEventListener('click',()=>{ mode='urgent'; go(Q.findIndex(q=>q.urgent&&!isDone(q))+1); });
}
/* A note is saved 600 ms after the last key. It belongs to the question it was typed under, so leaving the card or
   the page saves it first. */
let noteTimer=0; const drafts=new Map();
function noteTyped(note,p){ const q=partQ(p); drafts.set(q.id,()=>saveNote(note.value.trim(),q,p)); clearTimeout(noteTimer); noteTimer=setTimeout(()=>{ flushNotes(); if(note.value.trim() && firstTime('note '+q.id)) playSound('note'); },600); }
function flushNotes(){ clearTimeout(noteTimer); const due=[...drafts.values()]; drafts.clear(); due.forEach(f=>f()); }
function go(n){ if(n<0||n>TOTAL+1) return; const dir=n<idx?-1:1; tick(); flushNotes(); idx=n; render(dir); stepSound(n, dir); }
function next(){
  const q=Q[idx-1];
  if(q && anyDone(q) && !isDone(q)){
    const p=parts(q).findIndex(x=>!done1(x)), t=stage.querySelector(`.screen:not(.leaving) .part[data-part="${p}"]`);
    if(t) t.scrollIntoView({behavior:'smooth',block:'start'}); toast('Part '+(p+1)+' still needs an answer'); return;
  }
  if(mode==='urgent'){ const u=Q.findIndex((x,i)=>x.urgent&&!isDone(x)&&i!==idx-1); if(u>=0){ go(u+1); return; } mode=''; toast('Urgent ones done'); }
  go(idx+1);
}
function base(q,p){ const c=Q.find(x=>parts(x).includes(q));
  return {v:1, page:PAGE.slug, qid:q.id, card:c.id, part:p, section:c.section, tickets:c.tickets.map(t=>t.id).join(', '), question:q.question, optionId:'', choice:'', label:'', picks:[], note:'', by:'', at:''}; }
function partQ(p){ const c=Q[idx-1]; return c ? parts(c)[p||0] : null; }
function partEl(p){ const scr=stage.querySelector('.screen:not(.leaving)'); return scr && (scr.querySelector(`.part[data-part="${p}"]`)||scr); }
function refreshNext(){ const q=Q[idx-1], nx=stage.querySelector('.screen:not(.leaving) #next'); if(q&&nx){ nx.textContent=nextLabel(q); nx.classList.toggle('primary',isDone(q)); } }
function markSel(el,i){ el.querySelectorAll('.opt').forEach((b,j)=>{const on=j===i; b.classList.toggle('sel',on); b.setAttribute('aria-checked',on);}); }
function setPickMsg(el,i,q){ const d=el.querySelector(`.extra [data-for="${i}"] .pickmsg`); if(!d) return; const o=q.options[i], n=el.querySelectorAll(`[data-pick="${i}"]:checked`).length, short=pending[q.id]===i&&n<o.picks.min;
  d.classList.toggle('warn',short); d.textContent= short?`Tick at least ${o.picks.min} to save this answer.`:(o.picks.hint||''); }
/* ticked: the pick came from a tick box. */
function pick(i,p,ticked){
  p=p||0; const q=partQ(p); if(!q) return; const o=q.options[i]; if(!o) return; const el=partEl(p);
  const card=Q[idx-1], wasDone=isDone(card), before=answered(), partWasDone=done1(q), small=ticked?'tick':'pick';
  markSel(el,i);
  el.querySelectorAll('.extra [data-for]').forEach(d=>{ const k=+d.dataset.for; d.hidden = !(k===i || (q.options[k].picks||{}).always); });
  el.querySelectorAll('[data-pick]').forEach(c=>{ if(+c.dataset.pick!==i) c.checked=false; });
  el.querySelectorAll('.units details').forEach(countGroup);
  const prev=answers[q.id]||{};
  const keep = o.picks ? [...el.querySelectorAll(`[data-pick="${i}"]:checked`)].map(c=>c.value) : [];
  if(o.picks && keep.length<o.picks.min){ pending[q.id]=i; setPickMsg(el,i,q); if(prev.optionId) unpick(q,p,true); refreshNext(); playSound(small); return; }
  delete pending[q.id];
  answers[q.id]=Object.assign(base(q,p), {optionId:o.id, choice:o.tone, label:o.name, picks:keep, note:prev.note||'', by:meId||prev.by||'', at:new Date().toISOString()});
  if(!clock.ids.includes(q.id)) clock.ids.push(q.id);
  tick();
  if(o.picks) setPickMsg(el,i,q);
  const btn=el.querySelectorAll('.opt')[i];
  paintDecision(el,q); persistLocal(); pickedOption=btn; paintProgress(); pickedOption=null; refreshNext(); save(q.id);
  if(btn && !reduced()){ btn.classList.remove('just'); void btn.offsetWidth; btn.classList.add('just'); setTimeout(()=>btn.classList.remove('just'),600); }
  afterPick(wasDone, before, card, btn, partWasDone?small:'piece', o.name, thenOf(q));
}
function countGroup(d){ const n=d.querySelectorAll('[data-pick]:checked').length, t=d.querySelectorAll('[data-pick]').length, cnt=d.querySelector('.cnt'); if(cnt){ cnt.textContent=(n?n+' on · ':'')+t; cnt.classList.toggle('on',!!n); } }
function picksChanged(pe,p,i,ticked){
  const q=partQ(p); if(!q) return; const o=q.options[i];
  pe.querySelectorAll('.units details').forEach(countGroup);
  const on=[...pe.querySelectorAll(`[data-pick="${i}"]:checked`)].map(c=>c.value), a=answers[q.id]||{};
  const mine = a.optionId===o.id || pending[q.id]===i;
  if(!mine){ if(on.length) pick(i,p,true); return; }
  if(pending[q.id]===i && on.length>=o.picks.min){ pick(i,p,true); return; }
  playSound(ticked?'tick':'untick');
  if(on.length<o.picks.min){
    if(o.picks.always && !on.length){ delete pending[q.id]; markSel(pe,-1); unpick(q,p,false); setPickMsg(pe,i,q); return; }
    pending[q.id]=i; setPickMsg(pe,i,q); if(a.optionId) unpick(q,p,true); refreshNext(); return;
  }
  a.picks=on; a.at=new Date().toISOString(); a.by=meId||a.by||''; answers[q.id]=a; persistLocal(); save(q.id); setPickMsg(pe,i,q);
}
async function unpick(q,p,keepSel){
  if(!keepSel){ const el=partEl(p); if(el) markSel(el,-1); }
  const note=(answers[q.id]||{}).note;
  delete answers[q.id]; paintDecision(partEl(p),q); persistLocal(); paintProgress(); refreshNext();
  while(writing[q.id]) await new Promise(r=>setTimeout(r,100));
  queued[q.id]=false;
  if(!db) return;
  try{ if(!answers[q.id]) await db.doc('answers/'+q.id).delete(); setSave('ok','Saved '+new Date().toLocaleTimeString([], {hour:'2-digit',minute:'2-digit'})); }catch(e){ console.warn('unpick delete failed', e); }
  if(note) saveNote(note,q,p,true);
}
function saveNote(val,q,p,kept){ const a=answers[q.id]||base(q,p); if(a.note===val) return; a.note=val; if(!kept&&!clock.noted.includes(q.id)) clock.noted.push(q.id); a.at=new Date().toISOString(); a.by=meId||a.by||''; answers[q.id]=a; persistLocal(); save(q.id); }
const writing={}, queued={};
async function save(qid){
  if(!db){ fail(broken.size?[...broken][0]:'nodb'); return; }
  if(writing[qid]){ queued[qid]=true; return; }
  writing[qid]=true; setSave('busy','Saving…');
  try{ const r=Object.assign({},answers[qid]); delete r.synced; await db.doc('answers/'+qid).set(r); stored[qid]=r.at; heal('write','slow'); if(!broken.size) setSave('ok','Saved '+new Date().toLocaleTimeString([], {hour:'2-digit',minute:'2-digit'})); }
  catch(e){ console.warn('save failed', e); fail(canWrite===false ? 'perm' : saveFailReason(e, canWrite)); }
  writing[qid]=false; paintEndingNote(); if(queued[qid]){ queued[qid]=false; if(answers[qid]) save(qid); }
}
async function copyAnswers(){
  const txt=answersText(); const box=$('copybox'); if(box) box.value=txt;
  try{ await navigator.clipboard.writeText(txt); toast('Copied. Paste it to '+AUTHOR+'.'); }
  catch(e){ if(box){box.focus();box.select();toast('Select the text and copy it');} else { idx=TOTAL+1; render(1); const b2=$('copybox'); if(b2){ b2.focus(); b2.select(); } toast('Select the text in the box and copy it'); } }
}
document.addEventListener('click',e=>{ const b=e.target&&e.target.closest&&e.target.closest('[data-copyall]'); if(b){ e.preventDefault(); copyAnswers(); } });
document.addEventListener('keydown',e=>{
  if(e.target.matches('input,textarea')) return;
  if(e.key==='ArrowRight'||e.key==='Enter'&&!e.target.matches('button,a,li')){ if(idx>=1&&idx<=TOTAL) next(); else go(idx+1); }
  else if(e.key==='ArrowLeft'){ go(idx-1); }
  else if(e.key==='Escape'){ go(0); }
  else if(/^[1-9]$/.test(e.key) && idx>=1 && idx<=TOTAL){ pick(+e.key-1,0); }
});

/* ---------- the opened record ----------
   One document per reader in `visits`, a store of its own, so it never counts as an answer. It tells the author
   when this reader first and last opened the page and the furthest question they reached. A reader who may not
   write gets no record and no message. */
const VISIT_DELAY_MS = 1200;
let openedAt = new Date().toISOString(), furthest = 0, ownerCheck = Promise.resolve(false), recorded = false, visitTimer = 0, visitBusy = false;
function noteVisit(){
  if(idx<=TOTAL) furthest=Math.max(furthest,idx);
  if(!db||!meId||canWrite===false) return;
  const line=$('visitline'); if(line){ line.textContent=`So ${AUTHOR} knows where you are, this page notes when you first and last opened it and the furthest question you reached.`; line.hidden=false; }
  if(!visitTimer) visitTimer=setTimeout(writeVisit, recorded||visitBusy?VISIT_DELAY_MS:0);
}
function flushVisit(){ if(visitTimer) writeVisit(); }
async function writeVisit(){
  clearTimeout(visitTimer); visitTimer=0;
  if(visitBusy){ noteVisit(); return; }
  visitBusy=true;
  try{
    const ref=db.doc('visits/'+meId);
    const s=await ref.get(); /* every time: another tab of this reader may have written since */
    if(!s.exists&&s.metadata.fromCache) throw new Error('not known yet if this reader has a record');
    const old=s.exists?s.data():{firstOpened:openedAt, lastOpened:'', lastCardNumber:0}, reached=Math.max(old.lastCardNumber, furthest);
    const opened=openedAt>old.lastOpened?openedAt:old.lastOpened;
    const now={v:1, page:PAGE.slug, by:meId, owner:await ownerCheck, firstOpened:old.firstOpened<openedAt?old.firstOpened:openedAt, lastOpened:opened, lastCard:reached?Q[reached-1].id:'', lastCardNumber:reached, cards:TOTAL};
    if(!s.exists||old.firstOpened!==now.firstOpened||old.lastOpened!==opened||old.lastCardNumber!==reached) await ref.set(now);
    recorded=true;
  }catch(e){ /* silent on purpose: the reader's answers don't depend on this record */ }
  visitBusy=false;
  if(document.hidden) flushVisit(); /* the page may be closing: don't leave a later card to the timer */
}

/* ---------- storage: artifact db ---------- */
async function boot(){
  document.title = PAGE.title;
  if(datesEl) sceneEl.after(datesEl);
  window.addEventListener&&window.addEventListener('scroll',paintScene,{passive:true}); window.addEventListener&&window.addEventListener('resize',paintScene,{passive:true});
  try{ if(/reduce-motion/.test(location.hash)) document.documentElement.dataset.motion='reduce'; }catch(e){}
  watchClock();
  render(1);
  try{
    const [d,u]=await Promise.all([claude.use('db'), claude.use('user')]);
    db=d; user=u;
    if(u){ try{ meId=await u.id(); }catch(e){} try{ const c=await u.can('data.write'); canWrite=(c===true||c===false)?c:null; if(canWrite===false) fail('perm',1); }catch(e){} ownerCheck=Promise.resolve().then(()=>u.isOwner()).then(Boolean, ()=>false); }
    if(!db){ fail('nodb',1); return; }
    noteVisit();
    const timer=setTimeout(()=>{ if(!storeRead) fail('slow',1); },10000);
    db.collection('answers').onSnapshot(snap=>{
      let changed=false;
      if(!snap.metadata.fromCache){ clearTimeout(timer); if(!storeRead) heal('slow','listener'); storeRead=true; } /* a cached copy says nothing about the store */
      snap.docs.forEach(d=>{ const r=d.data(); if(!r||!r.qid) return; const cur=answers[r.qid];
        if(!snap.metadata.fromCache) stored[r.qid]=r.at;
        if(!cur || (r.at||'')>(cur.at||'')){ answers[r.qid]=r; changed=true; ['ids','noted'].forEach(k=>{ clock[k]=clock[k].filter(id=>id!==r.qid); }); /* given elsewhere: not timed here */ } });
      const ids=new Set(snap.docs.map(d=>d.id));
      if(!snap.metadata.fromCache) Object.keys(answers).forEach(k=>{ if(!ids.has(k) && answers[k].synced){ delete answers[k]; changed=true; } });
      snap.docs.forEach(d=>{ const r=answers[d.id]; if(r) r.synced=true; });
      paintEndingNote();
      if(changed){ persistLocal(); paintProgress(); const el=stage.querySelector('.screen:not(.leaving)');
        const busy=document.activeElement&&document.activeElement.matches('textarea,input');
        if(!busy){ if(idx>TOTAL||idx===0) render(1); else if(el){ const y=window.scrollY; el.innerHTML=questionHTML(Q[idx-1]); el.classList.add('ready'); wire(el); window.scrollTo(0,y);} } }
      if(!snap.metadata.fromCache && !broken.size) setSave('ok', Object.keys(answers).length? 'Saved to this page' : 'Ready to save');
    }, err=>{ clearTimeout(timer); console.warn('db listener', err); fail('listener',1); });
  }catch(e){ console.warn('boot', e); fail('nodb',1); }
}
if(globalThis.__QW_TEST__) globalThis.__QW_TEST__.api={endingFacts, hearBackText, endingHTML, answersText, blockHTML, cellHTML, summaryHTML, celebrateKind, shellPlan, saveFailReason, sounds, toggleSound, muted:()=>muted, milestoneAt, milestoneText, celebrations, milestone:()=>{ const b=$('milestone'); return b?b.textContent:''; }, broken, pick:(i,p)=>pick(i,p), go:n=>go(n), noteTyped, state:()=>({idx, answers})};
boot();
})();
