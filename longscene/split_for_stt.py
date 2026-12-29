"""Split long chunks into <28 s pieces at the quietest point near the middle, for the 30 s REST STT limit."""
import json, sys
from pathlib import Path
import numpy as np
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import stress_suite as ss

def split_points(x, sr, limit=27.0):
    dur = len(x) / sr
    if dur <= limit:
        return []
    f = ss.frames_of(x, sr, win=0.04, hop=0.01)
    lev = 20 * np.log10(np.maximum(np.sqrt((f ** 2).mean(axis=1)), 1e-6))
    # candidate: middle region, choose lowest level frame, prefer frames that are quiet
    n_parts = int(np.ceil(dur / limit))
    pts = []
    for k in range(1, n_parts):
        centre = dur * k / n_parts
        lo, hi = max(1.0, centre - 6), min(dur - 1.0, centre + 6)
        a, b = int(lo / 0.01), int(hi / 0.01)
        seg = lev[a:b]
        # smooth over 150 ms to find a real pause
        w = 15
        sm = np.convolve(seg, np.ones(w) / w, mode="same")
        j = int(np.argmin(sm))
        pts.append(round((a + j) * 0.01 + 0.02, 2))
    return pts

def main():
    files = sorted((HERE / "audio").glob("L_*.wav"))
    base = HERE.parent / "lab_audio"
    files += [base / f"s3_chunk{i}.wav" for i in range(1, 5)]
    manifest = {}
    outdir = HERE / "stt_parts"
    outdir.mkdir(exist_ok=True)
    for p in files:
        if not p.exists():
            raise SystemExit(f"Original WAV audio is not available: {p.name}. Published compressed clips are in lab_audio/.")
        x, sr = ss.read_pcm(p)
        pts = split_points(x, sr)
        bounds = [0.0] + pts + [len(x) / sr]
        parts = []
        for i in range(len(bounds) - 1):
            a, b = int(bounds[i] * sr), int(bounds[i + 1] * sr)
            name = f"{p.stem}_p{i+1}.wav"
            ss.write_pcm(outdir / name, x[a:b], sr)
            parts.append({"file": name, "start": round(bounds[i], 2), "end": round(bounds[i + 1], 2)})
        manifest[p.stem] = parts
        print(p.stem, round(len(x) / sr, 2), pts)
    (HERE / "stt_parts.json").write_text(json.dumps(manifest, indent=1))

if __name__ == "__main__":
    main()
