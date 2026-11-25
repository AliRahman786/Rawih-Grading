import re
import unicodedata
from typing import List, Optional, Set

# ==============================================================================
# SHARED DETERMINISTIC ARABIC NORMALIZER (1:1 PARITY WITH KOTLIN ArabicNormalizer.kt)
# ==============================================================================
# Strips Arabic diacritics/tashkeel (\u0617-\u061A, \u064B-\u065F, \u0670), tatweel (\u0640),
# and invisible zero-width formatting marks (\u200B-\u200F, \uFEFF)
STRICT_DIACRITICS_TATWEEL_PATTERN = re.compile(r"[\u0617-\u061A\u064B-\u065F\u0670\u0640\u200B-\u200F\uFEFF]")
STRICT_WHITESPACE_PATTERN = re.compile(r"\s+")
STRICT_IBN_TOKEN_PATTERN = re.compile(r"(^|[\s\-\(\[\{،؛:\.])ابن(?=[\s\-\)\]\}\.,؛:،]|$)")
STRICT_ARABIC_CHAR_MAP = str.maketrans({
    "\u0623": "\u0627",  # أ -> ا
    "\u0625": "\u0627",  # إ -> ا
    "\u0622": "\u0627",  # آ -> ا
    "\u0671": "\u0627",  # ٱ -> ا
    "\u0649": "\u064A",  # ى -> ي
    "\u0629": "\u0647",  # ة -> ه
    "\u06CC": "\u064A",  # ی (Persian/Urdu Yeh) -> ي
    "\u06A9": "\u0643",  # ک (Persian/Urdu Keheh) -> ك
})

_ARABIC_BOUNDARY_NON_LETTER = "[^ء-ي]"


def normalize_arabic(text: Optional[str]) -> str:
    """
    Canonical deterministic Arabic normalization shared identically across:
    - Python Backend (`backend/services/arabic_normalizer.py`, `backend/utils/arabic_normalizer.py`)
    - Offline ETL (`etl/ingest_to_neon.py`, `etl/debug_ingestion.py`)
    - Android Kotlin App (`com.example.util.ArabicNormalizer`)

    Rules (exact order):
    1. Strip all Arabic diacritics / tashkeel (\\u0617-\\u061A, \\u064B-\\u065F, \\u0670),
       tatweel (\\u0640), and zero-width markers (\\u200B-\\u200F, \\uFEFF).
    2. Unify Alef variants (أ, إ, آ, ٱ -> ا) and Persian/Urdu keyboard variants (ی -> ي, ک -> ك).
    3. Normalize Alef Maqsurah (ى -> ي) and Ta Marbuta (ة -> ه).
    4. Normalize standalone `ابن` -> `بن` so `عمر ابن الخطاب` and `عمر بن الخطاب` match identically.
    5. Collapse multiple whitespace characters into a single space and trim.
    """
    if not text:
        return ""
    stripped = STRICT_DIACRITICS_TATWEEL_PATTERN.sub("", text)
    unified = stripped.translate(STRICT_ARABIC_CHAR_MAP)
    collapsed = STRICT_WHITESPACE_PATTERN.sub(" ", unified).strip()
    ibn_unified = STRICT_IBN_TOKEN_PATTERN.sub(r"\1بن", collapsed)
    return STRICT_WHITESPACE_PATTERN.sub(" ", ibn_unified).strip()


def _escape_posix_regex(token: str) -> str:
    """Escapes regex metacharacters for both PostgreSQL POSIX (~) and Python re."""
    return re.sub(r"([\\.^$*+?{}\[\]|()])", r"\\\1", token)


def build_exact_narrator_regex(normalized_query: str) -> str:
    """
    Builds a strict exact-phrase word-boundary regex compatible with BOTH
    PostgreSQL POSIX regex (`~`) and Python `re.search()`:
      - Enforces non-Arabic-letter boundaries on both sides: `(^|[^ء-ي]) ... ([^ء-ي]|$)`
      - Matches both `بن` and `ابن` (`(ا)?بن`) so pre-indexed Neon rows containing `ابن`
        and newly indexed rows containing `بن` match identically without loose partial hits.
      - Never allows single-word partial matching (e.g. `عمر بن الخطاب` NEVER matches `عمر بن عبد العزيز`).
    """
    q = normalize_arabic(normalized_query)
    if not q:
        return ""
    tokens = [t for t in q.split(" ") if t]
    if not tokens:
        return ""
    token_patterns: List[str] = []
    total_tokens = len(tokens)
    for idx, tok in enumerate(tokens):
        if tok in ("بن", "ابن"):
            token_patterns.append("(ا)?بن")
        elif tok in ("ابو", "ابي", "ابا"):
            token_patterns.append("اب[ويا]")
        elif total_tokens >= 2 and idx == total_tokens - 1 and tok.startswith("ال") and len(tok) >= 5:
            token_patterns.append(f"(ال)?{_escape_posix_regex(tok[2:])}")
        else:
            token_patterns.append(_escape_posix_regex(tok))
    phrase_pattern = " +".join(token_patterns)
    return f"(^|{_ARABIC_BOUNDARY_NON_LETTER}){phrase_pattern}({_ARABIC_BOUNDARY_NON_LETTER}|$)"


