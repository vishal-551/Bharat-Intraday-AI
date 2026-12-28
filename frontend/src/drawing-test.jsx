import React,{Component,useState} from 'react';
import {createRoot} from 'react-dom/client';
import MarketChart from './MarketChart.jsx';
import './style.css';

class HarnessErrorBoundary extends Component{
 state={error:null};
 static getDerivedStateFromError(error){return {error};}
 componentDidCatch(error,info){window.__drawingHarnessError={message:error?.message,stack:error?.stack,componentStack:info?.componentStack};}
 render(){if(this.state.error)return <pre role="alert" style={{whiteSpace:'pre-wrap',padding:16,color:'#ff8b9b'}}>MarketChart render failed: {this.state.error.message}</pre>;return this.props.children;}
}
function DrawingTestHarness(){
 const [symbol,setSymbol]=useState('NIFTY 50');
 const [timeframe,setTimeframe]=useState('5m');
 return <HarnessErrorBoundary><main data-testid="drawing-harness" style={{padding:8,maxWidth:1200,margin:'0 auto'}}>
  <div style={{display:'flex',gap:8,marginBottom:8,flexWrap:'wrap'}}>
   <button onClick={()=>setSymbol('BANKNIFTY')}>Test symbol BANKNIFTY</button>
   <button onClick={()=>setTimeframe('15m')}>Test timeframe 15m</button>
   <button onClick={()=>{localStorage.clear();location.reload()}}>Reset test storage</button>
  </div>
  <MarketChart symbol={symbol} timeframe={timeframe} onSelectSymbol={setSymbol} onSelectTimeframe={setTimeframe}/>
 </main></HarnessErrorBoundary>;
}
createRoot(document.getElementById('root')).render(<DrawingTestHarness/>);
