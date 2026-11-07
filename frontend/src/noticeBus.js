const NOTICE_EVENT = 'chat-cgene:notice';

export function emitNotice(notice) {
  window.dispatchEvent(new CustomEvent(NOTICE_EVENT, { detail: notice }));
}

export function subscribeNotice(listener) {
  const handler = (event) => {
    listener(event.detail || null);
  };

  window.addEventListener(NOTICE_EVENT, handler);
  return () => {
    window.removeEventListener(NOTICE_EVENT, handler);
  };
}