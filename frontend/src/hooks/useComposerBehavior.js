import { useEffect } from 'react';

import { getBootstrap } from '../bootstrapStore';
import { emitNotice } from '../noticeBus';
import { requestBootstrapUpdate } from '../utils/bootstrapMutations';
import { submitConversationActionAsync } from '../utils/conversationActions';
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
    const actionField = composerForm.querySelector('#chat-cgene-composer-action');
    const promptHeightKey = 'chat-cgene-prompt-height';
    const promptDraftKey = `chat-cgene-prompt-draft-${conversationId}`;
    const chatScrollKey = 'chat-cgene-scroll-to-last-message';

    const setComposerAction = (value) => {
      if (actionField instanceof HTMLInputElement) {
        actionField.value = value;
      }
    };

    const scrollChatToLastMessage = () => {
      const lastMessage = document.getElementById('chat-cgene-last-message');
      if (lastMessage) {
        const top = Math.max(0, window.scrollY + lastMessage.getBoundingClientRect().top - 24);
        window.scrollTo({ top, behavior: 'auto' });
      }
    };

    const hidePendingState = () => {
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
    };

    const submitChatAsync = async () => {
      setComposerAction('chat_submit');
      const formData = new FormData(composerForm);
      const payload = await requestBootstrapUpdate(bootstrap.api.chatSubmitUrl, {
        method: 'POST',
        body: formData,
        setBootstrap,
      });

      resetTransientComposerState();
      hidePendingState();
      return payload;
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

    const clearFileSelection = () => {
      if (fileInput instanceof HTMLInputElement) {
        fileInput.value = '';
      }
    };

    const resetTransientComposerState = () => {
      clearAttachmentOnlyMode();
      clearFileSelection();

      if (promptSnapshot instanceof HTMLInputElement) {
        promptSnapshot.value = '';
      }
    };

    const parseFormattedTokenCount = (value) => {
      const numeric = String(value || '').replaceAll('.', '').replace(/[^0-9]/g, '');
      return numeric ? Number.parseInt(numeric, 10) : 0;
    };

    const estimatePromptTokens = (value) => {
      const text = String(value || '').trim();
      if (!text) {
        return 0;
      }

      return Math.max(1, Math.ceil(text.length / 4));
    };

    const emitImmediateBudgetNotice = (promptText) => {
      const currentBootstrap = getBootstrap();
      const ui = currentBootstrap?.ui;
      if (!ui) {
        return;
      }

      const promptTokens = estimatePromptTokens(promptText);
      const baseInputTokens = parseFormattedTokenCount(ui.contextTokens);
      const contextWindowTokens = parseFormattedTokenCount(ui.contextWindowTokens);
      const modelMaxOutputTokens = parseFormattedTokenCount(ui.modelMaxOutputTokens);
      const calculatedOutputTokens = parseFormattedTokenCount(ui.calculatedOutputTokens);
      const estimatedInputTokens = baseInputTokens + promptTokens;
      const estimatedRemainingTokens = Math.max(contextWindowTokens - estimatedInputTokens, 0);
      const estimatedOutputTokens = ui.automaticTokenManagement
        ? Math.max(Math.min(modelMaxOutputTokens, estimatedRemainingTokens - 1024), 0)
        : calculatedOutputTokens;

      const text = ui.automaticTokenManagement
        ? `Previsao antes do envio: entrada ${estimatedInputTokens.toLocaleString('pt-BR')} tokens, saida maxima ${estimatedOutputTokens.toLocaleString('pt-BR')} tokens, janela restante ${estimatedRemainingTokens.toLocaleString('pt-BR')} tokens.`
        : `Previsao antes do envio: entrada ${estimatedInputTokens.toLocaleString('pt-BR')} tokens, saida maxima usada ${estimatedOutputTokens.toLocaleString('pt-BR')} tokens, janela restante ${estimatedRemainingTokens.toLocaleString('pt-BR')} tokens. Gerenciamento automatico de tokens esta desligado.`;

      emitNotice({ id: Date.now(), text, variant: 'info' });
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

      if (!isAttachmentOnly) {
        emitImmediateBudgetNotice(text);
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

      setComposerAction('chat_submit');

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
      const submitter = event.submitter;
      const submitAction = submitter instanceof HTMLButtonElement ? submitter.value : '';

      if (submitAction === 'new_conversation') {
        setComposerAction('new_conversation');
        try {
          await submitConversationActionAsync(composerForm, bootstrap, setBootstrap);
          resetTransientComposerState();
        } catch (error) {
          console.error(error);
          composerForm.submit();
        }
        return;
      }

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

    const onBootstrapUpdated = () => {
      setComposerAction('chat_submit');
      resetTransientComposerState();
      hidePendingState();
    };

    prompt.addEventListener('mouseup', rememberPromptHeight);
    prompt.addEventListener('keyup', rememberPromptHeight);
    prompt.addEventListener('keydown', onPromptKeyDown);
    fileInput?.addEventListener('change', submitSelectedFiles);
    composerForm.addEventListener('submit', rememberPromptHeight);
    composerForm.addEventListener('submit', onComposerSubmit);
    window.addEventListener('chat-cgene:bootstrap-updated', onBootstrapUpdated);

    return () => {
      prompt.removeEventListener('mouseup', rememberPromptHeight);
      prompt.removeEventListener('keyup', rememberPromptHeight);
      prompt.removeEventListener('keydown', onPromptKeyDown);
      fileInput?.removeEventListener('change', submitSelectedFiles);
      composerForm.removeEventListener('submit', rememberPromptHeight);
      composerForm.removeEventListener('submit', onComposerSubmit);
      window.removeEventListener('chat-cgene:bootstrap-updated', onBootstrapUpdated);
    };
  }, [bootstrap, bootstrap.api.chatSubmitUrl, conversationId, setBootstrap]);
}