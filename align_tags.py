"""Locate each sound tag in the saved clips with a local forced aligner (no API calls).

Optional, heavy dependencies, best kept in a separate environment:
  pip install torch==2.8.0 torchaudio==2.8.0 uroman numpy
  python align_tags.py        # reads lab_results.json + lab_audio/, writes lab_alignment.json
  python stress_suite.py --analyze-only

The script is romanised and aligned word by word (Meta MMS forced alignment). A wildcard token takes
the place of the sound tag, so anything that is not a scripted word can land there. Untagged control
clips get the same wildcard at the same place, which gives a baseline.
"""
import json
import re
import unicodedata
import wave
from pathlib import Path

import numpy as np
import torch
import torchaudio
import uroman

BASE = Path(__file__).resolve().parent
SOUND = re.compile(r"\[(?:LAUGH|CRY|SIGH|COUGH)\]", re.I)
TAG = re.compile(r"</?[a-zA-Z]+>|\[[A-Za-z]+\]")
ISO = {"en": "eng", "hi": "hin", "bn": "ben", "ta": "tam", "te": "tel", "gu": "guj", "kn": "kan", "ml": "mal", "mr": "mar", "pa": "pan", "od": "ori"}

bundle = torchaudio.pipelines.MMS_FA
model = bundle.get_model(with_star=True).eval()
labels = bundle.get_labels(star="*")
DICT = {c: i for i, c in enumerate(labels)}
ur = uroman.Uroman()


def words(text, lang):
    out = []
    for w in TAG.sub(" ", text).split():
        r = unicodedata.normalize("NFKD", ur.romanize_string(w, lcode=ISO[lang[:2]])).lower()
        r = re.sub(r"[^a-z']", "", r).strip("'")
        if r:
            out.append(r)
    return out


def align(path, before, after):
    with wave.open(str(path), "rb") as w:
        sr = w.getframerate()
        x = np.frombuffer(w.readframes(w.getnframes()), "<i2").astype(np.float32) / 32768
    y = torchaudio.functional.resample(torch.tensor(x.copy())[None], sr, bundle.sample_rate)
    with torch.inference_mode():
        em, _ = model(y)
    seq = before + ["*"] + after
    toks = [DICT[c] for w in seq for c in w]
    ali, sc = torchaudio.functional.forced_align(em, torch.tensor([toks], dtype=torch.int32), blank=0)
    spans = torchaudio.functional.merge_tokens(ali[0], sc[0].exp())
    k = y.shape[1] / em.shape[1] / bundle.sample_rate
    res, i = [], 0
    for w in seq:
        s = spans[i:i + len(w)]
        i += len(w)
        # A breathy sound can be absorbed by the last letter before the tag, or by the first letter
        # after it. If a letter sits more than 0.3 s from the rest of its word, leave it out.
        if len(w) > 1 and w is not seq[-1] and s[-1].start - s[-2].end > 0.3 / k and seq[len(res) + 1:len(res) + 2] == ["*"]:
            s = s[:-1]
        if len(w) > 1 and res and res[-1][0] == "*" and s[1].start - s[0].end > 0.3 / k:
            s = s[1:]
        res.append([w, round(s[0].start * k, 3), round(s[-1].end * k, 3), round(float(np.mean([a.score for a in s])), 3)])
    return res


def main():
    clips = json.loads((BASE / "lab_results.json").read_text(encoding="utf-8"))["clips"]
    out = {}
    for cid, c in clips.items():
        src = clips[c["control_for"]] if c.get("control_for") else c
        m = SOUND.search(src["text"])
        if not c.get("file") or not m:
            continue
        b, a = words(src["text"][:m.start()], c["language_code"]), words(src["text"][m.end():], c["language_code"])
        if not a:
            continue
        r = align(BASE / "lab_audio" / c["file"], b, a)   # b is empty when the tag opens the line
        n = len(b)
        out[cid] = {"words": r, "tag_index": n, "pre_end": r[n - 1][2] if n else 0.0, "post_start": r[n + 1][1],
                    "neighbour_scores": [r[n - 1][3] if n else None, r[n + 1][3]],
                    "word_score": round(float(np.mean([w[3] for w in r if w[0] != "*"])), 3)}
        print(cid, out[cid]["pre_end"], out[cid]["post_start"], out[cid]["neighbour_scores"], out[cid]["word_score"], flush=True)
    (BASE / "lab_alignment.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
