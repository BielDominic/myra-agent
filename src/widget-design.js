// Relogio/estado compacto + brincar mascote ocioso. Persiste local.
(function(){
 const row=document.querySelector('.idle-row'), mascot=document.getElementById('mascot');
 if(!row||!mascot) return;
 const clock=document.createElement('span'); clock.className='widget-clock'; clock.id='widget-clock'; clock.dataset.widgetClock=''; clock.setAttribute('aria-label','Horário');
 const state=document.createElement('span'); state.className='widget-state'; state.id='widget-state'; state.textContent='Pronta';
 // Cabecalho completo sempre (modelo aprovado): mascote, MYRA+estado
 // empilhados, relogio, telefone, minimizar, engrenagem — compacto,
 // expandido e depois de configuracoes -> voltar.
 const brand=row.querySelector('.widget-brand');
 if(brand){brand.appendChild(state);brand.after(clock);}
 else{mascot.after(clock);clock.after(state);}
 // Relogio faz parte do cabecalho: sempre visivel e a atualizar
 // (sem toggle para o esconder; valor antigo 'off' e ignorado).
 let showClock=true;
 let play=localStorage.getItem('myra-play-mascot')!=='off';
 let activity=null, timer=null;
 const tick=()=>{const d=new Date();const t=String(d.getHours()).padStart(2,'0')+':'+String(d.getMinutes()).padStart(2,'0');document.querySelectorAll('[data-widget-clock]').forEach(el=>{if(timer&&el===clock)return;if(el.textContent!==t)el.textContent=t;});};
 tick(); setInterval(tick,1000);
 const labels={idle:'Pronta',listening:'Ouvindo',thinking:'Pensando',working:'A trabalhar',waiting:'Precisa de você',paused:'Pausada',success:'Concluído',error:'Erro',sleeping:'Dormindo'};
 const syncState=()=>{const s=mascot.querySelector('myra-orb')?.dataset.state||'idle';if(!timer&&!activity){const novo=labels[s]||'Pronta';if(state.textContent!==novo){state.textContent=novo;window.myraSyncWidgetSize?.();}}document.body.dataset.mascotState=s;};
 new MutationObserver(syncState).observe(mascot,{attributes:true,subtree:true,attributeFilter:['data-state','class']}); syncState();
 // Settings toggles inserted after compact row
 const compactBtn=document.getElementById('btn-compact');
 function addToggle(id,name,desc,get,set){
   if(document.getElementById(id)||!compactBtn) return;
   const wrap=document.createElement('div');wrap.className='set-control-row';
   wrap.innerHTML=`<div class="set-copy"><span class="set-name">${name}</span><span class="set-description">${desc}</span></div><button class="set-btn set-btn-small" id="${id}" type="button"></button>`;
   compactBtn.closest('.set-control-row')?.after(wrap);
   const b=wrap.querySelector('button'); const paint=()=>{b.textContent=get()?'Ativado':'Desativado';b.setAttribute('aria-pressed',String(get()));};
   b.onclick=()=>{set(!get());paint();}; paint();
 }
 function applyClock(){document.body.dataset.showClock=showClock?'on':'off';localStorage.setItem('myra-show-clock',showClock?'on':'off');window.dispatchEvent(new Event('myra-clock-visibility'));window.myraSyncWidgetSize?.();}
 addToggle('btn-play-mascot','Brincar com o mascote','Reações ao clicar e puxar quando ocioso (não ativa o microfone)',()=>play,v=>{play=v;localStorage.setItem('myra-play-mascot',v?'on':'off');});
 applyClock();
 // Play only idle, no music dance priority, reduced motion respected in CSS
 let down=null,moved=0,holdTimer=null,lastX=0,shake=0;
 const canPlay=()=>play && (document.body.dataset.mascotState||'idle')==='idle' && document.body.dataset.musicPlaying!=='on';
 const clear=()=>{mascot.classList.remove('play-squash','play-stretch','play-hold');mascot.style.transform='';clearTimeout(holdTimer);};
 mascot.addEventListener('pointerdown',e=>{if(!canPlay()||e.button!==0)return;down={x:e.clientX,y:e.clientY,t:Date.now()};moved=0;lastX=e.clientX;shake=0;
   holdTimer=setTimeout(()=>{if(down&&moved<4)mascot.classList.add('play-hold');},450);});
 mascot.addEventListener('pointermove',e=>{if(!down||!canPlay())return;const dx=e.clientX-down.x,dy=e.clientY-down.y;moved=Math.max(moved,Math.hypot(dx,dy));
   if(Math.sign(e.clientX-lastX)!==0 && Math.abs(e.clientX-lastX)>18)shake++; lastX=e.clientX;
   if(moved>5){mascot.classList.remove('play-hold');mascot.classList.add('play-stretch');mascot.style.transform=`translate(${dx*.35}px,${dy*.35}px) scale(${1+Math.min(.25,Math.abs(dx)/220)},${1-Math.min(.18,Math.abs(dy)/260)}) rotate(${dx*.04}deg)`;}});
 const release=()=>{if(!down)return;const wasMoved=moved>5,wasShake=shake>=3;down=null;clear();
   if(!canPlay())return;
   mascot.classList.add(wasShake?'play-dizzy':wasMoved?'play-bounce':'play-squash');
   setTimeout(()=>mascot.classList.remove('play-dizzy','play-bounce','play-squash'),950);};
 mascot.addEventListener('pointerup',release);mascot.addEventListener('pointercancel',()=>{down=null;clear();});

 // Cronometro/timer: substitui o horario (compacto e expandido), volta no fim.
 let timerInt=null;
 const tBtns=document.createElement('span'); tBtns.className='widget-timer-btns'; tBtns.hidden=true;
 tBtns.innerHTML='<button type="button" id="timer-pause" aria-label="Pausar cronômetro">❚❚</button><button type="button" id="timer-restart" aria-label="Reiniciar cronômetro">↺</button><button type="button" id="timer-cancel" aria-label="Cancelar cronômetro">×</button>';
 clock.after(tBtns);
 const fmt=ms=>{let s=Math.max(0,Math.ceil(ms/1000));const h=Math.floor(s/3600);s%=3600;const m=Math.floor(s/60);const ss=String(s%60).padStart(2,'0');return h?h+':'+String(m).padStart(2,'0')+':'+ss:m+':'+ss;};
 function timerPaint(){
   if(!timer)return;
   const now=Date.now();
   const left=timer.mode==='down'?(timer.paused?timer.left:timer.end-now):(timer.paused?timer.elapsed:now-timer.start);
   const txt=fmt(left); if(clock.textContent!==txt){const mudou=clock.textContent.length!==txt.length;clock.textContent=txt;if(mudou)window.myraSyncWidgetSize?.();}
   // verde -> amarelo -> laranja -> vermelho perto do fim
   let cor='verde';
   if(timer.mode==='down'&&timer.total>0){const f=left/timer.total;cor=f<=0.05||left<=10000?'vermelho':f<=0.15||left<=30000?'laranja':f<=0.35||left<=60000?'amarelo':'verde';}
   clock.dataset.timerColor=cor;
   state.textContent=timer.paused?'Pausado':(timer.label||'Cronômetro');
   if(timer.mode==='down'&&!timer.paused&&left<=0)timerFinish();
 }
 function timerShow(){document.body.dataset.timer='on';window.myraSyncWidgetSize?.();tBtns.hidden=false;clock.setAttribute('aria-label','Tempo do cronômetro');timerPaint();clearInterval(timerInt);timerInt=setInterval(timerPaint,250);}
 function timerHide(){document.body.dataset.timer='off';window.myraSyncWidgetSize?.();tBtns.hidden=true;delete clock.dataset.timerColor;clock.setAttribute('aria-label','Horário');clearInterval(timerInt);localStorage.removeItem('myra-widget-timer');tick();syncState();}
 function timerFinish(){const cb=timer?.onFinish,label=timer?.label||'Cronômetro';timer=null;timerHide();
   if(window.myraBalloonShow)window.myraBalloonShow(label+' terminou!');
   try{const ctx=new AudioContext(),o=ctx.createOscillator(),g=ctx.createGain();o.frequency.value=880;g.gain.value=.08;o.connect(g).connect(ctx.destination);o.start();o.stop(ctx.currentTime+.35);}catch(_){}
   cb?.();}
 function timerStart(segundos,label,onFinish){
   if(segundos>0){timer={mode:'down',total:segundos*1000,end:Date.now()+segundos*1000,label:label||'Timer',onFinish};}
   else{timer={mode:'up',start:Date.now(),elapsed:0,label:label||'Cronômetro',onFinish};}
   localStorage.setItem('myra-widget-timer',JSON.stringify({mode:timer.mode,end:timer.end,start:timer.start,total:timer.total,label:timer.label}));
   timerShow(); return true;}
 function timerPauseToggle(){
   if(!timer)return;
   const now=Date.now();
   if(timer.paused){timer.paused=false;if(timer.mode==='down')timer.end=now+timer.left;else timer.start=now-timer.elapsed;}
   else{timer.paused=true;if(timer.mode==='down')timer.left=Math.max(0,timer.end-now);else timer.elapsed=now-timer.start;}
   tBtns.querySelector('#timer-pause').textContent=timer.paused?'▶':'❚❚';
   tBtns.querySelector('#timer-pause').setAttribute('aria-label',timer.paused?'Continuar cronômetro':'Pausar cronômetro');
   timerPaint();}
 function timerRestart(){
   if(!timer)return false;
   const now=Date.now(); timer.paused=false;
   if(timer.mode==='down'){timer.end=now+timer.total;timer.left=timer.total;}
   else{timer.start=now;timer.elapsed=0;}
   const pb=tBtns.querySelector('#timer-pause'); pb.textContent='❚❚'; pb.setAttribute('aria-label','Pausar cronômetro');
   localStorage.setItem('myra-widget-timer',JSON.stringify({mode:timer.mode,end:timer.end,start:timer.start,total:timer.total,label:timer.label}));
   timerShow(); return true;}
 function timerCancel(){timer=null;timerHide();}
 tBtns.querySelector('#timer-pause').onclick=e=>{e.stopPropagation();timerPauseToggle();};
 tBtns.querySelector('#timer-restart').onclick=e=>{e.stopPropagation();timerRestart();};
 tBtns.querySelector('#timer-cancel').onclick=e=>{e.stopPropagation();timerCancel();};
 // restaurar apos reabrir
 try{const sv=JSON.parse(localStorage.getItem('myra-widget-timer')||'null');
   if(sv&&(sv.mode==='up'||sv.end>Date.now())){timer={mode:sv.mode,end:sv.end,start:sv.start,total:sv.total,label:sv.label};timerShow();}
   else if(sv)localStorage.removeItem('myra-widget-timer');}catch(_){}
 // pedir a Myra: "crie um cronometro de 10 minutos", "timer 30 segundos", "pausar/cancelar cronometro"
 function parseTimer(texto){
   const t=texto.toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g,'');
   if(!/(cronometro|timer|temporizador|contagem)/.test(t))return null;
   if(/(reinici|recomec|reset|zerar|zera o|de novo)/.test(t)&&timer)return{acao:'reiniciar'};
   if(/(paus|parar|para o)/.test(t)&&timer)return{acao:'pausar'};
   if(/(cancel|encerr|deslig|apag)/.test(t))return{acao:'cancelar'};
   if(/(continu|retom|volta)/.test(t)&&timer?.paused)return{acao:'pausar'};
   let seg=0;const hm=t.match(/(\d+(?:[.,]\d+)?)\s*(h|hora|horas)\b/);const mm=t.match(/(\d+(?:[.,]\d+)?)\s*(min|minuto|minutos|m)\b/);const sm=t.match(/(\d+(?:[.,]\d+)?)\s*(seg|segundo|segundos|s)\b/);
   if(hm)seg+=parseFloat(hm[1].replace(',','.'))*3600;
   if(mm)seg+=parseFloat(mm[1].replace(',','.'))*60;
   if(sm)seg+=parseFloat(sm[1].replace(',','.'));
   const colon=t.match(/\b(\d{1,2}):(\d{2})(?::(\d{2}))?\b/);
   if(!seg&&colon)seg=colon[3]?(+colon[1]*3600+ +colon[2]*60+ +colon[3]):(+colon[1]*60+ +colon[2]);
   return{acao:'iniciar',segundos:seg};
 }
 function timerCommand(texto){
   const cmd=parseTimer(texto||''); if(!cmd)return false;
   if(cmd.acao==='reiniciar')timerRestart();
   else if(cmd.acao==='pausar')timerPauseToggle();
   else if(cmd.acao==='cancelar')timerCancel();
   else timerStart(cmd.segundos,cmd.segundos?'Timer':'Cronômetro');
   return true;}
 document.getElementById('quick-ask')?.addEventListener('submit',e=>{
   const input=document.getElementById('quick-ask-input');
   if(!timerCommand(input?.value||''))return;
   e.preventDefault();e.stopImmediatePropagation();
   if(input)input.value='';
 },true);
 window.myraTimer={start:timerStart,pause:timerPauseToggle,restart:timerRestart,cancel:timerCancel,command:timerCommand,get active(){return !!timer}};

 // Reflexo da atividade manual/navegador: acao real (ferramenta+fase do
 // backend) vira rotulo+cor no compacto e chip no expandido/pill.
 const ACT={
  navegando:{label:'Navegando',icon:'◎',cor:'#60a5fa'},
  clicando:{label:'Clicando',icon:'✦',cor:'#a78bfa'},
  digitando:{label:'Digitando',icon:'⌨',cor:'#22d3ee'},
  lendo:{label:'Lendo página',icon:'≣',cor:'#2dd4bf'},
  rolando:{label:'Rolando página',icon:'↕',cor:'#38bdf8'},
  aguardando:{label:'Aguardando',icon:'…',cor:'#facc15'},
  pensando:{label:'Pensando',icon:'◐',cor:'#e5e7eb'},
  trabalhando:{label:'A trabalhar',icon:'⚙',cor:'#93c5fd'},
  pausada:{label:'Pausada',icon:'❚❚',cor:'#9ca3af'},
  erro:{label:'Erro',icon:'!',cor:'#f87171'},
  concluido:{label:'Concluído',icon:'✓',cor:'#34d399'},
 };
 function classifyActivity(task){
   if(!task||!task.task_id||task.dispensada)return null;
   const f=task.fase||'', t=(task.ferramenta||task.passo_atual||'').toLowerCase();
   if(f==='falhou')return'erro';
   if(f==='concluida')return'concluido';
   if(f==='cancelada')return null;
   if(f==='pausada')return'pausada';
   if(f==='aguardando_aprovacao'||f==='aguardando_resposta')return'aguardando';
   if(f==='recebida'||f==='planejando')return'pensando';
   if(/click|double_click|right_click/.test(t))return'clicando';
   if(/type|press_key|hotkey/.test(t))return'digitando';
   if(/scroll/.test(t))return'rolando';
   if(/read|get_tabs|get_current_url|structured|screenshot|see|vision|screen/.test(t))return'lendo';
   if(/wait|aguard/.test(t))return'aguardando';
   if(/browser|navigate|new_tab|search_google|web_|open_url|youtube/.test(t))return'navegando';
   if(f==='executando')return'trabalhando';
   return null;
 }
 const chip=document.createElement('span');chip.className='widget-activity-chip';chip.id='widget-activity-chip';chip.hidden=true;
 document.querySelector('.view-running .header')?.appendChild(chip);
 const chipIdle=chip.cloneNode();chipIdle.id='widget-activity-chip-idle';
 document.querySelector('.idle-row')?.appendChild(chipIdle);
 function reflectActivity(task){
   const kind=classifyActivity(task); activity=kind;
   document.body.dataset.activity=kind||'off';
   const a=kind?ACT[kind]:null;
   document.body.style.setProperty('--activity-cor',a?a.cor:'transparent');
   for(const c of[chip,chipIdle]){c.hidden=!a||kind==='pensando'||kind==='trabalhando';if(a){c.textContent=a.icon+' '+a.label;c.style.color=a.cor;c.style.borderColor=a.cor+'66';}}
   if(a&&!timer&&state.textContent!==a.label)state.textContent=a.label;
   window.myraSyncWidgetSize?.(); // ponto/cor do estado mudam a largura
   if(!a)syncState();
   return kind;
 }
 window.myraActivityReflect=reflectActivity;
 window.myraActivity={classify:classifyActivity,reflect:reflectActivity,labels:ACT,get current(){return activity}};
 window.myraWidgetDesign={timer:window.myraTimer,get showClock(){return showClock},get play(){return play}};
 // Completo opcao 5 (ilha dinamica): cartao Hoje + chips reais.
 // Botoes pedem a Myra pelo mesmo quick-ask (sem dados inventados);
 // Buscar musica abre a busca (so entao), Comentar foca o prompt.
 const pedir=(texto)=>{const form=document.getElementById('quick-ask'),input=document.getElementById('quick-ask-input');
   if(!form||!input)return; input.value=texto;
   form.dispatchEvent(new Event('submit',{bubbles:true,cancelable:true}));};
 document.querySelectorAll('[data-hoje]').forEach(b=>b.addEventListener('click',()=>pedir(b.dataset.hoje)));
 document.getElementById('chip-buscar-musica')?.addEventListener('click',()=>{
   document.body.dataset.musicOpen='on';
   window.dispatchEvent(new CustomEvent('myra-music-open',{detail:{open:true}}));
   setTimeout(()=>document.getElementById('music-search-input')?.focus(),60);});
 document.querySelectorAll('[data-running-head]').forEach(b=>b.addEventListener('click',()=>document.getElementById(b.dataset.runningHead)?.click()));
 document.getElementById('chip-comentar')?.addEventListener('click',()=>
   document.getElementById('quick-ask-input')?.focus());
// Foco residual: clicar num controlo (play, olho, engrenagem...)
// nao deixa o foco preso nele — senao Espaco/Enter reativam o
// player/botao sem o utilizador querer. So clique de ponteiro
// (detail>0) desfoca; navegacao por teclado (Tab+Espaco) continua
// a funcionar, e escrever/enviar no composer nao e afetado.
let __focoPorClique = null;
document.addEventListener("click", (e) => {
    const botao = e.target.closest?.("button");
    if (!botao || e.detail === 0) return;
    __focoPorClique = botao;
    setTimeout(() => {
        if (document.activeElement === botao) botao.blur();
    }, 0);
}, true);
document.addEventListener("keydown", (e) => {
    if (e.key !== " " && e.key !== "Enter") return;
    const botao = e.target.closest?.("button");
    if (botao && botao === __focoPorClique) {
        e.preventDefault();
        botao.blur();
    }
}, true);
})();
