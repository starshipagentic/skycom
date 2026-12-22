'use strict';
const $=id=>document.getElementById(id), el=(tag,text,cls)=>{let n=document.createElement(tag);if(text!==undefined)n.textContent=text;if(cls)n.className=cls;return n}, svg=(tag,attrs)=>{let n=document.createElementNS('http://www.w3.org/2000/svg',tag);for(let[k,v]of Object.entries(attrs))n.setAttribute(k,v);return n};
let data=null,request=0;let params=new URLSearchParams(location.search);let selected=params.get('model');let aspect=params.get('aspect')||'all', areas=params.get('areas')?.split(',')||null,weights=(params.get('weights')||'1,1,1').split(',').map(Number);
const pct=n=>n.toFixed(1),short=n=>n.replace('gemma-4-E4B-it-Q4_K_M','Gemma E4B · stock Q4').replace('Winnow-12B-Q8_0','Winnow 12B · Q8'), labels=['Profiles','Gmail','Settings','DevTools','Passwords','Mac auth','Login','MFA','Install'];
function query(){let p=new URLSearchParams({aspect,weights:weights.join(',')});if(areas)p.set('areas',areas.join(','));if(selected)p.set('model',selected);if($('history').checked)p.set('history','1');return p}
async function load(){const seq=++request;try{let p=query(),r=await fetch('/api/foundation?'+p);if(!r.ok)throw Error('Evidence unavailable or invalid filters');let value=await r.json();if(seq!==request)return;data=value;$('error').hidden=true;history.replaceState(null,'','/foundation?'+p);render()}catch(e){$('error').textContent=e.message+' · Previous evidence retained; no zero scores invented.';$('error').hidden=false}}
function radar(c,large=false,observed=false){let root=svg('svg',{viewBox:'0 0 360 300',role:'img','aria-label':observed?'Observed trial success by area; hollow markers mean no completed trials':'Nine-area proven score; hollow markers mean incomplete coverage'}),cx=180,cy=148,R=91;let point=(i,v)=>{let a=-Math.PI/2+i*2*Math.PI/9;return[cx+R*v/100*Math.cos(a),cy+R*v/100*Math.sin(a)]};for(let v of [25,50,75,100])root.append(svg('polygon',{points:c.areas.map((a,i)=>point(i,v).join(',')).join(' '),class:'radar-grid'}));let points=[];c.areas.forEach((a,i)=>{let[x,y]=point(i,100),chosen=observed||data.filters.areas.includes(a.id);root.append(svg('line',{x1:cx,y1:cy,x2:x,y2:y,class:'radar-grid'}));if(large){let[lx,ly]=point(i,125);let t=svg('text',{x:lx,y:ly,'text-anchor':Math.abs(lx-cx)<8?'middle':lx<cx?'end':'start',class:'radar-label'});t.textContent=labels[i];root.append(t)}if(chosen)points.push(point(i,a.score).join(','))});if(points.length>=3)root.append(svg('polygon',{points:points.join(' '),class:'radar-fill'}));c.areas.forEach((a,i)=>{let chosen=observed||data.filters.areas.includes(a.id),[x,y]=point(i,chosen?a.score:100);let dot=svg('circle',{cx:x,cy:y,r:large?3.8:5,class:!chosen?'radar-excluded':a.coverage<100?'radar-unknown':'radar-dot'});let title=svg('title',{});title.textContent=a.name+': '+pct(a.score)+(observed?'% success on completed trials':' proven points; '+pct(a.coverage)+'% measured coverage')+(!chosen?' (excluded)':'');dot.append(title);root.append(dot)});return root}
function showArea(c,a,aspect){let box=$('detail-content');box.replaceChildren(el('p',short(c.model),'eyebrow'),el('h2',a.name+' · '+aspect),el('p','Standard and challenge each require three repetitions. Untested slots earn no proven points. Evidence below is '+(c.historical?'historical authored execution; not current admission.':'an explicit Foundation cohort.')));let source=data.sources.find(s=>s.id===c.cohort);if(source)box.append(el('p','Source: '+source.label+' · cohort '+c.cohort+' · '+source.proof,'notice'));for(let task of a.tasks){let row=task.aspects[aspect],part=el('article',undefined,'task-detail');part.append(el('h3',task.name),el('p','Standard: '+task.variants.standard),el('p','Challenge: '+task.variants.challenge),el('b',pct(row.score)+' / 100 · '+row.passed+'/'+row.expected+' verified'));for(let r of row.attempts){let text=r.variant+' #'+r.trial+' · '+r.status+(r.seconds!=null?' · '+r.seconds.toFixed(2)+' s':'')+(r.evidence?' · proof '+r.evidence:'');part.append(el('div',text,'attempts'))}box.append(part)}$('detail').showModal()}
function render(){renderCurrentProgress();renderLiveLearning();renderImprovement();renderCalculator();renderRecent();if(!areas)areas=data.catalog.map(a=>a.id);$('filter-summary').textContent=' · '+areas.length+'/9 selected';document.querySelectorAll('[data-aspect]').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.aspect===aspect)));let ac=$('area-controls');ac.replaceChildren();for(let a of data.catalog){let l=el('label',undefined,'check'),i=el('input');i.type='checkbox';i.checked=areas.includes(a.id);i.onchange=()=>{if(!i.checked&&areas.length===1){i.checked=true;return}areas=i.checked?[...areas,a.id]:areas.filter(x=>x!==a.id);load()};l.append(i,document.createTextNode(a.name));ac.append(l)}
 const models=[...data.configurations].sort((a,b)=>b.score-a.score||b.coverage-a.coverage||a.model.localeCompare(b.model));if(!selected||!models.some(c=>c.id===selected))selected=models[0]?.id;let select=$('configuration');select.replaceChildren();for(let c of models){let o=el('option',(c.rank==null?(c.coverage===0?'Not measured':pct(c.score)+' proven points · unranked'):(models.filter(m=>m.rank===c.rank).length>1?'Tied ':'')+'#'+c.rank+' · '+pct(c.score)+'/100')+' · '+short(c.model)+(c.historical?' · historical':'')+' · '+c.id.slice(0,6));o.value=c.id;o.selected=c.id===selected;select.append(o)}let c=models.find(c=>c.id===selected)||data.empty;$('edition').textContent=data.edition+' · '+models.length+' configurations';$('scoring').textContent=data.scoring;$('freshness').textContent='Read at '+new Date(data.updated_at).toLocaleString()+'. Results refresh every 15 seconds.';if(!c){$('headline').textContent='—';$('scope').textContent='No compatible evidence yet. All foundation tasks remain required.';return}
 $('headline').textContent=c.coverage===0?'—':pct(c.score);$('coverage').textContent=c.coverage===0?'Not measured for this selection. No performance score or rank.':pct(c.coverage)+'% measured coverage · '+(c.rank==null?'incomplete or historical evidence; unranked':'complete Foundation evidence');$('scope').textContent=(c.historical?'Historical mapped evidence':'Foundation cohort')+' · '+c.role+' · source '+c.source+' · '+(c.recorded_at?new Date(c.recorded_at).toLocaleDateString():'date unknown')+(c.startup_seconds!=null?' · recorded model startup '+c.startup_seconds.toFixed(2)+' s':'');$('hero-radar').replaceChildren(c.coverage===0?el('p','No measurements for '+aspect+'. Run these tasks to draw a meaningful radar.','notice'):radar(c,true));$('areas').replaceChildren();for(let a of c.areas){let row=el('div',undefined,'area-row'+(areas.includes(a.id)?'':' excluded')),name=el('div',a.name,'area-name');name.append(el('small',a.tasks.length+' required tasks · inspect →'));row.append(name);for(let aspect of data.aspects){let cell=a.cells[aspect],b=el('button',undefined,'cell'+(!cell.tested?' unproven':''));b.append(el('b',cell.tested?pct(cell.score):'—'),el('small',cell.passed+'/'+cell.expected+' proven'),el('small',cell.tested?cell.tested+' tested':cell.blocked?'Blocked':cell.invalid?'Invalid proof':cell.interrupted?'Interrupted':'Untested'));b.onclick=()=>showArea(c,a,aspect);row.append(b)}$('areas').append(row)}
 $('ranking-context').textContent=aspect+' · '+areas.length+' areas · weights '+Object.values(data.filters.weights).join(':');$('ranking').replaceChildren();for(let m of models){let row=el('div',undefined,'rank'),b=el('button',short(m.model));b.append(el('small',(m.historical?'Historical · ':'')+m.role+' · '+m.id.slice(0,6)));b.onclick=()=>{selected=m.id;history.replaceState(null,'','/foundation?'+query());render();$('configuration').focus()};let score=el('div');score.append(el('strong',m.coverage===0?'—':pct(m.score)),el('small',m.coverage===0?'Not measured':pct(m.coverage)+'% coverage'));row.append(el('span',m.rank==null?'—':'#'+m.rank,'ranknum'),b,score,m.coverage===0?el('span','Not measured','bake-caption'):radar(m));$('ranking').append(row)}renderLearning(c);renderProofs(c)}
