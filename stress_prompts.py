"""Scripts used by stress_suite.py. Drafted for testing; not reviewed by native speakers of every language."""

VOICES = {
    "en-IN": "aparna_en_companion", "hi-IN": "mukul_hi_suspense", "bn-IN": "bimal_bn_suspense", "ta-IN": "gokul_ta_narration",
    "te-IN": "kavitha_te_narration", "gu-IN": "simran_hi_latenight", "kn-IN": "suchitra_kn_narration", "ml-IN": "simran_hi_latenight",
    "mr-IN": "mrunal_mr_narration", "pa-IN": "harpreet_pa_narration", "od-IN": "simran_hi_latenight",
}

_A = {  # <whisper> + [LAUGH]
    "en-IN": ("Shh... someone is standing behind the door.", "Oh, it was only the cat."),
    "hi-IN": ("श्श... दरवाज़े के पीछे कोई खड़ा है।", "अरे, ये तो बस बिल्ली थी।"),
    "bn-IN": ("শশ... দরজার পিছনে কেউ দাঁড়িয়ে আছে।", "আরে, এ তো শুধু বিড়াল ছিল।"),
    "ta-IN": ("ஷ்ஷ்... கதவுக்குப் பின்னால் யாரோ நிற்கிறார்கள்.", "அட, இது வெறும் பூனை தான்."),
    "te-IN": ("ష్... తలుపు వెనుక ఎవరో నిలబడి ఉన్నారు.", "అరే, ఇది పిల్లి మాత్రమే."),
    "gu-IN": ("શ્શ... દરવાજા પાછળ કોઈ ઊભું છે.", "અરે, આ તો ફક્ત બિલાડી હતી."),
    "kn-IN": ("ಶ್... ಬಾಗಿಲ ಹಿಂದೆ ಯಾರೋ ನಿಂತಿದ್ದಾರೆ.", "ಅಯ್ಯೋ, ಇದು ಬರೀ ಬೆಕ್ಕು."),
    "ml-IN": ("ശ്ശ്... വാതിലിനു പിന്നിൽ ആരോ നിൽക്കുന്നുണ്ട്.", "അയ്യോ, ഇത് വെറും പൂച്ചയായിരുന്നു."),
    "mr-IN": ("श्श... दाराच्या मागे कोणीतरी उभं आहे.", "अरे, ही तर फक्त मांजर होती."),
    "pa-IN": ("ਸ਼ਸ਼... ਦਰਵਾਜ਼ੇ ਦੇ ਪਿੱਛੇ ਕੋਈ ਖੜ੍ਹਾ ਹੈ।", "ਓਏ, ਇਹ ਤਾਂ ਸਿਰਫ਼ ਬਿੱਲੀ ਸੀ।"),
    "od-IN": ("ଶ୍ଶ... କବାଟ ପଛରେ କିଏ ଜଣେ ଠିଆ ହୋଇଛି।", "ଆରେ, ଏ ତ ଖାଲି ବିଲେଇ ଥିଲା।"),
}
_B = {  # <fear> + [SIGH]
    "en-IN": ("The door... it's open! I locked it myself!", "No, it was only the wind."),
    "hi-IN": ("दरवाज़ा... खुला है! मैंने खुद ताला लगाया था!", "नहीं, शायद हवा होगी।"),
    "bn-IN": ("দরজা... খোলা! আমি নিজে তালা দিয়েছিলাম!", "না, হয়তো হাওয়া ছিল।"),
    "ta-IN": ("கதவு... திறந்திருக்கு! நானே தான் பூட்டினேன்!", "இல்லை, காற்றாக இருக்கும்."),
    "te-IN": ("తలుపు... తెరిచి ఉంది! నేనే తాళం వేశాను!", "లేదు, గాలి అయి ఉంటుంది."),
    "gu-IN": ("દરવાજો... ખુલ્લો છે! મેં પોતે તાળું માર્યું હતું!", "ના, કદાચ પવન હશે."),
    "kn-IN": ("ಬಾಗಿಲು... ತೆರೆದಿದೆ! ನಾನೇ ಬೀಗ ಹಾಕಿದ್ದೆ!", "ಇಲ್ಲ, ಗಾಳಿ ಇರಬೇಕು."),
    "ml-IN": ("വാതിൽ... തുറന്നു കിടക്കുന്നു! ഞാൻ തന്നെയാണ് പൂട്ടിയത്!", "ഇല്ല, കാറ്റായിരിക്കും."),
    "mr-IN": ("दार... उघडं आहे! मी स्वतः कुलूप लावलं होतं!", "नाही, कदाचित वारा असेल."),
    "pa-IN": ("ਦਰਵਾਜ਼ਾ... ਖੁੱਲ੍ਹਾ ਹੈ! ਮੈਂ ਆਪ ਤਾਲਾ ਲਾਇਆ ਸੀ!", "ਨਹੀਂ, ਸ਼ਾਇਦ ਹਵਾ ਹੋਵੇਗੀ।"),
    "od-IN": ("କବାଟ... ଖୋଲା ଅଛି! ମୁଁ ନିଜେ ତାଲା ପକାଇଥିଲି!", "ନା, ବୋଧହୁଏ ପବନ ହୋଇଥିବ।"),
}
_EN_SHOUT = "Stop! Get back from the road! The truck is coming!"
_HI_SHOUT = "रुको! सड़क से पीछे हटो! ट्रक आ रहा है!"

