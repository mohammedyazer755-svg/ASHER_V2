'use strict';
(() => {
 const $ = id => document.getElementById(id);
 let bridge = null, snapshot = null, connected = false, submitting = false, signature = '', voiceMode = 'hands_free', pttHeld = false, streamedTurn = null, pendingPrompt = '';
 const input = $('message'), messages = $('messages');
 const escapeHtml = value => window.AsherMarkdown.escapeHtml(value);
 const renderMarkdown = value => window.AsherMarkdown.render(value);
 document.querySelectorAll('button,textarea,input,select,[role="meter"]').forEach(control => {
  const name=control.getAttribute('aria-label') || control.title || control.textContent.trim() || 'Message Asher';
  control.setAttribute('aria-label',name);
  control.setAttribute('aria-description',control.getAttribute('aria-description') || control.title || `${name}. Tab or Shift+Tab moves focus. Enter activates buttons.`);
 });
 function controls() {
  const blocked = !connected || !snapshot || snapshot.stopped;
  input.disabled = blocked;
  $('send').disabled = blocked || submitting || snapshot?.busy || !input.value.trim();
  $('voice').disabled = blocked;
  $('cancel-task').disabled = !connected;
  $('stop').disabled = !connected || Boolean(snapshot?.stopped);
 }
 function fitInput() { input.style.height = 'auto'; input.style.height = Math.min(176, Math.max(60, input.scrollHeight)) + 'px'; }
 function focusInput() { input.focus(); }
 function navigate(page) { if (connected) bridge.navigate(page); }
 function actionButton(action, label, payload = '', className = 'recovery-action') {
  const button = document.createElement('button'); button.type='button'; button.className=className;
  button.textContent=label; button.dataset.action=action; button.dataset.payload=payload; return button;
 }
 document.querySelectorAll('[data-page]').forEach(b => b.addEventListener('click', () => navigate(b.dataset.page)));
 document.querySelectorAll('[data-prompt]').forEach(b => b.addEventListener('click', () => { if(input.disabled) return; input.value=b.dataset.prompt;fitInput();controls();focusInput(); }));
 $('chat-nav').onclick = $('session-link').onclick = () => { messages.scrollTop = messages.scrollHeight; focusInput(); };
 $('collapse').onclick = () => { document.body.classList.toggle('collapsed'); $('collapse').setAttribute('aria-label', document.body.classList.contains('collapsed') ? 'Expand sidebar' : 'Collapse sidebar'); };
 $('mode-hands-free').onclick = () => setVoiceMode('hands_free');
 $('mode-ptt').onclick = () => setVoiceMode('push_to_talk');
 function setVoiceMode(mode) {
  voiceMode = mode;
  $('mode-hands-free').setAttribute('aria-pressed', String(mode === 'hands_free'));
  $('mode-ptt').setAttribute('aria-pressed', String(mode === 'push_to_talk'));
  $('voice-label').textContent = mode === 'hands_free' ? (snapshot?.microphone ? 'Stop listening' : 'Talk to Asher') : 'Hold Space to Talk';
  $('voice').title = mode === 'hands_free' ? 'Start hands-free listening' : 'Hold Space or this button to talk';
 }
 window.asherSetVoiceMode = setVoiceMode;
 $('voice').onclick = () => { if (connected && voiceMode === 'hands_free') bridge.toggleVoice(); };
 $('cancel-task').onclick = () => { if(connected) bridge.stopCurrentTask(); };
 const beginPtt = () => { if(!pttHeld && connected && voiceMode === 'push_to_talk' && !$('voice').disabled){pttHeld=true;bridge.startPushToTalk();} };
 const releasePtt = () => { if(pttHeld && connected) bridge.endPushToTalk(); pttHeld=false; };
 $('voice').addEventListener('pointerdown', event => { if(voiceMode!=='push_to_talk')return; event.preventDefault(); $('voice').setPointerCapture(event.pointerId); beginPtt(); });
 $('voice').addEventListener('pointerup', releasePtt);
 $('voice').addEventListener('pointercancel', releasePtt);
 $('voice').addEventListener('lostpointercapture', releasePtt);
 document.addEventListener('keydown', event => { if(event.code==='Space' && !event.repeat && !['TEXTAREA','INPUT'].includes(document.activeElement?.tagName)){beginPtt();if(pttHeld)event.preventDefault();} });
 document.addEventListener('keyup', event => { if(event.code==='Space' && pttHeld){releasePtt();event.preventDefault();} });
 window.addEventListener('blur', releasePtt);
 document.addEventListener('keydown', event => { if(event.key==='Escape' && connected){releasePtt();bridge.stopCurrentTask();} });
 $('stop').onclick = () => { if (connected) bridge.stop(); };
 $('reset').onclick = () => { if (connected) bridge.resetStop(); };
 $('reauth').onclick = () => { if (connected) bridge.verifySession(); };
 $('notice-action').onclick = () => navigate('Confirmation');
 $('jump').onclick = () => { messages.scrollTop = messages.scrollHeight; };
 messages.addEventListener('scroll', () => { $('jump').hidden = messages.scrollHeight-messages.scrollTop-messages.clientHeight < 100; });
 input.addEventListener('input', () => {fitInput();controls();});
 input.addEventListener('keydown', event => {if (event.key==='Enter' && !event.shiftKey && !event.isComposing) {event.preventDefault();$('composer').requestSubmit();}});
 document.addEventListener('keydown', event => { if(event.ctrlKey && event.key.toLowerCase()==='l'){event.preventDefault();focusInput();} });
 $('composer').addEventListener('submit', event => {
  event.preventDefault(); const text = input.value.trim();
  if (!text || $('send').disabled || !bridge) return;
  submitting = true; controls();
  pendingPrompt = text;
  bridge.sendMessage(text, accepted => {
   if(!accepted) pendingPrompt='';
   submitting=false;controls();focusInput();
  });
 });
 function notice(text, error = false, review = false) {
  $('notice-text').textContent = text; $('notice').hidden = !text;
  $('notice').classList.toggle('error', error); $('notice-action').hidden = !review;
 }
 function renderTurns(turns) {
  if (streamedTurn && turns.some(turn => turn.requestId === streamedTurn.requestId)) streamedTurn = null;
  const visibleTurns = [...turns, ...(streamedTurn ? [streamedTurn] : [])];
  const next = JSON.stringify(visibleTurns); if(signature===next)return;
  const bottom = messages.scrollHeight-messages.scrollTop-messages.clientHeight < 100;
  const previous = messages.scrollTop, previousSignature=signature; signature=next;
  document.body.classList.toggle('has-messages', visibleTurns.length>0);
  // User and model text pass through the escaped Markdown renderer.
  const fragment=document.createDocumentFragment();
  visibleTurns.forEach(turn => {
   const user=['you','user'].includes(turn.sender.toLowerCase());
   const article=document.createElement('article');article.className='turn '+(user?'user':'assistant');
   const content=document.createElement('div');content.className=user?'bubble':'answer';
   if(!user){const name=document.createElement('div');name.className='assistant-name';name.textContent=turn.sender;content.append(name);}
   const body=document.createElement('div');body.className='message-body';body.innerHTML=turn.kind==='tool' ? escapeHtml(turn.outcome) : renderMarkdown(turn.message);content.append(body);
   if(turn.kind==='tool'){article.classList.add('tool-outcome');const tool=document.createElement('small');tool.textContent=turn.toolName+' \u00b7 '+turn.status;content.prepend(tool);}
   if(turn.reasoningRoute){const route=document.createElement('small');route.className='reasoning-route';route.textContent=turn.reasoningRoute;content.append(route);}
     article.append(content);
   const extras=document.createElement('div');extras.className='turn-actions';
   (turn.memoryRefs || []).forEach(memory => {
    const reference=document.createElement('div');reference.className='memory-reference';
    const key=document.createElement('span');key.textContent=`Memory referenced: ${memory.key || 'Stored memory'} · ${memory.source || 'unknown source'} · ${Math.round((memory.confidence || 0)*100)}%`;reference.append(key);
    reference.append(actionButton('edit','Correct this memory',memory.memory_id,'memory-action'));
    reference.append(actionButton('delete','Delete',memory.memory_id,'memory-action'));extras.append(reference);
   });
   (turn.recoveryActions || []).forEach(recovery=>extras.append(actionButton(recovery.action,recovery.label,turn.errorTarget || turn.message)));
   if(extras.childElementCount)article.append(extras);
   fragment.append(article);
  });
  messages.replaceChildren(fragment);
  if(bottom || !previousSignature) messages.scrollTop=messages.scrollHeight; else messages.scrollTop=previous;
  $('session-nav').hidden = !turns.length;
  $('session-link').textContent=turns.find(t=>['user','you'].includes(t.sender.toLowerCase()))?.message || 'Current conversation';
 }
 messages.addEventListener('click', event => {
  const recovery=event.target.closest('.recovery-action');
  if(recovery){if(bridge)bridge.recover(recovery.dataset.action,recovery.dataset.payload || '');return;}
  const memory=event.target.closest('.memory-action');
  if(memory){if(bridge)bridge.memoryAction(memory.dataset.action,memory.dataset.payload || '');return;}
  const button = event.target.closest('.copy-code'); if (!button) return;
  const value = button.getAttribute('data-code') || '';
  const legacyCopy = () => {
   const area = document.createElement('textarea'); area.value = value; area.setAttribute('readonly', '');
   area.style.position = 'fixed'; area.style.opacity = '0'; document.body.append(area); area.select();
   const copied = document.execCommand('copy'); area.remove(); return copied ? Promise.resolve() : Promise.reject();
  };
  const copied = navigator.clipboard?.writeText ? navigator.clipboard.writeText(value).catch(legacyCopy) : legacyCopy();
  copied.then(() => { button.textContent = 'Copied'; setTimeout(() => { if (button.isConnected) button.textContent = 'Copy Code'; }, 1200); }).catch(() => { button.textContent = 'Copy failed'; });
 });
 $('notice-actions').addEventListener('click',event=>{
  const button=event.target.closest('.recovery-action');if(button&&bridge)bridge.recover(button.dataset.action,button.dataset.payload || '');
 });
 function update(raw) {
  try { snapshot=JSON.parse(raw); } catch (_) { notice('Could not read assistant status.',true);return; }
  const privacy=snapshot.privacy;
  $('privacy-badge').textContent=privacy?.label || 'Provider status unavailable';
  $('privacy-badge').title=privacy?.description || 'Provider information is unavailable.';
  $('privacy-badge').setAttribute('aria-description',privacy?.description || 'Provider information is unavailable.');
  $('privacy-badge').classList.toggle('cloud',Boolean(privacy?.cloudConfigured));
  Object.entries(snapshot.designTokens || {}).forEach(([key,value]) => document.documentElement.style.setProperty(key,value));
  const level = snapshot.microphone && !snapshot.stopped && Number.isFinite(snapshot.microphoneLevel) ? Math.max(0,Math.min(1,snapshot.microphoneLevel)) : 0;
  $('mic-level').style.transform = `scaleX(${level})`;
  $('mic-meter').setAttribute('aria-valuenow',String(Math.round(level*100)));
  $('mic-state').textContent = snapshot.stopped ? 'Microphone stopped' : snapshot.microphone ? 'Microphone active' : 'Microphone off';
  document.body.classList.toggle('stopped',snapshot.stopped);
  document.body.classList.toggle('mic-active',snapshot.microphone);
  $('state-label').textContent=snapshot.stopped?'Stopped':(['idle','standby','ready'].includes(snapshot.state)?'Ready to help':snapshot.state.replaceAll('_',' ').replace(/^./,c=>c.toUpperCase()));
  $('state-label').title=snapshot.message;
  $('mode-name').textContent=snapshot.reasoningMode==='offline_only'?'Local reasoning only':snapshot.reasoningMode==='cloud_first'?'Cloud first':'Local first';
  $('mode-detail').textContent=snapshot.reasoningMode==='offline_only'?'Cloud reasoning is blocked; explicit web tools use their own policy':'Configured cloud reasoning is approved; each reply shows the route used';
  setVoiceMode(voiceMode);
  const active = Boolean(snapshot.busy || snapshot.microphone || ['listening','transcribing','thinking','executing','observing','speaking','authenticating','wake_detected'].includes(snapshot.state));
  $('cancel-task').classList.toggle('idle', !active);
  $('cancel-task').classList.toggle('active', active);
  $('cancel-task').setAttribute('aria-label', active ? 'Stop active request' : 'Stop (no active request)');
  $('cancel-task').title=active?'Cancel the active request or microphone':'No active request';
  $('voice').setAttribute('aria-pressed',String(snapshot.microphone));
  $('voice-hint').textContent=snapshot.stopped?'Emergency stop is active. Reset it to continue.':snapshot.microphone?'Listening. Say “Hey Asher” to begin.':'Turn on voice when you’re ready to talk.';
  $('reset').hidden=!snapshot.stopped; $('reauth').hidden=snapshot.sessionActive;
  $('pending-count').hidden=!snapshot.pending;
  if(snapshot.stopped) notice('Voice and actions are stopped.',true);
  else if(snapshot.error) notice(snapshot.error,true);
  else if(snapshot.pending) notice('An action needs your approval before it can run.',false,true);
  else if(snapshot.busy) notice('Asher is working on your request…');
  else if(snapshot.state==='error') notice(snapshot.message,true);
  else notice('');
  const noticeActions=$('notice-actions');noticeActions.replaceChildren();
  (snapshot.recovery || []).forEach(item=>noticeActions.append(actionButton(item.action,item.label)));
  if(pendingPrompt && !snapshot.busy){
   const related=(snapshot.turns || []).filter(turn=>!snapshot.requestId || turn.requestId===snapshot.requestId);
   const hasReply=related.some(turn=>['asher','assistant'].includes(turn.sender.toLowerCase()));
   const failed=Boolean(snapshot.error) || related.some(turn=>turn.errorCode || (turn.recoveryActions || []).length);
   if(hasReply || snapshot.error){if(failed && !input.value.trim())input.value=pendingPrompt;if(!failed && input.value.trim()===pendingPrompt)input.value='';pendingPrompt='';fitInput();}
  }
  if (!snapshot.busy && streamedTurn && !snapshot.turns.some(turn => turn.requestId === streamedTurn.requestId)) streamedTurn = null;
  renderTurns(snapshot.turns); controls();
 }
 if (typeof qt!=='undefined' && typeof QWebChannel!=='undefined') {
  new QWebChannel(qt.webChannelTransport, channel => {
   bridge=channel.objects.asher;
   bridge.snapshot.connect(update);
   bridge.tokens.connect((requestId, chunk) => {
   if (!snapshot || !snapshot.busy || !requestId || !chunk) return;
   snapshot.requestId = requestId;
   if (!streamedTurn || streamedTurn.requestId !== requestId) streamedTurn = {sender:'Asher',message:'',kind:'conversation',requestId,streaming:true};
   streamedTurn.message += chunk; renderTurns(snapshot.turns || []);
  });
   connected=true;
   bridge.ready();
   document.body.tabIndex=-1; setTimeout(() => document.body.focus(), 200);
  });
 } else {
  notice('Open ASHER using its desktop launcher to connect voice and commands. This browser view is not connected.',true);
  $('state-label').textContent='Not connected';
  $('voice-hint').textContent='Desktop connection required';
 }
})();
