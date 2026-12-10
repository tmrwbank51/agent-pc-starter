"""Core agent for a small personal AI assistant that runs on your own PC.

This is intentionally simple and provider-agnostic:
- LLM provider: OpenAI-compatible chat completions OR Anthropic Messages API
- Memory: memory.md in the project folder
- Tools: sandboxed file access, optional shell with approval, simple URL fetch
- Safety: write/shell actions require approval in the web UI
"""
from __future__ import annotations

import ipaddress
import json
import os
import socket
import subprocess
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional


def load_dotenv_file(path: Path) -> None:
    if not path.exists():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        os.environ.setdefault(key, value)


class Agent:
    def __init__(self, base_dir: Optional[Path] = None):
        self.base_dir = base_dir or Path(__file__).resolve().parent
        load_dotenv_file(self.base_dir / ".env")
        self.workspace = (self.base_dir / os.getenv("AGENT_WORKSPACE", "workspace")).resolve()
        self.workspace.mkdir(parents=True, exist_ok=True)
        self.memory_path = self.base_dir / "memory.md"
        if not self.memory_path.exists():
            self.memory_path.write_text("# Memory\n\n- Agent lokal baru dibuat.\n", encoding="utf-8")
        self.transcript: List[Dict[str, str]] = []
        self.pending: Dict[str, Dict[str, Any]] = {}
        self.allow_shell = os.getenv("ALLOW_SHELL", "false").lower() == "true"
        self.provider = os.getenv("PROVIDER", "openai_compatible").lower()

    # ---------- LLM ----------
    def system_prompt(self) -> str:
        memory = self.memory_path.read_text(encoding="utf-8", errors="ignore")[-6000:]
        return f"""Kamu adalah agent AI pribadi yang berjalan di PC pengguna.
Jawab dalam bahasa pengguna, singkat tapi jelas. Kamu boleh memakai tools bila perlu.

WAJIB balas hanya JSON valid, tanpa markdown, format:
{{"message": "pesan untuk pengguna", "action": null}}
atau
{{"message": "penjelasan singkat", "action": {{"tool": "nama_tool", "args": {{}}}}}}

Tools yang tersedia:
- list_files: args {{"path": "."}} untuk melihat isi folder sandbox.
- read_file: args {{"path": "file.txt"}} untuk membaca file di sandbox.
- write_file: args {{"path": "file.txt", "content": "..."}} untuk menulis file. Butuh persetujuan pengguna.
- append_memory: args {{"text": "..."}} untuk menambah memory. Butuh persetujuan pengguna.
- fetch_url: args {{"url": "https://..."}} untuk mengambil teks halaman web publik.
- run_shell: args {{"command": "..."}} hanya bila diaktifkan dan butuh persetujuan pengguna.

Aturan keamanan:
- Jangan pernah menampilkan API key/token.
- Jangan menghapus file. Tool hapus memang tidak disediakan.
- File hanya boleh di dalam folder sandbox.
- Kalau aksi berisiko, jelaskan dulu di message lalu minta action; sistem akan meminta persetujuan.
- Setelah menerima TOOL_RESULT, lanjutkan tugas atau beri jawaban akhir dengan action null.

Memory pengguna:
{memory}
"""

    def llm_chat(self) -> str:
        if self.provider == "anthropic":
            return self._anthropic_chat()
        return self._openai_compatible_chat()

    def _openai_compatible_chat(self) -> str:
        base_url = os.getenv("LLM_BASE_URL", "https://api.openai.com/v1").rstrip("/")
        api_key = os.getenv("LLM_API_KEY", "")
        model = os.getenv("LLM_MODEL", "gpt-4.1-mini")
        if not api_key:
            raise RuntimeError("LLM_API_KEY belum diisi di .env")
        payload = {
            "model": model,
            "messages": [{"role": "system", "content": self.system_prompt()}] + self.transcript,
            "temperature": 0.4,
        }
        req = urllib.request.Request(
            base_url + "/chat/completions",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json", "Authorization": f"Bearer {api_key}"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=120) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        return data["choices"][0]["message"]["content"]

    def _anthropic_chat(self) -> str:
        api_key = os.getenv("ANTHROPIC_API_KEY", "") or os.getenv("LLM_API_KEY", "")
        model = os.getenv("LLM_MODEL", "claude-sonnet-4-5")
        if not api_key:
            raise RuntimeError("ANTHROPIC_API_KEY belum diisi di .env")
        payload = {
            "model": model,
            "max_tokens": 2000,
            "system": self.system_prompt(),
            "messages": self.transcript,
        }
        req = urllib.request.Request(
            "https://api.anthropic.com/v1/messages",
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "x-api-key": api_key,
                "anthropic-version": "2023-06-01",
            },
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=120) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        parts = []
        for block in data.get("content", []):
            if block.get("type") == "text":
                parts.append(block.get("text", ""))
        return "\n".join(parts)

    # ---------- Tools ----------
    def safe_path(self, rel: str) -> Path:
        target = (self.workspace / rel).resolve()
        if target != self.workspace and self.workspace not in target.parents:
            raise ValueError("Path di luar sandbox tidak diizinkan")
        return target

    def needs_approval(self, tool: str) -> bool:
        return tool in {"write_file", "append_memory", "run_shell"}

    def execute_tool(self, tool: str, args: Dict[str, Any]) -> str:
        if tool == "list_files":
            path = self.safe_path(str(args.get("path", ".")))
            if not path.exists():
                return "Folder tidak ditemukan."
            items = []
            for child in sorted(path.iterdir()):
                kind = "dir" if child.is_dir() else "file"
                items.append(f"{kind}: {child.relative_to(self.workspace)}")
            return "\n".join(items) or "(kosong)"

        if tool == "read_file":
            path = self.safe_path(str(args["path"]))
            return path.read_text(encoding="utf-8", errors="ignore")[:20000]

        if tool == "write_file":
            path = self.safe_path(str(args["path"]))
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(str(args.get("content", "")), encoding="utf-8")
            return f"Berhasil menulis {path.relative_to(self.workspace)}"

        if tool == "append_memory":
            text = str(args.get("text", "")).strip()
            with self.memory_path.open("a", encoding="utf-8") as f:
                f.write(f"\n- {text}\n")
            return "Memory ditambah."

        if tool == "fetch_url":
            return self.fetch_url(str(args["url"]))

        if tool == "run_shell":
            if not self.allow_shell:
                return "run_shell mati. Aktifkan ALLOW_SHELL=true di .env bila memang perlu."
            command = str(args["command"])
            proc = subprocess.run(
                command,
                shell=True,
                cwd=str(self.workspace),
                capture_output=True,
                text=True,
                timeout=30,
            )
            out = (proc.stdout + "\n" + proc.stderr).strip()
            return f"exit={proc.returncode}\n{out[:12000]}"

        return f"Tool tidak dikenal: {tool}"

    def fetch_url(self, url: str) -> str:
        parsed = urllib.parse.urlparse(url)
        if parsed.scheme not in {"http", "https"} or not parsed.hostname:
            return "URL tidak valid."
        host = parsed.hostname.lower()
        if host in {"localhost"} or host.endswith(".local"):
            return "URL lokal diblokir."
        try:
            infos = socket.getaddrinfo(host, None)
            for info in infos:
                ip = ipaddress.ip_address(info[4][0])
                if ip.is_private or ip.is_loopback or ip.is_link_local:
                    return "URL ke jaringan lokal diblokir."
        except Exception:
            pass
        req = urllib.request.Request(url, headers={"User-Agent": "agent-pc-starter/1.0"})
        with urllib.request.urlopen(req, timeout=30) as resp:
            raw = resp.read(200000)
        return raw.decode("utf-8", errors="ignore")[:20000]

    # ---------- Agent loop ----------
    def respond(self, user_text: str, allow_approval: bool = True) -> Dict[str, Any]:
        self.transcript.append({"role": "user", "content": user_text})
        return self._loop(allow_approval=allow_approval)

    def approve(self, action_id: str, approved: bool = True) -> Dict[str, Any]:
        action = self.pending.pop(action_id, None)
        if not action:
            return {"message": "Aksi pending tidak ditemukan atau sudah kedaluwarsa."}
        if not approved:
            result = "Pengguna menolak aksi ini."
        else:
            try:
                result = self.execute_tool(action["tool"], action.get("args", {}))
            except Exception as e:
                result = f"ERROR: {e}"
        self.transcript.append({"role": "user", "content": f"TOOL_RESULT {action['tool']}:\n{result}"})
        return self._loop(allow_approval=True)

    def _loop(self, allow_approval: bool = True) -> Dict[str, Any]:
        for _ in range(6):
            try:
                raw = self.llm_chat()
            except urllib.error.HTTPError as e:
                body = e.read().decode("utf-8", errors="ignore")[:1000]
                return {"message": f"API LLM error HTTP {e.code}: {body}"}
            except Exception as e:
                return {"message": f"Agent error: {e}"}

            self.transcript.append({"role": "assistant", "content": raw})
            parsed = self.parse_json(raw)
            message = str(parsed.get("message", "")).strip()
            action = parsed.get("action")

            if not action:
                return {"message": message or raw}

            tool = str(action.get("tool", ""))
            args = action.get("args", {}) or {}

            if self.needs_approval(tool):
                if not allow_approval:
                    result = "Aksi ini butuh persetujuan di web UI lokal, jadi tidak dijalankan dari chat ini."
                    self.transcript.append({"role": "user", "content": f"TOOL_RESULT {tool}:\n{result}"})
                    continue
                action_id = uuid.uuid4().hex
                self.pending[action_id] = {"tool": tool, "args": args}
                return {
                    "message": message or "Aku butuh persetujuanmu untuk aksi ini.",
                    "pending_id": action_id,
                    "pending_description": self.describe_action(tool, args),
                }

            try:
                result = self.execute_tool(tool, args)
            except Exception as e:
                result = f"ERROR: {e}"
            self.transcript.append({"role": "user", "content": f"TOOL_RESULT {tool}:\n{result}"})

        return {"message": "Agent berhenti karena terlalu banyak langkah tool. Coba persempit perintahnya."}

    def describe_action(self, tool: str, args: Dict[str, Any]) -> str:
        if tool == "write_file":
            return f"Tulis file sandbox: {args.get('path')}"
        if tool == "append_memory":
            return f"Tambah memory: {str(args.get('text', ''))[:200]}"
        if tool == "run_shell":
            return f"Jalankan shell di sandbox: {args.get('command')}"
        return f"{tool}: {args}"

    @staticmethod
    def parse_json(text: str) -> Dict[str, Any]:
        cleaned = text.strip()
        if cleaned.startswith("```"):
            cleaned = cleaned.strip("`")
            if cleaned.lower().startswith("json"):
                cleaned = cleaned[4:].strip()
        try:
            data = json.loads(cleaned)
            if isinstance(data, dict):
                return data
        except Exception:
            pass
        return {"message": text, "action": None}
