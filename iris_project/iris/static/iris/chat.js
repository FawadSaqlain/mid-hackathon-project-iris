(() => {
  const form = document.querySelector('[data-chat-form]');
  const messageList = document.querySelector('[data-chat-messages]');
  if (!form || !messageList) return;

  const input = form.querySelector('textarea[name="message"]');
  const submitButton = form.querySelector('button[type="submit"]');
  const errorBox = form.querySelector('[data-chat-error]');
  const csrfToken = form.querySelector('[name="csrfmiddlewaretoken"]').value;
  const historyData = document.getElementById('assistant-history-data');
  let conversationId = new URLSearchParams(window.location.search).get('conversation');
  const conversationList = document.querySelector('.assistant-conversation-list');
  const activeConversationLink = () => conversationList?.querySelector('[data-conversation-link].active');
  let conversationMessageCount = Number(activeConversationLink()?.dataset.messageCount || 0);

  const ensureConversationLink = (id) => {
    if (!conversationList || !id) return null;
    let link = Array.from(conversationList.querySelectorAll('[data-conversation-link]'))
      .find((item) => item.dataset.conversationId === String(id));
    if (link) return link;
    conversationList.querySelector('.assistant-empty-history')?.remove();
    link = document.createElement('a');
    link.className = 'assistant-conversation active';
    link.href = `${window.location.pathname}?conversation=${encodeURIComponent(id)}`;
    link.dataset.conversationLink = '';
    link.dataset.conversationId = String(id);
    const title = document.createElement('strong');
    title.dataset.conversationTitle = '';
    const metadata = document.createElement('small');
    const updated = document.createElement('span');
    updated.textContent = 'Just now';
    metadata.append(updated, document.createTextNode(' · '));
    const count = document.createElement('span');
    count.dataset.conversationCount = '';
    const label = document.createElement('span');
    label.dataset.messageLabel = '';
    metadata.append(count, document.createTextNode(' '), label);
    link.append(title, metadata);
    conversationList.prepend(link);
    return link;
  };

  const updateConversationSummary = (payload) => {
    if (payload.conversation_id) conversationId = String(payload.conversation_id);
    if (Number.isInteger(payload.message_count)) {
      conversationMessageCount = payload.message_count;
    }
    if (!conversationId) return;
    const link = ensureConversationLink(conversationId);
    if (!link) return;
    conversationList.querySelectorAll('[data-conversation-link]').forEach((item) => {
      item.classList.toggle('active', item === link);
    });
    link.href = `${window.location.pathname}?conversation=${encodeURIComponent(conversationId)}`;
    link.dataset.messageCount = String(conversationMessageCount);
    const title = link.querySelector('[data-conversation-title]');
    if (title && payload.conversation_title) title.textContent = payload.conversation_title;
    const count = link.querySelector('[data-conversation-count]');
    if (count) count.textContent = String(conversationMessageCount);
    const label = link.querySelector('[data-message-label]');
    if (label) label.textContent = conversationMessageCount === 1 ? 'message' : 'messages';
  };

  const isTableSeparator = (line) => /^\s*\|?\s*:?-{3,}:?\s*(\|\s*:?-{3,}:?\s*)+\|?\s*$/.test(line);
  const isTableRow = (line) => line.includes('|');
  const tableCells = (line) => line.trim().replace(/^\||\|$/g, '').split('|').map((cell) => cell.trim());

  const appendInlineMarkdown = (parent, text) => {
    const tokenPattern = /(\[([^\]]+)\]\((https?:\/\/[^)\s]+)\)|\*\*([^*]+)\*\*|__([^_]+)__|`([^`]+)`|\*([^*\n]+)\*|_([^_\n]+)_)/g;
    let cursor = 0;
    let match;
    while ((match = tokenPattern.exec(text)) !== null) {
      parent.append(document.createTextNode(text.slice(cursor, match.index)));
      if (match[2] && match[3]) {
        let safeUrl = '';
        try {
          const parsed = new URL(match[3]);
          if (parsed.protocol === 'http:' || parsed.protocol === 'https:') safeUrl = parsed.href;
        } catch {
          safeUrl = '';
        }
        if (safeUrl) {
          const link = document.createElement('a');
          link.href = safeUrl;
          link.target = '_blank';
          link.rel = 'noopener noreferrer';
          link.textContent = match[2];
          parent.append(link);
        } else {
          parent.append(document.createTextNode(match[2]));
        }
      } else if (match[4] || match[5]) {
        const strong = document.createElement('strong');
        strong.textContent = match[4] || match[5];
        parent.append(strong);
      } else if (match[6]) {
        const code = document.createElement('code');
        code.textContent = match[6];
        parent.append(code);
      } else {
        const emphasis = document.createElement('em');
        emphasis.textContent = match[7] || match[8];
        parent.append(emphasis);
      }
      cursor = tokenPattern.lastIndex;
    }
    parent.append(document.createTextNode(text.slice(cursor)));
  };

  const renderMarkdown = (container, markdown) => {
    const lines = String(markdown).replace(/\r\n?/g, '\n').split('\n');
    let index = 0;
    while (index < lines.length) {
      const line = lines[index].trim();
      if (!line) {
        index += 1;
        continue;
      }
      if (/^(?:-{3,}|\*{3,}|_{3,})$/.test(line)) {
        container.append(document.createElement('hr'));
        index += 1;
        continue;
      }
      const heading = line.match(/^(#{1,6})\s+(.+)$/);
      if (heading) {
        const element = document.createElement(`h${Math.min(heading[1].length + 2, 6)}`);
        appendInlineMarkdown(element, heading[2]);
        container.append(element);
        index += 1;
        continue;
      }
      if (index + 1 < lines.length && isTableRow(line) && isTableSeparator(lines[index + 1])) {
        const headers = tableCells(line);
        const table = document.createElement('table');
        const thead = document.createElement('thead');
        const headerRow = document.createElement('tr');
        headers.forEach((value) => {
          const cell = document.createElement('th');
          appendInlineMarkdown(cell, value);
          headerRow.append(cell);
        });
        thead.append(headerRow);
        table.append(thead);
        const tbody = document.createElement('tbody');
        index += 2;
        while (index < lines.length && isTableRow(lines[index].trim())) {
          const values = tableCells(lines[index]);
          const row = document.createElement('tr');
          headers.forEach((_, cellIndex) => {
            const cell = document.createElement('td');
            appendInlineMarkdown(cell, values[cellIndex] || '');
            row.append(cell);
          });
          tbody.append(row);
          index += 1;
        }
        table.append(tbody);
        container.append(table);
        continue;
      }
      const listMatch = line.match(/^([-*+]|\d+[.)])\s+(.+)$/);
      if (listMatch) {
        const ordered = /^\d/.test(listMatch[1]);
        const list = document.createElement(ordered ? 'ol' : 'ul');
        while (index < lines.length) {
          const itemMatch = lines[index].trim().match(/^([-*+]|\d+[.)])\s+(.+)$/);
          if (!itemMatch || /^\d/.test(itemMatch[1]) !== ordered) break;
          const item = document.createElement('li');
          appendInlineMarkdown(item, itemMatch[2]);
          list.append(item);
          index += 1;
        }
        container.append(list);
        continue;
      }
      const paragraph = document.createElement('p');
      while (index < lines.length && lines[index].trim()) {
        const current = lines[index].trim();
        if (
          paragraph.childNodes.length &&
          (/^(#{1,6})\s+/.test(current) ||
            /^([-*+]|\d+[.)])\s+/.test(current) ||
            /^(?:-{3,}|\*{3,}|_{3,})$/.test(current) ||
            (index + 1 < lines.length && isTableRow(current) && isTableSeparator(lines[index + 1])))
        ) break;
        if (paragraph.childNodes.length) paragraph.append(document.createTextNode(' '));
        appendInlineMarkdown(paragraph, current);
        index += 1;
      }
      if (paragraph.childNodes.length) container.append(paragraph);
      else index += 1;
    }
  };

  const hideWelcome = () => {
    const welcome = messageList.querySelector('.assistant-welcome');
    if (welcome) welcome.remove();
  };

  const addMessage = (message) => {
    const article = document.createElement('article');
    article.className = `assistant-message ${message.role === 'assistant' ? 'assistant-response' : 'user-message'}`;
    const label = document.createElement('strong');
    label.textContent = message.role === 'assistant' ? 'IRIS Assistant' : 'You';
    const body = document.createElement('div');
    body.className = 'assistant-message-content';
    if (message.role === 'assistant') {
      body.classList.add('assistant-markdown');
      renderMarkdown(body, message.content);
    } else {
      body.textContent = message.content;
    }
    hideWelcome();
    article.append(label, body);
    if (Array.isArray(message.sources) && message.sources.length) {
      const sourceSection = document.createElement('div');
      sourceSection.className = 'assistant-sources';
      const groups = [
        ['investigation', 'Investigation evidence'],
        ['general', 'General cybersecurity knowledge'],
      ];
      groups.forEach(([scope, heading]) => {
        const scopedSources = message.sources.filter((source) => source.scope === scope);
        if (!scopedSources.length) return;
        const sourceTitle = document.createElement('strong');
        sourceTitle.textContent = heading;
        const list = document.createElement('ul');
        scopedSources.forEach((source) => {
          const item = document.createElement('li');
          const link = document.createElement('a');
          link.textContent = `${source.type || 'source'}: ${source.title || source.record_id || 'Reference'}`;
          link.href = source.href || source.url || '#';
          if (link.href.startsWith('http')) {
            link.target = '_blank';
            link.rel = 'noopener noreferrer';
          }
          item.append(link);
          list.append(item);
        });
        sourceSection.append(sourceTitle, list);
      });
      article.append(sourceSection);
    }
    messageList.append(article);
    messageList.scrollTop = messageList.scrollHeight;
  };

  if (historyData) {
    try {
      JSON.parse(historyData.textContent || '[]').forEach(addMessage);
    } catch {
      errorBox.textContent = 'Conversation history could not be displayed.';
    }
  }

  document.querySelectorAll('[data-suggestion]').forEach((button) => {
    button.addEventListener('click', () => {
      input.value = button.dataset.suggestion || '';
      input.focus();
    });
  });

  input.addEventListener('input', () => {
    input.style.height = 'auto';
    input.style.height = `${Math.min(input.scrollHeight, 160)}px`;
  });
  input.addEventListener('keydown', (event) => {
    if (event.key === 'Enter' && !event.shiftKey && !event.isComposing) {
      event.preventDefault();
      form.requestSubmit();
    }
  });

  form.addEventListener('submit', async (event) => {
    event.preventDefault();
    const message = input.value.trim();
    if (!message || submitButton.disabled) return;
    errorBox.textContent = '';
    submitButton.disabled = true;
    submitButton.textContent = 'Thinking…';
    input.value = '';
    input.style.height = 'auto';
    addMessage({ role: 'user', content: message });
    const pending = document.createElement('p');
    pending.className = 'assistant-pending';
    pending.textContent = 'Reviewing investigation context…';
    messageList.append(pending);
    messageList.scrollTop = messageList.scrollHeight;

    try {
      const response = await fetch(form.action, {
        method: 'POST',
        credentials: 'same-origin',
        headers: {
          'Content-Type': 'application/json',
          'X-CSRFToken': csrfToken,
          'Accept': 'application/json',
        },
        body: JSON.stringify({
          message,
          conversation_id: conversationId,
        }),
      });
      const payload = await response.json();
      pending.remove();
      if (payload.conversation_id) updateConversationSummary(payload);
      if (!response.ok) {
        const failedConversationId = response.headers.get('X-IRIS-Conversation-ID');
        if (failedConversationId) {
          conversationId = failedConversationId;
          const currentUrl = new URL(window.location.href);
          currentUrl.searchParams.set('conversation', conversationId);
          window.history.replaceState({}, '', currentUrl);
        }
        throw new Error(payload.error || 'The assistant request failed.');
      }
      updateConversationSummary(payload);
      const currentUrl = new URL(window.location.href);
      currentUrl.searchParams.set('conversation', conversationId);
      window.history.replaceState({}, '', currentUrl);
      addMessage({
        role: 'assistant',
        content: payload.answer,
        sources: payload.sources,
      });
    } catch (error) {
      pending.remove();
      errorBox.textContent = error instanceof Error ? error.message : 'The assistant request failed.';
    } finally {
      submitButton.disabled = false;
      submitButton.textContent = 'Send';
    }
  });

  const indexForm = document.querySelector('[data-index-form]');
  if (indexForm) {
    const stopButton = indexForm.querySelector('[data-index-stop]');
    let stopRequested = false;
    stopButton.addEventListener('click', () => {
      stopRequested = true;
      stopButton.disabled = true;
      const status = document.querySelector('[data-index-status]');
      status.textContent = 'Stopping after the current batch finishes…';
    });
    indexForm.addEventListener('submit', async (event) => {
      event.preventDefault();
      const indexPanel = indexForm.closest('[data-index-panel]');
      if (indexPanel) indexPanel.open = true;
      const button = indexForm.querySelector('button[type="submit"]');
      const status = document.querySelector('[data-index-status]');
      stopRequested = false;
      button.disabled = true;
      stopButton.hidden = false;
      stopButton.disabled = false;
      status.textContent = '';
      try {
        let batches = 0;
        while (!stopRequested && batches < 500) {
          batches += 1;
          button.textContent = `Indexing… (${batches})`;
          const response = await fetch(indexForm.action, {
            method: 'POST',
            credentials: 'same-origin',
            headers: {
              'X-CSRFToken': indexForm.querySelector('[name="csrfmiddlewaretoken"]').value,
              'Accept': 'application/json',
            },
          });
          const payload = await response.json();
          if (!response.ok) throw new Error(payload.error || 'Indexing failed.');
          document.querySelectorAll('[data-count]').forEach((counter) => {
            const count = payload.counts && payload.counts[counter.dataset.count];
            if (Number.isInteger(count)) counter.textContent = String(count);
          });
          status.textContent = payload.message;
          if (payload.remaining === 0 || payload.status === 'complete') break;
        }
        if (stopRequested && batches < 500) {
          status.textContent += ' Stopped; click “Index investigation” to resume.';
        } else if (batches >= 500) {
          status.textContent = 'Stopped after 500 batches. Click to resume if work remains.';
        }
      } catch (error) {
        status.textContent = error instanceof Error ? error.message : 'Indexing failed.';
      } finally {
        button.disabled = false;
        button.textContent = 'Index investigation';
        stopButton.hidden = true;
        stopButton.disabled = false;
      }
    });
  }
})();
