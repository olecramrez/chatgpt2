import { useEffect, useLayoutEffect } from 'react';

const SIDEBAR_SCROLL_KEY = 'chat-cgene-sidebar-scroll-top';

export function useSidebarBehavior(appRef, resizerRef, sidebarRef, restoreToken) {
  useLayoutEffect(() => {
    const sidebar = sidebarRef.current;
    if (!sidebar) {
      return;
    }

    const savedScrollTop = Number(window.localStorage.getItem(SIDEBAR_SCROLL_KEY));
    if (!Number.isNaN(savedScrollTop) && savedScrollTop > 0) {
      sidebar.scrollTop = savedScrollTop;
    }
  }, [restoreToken, sidebarRef]);

  useEffect(() => {
    const app = appRef.current;
    const resizer = resizerRef.current;
    const sidebar = sidebarRef.current;
    if (!app || !sidebar) {
      return undefined;
    }

    const storageKey = 'chat-cgene-sidebar-width';
    const minWidth = 280;
    const maxWidth = 480;

    const savedScrollTop = Number(window.localStorage.getItem(SIDEBAR_SCROLL_KEY));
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
      window.localStorage.setItem(SIDEBAR_SCROLL_KEY, String(sidebar.scrollTop));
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
    } else {
      setSidebarWidth(360);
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