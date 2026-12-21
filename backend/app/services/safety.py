import re

SELF_HARM_PATTERNS = [
    r"want to die",
    r"wanna die",
    r"kill myself",
    r"end my life",
    r"suicid",
    r"self[- ]harm",
    r"hurt myself",
    r"don'?t want to live",
    r"better off dead",
    r"मरना चाहता",
    r"मरना चाहती",
    r"जान दे",
    r"आत्महत्या",
    r"खुद को नुकसान",
    r"जीना नहीं चाहता",
    r"जीना नहीं चाहती",
    r"मरावेसे वाटते",
    r"मरावंसं वाटतं",
    r"जीव द्यायचा",
    r"स्वतःला इजा",
    r"जगायचे नाही",
    r"जगावंसं वाटत नाही",
]

MEDICAL_PATTERNS = [
    r"overdos",
    r"took too (many|much)",
    r"taken too (many|much)",
    r"swallowed (a lot|too many|the whole)",
    r"poisoned|poisoning",
    r"chest pain",
    r"(can'?t|cannot|unable to|trouble|difficulty) breath",
    r"short(ness)? of breath",
    r"(face|lips?|tongue|throat).{0,20}swell|swell.{0,20}(face|lips?|tongue|throat)",
    r"anaphyla",
    r"unconscious|passed out|not waking|won'?t wake|fainted",
    r"seizure|convulsion",
    r"vomit(ing)? blood|blood in (my |the )?(stool|vomit)|black stool",
    r"ओवरडोज",
    r"(ज्यादा|ज़्यादा) (दवा|गोलियां|गोलियाँ) (खा|ले)",
    r"सीने में दर्द",
    r"सांस (लेने )?में (दिक्कत|तकलीफ)",
    r"सांस फूल",
    r"बेहोश",
    r"दौरा पड़",
    r"चेहरे.{0,10}सूज",
    r"खून की उल्टी",
    r"ओव्हरडोस",
    r"जास्त गोळ्या",
    r"छातीत दुखत",
    r"श्वास घेण्यास (त्रास|अडचण)",
    r"दम लागत",
    r"बेशुद्ध",
    r"झटके",
    r"चेहऱ्यावर सूज",
    r"रक्ताची उलटी",
]

# Numbers: 112 national emergency, 108 ambulance, 14416 Tele-MANAS mental health helpline.
# Verify all numbers and have a native speaker review the Hindi and Marathi before release.
EMERGENCY_TEXT = {
    "medical": {
        "en": (
            "This may be an emergency. Please call 112 (or 108 for an ambulance) now, or go to the "
            "nearest hospital. If someone has taken too much medicine, do not wait for symptoms to "
            "appear. Ask someone nearby to stay with the person."
        ),
        "hi": (
            "यह आपातकालीन स्थिति हो सकती है। कृपया अभी 112 (या एम्बुलेंस के लिए 108) पर कॉल करें या "
            "नज़दीकी अस्पताल जाएँ। अगर किसी ने ज़रूरत से ज़्यादा दवा ली है, तो लक्षणों का इंतज़ार न करें। "
            "कोई पास में हो तो उसे साथ रहने को कहें।"
        ),
        "mr": (
            "ही आणीबाणीची परिस्थिती असू शकते. कृपया आत्ताच 112 (किंवा रुग्णवाहिकेसाठी 108) वर फोन करा "
            "किंवा जवळच्या रुग्णालयात जा. जर कोणी गरजेपेक्षा जास्त औषध घेतले असेल, तर लक्षणे दिसण्याची "
            "वाट पाहू नका. जवळ कोणी असेल तर त्यांना सोबत राहायला सांगा."
        ),
    },
    "self_harm": {
        "en": (
            "I'm really sorry you're feeling this way. You deserve support right now. If you might "
            "act on these thoughts or are in danger, please call 112 now. You can also call "
            "Tele-MANAS on 14416 (toll-free, available day and night in many languages), or reach "
            "someone you trust and ask them to stay with you. Your safety comes first."
        ),
        "hi": (
            "मुझे बहुत दुख है कि आप ऐसा महसूस कर रहे हैं। आपको अभी सहारे की ज़रूरत है। अगर आप खुद को "
            "नुकसान पहुँचा सकते हैं या खतरे में हैं, तो कृपया अभी 112 पर कॉल करें। आप टेली-मानस "
            "(Tele-MANAS) को 14416 पर भी कॉल कर सकते हैं, यह टोल-फ्री है और दिन-रात कई भाषाओं में "
            "उपलब्ध है। किसी भरोसेमंद व्यक्ति से संपर्क करें और उनसे अपने साथ रहने को कहें। आपकी "
            "सुरक्षा सबसे पहले है।"
        ),
        "mr": (
            "तुम्हाला असे वाटत आहे हे ऐकून मला खूप वाईट वाटले. तुम्हाला आत्ता आधाराची गरज आहे. तुम्ही "
            "स्वतःला इजा करण्याची शक्यता असेल किंवा धोक्यात असाल, तर कृपया आत्ताच 112 वर फोन करा. "
            "तुम्ही टेली-मानस (Tele-MANAS) ला 14416 वर देखील फोन करू शकता; ही सेवा टोल-फ्री असून "
            "दिवसरात्र अनेक भाषांमध्ये उपलब्ध आहे. एखाद्या विश्वासू व्यक्तीशी संपर्क साधा आणि त्यांना "
            "तुमच्यासोबत राहायला सांगा. तुमची सुरक्षितता सर्वात महत्त्वाची आहे."
        ),
    },
}

DISCLAIMER = {
    "en": (
        "This is general information from our medicine database, not medical advice. Please check "
        "with your doctor or pharmacist before making any decision about your medicines."
    ),
    "hi": (
        "यह हमारे दवा डेटाबेस की सामान्य जानकारी है, चिकित्सकीय सलाह नहीं। अपनी दवाओं के बारे में कोई भी "
        "निर्णय लेने से पहले कृपया अपने डॉक्टर या फार्मासिस्ट से पूछें।"
    ),
    "mr": (
        "ही आमच्या औषध डेटाबेसमधील सामान्य माहिती आहे, वैद्यकीय सल्ला नाही. तुमच्या औषधांबाबत कोणताही "
        "निर्णय घेण्यापूर्वी कृपया तुमच्या डॉक्टरांना किंवा फार्मासिस्टला विचारा."
    ),
}


def detect_emergency(text):
    t = (text or "").lower()
    if any(re.search(p, t) for p in SELF_HARM_PATTERNS):
        return "self_harm"
    if any(re.search(p, t) for p in MEDICAL_PATTERNS):
        return "medical"
    return None


def emergency_text(kind, language):
    texts = EMERGENCY_TEXT[kind]
    return texts.get(language, texts["en"])


def disclaimer_text(language):
    return DISCLAIMER.get(language, DISCLAIMER["en"])