"""Даты, почта, документы и контакты. Оценка контрольных цифр локальная."""
import re
from birthdates import dates_in_context

# Ошибка в номере не должна отменять маскирование.
def check_inn(value: str) -> bool:
    digits = re.sub(r"[\s-]", "", value)
    if not re.fullmatch(r"[0-9]{10}(?:[0-9]{2})?", digits):
        return False
    n = list(map(int, digits))
    def fits(weights):
        return sum(a*b for a, b in zip(n, weights)) % 11 % 10 == n[len(weights)]
    common = (2, 4, 10, 3, 5, 9, 4, 6, 8)
    if len(n) == 10:
        return fits(common)
    return fits((7,) + common) and fits((3, 7) + common)


def check_snils(value: str) -> bool | None:
    digits = re.sub(r"[\s-]", "", value)
    if not re.fullmatch(r"[0-9]{11}", digits):
        return False
    if int(digits[:9]) <= 1001998:
        return None
    total = sum(int(x) * w for x, w in zip(digits, range(9, 0, -1)))
    return total % 101 % 100 == int(digits[-2:])


MAIL = re.compile(r"(?<![\w.+-])[\w.+%-]+@(?:[\w-]+\.)+[^\W\d_]{2,63}(?![\w-])")
PHONE = r"(?:\+?[78][ .-]?)?(?:\( *\d{3} *\)|\d{3})[ .-]?\d{3}[ .-]?\d{2}[ .-]?\d{2}"
CODE_GAP = r"(?: {0,3}[./-] {0,3}| {0,3}\r?\n {0,3}| {1,3})?"
LONG_CODE = re.compile(rf"(?<![\w+])(?:\d{{4}}{CODE_GAP}){{3}}\d{{4}}(?!\w)")
BUSINESS = re.compile(r"\b(?:заказ\w*|товар\w*|накладн\w*|транзакци\w*|отправлени\w*|стенд\w*|"
                      r"заявк\w*|квитанци\w*|договор\w*|инвентарн\w*|плат[её]ж\w*|артикул\w*|"
                      r"операци\w*|билет\w*|посылк\w*|партии|отгрузк\w*|заявлени\w*|"
                      r"оборудовани\w*|станк\w*|прибора|серийн\w+ номер|акт\w* при[её]мки|"
                      r"паспорт\w* (?:изделия|оборудования|прибора|аппарата|устройства)|"
                      r"инн (?:организации|компании|фирмы|ооо|учреждения)|"
                      r"общ\w* (?:номер\w*|телефон\w*)|телефон (?:офиса|при[её]мной|регистратуры))\b[ №:.-]{0,8}$",re.I)
CODE_HINT = re.compile(r"\b(?:код\w*|идентификатор\w*|карт\w*|персональн\w*|личн\w*|16[ -]*(?:цифр|знач))\b",re.I)
PASSPORT_PAIR = re.compile(r"\bсери[яию]\s*[:№-]?\s*(?P<s>\d{2} ?\d{2})(?!\d)"
                           r"[,; \t\n]*(?:номер|N)\s*[:№-]?\s*(?P<n>\d{6})\b",re.I)
SNILS = r"\d{3}[ -]?\d{3}[ -]?\d{3}[ -]?\d{2}"
PASSPORT = r"\d{2}[ -]?\d{2}(?:[ ,]*(?:номер|№|N[o.]?)\s*| */ *|[ -]?)\d{6}"
INN = r"\d{4} ?(?:\d{6} ?\d{2}|\d{5} ?\d|\d{4} ?\d{4})"
PATTERNS = {key: re.compile(r"(?<![\d+])(?:" + pat + r")(?!\d)", re.I)
            for key, pat in (("PHONE", PHONE), ("SNILS", SNILS),
                             ("PASSPORT", PASSPORT), ("INN", INN))}
