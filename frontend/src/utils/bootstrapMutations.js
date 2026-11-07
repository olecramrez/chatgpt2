export async function requestBootstrapUpdate(url, { method = 'POST', body, setBootstrap } = {}) {
  const csrfToken = document.querySelector('[name="csrfmiddlewaretoken"]')?.value || '';
  const response = await fetch(url, {
    method,
    body,
    headers: {
      'X-Requested-With': 'fetch',
      ...(csrfToken ? { 'X-CSRFToken': csrfToken } : {}),
    },
    credentials: 'same-origin',
  });

  if (!response.ok) {
    throw new Error(`Falha na requisicao: ${response.status}`);
  }

  const payload = await response.json();
  if (payload?.bootstrap) {
    setBootstrap(payload.bootstrap);
    window.dispatchEvent(new CustomEvent('chat-cgene:bootstrap-updated'));
  }

  return payload;
}