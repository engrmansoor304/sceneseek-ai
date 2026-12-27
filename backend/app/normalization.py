"""Offline, bounded grammar for isolated referring expressions. No dataset access."""
from __future__ import annotations

import unicodedata
from dataclasses import dataclass

VERSION = "local-grammar-2"
LANGUAGES = ("en", "ur", "ur-Latn")

# Each entry lists complete phrase alternatives. Match on token boundaries only.
NOUNS = {
    "cup": ("cup", "کپ", "cup"),
    "book": ("book", "کتاب", "kitab|kitaab"),
    "bottle": ("bottle", "بوتل", "botal|bottle"),
    "pen": ("pen", "قلم", "qalam|pen"),
    "bag": ("bag", "بیگ", "bag"),
    "chair": ("chair", "کرسی", "kursi"),
    "table": ("table", "میز", "mez|table"),
    "laptop": ("laptop", "لیپ ٹاپ", "laptop|lap top"),
    "keyboard": ("keyboard", "کی بورڈ", "keyboard|key board"),
    "computer screen": ("computer screen", "کمپیوٹر کی سکرین|کمپیوٹر اسکرین", "computer ki screen|computer screen"),
    "screen": ("screen", "سکرین|اسکرین", "screen"),
    "bicycle": ("bicycle", "سائیکل", "cycle|bicycle"),
    "notebook": ("notebook|note book", "نوٹ بک|نوٹبک", "notebook|note book"),
    "vase": ("vase|flower vase", "گلدان|گل دان", "guldaan|guldan|gul daan|vase"),
    "apple": ("apple", "سیب", "seb|saib|seeb|apple"),
    "lemon": ("lemon", "لیموں|لیمو", "lemon|lemoon|limoo|leemoo|limun|leemu|lemoo"),
    "banana": ("banana", "کیلا", "kela|kaila|banana"),
    "spoon": ("spoon", "چمچ|چمچہ", "chamach|chammach|chamcha|spoon"),
    "plate": ("plate", "پلیٹ", "plate|plait"),
    "bowl": ("bowl", "پیالہ", "pyala|piyala|bowl"),
    "pencil": ("pencil", "پنسل", "pencil|pensil"),
    "box": ("box", "ڈبہ", "dabba|daba|box"),
    "ball": ("ball", "گیند", "gaind|gend|ball"),
    "wall clock": ("wall clock", "دیوار گھڑی|دیوار کی گھڑی", "wall clock|deewar ki ghari"),
    "phone": ("phone", "فون", "phone|fone"),
    "mobile phone": ("mobile phone|cell phone", "موبائل فون", "mobile phone|mobile fone"),
    "lamp": ("lamp", "لیمپ", "lamp"),
    "flower": ("flower", "پھول", "phool|phul|flower"),
}
COLORS = {
    "red": ("red", "سرخ|لال", "surkh|laal|lal"),
    "blue": ("blue", "نیلا|نیلی|نیلے", "neela|neeli|neelay|neele|nila|nili"),
    "green": ("green", "سبز|ہرا|ہری|ہرے", "sabz|hara|hari|haray|hare"),
    "black": ("black", "کالا|کالی|کالے|سیاہ", "kala|kaala|kali|kaali|kalay|kaale|siyah"),
    "white": ("white", "سفید", "safed|safaid|sufaid"),
    "yellow": ("yellow", "پیلا|پیلی|پیلے|زرد", "peela|peeli|peele|peelay|pila|pili|pilay|zard"),
    "brown": ("brown", "بھورا|بھوری|بھورے", "bhoora|bhura|bhoori|bhuri|bhooray|bhure"),
    "pink": ("pink", "گلابی", "gulabi|gulaabi"),
    "purple": ("purple", "جامنی", "jamni|jaamni"),
    "gray": ("gray|grey", "سرمئی", "surmai|sarmai"),
}
SIZES = {
    "small": ("small|little", "چھوٹا|چھوٹی|چھوٹے", "chota|chhota|choti|chhoti|chotay|chote"),
    "large": ("large|big", "بڑا|بڑی|بڑے", "bara|bada|bari|badi|baray|bare"),
}
MATERIALS = {
    "wooden": ("wooden", "لکڑی کا|لکڑی کی|لکڑی کے", "lakri ka|lakri ki|lakri ke"),
    "plastic": ("plastic", "پلاسٹک کا|پلاسٹک کی|پلاسٹک کے", "plastic ka|plastic ki|plastic ke"),
    "metal": ("metal", "دھات کا|دھات کی|دھات کے", "dhaat ka|dhaat ki|dhaat ke"),
}
POSITIONS = {
    "left_of": ("left of|to the left of|on the left of", "کے بائیں|کی بائیں",
                "ke baen|ke baayein|ke bayein|ke bayen|ke baayen|ke baein|ke baien"),
    "right_of": ("right of|to the right of|on the right of", "کے دائیں|کی دائیں",
                 "ke daen|ke daayein|ke dayein|ke dayen|ke daayen|ke daein|ke daien"),
    "above": ("above", "کے اوپر", "ke upar|ke oopar|ke oper"),
    "below": ("below|under|underneath", "کے نیچے", "ke neeche|ke niche|ke neechay|ke neche"),
    "near": ("near|close to|near to", "کے قریب|کے پاس", "ke qareeb|ke kareeb|ke paas|ke qareb|ke karib"),
}
COMMANDS = ("show me|locate|select|highlight|detect|find|show|point out|identify",
            "تلاش کریں|تلاش کرو|دکھائیں|دکھاؤ|ڈھونڈو|ڈھونڈیں",
            "dhoondo|dhundo|dhundho|dhoondho|dhoondein|dikhao|dikhaao|dikhayein|"
            "talash karo|talaash karo|talash karein|talaash karein")