def build_word_boundary_token_regex(token: str) -> str:
    """
    Builds an exact word-boundary regex for a single normalized Arabic token.
    Allows optional leading `ال` on long nisbah tokens when `ال` was stripped.
    """
    clean = normalize_arabic(token)
    if not clean:
        return ""
    if clean in ("بن", "ابن"):
        body = "(ا)?بن"
    elif clean in ("ابو", "ابي", "ابا"):
        body = "اب[ويا]"
    elif clean.startswith("ال") and len(clean) >= 5:
        body = f"(ال)?{_escape_posix_regex(clean[2:])}"
    else:
        body = _escape_posix_regex(clean)
    return f"(^|{_ARABIC_BOUNDARY_NON_LETTER}){body}({_ARABIC_BOUNDARY_NON_LETTER}|$)"


# Diacritics / tatweel chars stripped without collapsing Alef Maqsurah (ى) into Yeh (ي).
_TASHKEEL_ONLY_PATTERN = re.compile(r"[\u0617-\u061A\u064B-\u065F\u0670\u0640\u200B-\u200F\uFEFF]")
_RAW_ALEF_ONLY_MAP = str.maketrans({
    "\u0623": "\u0627",  # أ -> ا
    "\u0625": "\u0627",  # إ -> ا
    "\u0622": "\u0627",  # آ -> ا
    "\u0671": "\u0627",  # ٱ -> ا
    "\u0629": "\u0647",  # ة -> ه
    "\u06CC": "\u064A",  # ی -> ي
    "\u06A9": "\u0643",  # ک -> ك
})


def strip_diacritics_preserve_yeh(text: Optional[str]) -> str:
    """
    Strips tashkeel/tatweel and unifies Alef/Ta-Marbuta while STRICTLY PRESERVING the
    distinction between Alef Maqsurah (`ى`, U+0649 — e.g. preposition `على`) and dotted
    Arabic Yeh (`ي`, U+064A — e.g. narrator name `علي`).
    """
    if not text:
        return ""
    no_tashkeel = _TASHKEEL_ONLY_PATTERN.sub("", text)
    mapped = no_tashkeel.translate(_RAW_ALEF_ONLY_MAP)
    return STRICT_WHITESPACE_PATTERN.sub(" ", mapped).strip()


def build_raw_ali_disambiguation_regex(normalized_query: str) -> Optional[str]:
    """
    When a narrator query contains the token `علي` (e.g. searching 'ali' or 'علي' or
    'علي بن المديني'), normal Arabic folding (`ى -> ي`) causes the ubiquitous preposition
    `على` ("on/upon") to collide with `علي` ("Ali"), generating thousands of false positives.

    This returns a POSIX-compatible regex to evaluate against `strip_diacritics_preserve_yeh(text)`:
      - `علي` matches genuine dotted `علي` OR Egyptian dotless `على` ONLY when followed by `بن`/`ابن`
        (`(?:علي|على +(?:ا)?بن)`).
      - Standalone preposition `على` (e.g. `على شرط`, `على غيره`, `على ما`) is 100% rejected.
    Returns None if `normalized_query` does not contain the token `علي`.
    """
    q = normalize_arabic(normalized_query)
    if not q:
        return None
    tokens = [t for t in q.split(" ") if t]
    if "علي" not in tokens:
        return None

    token_patterns: List[str] = []
    total_tokens = len(tokens)
    for idx, tok in enumerate(tokens):
        if tok == "علي":
            # If next token is already بن/ابن, allow both علي and Egyptian على before بن
            if idx + 1 < total_tokens and tokens[idx + 1] in ("بن", "ابن"):
                token_patterns.append("عل[يى]")
            else:
                # Single-token or trailing `علي`: require dotted `علي`, or `على` immediately followed by `بن`/`ابن`
                token_patterns.append("(?:علي|على +(?:ا)?بن)")
        elif tok in ("بن", "ابن"):
            token_patterns.append("(?:ا)?بن")
        elif tok in ("ابو", "ابي", "ابا"):
            token_patterns.append("اب[ويا]")
        elif total_tokens >= 2 and idx == total_tokens - 1 and tok.startswith("ال") and len(tok) >= 5:
            stem = _escape_posix_regex(tok[2:]).replace("ي", "[يى]")
            token_patterns.append(f"(?:ال)?{stem}")
        else:
            token_patterns.append(_escape_posix_regex(tok).replace("ي", "[يى]"))

    phrase_pattern = " +".join(token_patterns)
    return f"(^|{_ARABIC_BOUNDARY_NON_LETTER}){phrase_pattern}({_ARABIC_BOUNDARY_NON_LETTER}|$)"


# ==============================================================================
# DETERMINISTIC ZERO-AI LATIN/ROMANIZED -> ARABIC HADITH NAME TRANSLITERATION
# ==============================================================================
_ARABIC_CHAR_RE = re.compile(r"[\u0600-\u06FF]")
_LATIN_PREFIX_RE = re.compile(
    r"^(?:al|el|ul|ar|as|ash|an|ad|at|az|ath|adh|al-)[\-\s']+",
    re.IGNORECASE,
)

