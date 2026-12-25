import React from 'react';
import {createRoot} from 'react-dom/client';
import App from './App.jsx';
import './style.css';

if ('serviceWorker' in navigator && import.meta.env.PROD) {
  window.addEventListener('load', () => {
    navigator.serviceWorker.register('/Bharat-Intraday-AI/sw.js', {scope: '/Bharat-Intraday-AI/'})
      .catch(error => console.warn('App install support unavailable:', error));
  });
}
createRoot(document.getElementById('root')).render(<React.StrictMode><App/></React.StrictMode>);
