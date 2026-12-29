"""Apply reviewed corrections to the native translations, then build the final scripts."""
import json, sys
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import app as studio

d = json.loads((HERE / "translations_native.json").read_text())
# (language, sentence index, old, new, reason)
FIXES = [
    ("ta-IN", 29, "ஒரு வயதான பெண் குரல்", "ஒரு மிகவும் வயதான குரல்", "translator made the old voice female ('old woman's voice'); grandfather is male"),
    ("ta-IN", 31, "அவள் இத்தனை வருஷமா காத்துட்டு இருந்தா", "அவர் இத்தனை வருஷமா காத்துட்டு இருந்தார்", "feminine pronoun/verb for the grandfather"),
    ("ta-IN", 34, "அவள் ஒவ்வொரு படியாகப் படிகளில் இறங்கி வந்தாள்", "அவர் ஒவ்வொரு படியாகப் படிகளில் இறங்கி வந்தார்", "feminine pronoun/verb for the grandfather"),
    ("ta-IN", 34, "என் தலையில் கை வைத்தாள்", "என் தலையில் கை வைத்தார்", "feminine verb for the grandfather"),
    ("te-IN", 17, "నేను గట్టిగా అరిచాను", "నేను పిలిచాను", "'I called out' became 'I shouted loudly', which contradicts the small voice that follows"),
    ("te-IN", 34, "ఆమె గోడను పట్టుకుని", "అతను గోడను పట్టుకుని", "feminine pronoun for the grandfather"),
    ("te-IN", 34, "నా తలపై చేయి వేసింది", "నా తలపై చేయి వేశాడు", "feminine verb for the grandfather"),
    ("kn-IN", 0, "ನನ್ನ ಅಜ್ಜಿಯ ಮನೆಗೆ", "ನನ್ನ ಅಜ್ಜನ ಮನೆಗೆ", "'grandfather' became 'grandmother'"),
    ("kn-IN", 31, "ಅವಳು ಇಷ್ಟು ವರ್ಷ ಕಾಯುತ್ತಿದ್ದಳು", "ಅವನು ಇಷ್ಟು ವರ್ಷ ಕಾಯುತ್ತಿದ್ದನು", "feminine pronoun/verb for the grandfather"),
    ("kn-IN", 31, "ಅವಳು ಬದುಕಿದ್ದಾಳೆಂದು", "ಅವನು ಬದುಕಿದ್ದಾನೆಂದು", "feminine pronoun/verb for the grandfather"),
    ("kn-IN", 34, "ಅವಳು ಗೋಡೆಯನ್ನು ಹಿಡಿದುಕೊಂಡು ಮೆಟ್ಟಿಲುಗಳನ್ನಿಳಿದಳು", "ಅವನು ಗೋಡೆಯನ್ನು ಹಿಡಿದುಕೊಂಡು ಮೆಟ್ಟಿಲುಗಳನ್ನಿಳಿದನು", "feminine pronoun/verb for the grandfather"),
    ("kn-IN", 34, "ಅವಳು ಮೊದಲಿನಂತೆ", "ಅವನು ಮೊದಲಿನಂತೆ", "feminine pronoun for the grandfather"),
    ("kn-IN", 34, "ನನ್ನ ತಲೆಯ ಮೇಲೆ ಕೈ ಇಟ್ಟಳು", "ನನ್ನ ತಲೆಯ ಮೇಲೆ ಕೈ ಇಟ್ಟನು", "feminine verb for the grandfather"),
    ("kn-IN", 37, "ನಾನು ನಕ್ಕಳು", "ನಾನು ನಕ್ಕೆ", "feminine verb with 'I'"),
    ("kn-IN", 37, "ನಾನು ಅತ್ತೆ", "ನಾನು ಅತ್ತೆನು", "'ಅತ್ತೆ' reads as 'mother-in-law'; 'ಅತ್ತೆನು' is 'I cried'"),
]
log = []
for lang, i, old, new, why in FIXES:
    s = d["langs"][lang]["fwd"][str(i)]
    assert s.count(old) == 1, (lang, i, old, s)
    d["langs"][lang]["fwd"][str(i)] = s.replace(old, new)
    log.append({"language": lang, "sentence": i, "before": old, "after": new, "reason": why})

VOICES = {"ta-IN": "gokul_ta_narration", "te-IN": "kavitha_te_narration", "kn-IN": "suchitra_kn_narration"}
out = {"translator": "sarvam-translate:v1", "corrections": log, "scripts": {}}
for lang, L in d["langs"].items():
    txt = " ".join(L["fwd"][str(i)].strip() for i in range(38))
    chunks = studio.chunk_text(txt)
    out["scripts"][lang] = {"speaker": VOICES[lang], "text": txt, "chars": len(txt), "chunks": chunks, "chunk_chars": [len(c) for c in chunks]}
    print(lang, len(txt), [len(c) for c in chunks])
(HERE / "scripts.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))
print("corrections", len(log))