# Classical Hadith narrator names, patronymics, kunyahs, and nisbahs (normalized Arabic form)
_RIJAL_LATIN_TO_ARABIC_LEXICON = {
    # Patronymics & Kunyah particles
    "ibn": "بن",
    "bin": "بن",
    "b": "بن",
    "bint": "بنت",
    "abu": "ابو",
    "abi": "ابي",
    "aba": "ابا",
    "abou": "ابو",
    "umm": "ام",
    "um": "ام",
    "abd": "عبد",
    "abdul": "عبد ال",
    "abdal": "عبد ال",
    "abdullah": "عبد الله",
    "abdallah": "عبد الله",
    "abdurrahman": "عبد الرحمن",
    "abdalrahman": "عبد الرحمن",
    "abdulrahman": "عبد الرحمن",
    "abdulaziz": "عبد العزيز",
    "abdalaziz": "عبد العزيز",
    "abdulmalik": "عبد الملك",
    "abdalmalik": "عبد الملك",
    "abdulwahhab": "عبد الوهاب",
    "abdulkarim": "عبد الكريم",
    "abdulrazzaq": "عبد الرزاق",
    "abdurrazzaq": "عبد الرزاق",
    "abdulhamid": "عبد الحميد",
    "abdulmajid": "عبد المجيد",
    "abdulwahid": "عبد الواحد",
    "abdulsalam": "عبد السلام",
    "allah": "الله",
    "rahman": "الرحمن",
    "rahim": "الرحيم",
    "aziz": "العزيز",
    "karim": "الكريم",
    "wahhab": "الوهاب",
    "razzaq": "الرزاق",
    "hamid": "الحميد",
    "majid": "المجيد",
    "wahid": "الواحد",
    "salam": "السلام",
    "qadir": "القادر",
    "latif": "اللطيف",
    "samad": "الصمد",
    "quddus": "القدوس",
    "ghafur": "الغفور",
    "ghaffar": "الغفار",
    "jabbar": "الجبار",
    "khaliq": "الخالق",
    # Frequent classical Rijal given names
    "muhammad": "محمد",
    "mohammad": "محمد",
    "mohammed": "محمد",
    "mohamed": "محمد",
    "ahmad": "احمد",
    "ahmed": "احمد",
    "mahmud": "محمود",
    "ibrahim": "ابراهيم",
    "ebrahim": "ابراهيم",
    "ismail": "اسماعيل",
    "ismaeel": "اسماعيل",
    "ishaq": "اسحاق",
    "ishaaq": "اسحاق",
    "yaqub": "يعقوب",
    "yusuf": "يوسف",
    "yousuf": "يوسف",
    "yunus": "يونس",
    "musa": "موسي",
    "mousa": "موسي",
    "isa": "عيسي",
    "eesa": "عيسي",
    "harun": "هارون",
    "dawud": "داود",
    "daud": "داود",
    "sulayman": "سليمان",
    "suleiman": "سليمان",
    "solaiman": "سليمان",
    "yahya": "يحيي",
    "zakariyya": "زكريا",
    "zakariya": "زكريا",
    "ayyub": "ايوب",
    "ayub": "ايوب",
    "nuh": "نوح",
    "adam": "ادم",
    "idris": "ادريس",
    "salih": "صالح",
    "saleh": "صالح",
    "saalih": "صالح",
    "shuayb": "شعيب",
    "shuaib": "شعيب",
    "hayyan": "حيان",
    "hayan": "حيان",
    "shammas": "شماس",
    "shamas": "شماس",
    "malik": "مالك",
    "maalik": "مالك",
    "anas": "انس",
    "ali": "علي",
    "aly": "علي",
    "umar": "عمر",
    "omar": "عمر",
    "uthman": "عثمان",
    "usman": "عثمان",
    "osman": "عثمان",
    "bakr": "بكر",
    "hasan": "حسن",
    "hassan": "حسان",
    "husayn": "حسين",
    "husain": "حسين",
    "hussain": "حسين",
    "hossein": "حسين",
    "said": "سعيد",
    "saeed": "سعيد",
    "sad": "سعد",
    "saad": "سعد",
    "zayd": "زيد",
    "zaid": "زيد",
    "ziyad": "زياد",
    "yazid": "يزيد",
    "amr": "عمرو",
    "amru": "عمرو",
    "amir": "عامر",
    "ammar": "عمار",
    "imran": "عمران",
    "sufyan": "سفيان",
    "shubah": "شعبه",
    "shuba": "شعبه",
    "hammad": "حماد",
    "hamad": "حماد",
    "hisham": "هشام",
    "hashim": "هاشم",
    "khalid": "خالد",
    "walid": "وليد",
    "qasim": "قاسم",
    "qays": "قيس",
    "urwah": "عروه",
    "urwa": "عروه",
    "nafi": "نافع",
    "qutaybah": "قتيبه",
    "qutaiba": "قتيبه",
    "waki": "وكيع",
    "wakee": "وكيع",
    "mansur": "منصور",
    "masud": "مسعود",
    "jabir": "جابر",
    "jafar": "جعفر",
    "jaafar": "جعفر",
    "talhah": "طلحه",
    "talha": "طلحه",
    "zubayr": "زبير",
    "zubair": "زبير",
    "bilal": "بلال",
    "salman": "سلمان",
    "salim": "سالم",
    "salama": "سلمه",
    "salamah": "سلمه",
    "hudhayfah": "حذيفه",
    "hudhaifa": "حذيفه",
    "muadh": "معاذ",
    "muawiyah": "معاويه",
    "ubadah": "عباده",
    "ubayy": "ابي",
    "ubayd": "عبيد",
    "ubaydullah": "عبيد الله",
    "thabit": "ثابت",
    "mujahid": "مجاهد",
    "ikrimah": "عكرمه",
    "ikrima": "عكرمه",
    "ata": "عطاء",
    "ataa": "عطاء",
    "tawus": "طاوس",
    "qatadah": "قتاده",
    "qatada": "قتاده",
    "masruq": "مسروق",
    "alqamah": "علقمه",
    "alqama": "علقمه",
    "aswad": "اسود",
    "layth": "ليث",
    "laith": "ليث",
    "mubarak": "مبارك",
    "mahdi": "مهدي",
    "habib": "حبيب",
    "hamzah": "حمزه",
    "hamza": "حمزه",
    "harith": "حارث",
    "harithah": "حارثه",
    "bishr": "بشر",
    "fudayl": "فضيل",
    "iyad": "عياض",
    "ayyash": "عياش",
    "aban": "ابان",
    "afwan": "عفوان",
    "affan": "عفان",
    "abbas": "عباس",
    "shihab": "شهاب",
    "dinar": "دينار",
    "uyaynah": "عيينه",
    "uyayna": "عيينه",
    "uyaina": "عيينه",
    "hakim": "حكيم",
    "hakam": "حكم",
    "hatim": "حاتم",
    "hibban": "حبان",
    "khuzaymah": "خزيمه",
    "main": "معين",
    "maeen": "معين",
    "hanbal": "حنبل",
    "idris": "ادريس",
    "hurayrah": "هريره",
    "huraira": "هريره",
    "darda": "درداء",
    "dharr": "ذر",
    "talib": "طالب",
    "khalaf": "خلف",
    "khaythamah": "خيثمه",
    "makhramah": "مخرمه",
    "rabiah": "ربيعه",
    "rabia": "ربيعه",
    "rabi": "ربيع",
    "marwan": "مروان",
    "maymun": "ميمون",
    "maymunah": "ميمونه",
    "aishah": "عائشه",
    "aisha": "عائشه",
    "hafsah": "حفصه",
    "hafsa": "حفصه",
    "fatimah": "فاطمه",
    "fatima": "فاطمه",
    "khadijah": "خديجه",
    "zaynab": "زينب",
    "asma": "اسماء",
    "safiyyah": "صفيه",
    "tamim": "تميم",
    "tariq": "طارق",
    "numan": "نعمان",
    "badr": "بدر",
    "bashir": "بشير",
    "bukayr": "بكير",
    "jarir": "جرير",
    "junayd": "جنيد",
    "hujr": "حجر",
    "hajar": "حجر",
    "hafs": "حفص",
    "hanzalah": "حنظله",
    "khallad": "خلاد",
    "rawah": "روح",
    "rawh": "روح",
    "zuhayr": "زهير",
    "zafar": "زفر",
    "simak": "سماك",
    "sinan": "سنان",
    "suhayl": "سهيل",
    "sharif": "شريف",
    "sharik": "شريك",
    "shaddad": "شداد",
    "sadaqah": "صدقه",
    "safwan": "صفوان",
    "damrah": "ضمره",
    "dahhak": "ضحاك",
    "asim": "عاصم",
    "atabah": "عتبه",
    "utbah": "عتبه",
    "uthaymin": "عثيمين",
    "adi": "عدي",
    "isamm": "عصام",
    "isam": "عصام",
    "atiyyah": "عطيه",
    "uqbah": "عقبه",
    "ghalib": "غالب",
    "faraj": "فرج",
    "fadl": "فضل",
    "qabisah": "قبيصه",
    "kathir": "كثير",
    "kamil": "كامل",
    "makhul": "مكحول",
    "maamar": "معمر",
    "mamar": "معمر",
    "mughirah": "مغيره",
    "muammal": "مؤمل",
    "miskin": "مسكين",
    "misar": "مسعر",
    "musa": "موسي",
    "musab": "مصعب",
    "mutarrif": "مطرف",
    "muhammad": "محمد",
    "nadhr": "نضر",
    "nadr": "نضر",
    "nufayl": "نفيل",
    "hashim": "هاشم",
    "hilal": "هلال",
    "wahb": "وهب",
    "wahib": "وهيب",
    "wuhayb": "وهيب",
    "yaser": "ياسر",
    "yasir": "ياسر",
    "yaala": "يعلي",
    "yala": "يعلي",
    # Common Nisbahs & Titles (without leading ال; handled automatically when al- prefix present)
    "samarkandi": "سمرقندي",
    "samarqandi": "سمرقندي",
    "bukhari": "بخاري",
    "muslim": "مسلم",
    "tirmidhi": "ترمذي",
    "nasai": "نسائي",
    "zuhri": "زهري",
    "thawri": "ثوري",
    "amash": "اعمش",
    "shabi": "شعبي",
    "nakhai": "نخعي",
    "awzai": "اوزاعي",
    "qattan": "قطان",
    "madini": "مديني",
    "madani": "مدني",
    "makki": "مكي",
    "kufi": "كوفي",
    "basri": "بصري",
    "shami": "شامي",
    "misri": "مصري",
    "baghdadi": "بغدادي",
    "khurasani": "خراساني",
    "nisaburi": "نيسابوري",
    "marwazi": "مروزي",
    "razi": "رازي",
    "tabari": "طبري",
    "qurtubi": "قرطبي",
    "baghawi": "بغوي",
    "hakim": "حاكم",
    "bayhaqi": "بيهقي",
    "daraqutni": "دارقطني",
    "dhahabi": "ذهبي",
    "mizzi": "مزي",
    "asqalani": "عسقلاني",
    "shafii": "شافعي",
    "ashari": "اشعري",
    "asbahi": "اصبحي",
    "ansari": "انصاري",
    "qurashi": "قرشي",
    "tamimi": "تميمي",
    "taymi": "تيمي",
    "hilali": "هلالي",
    "hamdani": "همداني",
    "azdi": "ازدي",
    "kindi": "كندي",
    "thuqafi": "ثقفي",
    "thaqafi": "ثقفي",
    "fazari": "فزاري",
    "ghifari": "غفاري",
    "juhani": "جهني",
    "muzani": "مزني",
    "sulami": "سلمي",
    "daws": "دوسي",
    "dawsi": "دوسي",
    "khuzai": "خزاعي",
    "sakhtiyani": "سختياني",
    "wasiti": "واسطي",
    "jazari": "جزري",
    "himsi": "حمصي",
    "dimashqi": "دمشقي",
    "yamani": "يماني",
    "sanani": "صنعاني",
    "andalusi": "اندلسي",
    "balkhi": "بلخي",
    "tustari": "تستري",
    "jurjani": "جرجاني",
    "harawi": "هروي",
    "asbahani": "اصبهاني",
    "isfahani": "اصفهاني",
    "shirazi": "شيرازي",
    "sijistani": "سجستاني",
    "qazwini": "قزويني",
    "harrani": "حراني",
    "raqqi": "رقي",
    "mawsili": "موصلي",
    "siddiq": "صديق",
    "faruq": "فاروق",
    "zuraah": "زرعه",
    "zurah": "زرعه",
}

