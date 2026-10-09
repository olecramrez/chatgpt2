import { requestBootstrapUpdate } from './bootstrapMutations';

const conversationBootstrapCache = new Map();

export function primeConversationBootstrap(url, bootstrap) {
  if (!url || !bootstrap) {
    return;
  }
  conversationBootstrapCache.set(url, bootstrap);
}

export async function submitConversationActionAsync(form, bootstrap, setBootstrap) {
  const formData = new FormData(form);
  return requestBootstrapUpdate(bootstrap.api.conversationActionUrl, {
    method: 'POST',
    body: formData,
    setBootstrap,
  });
}

export async function loadConversationBootstrap(url, setBootstrap) {
  const conversationId = url.split('/').filter(Boolean).at(-1);
  if (!conversationId) {
    return null;
  }

  const cachedBootstrap = conversationBootstrapCache.get(url);
  if (cachedBootstrap) {
    setBootstrap(cachedBootstrap);
    return { bootstrap: cachedBootstrap, cached: true };
  }

  const payload = await requestBootstrapUpdate(`/api/conversations/${conversationId}/bootstrap/`, {
    method: 'GET',
    setBootstrap,
  });

  if (payload?.bootstrap) {
    conversationBootstrapCache.set(url, payload.bootstrap);
  }

  return payload;
}

export async function prefetchConversationBootstrap(url) {
  if (!url || conversationBootstrapCache.has(url)) {
    return;
  }

  const conversationId = url.split('/').filter(Boolean).at(-1);
  if (!conversationId) {
    return;
  }

  try {
    const payload = await requestBootstrapUpdate(`/api/conversations/${conversationId}/bootstrap/`, {
      method: 'GET',
      setBootstrap: () => {},
    });
    if (payload?.bootstrap) {
      conversationBootstrapCache.set(url, payload.bootstrap);
    }
  } catch {
    // Prefetch failures should not affect navigation.
  }
}