/**
 * apps/desktop/src/renderer/main.tsx
 * Renderer entry point — mounts the React app.
 * Full UI implementation is done by MOD-02 agent in App.tsx.
 */
import React from 'react'
import ReactDOM from 'react-dom/client'
import App from './App'
import './index.css'

ReactDOM.createRoot(document.getElementById('root')!).render(
  <React.StrictMode>
    <App />
  </React.StrictMode>
)
