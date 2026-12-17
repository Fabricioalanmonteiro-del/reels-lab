'use strict';
const letters = ['A','B','C'];
const windows = [24,48,72];
const measures = {
  retention: {label:'Retenção em 3 s', unit:'%', detail:'Parcela de espectadores que continuou assistindo após 3 segundos.'},
  views: {label:'Visualizações', unit:'', detail:'Total de reproduções do Reel, incluindo repetições.'},
  reach: {label:'Alcance', unit:'', detail:'Contas únicas que viram o Reel.'},
  watchTime: {label:'Tempo médio', unit:' s', detail:'Tempo médio assistido por reprodução, em segundos.'},
  interactions: {label:'Interações', unit:'', detail:'Total de curtidas, comentários, compartilhamentos e salvamentos.'}
};
function compare(batch, hours, key) {
  const values=batch.variants.map(v=>v.metrics[hours]?.[key] ?? null);
  const count=values.filter(Number.isFinite).length;
  const leaders=count===3 ? values.flatMap((n,i)=>n===Math.max(...values)?[i]:[]) : [];
  return {values,leaders,count};
}
function dueAt(publication, hours) {
  return publication ? new Date(new Date(publication).getTime()+hours*3600000) : null;
}
function toCSV(batch) {
  const cell=value=>{
    let s=String(value ?? '');
    if (typeof value==='number') s=s.replace('.',',');
    else if (/^\s*[=+@-]|^[\r\n\t]/.test(s)) s="'"+s;
    return '"'+s.replaceAll('"','""')+'"';
  };
  const rows=[['Teste','Versão','Gancho','Publicação local','Link','Janela (h)','Coleta prevista (local)',
    'Retenção em 3 s (%)','Visualizações','Alcance','Tempo médio (s)','Interações']];
  batch.variants.forEach((v,i)=>windows.forEach(h=>{
    rows.push([batch.name,letters[i],v.hook,v.publishedAt,v.link,h,dueAt(v.publishedAt,h)?.toLocaleString('pt-BR'),
      ...Object.keys(measures).map(key=>v.metrics[h]?.[key])]);
  }));
  return '\uFEFF'+rows.map(row=>row.map(cell).join(';')).join('\r\n');
}
function demoBatch() {
  const data=[
    [[69.2,8420,6980,10.8,455],[65.6,11400,9900,10.4,665],[64.5,12890,10640,10.2,814]],
    [[81.4,12030,10540,14.6,894],[78.5,16235,13010,14.2,1126],[76.1,19590,17200,13.9,1482]],
    [[56.8,6490,5130,8.6,296],[58.3,8742,7101,9.2,410],[56.4,11200,9610,8.8,578]]
  ];
  return {id:'demo',name:'Café em casa',variants:[
    '3 truques para um café melhor','Seu café fica amargo?','O segredo está na moagem'
  ].map((hook,i)=>({hook,publishedAt:'',link:'',metrics:Object.fromEntries(windows.map((h,j)=>
    [h,Object.fromEntries(Object.keys(measures).map((key,k)=>[key,data[i][j][k]]))]))}))};
}
const delay=ms=>new Promise(resolve=>setTimeout(resolve,ms));
async function readProgress(id,get,wait=delay) {
  for(let attempt=0;;attempt++) {
    try {return await get('/api/jobs/'+id);}
    catch(error) {
      if(error.status===404 || attempt>=2) throw error;
      await wait(1000*(attempt+1));
    }
  }
}
if (typeof module!=='undefined') module.exports={compare,dueAt,toCSV,demoBatch,readProgress};
if (typeof document!=='undefined') startDashboard();

