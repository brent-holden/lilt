"""Languages Lilt can detect and translate between.

Codes are Whisper's (mostly ISO 639-1). Each maps to the language token used
by the NLLB-200 translation models (FLORES-200 code) and, where it has one,
by M2M-100. Whisper languages without an NLLB code (Latin, Hawaiian, ...)
can still be detected and transcribed, just not translated.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Language:
    code: str
    english: str
    native: str
    nllb: str
    m2m: str | None

    @property
    def display(self) -> str:
        if self.native == self.english:
            return self.english
        return f"{self.native} ({self.english})"


_M2M_CODES = (
    "af am ar ast az ba be bg bn br bs ca ceb cs cy da de el en es et fa ff fi "
    "fr fy ga gd gl gu ha he hi hr ht hu hy id ig ilo is it ja jv ka kk km kn ko "
    "lb lg ln lo lt lv mg mk ml mn mr ms my ne nl no ns oc or pa pl ps pt ro ru "
    "sd si sk sl so sq sr ss su sv sw ta th tl tn tr uk ur uz vi wo xh yi yo zh zu"
)
_M2M = set(_M2M_CODES.split())

# (Whisper code, English name, native name, NLLB code)
_TABLE = (
    ("af", "Afrikaans", "Afrikaans", "afr_Latn"),
    ("am", "Amharic", "አማርኛ", "amh_Ethi"),
    ("ar", "Arabic", "العربية", "arb_Arab"),
    ("as", "Assamese", "অসমীয়া", "asm_Beng"),
    ("az", "Azerbaijani", "Azərbaycan", "azj_Latn"),
    ("ba", "Bashkir", "Башҡорт", "bak_Cyrl"),
    ("be", "Belarusian", "Беларуская", "bel_Cyrl"),
    ("bg", "Bulgarian", "Български", "bul_Cyrl"),
    ("bn", "Bengali", "বাংলা", "ben_Beng"),
    ("bo", "Tibetan", "བོད་ཡིག", "bod_Tibt"),
    ("bs", "Bosnian", "Bosanski", "bos_Latn"),
    ("ca", "Catalan", "Català", "cat_Latn"),
    ("cs", "Czech", "Čeština", "ces_Latn"),
    ("cy", "Welsh", "Cymraeg", "cym_Latn"),
    ("da", "Danish", "Dansk", "dan_Latn"),
    ("de", "German", "Deutsch", "deu_Latn"),
    ("el", "Greek", "Ελληνικά", "ell_Grek"),
    ("en", "English", "English", "eng_Latn"),
    ("es", "Spanish", "Español", "spa_Latn"),
    ("et", "Estonian", "Eesti", "est_Latn"),
    ("eu", "Basque", "Euskara", "eus_Latn"),
    ("fa", "Persian", "فارسی", "pes_Arab"),
    ("fi", "Finnish", "Suomi", "fin_Latn"),
    ("fo", "Faroese", "Føroyskt", "fao_Latn"),
    ("fr", "French", "Français", "fra_Latn"),
    ("gl", "Galician", "Galego", "glg_Latn"),
    ("gu", "Gujarati", "ગુજરાતી", "guj_Gujr"),
    ("ha", "Hausa", "Hausa", "hau_Latn"),
    ("he", "Hebrew", "עברית", "heb_Hebr"),
    ("hi", "Hindi", "हिन्दी", "hin_Deva"),
    ("hr", "Croatian", "Hrvatski", "hrv_Latn"),
    ("ht", "Haitian Creole", "Kreyòl ayisyen", "hat_Latn"),
    ("hu", "Hungarian", "Magyar", "hun_Latn"),
    ("hy", "Armenian", "Հայերեն", "hye_Armn"),
    ("id", "Indonesian", "Bahasa Indonesia", "ind_Latn"),
    ("is", "Icelandic", "Íslenska", "isl_Latn"),
    ("it", "Italian", "Italiano", "ita_Latn"),
    ("ja", "Japanese", "日本語", "jpn_Jpan"),
    ("jw", "Javanese", "Basa Jawa", "jav_Latn"),
    ("ka", "Georgian", "ქართული", "kat_Geor"),
    ("kk", "Kazakh", "Қазақ", "kaz_Cyrl"),
    ("km", "Khmer", "ខ្មែរ", "khm_Khmr"),
    ("kn", "Kannada", "ಕನ್ನಡ", "kan_Knda"),
    ("ko", "Korean", "한국어", "kor_Hang"),
    ("lb", "Luxembourgish", "Lëtzebuergesch", "ltz_Latn"),
    ("ln", "Lingala", "Lingála", "lin_Latn"),
    ("lo", "Lao", "ລາວ", "lao_Laoo"),
    ("lt", "Lithuanian", "Lietuvių", "lit_Latn"),
    ("lv", "Latvian", "Latviešu", "lvs_Latn"),
    ("mg", "Malagasy", "Malagasy", "plt_Latn"),
    ("mi", "Maori", "Te Reo Māori", "mri_Latn"),
    ("mk", "Macedonian", "Македонски", "mkd_Cyrl"),
    ("ml", "Malayalam", "മലയാളം", "mal_Mlym"),
    ("mn", "Mongolian", "Монгол", "khk_Cyrl"),
    ("mr", "Marathi", "मराठी", "mar_Deva"),
    ("ms", "Malay", "Bahasa Melayu", "zsm_Latn"),
    ("mt", "Maltese", "Malti", "mlt_Latn"),
    ("my", "Burmese", "မြန်မာ", "mya_Mymr"),
    ("ne", "Nepali", "नेपाली", "npi_Deva"),
    ("nl", "Dutch", "Nederlands", "nld_Latn"),
    ("nn", "Norwegian Nynorsk", "Nynorsk", "nno_Latn"),
    ("no", "Norwegian", "Norsk", "nob_Latn"),
    ("oc", "Occitan", "Occitan", "oci_Latn"),
    ("pa", "Punjabi", "ਪੰਜਾਬੀ", "pan_Guru"),
    ("pl", "Polish", "Polski", "pol_Latn"),
    ("ps", "Pashto", "پښتو", "pbt_Arab"),
    ("pt", "Portuguese", "Português", "por_Latn"),
    ("ro", "Romanian", "Română", "ron_Latn"),
    ("ru", "Russian", "Русский", "rus_Cyrl"),
    ("sa", "Sanskrit", "संस्कृतम्", "san_Deva"),
    ("sd", "Sindhi", "سنڌي", "snd_Arab"),
    ("si", "Sinhala", "සිංහල", "sin_Sinh"),
    ("sk", "Slovak", "Slovenčina", "slk_Latn"),
    ("sl", "Slovenian", "Slovenščina", "slv_Latn"),
    ("sn", "Shona", "chiShona", "sna_Latn"),
    ("so", "Somali", "Soomaali", "som_Latn"),
    ("sq", "Albanian", "Shqip", "als_Latn"),
    ("sr", "Serbian", "Српски", "srp_Cyrl"),
    ("su", "Sundanese", "Basa Sunda", "sun_Latn"),
    ("sv", "Swedish", "Svenska", "swe_Latn"),
    ("sw", "Swahili", "Kiswahili", "swh_Latn"),
    ("ta", "Tamil", "தமிழ்", "tam_Taml"),
    ("te", "Telugu", "తెలుగు", "tel_Telu"),
    ("tg", "Tajik", "Тоҷикӣ", "tgk_Cyrl"),
    ("th", "Thai", "ไทย", "tha_Thai"),
    ("tk", "Turkmen", "Türkmen", "tuk_Latn"),
    ("tl", "Tagalog", "Tagalog", "tgl_Latn"),
    ("tr", "Turkish", "Türkçe", "tur_Latn"),
    ("tt", "Tatar", "Татар", "tat_Cyrl"),
    ("uk", "Ukrainian", "Українська", "ukr_Cyrl"),
    ("ur", "Urdu", "اردو", "urd_Arab"),
    ("uz", "Uzbek", "Oʻzbek", "uzn_Latn"),
    ("vi", "Vietnamese", "Tiếng Việt", "vie_Latn"),
    ("yi", "Yiddish", "ייִדיש", "ydd_Hebr"),
    ("yo", "Yoruba", "Yorùbá", "yor_Latn"),
    ("yue", "Cantonese", "粵語", "yue_Hant"),
    ("zh", "Chinese", "中文", "zho_Hans"),
)

# Whisper says "jw" for Javanese; M2M-100 says "jv".
_M2M_ALIASES = {"jw": "jv"}

LANGUAGES: dict[str, Language] = {}
for _code, _english, _native, _nllb in _TABLE:
    _m2m = _M2M_ALIASES.get(_code, _code)
    LANGUAGES[_code] = Language(
        _code, _english, _native, _nllb, _m2m if _m2m in _M2M else None
    )

DEFAULT_TARGET = "en"
AUTO = "auto"  # "Translate from": detect the spoken language phrase by phrase

# Target choices, alphabetical by English name.
TARGETS: list[Language] = sorted(LANGUAGES.values(), key=lambda lang: lang.english)


def language(code: str) -> Language | None:
    return LANGUAGES.get(code)


# Whisper can detect these, but no translation model covers them.
_DETECT_ONLY = {"br": "Breton", "haw": "Hawaiian", "la": "Latin"}


def name(code: str) -> str:
    """English name for a detected language code (falls back to the code)."""
    lang = LANGUAGES.get(code)
    if lang:
        return lang.english
    return _DETECT_ONLY.get(code, code.upper())
