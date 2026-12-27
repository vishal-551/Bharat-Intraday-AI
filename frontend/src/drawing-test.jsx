import React,{useState} from 'react';
import {createRoot} from 'react-dom/client';
import MarketChart from './MarketChart.jsx';
import './style.css';

function DrawingTestHarness(){
 const [symbol,setSymbol]=useState('NIFTY 50');
 const [timeframe,setTimeframe]=useState('5m');
 return <main style={{padding:8,maxWidth:1200,margin:'0 auto'}}>
  <div style={{display:'flex',gap:8,marginBottom:8}}>
   <button onClick={()=>setSymbol('BANKNIFTY')}>Test symbol BANKNIFTY</button>
   <button onClick={()=>setTimeframe('15m')}>Test timeframe 15m</button>
   <button onClick={()=>{localStorage.clear();location.reload()}}>Reset test storage</button>
  </div>
  <MarketChart symbol={symbol} timeframe={timeframe} onSelectSymbol={setSymbol} onSelectTimeframe={setTimeframe}/>
 </main>;
}
createRoot(document.getElementById('root')).render(<DrawingTestHarness/>);