function startDashboard() {
  const $=selector=>document.querySelector(selector);
  const $$=selector=>Array.from(document.querySelectorAll(selector));
  const main=$('#main'), history=$('#history'), dialog=$('#dialog'), toast=$('#toast');
  const icons={
    spark:'M10 3C9 10 8 11 2 12c6 1 7 2 8 9 1-7 2-8 8-9-6-1-7-2-8-9ZM19 2v6m-3-3h6m-2 11v5m-2.5-2.5h5',
    plus:'M12 5v14M5 12h14', menu:'M3 6h18M3 12h18M3 18h18', x:'M6 6l12 12M6 18 18 6',
    search:'M18 10.5a7.5 7.5 0 1 1-15 0 7.5 7.5 0 1 1 15 0Zm-2 5.5 5 5',
    chart:'M4 20V9m8 11V4m8 16v-7', help:'M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0ZM9 9a3 3 0 1 1 4.4 2.6c-.9.5-1.4 1-1.4 2.4m0 3h.01',
    drive:'M2 14l3-9h14l3 9M4 13h16q2 0 2 2v3q0 2-2 2H4q-2 0-2-2v-3q0-2 2-2Zm3 3.5h.1m3 0h.1',
    video:'M6 3h12q3 0 3 3v12q0 3-3 3H6q-3 0-3-3V6q0-3 3-3Zm4 5.5 5.5 3.5-5.5 3.5Z',
    download:'M12 3v12m-5-5 5 5 5-5M4 15v4q0 2 2 2h12q2 0 2-2v-4',
    upload:'M12 16V3M7 8l5-5 5 5M4 15v4q0 2 2 2h12q2 0 2-2v-4',
    edit:'m15 5 4 4M4 20l4.5-1L21 6.5 17.5 3 5 15.5Z',
    play:'M7 4v16l13-8Z',check:'m4 12 5 5L20 6',arrow:'M4 12h16m-6-6 6 6-6 6',
    file:'M14 2H6Q4 2 4 4v16a2 2 0 0 0 2 2h12q2 0 2-2V8Zm0 0v6h6M8 13h8m-8 4h8',
    award:'M18 9a6 6 0 1 1-12 0 6 6 0 0 1 12 0ZM8 14l-1 8 5-3 5 3-1-8',
    down:'m6 9 6 6 6-6',calendar:'M4 5h16v16H4zm4-3v6m8-6v6M4 11h16',
    layers:'m12 3 10 5-10 5L2 8Zm-10 9 10 5 10-5M2 16l10 5 10-5',
    link:'M10 14l4-4m-6 1L5 14a4 4 0 0 0 5.7 5.7l3-3m-3.4-9.4 3-3A4 4 0 0 1 19 10l-3 3',
    info:'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0ZM12 11v6m0-10v.1',
    folder:'M2 7V5q0-2 2-2h5l3 3h8q2 0 2 2v10q0 2-2 2H4q-2 0-2-2Zm0 3h20'
  };
  const icon=(id,size=18)=>`<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="${id==='play'?'currentColor':'none'}" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${icons[id]}"/></svg>`;
  for(const el of $$('[data-icon]')) el.insertAdjacentHTML('afterbegin',icon(el.dataset.icon));
  const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const label=i=>`<span class="letter v${i}">${letters[i]}</span>`;
  const date=s=>new Date(s).toLocaleDateString('pt-BR',{day:'2-digit',month:'short',year:'numeric'}).replaceAll(' de ',' ');
  const format=(n,k)=>Number.isFinite(n)?n.toLocaleString('pt-BR',{maximumFractionDigits:2})+measures[k].unit:'—';
  const duration=s=>[Math.floor(s/60),Math.floor(s%60)].map(v=>String(v).padStart(2,'0')).join(':');
  const action=(id,text,symbol,cls='secondary')=>`<button type="button" data-action="${id}" class="${cls}">${icon(symbol)}${text}</button>`;
  let batches=[], selected=null, hours=24, metric='retention', tab='videos', draftUrl='', busy=false, timer, studio;
  const demo=demoBatch();
  function notify(msg) {
    clearTimeout(timer);toast.textContent=msg;toast.hidden=false;timer=setTimeout(()=>toast.hidden=true,4800);
  }
  async function request(path,options={}) {
    let response;
    try {response=await fetch(path,{cache:'no-store',...options});}
    catch {throw Error('Servidor indisponível. Abra o Reels Lab no computador e tente novamente.');}
    let body;
    try {body=await response.json();} catch {throw Error('O servidor não respondeu como esperado. Abra a versão atual do Reels Lab.');}
    if (!response.ok) throw Object.assign(Error(body.error||'Não foi possível concluir. Tente novamente.'),{status:response.status});
    return body;
  }
  function sidebar() {
    const needle=$('#query').value.trim().toLocaleLowerCase('pt-BR');
    const list=batches.filter(b=>[b.name,...b.variants.map(v=>v.hook)].join(' ').toLocaleLowerCase('pt-BR').includes(needle));
    history.innerHTML=list.map(b=>`<button type="button" data-id="${esc(b.id)}" aria-current="${b.id===selected?.id}">
      <span class="folderIcon">${icon('folder',19)}</span>
      <span><strong>${esc(b.name)}</strong><small>${date(b.createdAt)}</small></span></button>`).join('')||
      `<p class="no-tests">${batches.length?'Nenhum teste encontrado.':'Os testes que você criar vão aparecer aqui.'}</p>`;
    $('[data-action="demo"]').classList.toggle('on',selected?.id==='demo');
  }
  function menu(open) {
    document.body.classList.toggle('opened',open);
    $('.veil').hidden=!open; $('#menu').setAttribute('aria-expanded',String(open));
    $('#sidebar').inert=!open && matchMedia('(max-width: 800px)').matches;
    main.inert=open;
    if (open) $('.new').focus();
  }
  $('#menu').onclick=()=>menu(!document.body.classList.contains('opened'));
  $('.veil').onclick=()=>menu(false);
  const media=matchMedia('(max-width: 800px)');
  media.addEventListener('change',()=>menu(false));menu(false);
  document.addEventListener('keydown',e=>{if(e.key==='Escape' && document.body.classList.contains('opened')) {menu(false);$('#menu').focus();}});
  $('#search').onclick=()=>{
    const q=$('#query'); q.hidden=!q.hidden;
    $('#search').setAttribute('aria-expanded',String(!q.hidden));
    if(q.hidden) {q.value='';sidebar();} else q.focus();
  };
  $('#query').oninput=sidebar;
  function clearSource() {if(draftUrl) URL.revokeObjectURL(draftUrl);draftUrl='';}
  function show(batch,view,initialStyle) {
    studio?.destroy();studio=null;
    menu(false);clearSource();selected=batch;tab=view||'videos';
    document.title=(batch?.name||'Novo teste')+' · Reels Lab';
    sidebar();
    if(!batch) createForm(initialStyle);
    else {
      const isDemo=batch.id==='demo';
      main.innerHTML=`<header class="page-head">
        <div><h1>${esc(batch.name)}</h1><div class="meta">${isDemo?'Demonstração com dados fictícios':
          `${date(batch.createdAt)} <b>·</b> ${batch.width} × ${batch.height} <b>·</b> ${duration(batch.duration)} ${batch.hasAudio?'':'<b>·</b> Sem áudio'}`}</div></div>
        ${isDemo?action('new','Criar meu teste','plus','primary'):action('metrics','Registrar métricas','edit','primary')}
        </header>
        ${isDemo?'':`<div class="tabs">${[['videos','Vídeos','video'],['results','Resultados','chart']].map(([id,t,s])=>
          `<button data-action="${id}" aria-pressed="${tab===id}">${icon(s)}${t}</button>`).join('')}</div>`}
        <div id="panel"></div>`;
      if(tab==='videos' && !isDemo) videos(); else results();
    }
    window.scrollTo(0,0);
  }
  function videos() {
    $('#panel').innerHTML=`<div class="gallery">${selected.variants.map((v,i)=>`
      <article class="take">
        <div class="cover">
          <video muted playsinline preload="metadata" aria-hidden="true" src="${esc(v.url)}#t=${Math.min(.6,selected.duration/2)}"></video>
          <button type="button" data-play="${i}" aria-label="Assistir ao gancho ${letters[i]}"><span>${icon('play',23)}</span></button>
          <span class="time">${duration(selected.duration)}</span>${label(i)}
        </div>
        <div class="take-caption">
          <div><h2>${esc(v.hook)}</h2>
          <p>${v.publishedAt?'Publicado em '+new Date(v.publishedAt).toLocaleDateString('pt-BR'):'Sem publicação registrada'}</p></div>
          <a class="icon-btn" href="${esc(v.url)}" download="reels-lab-${letters[i]}.mp4" aria-label="Baixar MP4 ${letters[i]}" title="Baixar MP4 ${letters[i]}">${icon('download',19)}</a>
        </div>
      </article>`).join('')}</div>
      ${selected.style?`<div class="reuse">${icon('layers')}<span>${ReelsStudio.names[selected.style.layout]} · ${ReelsStudio.fonts[selected.style.font]} · ${ReelsStudio.animations[selected.style.animation]}</span>${action('reuse','Novo com este estilo','plus','text-link')}</div>`:''}
      <div class="tip">${icon('info',18)}<span>Revise a abertura e o áudio no celular. Depois de publicar, registre os números do Instagram Insights.</span></div>`;
  }
  function modal(title,body,cls='') {
    dialog.className=cls;
    dialog.innerHTML=`<header class="dialog-head"><h2 id="dialog-title">${esc(title)}</h2><button type="button" class="icon-btn" aria-label="Fechar" data-action="close">${icon('x')}</button></header>${body}`;
    dialog.showModal();
  }
  dialog.onclose=()=>dialog.replaceChildren();
  function player(i) {
    const v=selected.variants[i];
    modal('Gancho '+letters[i],`<video controls playsinline autoplay src="${esc(v.url)}"></video>
      <div class="player-foot"><strong>${esc(v.hook)}</strong><a class="secondary" download="reels-lab-${letters[i]}.mp4" href="${esc(v.url)}">${icon('download')}Baixar</a></div>`,'player');
  }

  function periodControl(h,attr) {
    return `<div class="periods" role="group" aria-label="Tempo após a publicação">${windows.map(x=>
      `<button type="button" ${attr}="${x}" aria-pressed="${h===x}">${x} h</button>`).join('')}</div>`;
  }
  function results() {
    const {values,leaders,count}=compare(selected,hours,metric);
    const peak=metric==='retention'?100:Math.max(1,...values);
    const best=leaders.length===1?leaders[0]:-1;
    const demoMode=selected.id==='demo';
    const order=values.slice().sort((a,b)=>b-a);
    const gap=Number((order[0]-order[1]).toFixed(2));
    let headline='Aguardando métricas', explanation=`Preencha “${measures[metric].label}” para as três versões após ${hours} horas no ar.`;
    if(best!==-1) {
      headline=`Destaque para o gancho ${letters[best]}`;
      const unit=metric==='retention'?' p.p.':measures[metric].unit;
      explanation=`${gap.toLocaleString('pt-BR')}${unit} acima do segundo colocado em ${measures[metric].label.toLowerCase()} após ${hours} h.`;
    } else if (count===3) {
      headline='Empate entre '+leaders.map(i=>letters[i]).join(' e ');
      explanation='As versões empatadas têm o mesmo valor nesta métrica e período.';
    } else if(count) headline=`${count} de 3 versões com dados`;
    $('#panel').innerHTML=`<section class="comparison">
        <div class="chart-top">
          <div class="select-box"><select id="measure" aria-label="Métrica de comparação">${Object.entries(measures).map(([k,v])=>
            `<option value="${k}" ${k===metric?'selected':''}>${v.label}</option>`).join('')}</select>${icon('down',17)}</div>
          ${periodControl(hours,'data-period')}
        </div>
        <p class="muted measure-detail">${measures[metric].detail}</p>
        <div class="bars">${selected.variants.map((v,i)=>`
          <div class="bar-row v${i}">
            ${label(i)}<span class="hook">${esc(v.hook)}</span>
            <div class="track"><div style="width:${100*(values[i]??0)/peak}%"></div></div>
            <strong>${format(values[i],metric)}</strong>
          </div>`).join('')}
        </div>
        <div class="insight ${count===3?'complete':''}">
          <span class="signal">${icon(best===-1?'chart':'award',22)}</span>
          <div><strong>${headline}</strong><p>${explanation}</p></div>
          ${(!count&&!demoMode)?action('metrics','Preencher','arrow','plain'):''}
        </div>
      </section>
      <div class="table-head"><h2>Métricas em ${hours} h</h2>${action('export','Exportar CSV','download')}</div>
      <div class="data-table" tabindex="0" role="region" aria-label="Comparação das métricas em ${hours} horas">
        <table><thead><tr><th scope="col">Métrica</th>${letters.map((s,i)=>`<th scope="col">${label(i)} <span>Gancho ${s}</span></th>`).join('')}</tr></thead>
        <tbody>${Object.entries(measures).map(([k,m])=>{
          const row=compare(selected,hours,k);
          return `<tr><th scope="row">${m.label}</th>${row.values.map((v,i)=>`<td class="${row.leaders.length===1&&row.leaders[0]===i?'top-value':''}">${format(v,k)}</td>`).join('')}</tr>`;
        }).join('')}</tbody></table>
      </div><p class="note">${demoMode?'Os números são ilustrativos. Nenhum dado foi adicionado aos seus testes.':'Um traço indica dado ausente. A comparação descreve os resultados registrados e não garante que o gancho tenha causado a diferença.'}</p>`;
    $('#measure').onchange=e=>{metric=e.target.value;results();$('#measure').focus({preventScroll:true});};
  }
  function exportCSV() {
    const url=URL.createObjectURL(new Blob([toCSV(selected)],{type:'text/csv;charset=utf-8'}));
    const a=document.createElement('a');
    a.href=url;a.download=`reels-lab-${selected.id==='demo'?'demonstracao':selected.id.slice(0,8)}.csv`;
    a.click();setTimeout(()=>URL.revokeObjectURL(url),30000);
  }
  function metricsForm() {
    let period=hours;
    const batch=selected;
    const variants=batch.variants.map(({publishedAt,link,metrics})=>({publishedAt,link,metrics:JSON.parse(JSON.stringify(metrics))}));
    modal('Registrar métricas',`
      <form id="editor">
        <div class="edit-scroll">
          <p class="muted">Copie os dados acumulados dos Insights de cada Reel. Deixe em branco o que não estiver disponível.</p>
          <div class="edit-period"><strong>Tempo após a publicação</strong>${periodControl(period,'data-edit')}</div>
          <div class="editor-body"></div>
          <p class="error" role="alert"></p>
        </div>
        <footer class="actions">${action('cancel','Cancelar','x','plain')}<button class="primary" type="submit">${icon('check')}Salvar métricas</button></footer>
      </form>`,'metrics');
    const form=$('#editor'), body=$('.editor-body');
    const fieldKey=(i,k)=>'variant-'+i+'-'+k;
    function schedule(i) {
      const due=dueAt(form.elements[fieldKey(i,'publishedAt')].value,period);
      const target=$('#due-'+i);
      target.textContent=due?'Coleta prevista para '+due.toLocaleString('pt-BR',{day:'2-digit',month:'2-digit',year:'numeric',hour:'2-digit',minute:'2-digit'}):'';
    }
    function fields() {
      body.innerHTML=batch.variants.map((v,i)=>`<fieldset>
        <legend>${label(i)}<span>${esc(v.hook)}</span></legend>
        <div class="publish-fields">
          <label>Publicação<input type="datetime-local" name="${fieldKey(i,'publishedAt')}" value="${esc(variants[i].publishedAt)}"></label>
          <label>Link do Reel<input type="url" pattern="https://.+" title="Use um endereço que comece com https://" name="${fieldKey(i,'link')}" placeholder="https://…" maxlength="2048" value="${esc(variants[i].link)}"></label>
        </div><p class="schedule" id="due-${i}"></p>
        <div class="numbers">${Object.entries(measures).map(([k,m])=>`
          <label>${k==='watchTime'?'Tempo médio (s)':k==='retention'?'Retenção 3 s (%)':m.label}
            <input name="${fieldKey(i,k)}" type="number" inputmode="${m.unit?'decimal':'numeric'}" min="0" max="${k==='retention'?100:Number.MAX_SAFE_INTEGER}" step="${m.unit?'0.01':'1'}" value="${variants[i].metrics[period][k]??''}" placeholder="—">
          </label>`).join('')}</div>
        </fieldset>`).join('');
      variants.forEach((v,i)=>{
        schedule(i);
        form.elements[fieldKey(i,'publishedAt')].oninput=()=>schedule(i);
      });
    }
    function read() {
      variants.forEach((v,i)=>{
        const input=k=>form.elements[fieldKey(i,k)];
        v.publishedAt=input('publishedAt').value;
        v.link=input('link').value.trim();
        for (const k of Object.keys(measures)) {
          v.metrics[period][k]=input(k).value===''?null:input(k).valueAsNumber;
        }
      });
    }
    fields();
    for(const button of $$('[data-edit]')) button.onclick=()=>{
      if(!form.reportValidity())return;
      read();period=Number(button.dataset.edit);
      for(const b of $$('[data-edit]')) b.setAttribute('aria-pressed',String(b===button));
      fields();
    };
    form.onsubmit=async e=>{
      e.preventDefault();read();
      const submit=form.querySelector('[type=submit]'),error=form.querySelector('.error');
      submit.disabled=true;error.textContent='';
      try {
        const result=await request('/api/batches/'+batch.id,{method:'POST',headers:{'Content-Type':'application/json'},
          body:JSON.stringify({revision:batch.revision,variants})});
        batches=batches.map(b=>b.id===batch.id?result.batch:b);
        hours=period;dialog.close();show(result.batch,'results');notify('Métricas salvas neste computador.');
      } catch(err) {
        error.textContent=err.message;error.scrollIntoView({block:'nearest'});submit.disabled=false;
      }
    };
  }
  function guide() {
    modal('Como testar seus ganchos',`<div class="steps">
      <h3>1. Prepare as três versões</h3><p>Escolha um vídeo de até 3 minutos e 300 MB. Escreva três aberturas curtas ou use “Sugerir com IA”. Confira os fatos e ajuste as frases. Em Design, escolha o estilo e reproduza os primeiros 3 segundos. As três versões usam a mesma aparência.</p>
      <h3>2. Revise e publique</h3><p>Assista aos MP4s no celular. Confira a voz, a imagem e a leitura. Publique manualmente no Instagram com a mesma legenda e configurações semelhantes.</p>
      <h3>3. Registre os Insights</h3><p>Em “Registrar métricas”, informe a data e o horário de cada publicação. Volte após 24, 48 e 72 horas de cada Reel e anote os totais de cada intervalo.</p>
      <h3>4. Compare os resultados</h3><p>Na aba Resultados, escolha uma métrica. Comece pela retenção em 3 segundos, se disponível. Teste o gancho de melhor resultado em outro vídeo antes de tirar conclusões.</p>
      <div class="tip">${icon('drive')}<span>Os testes ficam na pasta renders deste computador. Faça uma cópia dessa pasta para guardar seus vídeos e métricas.</span></div></div>`);
  }


  function createForm(initial) {
    main.innerHTML=`<header class="page-head"><div>
      <h1>Novo teste</h1><p class="meta">Um vídeo, três maneiras de prender a atenção.</p>
      </div>${action('guide','Como funciona','help','plain')}</header>
      <div class="studio">
      <form id="create" novalidate>
        <fieldset id="inputs">
          <div class="studio-pages switch" role="group" aria-label="Editar abertura">
            <button type="button" data-page="content" aria-pressed="true">${icon('edit',16)}Conteúdo</button>
            <button type="button" data-page="design" aria-pressed="false">${icon('layers',17)}Design</button>
          </div>
          <div id="content-fields">
          <label>Nome do teste<input type="text" id="name" placeholder="Ex. Lançamento da coleção" maxlength="100" required></label>
          <div><label class="drop" id="drop" for="source">
            <input type="file" id="source" accept=".mp4,.mov,.webm,.mkv,.avi,.m4v,video/*" required>
            <span class="upload">${icon('upload',22)}</span>
            <span><strong id="filename">Escolher ou arrastar um vídeo</strong>
            <small id="filehint">MP4, MOV, WebM, MKV ou AVI · Até 3 min e 300 MB</small></span>
          </label></div>
          <div>${ReelsStudio.aiMarkup(icon)}
            <div class="hooks">${letters.map((l,i)=>`<label>${label(i)}<input name="hook" maxlength="100" aria-label="Gancho ${l}" placeholder="${['Comece com uma pergunta','Experimente um dado curioso','Mostre o benefício'][i]}" required></label>`).join('')}</div>
            <p class="note">Abertura de 3 segundos. Use até 100 caracteres, sem emojis.</p>
          </div>
          </div>
          <div id="design-fields" hidden>${ReelsStudio.designMarkup()}</div>
          <div><strong>Qualidade de exportação</strong>
            <div class="qualities">
              <label><input type="radio" name="quality" value="high" checked><span>Alta qualidade<small>Mais detalhes</small></span></label>
              <label><input type="radio" name="quality" value="standard"><span>Compacta<small>Arquivos menores</small></span></label>
            </div>
          </div>
          <button type="submit" class="primary generate">${icon('layers')}Gerar três vídeos</button>
        </fieldset>
        <p class="error" role="alert"></p>
        <div id="progress" role="status" hidden></div>
      </form>
      <section class="monitor">
        <div class="monitor-head"><h2>Prévia</h2>
          <div class="switch" role="group" aria-label="Prévia do gancho">${letters.map((l,i)=>`<button type="button" aria-label="Prévia ${l}" data-preview="${i}" aria-pressed="${!i}">${l}</button>`).join('')}</div>
        </div>
        <div class="portrait"><div class="empty-art" aria-hidden="true">
          <svg viewBox="0 0 260 462" preserveAspectRatio="xMidYMid slice">
            <defs><linearGradient id="glow" x1="0" y1="1" x2="1" y2="0">
              <stop stop-color="#4726bf"/><stop offset=".53" stop-color="#8060f2"/><stop offset="1" stop-color="#d7c6ff"/>
            </linearGradient><linearGradient id="film" x2=".8" y2="1"><stop stop-color="#e9defd"/><stop offset="1" stop-color="#9b85ff"/></linearGradient></defs>
            <rect width="260" height="462" fill="url(#glow)"/>
            <g fill="none" stroke="#bdb0ff" stroke-width=".8" opacity=".47">
              ${Array.from({length:18},(_,i)=>`<ellipse cx="213" cy="396" rx="${100+7*i}" ry="${135+6*i}" transform="rotate(${i*2-36} 213 396)"/>`).join('')}
            </g>
            <g transform="translate(130 250) rotate(-11)" stroke-width="1.3">
              <rect x="-60" y="-64" width="94" height="117" rx="17" fill="#4d2ac0" stroke="#bdb1fd" transform="rotate(-13)"/>
              <rect x="-47" y="-60" width="94" height="117" rx="17" fill="#8061ee" stroke="#dad0ff"/>
              <g transform="rotate(14) translate(11 2)"><rect x="-42" y="-52" width="94" height="117" rx="17" fill="url(#film)" stroke="#f5efff"/>
              <path d="M-8-11Q-8-16-3-13L23 4Q27 7 23 10L-3 26Q-8 29-8 24Z" fill="#6545db"/></g>
            </g>
          </svg></div>
          <video playsinline muted controls id="original" hidden></video>
          <img id="overlay" alt="" hidden>
          <p id="file-fallback" hidden>Este navegador não reproduz o original. Você ainda pode gerar os MP4s.</p>
        </div>
        <div class="preview-tools">
          <button type="button" id="replay" aria-pressed="false" disabled>${icon('play',16)}Reproduzir abertura <span>3 s</span></button>
          <p id="style-summary"></p>
          <p class="error" id="preview-error" role="status" hidden></p>
          <small id="model-state">Verificando IA local…</small>
        </div>
      </section></div>`;
    const form=$('#create'),source=$('#source'),original=$('#original'),hooks=$$('input[name=hook]');
    studio=ReelsStudio.mount({form,hooks,source,video:original,icon,esc,request,notify,initial});
    original.onerror=()=>{original.hidden=true;$('#file-fallback').hidden=false;};
    const err=form.querySelector('.error');
    const drop=$('#drop');
    const fileLabel=$('#filename').textContent,fileHelp=$('#filehint').textContent;
    let previousName='';
    source.onchange=()=>{
      const f=source.files[0],name=$('#name');
      studio.changed();
      clearSource();err.textContent='';
      const draft=ReelsStudio.fileDraft(f,name.value,previousName);
      name.value=draft.name;previousName=draft.suggested;
      if(!draft.valid) {
        if(f)err.textContent='Selecione um vídeo válido de até 300 MB.';
        source.value='';original.hidden=true;original.removeAttribute('src');original.load();
        $('#filename').textContent=fileLabel;$('#filehint').textContent=fileHelp;
        $('#file-fallback').hidden=true;$('.empty-art').hidden=false;return;
      }
      $('#filename').textContent=f.name;
      $('#filehint').textContent=`${(f.size/1048576).toFixed(1).replace('.',',')} MB · Clique para trocar`;
      draftUrl=URL.createObjectURL(f);original.src=draftUrl;original.hidden=false;
      $('.empty-art').hidden=true;$('#file-fallback').hidden=true;
      original.onloadedmetadata=()=>{
        if(Number.isFinite(original.duration)&&original.duration>180) err.textContent='O vídeo passa de 3 minutos. Escolha um trecho mais curto.';
      };
    };
    drop.ondragover=e=>{e.preventDefault();drop.classList.add('drag');};
    drop.ondragleave=()=>drop.classList.remove('drag');
    drop.ondrop=e=>{
      e.preventDefault();drop.classList.remove('drag');
      if(busy||source.disabled)return;
      if(e.dataTransfer.files.length!==1){err.textContent='Arraste um vídeo por vez.';return;}
      source.files=e.dataTransfer.files;source.onchange();
    };
    form.onsubmit=async e=>{
      e.preventDefault();if(busy||source.disabled)return;
      const name=$('#name').value.trim(),texts=hooks.map(h=>h.value.trim()),file=source.files[0];
      const quality=form.elements.quality.value;
      const invalid=(message,field)=>{
        studio.content();err.textContent=message;
        field.focus();notify(message);
      };
      if(!file || !file.size || file.size>300*1024*1024 || (Number.isFinite(original.duration)&&original.duration>180)) {
        return invalid('Escolha um vídeo de até 3 minutos e 300 MB.',source);
      }
      if(!name||texts.some(h=>!h))return invalid('Preencha o nome e os três ganchos.',!name?$('#name'):hooks[texts.indexOf('')]);
      if(new Set(texts.map(t=>t.toLocaleLowerCase('pt-BR'))).size<3) {
        return invalid('Use um texto diferente para cada gancho.',hooks[0]);
      }
      original.pause();err.textContent='';busy=true;$('#inputs').disabled=true;
      progress('Preparando o vídeo…');
      try {
        const job=await request('/render',{method:'POST',body:file,headers:{
          'X-Reels-Hooks':encodeURIComponent(JSON.stringify(texts)),
          'X-Reels-Style':encodeURIComponent(JSON.stringify(studio.style())),
          'X-Reels-Name':encodeURIComponent(name),'X-Reels-Quality':quality
        }});
        try {localStorage.setItem('reels-job',job.id);} catch {}
        await follow(job.id);
      } catch(error) {jobError(error);}
    };
  }
  function progress(msg) {
    const p=$('#progress');
    p.hidden=false;p.innerHTML=`<span class="spinner"></span><span>${esc(msg)}<small>Mantenha o servidor local aberto.</small></span>`;
  }
  function forgetJob() {
    try {localStorage.removeItem('reels-job');} catch {}
  }
  function jobError(error) {
    busy=false;
    if(error.status===404) forgetJob();
    if($('#inputs')) {
      $('#inputs').disabled=false;$('#progress').hidden=true;
      $('#create .error').textContent=error.message;
    } else {
      show(batches[0]||null);notify(error.message);
    }
  }
  async function follow(id) {
    busy=true;
    for(;;) {
      let job;
      try {job=await readProgress(id,request);}
      catch(err) {
        if(err.status===404) throw err;
        const output=$('#progress');
        output.hidden=false;
        output.innerHTML='<span>Não foi possível consultar o progresso. Confira se o servidor está aberto.</span>'+
          action('resume','Retomar acompanhamento','arrow');
        output.querySelector('button').onclick=()=>{
          progress('Consultando o teste em andamento…');
          follow(id).catch(jobError);
        };
        return;
      }
      if(job.status==='ready') {
        busy=false;forgetJob();
        batches=[job.batch,...batches.filter(b=>b.id!==id)];hours=24;metric='retention';
        show(job.batch);notify('Os três vídeos estão prontos.');return;
      }
      if(job.status==='error') {forgetJob();throw Error(job.error);}
      progress(`Gerando o gancho ${letters[job.current-1]} (${job.current} de 3)…`);
      await delay(1100);
    }
  }
  document.addEventListener('click',e=>{
    const el=e.target.closest('button');if(!el || el.disabled)return;
    const {action:cmd,id,play,period}=el.dataset;
    if(cmd==='close'||cmd==='cancel') {dialog.close();return;}
    if(cmd==='guide') {menu(false);guide();return;}
    if(busy && (id||cmd==='new'||cmd==='demo')){menu(false);notify('Aguarde a geração dos três vídeos.');return;}
    if(id||cmd==='new'||cmd==='demo') {
      if(($('#source')?.files.length || $('#context')?.value || $$('input[name=hook]').some(h=>h.value)) &&
         !confirm('Sair sem gerar os vídeos? O formulário será descartado.'))return;
      metric='retention';hours=24;
      if(id) show(batches.find(b=>b.id===id));else if(cmd==='new')show(null);else show(demo,'results');
      return;
    }
    if(cmd==='videos'||cmd==='results')show(selected,cmd);
    if(cmd==='reuse') {show(null,'videos',selected.style);notify('Estilo aplicado ao novo teste.');}
    if(cmd==='metrics')metricsForm();
    if(cmd==='export')exportCSV();
    if(play!==undefined)player(Number(play));
    if(period) {hours=Number(period);results();$(`[data-period="${hours}"]`).focus({preventScroll:true});}
    if(cmd==='retry')init();
  });
  async function init() {
    try {
      batches=(await request('/api/batches')).batches;
      let id;
      try {id=localStorage.getItem('reels-job');} catch {}
      if(/^[a-f0-9]{32}$/.test(id)) {
        sidebar();main.innerHTML='<h1>Gerando vídeos</h1><div id="progress" role="status"></div>';
        try {await follow(id);} catch(err) {jobError(err);}
      } else show(batches[0]||null);
    }catch(err) {
      main.innerHTML=`<h1>Não foi possível abrir os testes</h1><p class="error" role="alert">${esc(err.message)}</p>${action('retry','Tentar novamente','arrow')}`;
    }
  }
  init();
}
