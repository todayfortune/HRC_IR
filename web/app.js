let report = null;
let editing = false;
const emptyComments = {'미국증시':'','국내증시':'','방산':'','현대로템':'','반도체':'','USD/KRW':''};
const commentOrder = [
  ['미국증시','미국증시'],['국내증시','국내증시'],['방산','방산주'],['현대로템','현대로템'],['반도체','반도체']
];

const valueOrNull = value => value === undefined || value === null || value === '' ? null : Number(value);
const comma = (value, digits=0) => valueOrNull(value) === null ? '-' : Number(value).toLocaleString('ko-KR',{minimumFractionDigits:digits,maximumFractionDigits:digits});
const signed = (value, digits=0) => valueOrNull(value) === null ? '-' : `${Number(value)>0?'+':''}${comma(value,digits)}`;
const price = (value, kind='stock') => valueOrNull(value) === null ? '-' : kind==='index' ? comma(value,2) : kind==='fx' ? comma(value,2) : `${comma(value)}원`;
const marketCap = value => valueOrNull(value) === null ? '-' : value<10000 ? comma(value)+'억원' : comma(value/10000,2)+'조원';
const esc = value => String(value??'').replace(/[&<>'"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;',"'":'&#39;','"':'&quot;'}[c]));
const dataBase = location.pathname.includes('/web/') ? '../data/' : 'data/';

function seoulDate(){
  const parts=new Intl.DateTimeFormat('en-US',{timeZone:'Asia/Seoul',year:'numeric',month:'2-digit',day:'2-digit'}).formatToParts(new Date());
  const value=Object.fromEntries(parts.map(part=>[part.type,part.value]));
  return `${value.year}-${value.month}-${value.day}`;
}

async function fetchJson(path,optional=false){
  const separator=path.includes('?')?'&':'?';
  const response=await fetch(`${path}${separator}v=${Date.now()}`,{cache:'no-store'});
  if(optional&&response.status===404)return null;
  if(!response.ok)throw new Error(`데이터 파일을 불러오지 못했습니다. (${response.status})`);
  return response.json();
}

function localComments(day){
  try{return JSON.parse(localStorage.getItem(`dailyTrendComments:${day}`)||'null');}catch{return null;}
}

function rowspans(rows,key){const spans={};let start=0;while(start<rows.length){let end=start+1;while(end<rows.length&&rows[end][key]===rows[start][key])end++;spans[start]=end-start;start=end;}return spans;}

function referenceBox(category, title=category){
  const items=report.telegram?.[category]||[];
  const body=items.length?items.map(item=>`<div class="reference-item"><div class="reference-meta">${esc((item.date||'').replace('T',' '))} / ${esc(item.channel||'-')}</div><div class="reference-text">${item.link?`<a href="${esc(item.link)}" target="_blank" rel="noopener">${esc(item.text)}</a>`:esc(item.text)}</div></div>`).join(''):'<div class="reference-empty">일치하는 Telegram 원문이 없습니다.</div>';
  return `<div class="reference-box"><div class="reference-title">[${esc(title)} 관련 Telegram]</div>${body}</div>`;
}

function renderComments(){
  const blocks=commentOrder.map(([key,label])=>`<div class="comment-block"><div class="comment-title">${label}</div><div class="comment-body"><div class="comment-view" data-comment-view="${key}">${esc(report.comments?.[key]||'')}</div><textarea data-comment-input="${key}" rows="3" placeholder="${label} 시황을 직접 작성하세요.">${esc(report.comments?.[key]||'')}</textarea>${referenceBox(key,label)}</div></div>`);
  document.querySelector('#marketComments').innerHTML=blocks.slice(0,2).join('');
  document.querySelector('#commentary').innerHTML=blocks.slice(2).join('');
  document.querySelector('[data-comment-view="USD/KRW"]').textContent=report.comments?.['USD/KRW']||'';
  document.querySelector('[data-comment-input="USD/KRW"]').value=report.comments?.['USD/KRW']||'';
  document.querySelector('#fxReferences').innerHTML=referenceBox('환율','환율');
}

