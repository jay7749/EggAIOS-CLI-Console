// SPDX-License-Identifier: Apache-2.0
'use strict';

const pages = [
  ['工作空間', [
    ['chat','✧','AI 聊天中心'], ['develop','⌘','AI 開發中心'], ['compare','⇄','多模型比較'],
    ['tasks','☰','任務管理'], ['progress','◴','開發進度'], ['output','›_','CLI 即時輸出']]],
  ['知識與工具', [
    ['skills','◇','Skill Center'], ['search','⌕','GitHub 開源搜尋'], ['memory','▤','專案記憶']]],
  ['系統管理', [
    ['quota','◒','額度管理'], ['tests','✓','測試與驗收'], ['machines','▣','A／B 電腦管理'],
    ['security','⌾','安全審查'], ['settings','⚙','系統設定']]]
];
const routeList = pages.flatMap(([group, items]) => items.map(([id, icon, label]) => ({id, icon, label, group})));
const providerNames = {codex:'OpenAI Codex',claude:'Claude Code',antigravity:'Google Antigravity',gemini:'Google Gemini',grok:'xAI Grok Build'};
const authNames = {subscription:'會員已驗證',official_oauth:'已登入官方 OAuth',subscription_attested:'會員來源已確認',login_required:'需要登入',unavailable:'無法使用',unsupported_subscription:'不支援個人會員',unverified:'會員來源待驗證',unknown:'未知'};
const modes = {chat:'一般對話',develop:'開發任務',compare:'平行比較',review:'開發與獨立審查',debate:'辯論與融合'};
const statuses = {queued:'排隊中',pending:'待處理',waiting:'等待相依任務',running:'執行中',paused:'已暫停',completed:'已完成',done:'已完成',succeeded:'成功',success:'成功',failed:'失敗',cancelled:'已取消',canceled:'已取消',review:'待審查',awaiting_review:'待合併審查',merged:'已合併',blocked:'受阻',ready:'就緒',pass:'通過',fail:'失敗',skipped:'略過'};
const $ = id => document.getElementById(id);
const esc = value => String(value ?? '').replace(/[&<>"']/g, x => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[x]));
const asText = value => typeof value === 'string' ? value : JSON.stringify(value,null,2) ?? '';
const arr = value => Array.isArray(value) ? value : [];
const display = value => value === null || value === undefined || value === '' ? '未知' : asText(value);
const pre = value => '<pre>'+esc(asText(value))+'</pre>';
const empty = label => '<p class="empty">'+esc(label)+'</p>';
const field = (label,control) => '<label class="field">'+esc(label)+control+'</label>';
const btn = (label,action,ref='',primary=false) => '<button type="button" data-action="'+esc(action)+'" data-ref="'+esc(ref)+'"'+(primary?' class="primary"':'')+'>'+esc(label)+'</button>';
const panel = (title,body,aside='',hero=false) => '<section class="panel'+(hero?' hero':'')+'"><div class="panel-title"><h2>'+esc(title)+'</h2>'+aside+'</div>'+body+'</section>';
const live = id => '<div id="'+id+'"></div>';
const row = content => '<div class="row">'+content+'</div>';
const item = (key,value) => '<dt>'+esc(key)+'</dt><dd>'+esc(display(value))+'</dd>';
const tag = s => '<span class="tag">'+esc(s)+'</span>';
const pair = (left,right) => '<div class="pair">'+left+right+'</div>';
const status = raw => {
  const key=String(raw ?? '').toLowerCase();
  const cls=['pass','completed','done','merged','succeeded','success','ready'].includes(key)?'good':['fail','failed','blocked','rejected','error'].includes(key)?'bad':['paused','running','awaiting_review','review','skipped'].includes(key)?'warn':'';
  return '<span class="status '+cls+'">'+esc(statuses[key] || raw || '未知')+'</span>';
};
const providerName = id => providerNames[id] || id;
const controls = new Map();
statuses.reverted='已回復';
let state=null, page, detailId=null, loading=false, testOutput=null, reviewOutput=null;
let lastStateSignature='', currentDetailSignature='', online=false, detailSeq=0;
let skillHits=[], githubHits=[], skillReview=null;
function notify(text, bad=false) {
  $('notice').textContent=text;
  $('notice').classList.toggle('error',bad);
  $('notice').hidden=!text;
}
async function api(path,body) {
  const response = await fetch('/api/'+path,{method:body===undefined?'GET':'POST',cache:'no-store',
    headers:{'X-Egg-Request':'dashboard',...(body===undefined?{}:{'Content-Type':'application/json'})},
    body:body===undefined?undefined:JSON.stringify(body)});
  let data;
  try {data=await response.json();} catch {throw new Error('伺服器回傳無法解析的資料（HTTP '+response.status+'）');}
  if(!response.ok || data?.error && data.ok===false) throw new Error(asText(data?.detail ?? data?.error ?? response.statusText));
  return data;
}
function render(id,html) {
  const node=$(id);
  if(node && node._html!==html){node.innerHTML=html;node._html=html;}
}
function currentPage(){
  return routeList.find(route=>route.id===location.hash.slice(1)) ?? routeList[0];
}
function nav(){
  $('nav').innerHTML=pages.map(([group,items])=>'<div class="nav-group">'+group+'</div>'+items.map(([id,icon,label])=>'<a href="#'+id+'"'+(page.id===id?' aria-current="page"':'')+'><span class="nav-icon" aria-hidden="true">'+icon+'</span>'+label+'</a>').join('')).join('');
}
function setTheme(mode) {
  document.documentElement.dataset.theme=mode;
  $('theme').textContent=mode==='dark'?'☼ 淺色':'◐ 深色';
  $('theme').setAttribute('aria-label',mode==='dark'?'切換為淺色模式':'切換為深色模式');
  try {localStorage.setItem('egg-theme',mode);} catch {}
}
function remember() {
  if(!page) return;
  const values={};
  document.querySelectorAll('#page form [name]').forEach(el=>{
    if(el.type==='checkbox'){if(el.checked)(values[el.name]??=[]).push(el.value);}
    else values[el.name]=el.value;
  });
  controls.set(page.id,values);
}
function restore(){
  const values=controls.get(page.id) ?? {};
  document.querySelectorAll('#page form [name]').forEach(el=>{
    if(!(el.name in values))return;
    if(el.type==='checkbox')el.checked=values[el.name].includes(el.value);
    else el.value=values[el.name];
  });
}
function navigate() {
  remember();
  page=currentPage();nav();notify('');document.title=page.label+' · EGG AI OS';
  $('title').textContent=page.label;$('breadcrumb').textContent='蛋蛋 AI 統一控制中心　／　'+page.group;
  document.body.classList.remove('nav-open');$('menu').setAttribute('aria-expanded','false');
  $('page').innerHTML=pageFrame();updateLive();restore();window.scrollTo(0,0);
}
function compose(id) {
  const isDev=id==='develop',isCompare=id==='compare';
  const choices=isDev?['develop','review']:isCompare?['compare','debate']:['chat'];
  const taskForm='<form id="compose">'+field('任務內容','<textarea class="prompt" name="prompt" required maxlength="12000" placeholder="'+
    (isDev?'描述要修改的功能與驗收條件…':isCompare?'輸入想交給多個模型比較的問題…':'輸入問題或工作需求…')+'"></textarea>')+
    (choices.length>1?field('協作模式','<select name="mode">'+choices.map(v=>'<option value="'+v+'">'+modes[v]+'</option>').join('')+'</select>'):'<input type="hidden" name="mode" value="'+choices[0]+'">')+
    '<fieldset><legend>指定 Agent（留空時自動路由）</legend><div class="tags" id="agent-checks"></div></fieldset>'+
    (isDev||isCompare?field('主責 Agent（選填）','<select id="lead" name="lead"></select>'):'')+
    (isDev?field('開發專案內允許修改的相對檔名（每行一個）','<textarea name="scope" required placeholder="例如 docs/guide.md"></textarea>')+'<p class="meta">開發目錄為 .local/state/project。每個 Agent 使用獨立工作樹。</p>':'')+
    '<details><summary>任務相依設定</summary>'+field('前置任務 ID（每行一個）','<textarea name="depends"></textarea>')+'</details>'+
    '<div class="actions"><button class="primary" type="submit">'+(isDev?'建立開發任務':isCompare?'開始比較':'送出任務')+'　↗</button></div></form>';
  return live('metrics')+'<div class="grid"><div class="stack">'+panel(isDev?'開發委派':isCompare?'比較工作區':'新對話',taskForm,'',true)+
    panel('最近任務',live('recent'))+'</div><div class="stack">'+panel('Agent 連線狀態',live('providers'),btn('重新偵測','refresh'))+'</div></div>';
}
function pageFrame(){
  if(['chat','develop','compare'].includes(page.id))return compose(page.id);
  switch(page.id){
    case 'tasks':return panel('工作佇列',field('篩選任務','<input id="task-filter" type="search" placeholder="輸入需求、狀態或 ID">')+live('all-tasks'));
    case 'progress':return live('metrics')+'<div class="grid">'+panel('任務進度',live('progress-tasks'))+panel('Git 工作目錄',live('git'))+'</div>';
    case 'output':return panel('選擇任務查看串流',live('output-tasks'))+live('stream');
    case 'skills':return '<div class="stack">'+panel('專案技能',live('installed'))+'<div class="grid">'+panel('搜尋技能庫','<form id="skill-search">'+field('技能關鍵字','<input name="skill_query" required>')+'<button type="submit">搜尋技能</button></form>'+live('skill-hits'))+
      panel('依任務建立技能','<form id="skill-create">'+field('任務說明','<textarea name="skill_task" required></textarea>')+'<button type="submit">建立專案技能</button></form>')+'</div>'+
      panel('下載與審查','<form id="skill-review"><div class="split">'+field('GitHub 儲存庫','<input name="repo" placeholder="owner/repo" required>')+
      field('Skill 資料夾','<input name="path" placeholder="skills/example" required>')+'</div>'+field('版本或 Commit SHA','<input name="ref" placeholder="預設使用 HEAD">')+
      '<button type="submit">送交隔離審查</button></form>'+live('skill-review-result'))+'</div>';
    case 'search':return panel('公開儲存庫','<form id="github-search">'+field('搜尋 GitHub','<input type="search" name="github_query" placeholder="輸入專案名稱或主題" required>')+'<div><button class="primary" type="submit">搜尋</button></div></form>'+live('github-hits'));
    case 'memory':return '<div class="grid">'+panel('新增記憶','<form id="memory"><div class="field">'+field('分類','<select name="kind">'+['需求','開發規則','架構決策','進度','已知問題','待辦','下一個任務','交接摘要','測試結果','使用的 Skills'].map(x=>'<option>'+x+'</option>').join('')+'</select>')+'</div>'+field('內容','<textarea class="prompt" name="body" required></textarea>')+'<button type="submit">儲存記憶</button></form>')+panel('記憶紀錄',live('memory-log'))+'</div>';
    case 'quota':return panel('會員額度與登入狀態','<p class="note">「未知」表示 CLI 尚未回報可驗證的數值。</p>'+live('quota'),btn('重新偵測','refresh'));
    case 'tests':return panel('驗收紀錄',live('test-results'),btn('執行測試','verify','',true));
    case 'machines':return '<div class="grid">'+panel('A 電腦',live('machine'))+panel('B 電腦','<p class="note">預留排程與常駐服務。本機版本尚未連線至 B 電腦。</p>')+'</div>';
    case 'security':return panel('Skill 隔離審查',live('review-list'),btn('讀取審查紀錄','reviews'));
    case 'settings':return '<div class="grid">'+panel('任務執行','<form id="settings">'+field('執行逾時（10–1800 秒）','<input type="number" step="1" min="10" max="1800" name="timeout" id="timeout" required>')+'<button class="primary" type="submit">儲存設定</button></form>')+panel('介面外觀','<p class="note">顯示模式儲存在這個瀏覽器。</p><div class="actions">'+btn('深色','dark')+btn('淺色','light')+'</div>')+'</div>';
  }
}
function taskLine(t,action='detail'){
  return '<button type="button" class="record" data-action="'+esc(action)+'" data-ref="'+esc(t.id)+'">'+pair('<strong>'+esc(t.prompt || t.id)+'</strong>',status(t.status))+'<span class="meta">'+esc(modes[t.mode]||t.mode||'')+' · '+esc(t.created??'')+' · '+esc(t.id)+'</span></button>';
}
function accountControls(p){
  if(!['antigravity','grok'].includes(p.id))return '';
  const operation=state?.provider_ops?.[p.id]??{};
  const pathInfo=p.path_matches?'新開 CMD 可使用 '+p.command:
    p.cmd_path?'CMD 優先找到另一個執行檔：'+p.cmd_path:'新開 CMD 尚未找到此指令';
  const actions=[['install','安裝 CLI'],['login','會員登入'],['relogin','重新登入'],['refresh','重新偵測']];
  return '<div class="account-controls"><dl class="kvs">'+item('執行檔',p.exe_path||'未偵測到')+
    item('指令解析',pathInfo)+item('帳戶狀態',authNames[p.auth]??p.auth)+'</dl><div class="actions">'+
    actions.map(([op,label])=>'<button type="button" data-action="cli-'+op+'" data-ref="'+esc(p.id)+'"'+
      (operation.busy||(['login','relogin'].includes(op)&&!p.installed)?' disabled':'')+'>'+label+'</button>').join('')+
    '</div>'+(operation.message?'<p class="note" role="status">'+esc(operation.message)+'</p>':'')+'</div>';
}
function googleAccount(p){
  if(p.id !== 'antigravity')return '';
  const unavailable='無法取得';
  const groups={'Gemini Models':'Gemini 模型','Claude and GPT models':'Claude 與 GPT 模型'};
  const periods={'Weekly Limit Remaining':'每週額度','5 Hour Limit Remaining':'五小時額度'};
  const time=value=>new Date(value*1000).toLocaleString('zh-TW',{timeZone:'Asia/Taipei',hour12:false});
  const windows=Object.values(p.quota_windows??{});
  const quotas=windows.map(w=>item([groups[w.group]??w.group,periods[w.period]??w.period].filter(Boolean).join(' · ')||'會員額度',
    (Number.isFinite(w.remaining)?'剩餘 '+w.remaining+'%':'剩餘額度無法取得')+'，重置時間'+
    (Number.isFinite(w.reset)?' '+time(w.reset)+'（台北）':unavailable))).join('');
  return '<dl class="kvs" data-google-account>'+item('Google AI 會員方案',p.google_ai_plan??unavailable)+
    item('Antigravity 方案名稱',p.plan_tier??unavailable)+'<dt>帳戶可用模型</dt><dd class="account-models">'+
    (arr(p.models).map(model=>'<span>'+esc(model)+'</span>').join('')||unavailable)+'</dd>'+
    (quotas||item('剩餘額度與重置時間',unavailable))+
    (windows.length && windows.every(w=>w.period==='Weekly Limit Remaining')?item('五小時額度與重置時間',unavailable):'')+
    item('額外 AI Credits','禁止購買或使用；僅使用會員內含額度')+
    item('資料查詢時間',Number.isFinite(p.checked_at)?time(p.checked_at)+'（台北）':unavailable)+'</dl>';
}
function providerRows(providers){
  return providers.length ? providers.map(p=>row('<div class="provider"><span class="lamp '+(p.ready?'good':'')+'"></span><strong>'+esc(providerName(p.id))+'</strong>'+status(p.ready?'ready':p.installed?'已安裝':'未安裝')+
    '<span class="meta">'+esc(p.version||'版本未知')+(p.detail?'<br>'+esc(p.detail):'')+'</span></div>'+googleAccount(p)+accountControls(p))).join(''):empty('尚無 CLI 偵測紀錄');
}
function outputRecords(list,action,label){
  return list.map(t=>taskLine(t,action)).join('')||empty(label);
}
function prettyEvidence(obj) {
  if(obj===null||obj===undefined||Array.isArray(obj)&&!obj.length||typeof obj==='object'&&!Object.keys(obj).length)return empty('尚無紀錄');
  if(Array.isArray(obj))return obj.map(x=> typeof x==='object'&&x!==null ? row(pair('<b>'+esc(x.name??x.title??x.id??x.kind??'紀錄')+'</b>',status(x.status??x.result??''))+
    '<details><summary>完整紀錄</summary>'+pre(x)+'</details>'):row(esc(x))).join('');
  return pre(obj);
}
function updateLive() {
  if(!page)return;
  if(!state){document.querySelectorAll('#page form button[type=submit]').forEach(el=>el.disabled=true);return;}
  document.querySelectorAll('#page form button[type=submit]').forEach(el=>{if(!el.dataset.busy)el.disabled=false;});
  const tasks=arr(state.tasks),providers=arr(state.providers), skills=arr(state.skills?.skills??state.skills),machine=state.machine??{};
  $('version').textContent=machine.version?'v'+String(machine.version).replace(/^v/,''):'';
  const running=tasks.filter(t=>['queued','pending','waiting','running'].includes(t.status)).length;
  render('metrics','<div class="stats">'+[[providers.filter(p=>p.ready).length+' / '+providers.length,'可用 Agent'],[running,'執行與等候任務'],[tasks.length,'任務總數']].map(([n,s])=>'<div class="stat"><span>'+s+'</span><b>'+esc(n)+'</b></div>').join('')+'</div>');
  if($('agent-checks')){
    const checked=Array.from($('agent-checks').querySelectorAll(':checked')).map(n=>n.value);
    render('agent-checks',providers.map(p=>'<label class="check"><input type="checkbox" name="agents" value="'+esc(p.id)+'">'+esc(providerName(p.id))+'</label>').join('')||empty('尚無 Agent'));
    $('agent-checks').querySelectorAll('input').forEach(el=>el.checked=checked.includes(el.value));
  }
  if($('lead')){
    const prev=$('lead').value;
    render('lead','<option value="">自動選擇主責</option>'+providers.map(p=>'<option value="'+esc(p.id)+'">'+esc(providerName(p.id))+'</option>').join(''));
    $('lead').value=prev;
  }
  render('providers',providerRows(providers));
  render('recent',outputRecords(tasks.filter(t=>page.id==='compare'?['compare','debate'].includes(t.mode):page.id==='develop'?['develop','review'].includes(t.mode):t.mode==='chat').slice(0,6),'detail','此工作區尚無任務'));
  const query=$('task-filter')?.value.trim().toLowerCase()||'';
  render('all-tasks',outputRecords(tasks.filter(t=>[t.id,t.prompt,t.status,statuses[t.status]].join(' ').toLowerCase().includes(query)),'detail','沒有符合條件的任務'));
  render('progress-tasks',outputRecords(tasks,'detail','建立任務後會在此顯示進度'));
  render('output-tasks',outputRecords(tasks,'detail','尚無 CLI 任務輸出'));
  render('git','<dl class="kvs">'+item('Commit',state.git?.head)+item('狀態',state.git?.status===''?'工作目錄乾淨':state.git?.status)+'</dl>');
  render('quota',providers.map(p=>{
    const windows=Object.values(p.quota_windows??{}).map(w=>item('額度視窗',[
      w.label || (Number.isFinite(w.minutes)?w.minutes+' 分鐘':'期間未知'),
      Number.isFinite(w.remaining)?'剩餘 '+w.remaining+'%':'額度未知',
      Number.isFinite(w.reset)?new Date(w.reset*1000).toLocaleString('zh-TW',{timeZone:'Asia/Taipei'})+'（台北）重設':''
    ].filter(Boolean).join(' · '))).join('');
    return row(pair('<strong>'+esc(providerName(p.id))+'</strong>',status(p.ready?'ready':p.installed?'已安裝':'未安裝'))+
      '<dl class="kvs">'+item('登入',authNames[p.auth]??p.auth)+item('最少剩餘額度',Number.isFinite(p.quota)?p.quota+'%':p.quota)+windows+'</dl>'+
      (p.detail?'<p class="note">'+esc(p.detail)+'</p>':'')+'<details><summary>可用模型（'+(arr(p.models).length||'未知')+'）</summary>'+
      (arr(p.models).length?'<div class="tags">'+p.models.map(tag).join('')+'</div>':empty('CLI 尚未提供模型資料'))+'</details>'+accountControls(p));
  }).join('')||empty('尚無額度資料'));
  render('machine','<dl class="kvs">'+item('主機名稱',machine.name)+item('作業系統',machine.platform)+item('本機監聽',machine.port?'127.0.0.1:'+machine.port:undefined)+item('版本',machine.version)+'</dl>');
  render('installed',skills.length?'<div class="cards">'+skills.map(s=>'<article class="panel"><div class="pair"><h3>'+esc(s.name)+'</h3>'+status(s.enabled?'啟用':'停用')+'</div><p class="note">'+esc(s.description)+'</p><div class="meta">'+esc(s.license??'授權未知')+'</div><div class="actions">'+btn(s.enabled?'停用':'啟用',s.enabled?'disable':'enable',s.name)+
    (s.origin==='external'&&s.repo&&s.path?btn('更新審查','update',s.name):'')+(s.origin==='external'?btn('版本回復','rollback',s.name):'')+(s.origin!=='core'?btn('解除安裝','uninstall',s.name):'')+'</div><details><summary>來源與驗證</summary>'+pre(s)+'</details></article>').join('')+'</div>':empty('尚無已登錄技能'));
  render('github-hits',searchResults(githubHits,'github'));render('skill-hits',searchResults(skillHits,'skills'));
  render('skill-review-result',skillReview?prettyEvidence(skillReview):'');
  render('review-list',prettyEvidence(reviewOutput??state.reviews));
  render('memory-log',arr(state.memory).map(m=>row(pair('<b>'+esc(m.kind)+'</b>','<small>'+esc(m.created)+'</small>')+'<div class="answer">'+esc(asText(m.body))+'</div>')).join('')||empty('專案尚無記憶'));
  const report=testOutput??state.tests;
  render('test-results',Array.isArray(report?.checks)?pair('<b>總體結果</b>',status(report.status))+'<p class="note">'+esc(report.created??'')+' '+esc(asText(report.summary??''))+'</p>'+prettyEvidence(report.checks):prettyEvidence(report));
  if($('timeout')&&!$('timeout').dataset.initialized){$('timeout').value=state.settings?.timeout??'';$('timeout').dataset.initialized='true';}
}
function searchResults(result,source){
  if(!result?.searched)return '';
  const hits=arr(result.items);
  const errors=result.errors && Object.keys(result.errors).length?pre(result.errors):'';
  return errors+(hits.map(s=>{
    let url;
    try{url=new URL(s.html_url??s.url);if(url.protocol!=='https:')url=null;}catch{url=null;}
    return row(pair('<strong>'+esc(s.full_name??s.name)+'</strong>',url?'<a href="'+esc(url.href)+'" rel="noreferrer" target="_blank">查看來源 ↗</a>':'')+'<p class="note">'+esc(s.description??'')+'</p><small>'+esc(s.license?.spdx_id??s.source??'')+'</small>'+
      (source==='skills' && s.repo && s.path?'<div class="actions">'+btn('帶入審查表單','fill-review',JSON.stringify([s.repo,s.path]))+'</div>':''));
  }).join('')||empty('沒有搜尋結果'));
}
async function refresh(){
  if(loading)return;
  loading=true;
  try{
    const data=await api('state');
    const sig=JSON.stringify(data);
    state=data;online=true;
    $('connection').textContent='本機已連線';$('connection').className='online good';
    if(sig!==lastStateSignature){lastStateSignature=sig;updateLive();}
  }catch(e){
    if(online||!lastStateSignature){$('connection').textContent='連線中斷';$('connection').className='online bad';notify('無法讀取本機狀態。'+e.message,true);}
    online=false;
  }finally{loading=false;}
  if(detailId && $('detail').open)await loadDetail(detailId);
}
function taskControls(t){
  const buttons=[];
  if(['queued','pending','running','waiting','paused','blocked','awaiting_review'].includes(t.status))buttons.push(btn('取消任務','cancel',t.id));
  if(['failed','paused','cancelled','canceled','blocked','completed','done','succeeded','merged','reverted'].includes(t.status))buttons.push(btn('重新執行','retry',t.id));
  if(['review','awaiting_review','pending_review','needs_review'].includes(t.status))buttons.push(btn('審查後合併','merge',t.id));
  if(t.status==='merged')buttons.push(btn('回復此合併','revert',t.id));
  return buttons.length?'<div class="actions">'+buttons.join('')+'</div>':'';
}
async function loadDetail(id){
  const seq=++detailSeq;
  try{
    const data=await api('task/'+encodeURIComponent(id));
    if(id!==detailId||seq!==detailSeq)return;
    const sig=JSON.stringify(data);if(sig===currentDetailSignature)return;
    currentDetailSignature=sig;
    const t=data.task??{},logs=arr(data.logs),attempts=arr(data.attempts);
    render('dialog-content',pair('<h3>'+esc(modes[t.mode]??t.mode)+'</h3>',status(t.status))+'<div class="answer">'+esc(t.prompt)+'</div><dl class="kvs">'+item('任務 ID',id)+
      item('建立時間',t.created)+item('指定 Agent',arr(t.agents).length?t.agents:'自動路由')+item('檔案範圍',arr(t.scope).join('、')||'無指定')+item('依賴',arr(t.depends).join('、')||'無')+'</dl>'+taskControls(t)+
      '<h3>任務結果</h3>'+(t.result?pre(t.result):empty('尚無結果'))+
      (t.parent?'<div class="actions">'+btn('查看上一個任務','detail',t.parent)+'</div>':'')+
      (t.mode==='chat'&&t.status==='completed'?'<details><summary>接續這段對話</summary><form id="followup">'+field('追問內容','<textarea name="follow_prompt" required maxlength="14000" placeholder="針對這筆回答繼續提問…"></textarea>')+
      '<button class="primary" type="submit">送出追問</button><p id="reply-feedback" role="alert"></p></form></details>':'')+
      '<h3>執行嘗試</h3>'+(attempts.length?attempts.map(a=>row(pair('<b>'+esc(providerName(a.agent))+'</b>',tag(a.phase??''))+
        (a.text?'<div class="answer">'+esc(a.text)+'</div>':'')+'<details><summary>工作目錄、用量與驗證紀錄</summary>'+pre(a)+'</details>')).join(''):empty('尚無執行嘗試'))+'<h3>CLI 即時輸出</h3>'+
      (logs.length?pre(logs.map(l=>[l.created,l.agent,asText(l.line)].filter(Boolean).join('  ')).join('\n')):empty('尚無輸出'))+
      '<h3>實際 diff</h3>'+(data.diff?pre(data.diff):empty('尚無檔案差異')));
  }catch(e){if(id===detailId)render('dialog-content',empty('讀取失敗。'+e.message));}
}
async function showDetail(id){
  detailId=id;currentDetailSignature='';render('dialog-content',empty('正在讀取任務…'));
  if(!$('detail').open)$('detail').showModal();await loadDetail(id);
}
const lines = value => String(value??'').split(/[\n,]+/).map(x=>x.trim()).filter(Boolean);
async function onSubmit(event){
  const form=event.target;
  if(!(form instanceof HTMLFormElement))return;
  event.preventDefault();notify('');
  const fd=new FormData(form),v=k=>String(fd.get(k)??'').trim();
  const submit=form.querySelector('[type=submit]');
  if(submit.disabled)return;
  submit.dataset.busy='true';submit.disabled=true;
  try {
    switch(form.id){
      case 'followup':{
        const data=await api('task/'+encodeURIComponent(detailId)+'/followup',{prompt:v('follow_prompt')});
        const id=data.id??data.task?.id;
        if(!id)throw new Error('伺服器未傳回新任務 ID');
        await showDetail(id);notify('追問已送出');break;
      }
      case 'compose':{
        const agents=[...new Set([v('lead'),...fd.getAll('agents')].filter(Boolean))];
        if(['review','compare','debate'].includes(v('mode'))&&agents.length===1)throw new Error('請選擇至少兩個不同 Agent，或全部留空讓系統自動路由。');
        const data=await api('tasks',{prompt:v('prompt'),mode:v('mode'),agents,scope:lines(v('scope')),depends:lines(v('depends'))});
        const id=data.id??data.task?.id;
        form.querySelector('[name=prompt]').value='';notify('已建立任務'+(id?' '+id:''));
        await refresh();if(id)await showDetail(id);
        break;
      }
      case 'github-search':{const data=await api('search',{query:v('github_query')});githubHits={searched:true,items:arr(data.items)};break;}
      case 'skill-search':{const data=await api('skills',{op:'search',query:v('skill_query')});skillHits={searched:true,items:arr(data.results),errors:data.errors};break;}
      case 'skill-review':{skillReview=await api('skills',{op:'review',repo:v('repo'),path:v('path'),...(v('ref')?{ref:v('ref')}:{})});notify('已取得審查結果');break;}
      case 'skill-create':{const data=await api('skills',{op:'create',task:v('skill_task')});notify('已建立專案技能 '+(data.name??data.skill?.name??''));break;}
      case 'memory':await api('memory',{kind:v('kind'),body:v('body')});form.reset();notify('記憶已儲存');break;
      case 'settings':await api('settings',{timeout:Number(v('timeout'))});notify('逾時設定已儲存');break;
    }
    await refresh();updateLive();
  }catch(e){if(form.id==='followup'&&$('reply-feedback'))$('reply-feedback').textContent=e.message;else notify(e.message,true);}
  finally{delete submit.dataset.busy;submit.disabled=false;}
}
async function act(el){
  const op=el.dataset.action,ref=el.dataset.ref;
  if(op==='detail'){await showDetail(ref);return;}
  if(op==='dark'||op==='light'){setTheme(op);return;}
  if(op==='fill-review'){const [repo,path]=JSON.parse(ref);const form=$('skill-review');form.elements.repo.value=repo;form.elements.path.value=path;form.scrollIntoView({block:'center'});form.elements.ref.focus();return;}
  if(op==='uninstall'&&!confirm('解除安裝 '+ref+'？'))return;
  if(op==='merge'&&!confirm('已檢閱此任務的實際 diff 與測試結果，確定套用至專案？'))return;
  if(op==='revert'&&!confirm('回復此任務已合併的變更？系統會先確認它仍是目前的 HEAD。'))return;
  el.disabled=true;notify('');
  try{
    if(['cancel','retry','merge','revert'].includes(op)){
      const out=await api('task/'+encodeURIComponent(ref)+'/'+op,{});
      if(op==='retry'&&out.id)await showDetail(out.id);
      notify('任務操作已送出');
    }else if(op.startsWith('cli-')){
      const action=op.slice(4);
      if(action==='relogin' && ref==='grok' && !confirm('重新登入將在必要時登出目前的 Grok 帳戶，並開啟官方會員授權。'))return;
      const result=await api('providers/'+encodeURIComponent(ref)+'/'+action,{});
      notify(result.message);
    }else if(op==='refresh'){await api('refresh',{});notify('CLI 偵測已更新');}
    else if(op==='verify'){testOutput=await api('verify',{});notify('驗收紀錄已更新');}
    else if(op==='reviews'){const data=await api('skills',{op:'reviews'});reviewOutput=data.reviews??data;}
    else if(op==='update'){const s=arr(state.skills?.skills??state.skills).find(s=>s.name===ref);skillReview=await api('skills',{op,repo:s.repo,path:s.path});notify('已取得更新審查結果');$('skill-review-result')?.scrollIntoView({block:'center'});}
    else{const data=await api('skills',{op,name:ref});notify('技能操作已完成 '+(data.name??ref));}
    await refresh();updateLive();
  }catch(e){if($('detail').open){const msg=document.createElement('p');msg.textContent=e.message;msg.setAttribute('role','alert');$('dialog-content').prepend(msg);}else notify(e.message,true);}
  finally{el.disabled=false;}
}
document.addEventListener('submit',onSubmit);
document.addEventListener('click',event=>{const el=event.target.closest('[data-action]');if(el&&!el.disabled)act(el);});
document.addEventListener('input',event=>{if(event.target.id==='task-filter')updateLive();});
$('theme').addEventListener('click',()=>setTheme(document.documentElement.dataset.theme==='dark'?'light':'dark'));
$('menu').addEventListener('click',()=>{$('menu').setAttribute('aria-expanded',document.body.classList.toggle('nav-open'));});
$('close-detail').addEventListener('click',()=>$('detail').close());
$('detail').addEventListener('close',()=>{detailId=null;detailSeq++;});
window.addEventListener('hashchange',navigate);
let theme='dark';try{theme=localStorage.getItem('egg-theme')||theme;}catch{}
setTheme(theme==='light'?'light':'dark');navigate();refresh();
setInterval(()=>{if(!document.hidden)refresh();},2500);

