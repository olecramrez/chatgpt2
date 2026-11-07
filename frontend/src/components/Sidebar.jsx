import { useEffect, useState } from 'react';

import { TEXT } from '../constants';
import { loadConversationBootstrap, prefetchConversationBootstrap, submitConversationActionAsync } from '../utils/conversationActions';
import { requestBootstrapUpdate } from '../utils/bootstrapMutations';
import { buildSidebarFormData, renderOcrCaption } from '../utils/forms';
import { CsrfToken, HiddenInput } from './FormBits';

async function submitSidebarAsync(event, bootstrap, setBootstrap) {
  const changedField = event.currentTarget;
  const form = changedField.form;
  if (!(form instanceof HTMLFormElement)) {
    return;
  }

  const formData = buildSidebarFormData(form, changedField);
  return requestBootstrapUpdate(bootstrap.api.sidebarUpdateUrl, {
    method: 'POST',
    body: formData,
    setBootstrap,
  });
}

async function submitDocumentActionAsync(form, bootstrap, setBootstrap) {
  const formData = new FormData(form);
  return requestBootstrapUpdate(bootstrap.api.documentActionUrl, {
    method: 'POST',
    body: formData,
    setBootstrap,
  });
}

async function loadConversationAsync(url, bootstrap, setBootstrap) {
  const payload = await loadConversationBootstrap(url, setBootstrap);
  if (payload?.bootstrap) {
    window.history.pushState({}, '', url);
  }
}