_PHONETIC_DIGRAPHS = (
    ("sh", "ش"),
    ("th", "ث"),
    ("dh", "ذ"),
    ("kh", "خ"),
    ("gh", "غ"),
    ("ch", "ش"),
    ("ph", "ف"),
    ("aa", "ا"),
    ("ee", "ي"),
    ("oo", "و"),
    ("ou", "و"),
    ("ay", "ي"),
    ("ai", "ي"),
    ("aw", "و"),
    ("iy", "ي"),
    ("uw", "و"),
)

_PHONETIC_SINGLE = {
    "a": "ا",
    "b": "ب",
    "c": "ك",
    "d": "د",
    "e": "ي",
    "f": "ف",
    "g": "ج",
    "h": "ه",
    "i": "ي",
    "j": "ج",
    "k": "ك",
    "l": "ل",
    "m": "م",
    "n": "ن",
    "o": "و",
    "p": "ب",
    "q": "ق",
    "r": "ر",
    "s": "س",
    "t": "ت",
    "u": "و",
    "v": "ف",
    "w": "و",
    "x": "كس",
    "y": "ي",
    "z": "ز",
}


def has_arabic_script(text: Optional[str]) -> bool:
    """Returns True if the text contains any Arabic Unicode characters."""
    if not text:
        return False
    return bool(_ARABIC_CHAR_RE.search(text))