function telegramCard(item, showStocks=false){
  const date=(item.date||'').replace('T',' ').slice(0,16);
  const stocks=showStocks&&item.stocks?.length?`<div class="telegram-stocks">관련종목: ${item.stocks.map(esc).join(' / ')}</div>`:'';
  const link=item.link?`<a class="telegram-link" href="${esc(item.link)}" target="_blank" rel="noopener">원문 보기 ↗</a>`:'';
  return `<article class="telegram-card"><div class="telegram-card-head"><span class="telegram-source">[${esc(item.source||item.channel||'-')}]</span><time class="telegram-time">${esc(date)}</time></div>${stocks}<p class="telegram-excerpt">${esc(item.excerpt||'')}</p>${link}</article>`;
}
function renderTelegramFeed(){
  const feed=report.telegram_feed||{closing:[],stock_news:[]};
  const notice=`<p class="source-notice">${esc(report.telegram_status||'아직 수집 기록이 없습니다.')}</p>`;
  document.querySelector('#closingMarket').innerHTML=notice+(feed.closing?.length?feed.closing.map(item=>telegramCard(item)).join(''):'<div class="telegram-empty">오늘 마감시황 키워드와 일치하는 게시물이 없습니다.</div>');
  document.querySelector('#stockNews').innerHTML=feed.stock_news?.length?feed.stock_news.map(item=>telegramCard(item,true)).join(''):'<div class="telegram-empty">아직 수집된 Telegram 종목뉴스가 없습니다.</div>';
}

function render(){
  document.querySelector('#reportDate').textContent=report.date.replaceAll('-','.');
  renderMarketStatus();
  renderIndicators();renderStocks();renderComments();renderTelegramFeed();
  document.body.classList.toggle('editing',editing);
  document.querySelector('#editButton').textContent=editing?'편집 취소':'편집';
  document.querySelector('#saveButton').disabled=!editing;
}

function renderMarketStatus(){
  const element=document.querySelector('#marketStatus');
  const timestamp=report.updatedAt||report.updated_at;
  const parts=new Intl.DateTimeFormat('en-US',{timeZone:'Asia/Seoul',year:'numeric',month:'2-digit',day:'2-digit'}).formatToParts(new Date());
  const value=Object.fromEntries(parts.map(part=>[part.type,part.value]));
  const today=`${value.year}-${value.month}-${value.day}`;
  const display=timestamp?timestamp.slice(0,16).replace('T',' ').replaceAll('-','.'):'정상 갱신 기록 없음';
  const current=report.status==='success'&&timestamp&&timestamp.slice(0,10)===today;
  element.textContent=current?`● 데이터 정상 · ${display} 갱신`:`● 데이터 갱신 확인 필요 · ${timestamp?`마지막 정상 갱신 ${display}`:display}`;
  element.classList.toggle('status-ok',Boolean(current));
  element.classList.toggle('status-warn',!current);
  const checked=report.checked?.slice(0,16).replace('T',' ')||'수집 기록 없음';
  const issues=report.errors.length?' · 갱신 실패 (이전 값 유지) '+report.errors.join(', '):'';
  document.querySelector('#updatedAt').classList.toggle('status-warn',Boolean(issues)||report.checked?.slice(0,10)!==today);
  document.querySelector('#updatedAt').textContent='해외 시세·시총·금리 확인 '+checked+issues;
  element.textContent='KIS '+element.textContent;

}

function status(message,error=false){const el=document.querySelector('#actionStatus');el.textContent=message;el.style.color=error?'#ffb6b6':'#dce5ef';}
async function load(){
  try{
    const day=seoulDate();
    const [market,daily,exchange,layout,extra]=await Promise.all([
      fetchJson(`${dataBase}market_latest.json`),
      fetchJson(`${dataBase}${day}.json`,true),
      fetchJson(`${dataBase}exchange_latest.json`,true),
      fetchJson('reference.json'),
      fetchJson(`${dataBase}daily_latest.json`,true)
    ]);
    const comments={...emptyComments,...daily?.comments,...localComments(day)};
    report={...daily,...market,...assemble(market,layout,exchange,extra),date:day,comments};
    render();
    status(daily?'정적 데이터 로드 완료':'시장 데이터 로드 완료 · Telegram 데이터 대기 중');
  }catch(error){status(error.message,true);}
}
function toggleBusy(value){document.querySelectorAll('.admin-bar button').forEach(button=>{button.disabled=button.dataset.static==='true'||value||(button.id==='saveButton'&&!editing);});}
function collectComments(){document.querySelectorAll('[data-comment-input]').forEach(input=>{report.comments[input.dataset.commentInput]=input.value.trim();});}
function save(){collectComments();localStorage.setItem(`dailyTrendComments:${report.date}`,JSON.stringify(report.comments));editing=false;render();status('이 브라우저에 시황 메모 저장 완료');}

