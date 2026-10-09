import { useEffect, useRef } from 'react';

const TEXT = {
  appTitle: 'Chat CGENE',
  assistant: 'Assistente',
  attachDocuments: 'Adicionar Documentos',
  ativaTodos: 'Ativar todos',
  active: 'Ativo',
  anexaHint: 'Formatos permitidos: PDF, DOCX, XLSX, XLS, PPTX, ZIP, 7Z, RAR, TXT, MD, HTML, JSON, JSONL, CSV, PY e imagens.',
  auto: 'Auto',
  chatSubtitle: 'Converse normalmente ou anexe documentos pela caixa de mensagem.',
  clearDocuments: 'Remover todos os documentos',
  composerHint: '`Enter` envia. `Shift+Enter` quebra linha.',
  composerPlaceholder: 'Digite sua mensagem...',
  configuracoes: 'Configura\u00e7\u00f5es',
  conversaInteira: 'Conversa inteira',
  conversas: 'Conversas',
  deleteConversation: 'Excluir conversa',
  deleteLastExchange: 'Deletar ultima pergunta e resposta',
  desativaTodos: 'Desativar todos',
  disabled: 'Desativado',
  documentos: 'Documentos',
  downloads: 'Downloads',
  enviar: 'Enviar',
  indexConversationButton: 'Indexar conversas selecionadas',
  indexConversationLabel: 'Conversas para indexar',
  indexPrevious: 'Indexar conversas anteriores',
  latestAnswer: 'Ultima resposta',
  latestAnswerEmpty: 'A ultima resposta aparecera aqui.',
  model: 'Modelo',
  newConversation: 'Nova conversa',
  noConversations: 'Nenhuma conversa.',
  noDocuments: 'Nenhum documento anexado.',
  noMessages: 'Nenhuma mensagem ainda.',
  ocrCaptionAuto: 'PDFs e imagens seguem a configuracao automatica do ambiente.',
  ocrCaptionLocal: 'PDFs e imagens vao usar apenas OCR local.',
  ocrCaptionMistral: 'PDFs e imagens vao tentar OCR via Mistral, com fallback local quando houver falha.',
  ocrLabel: 'OCR para PDFs e imagens',
  progressLabel: 'Contexto selecionado',
  progressNearLimit: 'O contexto esta proximo do limite maximo do modelo.',
  progressWarning: 'O contexto ja utiliza mais de 75% do limite disponivel.',
  progressTotalPrefix: 'Total selecionado:',
  renameConversation: 'Alterar titulo da conversa',
  saveTitle: 'Salvar titulo',
  sensitiveModelNote: 'O modelo roda em GPU no ambiente autorizado. Por isso, o Chat tem selo verde para uso com dados sensiveis.',
  settingsTemperature: 'Temperatura',
  splitLargeFile: 'Dividir arquivo grande ao anexar',
  userLabel: 'Voce',
};

function HiddenInput({ name, value, ...props }) {
  return <input type="hidden" name={name} value={value} {...props} />;
}

function CsrfToken({ token }) {
  return <HiddenInput name="csrfmiddlewaretoken" value={token} />;
}

function autoSubmit(event) {
  event.currentTarget.form?.requestSubmit();
}

function renderOcrCaption(mode) {
  if (mode === 'mistral') {
    return TEXT.ocrCaptionMistral;
  }
  if (mode === 'local') {
    return TEXT.ocrCaptionLocal;
  }
  return TEXT.ocrCaptionAuto;
}

function escapeHtml(value) {
  return value
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;')
    .replaceAll("'", '&#39;');
}