TAG_TESTS = (
    [(l, "<whisper> + [LAUGH]", f"<whisper>{a} [LAUGH] {b}") for l, (a, b) in _A.items()]
    + [(l, "<fear> + [SIGH]", f"<fear>{a} [SIGH] {b}") for l, (a, b) in _B.items()]
    + [
        ("en-IN", "[CRY]", "Papa is gone... [CRY] I could not even say goodbye."),
        ("en-IN", "[COUGH]", "Doctor, I have not slept all night. [COUGH] Please give me some medicine."),
        ("en-IN", "<shout>", "<shout>" + _EN_SHOUT),
        ("en-IN", "<confused>", "<confused>Wait... wasn't this train supposed to leave yesterday? Then where is everyone going?"),
        ("en-IN", "<lust>", "<lust>Come closer... I have been waiting for you all evening."),
        ("hi-IN", "[CRY]", "पापा चले गए... [CRY] मैं आखिरी बार बात भी नहीं कर पाया।"),
        ("hi-IN", "[COUGH]", "डॉक्टर साहब, रात भर नींद नहीं आई। [COUGH] कृपया कोई दवा दे दीजिए।"),
        ("hi-IN", "<shout>", "<shout>" + _HI_SHOUT),
        ("hi-IN", "<confused>", "<confused>एक मिनट... ये ट्रेन तो कल जाने वाली थी ना? फिर ये सब कहाँ जा रहे हैं?"),
        ("hi-IN", "<lust>", "<lust>ज़रा पास आओ... पूरी शाम बस तुम्हारा ही इंतज़ार था।"),
        ("hi-IN", "<angry><shout> + [COUGH]", "<angry> <shout>तुमने मुझसे झूठ बोला! बार बार झूठ बोला! [COUGH] निकल जाओ यहाँ से!"),
        ("bn-IN", "<lust>", "<lust>আরও কাছে এসো... সারা সন্ধ্যা শুধু তোমার অপেক্ষায় ছিলাম।"),
        ("ta-IN", "[CRY]", "அப்பா போய்விட்டார்... [CRY] கடைசியாக ஒரு வார்த்தை கூட பேச முடியவில்லை."),
        ("te-IN", "[COUGH]", "డాక్టర్ గారు, రాత్రంతా నిద్ర పట్టలేదు. [COUGH] దయచేసి ఏదైనా మందు ఇవ్వండి."),
        ("gu-IN", "<confused>", "<confused>એક મિનિટ... આ ટ્રેન તો ગઈકાલે જવાની હતી ને? તો પછી આ બધા ક્યાં જાય છે?"),
        ("kn-IN", "<shout>", "<shout>ನಿಲ್ಲಿ! ರಸ್ತೆಯಿಂದ ಹಿಂದೆ ಸರಿಯಿರಿ! ಲಾರಿ ಬರುತ್ತಿದೆ!"),
        ("ml-IN", "[CRY]", "അച്ഛൻ പോയി... [CRY] അവസാനമായി ഒരു വാക്കുപോലും പറയാൻ കഴിഞ്ഞില്ല."),
        ("mr-IN", "[COUGH]", "डॉक्टर, रात्रभर झोप लागली नाही. [COUGH] कृपया काहीतरी औषध द्या."),
        ("pa-IN", "<shout>", "<shout>ਰੁਕੋ! ਸੜਕ ਤੋਂ ਪਿੱਛੇ ਹਟੋ! ਟਰੱਕ ਆ ਰਿਹਾ ਹੈ!"),
        ("od-IN", "<confused>", "<confused>ଗୋଟିଏ ମିନିଟ୍... ଏହି ଟ୍ରେନ୍ ତ କାଲି ଯିବାର ଥିଲା? ତେବେ ଏମାନେ କୁଆଡ଼େ ଯାଉଛନ୍ତି?"),
    ]
)

