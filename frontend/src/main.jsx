import React from 'react';
import {createRoot} from 'react-dom/client';
import App from './App.jsx';
import './style.css';

if ('serviceWorker' in navigator && import.meta.env.PROD) {
  window.addEventListener('load', async () => {
    try {
      const base = import.meta.env.BASE_URL;
      const registration = await navigator.serviceWorker.register(base + 'sw.js', {
        scope: base,
        updateViaCache: 'none'
      });
      // Check for a new release whenever the installed app is opened.
      await registration.update();
      document.addEventListener('visibilitychange', () => {
        if (document.visibilityState === 'visible') registration.update().catch(() => {});
      });
    } catch (error) {
      console.warn('App install support unavailable:', error);
    }
  });
}
createRoot(document.getElementById('root')).render(<React.StrictMode><App/></React.StrictMode>);