function useSidebarBehavior(appRef, resizerRef, sidebarRef) {
  useEffect(() => {
    const app = appRef.current;
    const resizer = resizerRef.current;
    const sidebar = sidebarRef.current;
    if (!app || !sidebar) {
      return undefined;
    }

    const sidebarScrollKey = 'chat-cgene-sidebar-scroll-top';
    const storageKey = 'chat-cgene-sidebar-width';
    const minWidth = 280;
    const maxWidth = 720;

    const savedScrollTop = Number(window.localStorage.getItem(sidebarScrollKey));
    const restoreSidebarScroll = () => {
      if (!Number.isNaN(savedScrollTop) && savedScrollTop > 0) {
        sidebar.scrollTop = savedScrollTop;
      }
    };

    restoreSidebarScroll();
    window.requestAnimationFrame(() => {
      restoreSidebarScroll();
      window.requestAnimationFrame(restoreSidebarScroll);
    });

    const rememberSidebarScroll = () => {
      window.localStorage.setItem(sidebarScrollKey, String(sidebar.scrollTop));
    };

    sidebar.addEventListener('scroll', rememberSidebarScroll, { passive: true });
    const forms = Array.from(document.querySelectorAll('.chat-cgene-sidebar form'));
    forms.forEach((form) => {
      form.addEventListener('submit', rememberSidebarScroll);
    });

    if (!resizer || window.innerWidth <= 1100) {
      return () => {
        sidebar.removeEventListener('scroll', rememberSidebarScroll);
        forms.forEach((form) => {
          form.removeEventListener('submit', rememberSidebarScroll);
        });
      };
    }

    const setSidebarWidth = (width) => {
      const bounded = Math.min(maxWidth, Math.max(minWidth, width));
      app.style.setProperty('--chat-cgene-sidebar-width', `${bounded}px`);
      window.localStorage.setItem(storageKey, String(bounded));
    };

    const savedWidth = Number(window.localStorage.getItem(storageKey));
    if (!Number.isNaN(savedWidth) && savedWidth) {
      setSidebarWidth(savedWidth);
    }

    let isDragging = false;

    const stopDragging = () => {
      if (!isDragging) {
        return;
      }
      isDragging = false;
      document.body.classList.remove('chat-cgene-resizing');
    };

    const onPointerMove = (event) => {
      if (!isDragging) {
        return;
      }
      setSidebarWidth(event.clientX);
    };

    const onPointerDown = (event) => {
      isDragging = true;
      document.body.classList.add('chat-cgene-resizing');
      resizer.setPointerCapture(event.pointerId);
      event.preventDefault();
    };

    const onResize = () => {
      if (window.innerWidth <= 1100) {
        app.style.removeProperty('--chat-cgene-sidebar-width');
      }
    };

    resizer.addEventListener('pointerdown', onPointerDown);
    resizer.addEventListener('pointermove', onPointerMove);
    resizer.addEventListener('pointerup', stopDragging);
    resizer.addEventListener('pointercancel', stopDragging);
    window.addEventListener('pointerup', stopDragging);
    window.addEventListener('resize', onResize);

    return () => {
      sidebar.removeEventListener('scroll', rememberSidebarScroll);
      forms.forEach((form) => {
        form.removeEventListener('submit', rememberSidebarScroll);
      });
      resizer.removeEventListener('pointerdown', onPointerDown);
      resizer.removeEventListener('pointermove', onPointerMove);
      resizer.removeEventListener('pointerup', stopDragging);
      resizer.removeEventListener('pointercancel', stopDragging);
      window.removeEventListener('pointerup', stopDragging);
      window.removeEventListener('resize', onResize);
    };
  }, [appRef, resizerRef, sidebarRef]);
}

function useComposerBehavior(conversationId) {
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

    const submitSelectedFiles = () => {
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
      showProcessingState();
      composerForm.requestSubmit();
    };

    const onPromptKeyDown = (event) => {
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
      showProcessingState();
      composerForm.requestSubmit();
    };

    const onComposerSubmit = () => {
      if (!(attachmentOnlyMode instanceof HTMLInputElement) || attachmentOnlyMode.value !== '1') {
        window.sessionStorage.removeItem(promptDraftKey);
      }
      showProcessingState();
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
  }, [conversationId]);
}

