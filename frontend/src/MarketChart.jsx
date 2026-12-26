import React,{useEffect,useRef,useState} from 'react';
import {createChart,CandlestickSeries,LineSeries,HistogramSeries,createSeriesMarkers} from 'lightweight-charts';

const API=(import.meta.env.VITE_API_URL||'').replace(/\/$/,'')+'/api';
export default function MarketChart({symbol,timeframe,onStatus,onPrice,paperConnected=false,onConnect,signal,onPaperOrder,analysis,agentContext,onRunResearch,onEnableAlerts,alertsEnabled=false,researchBusy=false}){
 const host=useRef(null),chartRef=useRef(null),[state,setState]=useState('Loading candles…'),[show,setShow]=useState({ema:false,vwap:false,volume:true}),[range,setRange]=useState('1d'),[feedHealth,setFeedHealth]=useState(null);
 useEffect(()=>{
  if(!host.current)return;
  const chart=createChart(host.current,{autoSize:true,layout:{background:{color:'#0d1929'},textColor:'#a9bacd'},grid:{vertLines:{color:'#1c3046'},horzLines:{color:'#1c3046'}},rightPriceScale:{borderColor:'#2a4059'},timeScale:{borderColor:'#2a4059',timeVisible:true,secondsVisible:false},crosshair:{mode:1}});
  chartRef.current={chart,ema9:null,ema20:null,vwap:null,volume:null};
  const candles=chart.addSeries(CandlestickSeries,{upColor:'#27c99a',downColor:'#ff647c',borderUpColor:'#27c99a',borderDownColor:'#ff647c',wickUpColor:'#27c99a',wickDownColor:'#ff647c'});
  const ema9=chart.addSeries(LineSeries,{color:'#f5c451',lineWidth:2,priceLineVisible:false,lastValueVisible:true});
  const ema20=chart.addSeries(LineSeries,{color:'#66aaff',lineWidth:2,priceLineVisible:false,lastValueVisible:true});
  const vwap=chart.addSeries(LineSeries,{color:'#c18cff',lineWidth:2,priceLineVisible:false,lastValueVisible:true});
  const volume=chart.addSeries(HistogramSeries,{priceFormat:{type:'volume'},priceScaleId:'volume',priceLineVisible:false,lastValueVisible:false});
  const markerPlugin=createSeriesMarkers(candles,[]);
  chartRef.current={chart,candles,ema9,ema20,vwap,volume,markerPlugin,levelLines:[],latestTime:null};
  chart.priceScale('volume').applyOptions({scaleMargins:{top:.82,bottom:0}});
  let active=true;
  (async()=>{
   try{
    if(!import.meta.env.VITE_API_URL)throw new Error('Backend abhi deploy/configure nahi hai. Neeche diye gaye Render setup ke baad VITE_API_URL set karna hoga.');
    const res=await fetch(API+'/candles/'+encodeURIComponent(symbol)+'?timeframe='+timeframe+'&period='+range);
    const json=await res.json();if(!res.ok)throw new Error(json.detail||'Market data unavailable');
    const rows=(json.candles||[]).map(x=>({...x,time:Math.floor(new Date(x.time).getTime()/1000)})).filter(x=>Number.isFinite(x.time)&&x.open&&x.high&&x.low&&x.close);
    if(!rows.length)throw new Error('Provider ne candles return nahi kiye.');
    candles.setData(rows);chartRef.current.latestTime=rows[rows.length-1].time;onPrice?.(rows[rows.length-1].close);
    const ema=(period)=>{let k=2/(period+1),v=rows[0].close;return rows.map((x,i)=>{v=i?x.close*k+v*(1-k):x.close;return {time:x.time,value:v}})};
    ema9.setData(ema(9));ema20.setData(ema(20));
    let pv=0,vol=0,lastDay='';
    vwap.setData(rows.map(x=>{let day=new Date(x.time*1000).toLocaleDateString('en-CA',{timeZone:'Asia/Kolkata'});if(day!==lastDay){pv=0;vol=0;lastDay=day}let typical=(x.high+x.low+x.close)/3;pv+=typical*x.volume;vol+=x.volume;return {time:x.time,value:vol?pv/vol:x.close}}));
    volume.setData(rows.map(x=>({time:x.time,value:x.volume||0,color:x.close>=x.open?'#237d68aa':'#a83e58aa'})));
    chart.timeScale().fitContent();setState('');onStatus?.(json.data_status||'FREE_UNVERIFIED');
   }catch(e){if(active)setState(e.message);onStatus?.('DATA_UNAVAILABLE')}
  })();
  const resize=()=>chart.timeScale().fitContent();window.addEventListener('resize',resize);
  return()=>{active=false;window.removeEventListener('resize',resize);chart.remove();chartRef.current=null};
 },[symbol,timeframe,range]);
 // Refresh visible intraday candles and feed health while the chart is open.
 useEffect(()=>{
  if(!import.meta.env.VITE_API_URL)return;
  let active=true;
  const refresh=async()=>{
   try{
    const [candleRes,healthRes]=await Promise.all([
     fetch(API+'/candles/'+encodeURIComponent(symbol)+'?timeframe='+timeframe+'&period='+range,{cache:'no-store'}),
     fetch(API+'/market-data/agent',{cache:'no-store'})
    ]);
    if(!candleRes.ok)throw new Error('Market feed refresh unavailable');
    const json=await candleRes.json();
    const rows=(json.candles||[]).map(x=>({...x,time:Math.floor(new Date(x.time).getTime()/1000)})).filter(x=>Number.isFinite(x.time)&&Number.isFinite(x.close));
    if(!active||!rows.length||!chartRef.current?.candles)return;
    chartRef.current.candles.setData(rows);
    chartRef.current.latestTime=rows[rows.length-1].time;
    onPrice?.(rows[rows.length-1].close);
    const ema=(period)=>{let k=2/(period+1),v=rows[0].close;return rows.map((x,i)=>{v=i?x.close*k+v*(1-k):x.close;return {time:x.time,value:v}})};
    chartRef.current.ema9?.setData(ema(9));chartRef.current.ema20?.setData(ema(20));
    let pv=0,volSum=0,lastDay='';
    chartRef.current.vwap?.setData(rows.map(x=>{const day=new Date(x.time*1000).toLocaleDateString('en-CA',{timeZone:'Asia/Kolkata'});if(day!==lastDay){pv=0;volSum=0;lastDay=day}const typical=(x.high+x.low+x.close)/3;pv+=typical*x.volume;volSum+=x.volume;return {time:x.time,value:volSum?pv/volSum:x.close}}));
    const vol=chartRef.current.volume;
    if(vol)vol.setData(rows.map(x=>({time:x.time,value:x.volume||0,color:x.close>=x.open?'#237d68aa':'#a83e58aa'})));
    if(healthRes.ok){const health=await healthRes.json();if(active)setFeedHealth(health);}
    if(active&&json.data_status)setState('');
   }catch(e){if(active){setState('Feed refresh unavailable · last displayed candle retained');setFeedHealth(p=>p?{...p,agent_state:'FEED_INTERRUPTED',operator_message:'Latest refresh failed. Displayed candles may be stale.'}:p);}}
  };
  const timer=window.setInterval(refresh,30000);
  const healthTimer=window.setInterval(async()=>{try{const r=await fetch(API+'/market-data/agent',{cache:'no-store'});if(r.ok&&active)setFeedHealth(await r.json())}catch{}},30000);
  refresh();
  return()=>{active=false;window.clearInterval(timer);window.clearInterval(healthTimer)};
 },[symbol,timeframe,range]);
 useEffect(()=>{const s=chartRef.current;if(!s)return;s.ema9.applyOptions({visible:show.ema});s.ema20.applyOptions({visible:show.ema});s.vwap.applyOptions({visible:show.vwap});s.volume.applyOptions({visible:show.volume});},[show]);
 useEffect(()=>{const s=chartRef.current;if(!s?.latestTime||!s.markerPlugin)return;const classification=analysis?.classification||'';const decision=signal?.label||'';let marker={time:s.latestTime,position:'aboveBar',color:'#e6b85c',shape:'circle',text:'WAIT · verify'};if(!decision.includes('WAIT')&&classification==='bullish_conditions_aligned')marker={time:s.latestTime,position:'belowBar',color:'#35d6a0',shape:'arrowUp',text:'Bullish watch'};else if(!decision.includes('WAIT')&&classification==='bearish_conditions_aligned')marker={time:s.latestTime,position:'aboveBar',color:'#ff7189',shape:'arrowDown',text:'Bearish watch'};s.markerPlugin.setMarkers(analysis?[marker]:[]);for(const line of s.levelLines||[])s.candles.removePriceLine(line);s.levelLines=[];const levels=analysis?.reference_levels||{};if(Number.isFinite(levels.support_estimate))s.levelLines.push(s.candles.createPriceLine({price:levels.support_estimate,color:'#35b8a1',lineWidth:1,lineStyle:2,axisLabelVisible:true,title:'Support est.'}));if(Number.isFinite(levels.resistance_estimate))s.levelLines.push(s.candles.createPriceLine({price:levels.resistance_estimate,color:'#e0a15b',lineWidth:1,lineStyle:2,axisLabelVisible:true,title:'Resistance est.'}));},[analysis,signal,state]);
 return <section className="chart-panel"><div className="chart-head"><div><h2>{symbol} · {timeframe}</h2><small>OHLC candles · India market session time</small><div className={"feed-health "+(feedHealth?.checks?.recent_candles_available?"feed-health-warn":"feed-health-down")}><i/> {feedHealth?.agent_state?.replaceAll("_"," ")||"Checking data feed"} · {feedHealth?.provider||"Provider status pending"}</div></div><div className="chart-range-bar">{[{v:"1d",t:"1D"},{v:"5d",t:"5D"},{v:"1mo",t:"1M"},{v:"3mo",t:"3M"},{v:"ytd",t:"YTD"},{v:"1y",t:"1Y"},{v:"5y",t:"5Y"},{v:"max",t:"All"}].map(x=><button key={x.v} className={range===x.v?"active":""} onClick={()=>setRange(x.v)}>{x.t}</button>)}</div><div className="chart-toggles">{Object.keys(show).map(k=><button key={k} className={show[k]?'selected':''} onClick={()=>setShow(p=>({...p,[k]:!p[k]}))}>{k.toUpperCase()}</button>)}</div></div><div className="chart-stage"><div ref={host} className="chart-canvas"/><aside className="chart-paper-side"><div className="chart-paper-side-head"><b>Paper Trading</b><small>SIMULATOR</small></div>{paperConnected?<><div className="chart-paper-side-status">● Connected</div><button className="side-buy" onClick={()=>onPaperOrder?.('BUY')}>BUY</button><button className="side-sell" onClick={()=>onPaperOrder?.('SELL')}>SELL</button><small>Virtual orders only</small><button className="side-disconnect" onClick={onConnect}>Disconnect</button></>:<><small>Practice orders on this chart</small><button className="side-connect" onClick={onConnect}>Connect</button></>}</aside>{signal&&<div className="agent-chart-chip"><b>AI RESEARCH</b><strong>{signal.label}</strong><small>{signal.detail}</small></div>}{paperConnected&&<div className="chart-order-overlay"><span>Paper Trading connected</span><div><button className="overlay-buy" onClick={()=>onPaperOrder?.('BUY')}>BUY</button><button className="overlay-sell" onClick={()=>onPaperOrder?.('SELL')}>SELL</button></div></div>}</div>{state&&<div className="chart-state">{state}</div>}{analysis?.reference_levels&&<div className="chart-level-strip"><span>Support est. <b>{analysis.reference_levels.support_estimate??'—'}</b></span><span>Resistance est. <b>{analysis.reference_levels.resistance_estimate??'—'}</b></span><span>RSI <b>{analysis.indicators?.rsi14??'—'}</b></span><span>ADX <b>{analysis.indicators?.adx14??'—'}</b></span></div>}<section className="chart-intelligence"><div className="chart-intelligence-head"><div><b>Market Agent · Chart Intelligence</b><small>{agentContext?.chart_context?.generated_at?new Date(agentContext.chart_context.generated_at).toLocaleString('en-IN'):'Run coordinated analysis to populate chart insights'}</small></div><div className="chart-agent-actions"><button disabled={researchBusy} onClick={onRunResearch}>{researchBusy?'Analysing…':'Refresh agent scan'}</button><button onClick={onEnableAlerts}>{alertsEnabled?'✓ Alerts on':'Enable agent alerts'}</button></div></div>{agentContext?.chief_agent&&<div className="chart-chief"><strong>{agentContext.chief_agent.decision?.replaceAll('_',' ')}</strong><span>{agentContext.chief_agent.summary}</span>{agentContext.chief_agent.blockers?.slice(0,3).map((x,i)=><small key={i}>• {x}</small>)}</div>}{agentContext?.agents&&<div className="chart-agent-status">{agentContext.agents.map(a=><span key={a.id} className={'agent-status agent-'+(a.status==='attention'||a.status==='insufficient_data'?'warn':'ok')} title={(a.findings||[]).map(x=>typeof x==='string'?x:JSON.stringify(x)).join(' · ')}>{a.name.replace(' Agent','')} · {a.status?.replaceAll('_',' ')}</span>)}</div>}{agentContext?.chart_context&&<div className="chart-context-grid">{agentContext.chart_context.technical?.filter(x=>!x.symbol||x.symbol===symbol).map((x,i)=><div key={i}><small>{x.symbol} · {x.timeframe||timeframe}</small><b>{x.classification?.replaceAll('_',' ')||'Technical context unavailable'}</b><span>Price {x.last_price??'—'} · Bull {x.confluence?.bullish_components??'—'}/8 · Bear {x.confluence?.bearish_components??'—'}/8</span><span>RSI {x.indicators?.rsi14??'—'} · VWAP {x.indicators?.session_vwap??'—'} · Rel Vol {x.indicators?.relative_volume20??'—'}</span></div>)}</div>}{agentContext?.multi_timeframe?.timeframes&&<div className="chart-mtf"><b>Multi-timeframe alignment</b><div>{['5m','15m','60m'].map(tf=>{const frame=agentContext.multi_timeframe.timeframes[tf];return <span key={tf}><small>{tf}</small><strong>{frame?.classification?.replaceAll('_',' ')||'Unavailable'}</strong><em>{frame?.indicators?.rsi14!=null?'RSI '+frame.indicators.rsi14:'No RSI'}</em></span>})}</div><small>{agentContext.multi_timeframe.alignment?.replaceAll('_',' ')||agentContext.multi_timeframe.warning||'Alignment unavailable'} · {agentContext.multi_timeframe.available_timeframes??0}/3 timeframes available</small></div>}{agentContext?.chart_context?.news?.length>0&&<div className="chart-news"><b>Latest market / event headlines</b>{agentContext.chart_context.news.slice(0,4).map((n,i)=><a key={n.url||i} href={n.url} target="_blank" rel="noreferrer"><span>{n.title}</span><small>{(n.event_categories||[]).join(', ')} · {n.published_at||'time unavailable'}</small></a>)}</div>}{agentContext?.chart_context?.psychology_checks?.length>0&&<details className="chart-psychology"><summary>Pre-trade psychology checklist</summary>{agentContext.chart_context.psychology_checks.map((p,i)=><p key={i}><b>{p.bias}:</b> {p.check}</p>)}</details>}{!agentContext&&<p className="hint">Sign in and run all-agent analysis to show the combined market, technical, event/news, psychology and risk review here.</p>}<small className="hint">All outputs are research context, not a personalised instruction or exchange-verified signal. Verify original source, market timestamp and risk before acting.</small></section><p className="hint">Candles and calculated EMA/VWAP overlays are research visuals. Free provider data may be delayed or unavailable; not exchange-grade.</p></section>
}