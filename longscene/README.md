# Translated long-scene tests

This is the pipeline used on 27 December 2026 to create the Tamil, Telugu and Kannada long scenes in the Beta Lab.

1. `translate.py` translates the English monologue in `stress_prompts.py` sentence by sentence with Mayura (`mayura:v1`), preserving emotion and sound tags, and back-translates it for checking. Results: `translations.json`.
2. `translate_native.py` does the same with `sarvam-translate:v1`. Results: `translations_native.json`.
3. `finalize_scripts.py` applies 15 reviewed corrections to the native translations and writes `scripts.json`.
4. `render.py` reads those scripts with Sarvam's latest TTS model and writes WAV files to `audio/`.
5. `split_for_stt.py` splits long audio into pieces under 28 seconds.
6. `transcribe.py` transcribes the pieces with Saaras.
7. `align.py` compares the first take of each chunk with its transcript and writes `alignment.json`.

The saved files are the original results. The compressed audio is already published in `../lab_audio/` as `L_*.mp3`. Saved results are reused, so rerunning the cached steps does not repeat those API calls. The Tamil translation sounded unnatural to a Tamil listener; later Tamil tests used a public-domain story originally written in Tamil.

Run from the repository root, after installing the dependencies in the main README:

```bash
python longscene/translate.py
python longscene/translate_native.py
python longscene/finalize_scripts.py
python longscene/render.py
python longscene/split_for_stt.py
python longscene/transcribe.py
python longscene/align.py
```

New API calls need `SARVAM`, and new speech needs `SARVAM_TTS_MODEL`. To regenerate a step, back up and remove that step's saved results first. Only compressed MP3 copies of the original audio are published, so splitting the audio again requires regenerating the WAV files or restoring the original ones.
