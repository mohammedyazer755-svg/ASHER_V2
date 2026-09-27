'use strict';
(() => {
 function escapeHtml(value) {
  return String(value).replace(/[&<>"']/g, char => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[char]));
 }
 function highlightCode(source) {
  const words = /\b(?:const|let|var|function|return|if|else|for|while|class|def|import|from|as|async|await|true|false|null|None|True|False|print|public|private|static|void|int|string|new|try|catch|throw)\b/g;
  let html = '', last = 0, match;
  const token = /(&quot;.*?&quot;|&#39;.*?&#39;|`(?:\\.|[^`\\])*`|\/\/[^\n]*|#[^\n]*|\b\d+(?:\.\d+)?\b)/g;
  while ((match = token.exec(source))) {
   html += source.slice(last, match.index).replace(words, '<span class="syntax-keyword">$&</span>');
   const cls = /^(?:&quot;|&#39;|`)/.test(match[0]) ? 'syntax-string' : /^(?:\/\/|#)/.test(match[0]) ? 'syntax-comment' : 'syntax-number';
   html += `<span class="${cls}">${match[0]}</span>`; last = token.lastIndex;
  }
  return html + source.slice(last).replace(words, '<span class="syntax-keyword">$&</span>');
 }
 function render(value) {
  // Escape every untrusted character before parsing the small supported Markdown subset.
  let source = escapeHtml(value), blocks = [];
  source = source.replace(/^```([^\n`]*)\n([\s\S]*?)^```\s*$/gm, (_all, rawLanguage, code) => {
   const language = /^[\w.+-]{1,24}$/.test(rawLanguage.trim()) ? rawLanguage.trim() : 'text';
   const cleanCode = code.replace(/\n$/, '');
   const index = blocks.push(`<section class="code-card"><header class="code-header"><span class="language-pill">${escapeHtml(language)}</span><button type="button" class="copy-code" aria-label="Copy code" data-code="${cleanCode}">Copy Code</button></header><pre><code class="language-${escapeHtml(language.toLowerCase())}">${highlightCode(cleanCode)}</code></pre></section>`) - 1;
   return `\n@@ASHER_CODE_${index}@@\n`;
  });
  const inline = text => {
   const codes = [];
   text = text.replace(/`([^`\n]+)`/g, (_m, code) => `@@ASHER_INLINE_${codes.push(`<code class="inline-code">${code}</code>`) - 1}@@`);
   text = text.replace(/\*\*([^*\n]+)\*\*/g, '<strong>$1</strong>').replace(/\*([^*\n]+)\*/g, '<em>$1</em>');
   return text.replace(/@@ASHER_INLINE_(\d+)@@/g, (_m, n) => codes[Number(n)] || '');
  };
  const output = [], lines = source.split('\n'); let paragraph = [], list = [], quote = [];
  const flushParagraph = () => { if (paragraph.length) { output.push(`<p>${inline(paragraph.join('<br>'))}</p>`); paragraph = []; } };
  const flushList = () => { if (list.length) { output.push(`<ul>${list.map(item => `<li>${inline(item)}</li>`).join('')}</ul>`); list = []; } };
  const flushQuote = () => { if (quote.length) { output.push(`<blockquote>${quote.map(line => `<p>${inline(line)}</p>`).join('')}</blockquote>`); quote = []; } };
  for (const line of lines) {
   const code = line.match(/^@@ASHER_CODE_(\d+)@@$/);
   if (code) { flushParagraph(); flushList(); flushQuote(); output.push(blocks[Number(code[1])] || ''); continue; }
   if (!line.trim()) { flushParagraph(); flushList(); flushQuote(); continue; }
   const item = line.match(/^\s*[-*]\s+(.+)$/);
   if (item) { flushParagraph(); flushQuote(); list.push(item[1]); continue; }
   const quoted = line.match(/^&gt;\s?(.*)$/);
   if (quoted) { flushParagraph(); flushList(); quote.push(quoted[1]); continue; }
   flushList(); flushQuote(); paragraph.push(line);
  }
  flushParagraph(); flushList(); flushQuote();
  return output.join('');
 }
 const api = {render, escapeHtml};
 globalThis.AsherMarkdown = api;
 if (typeof module !== 'undefined' && module.exports) module.exports = api;
})();
