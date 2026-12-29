# KathaStage — Expressive Audio Drama Studio for Indian Languages

KathaStage turns a written scene into a performed, multi-character audio drama using **Sarvam's latest TTS model**. You direct each beat with emotion tags (`<whisper>`, `<fear>`, `<happy>` …) and sound tags (`[LAUGH]`, `[SIGH]` …), audition several takes per beat, pick the best performance, and stitch the whole scene into one downloadable WAV.

Built for the **Beta Testers** track of the Sarvam Year-End Hackathon 2026.

## Why

Indian-language stories, audiobooks and reels need *performance*, not just reading: whispers, fear, laughter, sighs, and a different voice for each character. KathaStage gives writers a small director's studio for exactly that, and doubles as a structured beta-testing harness that logs latency, request ids, warnings and human ratings for every take.

## Features

- **Scene beat editor** — one beat per line/character, with its own character voice, language (all 11 supported Indian languages: `en-IN`, `hi-IN`, `ta-IN`, `te-IN`, `kn-IN`, `ml-IN`, `bn-IN`, `mr-IN`, `gu-IN`, `pa-IN`, `od-IN`) and pace.
- **Tag pills** — click to insert any of the 12 official emotion/sound tags at the cursor; live character counter (`X / 500`).
- **Beat chunking** — text over 500 characters is split on sentence boundaries (including the danda `।`), and the emotion tag in effect is repeated at the start of each chunk. Optional *split multi-sentence beats* renders each sentence separately for a stronger, non-fading emotion, then joins the chunks.
- **Multi-take auditions** — render 1–3 takes per beat in parallel, listen inline, see latency and warnings per take, rate 1–5 stars, and select the best take.
- **Curated character voices** grouped by genre: horror/suspense, soft/whisper, kids, mythology, documentary, podcast, friendly companion, and Tamil/Telugu/Kannada/Marathi/Punjabi narration.
- **One-click full scene** — *Render & Play Full Scene* renders any missing beats, stitches the selected takes with configurable pauses (default 350 ms) into a single 22.05 kHz WAV, and offers playback and download.
- **Beta Telemetry Log** — every render records `request_id`, `warnings`, latency, character count and detected tags. **Export Beta Report** downloads a structured JSON report (latency avg/p50/p95, warnings by type, tag usage, per-voice stats and star ratings).
- **3 ready-to-perform presets**: *Raat Ka Darwaza* (Hindi suspense), *Amma's Midnight Call* (Tamil family drama), *The Locked Studio* (English-IN thriller/comedy).

## Architecture

```
Browser (static/index.html, vanilla JS)
   │  JSON
   ▼
FastAPI (app.py)
   ├─ GET  /                      studio UI
   ├─ GET  /api/health            key + model configured?
   ├─ GET  /api/presets           drama presets
   ├─ GET  /api/voices            voices by genre + languages + tags
   ├─ POST /api/render-beat       chunk → TTS (N takes) → renders/<take>.wav + telemetry
   ├─ POST /api/stitch            selected takes → renders/scene_<ts>.wav
   ├─ POST /api/telemetry/rate    star rating + note → telemetry.jsonl
   ├─ GET  /api/telemetry/log     recent events for the log panel
   └─ GET  /api/telemetry/report  structured Beta Test Report
          │
          ▼
   sarvamai SDK (alpha build with support for Sarvam's latest TTS model)
          └─ POST https://api.sarvam.ai/text-to-speech  (WAV, 22050 Hz)
```

Audio stitching uses only the Python standard library `wave` module; clips are normalised to 16-bit mono 22,050 Hz before concatenation.

## How it connects to Sarvam

1. The backend reads the API key from `SARVAM` (or `SARVAM_API_KEY`) and the model id from `SARVAM_TTS_MODEL`.
2. Each beat is sent to `text_to_speech.convert` with `model` set to Sarvam's latest TTS model, the chosen `speaker`, `language_code`, `output_audio_codec="wav"` and a 90 s timeout (the expressive model can take longer than real-time models).
3. The response's base64 WAV, `request_id` and `warnings` are saved and surfaced in the UI as beta telemetry.

## Setup

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install "sarvamai==0.1.54a1" fastapi uvicorn python-dotenv httpx numpy

cp .env.example .env   # fill in SARVAM_API_KEY and SARVAM_TTS_MODEL
uvicorn app:app --host 127.0.0.1 --port 8765
```

Open http://127.0.0.1:8765, load a preset, and click **Render & Play Full Scene**.

### API example

```bash
curl -X POST http://127.0.0.1:8765/api/render-beat \
  -H "Content-Type: application/json" \
  -d '{"text":"You came back! [LAUGH] <whisper>I knew you would.","language_code":"en-IN","speaker":"aparna_en_companion","takes":1}'
