import json, re, sys, unicodedata
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import stress_suite as ss

db = json.loads((HERE / "runs.json").read_text())
man = json.loads((HERE / "stt_parts.json").read_text())
S = json.loads((HERE / "scripts.json").read_text())["scripts"]
lab = json.loads((HERE.parent / "lab_results.json").read_text())

def hyp(stem):
    return " ".join(db["stt"][p["file"][:-4]]["transcript"] or "" for p in man[stem])

import app as studio
from stress_prompts import MONOLOGUE
__EN__ = {f"s3_chunk{i}": c for i, c in enumerate(studio.chunk_text(MONOLOGUE["text"]), 1)}
def ref_text(stem):
    if stem.startswith("s3_"):
        return __EN__[stem]
    return db["clips"][stem]["text"]

def align(ref, h):
    # word-level Levenshtein with backtrace
    n, m = len(ref), len(h)
    D = [[0] * (m + 1) for _ in range(n + 1)]
    for i in range(n + 1): D[i][0] = i
    for j in range(m + 1): D[0][j] = j
    for i in range(1, n + 1):
        for j in range(1, m + 1):
            D[i][j] = min(D[i-1][j] + 1, D[i][j-1] + 1, D[i-1][j-1] + (ref[i-1] != h[j-1]))
    ops = []
    i, j = n, m
    while i > 0 or j > 0:
        if i > 0 and j > 0 and D[i][j] == D[i-1][j-1] + (ref[i-1] != h[j-1]):
            ops.append(("ok" if ref[i-1] == h[j-1] else "sub", ref[i-1], h[j-1])); i -= 1; j -= 1
        elif i > 0 and D[i][j] == D[i-1][j] + 1:
            ops.append(("del", ref[i-1], None)); i -= 1
        else:
            ops.append(("ins", None, h[j-1])); j -= 1
    return D[n][m], ops[::-1]

out = {}
for stem in list(man):
    # Compare the first take of each individual chunk.
    if stem.endswith("_stitched") or "_take" in stem:
        continue
    ref = ss.norm_words(ref_text(stem))
    h = ss.norm_words(hyp(stem))
    dist, ops = align(ref, h)
    diffs = [o for o in ops if o[0] != "ok"]
    out[stem] = {"ref_words": len(ref), "hyp_words": len(h), "edits": dist, "wer": round(dist / max(1, len(ref)), 3),
                 "diffs": diffs, "ref": " ".join(ref), "hyp": " ".join(h)}
    print(f"== {stem} ref {len(ref)} hyp {len(h)} edits {dist} wer {dist/max(1,len(ref)):.3f}")
    print("   ", diffs)
(HERE / "alignment.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))
