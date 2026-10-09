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
  import { useRef } from 'react';

  import { Composer } from './components/Composer';
  import { CsrfToken, HiddenInput } from './components/FormBits';
  import { Messages } from './components/Messages';
  import { Sidebar } from './components/Sidebar';
  import { TEXT } from './constants';
  import { useComposerBehavior } from './hooks/useComposerBehavior';
  import { useSidebarBehavior } from './hooks/useSidebarBehavior';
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