def _strip_latin_diacritics(text: str) -> str:
    """
    Deterministically strips academic transliteration diacritics (e.g. Ṣāliḥ -> salih,
    Ḥayyān -> hayyan, Muḥammad -> muhammad, Abū -> abu) without altering ASCII letters.
    """
    nfkd = unicodedata.normalize("NFKD", text)
    no_marks = "".join(ch for ch in nfkd if not unicodedata.combining(ch))
    # Remove Arabic ayn/hamza transliteration symbols (ʿ, ʾ, ‘, ’, ', `)
    cleaned = re.sub(r"[\u02BF\u02BE\u2018\u2019'`ʼʻ]", "", no_marks)
    return cleaned.lower()


def _phonetic_latin_token_to_arabic(token: str) -> str:
    """
    Deterministic phonetic fallback for Romanized Arabic words not in the classical
    Rijal lexicon. Collapses doubled consonants (Arabic shaddah is stripped in normalized
    text) and omits internal short vowels (a/e/i/o/u) except at word boundaries or
    when written as long digraphs (aa/ee/oo).
    """
    if not token:
        return ""
    # Collapse doubled consonants (e.g., shammas -> shamas, hayyan -> hayan)
    collapsed = re.sub(r"([bcdfghjklmnpqrstvwxyz])\1+", r"\1", token)
    out: List[str] = []
    i = 0
    n = len(collapsed)
    while i < n:
        matched_digraph = False
        if i + 2 <= n:
            pair = collapsed[i : i + 2]
            for dg, ar in _PHONETIC_DIGRAPHS:
                if pair == dg:
                    out.append(ar)
                    i += 2
                    matched_digraph = True
                    break
        if matched_digraph:
            continue

        ch = collapsed[i]
        # Short vowels in the middle of an Arabic word are usually diacritics (harakat),
        # except leading 'a'/'i'/'u' (alef) or trailing 'a' (ه/ا) / 'i' (ي) / 'u' (و)
        if ch in ("a", "e", "i", "o", "u"):
            if i == 0:
                out.append("ا")
            elif i == n - 1:
                if ch in ("i", "e"):
                    out.append("ي")
                elif ch in ("u", "o"):
                    out.append("و")
                elif ch == "a":
                    out.append("ه")
            # Skip internal single short vowels so 'salih' -> 'سلح', 'malik' -> 'ملك'
            i += 1
            continue

        mapped = _PHONETIC_SINGLE.get(ch)
        if mapped:
            out.append(mapped)
        i += 1

    return "".join(out)


