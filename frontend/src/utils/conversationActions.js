import { requestBootstrapUpdate } from './bootstrapMutations';

const conversationBootstrapCache = new Map();

function resetConversationBootstrapCache(nextBootstrap) {
  conversationBootstrapCache.clear();

  const nextConversationUrl = nextBootstrap?.conversation?.url || '';
  if (nextConversationUrl) {
    conversationBootstrapCache.set(nextConversationUrl, nextBootstrap);
  }
}

export function primeConversationBootstrap(url, bootstrap) {
  if (!url || !bootstrap) {
    return;
  }

  conversationBootstrapCache.set(url, bootstrap);
}

export async function submitConversationActionAsync(form, bootstrap, setBootstrap) {
  const formData = new FormData(form);
  const payload = await requestBootstrapUpdate(bootstrap.api.conversationActionUrl, {
    method: 'POST',
    body: formData,
    setBootstrap,
  });

  if (payload?.bootstrap) {
    resetConversationBootstrapCache(payload.bootstrap);
  }

  return payload;
}

export async function loadConversationBootstrap(url, setBootstrap) {
  const conversationId = url.split('/').filter(Boolean).at(-1);
  if (!conversationId) {
    return null;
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