# Same words and voice with the tags removed.
CONTROLS = [
    ("s0_en_whisper", "en-IN", "s1_en_whisper_laugh", " ".join(_A["en-IN"])),
    ("s0_hi_whisper", "hi-IN", "s1_hi_whisper_laugh", " ".join(_A["hi-IN"])),
    ("s0_ta_whisper", "ta-IN", "s1_ta_whisper_laugh", " ".join(_A["ta-IN"])),
    ("s0_en_shout", "en-IN", "s1_en_shout", _EN_SHOUT),
    ("s0_hi_shout", "hi-IN", "s1_hi_shout", _HI_SHOUT),
]

STABILITY = [
    ("en_whisper_laugh", "en-IN", "aparna_en_companion", "<whisper> + [LAUGH]", "<whisper>You came back... I knew you would. [LAUGH] Come inside, quickly."),
    ("hi_fear", "hi-IN", "mukul_hi_suspense", "<fear>", "<fear>कौन है वहाँ? दरवाज़ा तो मैंने अंदर से बंद किया था!"),
    ("ta_sad_sigh", "ta-IN", "gokul_ta_narration", "<sad> + [SIGH]", "<sad>அம்மாவின் குரல் மெதுவாக நடுங்கியது. [SIGH] வீட்டுக்கு எப்போது வருவாய் கண்ணா?"),
    ("hi_shout_cough", "hi-IN", "mukul_hi_suspense", "<shout> + [COUGH]", "<shout>पीछे हटो! यहाँ बहुत धुआँ है! [COUGH] जल्दी बाहर निकलो!"),
]

MONOLOGUE = {"language_code": "en-IN", "speaker": "rustom_en_suspense", "text": (
    "It was raining the night I came back to my grandfather's house. The gate was open. The lamps were off. I stood there with my bag, listening to the water run down the old tin roof. "
    "Nobody had lived here for eleven years. That is what they told me at the station, and that is what I believed. "
    "<whisper>But there was a cup of tea on the table. It was still warm. I touched it twice, because I did not trust my own hand. "
    "Somewhere above me, a wooden floorboard moved. Then another one. Slowly, as if someone was trying very hard not to be heard. I held my breath and I counted to ten. "
    "<fear>And then the footsteps stopped, right above my head! I wanted to run. My legs would not listen to me. The stairs were dark, and the switch did not work, and I could hear someone breathing! "
    "I called out, but my voice came out so small that even I could hardly hear it. The door behind me closed on its own. I pulled the handle again and again, and it did not move! "
    "<angry>So I turned around. I was tired of being afraid. Who are you? This is my family's house! You have no right to be here! Come down and show me your face! "
    "I will not leave this place again, not tonight, not ever! Do you hear me? I have lost everything else, and I will not lose this house too! "
    "<sad>And a very old voice answered me from the dark. It said my name, the small name, the one that only he used. [SIGH] "
    "He had been waiting all these years, and nobody had told me that he was alive. I sat down on the wet floor, and I could not say a single word. "
    "Outside, the rain kept falling on the old tin roof. He came down the stairs one step at a time, holding the wall, and he put his hand on my head just like before. "
    "<happy>You are late, he said. Your tea is getting cold. And I laughed, and I cried, and I drank it all."
)}

