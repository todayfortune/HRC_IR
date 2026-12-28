const fxCodes=['USD','EUR','CNY','JPY'];
const percent=(v,d=2)=>v==null?'-':(v>0?'▲':v<0?'▼':'')+Math.abs(v).toFixed(d)+'%';
const changePair=(v,p,d)=>[signed(v,d),percent(p)];
const comparisons=(r,d=2)=>[...changePair(r.change,r.change_rate,d),...changePair(r.monthChange,r.monthRate,d),...changePair(r.yearChange,r.yearRate,d)];
const comparisonHeaders=['전일대비','%','전월대비','%','전년대비','%'];
const amounts=r=>[comma(r.turnover),signed(r.foreign),signed(r.institution),signed(r.other)];
const amountHeaders=['거래대금','외국인','기관','기타'];
const tables={};

function draw(id,headers,rows){
  const labels=headers.map(h=>
    amountHeaders.includes(h)?h+'(억원)':h);
  tables[id]=[labels,...rows];
  const spans=rowspans(rows,0);
  const cell=(v,i)=>{
    const cls=/^[+▲]/.test(v)?'up':/^[-▼]./.test(v)?'down':'';
    return `<td class="${i===1?'name':cls}">${esc(v)}</td>`;
  };
  const head=headers.map(h=>`<th>${h}</th>`).join('');
  document.getElementById(id).innerHTML=`<thead><tr>${head}</tr></thead><tbody>`+rows.map((row,i)=>{
    const group=spans[i]?`<td class="group" rowspan="${spans[i]}">${esc(row[0])}</td>`:'';
    return `<tr class="${spans[i]?'group-start':''} ${i===0?'focus-row':''}">${group}${row.map((v,j)=>j?cell(v,j):'').join('')}</tr>`;
  }).join('')+'</tbody>';
}

function capText(r){
  const c=r.cap;
  if(!c)return marketCap(r.market_cap);
  const amount=c.value>=1e12?comma(c.value/1e12,2)+'조':comma(c.value/1e8,1)+'억';
  const amountText=c.currency==='KRW'?amount+'원':c.currency+' '+amount;
  return amountText+(c.date!==r.tradingDate||c.retrieved?` (${c.retrieved?'조회 ':''}${c.date.slice(5)})`:'');
}
const dated=r=>r.tradingDate||'–';
function renderIndicators(){
  const base=['분류','구분','전일','최근','기준일'];
  draw('indices',[...base,'시가총액',...comparisonHeaders,...amountHeaders],
    report.indicators.map(r=>[r.group,r.name,comma(r.previous,2),comma(r.current,2),dated(r),capText(r),...comparisons(r),...amounts(r)]));
  const count=report.indicators.find(r=>r.name==='홍콩 Hang Seng')?.cap?.count;
  document.querySelector('#indexSource').textContent=`국내·미국 지수 KIS · 아시아 지수 Yahoo Finance · 거래대금 및 순매수 억원 · 현지 장중 시세 포함\n시총 | 국내 네이버 상장주식 합산 · S&P500 Slickcharts · NASDAQ 지수×제수 · 닛케이 Nikkei · 항생 AASTOCKS 구성기업 ${count||'–'}개 전체 시총 합산 (홍콩 상장분과 다를 수 있음)`;
  draw('rates',[...base,...comparisonHeaders],report.rates.map(r=>[r.group,r.name,comma(r.previous,r.group==='금리'?3:2),comma(r.current,r.group==='금리'?3:2),dated(r),...comparisons(r,r.group==='금리'?3:2)]));
  const notices=report.rates.filter(r=>r.exchange).map(r=>{
    const {current:c,previous:p}=r.exchange;
    return `${r.name} ${c.referenceDate} ${c.announcementTime} (${c.announcementNumber}회) · 전일 ${p?.referenceDate||'-'} ${p?.announcementTime||''}`;
  });
  document.querySelector('#fxSource').textContent='하나은행 · 매매기준율 15:30 이후 최초 고시 (한국시간) · 1통화당 원, 금리 % '+(report.rates[0]?.tradingDate!==report.date?' · 당일 고시 대기 중, 최근 고시 기준':'')+'\n'+(notices.join('   /   ')||'고시 데이터 없음')+'\n금리 | CME Term SOFR 6M (Global-Rates) · Euribor 6M (Euribor-rates.eu) · AA 무보증 공모 회사채 3개월 (한국신용평가·KIS자산평가) · 증감은 %p · 이력 부족 시 –';
}

function renderStocks(){
  const headers=['업종','종목명','전일','최근','기준일','시총','전일대비','전월대비','전년대비',...amountHeaders];
  draw('stocks',headers,report.stocks.map(r=>{
    const quote=v=>r.currency&&v!=null?r.currency+' '+comma(v,2):price(v);
    return [r.sector,r.name,quote(r.previous),r.suspended?'거래정지':quote(r.current),dated(r),capText(r),...[r.change_rate,r.monthRate,r.yearRate].map(v=>percent(v,1)),...amounts(r)];
  }));
  document.querySelector('.print-title').textContent=document.querySelector('.report-header h1').textContent;
  document.querySelector('#sources').textContent='국내 거래대금·순매수 억원 · 수급 기준일 불일치 또는 미제공 시 –\n'+report.sourceNote;
}

function fxRow(name,quotes){
  const row={name,group:'환율'};
  if(quotes?.current?.value==null)return row;
  const value=q=>q?.value==null?null:q.value/(q.baseUnits||(name==='JPY'?100:1));
  const current=value(quotes.current);
  Object.assign(row,{current,previous:value(quotes.previous),exchange:quotes,tradingDate:quotes.current.referenceDate});
  for(const [key,delta,pct] of [['previous','change','change_rate'],['month','monthChange','monthRate'],['year','yearChange','yearRate']]){
    const base=value(quotes[key]);
    if(base&&current!=null){
      row[delta]=current-base;
      row[pct]=(current/base-1)*100;
    }
  }
  return row;
}

function assemble(market,layout,exchange,extra){
  const indicators=layout.indices.map(([group,name])=>{
    const live=group==='아시아'?extra?.prices?.[name]:market.indicators.find(r=>r.name===name);
    const row={...live,group,name,cap:extra?.caps?.[name]};
    if(row.flowTradingDate!==row.tradingDate)row.foreign=row.institution=row.other=null;
    return row;
  });
  const stocks=layout.stocks.map(([sector,name,code])=>{
    const live=code?market.stocks.find(r=>r.code===code):extra?.prices?.[name];
    const flow=live?.tradingDate===live?.flowTradingDate?live:null;
    return {...live,sector,name,cap:extra?.caps?.[name],foreign:flow?.foreignAmount,
      institution:flow?.institutionAmount,other:flow?.otherAmount};
  });
  const rates=fxCodes.map(code=>fxRow(code,exchange?.rates?.[code]));
  for(const name of layout.rates)rates.push({...extra?.rates?.[name],name,group:'금리'});
  return {indicators,stocks,rates,checked:extra?.updatedAt,errors:extra?.errors||['보조 데이터 없음'],
    sourceNote:'국내 시세 KIS · 종목 기타는 개인·외국인·기관 순매수 합계의 반대값(추정) · 해외 시세 Yahoo Finance · 해외 시총 Stock Analysis · GBp는 펜스, GBP는 파운드 · 시총 기준일이 다르면 괄호에 표시'};
}
