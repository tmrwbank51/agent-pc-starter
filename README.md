# Agent PC Starter

Starter agent AI pribadi yang jalan di PC kamu sendiri. Ini bukan Muse persis, tapi fondasi mirip agent: otak LLM, memory, tools file sandbox, web UI lokal, dan opsi Discord bot resmi.

## Fitur

- Chat lewat web lokal: `http://127.0.0.1:8765`
- Provider LLM:
  - OpenAI-compatible API, misalnya OpenAI/OpenRouter
  - Anthropic/Claude API
- Memory sederhana di `memory.md`
- Tools:
  - lihat file sandbox
  - baca file sandbox
  - tulis file sandbox dengan persetujuan
  - tambah memory dengan persetujuan
  - fetch URL publik
  - shell opsional, mati secara default, tetap butuh persetujuan
- Discord bot resmi opsional. Bukan selfbot akun pribadi.

## Syarat

- Python 3.11 atau lebih baru
- API key LLM
- PC menyala selama agent dipakai

## Install

Windows:

```bat
py -m pip install -r requirements.txt
copy .env.example .env
```

Linux/macOS:

```bash
python3 -m pip install -r requirements.txt
cp .env.example .env
```

Lalu edit `.env`.

Contoh OpenAI-compatible:

```env
PROVIDER=openai_compatible
LLM_BASE_URL=https://api.openai.com/v1
LLM_API_KEY=isi_api_key_kamu
LLM_MODEL=gpt-4.1-mini
```

Contoh Claude/Anthropic:

```env
PROVIDER=anthropic
ANTHROPIC_API_KEY=isi_api_key_kamu
LLM_MODEL=claude-sonnet-4-5
```

## Jalankan web UI

Windows:

```bat
py app.py
```

Linux/macOS:

```bash
python3 app.py
```

Buka:

```text
http://127.0.0.1:8765
```

Contoh perintah:

- `Buatkan file catatan.txt isi: besok belajar agent`
- `Baca file catatan.txt`
- `Ingat ya, aku suka jawaban singkat`
- `Ambil isi https://example.com lalu ringkas`

Aksi tulis file dan tambah memory akan minta persetujuan di web UI.

## Discord bot resmi opsional

1. Buat aplikasi di Discord Developer Portal.
2. Buat Bot, copy token ke `.env` sebagai `DISCORD_BOT_TOKEN`.
3. Aktifkan Message Content Intent.
4. Undang bot ke server kamu dengan permission View Channel, Send Messages, Read Message History.
5. Isi `ALLOWED_CHANNEL_IDS` dengan ID channel yang boleh memakai bot, pisahkan koma. Kosong berarti semua channel tempat bot diundang, tapi bot hanya balas kalau di-tag atau DM.
6. Jalankan:

```bash
python3 discord_bot.py
```

Dari Discord, aksi tulis file/shell dimatikan. Pakai web UI lokal untuk persetujuan aksi berisiko.

## Keamanan

- Jangan share `.env`. Isinya API key dan token.
- Jangan buka port web UI ke internet. Default hanya `127.0.0.1`.
- File agent dibatasi ke folder `workspace/`.
- `ALLOW_SHELL=false` adalah default aman. Nyalakan hanya kalau paham risikonya.
- Agent ini tidak punya tool hapus file.
- Jangan pakai akun Discord pribadi untuk automation. Gunakan bot resmi.

## Pengembangan berikutnya

Kalau starter ini jalan, langkah berikutnya bisa tambah:

- Browser automation Playwright
- Telegram bot
- Scheduler/cron
- Vector memory
- Tool khusus: kalender, email, spreadsheet, wallet read-only
- Approval lebih detail per aksi
