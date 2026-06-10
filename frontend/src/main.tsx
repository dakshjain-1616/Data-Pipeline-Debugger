import React from 'react'
import ReactDOM from 'react-dom/client'
import App from './App'
import './index.css'

const rootElement = document.getElementById('root');
if (!rootElement) {
  document.body.innerHTML = '<div style="padding:2rem;font-family:sans-serif"><h1>Startup Error</h1><p>Could not find the root element. Please check that index.html contains a &lt;div id="root"&gt;.</p></div>';
  throw new Error("Root element with id='root' not found in the document.");
}
ReactDOM.createRoot(rootElement).render(
  <React.StrictMode>
    <App />
  </React.StrictMode>,
)