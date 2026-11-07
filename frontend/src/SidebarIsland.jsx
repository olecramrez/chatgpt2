import { useRef } from 'react';

import { Sidebar } from './components/Sidebar';
import { useBootstrapState } from './useBootstrapState';
import { useSidebarBehavior } from './hooks/useSidebarBehavior';

export default function SidebarIsland() {
  const [bootstrap, setBootstrap] = useBootstrapState();
  const appRef = useRef(document.getElementById('chat-cgene-app'));
  const resizerRef = useRef(document.getElementById('chat-cgene-sidebar-resizer'));
  const sidebarRef = useRef(null);

  const setBootstrapPreservingMainScroll = (nextBootstrap) => {
    window.__CHAT_CGENE_PENDING_SCROLL_Y__ = window.scrollY;
    setBootstrap(nextBootstrap);
  };

  useSidebarBehavior(appRef, resizerRef, sidebarRef, bootstrap);

  if (!bootstrap?.conversation?.id) {
    return null;
  }

  return (
    <Sidebar
      bootstrap={bootstrap}
      sidebarRef={sidebarRef}
      setBootstrap={setBootstrap}
        setBootstrapPreservingMainScroll={setBootstrapPreservingMainScroll}
    />
  );
}