function Sidebar({ bootstrap }) {
  const { conversation, conversations, csrfToken, documents, downloads, indexableConversations, sidebar, ui } = bootstrap;
  const actionUrl = conversation.url;

  return (
    <aside className="chat-cgene-sidebar">
      <div className="chat-cgene-sidebar-form">
        <section className="chat-cgene-section">
          <h1 className="chat-cgene-sidebar-title">{TEXT.appTitle}</h1>
        </section>

        <section className="chat-cgene-section">
          <form method="post" action={actionUrl} className="chat-cgene-stack">
            <CsrfToken token={csrfToken} />
            <HiddenInput name="action" value="update_sidebar" />
            <label className="chat-cgene-label" htmlFor="model">{TEXT.model}</label>
            <select id="model" name="model" className="chat-cgene-select" defaultValue={sidebar.model} onChange={autoSubmit}>
              {sidebar.models?.map((model) => (
                <option key={model} value={model}>{model}</option>
              ))}
            </select>
            {sidebar.model === 'deepseek-ai/DeepSeek-V4-Flash' ? (
              <p className="chat-cgene-note">{TEXT.sensitiveModelNote}</p>
            ) : null}
            {sidebar.showReasoning ? (
              <div className="chat-cgene-inline-options">
                {sidebar.reasoningOptions?.map((option) => (
                  <label className="chat-cgene-radio-pill" key={option}>
                    <input
                      type="radio"
                      name="reasoning_effort"
                      value={option}
                      defaultChecked={sidebar.reasoningEffort === option}
                      onChange={autoSubmit}
                    />
                    <span>{option}</span>
                  </label>
                ))}
              </div>
            ) : null}
          </form>
        </section>

        <section className="chat-cgene-section">
          <form method="post" action={actionUrl} className="chat-cgene-stack">
            <CsrfToken token={csrfToken} />
            <HiddenInput name="action" value="update_sidebar" />
            <label className="chat-cgene-label" htmlFor="document_ocr_mode">{TEXT.ocrLabel}</label>
            <select
              id="document_ocr_mode"
              name="document_ocr_mode"
              className="chat-cgene-select"
              defaultValue={sidebar.documentOcrMode}
              onChange={autoSubmit}
            >
              {sidebar.ocrModeOptions?.map((option) => (
                <option key={option.value} value={option.value}>{option.label}</option>
              ))}
            </select>
            <p className="chat-cgene-caption">{renderOcrCaption(sidebar.documentOcrMode)}</p>
          </form>
        </section>

        <hr className="chat-cgene-divider" />

        <section className="chat-cgene-section">
          <form method="post" action={actionUrl}>
            <CsrfToken token={csrfToken} />
            <HiddenInput name="action" value="new_conversation" />
            <button type="submit" className="chat-cgene-button chat-cgene-button-primary">{TEXT.newConversation}</button>
          </form>
        </section>

        <section className="chat-cgene-section">
          <h2 className="chat-cgene-subheader">{TEXT.renameConversation}</h2>
          <div className="chat-cgene-stack">
            <form method="post" action={actionUrl}>
              <CsrfToken token={csrfToken} />
              <HiddenInput name="action" value="rename_conversation" />
              <input type="text" name="title" defaultValue={conversation.title} className="chat-cgene-input" />
              <button type="submit" className="chat-cgene-button">{TEXT.saveTitle}</button>
            </form>
            <form method="post" action={actionUrl}>
              <CsrfToken token={csrfToken} />
              <HiddenInput name="action" value="delete_conversation" />
              <button type="submit" className="chat-cgene-button chat-cgene-button-danger">{TEXT.deleteConversation}</button>
            </form>
          </div>
        </section>

        <section className="chat-cgene-section">
          <details open>
            <summary>{TEXT.conversas}</summary>
            <nav className="chat-cgene-conversation-list">
              {conversations?.length ? conversations.map((item) => (
                item.id === ui.currentConversationId ? (
                  <span key={item.id} className="chat-cgene-current-link">{item.title}</span>
                ) : (
                  <a key={item.id} href={item.url} className="chat-cgene-conversation-link">{item.title}</a>
                )
              )) : <span className="chat-cgene-caption">{TEXT.noConversations}</span>}
            </nav>
          </details>
        </section>

        <section className="chat-cgene-section">
          <h2 className="chat-cgene-subheader">{TEXT.downloads}</h2>
          <div className="chat-cgene-stack">
            <div>
              <p className="chat-cgene-caption">{TEXT.latestAnswer}</p>
              {downloads.latest ? (
                <form method="get" action={downloads.latest.url} className="chat-cgene-download-form">
                  <div className="chat-cgene-download-row">
                    <select name="extension" className="chat-cgene-select" defaultValue={downloads.latest.extension}>
                      {ui.downloadsFormatOptions?.map((extension) => (
                        <option key={extension} value={extension}>{extension.toUpperCase()}</option>
                      ))}
                    </select>
                    <button type="submit" className="chat-cgene-button chat-cgene-button-link">Baixar</button>
                  </div>
                </form>
              ) : <p className="chat-cgene-caption">{TEXT.latestAnswerEmpty}</p>}
            </div>
            <div>
              <p className="chat-cgene-caption">{TEXT.conversaInteira}</p>
              <form method="get" action={downloads.conversation.url} className="chat-cgene-download-form">
                <div className="chat-cgene-download-row">
                  <select name="extension" className="chat-cgene-select" defaultValue={downloads.conversation.extension}>
                    {ui.downloadsFormatOptions?.map((extension) => (
                      <option key={extension} value={extension}>{extension.toUpperCase()}</option>
                    ))}
                  </select>
                  <button type="submit" className="chat-cgene-button chat-cgene-button-link">Baixar</button>
                </div>
              </form>
            </div>
          </div>
        </section>

        <hr className="chat-cgene-divider" />

        <section className="chat-cgene-section">
          <h2 className="chat-cgene-subheader">{TEXT.documentos}</h2>
          <form method="post" action={actionUrl} className="chat-cgene-stack">
            <CsrfToken token={csrfToken} />
            <HiddenInput name="action" value="update_sidebar" />
            <HiddenInput name="split_large_file" value="0" />
            <label className="chat-cgene-checkbox-line">
              <input type="checkbox" name="split_large_file" value="1" defaultChecked={sidebar.splitLargeFile} onChange={autoSubmit} />
              <span>{TEXT.splitLargeFile}</span>
            </label>
            {sidebar.splitLargeFile ? (
              <div className="chat-cgene-inline-options chat-cgene-split-options">
                {sidebar.fileSplitTokenOptions?.map((option) => (
                  <label className="chat-cgene-radio-pill" key={option.label}>
                    <input
                      type="radio"
                      name="file_split_max_tokens"
                      value={option.label}
                      defaultChecked={sidebar.selectedSplitLabel === option.label}
                      onChange={autoSubmit}
                    />
                    <span>{option.label}</span>
                  </label>
                ))}
              </div>
            ) : null}
          </form>

          {indexableConversations?.length ? (
            <>
              <form method="post" action={actionUrl} className="chat-cgene-stack">
                <CsrfToken token={csrfToken} />
                <HiddenInput name="action" value="update_sidebar" />
                <HiddenInput name="index_previous_conversations" value="0" />
                <label className="chat-cgene-checkbox-line">
                  <input
                    type="checkbox"
                    name="index_previous_conversations"
                    value="1"
                    defaultChecked={sidebar.indexPreviousConversations}
                    onChange={autoSubmit}
                  />
                  <span>{TEXT.indexPrevious}</span>
                </label>
              </form>

              {sidebar.indexPreviousConversations ? (
                <form method="post" action={actionUrl} className="chat-cgene-stack">
                  <CsrfToken token={csrfToken} />
                  <HiddenInput name="action" value="index_conversations" />
                  <label className="chat-cgene-label" htmlFor="indexed_conversation_ids">{TEXT.indexConversationLabel}</label>
                  <select id="indexed_conversation_ids" name="indexed_conversation_ids" className="chat-cgene-select chat-cgene-multiselect" multiple>
                    {indexableConversations.map((item) => (
                      <option key={item.id} value={item.id}>{`${item.title} (${item.message_count} mensagens)`}</option>
                    ))}
                  </select>
                  <button type="submit" className="chat-cgene-button">{TEXT.indexConversationButton}</button>
                </form>
              ) : null}
            </>
          ) : null}

          <div className="chat-cgene-progress-shell">
            <p className="chat-cgene-label">{TEXT.progressLabel}</p>
            <div className="chat-cgene-progress-track">
              <span className="chat-cgene-progress-bar" style={{ width: `${ui.contextPercentage}%` }}></span>
            </div>
            <p className="chat-cgene-caption">{`${TEXT.progressTotalPrefix} ${ui.contextTokens} / 500.000 tokens`}</p>
            {ui.contextNearLimit ? <p className="chat-cgene-alert chat-cgene-alert-warning">{TEXT.progressNearLimit}</p> : null}
            {!ui.contextNearLimit && ui.contextWarning ? <p className="chat-cgene-alert">{TEXT.progressWarning}</p> : null}
          </div>

          {documents?.length ? (
            <div className="chat-cgene-bulk-actions">
              <form method="post" action={actionUrl}>
                <CsrfToken token={csrfToken} />
                <HiddenInput name="action" value="set_all_documents_enabled" />
                <HiddenInput name="enabled" value="1" />
                <button type="submit" className="chat-cgene-button">{TEXT.ativaTodos}</button>
              </form>
              <form method="post" action={actionUrl}>
                <CsrfToken token={csrfToken} />
                <HiddenInput name="action" value="set_all_documents_enabled" />
                <HiddenInput name="enabled" value="0" />
                <button type="submit" className="chat-cgene-button">{TEXT.desativaTodos}</button>
              </form>
            </div>
          ) : null}

          <div className="chat-cgene-document-list">
            {documents?.length ? documents.map((document) => (
              <article className="chat-cgene-document-item" key={`${document.index}-${document.name}`}>
                <form method="post" action={actionUrl} className="chat-cgene-document-toggle">
                  <CsrfToken token={csrfToken} />
                  <HiddenInput name="action" value="toggle_document" />
                  <HiddenInput name="document_index" value={document.index} />
                  <HiddenInput name="enabled" value={document.enabled ? '0' : '1'} />
                  <button type="submit" className={`chat-cgene-toggle-button ${document.enabled ? 'is-enabled' : ''}`}>
                    {document.enabled ? TEXT.active : TEXT.disabled}
                  </button>
                </form>
                <div className="chat-cgene-document-info">
                  <div className="chat-cgene-attached-document">{document.name}</div>
                  <div className="chat-cgene-attached-document-meta">{`${document.tokens_estimated} tokens estimados | ${document.backend_label}${document.note ? ` | ${document.note}` : ''}`}</div>
                </div>
                <form method="post" action={actionUrl}>
                  <CsrfToken token={csrfToken} />
                  <HiddenInput name="action" value="remove_document" />
                  <HiddenInput name="document_index" value={document.index} />
                  <button type="submit" className="chat-cgene-icon-button">X</button>
                </form>
              </article>
            )) : <p className="chat-cgene-caption">{TEXT.noDocuments}</p>}
          </div>

          {documents?.length ? (
            <form method="post" action={actionUrl}>
              <CsrfToken token={csrfToken} />
              <HiddenInput name="action" value="clear_documents" />
              <button type="submit" className="chat-cgene-button chat-cgene-button-danger">{TEXT.clearDocuments}</button>
            </form>
          ) : null}
        </section>

        <hr className="chat-cgene-divider" />

        <section className="chat-cgene-section">
          <h2 className="chat-cgene-subheader">{TEXT.configuracoes}</h2>
          <form method="post" action={actionUrl} className="chat-cgene-stack">
            <CsrfToken token={csrfToken} />
            <HiddenInput name="action" value="update_sidebar" />
            <label className="chat-cgene-label" htmlFor="temperature">{TEXT.settingsTemperature}</label>
            <input id="temperature" name="temperature" type="range" min="0" max="1" step="0.1" defaultValue={sidebar.temperature} onChange={autoSubmit} />
            <div className="chat-cgene-caption">{sidebar.temperature}</div>
          </form>
        </section>
      </div>
    </aside>
  );
}

