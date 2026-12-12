const el = id => document.getElementById(id);
const fmt = (v, digits = 1) => v == null || !Number.isFinite(v) ? '–' : v.toLocaleString('hu-HU', {minimumFractionDigits:digits, maximumFractionDigits:digits});
const ns = 'http://www.w3.org/2000/svg';
let latest = null, lastRunId = null, lastTestSignature = null;
function plot(history) {
  const svg=el('chart'); svg.replaceChildren(); if (!history.length) return;
  const w=Math.max(240,svg.clientWidth), h=220, left=44, right=15, top=15, bottom=28;
  svg.setAttribute('viewBox',`0 0 ${w} ${h}`);
  const vals=history.map(p=>p[1]), ymin=Math.floor(Math.min(...vals)-1), ymax=Math.ceil(Math.max(...vals)+1), t0=history[0][0], t1=Math.max(t0+1,history.at(-1)[0]);
  const x=t=>left+(t-t0)/(t1-t0)*(w-left-right), y=v=>top+(ymax-v)/(ymax-ymin)*(h-top-bottom);
  function add(tag,attrs,text) {const node=document.createElementNS(ns,tag); for(const [k,v] of Object.entries(attrs)) node.setAttribute(k,v); if(text!=null) node.textContent=text; svg.append(node);}
  for(const v of [ymin,(ymin+ymax)/2,ymax]) {add('line',{x1:left,x2:w-right,y1:y(v),y2:y(v),stroke:'#e7edf0'});add('text',{x:left-8,y:y(v)+4,'text-anchor':'end'},fmt(v,1));}
  add('text',{x:left,y:h-4},`${t0} s`);add('text',{x:w-right,y:h-4,'text-anchor':'end'},`${history.at(-1)[0]} s`);
  add('polyline',{points:history.map(([t,v])=>`${x(t)},${y(v)}`).join(' '),fill:'none',stroke:'#147f78','stroke-width':2.5,'stroke-linejoin':'round','stroke-linecap':'round'});
}
function plotControls(history) {
  const svg=el('control-chart');svg.replaceChildren();if(!history.length)return;
  const w=Math.max(240,svg.clientWidth),h=140,left=44,right=15,top=12,bottom=26,t0=history[0][0],t1=Math.max(t0+1,history.at(-1)[0]);
  svg.setAttribute('viewBox',`0 0 ${w} ${h}`);
  const x=t=>left+(t-t0)/(t1-t0)*(w-left-right),y=v=>top+(1-v)*(h-top-bottom);
  function add(tag,attrs,text){const node=document.createElementNS(ns,tag);for(const [k,v] of Object.entries(attrs))node.setAttribute(k,v);if(text!=null)node.textContent=text;svg.append(node);}
  for(const v of [0,.5,1]){add('line',{x1:left,x2:w-right,y1:y(v),y2:y(v),stroke:'#e7edf0'});add('text',{x:left-8,y:y(v)+4,'text-anchor':'end'},`${v*100}%`);}
  add('text',{x:left,y:h-4},`${t0} s`);add('text',{x:w-right,y:h-4,'text-anchor':'end'},`${history.at(-1)[0]} s`);
  for(const [index,color,dash] of [[2,'#147f78',''],[1,'#cd9450','5 4']]){
    let points=[];
    const flush=()=>{if(points.length)add('polyline',{points:points.join(' '),fill:'none',stroke:color,'stroke-width':2,'stroke-dasharray':dash,'stroke-linejoin':'round'});points=[];};
    for(const p of history){if(p[index]==null||!Number.isFinite(p[index]))flush();else points.push(`${x(p[0])},${y(p[index])}`);}flush();
  }
}
function addRow(parent, values) {const tr=document.createElement('tr'); for(const value of values) {const td=document.createElement('td'); td.textContent=value; tr.append(td);} parent.append(tr);}
function setForm(settings) {el('ambient').value=settings.ambient_c; el('bias').value=settings.sensor_bias_c; el('fault').checked=settings.cooling_fault;}
function render(data) {
  document.querySelectorAll('[data-action^="start_"], #chart-window').forEach(node=>node.disabled=false);
  latest=data; const stale=data.age_s!=null&&data.age_s>5&&data.status==='fut';
  const status=data.status==='hiba'?'Szimulációs hiba':stale?'Az adatfrissítés szünetel':data.status==='befejezve'?'Futás befejeződött':data.status==='fut'?'Élő szimuláció':'Szimuláció indul';
  el('connection').textContent=status; el('connection').classList.toggle('warning',stale||data.status==='hiba');
  const stateLabel = data.status==='fut'&&!stale?'Fut':data.status==='befejezve'?'Befejezett':stale?'Adatkimaradás':data.status==='hiba'?'Hiba':'Indul';
  el('state-badge').textContent=stateLabel; el('manual-badge').textContent=stateLabel;
  el('clock').textContent=`Modellidő: ${data.status === 'befejezve' ? data.duration_s : data.time_s} / ${data.duration_s} s`;el('strategy-label').textContent=`Vezérlés: ${data.strategy==='fixed'?'állandó':'visszacsatolt'}`;el('run-id').textContent=`Futás: ${data.run_id}`;
  el('air').textContent=fmt(data.air_c);el('cooling').textContent=fmt(data.cooling==null?null:data.cooling*100,0);el('requested').textContent=`Kért: ${fmt(data.requested_cooling==null?null:data.requested_cooling*100,0)}% · tényleges: ${fmt(data.cooling==null?null:data.cooling*100,0)}%`;
  el('exit').textContent=fmt(data.last_exit_c);el('energy').textContent=fmt(data.energy_kwh,3);el('energy-quality').textContent=data.missing_state_samples?`Hiányos: ${data.missing_state_samples} állapotminta kimaradt vagy késve érkezett`:'Számított modellérték';el('entered').textContent=data.entered;el('exited').textContent=data.exited;el('outside').textContent=`${data.outside} / ${data.exited}`;el('switches').textContent=data.switches;el('age').textContent=data.age_s==null?'–':`${fmt(data.age_s,1)} s`;
  const batches=Object.entries(data.batches);el('inside').textContent=batches.length;el('active-count').textContent=batches.length;
  const residence=data.model_config.residence_s;el('residence-label').textContent=`TARTÓZKODÁS: ${residence} S`;
  const rows=el('batch-rows');rows.replaceChildren();for(const [id,entered] of batches) {const age=Math.max(0,data.time_s-entered);addRow(rows,[id,`${age} s`,`${fmt(Math.min(100,age/residence*100),0)}%`]);}if(!batches.length)addRow(rows,['–','Nincs tétel az alagútban','–']);
  const exits=el('exit-rows');exits.replaceChildren();for(const item of [...data.exits].reverse().slice(0,6))addRow(exits,[item.id,`${item.time_s} s`,`${fmt(item.temperature_c)} °C`,item.temperature_c>=17&&item.temperature_c<=21?'Célsávban':'Célsávon kívül']);if(!data.exits.length)addRow(exits,['–','Még nincs kilépő tétel','–','–']);
  const windowSize=Number(el('chart-window').value), history=data.history.slice(-windowSize);plot(history);plotControls(data.control_history.slice(-windowSize));el('deviation').textContent=data.cooling==null||data.requested_cooling==null?'':`Aktuális eltérés: ${fmt(Math.abs(data.requested_cooling-data.cooling)*100,0)} százalékpont`;const values=history.map(p=>p[1]);el('air-min').textContent=values.length?`${fmt(Math.min(...values))} °C`:'–';el('air-max').textContent=values.length?`${fmt(Math.max(...values))} °C`:'–';el('air-mean').textContent=values.length?`${fmt(values.reduce((a,b)=>a+b,0)/values.length)} °C`:'–';
  const applied=data.experiment,wanted=data.requested_experiment; if(lastRunId!==data.run_id){setForm(wanted);lastRunId=data.run_id;}
  const pending=JSON.stringify(applied)!==JSON.stringify(wanted);el('applied-settings').textContent=`Alkalmazott: környezet ${fmt(applied.ambient_c)} °C · érzékelő ${applied.sensor_bias_c>=0?'+':''}${fmt(applied.sensor_bias_c)} °C · hűtőhiba ${applied.cooling_fault?'aktív':'nincs'}${pending?' · módosítás feldolgozás alatt':''}`;
  el('comparison-settings').textContent=`Jelenleg alkalmazott: ${fmt(applied.ambient_c)} °C környezet · ${applied.sensor_bias_c>=0?'+':''}${fmt(applied.sensor_bias_c)} °C eltolás · hűtőhiba ${applied.cooling_fault?'aktív':'nincs'}`;
  const canChange=data.status==='fut'&&!stale;el('apply').disabled=!canChange;el('experiment-form').querySelectorAll('input, [data-preset]').forEach(node=>node.disabled=!canChange);document.querySelector('[data-action="reset"]').disabled=!canChange;
  const availability=canChange?'Az előbeállítás csak kitölti a mezőket. Az alkalmazáshoz nyomd meg a gombot.':'Kézi paraméterekhez futó, kapcsolódó szimuláció szükséges.'; if(el('manual-availability').textContent!==availability)el('manual-availability').textContent=availability;el('run-recovery').hidden=data.status!=='befejezve';
  const c=data.model_config;el('model-info').textContent=`Modellbeállítások: belépő termék ${fmt(c.inlet_product_c)} °C · érkezés ${c.arrival_interval_s} s · tartózkodás ${c.residence_s} s · mérési zaj szórása ${fmt(c.sensor_noise_sd_c,2)} °C`;
  const eventBox=el('events');eventBox.replaceChildren();for(const event of [...data.events].reverse().slice(0,8)){const row=document.createElement('div');row.className='event-row';const t=document.createElement('span');t.textContent=`${event.time_s} s`;const m=document.createElement('span');m.textContent=event.message;row.append(t,m);eventBox.append(row);}if(!data.events.length)eventBox.textContent='Még nincs esemény.';
  const test=data.tests,target=el('test-result'), signature=JSON.stringify(test);
  if(signature!==lastTestSignature){lastTestSignature=signature;target.replaceChildren();
    if(test.status==='idle')target.textContent='Még nem indult vizsgálat.';
    if(test.status==='running')target.textContent=test.progress?`Futás ${test.progress.current} / ${test.progress.total} · ${test.progress.case==='baseline'?'alapállapot':'zavart állapot'} · ${test.progress.strategy==='fixed'?'állandó':'visszacsatolt'} vezérlés`: 'A vizsgálat folyamatban van…';
    if(test.status==='failed')target.textContent=`Sikertelen: ${test.error}`;
    if(test.status==='done'){
      const head=document.createElement('strong');head.textContent=test.result.message;target.append(head);
      if(test.result.results){
        const scroll=document.createElement('div');scroll.className='table-scroll result-table';
        const table=document.createElement('table'),thead=document.createElement('thead'),tr=document.createElement('tr');
        for(const label of ['ÁLLAPOT','VEZÉRLÉS','ENERGIA','CÉLSÁVON KÍVÜL','VÁLTOZÁS']){const th=document.createElement('th');th.scope='col';th.textContent=label;tr.append(th);}thead.append(tr);table.append(thead);
        const body=document.createElement('tbody');for(const result of test.result.results)addRow(body,[result.case==='scenario'?'Zavar':'Alap',result.strategy==='fixed'?'Állandó':'Visszacsatolt',`${fmt(result.energy_kwh,3)} kWh`,`${result.outside} / ${result.exited}`,String(result.switches)]);table.append(body);scroll.append(table);target.append(scroll);
        const p=document.createElement('p');p.textContent=`Modellidő: ${test.result.duration_s} s · véletlen mag: ${test.result.seed} · eredmények: ${test.result.directory}`;target.append(p);
      }
      if(test.result.settings&&test.result.kind==='compare_scenario'){const p=document.createElement('p'),v=test.result.settings;p.textContent=`Vizsgált zavar: ${fmt(v.ambient_c)} °C környezet, ${v.sensor_bias_c>=0?'+':''}${fmt(v.sensor_bias_c)} °C eltolás, hűtőhiba ${v.cooling_fault?'igen':'nem'}.`;target.append(p);}
      if(test.result.log){const p=document.createElement('p');p.textContent=`Napló: ${test.result.log}`;target.append(p);}
    }
  }
  document.querySelectorAll('[data-action="test_suite"], [data-action="compare"], [data-action="compare_scenario"]').forEach(button=>button.disabled=test.status==='running');
}
async function update(){try{const response=await fetch('api/state',{cache:'no-store'});if(!response.ok)throw Error();render(await response.json());}catch(_){el('connection').textContent='A kapcsolat megszakadt';el('connection').classList.add('warning');el('state-badge').textContent='Nincs kapcsolat';el('manual-badge').textContent='Nincs kapcsolat';el('manual-availability').textContent='A kapcsolat megszakadt. Ellenőrizd, hogy fut-e a helyi indító.';document.querySelectorAll('button,input,select').forEach(node=>node.disabled=true);}}
async function sendAction(action,settings){try{el('action-message').textContent='Kérés feldolgozása…';const body=settings?{action,settings}:{action};const response=await fetch('api/action',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});const result=await response.json();if(!response.ok)throw Error(result.error||'A kérés nem sikerült');el('action-message').textContent='A kérés elindult.';await update();}catch(error){el('action-message').textContent=`Hiba: ${error.message}`;}}
el('experiment-form').addEventListener('submit',event=>{event.preventDefault();sendAction('set_experiment',{ambient_c:Number(el('ambient').value),sensor_bias_c:Number(el('bias').value),cooling_fault:el('fault').checked});});
const presets={heat:{ambient_c:32,sensor_bias_c:0,cooling_fault:false},sensor:{sensor_bias_c:2,cooling_fault:false},failure:{sensor_bias_c:0,cooling_fault:true}};document.querySelectorAll('[data-preset]').forEach(button=>button.addEventListener('click',()=>{const baseline=latest?.baseline_experiment||{ambient_c:26,sensor_bias_c:0,cooling_fault:false};setForm({...baseline,...presets[button.dataset.preset]});}));
document.querySelectorAll('[data-action]').forEach(button=>button.addEventListener('click',()=>{const action=button.dataset.action;if(action.startsWith('start_')&&!window.confirm('Új futás indul. A jelenlegi futás megszakad, és az addig rögzített napló megmarad. Folytatod?'))return;if(action==='reset'&&latest)setForm(latest.baseline_experiment);sendAction(action);}));
el('chart-window').addEventListener('change',()=>{if(latest)render(latest);});
const navigation=document.querySelectorAll('.sidebar nav a');function markNavigation(){const current=window.location.hash||'#overview';navigation.forEach(link=>{const selected=link.getAttribute('href')===current;link.classList.toggle('nav-current',selected);if(selected)link.setAttribute('aria-current','location');else link.removeAttribute('aria-current');});}window.addEventListener('hashchange',markNavigation);markNavigation();update();setInterval(update,1000);
