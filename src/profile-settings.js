// Perfil local: nome usado naturalmente + idade p/ adequacao.
(function(){
 var API='http://127.0.0.1:8000';
 function lang(){return localStorage.getItem('myra-lang')==='en'?'en':'pt-BR';}
 function api(p,o){var r=window.myraAuthFetch?window.myraAuthFetch(API+p,o):fetch(API+p,o);return r.then(function(x){return x.json();});}
 function greet(name){var h=document.querySelector('#welcome h1'),sub=document.getElementById('welcome-subtitle');if(h)h.textContent=lang()==='en'?'What shall we create today?':'O que vamos criar hoje?';if(sub)sub.textContent=lang()==='en'?('Your local agent'+(name?', '+name:'')+'.'):('A tua agente local'+(name?', '+name:'')+'.');}
 function mount(){
  var panel=document.querySelector('[data-settings-panel="general"]');if(!panel||document.getElementById('profile-settings'))return;
  var en=lang()==='en',box=document.createElement('div');box.id='profile-settings';box.className='setting-row';
  box.innerHTML='<div><b>'+(en?'Your profile':'Seu perfil')+'</b><small>'+(en?'Name Myra uses and age for content suitability. Stored only on this computer.':'Nome que a Myra usa e idade para adequação de conteúdo. Guardado só neste computador.')+'</small></div><div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center"><input id="profile-name" maxlength="80" placeholder="'+(en?'What should Myra call you?':'Como a Myra deve chamar você?')+'"><input id="profile-age" type="number" min="3" max="120" style="width:90px" placeholder="'+(en?'Age':'Idade')+'"><button class="primary-button" id="profile-save" type="button">'+(en?'Save profile':'Salvar perfil')+'</button><button class="soft-button" id="profile-erase" type="button">'+(en?'Erase':'Apagar')+'</button><span id="profile-status" role="status"></span></div>';
  panel.insertBefore(box,panel.children[2]||null);
  api('/profile').then(function(d){var p=d.profile||{};box.querySelector('#profile-name').value=p.user_name||'';box.querySelector('#profile-age').value=p.user_age||'';greet(p.user_name);}).catch(function(){});
  box.querySelector('#profile-save').addEventListener('click',function(){var name=box.querySelector('#profile-name').value.trim(),age=Number(box.querySelector('#profile-age').value);api('/profile',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({user_name:name,user_age:age,language:lang()})}).then(function(d){box.querySelector('#profile-status').textContent=d.status==='erro'?d.result:(en?'Saved.':'Salvo.');if(d.profile){localStorage.setItem('myra-user-name',d.profile.user_name||'');greet(d.profile.user_name);}});});
  box.querySelector('#profile-erase').addEventListener('click',function(){api('/settings',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({user_name:null,user_age:null})}).then(function(){box.querySelector('#profile-name').value='';box.querySelector('#profile-age').value='';localStorage.removeItem('myra-user-name');box.querySelector('#profile-status').textContent=en?'Erased.':'Apagado.';});});
 }
 if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',mount);else mount();
})();