function renderLearning(c){let events=data.learning.filter(e=>e.model===c.model),areasWithEvents=new Set(events.map(e=>e.area));$('learning-summary').replaceChildren();for(let[n,t]of [[events.length,'recorded change evaluations'],['Unknown','autonomous improvement: not established'],[9-areasWithEvents.size,'areas without change-history evidence']]){let s=el('div',undefined,'stat');s.append(el('b',String(n)),el('small',t));$('learning-summary').append(s)}$('learning-areas').replaceChildren();for(let a of data.catalog){let rows=events.filter(e=>e.area===a.id),observations=data.trajectories.filter(e=>e.model===c.model&&e.area===a.id),maintenance=data.maintenance.filter(e=>e.area===a.id),d=el('div',undefined,'learning-row'),left=el('div',a.name);left.append(el('small',rows.length?'Choose · agent-assisted evaluation':observations.length+' outcome observations; '+maintenance.length+' maintenance observations (model unattributed)'));d.append(left,el('span',rows.length?(rows.length>1?(rows.at(-1).passed===rows.at(-2).passed?'Stalled last change':rows.at(-1).passed<rows.at(-2).passed?'Regressed last change':'Improved last change'):'Baseline only'):'Learning not established'));$('learning-areas').append(d)}$('timeline').replaceChildren();if(!events.length)$('timeline').append(el('p','No matched improvement episodes recorded for this model. This is a measurement gap, not proof that the model cannot improve.','notice'));let previous={};for(let e of events){let item=el('article',undefined,'event'),before=previous[e.comparison],delta=before?100*(e.passed/e.total-before.passed/before.total):null;item.append(el('h3',e.label),el('b',e.passed+'/'+e.total+' · '+pct(100*e.passed/e.total)+'%'+(delta!==null?' · '+(delta>=0?'+':'')+delta.toFixed(1)+' pp':'')),el('p',e.origin+' · '+e.change),el('small',e.median_seconds.toFixed(2)+' s median decision · '+(before?'same case definitions; changed procedure/prompt':'baseline')+' · no model-weight training claim; holdout/promotion linkage missing'));$('timeline').append(item);previous[e.comparison]=e}}
$('configuration').onchange=()=>{selected=$('configuration').value;history.replaceState(null,'','/foundation?'+query());render()};document.querySelectorAll('[data-aspect]').forEach(b=>b.onclick=()=>{aspect=b.dataset.aspect;load()});['choose','execute','complete'].forEach((a,i)=>{$('weight-'+a).value=weights[i];$('weight-'+a).onchange=()=>{let next=['choose','execute','complete'].map(a=>Number($('weight-'+a).value));if(next.every(x=>Number.isFinite(x)&&x>=0)&&next.some(x=>x>0)){weights=next;load()}else{$('error').hidden=false;$('error').textContent='Use nonnegative weights with at least one above zero. Previous weights remain active.';['choose','execute','complete'].forEach((a,j)=>$('weight-'+a).value=weights[j])}}});$('history').checked=params.get('history')==='1';$('history').onchange=load;$('reset').onclick=()=>{areas=null;aspect='all';weights=[1,1,1];$('history').checked=false;['choose','execute','complete'].forEach(a=>$('weight-'+a).value=1);load()};$('close').onclick=()=>$('detail').close();load();setInterval(load,15000);