def transliterate_latin_to_arabic(text: Optional[str]) -> str:
    """
    100% deterministic, zero-AI converter from English/academic Romanized Hadith narrator
    names (e.g. 'Ṣāliḥ ibn Ḥayyān', 'Ibrahim ibn Shammas Abu Ishaq al-Samarkandi') into
    normalized Arabic matching Neon PostgreSQL `heading_norm` / `body_norm`.
    """
    if not text:
        return ""

    ascii_lower = _strip_latin_diacritics(text)
    # Keep hyphens inside al-X tokens; replace other punctuation with spaces
    ascii_lower = re.sub(r"[^a-z0-9\-\s]", " ", ascii_lower)
    raw_parts = [p.strip("-") for p in ascii_lower.split() if p.strip("-")]

    arabic_tokens: List[str] = []
    i = 0
    while i < len(raw_parts):
        part = raw_parts[i]

        # Handle two-word compound forms like "abd allah" / "abd al rahman"
        if part == "abd" and i + 1 < len(raw_parts):
            nxt = raw_parts[i + 1]
            nxt_stripped = _LATIN_PREFIX_RE.sub("", nxt)
            compound = f"abd{nxt_stripped}"
            if compound in _RIJAL_LATIN_TO_ARABIC_LEXICON:
                arabic_tokens.append(_RIJAL_LATIN_TO_ARABIC_LEXICON[compound])
                i += 2
                continue
            if nxt in ("al", "el", "ul") and i + 2 < len(raw_parts):
                nxt2 = raw_parts[i + 2]
                compound2 = f"abdal{nxt2}"
                if compound2 in _RIJAL_LATIN_TO_ARABIC_LEXICON:
                    arabic_tokens.append(_RIJAL_LATIN_TO_ARABIC_LEXICON[compound2])
                    i += 3
                    continue

        # Handle standalone definite article ("al bukhari" -> "البخاري")
        if part in ("al", "el", "ul") and i + 1 < len(raw_parts):
            stem = raw_parts[i + 1]
            ar_stem = _RIJAL_LATIN_TO_ARABIC_LEXICON.get(stem) or _phonetic_latin_token_to_arabic(stem)
            if ar_stem:
                arabic_tokens.append(ar_stem if ar_stem.startswith("ال") else f"ال{ar_stem}")
            i += 2
            continue

        # Handle hyphenated definite article ("al-samarkandi" -> "السمرقندي")
        has_al_prefix = False
        stem = part
        if "-" in part:
            prefix, rest = part.split("-", 1)
            if prefix in ("al", "el", "ul", "ar", "as", "ash", "an", "ad", "at", "az", "ath", "adh") and rest:
                has_al_prefix = True
                stem = rest.replace("-", "")
            else:
                stem = part.replace("-", "")

        # Direct lexicon hit
        if stem in _RIJAL_LATIN_TO_ARABIC_LEXICON:
            mapped = _RIJAL_LATIN_TO_ARABIC_LEXICON[stem]
            if has_al_prefix and not mapped.startswith("ال"):
                mapped = f"ال{mapped}"
            arabic_tokens.append(mapped)
        elif part.replace("-", "") in _RIJAL_LATIN_TO_ARABIC_LEXICON:
            arabic_tokens.append(_RIJAL_LATIN_TO_ARABIC_LEXICON[part.replace("-", "")])
        elif stem.isdigit():
            arabic_tokens.append(stem)
        else:
            ar_stem = _phonetic_latin_token_to_arabic(stem)
            if ar_stem:
                if has_al_prefix and not ar_stem.startswith("ال"):
                    ar_stem = f"ال{ar_stem}"
                arabic_tokens.append(ar_stem)

        i += 1

    return normalize_arabic(" ".join(arabic_tokens))


# ==============================================================================
# UNICODE REGEX DEFINITIONS FOR ARABIC SCRIPT NORMALIZATION
# ==============================================================================

# 1. Tashkeel / Harakat (diacritics) & Quranic annotations:
# 1. Tashkeel / Harakat (pure vowel marks, shaddah, sukun, tanwin, tatweel):
# \u064B: Fathatan, \u064C: Dammatan, \u064D: Kasratan
# \u064E: Fatha, \u064F: Damma, \u0650: Kasra
# \u0651: Shaddah, \u0652: Sukun, \u0670: Superscript Alef (Dagger Alif), \u0640: Tatweel (Kashida)
# Quranic stop marks: \u0610-\u061A, \u06D6-\u06ED
HARAKAT_PATTERN = re.compile(
    r"[\u0610-\u061A\u064B-\u0652\u0670\u06D6-\u06ED\u0640]"
)

