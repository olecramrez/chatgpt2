import { useCallback, useEffect, useLayoutEffect, useRef, useState } from 'react';

import { Composer } from './components/Composer';
import { CsrfToken, HiddenInput } from './components/FormBits';
import { Messages } from './components/Messages';
import { Sidebar } from './components/Sidebar';
import { TEXT } from './constants';
import { useComposerBehavior } from './hooks/useComposerBehavior';
import { useSidebarBehavior } from './hooks/useSidebarBehavior';
import { loadConversationBootstrap, primeConversationBootstrap, submitConversationActionAsync } from './utils/conversationActions';

export default function App({ bootstrap }) {
  const [currentBootstrap, setCurrentBootstrap] = useState(bootstrap);
  const appRef = useRef(null);
  const resizerRef = useRef(null);
  const sidebarRef = useRef(null);
  const pendingWindowScrollRef = useRef(null);

  const setBootstrapPreservingMainScroll = useCallback((nextBootstrap) => {
    pendingWindowScrollRef.current = window.scrollY;
    setCurrentBootstrap(nextBootstrap);
  }, []);

  useSidebarBehavior(appRef, resizerRef, sidebarRef, currentBootstrap);
  useComposerBehavior(currentBootstrap?.conversation?.id ?? '', currentBootstrap, setCurrentBootstrap);

  useLayoutEffect(() => {
    if (pendingWindowScrollRef.current === null) {
      return;
    }

    const preservedScrollY = pendingWindowScrollRef.current;
    pendingWindowScrollRef.current = null;
    window.scrollTo({ top: preservedScrollY, behavior: 'instant' });
  }, [currentBootstrap]);

  useEffect(() => {
    if (currentBootstrap?.conversation?.url) {
      primeConversationBootstrap(currentBootstrap.conversation.url, currentBootstrap);
    }
  }, [currentBootstrap]);

  useEffect(() => {
    const onPopState = async () => {
      try {
        await loadConversationBootstrap(window.location.pathname, setCurrentBootstrap);
      } catch (error) {
        console.error(error);
        window.location.reload();
      }
    };

    window.addEventListener('popstate', onPopState);
    return () => {
      window.removeEventListener('popstate', onPopState);
    };
  }, []);

  const handleConversationSubmit = async (event) => {
    event.preventDefault();
    const fallbackForm = event.currentTarget;
    try {
      await submitConversationActionAsync(fallbackForm, currentBootstrap, setCurrentBootstrap);
    } catch (error) {
      console.error(error);
      fallbackForm.submit();
    }
  };

  if (!currentBootstrap?.conversation?.id) {
    return null;
  }

  return (
    <div className="chat-cgene-app" id="chat-cgene-app" ref={appRef}>
      <Sidebar bootstrap={currentBootstrap} sidebarRef={sidebarRef} setBootstrap={setCurrentBootstrap} setBootstrapPreservingMainScroll={setBootstrapPreservingMainScroll} />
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
        {currentBootstrap.flashMessages?.length ? (
          <div className="chat-cgene-flash-list">
            {currentBootstrap.flashMessages.map((message, index) => (
              <div key={`${message.tags}-${index}`} className={`chat-cgene-flash chat-cgene-flash-${message.tags || 'info'}`}>{message.text}</div>
            ))}
          </div>
        ) : null}

        <header className="chat-cgene-header">
          <h1>{currentBootstrap.conversation.title || TEXT.appTitle}</h1>
          <p className="chat-cgene-subtitle">{TEXT.chatSubtitle}</p>
        </header>

        <Messages bootstrap={currentBootstrap} />

        {currentBootstrap.ui?.hasLastAssistantMessage ? (
          <form method="post" action={currentBootstrap.conversation.url} className="chat-cgene-inline-form" data-conversation-action-form="delete_last_exchange" onSubmit={handleConversationSubmit}>
            <CsrfToken token={currentBootstrap.csrfToken} />
            <HiddenInput name="action" value="delete_last_exchange" />
            <button type="submit" className="chat-cgene-button">{TEXT.deleteLastExchange}</button>
          </form>
        ) : null}

        <Composer bootstrap={currentBootstrap} />
      </main>
    </div>
  );
}