HINTS = {
    'INN': r"инн|идентификационн\w* номер налогоплательщика",
    'SNILS':r"снилс\w*|страхов\w+ номер(?: индивидуального лицевого сч[её]та)?",
    'PASSPORT': r"паспорт\w*|сери[яию] и номер",
    'PHONE':r"тел(?:ефон\w*)?\.?|моб(?:ильн\w*)?\.?|связ\w*|звон\w*|позвон\w*|контакт\w*|набер\w*|whatsapp|ватсап\w*",
    'SERVICE':r"заказ\w*|договор\w*|сч[её]т\w*|заявк\w*|билет\w*|артикул\w*|код\w*|накладн\w*|плат[её]ж\w*|"
              r"обращени\w*|регистраци\w*|анкет\w*|бланк\w*|инвентарн\w*|номер записи|транзакци\w*|квитанци\w*|"
              r"сделк\w*|отправлени\w*|шифр\w*|стенд\w*|удостоверени\w*|прибор\w*|бронирован\w*|занятия|трек\w*|"
              r"посылк\w*|ведомост\w*|кабинет\w*|сертификат\w*|партии|платформ\w*"
}
CONTEXT = re.compile(r"\b(?:" + "|".join(f"(?P<{k}>{v})" for k,v in HINTS.items()) + r")(?!\w)", re.I)
SERVICE_NUMBER = re.compile(r"(?:[ \t]+[а-яё]{2,20}){0,3}[ #№,:.!-]*\Z", re.I)
EXTRA = re.compile(r" *(?:доб(?:авочн\w*)?\.?|вн\.?) *[:№-]? *\d{1,6}\b", re.I)
DASHES = str.maketrans({c: '-' for c in '‐‑‒–—−'} | {c: ' ' for c in '\u00a0\u202f\u2009\t'})


def find_structured(text):
    # Односимвольные замены сохраняют индексы исходного текста.
    t = text.translate(DASHES)
    for m in MAIL.finditer(t):
        yield (*m.span(), "EMAIL")
    for m, birth in dates_in_context(t):
        a,b = m.span()
        if birth:
            yield (a,b,"DATE")
    occupied = bytearray(len(t))
    for m in LONG_CODE.finditer(t):
        a,b = m.span()
        # Через строку объединяем группы только в контексте кода, чтобы
        # не склеить два самостоятельных восьмизначных реквизита.
        if "\n" in m[0] and not CODE_HINT.search(t[max(0,a-68):a]):
            continue
        occupied[a:b] = b"\1" * (b-a)
        if not BUSINESS.search(t[max(0,a-48):a]):
            yield a,b,"CODE"
    for m in PASSPORT_PAIR.finditer(t):
        for field in ("s","n"):
            yield (*m.span(field), "PASSPORT")
        occupied[m.start():m.end()] = b"\1" * len(m[0])
    choices = {}
    for kind, pattern in PATTERNS.items():
        for m in pattern.finditer(t):
            if any(occupied[m.start():m.end()]):
                continue
            choices.setdefault(m.span(), []).append(kind)
    for (a,b), kinds in choices.items():
        x = t[a:b]
        digits = re.sub(r"\D", "", x)
        left = t[max(0, a-65):a]
        if BUSINESS.search(left) and not (len(digits)==12 or x.startswith("+") and
                not re.search(r"общ\w* (?:номер\w*|телефон\w*)|телефон (?:офиса|при[её]мной|регистратуры)",left,re.I)):
            continue
        # Не относим подсказку от предыдущего поля к следующему.
        nearby = re.split(r"\d{4,}|[;\n]", left.rstrip("\r\n "))[-1]
        hints = list(CONTEXT.finditer(nearby))
        hint = hints[-1].lastgroup if hints else None
        if hint == "SERVICE" and not x.startswith("+"):
            ending = nearby[hints[-1].end():]
            if SERVICE_NUMBER.fullmatch(ending) and not re.search(r"\b(?:не|ни|мой)\b", ending, re.I):
                continue
        if hint in kinds:
            label = hint
        elif "SNILS" in kinds and check_snils(x) and not x.startswith("+"):
            label = "SNILS"
        elif "INN" in kinds and (len(digits) == 12 or check_inn(x) and x.isdigit() and not x.startswith("00")):
            label = "INN"
        elif "PHONE" in kinds and ("(" in x or x.startswith("+") or 
                                    len(digits)==11 and digits.startswith(("7","8")) and
                                    (x.isdigit() or "SNILS" not in kinds)):
            label = "PHONE"
        elif "SNILS" in kinds:
            label = "SNILS"
        elif "PASSPORT" in kinds:
            label = "PASSPORT"
        elif "PHONE" in kinds:
            label = "PHONE"
        else:
            label = kinds[0]
        if label == "PHONE" and (ext := EXTRA.match(t, b)):
            b = ext.end()
        yield a,b,label
    # Серия и номер могут быть разнесены словами.
    for m in re.finditer(r"\bпаспорт\w*(?: +рф)?[ :№-]*(?P<s>\d{2} ?\d{2})"
                         r"[,; \t\n]*(?:номер|№|N)\s*[:№]?\s*(?P<n>\d{6})\b", t, re.I):
        if not any(occupied[m.start():m.end()]):
            yield m.start("s"), m.end("n"), "PASSPORT"
