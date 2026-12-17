'use strict';

// The same eight properties travel from the controls to the PNG and the three MP4s.
const ReelsStudio=(()=>{
  const presets={
    classic:{layout:'classic',font:'sans',color:'#FFFFFF',background:'#181827',accent:'#B6FF56',animation:'fade',position:'top',size:'m'},
    editorial:{layout:'editorial',font:'serif',color:'#FFF3D9',background:'#37192C',accent:'#FF865E',animation:'rise',position:'top',size:'m'},
    marker:{layout:'marker',font:'impact',color:'#FFFFFF',background:'#142327',accent:'#BAF853',animation:'pop',position:'top',size:'l'},
    minimal:{layout:'minimal',font:'mono',color:'#FFFFFF',background:'#13151E',accent:'#FFD72C',animation:'none',position:'top',size:'m'}
  };
  const names={classic:'Essencial',editorial:'Editorial',marker:'Impacto',minimal:'Minimal'};
  const fonts={sans:'Sans',serif:'Serifada',impact:'Condensada',mono:'Mono'};
  const animations={none:'Estático',fade:'Dissolver',rise:'Deslizar',pop:'Pulso'};
  const positions={top:'Topo',middle:'Centro',bottom:'Base'};
  function contrast(a,b) {
    function luminance(hex) {
      const channels=hex.slice(1).match(/../g).map(pair=>{
        const x=parseInt(pair,16)/255;
        return x<=.04045?x/12.92:((x+.055)/1.055)**2.4;
      });
      return channels.reduce((sum,x,i)=>sum+x*[.2126,.7152,.0722][i],0);
    }
    const v=[luminance(a),luminance(b)];
    return (Math.max(...v)+.05)/(Math.min(...v)+.05);
  }
  function pose(type,t) {
    const opacity=t>=3?0:type==='none'?1:Math.max(0,Math.min(1,t/.28,(3-t)/.2));
    const y=type==='rise'?4*Math.max(1-t/.35,0)**3:0;
    let scale=1;
    if(type==='pop'&&t<.35){
      const u=Math.max(0,(t-.2)/.15);
      scale=t<.2?1.06-.26*(1-t/.2)**2:1.06-.06*u*u*(3-2*u);
    }
    return {opacity,y,scale};
  }
  function mergeHooks(current,suggestions,target) {
    return current.map((h,i)=>target==='all'||i===target?suggestions[i]:h);
  }
  function fileDraft(file,name,previous='') {
    const valid=!!file && file.size>0 && file.size<=300*1024*1024;
    const suggested=valid?file.name.replace(/\.[^.]+$/,'').slice(0,100):'';
    return {valid,suggested,name:name.trim() && name!==previous?name:suggested};
  }
  function lockAnalysis({source,context,generate},locked) {
    for(const field of [source,context,generate])field.disabled=locked;
  }
  const group=(key,title,choices)=>`<div class="design-field">
      <strong>${title}</strong><div class="choices ${key}" role="group" aria-label="${title}">
      ${Object.entries(choices).map(([k,v])=>`<button type="button" data-option="${key}" data-value="${k}" aria-pressed="false">
        ${key==='font'?'<span aria-hidden="true">Aa</span>':''}${key==='position'?'<span class="place" aria-hidden="true"></span>':''}${v}</button>`).join('')}
    </div></div>`;
  function designMarkup() {
    return `<div class="section-line"><strong>Estilos prontos</strong><button type="button" class="text-link" id="restore">Restaurar estilo</button></div>
      <div class="templates" role="group" aria-label="Estilos prontos">${Object.entries(names).map(([k,v])=>`
        <button type="button" data-preset="${k}" aria-pressed="false"><span class="mini-art ${k}" aria-hidden="true"><span>Aa</span></span>${v}</button>`).join('')}</div>
      ${group('font','Fonte',fonts)}
      <div class="design-field">
        <div class="section-line"><strong>Cores</strong><small id="contrast"></small></div>
        <div class="swatches">${['color','background','accent'].map((key,i)=>`<div class="swatch" data-color="${key}">
          <label><span>${['Texto','Fundo','Destaque'][i]}</span><input type="color" aria-label="Escolher cor de ${['texto','fundo','destaque'][i]}"></label>
          <input type="text" aria-label="Hexadecimal de ${['texto','fundo','destaque'][i]}" maxlength="7" spellcheck="false">
        </div>`).join('')}</div>
        <p id="contrast-warning" class="note" role="status" hidden>O texto pode sumir no fundo. Aumente o contraste entre as cores.</p>
      </div>
      <div class="alignment">${group('size','Tamanho',{s:'P',m:'M',l:'G'})}${group('position','Posição',positions)}</div>
      ${group('animation','Animação de entrada',animations)}
      <small>O estilo vale para os três ganchos. Só o texto muda entre os vídeos.</small>`;
  }
  function aiMarkup(icon) {
    return `<div class="ai-box">
      <div class="ai-head"><strong>Ganchos de abertura</strong>
        <button class="ai-run" type="button" id="suggest">${icon('spark',17)}<span>Sugerir com IA</span></button>
      </div>
      <details id="extra"><summary>Adicionar contexto <span>(opcional)</span></summary>
        <label for="context" class="sr-only">Contexto para a IA</label>
        <textarea id="context" rows="3" maxlength="800" placeholder="Ex. O vídeo mostra como ajustar a moagem para evitar café amargo."></textarea>
        <small>Descreva o assunto ou o público. Você também pode pedir ideias só com esse resumo.</small>
      </details>
      <div id="ai-status" role="status"></div>
      <div id="ideas" hidden></div>
    </div>`;
  }
  function mount({form,hooks,source,video,icon,esc,request,notify,initial}) {
    const get=s=>form.ownerDocument.querySelector(s);
    const all=s=>Array.from(form.ownerDocument.querySelectorAll(s));
    const main=form.closest('main');
    const picture=get('#overlay');
    const player=get('#replay');
    const cache=new Map();
    const hints=['O que muda em 3 segundos?','Um detalhe faz a diferença','Veja por onde começar'];
    const reduced=matchMedia('(prefers-reduced-motion: reduce)');
    let style={...(initial||presets.classic)},current=0,disposed=false;
    let serial=0,debounce,controller,frame=0,focusedReplay=false;
    let analysis,analysisNo=0,clock;
    const status=get('#ai-status'), ideas=get('#ideas'), run=get('#suggest'), context=get('#context');
    const busyAI=on=>{
      run.disabled=on;
      lockAnalysis({source,context,generate:form.querySelector('.generate')},on);
      run.querySelector('span').textContent=on?'Analisando…':ideas.hidden?'Sugerir com IA':'Novas sugestões';
      run.classList.toggle('waiting',on);
    };
    function panel(tab) {
      for(const button of all('[data-page]')) button.setAttribute('aria-pressed',String(button.dataset.page===tab));
      get('#content-fields').hidden=tab!=='content';
      get('#design-fields').hidden=tab!=='design';
      main.classList.toggle('designing',tab==='design');
    }
    for(const button of all('[data-page]'))button.onclick=()=>panel(button.dataset.page);
    function applyPose(t) {
      const {opacity,y,scale}=pose(style.animation,t);
      picture.style.opacity=String(opacity);
      picture.style.transform=`translateY(${y}%) scale(${scale})`;
      picture.style.transformOrigin='50% '+({top:'16%',middle:'50%',bottom:'75%'})[style.position];
    }
    function cancelPlay() {
      cancelAnimationFrame(frame);
      focusedReplay=false;
      video.pause();
      if(video.readyState&&video.currentTime>0)video.currentTime=0;
      player.setAttribute('aria-pressed','false');
      applyPose(1);
    }
    function movieFrame() {
      if(disposed)return;
      if(focusedReplay && (video.ended||video.currentTime>=3)) {cancelPlay();return;}
      applyPose(video.currentTime);
      if(!video.paused)frame=requestAnimationFrame(movieFrame);
    }
    video.onplay=()=>{cancelAnimationFrame(frame);movieFrame();};
    video.onpause=()=>{if(!focusedReplay)applyPose(video.currentTime||1);};
    video.onseeked=()=>applyPose(video.paused&&!video.currentTime?1:video.currentTime);
    video.onended=()=>{if(focusedReplay)cancelPlay();};
    function replay(full=false) {
      cancelPlay();
      if(full && !video.hidden && video.readyState) {
        focusedReplay=true;
        player.setAttribute('aria-pressed','true');
        applyPose(0);
        video.play().catch(()=>{cancelPlay();notify('A prévia do vídeo não iniciou. Use os controles do player.');});
        return;
      }
      const start=performance.now();
      const tick=now=>{
        if(disposed)return;
        const time=(now-start)/1000;
        if(time>=(full?3:.75)){applyPose(1);player.setAttribute('aria-pressed','false');return;}
        applyPose(time);frame=requestAnimationFrame(tick);
      };
      player.setAttribute('aria-pressed','true');
      frame=requestAnimationFrame(tick);
    }
    player.onclick=()=>player.getAttribute('aria-pressed')==='true'?cancelPlay():replay(true);
    const renderError=get('#preview-error');
    async function loadCard(payload,seq,motion) {
      if(disposed||seq!==serial)return;
      try {
        let url=cache.get(payload);
        if(!url){
          controller=new AbortController();
          const res=await fetch('/api/preview',{method:'POST',body:payload,signal:controller.signal,
            headers:{'Content-Type':'application/json'}});
          if(!res.ok) throw Error((await res.json()).error);
          const blob=await res.blob();
          if(disposed||seq!==serial)return;
          url=URL.createObjectURL(blob);
          cache.set(payload,url);
          if(cache.size>12) {
            const first=cache.keys().next().value;
            URL.revokeObjectURL(cache.get(first));cache.delete(first);
          }
        }
        picture.src=url;
        await picture.decode();
        if(disposed||seq!==serial)return;
        picture.hidden=false;renderError.hidden=true;
        if(motion&&!reduced.matches && style.animation!=='none') replay();
        else applyPose(1);
      } catch(error) {
        if(disposed||seq!==serial||error.name==='AbortError')return;
        picture.hidden=true;
        renderError.textContent=error.message.includes('fetch')?'Inicie o servidor local para ver a prévia.':error.message;
        renderError.hidden=false;
      } finally {
        if(seq===serial) {get('.portrait')?.removeAttribute('aria-busy');player.disabled=picture.hidden;}
      }
    }
    function preview(index,delay=0,motion=false) {
      if(disposed)return;
      current=index;cancelPlay();
      for(const button of all('[data-preview]')) button.setAttribute('aria-pressed',String(Number(button.dataset.preview)===index));
      const hook=hooks[index].value.trim()||hints[index];
      const payload=JSON.stringify({hook,style:{...style,animation:'none'}});
      const seq=++serial;clearTimeout(debounce);controller?.abort();
      picture.alt=hook;
      get('.portrait').setAttribute('aria-busy','true');player.disabled=true;
      debounce=setTimeout(()=>loadCard(payload,seq,motion),delay);
    }
    function updateStyle(wait=0,animate=false) {
      for(const b of all('[data-preset]')) b.setAttribute('aria-pressed',String(style.layout===b.dataset.preset));
      for(const b of all('[data-option]')) b.setAttribute('aria-pressed',String(style[b.dataset.option]===b.dataset.value));
      for(const swatch of all('[data-color]')){
        const key=swatch.dataset.color;
        swatch.hidden=key==='accent'&&!['editorial','marker'].includes(style.layout);
        if(key==='background')swatch.querySelector('span').textContent=style.layout==='minimal'?'Contorno':'Fundo';
        for(const field of swatch.querySelectorAll('input'))field.value=style[key];
      }
      const ratio=contrast(style.color,style.background);
      get('#contrast').textContent=`Contraste ${ratio.toFixed(1).replace('.',',')}∶1`;
      get('#contrast-warning').hidden=ratio>=4.5;
      get('#style-summary').textContent=names[style.layout]+' · '+fonts[style.font]+' · '+animations[style.animation];
      preview(current,wait,animate);
    }
    for(const button of all('[data-preset]')) button.onclick=()=>{
      style={...presets[button.dataset.preset]};updateStyle(0,true);
    };
    for(const button of all('[data-option]')) button.onclick=()=>{
      style[button.dataset.option]=button.dataset.value;
      updateStyle(0,button.dataset.option==='animation');
    };
    for(const swatch of all('[data-color]')) {
      const key=swatch.dataset.color;
      const picker=swatch.querySelector('[type=color]'),hex=swatch.querySelector('[type=text]');
      picker.oninput=()=>{style[key]=picker.value.toUpperCase();updateStyle(180);};
      hex.oninput=()=>{
        if(/^#?[\da-f]{6}$/i.test(hex.value.trim())){
          style[key]='#'+hex.value.trim().replace('#','').toUpperCase();updateStyle(150);
        }
      };
      hex.onblur=()=>{if(hex.value!==style[key]){hex.value=style[key];notify('Use seis dígitos hexadecimais, como #FFB655.');}};
      hex.onkeydown=e=>{if(e.key==='Enter'){e.preventDefault();hex.blur();}};
    }
    get('#restore').onclick=()=>{style={...presets[style.layout]};updateStyle(0,true);};
    hooks.forEach((el,i)=>{
      el.oninput=()=>preview(i,220);
      el.onfocus=()=>{if(i!==current||video.currentTime>=3)preview(i);};
    });
    for(const b of all('[data-preview]'))b.onclick=()=>preview(Number(b.dataset.preview),0,true);
    function invalidate() {
      analysisNo++;clearInterval(clock);analysis?.abort();ideas.hidden=true;ideas.replaceChildren();
      status.replaceChildren();busyAI(false);
    }
    function showIdeas(data) {
      const sources={speech:'fala',screen:'texto na tela',context:'contexto',scenes:'pistas visuais'};
      const refs=[['Fala',data.transcript],['Texto na tela',data.screen],['Pistas visuais',data.scenes]].filter(x=>x[1]);
      ideas.innerHTML=`<div class="section-line"><strong>Sugestões da IA</strong><button type="button" data-apply="all" class="text-link">Usar as três</button></div>
        ${data.hooks.map((h,i)=>`<button type="button" class="option-idea" data-apply="${i}" aria-label="Usar no gancho ${letters[i]}: ${esc(h)}">
          <span class="letter v${i}">${letters[i]}</span><span>${esc(h)}</span>${icon('arrow',16)}</button>`).join('')}
        <small>${esc(data.model)} · ${data.sources.map(s=>sources[s]).filter(Boolean).join(', ')}</small>
        ${refs.length?`<details class="sources"><summary>Conferir o que a IA leu</summary>${refs.map(([label,text])=>`<strong>${label}</strong><p>${esc(text)}</p>`).join('')}</details>`:''}`;
      ideas.hidden=false;
      for(const b of ideas.querySelectorAll('[data-apply]'))b.onclick=()=>{
        const target=b.dataset.apply==='all'?'all':Number(b.dataset.apply);
        const previous=hooks.map(h=>h.value);
        const next=mergeHooks(previous,data.hooks,target);
        if(previous.some((h,i)=>h.trim()&&h!==next[i])&&!confirm('Substituir o texto já escrito nos campos escolhidos?'))return;
        hooks.forEach((h,i)=>h.value=next[i]);
        preview(target==='all'?0:target,0,true);
        notify(target==='all'?'Três sugestões aplicadas. Você pode editar cada frase.':'Sugestão aplicada ao gancho '+letters[target]+'.');
      };
    }
    run.onclick=async()=>{
      const file=source.files[0], brief=context.value.trim();
      if(!file&&!brief){
        status.textContent='Escolha o vídeo acima ou descreva o assunto no contexto.';
        get('#extra').open=true;context.focus();return;
      }
      if(file && (file.size>300*1024*1024||!file.size||Number.isFinite(video.duration)&&video.duration>180)){
        status.textContent='Escolha um vídeo de até 3 minutos e 300 MB.';return;
      }
      const seq=++analysisNo;
      analysis=new AbortController();
      const started=Date.now();
      const refresh=()=>status.textContent=(file?'Analisando o vídeo neste computador':'Criando sugestões pelo resumo')+` · ${Math.floor((Date.now()-started)/1000)} s`;
      refresh();clock=setInterval(refresh,1000);busyAI(true);
      try {
        const options=file?{headers:{'Content-Type':'application/octet-stream','X-Reels-Context':encodeURIComponent(brief)},body:file}:
          {headers:{'Content-Type':'application/json'},body:JSON.stringify({context:brief})};
        const data=await request('/api/suggest',{...options,method:'POST',signal:analysis.signal});
        if(disposed||seq!==analysisNo)return;
        status.textContent='';showIdeas(data);
      }catch(err){
        if(disposed||seq!==analysisNo)return;
        status.textContent=err.message;
        if(err.message.includes('contexto'))get('#extra').open=true;
      }finally{if(!disposed&&seq===analysisNo){clearInterval(clock);busyAI(false);}}
    };
    context.oninput=invalidate;
    request('/api/ai').then(info=>{
      if(disposed)return;
      const service=get('#model-state');
      const available=[info.transcription?'fala':'',info.screen?'texto na tela':''].filter(Boolean);
      service.textContent=info.model?'IA local · '+(available.join(' e ')||'resumo manual'):'IA local indisponível';
      service.title=info.model?'Ollama '+info.model:'Abra o Ollama com qwen3:4b para sugerir ganchos.';
      service.classList.toggle('ready',!!info.model);
    }).catch(()=>{if(!disposed)get('#model-state').textContent='IA local indisponível';});
    updateStyle();
    return {
      style:()=>({...style}),content:()=>panel('content'),
      changed:()=>{invalidate();preview(current);},
      destroy:()=>{disposed=true;invalidate();cancelAnimationFrame(frame);clearTimeout(debounce);controller?.abort();video.pause();
        for (const u of cache.values())URL.revokeObjectURL(u);cache.clear();main.classList.remove('designing');}
    };
  }
  return {presets,names,fonts,animations,contrast,pose,mergeHooks,fileDraft,lockAnalysis,designMarkup,aiMarkup,mount};
})();
if(typeof module!=='undefined')module.exports=ReelsStudio;
