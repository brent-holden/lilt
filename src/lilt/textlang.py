"""Tell which language a transcript is in, from its letters and common words.

Parakeet writes each language in its own spelling but doesn't say which
language it heard. Among its 25 European languages, the characteristic
letters (ł, ã, ř, ı…) and the most common short words identify a phrase
reliably. A letter or word listed under several languages counts for less.
"""

from __future__ import annotations

import re
import unicodedata
from collections import Counter
from functools import cache

# Letters that mark a language. Shared letters are weighted down automatically.
_LETTERS = {
    "bg": "ъщ",
    "cs": "řůěčšžťďň",
    "da": "æøå",
    "de": "ßäöü",
    "el": "αβγδεζηθικλμνξοπρστυφχψωάέήίόύώ",
    "en": "",
    "es": "ñ¿¡áéíóú",
    "et": "õäöüšž",
    "fi": "äö",
    "fr": "çœàâèéêëîïôùûÿ",
    "hr": "čćđšž",
    "hu": "őűáéíóöúü",
    "it": "àèéìòù",
    "lt": "ąčęėįšųūž",
    "lv": "āčēģīķļņšūž",
    "mt": "ċġħżàèìòù",
    "nl": "ĳ",
    "pl": "ąćęłńóśźż",
    "pt": "ãõçáâàéêíóôú",
    "ro": "ăâîșțşţ",
    "ru": "ыэёъщ",
    "sk": "äčďĺľňôŕšťýž",
    "sl": "čšž",
    "sv": "åäö",
    "uk": "іїєґщ",
}

# The commonest short words of each language.
_WORDS = {
    "bg": "и в не на аз че той с това как но а ти ние вие те тя така го всички ми "
    "мен по от за ще съм е са да когато само се тази този тези къде защо сега "
    "има няма беше искам",
    "cs": "a v je se na to že s z do jak ale co mi já ty on ona my po tak za od o "
    "jsem jsi není ve by si mám velmi tě",
    "da": "og i er det at en et jeg du han hun vi de ikke på med for til af som "
    "men har var den min mig dig så meget også hvad nu her nej kom",
    "de": "der die das und ist ich du nicht ein eine zu mit auf für den dem es sie "
    "wir ihr mein dich mich auch aber noch wie im sich sind war wenn nur",
    "el": "και το η ο να είναι δεν θα με σε για που τα την του της μου σου εγώ "
    "εσύ αλλά πολύ αυτό ένα μια στο στη",
    "en": "the and is are you i to of a in that it my me we not but this with for "
    "was be have do what your on so all don't i'm it's love know",
    "es": "el la los las de que y en un una es no por con para se mi me te lo su "
    "pero más como yo tú muy esta este está son del al también porque cuando "
    "quiero eres tengo hay sí",
    "et": "ja on ei see ma mina sa sina ta tema me te nad et aga kui nii olen oli "
    "ka koos ainult mis väga kas siis nüüd",
    "fi": "ja on ei se minä sinä hän me te he että mutta kun niin tämä tuo olen "
    "olet oli myös kanssa vain mitä kuin jos nyt hyvin paljon",
    "fr": "le la les de des et est un une je tu il elle nous vous que qui pas ne "
    "dans pour sur avec mais mon ma ce c'est j'ai au du très suis moi toi plus",
    "hr": "i u je se na to da s za od ali što mi ja ti on ona po tako sam si nije "
    "kao bi ima jako ovo ova ne kad",
    "hu": "a az és hogy nem egy is van de én te ő mi ti ők ez azt meg már csak még "
    "nagyon vagy volt mint ha minden el",
    "it": "il lo la le gli di che e è un una non per con mi ti si ma sono come più "
    "questo questa del della al nel io tu anche perché quando mio mia ho",
    "lt": "ir yra su į iš ant aš tu jis ji mes jūs jie bet kaip kad tas ta ne nėra "
    "ar labai taip man tau kai šis ši",
    "lv": "un ir ar uz no par es tu viņš viņa mēs jūs viņi bet kā ka tas tā nav "
    "vai ļoti arī man tev kad šo šī",
    "mt": "il u ta li fil għal ma minn jien int hu hi aħna intom huma imma kif dan "
    "din mhux iva le ħafna ukoll tiegħi għandi",
    "nl": "de het een en is ik je niet van dat die op met voor zijn maar ook wat er "
    "mijn we jij hij zij naar als nog wel ben heb deze dit om",
    "pl": "i w nie na się to że z do jest a jak ale co mi ja ty on ona my po tak za "
    "od o czy już mnie jestem bardzo tę ten ta",
    "pt": "o a os as de que e é um uma não em com para por eu você meu minha mas "
    "mais muito se do da dos das no na isso esta está são também ele ela tudo "
    "te sim",
    "ro": "și în de la cu pe nu este e o un că să eu tu el ea noi mai dar ce din "
    "pentru sunt am ai mă te se foarte",
    "ru": "и в не на я что он с это как но а ты мы вы они она так его все мне меня "
    "по из у за же бы был есть да нет когда только",
    "sk": "a v je sa na to že s z do ako ale čo mi ja ty on ona my po tak za od o "
    "som si nie vo by mám veľmi aj už len",
    "sl": "in v je se na to da s za od ampak kaj mi jaz ti on ona po tako sem si ni "
    "kot bi ima zelo ta ne ko tudi",
    "sv": "och i är det att en ett jag du han hon vi de inte på med för till av som "
    "men har var den min mig dig så mycket också vad nu här nej kom",
    "uk": "і й в у не на я що він з це як але а ти ми ви вони вона так його всі "
    "мені мене по із за же би був є ні коли тільки",
}

