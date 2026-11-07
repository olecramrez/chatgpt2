import React from 'react';
import ReactDOM from 'react-dom/client';

import App from './App';
import MainIsland from './MainIsland';
import SidebarIsland from './SidebarIsland';
import { hydrateBootstrapStore } from './bootstrapStore';
import './styles.css';

const bootstrap = hydrateBootstrapStore();
window.__CHAT_CGENE_BOOTSTRAP__ = bootstrap;

const legacyRootElement = document.getElementById('chat-cgene-react-root');
const islandsHostElement = document.getElementById('chat-cgene-react-islands-host');
const sidebarRootElement = document.getElementById('chat-cgene-react-sidebar-root');
const mainRootElement = document.getElementById('chat-cgene-react-main-root');

if (sidebarRootElement && mainRootElement) {
  window.__CHAT_CGENE_RUNTIME_MODE__ = 'islands';
  window.__CHAT_CGENE_ISLANDS_READY__ = true;

  if (islandsHostElement) {
    islandsHostElement.hidden = false;
  }

  if (legacyRootElement) {
    legacyRootElement.hidden = true;
  }

  ReactDOM.createRoot(sidebarRootElement).render(
    <React.StrictMode>
      <SidebarIsland />
    </React.StrictMode>,
  );

  ReactDOM.createRoot(mainRootElement).render(
    <React.StrictMode>
      <MainIsland />
    </React.StrictMode>,
  );
} else if (legacyRootElement) {
  window.__CHAT_CGENE_RUNTIME_MODE__ = 'legacy';
  window.__CHAT_CGENE_ISLANDS_READY__ = false;

  ReactDOM.createRoot(legacyRootElement).render(
    <React.StrictMode>
      <App bootstrap={bootstrap} />
    </React.StrictMode>,
  );
}