```


## Beta Lab

The Beta Lab is a read-only page of recorded tests of **Sarvam's latest TTS model**. It plays saved clips only. It does not call Sarvam and it does not include an API key.

Public page: https://venkatchm.github.io/kathastage/

The public page is the file `index.html` at the root of this repository, served by GitHub Pages. It includes the earlier stress tests, the long scenes in Tamil, Telugu and Kannada, the Tamil Wikisource story, the comparison clips, and the standard Tamil Pongal test.

### Run the Beta Lab locally

The local lab is served by the same app as the studio. It reads `static/lab.html`, `lab_results.json`, and the clips in `lab_audio/`. The repository stores those clips as MP3 files. If a `.wav` copy is also present, the local server uses the WAV.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install "sarvamai==0.1.54a1" fastapi uvicorn python-dotenv httpx numpy
uvicorn app:app --host 127.0.0.1 --port 8765
```

Open http://127.0.0.1:8765/lab. Viewing the recorded lab does not need an API key. Generating new studio audio does.

You can also open the public `index.html` directly in a browser. That file already contains the recorded audio.

### Additional test pipelines

- **Mayura and Sarvam Translate:** [longscene/](longscene/README.md) contains the pipeline that created the Tamil, Telugu and Kannada long scenes. It translates the English scene, generates speech, and compares the result with speech-to-text transcripts. The original translations and results are saved there.
- **Sarvam 105B:** `generate_stress_tests.py` asks Sarvam 105B to write short lines for testing pauses, numbers, code-mixed speech and pronunciation. The saved run generated 12 lines in Hindi, Bengali and Marathi, stored in [generated_tests/test_set.json](generated_tests/test_set.json). These lines are machine-generated and have not been reviewed by a native speaker or rendered as audio.

```bash
python generate_stress_tests.py            # generate or reuse the saved test set
python generate_stress_tests.py --render   # also synthesize one punctuation line per language (needs FFmpeg)
```

### Tamil sources

Both passages are public domain in India.

- Pudhumaipithan, "ஒரு நாள் கழிந்தது", from Tamil Wikisource, revision 1737729: https://ta.wikisource.org/w/index.php?title=%E0%AE%AA%E0%AF%81%E0%AE%A4%E0%AF%81%E0%AE%AE%E0%AF%88%E0%AE%AA%E0%AF%8D%E0%AE%AA%E0%AE%BF%E0%AE%A4%E0%AF%8D%E0%AE%A4%E0%AE%A9%E0%AF%8D_%E0%AE%95%E0%AE%A4%E0%AF%88%E0%AE%95%E0%AE%B3%E0%AF%8D,_%E0%AE%AE%E0%AF%81%E0%AE%B4%E0%AF%81%E0%AE%B5%E0%AE%A4%E0%AF%81%E0%AE%AE%E0%AF%8D/%E0%AE%92%E0%AE%B0%E0%AF%81_%E0%AE%A8%E0%AE%BE%E0%AE%B3%E0%AF%8D_%E0%AE%95%E0%AE%B4%E0%AE%BF%E0%AE%A8%E0%AF%8D%E0%AE%A4%E0%AE%A4%E0%AF%81&oldid=1737729
- டாக்டர் ரா. பி. சேதுப்பிள்ளை, "பொங்கலோ பொங்கல்", from *தமிழின்பம்*, Tamil Wikisource, revision 1229836: https://ta.wikisource.org/w/index.php?title=%E0%AE%A4%E0%AE%AE%E0%AE%BF%E0%AE%B4%E0%AE%BF%E0%AE%A9%E0%AF%8D%E0%AE%AA%E0%AE%AE%E0%AF%8D/%E0%AE%AA%E0%AF%8A%E0%AE%99%E0%AF%8D%E0%AE%95%E0%AE%B2%E0%AF%8B_%E0%AE%AA%E0%AF%8A%E0%AE%99%E0%AF%8D%E0%AE%95%E0%AE%B2%E0%AF%8D&oldid=1229836

## Roadmap

- Auto-direct a plain story into tagged, multi-character beats with a Sarvam LLM.
- Import a book/PDF chapter and adapt it into an audio drama.
- Translate/adapt scenes across the 11 languages while keeping direction tags.
- Voice-to-script: dictate a scene and have it directed automatically.

## Note

Generated voices are AI-generated; disclose this where listeners could mistake them for real people.