# Word endings that mark a language (Bulgarian's articles, mostly).
_ENDINGS = {
    "bg": ("ите", "ът", "ята", "ото"),
    "ru": ("ться", "ого", "ый", "ий"),
    "uk": ("ться", "ого", "ий", "ії"),
}

_LETTER_WEIGHT = 3.0
_ENDING_WEIGHT = 1.5
_WORD_WEIGHT = 2.0
_MAX_PER_LETTER = 3  # a long run of one letter shouldn't drown everything else
_TOKEN = re.compile(r"[^\W\d_]+(?:['’][^\W\d_]+)*")


@cache
def _tables(
    candidates: frozenset[str],
) -> tuple[dict[str, dict[str, float]], dict[str, dict[str, float]]]:
    """Per-language letter and word weights, shared items weighted down."""
    langs = sorted(candidates)
    letter_counts = Counter(ch for lang in langs for ch in set(_LETTERS[lang]))
    word_counts = Counter(w for lang in langs for w in set(_WORDS[lang].split()))
    letters = {
        lang: {ch: _LETTER_WEIGHT / letter_counts[ch] for ch in set(_LETTERS[lang])}
        for lang in langs
    }
    words = {
        lang: {w: _WORD_WEIGHT / word_counts[w] for w in set(_WORDS[lang].split())}
        for lang in langs
    }
    return letters, words


def _script(text: str) -> str:
    """'cyrillic', 'greek' or 'latin', by majority of letters."""
    counts = Counter()
    for ch in text:
        if ch.isalpha():
            name = unicodedata.name(ch, "")
            counts[name.split(" ", 1)[0]] += 1
    if not counts:
        return ""
    return counts.most_common(1)[0][0].lower()


_SCRIPT_LANGUAGES = {
    "cyrillic": frozenset({"bg", "ru", "uk"}),
    "greek": frozenset({"el"}),
}


def detect(
    text: str, candidates: frozenset[str] | None = None
) -> tuple[str, float, dict[str, float]]:
    """(language, probability, {language: probability}) for `text`.

    Returns ("", 0.0, {}) when nothing in the text points anywhere.
    """
    pool = (
        frozenset(_WORDS)
        if candidates is None
        else frozenset(candidates & _WORDS.keys())
    )
    script = _script(text)
    if script in _SCRIPT_LANGUAGES:
        pool &= _SCRIPT_LANGUAGES[script]
    elif script == "latin":
        pool -= {"bg", "el", "ru", "uk"}
    if not pool:
        return "", 0.0, {}

    lowered = text.lower()
    letters, words = _tables(pool)
    char_counts = Counter(ch for ch in lowered if ch.isalpha())
    tokens = [t.replace("’", "'") for t in _TOKEN.findall(lowered)]

    scores = {}
    for lang in pool:
        score = sum(
            weight * min(char_counts[ch], _MAX_PER_LETTER)
            for ch, weight in letters[lang].items()
            if ch in char_counts
        )
        score += sum(words[lang].get(token, 0.0) for token in tokens)
        score += sum(
            _ENDING_WEIGHT
            for token in tokens
            if len(token) > 3 and token.endswith(_ENDINGS.get(lang, ()))
        )
        if score > 0:
            scores[lang] = score
    if not scores:
        # A single-script pool (Greek) needs no evidence beyond the script.
        if len(pool) == 1 and script in _SCRIPT_LANGUAGES:
            (only,) = pool
            return only, 1.0, {only: 1.0}
        return "", 0.0, {}

    total = sum(scores.values())
    ranked = sorted(scores.items(), key=lambda item: -item[1])
    probabilities = {lang: score / total for lang, score in ranked}
    best = ranked[0][0]
    return best, probabilities[best], probabilities
