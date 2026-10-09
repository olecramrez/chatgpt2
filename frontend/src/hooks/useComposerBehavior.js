import { useEffect } from 'react';

import { escapeHtml } from '../utils/forms';

export function useComposerBehavior(conversationId, bootstrap, setBootstrap) {
  useEffect(() => {
    const composerForm = document.getElementById('chat-cgene-composer-form');
    const prompt = document.getElementById('chat-cgene-prompt');
    const promptSnapshot = document.getElementById('chat-cgene-prompt-snapshot');
    const attachmentOnlyMode = document.getElementById('chat-cgene-attachment-only-mode');
    const pendingUserMessage = document.getElementById('chat-cgene-pending-user-message');
    const pendingUserContent = document.getElementById('chat-cgene-pending-user-content');
    const processingMessage = document.getElementById('chat-cgene-processing-message');
    const processingLabel = document.getElementById('chat-cgene-processing-label');
    const processingStatus = document.getElementById('chat-cgene-processing-status');
    const messagesContainer = document.querySelector('.chat-cgene-messages');

    if (!(composerForm instanceof HTMLFormElement) || !(prompt instanceof HTMLTextAreaElement)) {
      return undefined;
    }

    const fileInput = composerForm.querySelector('input[name="documents"]');
    const promptHeightKey = 'chat-cgene-prompt-height';
    const promptDraftKey = `chat-cgene-prompt-draft-${conversationId}`;
    const chatScrollKey = 'chat-cgene-scroll-to-last-message';

    const scrollChatToLastMessage = () => {
      const lastMessage = document.getElementById('chat-cgene-last-message');
      if (lastMessage) {
        const top = Math.max(0, window.scrollY + lastMessage.getBoundingClientRect().top - 24);
        window.scrollTo({ top, behavior: 'auto' });
      }
    };

    const syncBootstrapFromResponse = async (response) => {
      const payload = await response.json();
      if (payload?.bootstrap) {
        setBootstrap(payload.bootstrap);
      }

      if (pendingUserMessage) {
        pendingUserMessage.hidden = true;
      }

      if (processingMessage) {
        processingMessage.hidden = true;
      }

      if (processingStatus) {
        processingStatus.hidden = true;
        processingStatus.textContent = '';
      }

      const submitButton = composerForm.querySelector('#chat-cgene-send-button');
      if (submitButton instanceof HTMLButtonElement) {
        submitButton.disabled = false;
      }

      return payload;
    };

    const submitChatAsync = async () => {
      const formData = new FormData(composerForm);
      const response = await fetch(bootstrap.api.chatSubmitUrl, {
        method: 'POST',
        body: formData,
        headers: {
          'X-Requested-With': 'fetch',
        },
        credentials: 'same-origin',
      });

      if (!response.ok) {
        throw new Error(`Falha ao enviar mensagem: ${response.status}`);
      }

      return syncBootstrapFromResponse(response);
    };

    if (window.sessionStorage.getItem(chatScrollKey) === '1') {
      history.scrollRestoration = 'manual';
      let restoreAttempts = 0;
      const maxRestoreAttempts = 18;

      const restoreLatestResponsePosition = () => {
        scrollChatToLastMessage();
        restoreAttempts += 1;
        if (restoreAttempts < maxRestoreAttempts) {
          window.setTimeout(restoreLatestResponsePosition, 120);
          return;
        }
        window.sessionStorage.removeItem(chatScrollKey);
        history.scrollRestoration = 'auto';
      };

      restoreLatestResponsePosition();
    }

    const savedPromptHeight = Number(window.localStorage.getItem(promptHeightKey));
    if (!Number.isNaN(savedPromptHeight) && savedPromptHeight >= 96) {
      prompt.style.height = `${savedPromptHeight}px`;
    }

    const savedPromptDraft = window.sessionStorage.getItem(promptDraftKey);
    if (savedPromptDraft && !prompt.value) {
      prompt.value = savedPromptDraft;
      window.sessionStorage.removeItem(promptDraftKey);
    }

    const rememberPromptHeight = () => {
      window.localStorage.setItem(promptHeightKey, String(prompt.offsetHeight));
    };

    const clearAttachmentOnlyMode = () => {
      if (attachmentOnlyMode instanceof HTMLInputElement) {
        attachmentOnlyMode.value = '0';
      }
    };

    const showProcessingState = () => {
      const text = prompt.value.trim();
      const currentFileInput = composerForm.querySelector('input[name="documents"]');
      const hasFiles = currentFileInput instanceof HTMLInputElement && currentFileInput.files && currentFileInput.files.length > 0;
      const filesCount = currentFileInput instanceof HTMLInputElement && currentFileInput.files ? currentFileInput.files.length : 0;
      const isAttachmentOnly = hasFiles && !text;

      if (!text && !hasFiles) {
        return false;
      }

      if (pendingUserMessage && pendingUserContent) {
        pendingUserContent.innerHTML = escapeHtml(text || 'Anexando arquivo...').replaceAll('\n', '<br>');
        pendingUserMessage.hidden = false;
      }

      if (processingMessage) {
        processingMessage.hidden = false;
      }

      if (processingLabel) {
        processingLabel.textContent = isAttachmentOnly ? 'Anexando documentos' : 'Processando pergunta';
      }

      if (processingStatus) {
        if (isAttachmentOnly) {
          processingStatus.hidden = false;
          processingStatus.textContent = `${filesCount} documento(s) selecionado(s). Preparando anexo...`;
        } else {
          processingStatus.hidden = true;
          processingStatus.textContent = '';
        }
      }

      if (messagesContainer) {
        messagesContainer.querySelector('.chat-cgene-empty-state')?.setAttribute('hidden', 'hidden');
      }

      if (promptSnapshot instanceof HTMLInputElement) {
        promptSnapshot.value = prompt.value;
      }

      const submitButton = composerForm.querySelector('#chat-cgene-send-button');
      if (submitButton instanceof HTMLButtonElement) {
        submitButton.disabled = true;
      }

      prompt.value = '';
      prompt.focus();
      window.sessionStorage.setItem(chatScrollKey, '1');

      window.requestAnimationFrame(() => {
        pendingUserMessage?.scrollIntoView({ block: 'start', behavior: 'instant' });
      });

      return true;
    };

    const submitSelectedFiles = async () => {
      if (!(fileInput instanceof HTMLInputElement) || !fileInput.files || fileInput.files.length === 0) {
        return;
      }

      if (prompt.value) {
        window.sessionStorage.setItem(promptDraftKey, prompt.value);
      }

      if (attachmentOnlyMode instanceof HTMLInputElement) {
        attachmentOnlyMode.value = '1';
      }

      rememberPromptHeight();
      if (!showProcessingState()) {
        return;
      }

      try {
        await submitChatAsync();
      } catch (error) {
        console.error(error);
        if (pendingUserMessage) {
          pendingUserMessage.hidden = true;
        }
        if (processingMessage) {
          processingMessage.hidden = true;
        }
        const submitButton = composerForm.querySelector('#chat-cgene-send-button');
        if (submitButton instanceof HTMLButtonElement) {
          submitButton.disabled = false;
        }
      }
    };

    const onPromptKeyDown = async (event) => {
      if (event.key !== 'Enter' || event.shiftKey) {
        return;
      }

      event.preventDefault();
      const text = prompt.value.trim();
      const currentFileInput = composerForm.querySelector('input[name="documents"]');
      const hasFiles = currentFileInput instanceof HTMLInputElement && currentFileInput.files && currentFileInput.files.length > 0;

      if (!text && !hasFiles) {
        return;
      }

      window.sessionStorage.removeItem(promptDraftKey);
      clearAttachmentOnlyMode();
      rememberPromptHeight();
      if (!showProcessingState()) {
        return;
      }

      try {
        await submitChatAsync();
      } catch (error) {
        console.error(error);
        if (pendingUserMessage) {
          pendingUserMessage.hidden = true;
        }
        if (processingMessage) {
          processingMessage.hidden = true;
        }
        const submitButton = composerForm.querySelector('#chat-cgene-send-button');
        if (submitButton instanceof HTMLButtonElement) {
          submitButton.disabled = false;
        }
      }
    };

    const onComposerSubmit = async (event) => {
      event.preventDefault();
      if (!(attachmentOnlyMode instanceof HTMLInputElement) || attachmentOnlyMode.value !== '1') {
        window.sessionStorage.removeItem(promptDraftKey);
      }

      if (!showProcessingState()) {
        return;
      }

      try {
        await submitChatAsync();
      } catch (error) {
        console.error(error);
        if (pendingUserMessage) {
          pendingUserMessage.hidden = true;
        }
        if (processingMessage) {
          processingMessage.hidden = true;
        }
        const submitButton = composerForm.querySelector('#chat-cgene-send-button');
        if (submitButton instanceof HTMLButtonElement) {
          submitButton.disabled = false;
        }
      }
    };

    prompt.addEventListener('mouseup', rememberPromptHeight);
    prompt.addEventListener('keyup', rememberPromptHeight);
    prompt.addEventListener('keydown', onPromptKeyDown);
    fileInput?.addEventListener('change', submitSelectedFiles);
    composerForm.addEventListener('submit', rememberPromptHeight);
    composerForm.addEventListener('submit', onComposerSubmit);

    return () => {
      prompt.removeEventListener('mouseup', rememberPromptHeight);
      prompt.removeEventListener('keyup', rememberPromptHeight);
      prompt.removeEventListener('keydown', onPromptKeyDown);
      fileInput?.removeEventListener('change', submitSelectedFiles);
      composerForm.removeEventListener('submit', rememberPromptHeight);
      composerForm.removeEventListener('submit', onComposerSubmit);
    };
  }, [bootstrap.api.chatSubmitUrl, conversationId, setBootstrap]);
}