CODEMIX = [
    {"pair": "p1", "title": "Hindi: Devanagari vs romanised Hinglish", "language_code": "hi-IN", "speaker": "simran_hi_latenight", "tag": "<happy> + [LAUGH]",
     "note": "Same words, only the script changes. Both are scored against the Devanagari text.", "variants": [
        {"key": "native", "label": "Devanagari", "text": "<happy>आज हम जीत गए! मुझे यकीन नहीं हो रहा! [LAUGH] चलो, सबको मिठाई खिलाते हैं।", "refs": ["आज हम जीत गए! मुझे यकीन नहीं हो रहा! चलो, सबको मिठाई खिलाते हैं।"]},
        {"key": "roman", "label": "Romanised", "text": "<happy>Aaj hum jeet gaye! Mujhe yakeen nahi ho raha! [LAUGH] Chalo, sabko mithai khilate hain.", "refs": ["आज हम जीत गए! मुझे यकीन नहीं हो रहा! चलो, सबको मिठाई खिलाते हैं।"]}]},
    {"pair": "p2", "title": "Hindi: pure Hindi vs heavy Hinglish", "language_code": "hi-IN", "speaker": "simran_hi_latenight", "tag": "<confused>",
     "note": "Similar meaning, different words. The mixed line is scored against both Latin and Devanagari spellings of the English words; the closer one counts.", "variants": [
        {"key": "native", "label": "Hindi only", "text": "<confused>मेरा खाता अचानक बंद क्यों हो गया? कल तक तो सब कुछ ठीक चल रहा था।", "refs": ["मेरा खाता अचानक बंद क्यों हो गया? कल तक तो सब कुछ ठीक चल रहा था।"]},
        {"key": "mixed", "label": "Code-mixed", "text": "<confused>यार, मेरा account suddenly block क्यों हो गया? कल तक तो app बिल्कुल smooth चल रहा था।",
         "refs": ["यार, मेरा account suddenly block क्यों हो गया? कल तक तो app बिल्कुल smooth चल रहा था।", "यार, मेरा अकाउंट सडनली ब्लॉक क्यों हो गया? कल तक तो ऐप बिल्कुल स्मूथ चल रहा था।"]}]},
    {"pair": "p3", "title": "Tamil: Tamil script vs romanised Tanglish", "language_code": "ta-IN", "speaker": "gokul_ta_narration", "tag": "<sad> + [SIGH]",
     "note": "Same words, only the script changes. Both are scored against the Tamil-script text.", "variants": [
        {"key": "native", "label": "Tamil script", "text": "<sad>நான் உன்னை ரொம்ப மிஸ் பண்றேன். [SIGH] நீ எப்போ வீட்டுக்கு வருவே?", "refs": ["நான் உன்னை ரொம்ப மிஸ் பண்றேன். நீ எப்போ வீட்டுக்கு வருவே?"]},
        {"key": "roman", "label": "Romanised", "text": "<sad>Naan unnai romba miss panren. [SIGH] Nee eppo veettukku varuve?", "refs": ["நான் உன்னை ரொம்ப மிஸ் பண்றேன். நீ எப்போ வீட்டுக்கு வருவே?"]}]},
    {"pair": "p4", "title": "Tamil: Tamil only vs code-mixed Tanglish", "language_code": "ta-IN", "speaker": "gokul_ta_narration", "tag": "<whisper> + [LAUGH]",
     "note": "Similar meaning, different words. The mixed line is scored against both Latin and Tamil spellings of the English words; the closer one counts.", "variants": [
        {"key": "native", "label": "Tamil only", "text": "<whisper>யாருக்கும் சொல்லாதே, இது நம்ம ரகசியம். [LAUGH] நாளைக்கு எல்லாருக்கும் தெரியும்.", "refs": ["யாருக்கும் சொல்லாதே, இது நம்ம ரகசியம். நாளைக்கு எல்லாருக்கும் தெரியும்."]},
        {"key": "mixed", "label": "Code-mixed", "text": "<whisper>யாருக்கும் சொல்லாதே, இது top secret project. [LAUGH] நாளைக்கு launch ஆனதும் எல்லாருக்கும் தெரியும்.",
         "refs": ["யாருக்கும் சொல்லாதே, இது top secret project. நாளைக்கு launch ஆனதும் எல்லாருக்கும் தெரியும்.", "யாருக்கும் சொல்லாதே, இது டாப் சீக்ரெட் ப்ராஜெக்ட். நாளைக்கு லான்ச் ஆனதும் எல்லாருக்கும் தெரியும்."]}]},
    {"pair": "p5", "title": "English (India): Indian names vs common English names", "language_code": "en-IN", "speaker": "aparna_en_companion", "tag": "[COUGH] <shout>",
     "note": "Same sentence and tags, only the names change. Name errors can come from the speech-to-text model as well as the voice.", "variants": [
        {"key": "names", "label": "Indian names", "text": "[COUGH] <shout>Venkatachalam! Call Lakshmi Narayanan in Tiruchirappalli and Visakhapatnam right now!", "refs": ["Venkatachalam! Call Lakshmi Narayanan in Tiruchirappalli and Visakhapatnam right now!"]},
        {"key": "control", "label": "Common English names", "text": "[COUGH] <shout>Robert! Call Linda Johnson in London and Manchester right now!", "refs": ["Robert! Call Linda Johnson in London and Manchester right now!"]}]},
]
