import { TEXT } from '../constants';
import { CsrfToken, HiddenInput } from './FormBits';

export function Composer({ bootstrap, notice = null }) {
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
      <HiddenInput id="chat-cgene-composer-action" name="action" value="chat_submit" />
      <HiddenInput id="chat-cgene-prompt-snapshot" name="prompt_snapshot" value="" />
      <HiddenInput id="chat-cgene-attachment-only-mode" name="attachment_only_mode" value="0" />
      <div className="chat-cgene-composer-box">
        {notice?.text ? (
          <div className="chat-cgene-composer-flash-list">
            <div className={`chat-cgene-flash chat-cgene-flash-${notice.variant || 'info'}`}>{notice.text}</div>
          </div>
        ) : null}
        <div className="chat-cgene-composer-top-row">
          <div className="chat-cgene-prompt-stack">
            <textarea name="prompt" id="chat-cgene-prompt" placeholder={TEXT.composerPlaceholder} className="chat-cgene-textarea"></textarea>
            <p className="chat-cgene-composer-hint">{TEXT.composerHint}</p>
          </div>
        </div>
        <div className="chat-cgene-composer-actions">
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
          <button
            type="submit"
            name="action"
            value="new_conversation"
            className="chat-cgene-button chat-cgene-button-primary chat-cgene-new-conversation-button"
            id="chat-cgene-new-conversation-button"
          >
            {TEXT.newConversation}
          </button>
          <button type="submit" className="chat-cgene-button chat-cgene-button-primary chat-cgene-send-button" id="chat-cgene-send-button">{TEXT.enviar}</button>
        </div>
      </div>
    </form>
  );
}