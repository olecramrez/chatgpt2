import { useEffect, useLayoutEffect, useRef, useState } from 'react';

import { Composer } from './components/Composer';
import { CsrfToken, HiddenInput } from './components/FormBits';
import { Messages } from './components/Messages';
import { TEXT } from './constants';
import { useComposerBehavior } from './hooks/useComposerBehavior';
import { subscribeNotice } from './noticeBus';
import { loadConversationBootstrap, primeConversationBootstrap, submitConversationActionAsync } from './utils/conversationActions';
import { useBootstrapState } from './useBootstrapState';

export default function MainIsland() {
  const [bootstrap, setBootstrap] = useBootstrapState();
  const [notice, setNotice] = useState(null);
  const pendingWindowScrollRef = useRef(null);

  useComposerBehavior(bootstrap?.conversation?.id ?? '', bootstrap, setBootstrap);

  useLayoutEffect(() => {
    if (pendingWindowScrollRef.current === null && typeof window.__CHAT_CGENE_PENDING_SCROLL_Y__ !== 'number') {
      return;
    }

    const preservedScrollY = pendingWindowScrollRef.current ?? window.__CHAT_CGENE_PENDING_SCROLL_Y__;
    pendingWindowScrollRef.current = null;
    window.__CHAT_CGENE_PENDING_SCROLL_Y__ = null;
    window.scrollTo({ top: preservedScrollY, behavior: 'instant' });
  }, [bootstrap]);

  useEffect(() => {
    if (bootstrap?.conversation?.url) {
      primeConversationBootstrap(bootstrap.conversation.url, bootstrap);
    }
  }, [bootstrap]);

  useEffect(() => {
    setNotice(null);
  }, [bootstrap?.conversation?.id]);

  useEffect(() => {
    const flashMessages = Array.isArray(bootstrap?.flashMessages) ? bootstrap.flashMessages : [];
    if (!flashMessages.length) {
      return;
    }

    const latestMessage = flashMessages[flashMessages.length - 1] || {};
    const tags = String(latestMessage.tags || 'info').toLowerCase();
    const variant = tags.includes('error') ? 'error' : 'info';
    const text = String(latestMessage.text || '').trim();
    if (text) {
      setNotice({ text, variant });
    }
  }, [bootstrap?.flashMessages]);

  useEffect(() => {
    return subscribeNotice((nextNotice) => {
      setNotice(nextNotice);
    });
  }, []);

  useEffect(() => {
    if (!notice?.text) {
      return undefined;
    }

    const timerId = window.setTimeout(() => {
      setNotice(null);
    }, 10000);

    return () => {
      window.clearTimeout(timerId);
    };
  }, [notice]);

  useEffect(() => {
    const onPopState = async () => {
      try {
        await loadConversationBootstrap(window.location.pathname, setBootstrap);
      } catch (error) {
        console.error(error);
        window.location.reload();
      }
    };

    window.addEventListener('popstate', onPopState);
    return () => {
      window.removeEventListener('popstate', onPopState);
    };
  }, [setBootstrap]);

  const handleConversationSubmit = async (event) => {
    event.preventDefault();
    const fallbackForm = event.currentTarget;
    try {
      await submitConversationActionAsync(fallbackForm, bootstrap, setBootstrap);
    } catch (error) {
      console.error(error);
      fallbackForm.submit();
    }
  };

  if (!bootstrap?.conversation?.id) {
    return null;
  }

  return (
    <main className="chat-cgene-main">
      <header className="chat-cgene-header">
        <h1>{bootstrap.conversation.title || TEXT.appTitle}</h1>
        <p className="chat-cgene-subtitle">{TEXT.chatSubtitle}</p>
      </header>

      <Messages bootstrap={bootstrap} />

      {bootstrap.ui?.hasLastAssistantMessage ? (
        <form method="post" action={bootstrap.conversation.url} className="chat-cgene-inline-form" data-conversation-action-form="delete_last_exchange" onSubmit={handleConversationSubmit}>
          <CsrfToken token={bootstrap.csrfToken} />
          <HiddenInput name="action" value="delete_last_exchange" />
          <button type="submit" className="chat-cgene-button">{TEXT.deleteLastExchange}</button>
        </form>
      ) : null}

      <Composer bootstrap={bootstrap} notice={notice} />
    </main>
  );
}