# Diacritics including decomposing marks
DIACRITICS_PATTERN = re.compile(
    r"[\u0610-\u061A\u064B-\u065F\u0670\u06D6-\u06ED\u0640]"
)

# 2. Punctuation (both Western and Arabic):
# Western: ! " # $ % & ' ( ) * + , - . / : ; < = > ? @ [ \ ] ^ _ ` { | } ~
# Arabic: \u060C (Arabic comma), \u061B (Arabic semicolon), \u061F (Arabic question mark),
# \u06D4 (Arabic full stop), brackets, quotes (« », “ ”, ‘ ’)
PUNCTUATION_PATTERN = re.compile(
    r"[\!\"\#\$\%\&\'\(\)\*\+\,\-\.\/\:\;\<\=\>\?\@\[\\\]\^\_\`\{\|\}\~"
    r"\u060C\u061B\u061F\u06D4\u00AB\u00BB\u201C\u201D\u2018\u2019\u2022\u2013\u2014]"
)

# 3. Transliteration diacritics mapping for Latin script search
# Converts academic transliteration letters (e.g. ḥ, ṣ, ḍ, ṭ, ẓ, ā, ī, ū) to ASCII
LATIN_TRANSLIT_MAP = {
    'ā': 'a', 'á': 'a', 'à': 'a', 'â': 'a',
    'ī': 'i', 'í': 'i', 'î': 'i',
    'ū': 'u', 'ú': 'u', 'û': 'u',
    'ḥ': 'h', 'h': 'h',
    'ṣ': 's', 's': 's', 'š': 'sh',
    'ḍ': 'd', 'd': 'd',
    'ṭ': 't', 't': 't',
    'ẓ': 'z', 'z': 'z',
    'ṯ': 'th',
    'ḏ': 'dh',
    'ġ': 'gh',
    '‘': '', '’': '', "'": '', '`': '',
}

# 4. Persian / Urdu / Eastern Arabic script letter variants mapping to Standard Arabic:
# ک (U+06A9 Persian Keheh) -> ك (U+0643 Arabic Kaf)
# گ (U+06AF Persian Gaf) -> ك / ج
# ی (U+06CC Persian/Urdu Yeh) -> ي (U+064A Arabic Yeh)
# ے (U+06D2 Urdu Yeh Barree) -> ي
# ه / ہ (U+06C1 Urdu Gol Heh) -> ه (U+0647 Arabic Heh)
# ة (Ta Marbutah) -> ه (in search queries to match both pronounced and paused forms)
# ى (Alif Maqsura U+0649) -> ي (U+064A)
EASTERN_ARABIC_MAP = {
    '\u06A9': '\u0643',  # Persian Keheh -> Arabic Kaf
    '\u06AF': '\u0643',  # Persian Gaf -> Arabic Kaf
    '\u06CC': '\u064A',  # Farsi Yeh -> Arabic Yeh
    '\u06D2': '\u064A',  # Urdu Yeh Barree -> Arabic Yeh
    '\u06C1': '\u0647',  # Urdu Heh Goal -> Arabic Heh
    '\u06BE': '\u0647',  # Do-chashmi heh -> Arabic Heh
    '\u0649': '\u064A',  # Alif Maqsura -> Yeh (e.g. موسى -> موسي, يحيى -> يحيي)
    '\u0629': '\u0647',  # Ta Marbutah -> Ha (e.g. عروة -> عروه, فاطمة -> فاطمه)
}

# 5. Alef and Hamza variants mapping:
# أ (U+0623 Alef with Hamza above) -> ا (U+0627 Bare Alef)
# إ (U+0625 Alef with Hamza below) -> ا
# آ (U+0622 Alef with Madda above) -> ا
# ٱ (U+0671 Alef Wasla) -> ا
# ء (U+0621 Isolated Hamza) -> preserved or mapped
# ئ (U+0626 Yeh with Hamza) -> ي
# ؤ (U+0624 Waw with Hamza) -> و
ALEF_HAMZA_MAP = {
    '\u0622': '\u0627',  # آ -> ا
    '\u0623': '\u0627',  # أ -> ا
    '\u0625': '\u0627',  # إ -> ا
    '\u0671': '\u0627',  # ٱ -> ا
    '\u0626': '\u064A',  # ئ -> ي
    '\u0624': '\u0648',  # ؤ -> و
}