function Messages({ bootstrap }) {
  const { messages, ui } = bootstrap;

  return (
    <section className="chat-cgene-messages">
      {messages?.length ? messages.map((message, index) => {
        const isLast = index === messages.length - 1;
        return (
          <article
            key={message.index}
            className={`chat-cgene-message chat-cgene-message-${message.role}`}
            id={isLast ? 'chat-cgene-last-message' : undefined}
          >
            <div className={`chat-cgene-avatar chat-cgene-avatar-${message.role}`} aria-hidden="true"></div>
            <div className="chat-cgene-message-body">
              <div className="chat-cgene-markdown" dangerouslySetInnerHTML={{ __html: message.rendered_html }}></div>
              {message.role === 'user' && message.metadata ? <div className="chat-cgene-caption">({message.metadata})</div> : null}
            </div>
          </article>
        );
      }) : <div className="chat-cgene-empty-state">{TEXT.noMessages}</div>}

      <article className="chat-cgene-message chat-cgene-message-user chat-cgene-pending-message" id="chat-cgene-pending-user-message" hidden>
        <div className="chat-cgene-avatar chat-cgene-avatar-user" aria-hidden="true"></div>
        <div className="chat-cgene-message-body">
          <div className="chat-cgene-markdown" id="chat-cgene-pending-user-content"></div>
        </div>
      </article>

      <article className="chat-cgene-message chat-cgene-message-assistant chat-cgene-pending-message" id="chat-cgene-processing-message" hidden>
        <div className="chat-cgene-avatar chat-cgene-avatar-assistant" aria-hidden="true"></div>
        <div className="chat-cgene-message-body">
          <div className="chat-processing">
            <span id="chat-cgene-processing-label">Processando pergunta</span>
            <span className="chat-processing-dots"><span></span><span></span><span></span></span>
          </div>
          <div className="chat-processing-status" id="chat-cgene-processing-status" hidden></div>
        </div>
      </article>
    </section>
  );
}

