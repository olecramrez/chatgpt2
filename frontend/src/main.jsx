import React from 'react';
import ReactDOM from 'react-dom/client';

import App from './App';
import './styles.css';

function readBootstrap() {
  const bootstrapElement = document.getElementById('chat-cgene-react-bootstrap');
  if (!bootstrapElement?.textContent) {
    return {};
  }

  try {
    return JSON.parse(bootstrapElement.textContent);
  } catch (error) {
    console.warn('Failed to parse Chat CGENE bootstrap payload.', error);
    return {};
  }
}

const rootElement = document.getElementById('chat-cgene-react-root');

if (rootElement) {
  const bootstrap = readBootstrap();
  window.__CHAT_CGENE_BOOTSTRAP__ = bootstrap;

  ReactDOM.createRoot(rootElement).render(
    <React.StrictMode>
      <App bootstrap={bootstrap} />
    </React.StrictMode>,
  );

  window.requestAnimationFrame(() => {
    window.dispatchEvent(new Event('chat-cgene-react-ready'));
  });
}