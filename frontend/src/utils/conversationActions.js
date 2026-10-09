import { requestBootstrapUpdate } from './bootstrapMutations';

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

  return requestBootstrapUpdate(`/api/conversations/${conversationId}/bootstrap/`, {
    method: 'GET',
    setBootstrap,
  });
}