const tableText=()=>[toTsv(tables.indices),document.querySelector('#indexSource').textContent,toTsv(tables.rates),document.querySelector('#fxSource').textContent,
  toTsv(tables.stocks),report.sourceNote].join('\n\n');
const toTsv=rows=>rows.map(row=>row.join('\t')).join('\n');
function commentaryText(){collectComments();return ['증권시장 동향 - '+report.date.replaceAll('-','.'),'','○ 미국증시',report.comments['미국증시']||'','', '○ 국내증시',report.comments['국내증시']||'',`- (방산주) ${report.comments['방산']||''}`,`- (현대로템) ${report.comments['현대로템']||''}`,`- (반도체) ${report.comments['반도체']||''}`,'',`○ USD 환율 동향`,report.comments['USD/KRW']||''].join('\n');}
async function copy(text,label){try{await navigator.clipboard.writeText(text);}catch{const area=document.createElement('textarea');area.value=text;document.body.append(area);area.select();document.execCommand('copy');area.remove();}status(`${label} 완료`);}

async function refreshData(){
  if(!report||document.body.classList.contains('app-locked')||lockWhenDayChanges())return;
  try{
    const [market,exchange,extra,layout]=await Promise.all([
      fetchJson(`${dataBase}market_latest.json`),fetchJson(`${dataBase}exchange_latest.json`),
      fetchJson(`${dataBase}daily_latest.json`),fetchJson('reference.json')
    ]);
    Object.assign(report,market,assemble(market,layout,exchange,extra));
    renderMarketStatus();renderIndicators();renderStocks();
  }catch(error){status('재조회 실패 · 마지막 조회값 유지',true);}
}
setInterval(()=>{if(!document.hidden)refreshData();},120000);
document.querySelector('#marketUpdate').onclick=()=>editing?refreshData():load();
document.querySelector('#telegramUpdate').dataset.static='true';
document.querySelector('#telegramUpdate').disabled=true;
document.querySelector('#telegramUpdate').title='GitHub Actions에서 자동 업데이트됩니다.';
document.querySelector('#editButton').onclick=()=>{editing=!editing;render();};
document.querySelector('#saveButton').onclick=save;
document.querySelector('#copyTable').onclick=()=>copy(`${tableText()}`,'표 복사');
document.querySelector('#copyCommentary').onclick=()=>copy(commentaryText(),'시황 복사');
document.querySelector('#copyAll').onclick=()=>copy(`${tableText()}\n\n${commentaryText()}`,'전체 복사');

function unlock(){
  localStorage.setItem('dailyTrendUnlockedDate',seoulDate());
  localStorage.removeItem('dailyTrendUnlocked');
  document.body.classList.remove('app-locked');
  document.querySelector('#unlockError').textContent='';
  load();
}
function lockWhenDayChanges(){
  if(localStorage.getItem('dailyTrendUnlockedDate')===seoulDate())return false;
  document.body.classList.add('app-locked');
  const password=document.querySelector('#unlockPassword');
  password.value='';
  document.querySelector('#unlockError').textContent='';
  return true;
}
document.querySelector('#unlockForm').addEventListener('submit',event=>{
  event.preventDefault();
  if(document.querySelector('#unlockPassword').value==='260616')unlock();
  else{document.querySelector('#unlockError').textContent='비밀번호가 맞지 않습니다.';document.querySelector('#unlockPassword').select();}
});
if(localStorage.getItem('dailyTrendUnlockedDate')===seoulDate())unlock();
else{
  localStorage.removeItem('dailyTrendUnlocked');
  localStorage.removeItem('dailyTrendUnlockedDate');
}
document.addEventListener('visibilitychange',()=>{
  if(!document.hidden&&lockWhenDayChanges())document.querySelector('#unlockPassword').focus();
});
