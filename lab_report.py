"""Builds the downloadable Markdown Beta Test Report from lab_results.json."""
from __future__ import annotations


def _t(s) -> str:
    return str(s).replace("|", "\\|").replace("\n", " ").replace("<", "&lt;")


def _n(v, d=1) -> str:
    return "n/a" if v is None else f"{v:.{d}f}"


def _row(*cells) -> str:
    return "| " + " | ".join(_t(c) for c in cells) + " |"


def build_report(db: dict) -> str:
    c, m, k = db["clips"], db["meta"], db["calls"]
    L = ["# KathaStage Beta Test Report", "", f"Model under test: {m['model_label']}", f"Analysed: {m['analyzed_at']}", "",
         f"{m['clips']} clips in {m['languages']} languages, {m['audio_sec'] / 60:.1f} minutes of audio, {m['chars']} characters.",
         f"TTS calls: {k['tts_attempts']} ({k['tts_errors']} errors). Speech-to-text calls: {k['stt_attempts']} ({k['stt_errors']} errors, model {m['stt_model']}).",
         f"Median latency {m['latency_median_ms']} ms, slowest {m['latency_max_ms']} ms, measured from the test machine.", ""]
    for kind, title in (("ugly", "Problems found"), ("good", "What held up")):
        L += [f"## {title}", ""]
        for f in db["findings"]:
            if f["kind"] == kind:
                L += [f"### {_t(f['stat'])}: {_t(f['title'])}", "", _t(f["detail"]), ""]
                L += [f"- {i}: {r}" for i, r in zip(f["clips"], f["request_ids"])] + [""]
    L += ["## Suite 1: tags in 11 languages", "", _row("Language", "Tag", "Voice", "Status", "Sec", "RMS dBFS", "Mean F0 Hz", "Silence", "Tag slot s", "Latency ms", "Notes", "request_id"), "|" + "---|" * 12]
    for v in sorted((v for v in c.values() if v["suite"] in (0, 1)), key=lambda v: (v["language_code"], v["suite"], v["tag"])):
        L.append(_row(v["language_code"], v["tag"], v["speaker"], v["status"], _n(v.get("duration_sec"), 2), _n(v.get("rms_dbfs")), _n(v.get("mean_f0_hz"), 0), _n(100 * v.get("silence_ratio", 0), 0) + "%",
                      _n((v.get("tag_slot") or {}).get("slot_sec"), 2), v["latency_ms"], "; ".join(v["flags"] + v["warnings"]) or "none", v["request_id"]))
    L += ["", "## Suite 2: three identical takes", "", _row("Prompt", "Language", "Length spread", "RMS spread dB", "F0 spread Hz", "Takes with warnings", "request_ids"), "|" + "---|" * 7]
    for s in db["suite2"]:
        L.append(_row(s["tag"], s["language_code"], f"{s['duration_spread_sec']:.2f} s ({s['duration_spread_pct']:.1f}%)", _n(s["rms_spread_db"], 2), _n(s["f0_spread_hz"]), s["takes_with_warnings"], ", ".join(c[i]["request_id"] for i in s["takes"])))
    s3 = db["suite3"]
    L += ["", "## Suite 3: long monologue split at 500 characters", "", _row("Chunk", "Characters", "Sec", "RMS dBFS", "Mean F0 Hz", "Characters per s", "request_id"), "|" + "---|" * 7]
    for i in s3["chunks"]:
        v = c[i]
        L.append(_row(v["chunk"], v["chars"], _n(v["duration_sec"], 2), _n(v["rms_dbfs"], 2), _n(v["mean_f0_hz"]), _n(v["chars_per_sec"], 2), v["request_id"]))
    L += ["", _row("Seam", "Whole-chunk RMS change dB", "Last 2 s to first 2 s dB", "Median F0 before Hz", "Median F0 after Hz"), "|" + "---|" * 5]
    L += [_row(f"{s['from']} to {s['to']}", _n(s["chunk_rms_jump_db"], 2), f"{s['edge_level_jump_db']:+.2f}", _n(s["edge_median_f0_before_hz"]), _n(s["edge_median_f0_after_hz"])) for s in s3["seams"]]
    L += ["", "## Suite 4: script and code-mixing", "", _row("Pair", "Variant", "Text sent", "Speech-to-text heard", "WER", "CER", "TTS request_id", "STT request_id"), "|" + "---|" * 8]
    for p in db["suite4"]:
        for i in p["clips"]:
            v = c[i]
            L.append(_row(p["title"], v["variant"], v["text"], v.get("transcript"), _n(100 * v["wer"], 0) + "%" if v.get("wer") is not None else "n/a", _n(100 * v["cer"], 0) + "%" if v.get("cer") is not None else "n/a", v["request_id"], v.get("stt_request_id")))
    t = db["thresholds"]
    L += ["", "## Method and limits", "",
          f"- Silence: 40 ms frames below {t['silence_dbfs']:.0f} dBFS. Pitch: autocorrelation, 75 to 500 Hz.",
          f"- Flags: whispered line at least {t['whisper_voiced_ratio']:.0%} voiced, voice at least {t['level_jump_db']:.0f} dB louder after the sound tag, tag slot over {t['long_slot_sec']:.0f} s, clip under 0.8 s, over 60% silence, a tag word read aloud, or clipped samples.",
          "- The tag slot is found by local forced alignment of the script. It proves a sound is there, not that it is a convincing laugh, cry, sigh or cough.",
          "- Suite 1 is one take per cell. Suite 2 shows how much a repeat can move.",
          "- Voices differ by language, so a language difference may be a voice difference.",
          "- Suite 1 speech-to-text ran on clips joined by language and does not cover every clip. Suite 4 ran one clip at a time.",
          "- Test lines were not reviewed by native speakers of every language.",
          "- Audio is AI-generated.", ""]
    if db["errors"]:
        L += ["## API errors in this run", ""] + [f"- {e['kind']} {e['ref']}: {e['status_code']} {_t(e['detail'])}" for e in db["errors"]] + [""]
    return "\n".join(L)
