export async function submitConversationActionAsync(form, bootstrap, setBootstrap) {
  const formData = new FormData(form);
  const response = await fetch(bootstrap.api.conversationActionUrl, {
    method: 'POST',
    body: formData,
    headers: {
      'X-Requested-With': 'fetch',
    },
    credentials: 'same-origin',
  });

  if (!response.ok) {
    throw new Error(`Falha ao atualizar conversa: ${response.status}`);
  }

  const payload = await response.json();
  if (payload?.bootstrap) {
    setBootstrap(payload.bootstrap);
  }
}