function renderProofs(c){
 let target=$('additional-proofs');target.replaceChildren();
 for(let p of data.proofs){let item=el('article',undefined,'event');item.append(el('h3',p.label),el('b',p.verified?'Verified historical proof':'Not verified'),el('p',p.scope+(p.seconds!=null?' · '+p.seconds.toFixed(2)+' s':'')));target.append(item)}
 for(let b of data.baselines){let item=el('p','Direct baseline · '+pct(b.score)+' points · '+pct(b.coverage)+'% coverage. Excluded from model ranking.','notice');target.append(item)}
 let history=$('outcome-history');history.replaceChildren();
 for(let e of data.trajectories.filter(e=>e.model===c.model)){let item=el('div',undefined,'learning-row');item.append(el('span',e.area+' · '+e.aspect),el('span',e.passed+'/'+e.observed+' observed passes · '+(e.recorded_at?new Date(e.recorded_at).toLocaleDateString():'date unknown')));history.append(item)}
 let maintenance=$('maintenance-history');maintenance.replaceChildren();
 for(let e of data.maintenance){let item=el('div',undefined,'learning-row');item.append(el('span',e.area+' · '+e.status),el('span',new Date(e.recorded_at).toLocaleString()+' · model unattributed'));maintenance.append(item)}
}