class ArabicTextNormalizer:
    """
    Dedicated Arabic & Hadith Transliteration Text Normalizer.
    
    CRITICAL SCHOLARLY INTEGRITY PRINCIPLES:
    1. Two-Representation Architecture:
       - The original scholarly Arabic text (with authentic tashkeel, exact orthography,
         manuscript variations) is ALWAYS preserved verbatim in `canonical_name_arabic`
         and `page_text_arabic`.
       - A separate normalized representation is stored in `normalized_search_name` and
         `searchable_text` exclusively for fast, high-recall indexing and search matching.
    2. Identity Preservation:
       - Normalization strips orthographic noise (tashkeel, tatweel, alef hamzas) WITHOUT
         merging distinct historical narrators (e.g., 'حسان' and 'حسين' are never collapsed;
         'مالك بن أنس' and 'أنس بن مالك' retain their distinct token identities).
    """

    @classmethod
    def strip_diacritics(cls, text: str) -> str:
        """
        Removes all Arabic Harakat/Tashkeel (Fatha, Damma, Kasra, Tanwin, Sukun, Shaddah, Dagger Alif)
        and Tatweel (Kashida) while preserving base consonant letters (including Hamza carriers like أ, إ, ؤ, ئ).
        """
        if not text:
            return ""
        # Work directly on NFC to preserve composite Hamza characters (أ, إ, ؤ, ئ)
        nfc_text = unicodedata.normalize("NFC", text)
        return HARAKAT_PATTERN.sub("", nfc_text)

    @classmethod
    def normalize_alef_and_hamza(cls, text: str) -> str:
        """
        Unifies all Alef variations (أ, إ, آ, ٱ) into a bare Alef (ا),
        and normalizes Waw/Yeh Hamza chairs (ؤ -> و, ئ -> ي).
        """
        if not text:
            return ""
        chars = [ALEF_HAMZA_MAP.get(c, c) for c in text]
        return "".join(chars)

    @classmethod
    def normalize_persian_and_letter_variants(cls, text: str) -> str:
        """
        Normalizes regional letter variants (Farsi/Urdu Yeh and Keheh) and unifies
        Alif Maqsura (ى -> ي) and Ta Marbutah (ة -> ه) for consistent search matching.
        """
        if not text:
            return ""
        chars = [EASTERN_ARABIC_MAP.get(c, c) for c in text]
        return "".join(chars)

    @classmethod
    def clean_whitespace_and_punctuation(cls, text: str) -> str:
        """
        Removes Arabic and Latin punctuation, expands common separator symbols,
        and collapses multiple whitespaces into a single space.
        """
        if not text:
            return ""
        # Replace punctuation with single space
        cleaned = PUNCTUATION_PATTERN.sub(" ", text)
        # Collapse multiple spaces and trim
        return re.sub(r"\s+", " ", cleaned).strip()

    @classmethod
    def normalize_arabic(cls, text: str) -> str:
        """
        Full Arabic normalization pipeline for index creation and search queries:
        1. Strips all diacritics (Harakat) and Tatweel.
        2. Normalizes Alef variations (أ, إ, آ, ٱ -> ا).
        3. Normalizes Alif Maqsura (ى -> ي).
        4. Normalizes Ta Marbutah (ة -> ه).
        5. Normalizes Persian / Urdu letter variants (ک -> ك, ی -> ي).
        6. Cleans punctuation and normalizes whitespace.
        """
        if not text:
            return ""

        step1 = cls.strip_diacritics(text)
        step2 = cls.normalize_alef_and_hamza(step1)
        step3 = cls.normalize_persian_and_letter_variants(step2)
        step4 = cls.clean_whitespace_and_punctuation(step3)
        return step4

    @classmethod
    def normalize_transliteration(cls, text: str) -> str:
        """
        Normalizes academic English / Roman Urdu transliterations:
        - Replaces accented letters: ā, ī, ū, ḥ, ṣ, ḍ, ṭ, ẓ -> a, i, u, h, s, d, t, z.
        - Removes apostrophes/glottal stops: 'ayn (ع) and hamza (ء) markers (' or ‘ or ’).
        - Unifies 'bin' and 'ibn' -> 'ibn' for consistent patronymic matching (e.g. 'Muhammad bin Ismail' -> 'muhammad ibn ismail').
        - Unifies common Roman Urdu / English spelling variations:
          - 'mohammed' / 'mohamad' / 'mohammad' -> 'muhammad'
          - 'uthman' / 'usman' -> 'uthman'
          - 'ali' / 'aly' -> 'ali'
          - 'abu' / 'abou' -> 'abu'
        - Collapses whitespace and lowercases.
        """
        if not text:
            return ""

        lowered = text.lower()
        chars = [LATIN_TRANSLIT_MAP.get(c, c) for c in lowered]
        joined = "".join(chars)
        # Remove any remaining non-alphanumeric punctuation
        cleaned = re.sub(r"[^a-z0-9\s]", " ", joined)
        tokens = cleaned.split()

        # Normalize patronymics and common phonetics
        normalized_tokens = []
        for t in tokens:
            if t in ("bin", "ibn", "b"):
                normalized_tokens.append("ibn")
            elif t in ("mohammed", "mohamad", "mohammad", "mohamed"):
                normalized_tokens.append("muhammad")
            elif t in ("usman", "osman"):
                normalized_tokens.append("uthman")
            elif t in ("ismail", "ismaeel", "esmail"):
                normalized_tokens.append("ismail")
            elif t in ("abou", "abo"):
                normalized_tokens.append("abu")
            elif t in ("zuhri", "al-zuhri", "alzuhri", "zohri"):
                normalized_tokens.append("zuhri")
            else:
                normalized_tokens.append(t)

        return " ".join(normalized_tokens)

    @classmethod
    def generate_search_tokens(cls, query: str) -> List[str]:
        """
        Generates individual searchable tokens from a user query, handling both Arabic
        and English/transliterated input.
        """
        if not query:
            return []

        # Check if query contains Arabic characters
        has_arabic = bool(re.search(r"[\u0600-\u06FF]", query))

        if has_arabic:
            normalized = cls.normalize_arabic(query)
        else:
            normalized = cls.normalize_transliteration(query)

        tokens = [t for t in normalized.split(" ") if len(t) > 0]
        return tokens
