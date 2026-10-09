import { requestBootstrapUpdate } from './bootstrapMutations';

export async function submitConversationActionAsync(form, bootstrap, setBootstrap) {
  const formData = new FormData(form);
  return requestBootstrapUpdate(bootstrap.api.conversationActionUrl, {
    method: 'POST',
    body: formData,
    setBootstrap,
  });
}