AMOUNTS = {
    1: ("one", "ایک", "aik|ek"),
    2: ("two", "دو", "do"),
    3: ("three", "تین", "teen|tin"),
    4: ("four", "چار", "chaar|char"),
    5: ("five", "پانچ", "paanch|panch"),
}
PLURALS = {
    "book": ("کتابیں|کتابوں", "kitabein|kitaabein|kitaben|kitabon"),
    "bottle": ("بوتلیں|بوتلوں", "botlein|botalain|botlon"),
    "chair": ("کرسیاں|کرسیوں", "kursiyan|kursian"),
    "banana": ("کیلے|کیلوں", "kele|kelay"),
    "box": ("ڈبے|ڈبوں", "dabbay|dabbe"),
    "bowl": ("پیالے|پیالوں", "pyalay|piyale"),
    "notebook": ("نوٹ بکس|نوٹ بکیں", "notebooks|notebookein"),
    "plate": ("پلیٹیں", "plates"),
}


def _variants(table: dict, index: int) -> dict:
    return {form: key for key, entries in table.items() for form in entries[index].split("|")}


_ATTRIBUTES = (SIZES, COLORS, MATERIALS)
_SCRIPT_VARIANTS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩كي", "01234567890123456789کی")
_OBLIQUE_SINGULAR = ((), ("کیلے", "ڈبے", "پیالے"), ("kele", "kelay", "dabbe", "dabbay", "pyalay", "piyale"))
_QUESTIONS = {
    "unknown_object": "Which object do you mean? Please use a supported object name.",
    "unsupported_modifier": "Which supported size, color or material describes the object?",
    "invalid_grammar": "Please name a target and, if needed, one relation and its reference.",
    "ambiguous": "Please specify a single interpretation or split the request.",
    "quantity": "Please specify a single count from one to five with a matching noun.",
    "language": "Please choose en, ur or ur-Latn.",
    "invalid_text": "Please enter a short expression without control characters.",
}


class _Unresolved(Exception):
    def __init__(self, reason: str, status: str = "unsupported", code: str = "invalid_grammar"):
        self.reason = reason
        self.status = status
        self.code = code


def _plural(noun: str) -> str:
    return noun + ("es" if noun.endswith("x") else "s")


