from __future__ import annotations

import json
import shutil
import subprocess
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
MARKDOWN = ROOT / "asher" / "ui" / "web_chat" / "markdown.js"


@unittest.skipUnless(shutil.which("node"), "Node.js is required for direct JavaScript renderer checks")
class WebChatRendererTests(unittest.TestCase):
    def render(self, source: str) -> str:
        script = "const m=require(process.argv[1]); process.stdout.write(JSON.stringify(m.render(process.argv[2])));"
        completed = subprocess.run(
            [shutil.which("node"), "-e", script, str(MARKDOWN), source],
            check=True,
            capture_output=True,
            text=True,
        )
        return json.loads(completed.stdout)

    def test_supported_inline_markdown_lists_quotes_and_breaks(self):
        html = self.render("**bold** and *italic* with `x < y`\nnext\n\n- first\n- second\n\n> cited")
        self.assertIn("<strong>bold</strong>", html)
        self.assertIn("<em>italic</em>", html)
        self.assertIn('<code class="inline-code">x &lt; y</code>', html)
        self.assertIn("<br>", html)
        self.assertIn("<ul><li>first</li><li>second</li></ul>", html)
        self.assertIn("<blockquote>", html)

    def test_fenced_code_has_language_badge_copy_button_and_highlighting(self):
        html = self.render('```python\nprint("<safe>")\n```')
        self.assertIn('class="language-pill">python</span>', html)
        self.assertIn('type="button" class="copy-code" aria-label="Copy code"', html)
        self.assertIn('data-code="print(&quot;&lt;safe&gt;&quot;)"', html)
        self.assertIn("Copy Code", html)
        self.assertIn('class="syntax-keyword">print</span>', html)
        self.assertIn('class="syntax-string">&quot;&lt;safe&gt;&quot;</span>', html)

    def test_html_payloads_and_language_attribute_are_escaped(self):
        html = self.render('<img src=x onerror="alert(1)">\n\n```html\"><script>\n<script>alert(1)</script>\n```')
        self.assertNotIn("<img", html)
        self.assertNotIn("<script>", html)
        self.assertIn("&lt;img", html)
        self.assertIn("&lt;script&gt;", html)
        self.assertIn("class=\"language-text\"", html)

    def test_chat_uses_renderer_and_scoped_copy_handler(self):
        app = (ROOT / "asher" / "ui" / "web_chat" / "app.js").read_text(encoding="utf-8")
        page = (ROOT / "asher" / "ui" / "web_chat" / "index.html").read_text(encoding="utf-8")
        self.assertIn("window.AsherMarkdown.render(value)", app)
        self.assertIn("body.innerHTML=turn.kind==='tool' ? escapeHtml(turn.outcome) : renderMarkdown(turn.message)", app)
        self.assertIn("navigator.clipboard", app)
        self.assertIn('src="markdown.js"', page)


if __name__ == "__main__":
    unittest.main()