function renderRecent(){
 const box=$('recent-results');box.replaceChildren();
 box.append(el('p','Historical cohort only. Current Qwen and Gemma evidence is listed in Current work above; it is not merged into these older radars.','bake-caption'));
 for(const m of data.recent_trials||[]){
  const card=el('article',undefined,'event');card.append(el('h3',short(m.model)),el('b',m.passed+'/'+m.tested+' trials passed'),el('p',pct(m.score)+'% of scored trials · not a quality-adjusted score','bake-caption'));
  card.append(radar(m,true,true));
  card.append(el('p',m.blocked+' blocked · '+m.interrupted+' interrupted · '+m.unfinished+' unfinished','bake-caption'));
  const details=el('details');details.append(el('summary','Task results & run history'));
  for(const c of m.cases)details.append(el('div',c.case+' · '+c.passed+'/'+c.tested+' passed'+(c.median_seconds!=null?' · '+c.median_seconds.toFixed(1)+'s median':'')+(c.blocked?' · '+c.blocked+' blocked':''),'attempts'));
  for(const d of (data.benchmark_durations||[]).filter(d=>d.model===m.model))details.append(el('p',d.run+' · '+d.passed+'/'+d.scheduled+' passed · '+d.trial_seconds.toFixed(1)+'s trial total','bake-caption'));
  card.append(details);box.append(card);
 }
}