function Composer({ bootstrap }) {
  const { conversation, csrfToken } = bootstrap;

  return (
    <form
      method="post"
      action={conversation.url}
      encType="multipart/form-data"
      className="chat-cgene-composer-shell"
      id="chat-cgene-composer-form"
    >
      <CsrfToken token={csrfToken} />
      <HiddenInput name="action" value="chat_submit" />
      <HiddenInput id="chat-cgene-prompt-snapshot" name="prompt_snapshot" value="" />
      <HiddenInput id="chat-cgene-attachment-only-mode" name="attachment_only_mode" value="0" />
      <div className="chat-cgene-composer-box">
        <div className="chat-cgene-composer-top-row">
          <div className="chat-cgene-prompt-stack">
            <textarea name="prompt" id="chat-cgene-prompt" placeholder={TEXT.composerPlaceholder} className="chat-cgene-textarea"></textarea>
            <p className="chat-cgene-composer-hint">{TEXT.composerHint}</p>
          </div>
        </div>
        <div className="chat-cgene-composer-actions">
          <button type="submit" className="chat-cgene-button chat-cgene-button-primary chat-cgene-send-button" id="chat-cgene-send-button">{TEXT.enviar}</button>
          <div className="chat-cgene-attachment-group">
            <label htmlFor="chat-cgene-documents" className="chat-cgene-button chat-cgene-button-primary chat-cgene-file-trigger">{TEXT.attachDocuments}</label>
            <p className="chat-cgene-caption chat-cgene-file-note">{TEXT.anexaHint}</p>
            <input
              type="file"
              id="chat-cgene-documents"
              name="documents"
              multiple
              className="chat-cgene-file-input"
              accept=".pdf,.docx,.xlsx,.xls,.pptx,.zip,.7z,.rar,.txt,.md,.html,.htm,.py,.pyw,.jsonl,.csv,.json,.png,.jpg,.jpeg,.bmp,.tif,.tiff,.webp"
            />
          </div>
        </div>
      </div>
    </form>
  );
}

