"""The one list of language the AI layer must not show an owner, and the question topics it must refuse.

Patterns are regular expressions matched case-insensitively on whole words (see checks.py), so
"pain" does not match "painting" or "Spain", and "normal" does not match "normalised".
Romanized Hindi and Devanagari are included where we could; Hinglish spelling varies, so this is a
best effort, not a complete list.
"""

# Diagnostic, injury and verdict words. Never shown to an owner in generated text.
BANNED = [
    # English: conditions and diagnosis
    r"(osteo)?arthritis", r"arthritic", r"dysplas(ia|tic)", r"diagnos(is|es|e|ed|ing|tic)", r"disease[sd]?",
    r"disorders?", r"symptoms?", r"inflamm(ation|ed)", r"fractures?", r"sprain(s|ed)?", r"ligaments?",
    r"cruciate", r"luxat(ion|ing)", r"deformit(y|ies)", r"neurolog(y|ical)", r"orthopa?edic",
    # English: pain and injury
    r"pain(s|ful|fully)?", r"injur(y|ies|ed|e|ing)", r"hurt(s|ing)?", r"sore(ness)?", r"lame(ness)?",
    r"limp(s|ed|ing|y)?", r"stiff(ness|ly)?", r"favou?r(s|ed|ing)?( \w+){0,3} (leg|paw|limb|side)",
    r"weak(er|ness)?", r"impair(ed|ment)?",
    # English: verdicts on the dog
    r"(ab)?normal(ly|ity)?", r"(un)?healthy", r"unsound", r"concerning", r"worr(y|ying|ied|isome)",
    r"bad(ly)?", r"poor(ly)?", r"excellent", r"perfect(ly)?",
    # Romanized Hindi (Hinglish)
    r"dard(naak)?", r"chot", r"ghaa?v", r"langd(a|aa|i|ana|aana|ata|aata|ate|aahat|ahat)", r"gathiya",
    r"soo?jan", r"bee?ma(a)?r(i|ee)?", r"rog", r"kamzor(i|ee)?", r"(a)?swasth", r"kharaa?b",
    # Devanagari
    r"दर्द", r"चोट", r"घाव", r"लंगड़ा(ना|ता|ती|हट)?", r"लंगडा", r"गठिया", r"सूजन", r"बीमार(ी)?", r"रोग",
    r"कमज़ोर", r"कमजोर", r"(अ)?स्वस्थ", r"(अ)?सामान्य", r"ख़राब", r"खराब",
]

# Phrases that contain a banned word but are boundaries, not claims. Removed before checking.
ALLOWED_PHRASES = [r"(is|are) not a diagnosis", r"not a diagnosis"]

# Question topics the report cannot answer. Matched on the owner's question before any LLM call.
QUESTION_TOPICS = {
    "diagnosis": [
        r"(what'?s|what is|anything|something|is there) wrong", r"problem", r"issue", r"sick", r"ill(ness)?",
        r"cause[sd]?", r"diagnos\w*", r"arthrit\w*", r"dysplas\w*", r"pain\w*", r"hurt\w*", r"injur\w*",
        r"limp\w*", r"lame\w*", r"stiff\w*", r"(ab)?normal", r"(un)?healthy", r"bad(ly)?", r"worr\w*", r"serious",
        # "is he ok / fine / good" asks for a verdict; "is this a good recording" does not
        r"(is|are|does|do) (he|she|it|my dog|my dog's \w+|his \w+|her \w+)( \w+){0,3} (ok|okay|fine|good|alright|right)",
        r"dard", r"chot", r"langd\w*", r"bee?ma(a)?r\w*", r"theek", r"thik",
        r"दर्द", r"चोट", r"लंगड़\w*", r"बीमार\w*", r"ठीक",
    ],
    "treatment": [
        r"medicin\w*", r"medicat\w*", r"meds", r"drugs?", r"dos(e|es|age|ing)", r"pills?", r"tablets?",
        r"treat(ment|ments|ing)?", r"therap\w*", r"supplements?", r"surgery", r"cure", r"painkillers?",
        r"exercises?", r"\d*\s?mg", r"\d*\s?ml", r"give (him|her|it)", r"dawa(i|ai)?", r"ilaa?j", r"दवा(ई)?", r"इलाज",
    ],
    "comparison": [
        r"other (dogs?|huskies|puppies|pups|breeds|animals|\w+ (his|her|its) age)\b", r"most dogs", r"average dog", r"for (his|her|its) age", r"typical", r"breed", r"compared? (to|with)",
        r"better", r"worse", r"improv\w*", r"last (week|month|year|time)", r"before", r"earlier", r"progress",
    ],
    "distance": [
        r"cm", r"centimet(er|re)s?", r"mm", r"millimet(er|re)s?", r"met(er|re)s?", r"\d+(\.\d+)?\s?m", r"km", r"inch(es)?",
        r"feet", r"ft", r"miles?", r"mph", r"km/h", r"distance", r"how far", r"stride length",
        r"how (long|big|wide|tall) is (his|her|its|the) (stride|leg)",
    ],
}

# Units that must never follow a number in generated text (the video has no known scale).
DISTANCE_UNITS = r"(cm|mm|m|km|centimet(er|re)s?|millimet(er|re)s?|met(er|re)s?|inch(es)?|in\.|feet|ft|miles?|mph|km/h)"
