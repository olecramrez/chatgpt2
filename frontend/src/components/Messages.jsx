import { TEXT } from '../constants';

export function Messages({ bootstrap }) {
  const { messages } = bootstrap;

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