const BOOTSTRAP_EVENT = 'chat-cgene:bootstrap-store-updated';

function readBootstrapScript() {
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

function writeBootstrapScript(bootstrap) {
  const bootstrapElement = document.getElementById('chat-cgene-react-bootstrap');
  if (!bootstrapElement) {
    return;
  }

  try {
    bootstrapElement.textContent = JSON.stringify(bootstrap ?? {});
  } catch (error) {
    console.warn('Failed to serialize Chat CGENE bootstrap payload.', error);
  }
}

let currentBootstrap = window.__CHAT_CGENE_BOOTSTRAP__ || readBootstrapScript();

export function getBootstrap() {
  return currentBootstrap;
}

export function setBootstrap(nextBootstrap) {
  currentBootstrap = nextBootstrap || {};
  window.__CHAT_CGENE_BOOTSTRAP__ = currentBootstrap;
  writeBootstrapScript(currentBootstrap);
  window.dispatchEvent(new CustomEvent(BOOTSTRAP_EVENT, { detail: currentBootstrap }));
}

export function subscribeBootstrap(listener) {
  const handler = (event) => {
    listener(event.detail || currentBootstrap);
  };

  window.addEventListener(BOOTSTRAP_EVENT, handler);
  return () => {
    window.removeEventListener(BOOTSTRAP_EVENT, handler);
  };
}

export function hydrateBootstrapStore() {
  const bootstrap = window.__CHAT_CGENE_BOOTSTRAP__ || readBootstrapScript();
  currentBootstrap = bootstrap;
  window.__CHAT_CGENE_BOOTSTRAP__ = bootstrap;
  return bootstrap;
}