export default function App({ bootstrap }) {
  const appRef = useRef(null);
  const resizerRef = useRef(null);
  const sidebarRef = useRef(null);

  useSidebarBehavior(appRef, resizerRef, sidebarRef);
  useComposerBehavior(bootstrap?.conversation?.id ?? '');

  if (!bootstrap?.conversation?.id) {
    return null;
  }

  return (
    <div className="chat-cgene-app" id="chat-cgene-app" ref={appRef}>
      <div ref={sidebarRef}>
        <Sidebar bootstrap={bootstrap} />
      </div>
      <button
        type="button"
        className="chat-cgene-sidebar-resizer"
        id="chat-cgene-sidebar-resizer"
        ref={resizerRef}
        aria-label="Redimensionar barra lateral"
        aria-orientation="vertical"
        title="Arraste para redimensionar a barra lateral"
      ></button>

      <main className="chat-cgene-main">
        {bootstrap.flashMessages?.length ? (
          <div className="chat-cgene-flash-list">
            {bootstrap.flashMessages.map((message, index) => (
              <div key={`${message.tags}-${index}`} className={`chat-cgene-flash chat-cgene-flash-${message.tags || 'info'}`}>{message.text}</div>
            ))}
          </div>
        ) : null}

        <header className="chat-cgene-header">
          <h1>{bootstrap.conversation.title || TEXT.appTitle}</h1>
          <p className="chat-cgene-subtitle">{TEXT.chatSubtitle}</p>
        </header>

        <Messages bootstrap={bootstrap} />

        {bootstrap.ui?.hasLastAssistantMessage ? (
          <form method="post" action={bootstrap.conversation.url} className="chat-cgene-inline-form">
            <CsrfToken token={bootstrap.csrfToken} />
            <HiddenInput name="action" value="delete_last_exchange" />
            <button type="submit" className="chat-cgene-button">{TEXT.deleteLastExchange}</button>
          </form>
        ) : null}

        <Composer bootstrap={bootstrap} />
      </main>
    </div>
  );
}