function renderCalculator(){
 const box=$('calculator-results'),open=new Set([...box.querySelectorAll('details[open]')].map(d=>d.dataset.key));box.replaceChildren();
 const rows=data.calculator_trials||[];
 if(!rows.length){box.append(el('p','No live Calculator receipts yet.'));return;}
 const details=(key,title)=>{const d=el('details');d.dataset.key=key;d.open=open.has(key);d.append(el('summary',title));return d;};
 const trial=r=>{
  const key=r.id||r.model+r.recorded_at+r.expression;
  const d=details(key,r.expression+' · '+(r.passed?'Passed':'Not passed')+' · '+(r.seconds?.toFixed(1)??'—')+'s');
  d.append(el('p',['choose','execute','complete'].map(k=>k+': '+(r[k]===true?'PASS':r[k]===false?'FAIL':'unmeasured')).join(' · '),'bake-caption'));
  d.append(el('p',r.memory_used?'Retrieved a verified strategy.':'No strategy retrieved.','bake-caption'));
  const trace=details(key+'-commands','Commands & observed results');
  if(!r.events?.length)trace.append(el('p','Command trace was not recorded for this trial.'));
  for(const e of r.events||[]){const step=el('div',undefined,'bake-trial');
   step.append(el('b','Step '+(e.step??'—')+' · '+e.event));
   if(e.response||e.command)step.append(el('pre',e.response||e.command));
   if(e.output)step.append(el('pre',e.output));
   if(e.exit_code!=null)step.append(el('small','Exit '+e.exit_code+(e.display!=null?' · Display: '+e.display:'')+(e.foreground?' · Foreground: '+e.foreground:'')));
   if(e.actual!=null)step.append(el('p','Read '+e.actual+' · expected '+e.expected+' · '+(e.passed?'verified':'not verified')));
   if(e.seconds!=null)step.append(el('small',e.seconds.toFixed(2)+'s model time'));
   trace.append(step);
  }
  d.append(trace);return d;
 };
 for(const model of [...new Set(rows.map(r=>r.model))]){
  const all=rows.filter(r=>r.model===model),version=all.at(-1).version,list=all.filter(r=>r.version===version);
  const card=details(model,model+' · '+list.filter(r=>r.passed).length+'/'+list.length+' full passes · implementation archive');
  card.append(el('p',version+' · Separate implementation tests; not the matched model bakeoff.','bake-caption'));
  for(const r of list)card.append(trial(r));
  const last=list.at(-1).learning_after;if(last)card.append(el('p','Strategy retention: '+last.verified_passes+' verified passes; '+last.consecutive_failures+' consecutive failures.','bake-caption'));
  const old=all.filter(r=>r.version!==version);if(old.length){const history=details(model+'-old','Earlier implementations ('+old.length+' trials)');for(const r of old)history.append(trial(r));card.append(history);}
  box.append(card);
 }
}

function renderImprovement(){
 const box=$('improvement-results');box.replaceChildren();
 const rows=[...(data.improvement_episodes||[])].reverse();
 const archive=el('details');archive.append(el('summary','Inspect '+rows.length+' instruction experiments'));
 if(!rows.length)box.append(el('p','No instruction experiments recorded.','bake-caption'));
 for(const r of rows){const card=el('article',undefined,'bake-trial');
  card.append(el('b',r.model+' · '+(r.promoted?'Instruction adopted':r.status==='rejected'?'Instruction rejected':r.status)));
  if(r.development){const d=r.development;card.append(el('p','Development decisions: original '+d.baseline_passed+'/'+d.n+' → proposed '+d.candidate_passed+'/'+d.n));}
  card.append(el('p',r.reason||'Experiment in progress.','bake-caption'));
  const detail=el('details');detail.append(el('summary','Hypothesis & evidence'),el('p',r.hypothesis||'No hypothesis recorded'),el('small',r.id));
  for(const stage of ['development','holdout']){const t=r[stage];if(t)detail.append(el('p',stage+': '+t.wins+' gains · '+t.losses+' regressions · paired p='+t.paired_one_sided_p.toFixed(4)));}
  card.append(detail);archive.append(card);
 }
 box.append(archive);
}