@dataclass(frozen=True)
class _Phrase:
    noun: str
    attributes: tuple[str, ...]
    quantity: int | None
    plural: bool

    def fields(self) -> dict:
        return {"noun": self.noun, "attributes": list(self.attributes),
                "quantity": self.quantity, "plural": self.plural}

    def english(self) -> str:
        amount = AMOUNTS[self.quantity][0] if self.quantity else None
        noun = _plural(self.noun) if self.plural else self.noun
        return " ".join(part for part in (amount, *self.attributes, noun) if part)


def _match(words: list[str], start: int, forms: dict) -> tuple[str | None, int]:
    """Longest bounded token match. Never drop an unmatched token."""
    for n in range(min(4, len(words) - start), 0, -1):
        phrase = " ".join(words[start:start + n])
        if phrase in forms:
            return forms[phrase], n
    return None, 0


def _noun_phrase(words: list[str], index: int, *, oblique: bool = False) -> _Phrase:
    article = None
    if index == 0 and words[:1] in (["the"], ["a"], ["an"]):
        article = words[0]
        words = words[1:]
    if not words:
        raise _Unresolved("missing object", "clarify")
    numbers = _variants(AMOUNTS, index)
    numbers.update({str(n): n for n in AMOUNTS})
    counts = sum(w in numbers or w.isdecimal() for w in words)
    if counts > 1:
        raise _Unresolved("multiple quantities", "clarify", "quantity")
    quantity = numbers.get(words[0])
    if counts and (not quantity or article in ("a", "an")):
        raise _Unresolved("unsupported or misplaced quantity", code="quantity")
    if quantity is not None:
        words = words[1:]

    attrs = {}
    kinds = [_variants(table, index) for table in _ATTRIBUTES]
    while words:
        for category, forms in enumerate(kinds):
            attribute, length = _match(words, 0, forms)
            if attribute:
                if category in attrs:
                    raise _Unresolved("repeated or competing attributes", "clarify", "ambiguous")
                attrs[category] = attribute
                words = words[length:]
                break
        else:
            break
    if not words:
        raise _Unresolved("missing object after attributes or count", "clarify")

    nouns = _variants(NOUNS, index)
    plurals = ({_plural(form): noun for form, noun in nouns.items()}
               if index == 0 else _variants(PLURALS, index - 1))
    # Before a postposition, these Urdu endings can denote a singular reference.
    if oblique and quantity in (None, 1):
        for alias in _OBLIQUE_SINGULAR[index]:
            nouns[alias] = plurals.pop(alias)
    phrase = " ".join(words)
    noun = nouns.get(phrase) or plurals.get(phrase)
    if not noun:
        known = nouns | plurals
        if _match(words, 0, known)[0]:
            raise _Unresolved("unexpected text after object or missing relation")
        if any(" ".join(words[i:]) in known for i in range(1, len(words))):
            raise _Unresolved("unrecognized modifier before object", code="unsupported_modifier")
        raise _Unresolved("unrecognized object name", code="unknown_object")
    plural = phrase in plurals
    if plural and (quantity == 1 or article in ("a", "an")):
        raise _Unresolved("singular count with plural noun", "clarify", "quantity")
    if quantity and quantity > 1:
        if not plural and (index == 0 or noun in PLURALS):
            raise _Unresolved("plural form expected", "clarify", "quantity")
        plural = True
    return _Phrase(noun, tuple(attrs[k] for k in sorted(attrs)), quantity, plural)


