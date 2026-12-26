import React,{useEffect,useRef,useState} from 'react';
import {createChart,CandlestickSeries,LineSeries,HistogramSeries} from 'lightweight-charts';

const API=(import.meta.env.VITE_API_URL||'').replace(/\/$/,'')+'/api';
export default function MarketChart({symbol,timeframe,onStatus,onPrice,paperConnected=false,onConnect,signal,onPaperOrder}){
 const host=useRef(null),chartRef=useRef(null),[state,setState]=useState('Loading candles…'),[show,setShow]=useState({ema:true,vwap:true,volume:true});
 useEffect(()=>{
  if(!host.current)return;
  const chart=createChart(host.current,{autoSize:true,layout:{background:{color:'#0d1929'},textColor:'#a9bacd'},grid:{vertLines:{color:'#1c3046'},horzLines:{color:'#1c3046'}},rightPriceScale:{borderColor:'#2a4059'},timeScale:{borderColor:'#2a4059',timeVisible:true,secondsVisible:false},crosshair:{mode:1}});
  chartRef.current={chart,ema9:null,ema20:null,vwap:null,volume:null};
  const candles=chart.addSeries(CandlestickSeries,{upColor:'#27c99a',downColor:'#ff647c',borderUpColor:'#27c99a',borderDownColor:'#ff647c',wickUpColor:'#27c99a',wickDownColor:'#ff647c'});
  const ema9=chart.addSeries(LineSeries,{color:'#f5c451',lineWidth:2,priceLineVisible:false,lastValueVisible:true});
  const ema20=chart.addSeries(LineSeries,{color:'#66aaff',lineWidth:2,priceLineVisible:false,lastValueVisible:true});
  const vwap=chart.addSeries(LineSeries,{color:'#c18cff',lineWidth:2,priceLineVisible:false,lastValueVisible:true});
  const volume=chart.addSeries(HistogramSeries,{priceFormat:{type:'volume'},priceScaleId:'volume',priceLineVisible:false,lastValueVisible:false});
  chartRef.current={chart,ema9,ema20,vwap,volume};
  chart.priceScale('volume').applyOptions({scaleMargins:{top:.82,bottom:0}});
  let active=true;
  (async()=>{
   try{
    if(!import.meta.env.VITE_API_URL)throw new Error('Backend abhi deploy/configure nahi hai. Neeche diye gaye Render setup ke baad VITE_API_URL set karna hoga.');
    const res=await fetch(API+'/candles/'+encodeURIComponent(symbol)+'?timeframe='+timeframe);
    const json=await res.json();if(!res.ok)throw new Error(json.detail||'Market data unavailable');
    const rows=(json.candles||[]).map(x=>({...x,time:Math.floor(new Date(x.time).getTime()/1000)})).filter(x=>Number.isFinite(x.time)&&x.open&&x.high&&x.low&&x.close);
    if(!rows.length)throw new Error('Provider ne candles return nahi kiye.');
    candles.setData(rows);onPrice?.(rows[rows.length-1].close);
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
 },[symbol,timeframe]);
 useEffect(()=>{const s=chartRef.current;if(!s)return;s.ema9.applyOptions({visible:show.ema});s.ema20.applyOptions({visible:show.ema});s.vwap.applyOptions({visible:show.vwap});s.volume.applyOptions({visible:show.volume});},[show]);
 return <section className="chart-panel"><div className="chart-head"><div><h2>{symbol} · {timeframe}</h2><small>OHLC candles · India market session time</small></div><div className="chart-toggles">{Object.keys(show).map(k=><button key={k} className={show[k]?'selected':''} onClick={()=>setShow(p=>({...p,[k]:!p[k]}))}>{k.toUpperCase()}</button>)}</div></div><div className="chart-stage"><div ref={host} className="chart-canvas"/>{signal&&<div className="agent-chart-chip"><b>AI RESEARCH</b><strong>{signal.label}</strong><small>{signal.detail}</small></div>}{paperConnected&&<div className="chart-order-overlay"><span>Paper Trading connected</span><div><button className="overlay-buy" onClick={()=>onPaperOrder?.('BUY')}>BUY</button><button className="overlay-sell" onClick={()=>onPaperOrder?.('SELL')}>SELL</button></div></div>}</div>{state&&<div className="chart-state">{state}</div>}<p className="hint">Candles and calculated EMA/VWAP overlays are research visuals. Free provider data may be delayed or unavailable; not exchange-grade.</p></section>
}