function renderLiveLearning(){
 const box=$('live-learning-results'), previous=box.querySelector('select')?.value;
 const expanded=new Set([...box.querySelectorAll('details[open]')].map(d=>d.dataset.key));
 box.replaceChildren();
 const runs=[...(data.live_improvement||[])].reverse();
 if(!runs.length){box.append(el('p','No live results yet.'));return;}
 const selectedRun=runs.find(r=>r.id===previous)||runs[0];
 const toolbar=el('div',undefined,'bake-toolbar');
 toolbar.append(el('span','CALCULATOR · REAL APP TESTS','eyebrow'));
 const select=el('select');select.setAttribute('aria-label','Benchmark run');
 for(const [i,r] of runs.entries()){
  const date=new Date(r.started*1000).toLocaleString(undefined,{month:'short',day:'numeric',hour:'numeric',minute:'2-digit'});
  const option=el('option',(i===0?'Latest · ':'Earlier · ')+date);option.value=r.id;option.selected=r.id===selectedRun.id;select.append(option);
 }
 select.onchange=renderLiveLearning;toolbar.append(select);box.append(toolbar);
 const r=selectedRun, groups={};
 for(const t of r.trials)(groups[t.profile]??=[]).push(t);
 const median=xs=>{xs=xs.filter(x=>x!=null).sort((a,b)=>a-b);return xs.length?((xs[Math.floor((xs.length-1)/2)]+xs[Math.floor(xs.length/2)])/2).toFixed(1):'—';};
 const label=p=>({winnow:'Winnow 12B',qwen36:'Qwen 3.6 27B'}[p]||p);
 const cards=el('div',undefined,'bake-cards');
 const signature=ts=>JSON.stringify(ts.map(t=>JSON.stringify([t.cell.replace(t.profile,'MODEL'),t.case])).sort());
 const entries=Object.entries(groups), matched=entries.length>1&&entries.every(([,ts])=>signature(ts)===signature(entries[0][1]));
 const quality=ts=>[ts.filter(t=>t.complete===true).length/ts.length,ts.filter(t=>t.metrics?.clean_completion).length/ts.length,-Number(median(ts.map(t=>t.metrics?.decision_steps))),-Number(median(ts.map(t=>t.task_seconds)))];
 if(matched)entries.sort((a,b)=>{const x=quality(a[1]),y=quality(b[1]);for(let i=0;i<x.length;i++)if(x[i]!==y[i])return y[i]-x[i];return 0;});
 box.append(el('p','CLI default: '+(data.default_profile||'shared configuration')+' → '+(data.default_model?.model||'unknown model')+' · '+(data.default_model?.selection||'selection not recorded')+' · '+(matched?'Matched task set; ranked by completion, then clean finishes, then steps and time.':'Different trial sets; shown without a model ranking.'),'bake-caption'));
 for(const [index,[name,ts]] of entries.entries()){
  const ms=ts.map(t=>t.metrics).filter(Boolean), n=ts.length;
  const done=ts.filter(t=>t.complete===true).length, clean=ms.filter(m=>m.clean_completion).length, recovered=ms.filter(m=>m.recovered_completion).length;
  const card=el('article',undefined,'bake-card');
  card.append(el('h3',(matched?'#'+(index+1)+' · ':'')+label(name)));
  const score=el('div',undefined,'bake-score');score.append(el('strong',done+'/'+n),el('span','tasks completed'));card.append(score);
  const bar=el('div',undefined,'bake-bar');bar.setAttribute('aria-label',`${clean} clean, ${recovered} recovered, ${n-done} not completed`);
  for(const [count,kind] of [[clean,'clean'],[recovered,'recovered'],[done-clean-recovered,'other'],[n-done,'incomplete']]){if(count>0){const part=el('span',undefined,kind);part.style.width=100*count/n+'%';bar.append(part);}}
  card.append(bar);
  const legend=el('div',undefined,'bake-legend');
  for(const [count,text,kind] of [[clean,'clean','clean'],[recovered,'recovered','recovered'],[n-done,'unfinished','incomplete']])legend.append(el('span',count+' '+text,kind));
  if(done>clean+recovered)legend.append(el('span',(done-clean-recovered)+' other verified'));
  card.append(legend);
  const stats=el('div',undefined,'bake-stats');
  for(const [value,text] of [[median(ms.map(m=>m.task_seconds))+'s','median task'],[median(ms.filter(m=>m.decision_steps>0).map(m=>m.decision_steps)),'median steps']]){const stat=el('div');stat.append(el('b',value),el('span',text));stats.append(stat);}
  card.append(stats);cards.append(card);
 }
 box.append(cards,el('p','Clean = finished without recorded mistakes. Recovered = finished after a mistake.','bake-caption'));
 box.append(el('p',r.trials.length+' trials · '+(r.status==='finished'?'Run complete':'Run '+r.status)+' · Calculator only; not a general computer-control score.','bake-caption'));
 const details=(key,title)=>{const d=el('details',undefined,'bake-details');d.dataset.key=key;d.open=expanded.has(key);d.append(el('summary',title));return d;};
 const evidence=details('evidence','Inspect decisions, tools & verification');
 const table=el('table'),head=el('tr');
 for(const h of ['Model / instruction','Choose','Execute','Complete','Commands admitted'])head.append(el('th',h));
 const thead=el('thead');thead.append(head);table.append(thead);const body=el('tbody'),variants={};
 for(const t of r.trials)(variants[t.profile+' / '+t.cell]??=[]).push(t);
 for(const [key,ts] of Object.entries(variants)){
  const row=el('tr');row.append(el('td',key));for(const k of ['choose','execute','complete'])row.append(el('td',ts.filter(t=>t[k]===true).length+'/'+ts.length));
  const ms=ts.map(t=>t.metrics).filter(Boolean);row.append(el('td',ms.reduce((n,m)=>n+m.admitted_commands,0)+'/'+ms.reduce((n,m)=>n+m.run_proposals,0)));body.append(row);
 }
 table.append(body);const scroll=el('div',undefined,'bake-table');scroll.append(table);evidence.append(scroll,el('p','Choose is the strict whole-run check. Command admission alone does not prove a good decision.','bake-caption'));
 const trials=details('trials','Individual trials & timing');
 for(const t of r.trials){const m=t.metrics||{},row=el('div',undefined,'bake-trial');row.append(el('b',label(t.profile)+' · '+t.cell+' · '+t.case.scenario),el('p',(t.complete===true?'Verified finish':t.complete===false?'Not completed':'Unmeasured')+' · '+(m.decision_steps??'—')+' steps · '+(m.tool_calls??'—')+' tool calls · '+(t.task_seconds==null?'not timed':t.task_seconds.toFixed(1)+'s')));row.append(el('small',(m.rejected_commands??0)+' rejected commands · '+(m.protocol_errors??0)+' protocol errors · first reply: '+(m.first_reply_kind||'unknown')+' · model '+(m.decision_seconds?.toFixed(1)??'—')+'s · total '+(t.seconds?.toFixed(1)??'—')+'s'));if(t.reason)row.append(el('p',t.reason));trials.append(row);}
 evidence.append(trials);
 if(r.revisions?.length){const revisions=details('revisions','Learning attempts ('+r.revisions.length+')');for(const v of r.revisions)revisions.append(el('p',label(v.profile)+' · '+v.status+(v.reason?' — '+v.reason:'')));evidence.append(revisions);}
 box.append(evidence);
}