def _parse(words: list[str], index: int) -> tuple[_Phrase, str | None, _Phrase | None]:
    polite = ("please", "براہ کرم", "please")[index].split()
    if words[:len(polite)] == polite:
        words = words[len(polite):]
    for command in sorted(COMMANDS[index].split("|"), key=len, reverse=True):
        parts = command.split()
        if index == 0 and words[:len(parts)] == parts:
            words = words[len(parts):]
            break
        if index != 0 and words[-len(parts):] == parts:
            words = words[:-len(parts)]
            if words[-1:] == ["کو" if index == 1 else "ko"]:
                words = words[:-1]
            break

    alternatives = ({"or", "and", "both"}, {"یا", "اور"}, {"ya", "aur"})
    if alternatives[index].intersection(words):
        raise _Unresolved("multiple possible readings", "clarify", "ambiguous")
    if {"not", "except", "without", "نہیں", "بغیر", "nahi", "nahin", "baghair"}.intersection(words):
        raise _Unresolved("negation or exclusion is unsupported")
    forms = _variants(POSITIONS, index)
    if index == 2:
        forms.update({"kay " + k[3:]: v for k, v in forms.items() if k.startswith("ke ")})
    matches = []
    cursor = 0
    while cursor < len(words):
        position, length = _match(words, cursor, forms)
        if position:
            matches.append((cursor, cursor + length, position))
        cursor += length or 1
    if len(matches) > 1:
        raise _Unresolved("multiple spatial relationships", "clarify", "ambiguous")
    if not matches:
        if index == 0 and words[-1:] in (["left"], ["right"]):
            raise _Unresolved("missing reference after direction", "clarify")
        return _noun_phrase(words, index), None, None
    start, end, relation = matches[0]
    before, after = words[:start], words[end:]
    if index == 0:
        if before[-2:] in (["that", "is"], ["which", "is"], ["that", "are"], ["which", "are"]):
            before = before[:-2]
        target, reference = before, after
    else:
        # A postposition follows the reference. A relative clause explicitly
        # marks a target-first construction, otherwise the target follows it.
        sides = ("طرف", "جانب") if index == 1 else ("taraf", "janib", "side")
        if relation in ("left_of", "right_of") and after and after[0] in sides:
            after = after[1:]
        relative = "جو" if index == 1 else "jo"
        if relative in before:
            endings = (["ہے"], ["ہیں"]) if index == 1 else (["hai"], ["hain"])
            if before.count(relative) != 1 or after not in endings:
                raise _Unresolved("incomplete relative clause", "clarify")
            pivot = before.index(relative)
            target, reference = before[:pivot], before[pivot + 1:]
        else:
            links = ("والا", "والی", "والے") if index == 1 else (
                "wala", "wali", "wale", "walay", "waala", "waali", "waale")
            target = after[1:] if after and after[0] in links else after
            reference = before
    if not target or not reference:
        raise _Unresolved("missing target or reference", "clarify")
    return (_noun_phrase(target, index), relation,
            _noun_phrase(reference, index, oblique=index != 0))


def normalize_query(text: str, language: str) -> dict:
    """Return a fresh structured result. Only the supplied string and tag are inputs."""
    result = dict(raw=text, language=language, version=VERSION, target=None,
                  reference=None, relation=None, prompt=None)
    try:
        if not isinstance(language, str) or language not in LANGUAGES:
            raise _Unresolved("unsupported language tag", code="language")
        if not isinstance(text, str) or not 1 <= len(text) <= 300:
            raise _Unresolved("expected 1-300 characters", "invalid", "invalid_text")
        if any(unicodedata.category(c).startswith("C") and c not in "\t\r\n" for c in text):
            raise _Unresolved("control or invisible characters", "invalid", "invalid_text")
        working = unicodedata.normalize("NFC", text).translate(_SCRIPT_VARIANTS)
        clean = " ".join(working.split()).rstrip(".?!۔؟").strip()
        if not any(c.isalpha() for c in clean):
            raise _Unresolved("no expression", "invalid", "invalid_text")
        if any(c.isalpha() and not (c.isascii() or "\u0600" <= c <= "\u06ff") for c in clean):
            raise _Unresolved("unsupported alphabet", code="language")
        words = clean.lower().split()
        if len(words) > 32:
            raise _Unresolved("expression too complex")
        target, relation, reference = _parse(words, LANGUAGES.index(language))
        prompt = target.english()
        if reference is not None:
            prompt += " " + POSITIONS[relation][0].split("|")[0] + " " + reference.english()
        result.update(status="ok", target=target.fields(), relation=relation, prompt=prompt,
                      reference=reference.fields() if reference else None)
    except _Unresolved as exc:
        result.update(status=exc.status, reason=exc.reason, diagnostic=exc.code,
                      clarification=_QUESTIONS[exc.code])
    return result
