"""Local web UI for agent-pc-starter. Run: python app.py"""
from __future__ import annotations

import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from agent_core import Agent

agent = Agent(Path(__file__).resolve().parent)

HTML = r"""<!doctype html>
<html lang="id">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Agent PC Starter</title>
<style>
  body { margin:0; font-family: system-ui, sans-serif; background:#111827; color:#e5e7eb; }
  .wrap { max-width: 860px; margin: 0 auto; padding: 20px; }
  h1 { font-size: 22px; }
  #chat { display:flex; flex-direction:column; gap:12px; min-height:55vh; }
  .msg { padding:12px 14px; border-radius:14px; white-space:pre-wrap; line-height:1.45; }
  .user { background:#2563eb; align-self:flex-end; max-width:85%; }
  .bot { background:#1f2937; align-self:flex-start; max-width:85%; border:1px solid #374151; }
  .pending { background:#3b2f13; border:1px solid #f59e0b; }
  form { display:flex; gap:10px; margin-top:16px; }
  textarea { flex:1; min-height:52px; border-radius:12px; border:1px solid #374151; background:#030712; color:#e5e7eb; padding:12px; }
  button { border:0; border-radius:12px; padding:0 18px; background:#7c3aed; color:white; cursor:pointer; }
  button.secondary { background:#374151; padding:10px 14px; }
  button.approve { background:#059669; padding:10px 14px; }
  .hint { color:#9ca3af; font-size:13px; }
</style>
</head>
<body>
<div class="wrap">
  <h1>Agent PC Starter</h1>
  <p class="hint">Agent lokal di PC kamu. File hanya di folder workspace sandbox. Aksi tulis/shell butuh persetujuan.</p>
  <div id="chat"></div>
  <form id="form">
    <textarea id="input" placeholder="Tulis perintah... contoh: buatkan file catatan.txt isi halo"></textarea>
    <button type="submit">Kirim</button>
  </form>
</div>
<script>
const chat = document.getElementById('chat');
const form = document.getElementById('form');
const input = document.getElementById('input');

function add(text, cls) {
  const div = document.createElement('div');
  div.className = 'msg ' + cls;
  div.textContent = text;
  chat.appendChild(div);
  window.scrollTo(0, document.body.scrollHeight);
  return div;
}

async function postJson(url, data) {
  const res = await fetch(url, {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(data)});
  return await res.json();
}

function showResult(data) {
  add(data.message || '(kosong)', 'bot');
  if (data.pending_id) {
    const box = add('Butuh persetujuan: ' + data.pending_description, 'bot pending');
    const row = document.createElement('div');
    row.style.marginTop = '10px';
    row.style.display = 'flex';
    row.style.gap = '8px';
    const yes = document.createElement('button');
    yes.className = 'approve';
    yes.textContent = 'Setujui';
    const no = document.createElement('button');
    no.className = 'secondary';
    no.textContent = 'Tolak';
    yes.onclick = async () => { box.remove(); showResult(await postJson('/api/approve', {id:data.pending_id, approved:true})); };
    no.onclick = async () => { box.remove(); showResult(await postJson('/api/approve', {id:data.pending_id, approved:false})); };
    row.appendChild(yes); row.appendChild(no); box.appendChild(row);
  }
}

form.addEventListener('submit', async (e) => {
  e.preventDefault();
  const text = input.value.trim();
  if (!text) return;
  input.value = '';
  add(text, 'user');
  const loading = add('Mikir dulu...', 'bot');
  try {
    const data = await postJson('/api/chat', {message:text});
    loading.remove();
    showResult(data);
  } catch (err) {
    loading.textContent = 'Error: ' + err;
  }
});

add('Halo, aku agent lokalmu. Pastikan .env sudah diisi API key, lalu kasih perintah.', 'bot');
</script>
</body>
</html>
"""


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path != "/":
            self.send_response(404)
            self.end_headers()
            return
        body = HTML.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length) if length else b"{}"
        try:
            data = json.loads(raw.decode("utf-8"))
        except Exception:
            data = {}

        if self.path == "/api/chat":
            result = agent.respond(str(data.get("message", "")), allow_approval=True)
        elif self.path == "/api/approve":
            result = agent.approve(str(data.get("id", "")), bool(data.get("approved", True)))
        else:
            self.send_response(404)
            self.end_headers()
            return

        body = json.dumps(result).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, fmt, *args):
        print("%s - %s" % (self.address_string(), fmt % args))


if __name__ == "__main__":
    port = int(os.getenv("PORT", "8765"))
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    print(f"Agent jalan di http://127.0.0.1:{port}")
    print("Tekan Ctrl+C untuk berhenti.")
    server.serve_forever()
