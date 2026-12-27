import React from 'react';
import {createRoot} from 'react-dom/client';
import App from './App.jsx';
import './style.css';

class AppErrorBoundary extends React.Component {
  constructor(props) {
    super(props);
    this.state = { error: null };
  }
  static getDerivedStateFromError(error) {
    return { error };
  }
  componentDidCatch(error, info) {
    console.error('Bharat Trade render failure:', error, info.componentStack);
  }
  render() {
    if (this.state.error) {
      return <main style={{maxWidth:760,margin:'8vh auto',padding:24,color:'#e8eef7',fontFamily:'Arial,sans-serif'}}>
        <h1 style={{color:'#ff829b'}}>Bharat Trade could not render</h1>
        <p>The page loaded, but the dashboard encountered a frontend error. Refresh once; if it continues, share this diagnostic with support.</p>
        <pre style={{whiteSpace:'pre-wrap',overflowWrap:'anywhere',padding:16,background:'#101e30',borderRadius:10,color:'#ffd3a6'}}>{String(this.state.error?.stack || this.state.error)}</pre>
        <button onClick={()=>window.location.reload()}>Reload dashboard</button>
      </main>;
    }
    return this.props.children;
  }
}

const rootElement = document.getElementById('root');
if (!rootElement) {
  document.body.innerHTML = '<main style="padding:24px;color:#e8eef7;font-family:Arial,sans-serif"><h1>Bharat Trade</h1><p>Dashboard root element is missing. Please refresh the page.</p></main>';
} else {
  createRoot(rootElement).render(<React.StrictMode><AppErrorBoundary><App/></AppErrorBoundary></React.StrictMode>);
}

if ('serviceWorker' in navigator && import.meta.env.PROD) {
  window.addEventListener('load', async () => {
    try {
      const base = import.meta.env.BASE_URL;
      const registration = await navigator.serviceWorker.register(base + 'sw.js', {
        scope: base,
        updateViaCache: 'none'
      });
      await registration.update();
      document.addEventListener('visibilitychange', () => {
        if (document.visibilityState === 'visible') registration.update().catch(() => {});
      });
    } catch (error) {
      console.warn('App install support unavailable:', error);
    }
  });
}