export function Sidebar({ bootstrap, sidebarRef, setBootstrap, setBootstrapPreservingMainScroll }) {
  const { conversation, conversations, csrfToken, documents, downloads, indexableConversations, sidebar, ui } = bootstrap;
  const actionUrl = conversation.url;
  const [renameTitle, setRenameTitle] = useState(conversation.title ?? '');
  const [showApiKeyEditor, setShowApiKeyEditor] = useState(false);
  const [liaApiKey, setLiaApiKey] = useState('');
  const [liaGptApiKey, setLiaGptApiKey] = useState('');

  useEffect(() => {
    setRenameTitle(conversation.title ?? '');
  }, [conversation.id, conversation.title]);

  useEffect(() => {
    setLiaApiKey('');
    setLiaGptApiKey('');
  }, [conversation.id]);

  useEffect(() => {
    if (bootstrap.flashMessages?.some((message) => (message.text || '').includes('Chaves salvas no .env'))) {
      setShowApiKeyEditor(false);
      setLiaApiKey('');
      setLiaGptApiKey('');
    }
  }, [bootstrap.flashMessages]);

  const handleSidebarChange = async (event) => {
    const fallbackForm = event.currentTarget?.form;
    try {
      await submitSidebarAsync(event, bootstrap, setBootstrapPreservingMainScroll);
    } catch (error) {
      console.error(error);
      fallbackForm?.requestSubmit();
    }
  };

  const handleDocumentSubmit = async (event) => {
    event.preventDefault();
    const fallbackForm = event.currentTarget;
    try {
      await submitDocumentActionAsync(fallbackForm, bootstrap, setBootstrapPreservingMainScroll);
    } catch (error) {
      console.error(error);
      fallbackForm.submit();
    }
  };

  const handleConversationSubmit = async (event) => {
    event.preventDefault();
    const fallbackForm = event.currentTarget;
    try {
      await submitConversationActionAsync(fallbackForm, bootstrap, setBootstrapPreservingMainScroll);
    } catch (error) {
      console.error(error);
      fallbackForm.submit();
    }
  };

  const handleConversationLinkClick = async (event, url) => {
    event.preventDefault();
    try {
      await loadConversationAsync(url, bootstrap, setBootstrap);
    } catch (error) {
      console.error(error);
      window.location.href = url;
    }
  };

  return (
    <aside className="chat-cgene-sidebar" ref={sidebarRef}>
      <div className="chat-cgene-sidebar-form">
          <section className="chat-cgene-section">
            <h1 className="chat-cgene-sidebar-title">{TEXT.appTitle}</h1>
            <button
              type="button"
              className="chat-cgene-button"
              onClick={() => setShowApiKeyEditor((value) => !value)}
            >
              {TEXT.apiKeyButton}
            </button>
            {showApiKeyEditor ? (
              <form method="post" action={actionUrl} className="chat-cgene-stack" onSubmit={handleConversationSubmit} data-api-key-editor="react">
                <CsrfToken token={csrfToken} />
                <HiddenInput name="action" value="save_api_keys" />
                <h2 className="chat-cgene-subheader">{TEXT.apiKeyEditorTitle}</h2>
                <p className="chat-cgene-caption">{TEXT.apiKeyHelp}</p>
                <p className="chat-cgene-caption">{`${TEXT.apiKeyLiaLabel}: ${sidebar.apiKeys?.lia_configured ? TEXT.apiKeyConfigured : TEXT.apiKeyMissing}`}</p>
                <input
                  type="password"
                  name="lia_api_key"
                  value={liaApiKey}
                  onChange={(event) => setLiaApiKey(event.currentTarget.value)}
                  className="chat-cgene-input"
                  placeholder={TEXT.apiKeyLiaLabel}
                  autoComplete="off"
                />
                <p className="chat-cgene-caption">{`${TEXT.apiKeyGptLabel}: ${sidebar.apiKeys?.lia_gpt_configured ? TEXT.apiKeyConfigured : TEXT.apiKeyMissing}`}</p>
                <input
                  type="password"
                  name="lia_gpt_api_key"
                  value={liaGptApiKey}
                  onChange={(event) => setLiaGptApiKey(event.currentTarget.value)}
                  className="chat-cgene-input"
                  placeholder={TEXT.apiKeyGptLabel}
                  autoComplete="off"
                />
                <button type="submit" className="chat-cgene-button chat-cgene-button-primary">{TEXT.apiKeySave}</button>
              </form>
            ) : null}
          </section>

          <section className="chat-cgene-section">
            <form method="post" action={actionUrl} className="chat-cgene-stack">
              <CsrfToken token={csrfToken} />
              <HiddenInput name="action" value="update_sidebar" />
              <label className="chat-cgene-label" htmlFor="model">{TEXT.model}</label>
              <select id="model" name="model" className="chat-cgene-select" defaultValue={sidebar.model} onChange={handleSidebarChange}>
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
                        onChange={handleSidebarChange}
                      />
                      <span>{option}</span>
                    </label>
                  ))}
                </div>
              ) : null}
              <HiddenInput name="automatic_token_management" value="0" />
              <label className="chat-cgene-checkbox-line">
                <input
                  type="checkbox"
                  name="automatic_token_management"
                  value="1"
                  defaultChecked={sidebar.automaticTokenManagement}
                  onChange={handleSidebarChange}
                />
                <span>{TEXT.automaticTokenManagement}</span>
              </label>
              <p className="chat-cgene-caption">
                {sidebar.automaticTokenManagement ? TEXT.automaticTokenManagementHelp : TEXT.tokenOutputDisabled}
              </p>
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
                onChange={handleSidebarChange}
              >
                {sidebar.ocrModeOptions?.map((option) => (
                  <option key={option.value} value={option.value}>{option.label}</option>
                ))}
              </select>
              <p className="chat-cgene-caption">{renderOcrCaption(sidebar.documentOcrMode)}</p>
            </form>

            <div className="chat-cgene-progress-shell">
              <p className="chat-cgene-label">{TEXT.progressLabel}</p>
              <div className="chat-cgene-progress-track">
                <span className="chat-cgene-progress-bar" style={{ width: `${ui.contextPercentage}%` }}></span>
              </div>
              <p className="chat-cgene-caption">{`${TEXT.progressTotalPrefix} ${ui.contextTokens} / ${ui.contextWindowTokens} tokens`}</p>
              <p className="chat-cgene-caption">{`${TEXT.tokenInputLabel}: ${ui.contextTokens} tokens`}</p>
              {ui.automaticTokenManagement ? (
                <>
                  <p className="chat-cgene-caption">{`${TEXT.tokenOutputLabel}: ${ui.calculatedOutputTokens} tokens`}</p>
                  <p className="chat-cgene-caption">{`${TEXT.tokenWindowLabel}: ${ui.contextWindowTokens} tokens`}</p>
                  <p className="chat-cgene-caption">{`${TEXT.tokenRemainingLabel}: ${ui.remainingWindowTokens} tokens`}</p>
                </>
              ) : null}
              {ui.contextNearLimit ? <p className="chat-cgene-alert chat-cgene-alert-warning">{TEXT.progressNearLimit}</p> : null}
              {!ui.contextNearLimit && ui.contextWarning ? <p className="chat-cgene-alert">{TEXT.progressWarning}</p> : null}
              {ui.automaticTokenManagement && ui.outputReduced ? <p className="chat-cgene-alert">{TEXT.tokenOutputReduced}</p> : null}
              {ui.inputExceedsWindow ? <p className="chat-cgene-alert chat-cgene-alert-warning">{TEXT.tokenWindowExceeded}</p> : null}
            </div>
          </section>

          <hr className="chat-cgene-divider" />

          <section className="chat-cgene-section">
            <form method="post" action={actionUrl} onSubmit={handleConversationSubmit}>
              <CsrfToken token={csrfToken} />
              <HiddenInput name="action" value="new_conversation" />
              <button type="submit" className="chat-cgene-button chat-cgene-button-primary">{TEXT.newConversation}</button>
            </form>
          </section>

          <section className="chat-cgene-section">
            <h2 className="chat-cgene-subheader">{TEXT.renameConversation}</h2>
            <div className="chat-cgene-stack">
              <form method="post" action={actionUrl} onSubmit={handleConversationSubmit}>
                <CsrfToken token={csrfToken} />
                <HiddenInput name="action" value="rename_conversation" />
                <input
                  type="text"
                  name="title"
                  value={renameTitle}
                  onChange={(event) => setRenameTitle(event.currentTarget.value)}
                  className="chat-cgene-input"
                />
                <button type="submit" className="chat-cgene-button">{TEXT.saveTitle}</button>
              </form>
              <form method="post" action={actionUrl} onSubmit={handleConversationSubmit}>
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
                    <a key={item.id} href={item.url} className="chat-cgene-conversation-link" onClick={(event) => handleConversationLinkClick(event, item.url)} onMouseEnter={() => prefetchConversationBootstrap(item.url)} onFocus={() => prefetchConversationBootstrap(item.url)}>{item.title}</a>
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
                <input type="checkbox" name="split_large_file" value="1" defaultChecked={sidebar.splitLargeFile} onChange={handleSidebarChange} />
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
                        onChange={handleSidebarChange}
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
                      onChange={handleSidebarChange}
                    />
                    <span>{TEXT.indexPrevious}</span>
                  </label>
                </form>

                {sidebar.indexPreviousConversations ? (
                  <form method="post" action={actionUrl} className="chat-cgene-stack" onSubmit={handleConversationSubmit}>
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

            {documents?.length ? (
              <div className="chat-cgene-bulk-actions">
                <form method="post" action={actionUrl} onSubmit={handleDocumentSubmit}>
                  <CsrfToken token={csrfToken} />
                  <HiddenInput name="action" value="set_all_documents_enabled" />
                  <HiddenInput name="enabled" value="1" />
                  <button type="submit" className="chat-cgene-button">{TEXT.ativaTodos}</button>
                </form>
                <form method="post" action={actionUrl} onSubmit={handleDocumentSubmit}>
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
                  <form method="post" action={actionUrl} className="chat-cgene-document-toggle" onSubmit={handleDocumentSubmit}>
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
                  <form method="post" action={actionUrl} onSubmit={handleDocumentSubmit}>
                    <CsrfToken token={csrfToken} />
                    <HiddenInput name="action" value="remove_document" />
                    <HiddenInput name="document_index" value={document.index} />
                    <button type="submit" className="chat-cgene-icon-button">X</button>
                  </form>
                </article>
              )) : <p className="chat-cgene-caption">{TEXT.noDocuments}</p>}
            </div>

            {documents?.length ? (
              <form method="post" action={actionUrl} onSubmit={handleDocumentSubmit}>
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
              <input id="temperature" name="temperature" type="range" min="0" max="1" step="0.1" defaultValue={sidebar.temperature} onChange={handleSidebarChange} />
              <div className="chat-cgene-caption">{sidebar.temperature}</div>
            </form>
          </section>
      </div>
    </aside>
  );
}