function renderCurrentProgress(){
 const box=$('current-progress-results');box.replaceChildren();
 const d=data.default_model||{};$('current-default').textContent='Configured default: '+(d.profile||'none')+' · '+(d.model||'unknown')+'. '+(d.selection||'Selection not recorded')+'. Runtime availability is not checked by this page.';
 const support=data.default_support;if(support){const panel=el('details');panel.id='current-model-support';panel.append(el('summary','Why keep this default? Compare measured workflows'),el('p',support.scope));for(const group of support.groups){panel.append(el('h3',group.task));for(const m of group.models)panel.append(el('p',m.model+' · '+m.completed+'/'+m.trials+' completed · '+m.median_seconds.toFixed(1)+'s median'))}box.append(panel)}
 const progress=data.current_progress;if(!progress){box.append(el('p','Current task inventory unavailable.'));return}
 for(const area of progress.areas){const card=el('details');card.className='current-area';card.append(el('summary',area.name+' · '+area.with_evidence+'/'+area.required_tasks+' tasks have recorded attempts'),el('p',area.learning,'muted'));
 for(const task of area.tasks){const detail=el('details');detail.append(el('summary',task.name+' · '+task.status.replaceAll('_',' ')),el('p',task.gap),el('p','Standard: '+task.variants.standard),el('p','Challenge: '+task.variants.challenge));
 for(const row of task.evidence){const trial=el('details');trial.append(el('summary',row.model+' · '+(row.seconds==null?'time unrecorded':Number(row.seconds).toFixed(1)+'s')+' · '+(row.complete?'workflow completed':'workflow incomplete')),el('p',row.scope),el('p',['choose','execute','complete'].map(k=>k+': '+(row[k]===null||row[k]===undefined?'unmeasured':row[k]?'pass':'fail')).join(' · ')),el('small',row.id));detail.append(trial)}card.append(detail)}box.append(card)}
}
