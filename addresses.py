"""Разбор российских адресов без геокодирования и справочника населённых пунктов.

Опорные элементы — тип улицы / территории и номер дома. Достраиваем
административную часть влево, уточнения квартиры и подъезда вправо.
Смещения относятся к исходной строке, включая неразрывные пробелы.
"""

from __future__ import annotations

import re


_SPACE = r"[^\S\r\n]"
_GAP = rf"{_SPACE}*"
_SEP = rf"(?:{_GAP},{_GAP}|{_SPACE}+)"
# Один перенос допустим только между самостоятельными частями адреса.
# Внутри названия и через пустую строку переходов нет.
_BREAK = rf"{_GAP}(?:,{_GAP})?(?:\r\n?|\n){_GAP}"
_JOIN = rf"(?:{_SEP}|{_BREAK})"
_DASH = r"[-‑–]"
_ROAD = (
    rf"улиц[аеуы]|ул|переул(?:ок|ке|ка)|пер|проспект[ае]?|просп|пр{_DASH}?кт|пр{_DASH}?т"
    rf"|проезд[ае]?|пр{_DASH}д|пр|набережн(?:ая|ой|ую)|наб|бульвар[ае]?|бул|б{_DASH}р"
    rf"|шоссе|ш(?=\.)|площад[ьи]|пл|тупик|туп|линия|линии|алле[яиею]|тракт|спуск|дорога"
)
_BLOCK = rf"микрорайон[ае]?|мкр(?:{_DASH}?н)?|м{_DASH}рн?|квартал|кв{_DASH}л|снт|днт|днп|территория"
_TOWN = (
    rf"город[еа]?|г|пос[её]л(?:ок|ке)|пос|пгт|п\.{_GAP}г\.{_GAP}т|р\.{_GAP}п|рп|деревн[яеи]|дер|[дспх](?=\.)"
    rf"|сел[ое]|станиц[ае]|ст{_DASH}ца|хутор|аул|рабочий{_SPACE}+пос[её]лок"
)
_TYPES = re.compile(
    rf"(?<![\w@])(?:(?P<road>{_ROAD})|(?P<block>{_BLOCK})|(?P<town>{_TOWN}))"
    rf"(?![а-яё])\.?", re.I,
)

# Слово, порядковое числительное или инициалы в названии улицы.
_WORD = rf"[а-яё]{{2,36}}(?:{_DASH}[а-яё]{{1,24}}){{0,3}}"
_NAME = rf"(?:{_WORD}|им\.|\d{{1,4}}(?:{_DASH}[а-яё]{{1,4}})?|[а-яё]\.(?:[а-яё]\.)?)"
_PLACE = rf"(?:[«\"][^«»\"\r\n]{{1,60}}[»\"]|{_NAME}(?:{_SPACE}+{_NAME}){{0,5}}?)"
_HOUSE_TYPE = r"дом(?:е|а)?|д|владение|вл|участок|уч|зд(?:ание)?|корпус|корп|стр(?:оение)?"
_UNIT = (
    r"корпус|корп|кор|к|строение|стр|ст|литера?|лит|секция|подъезд|под|парадная"
    r"|этаж|эт|квартир[аеуы]|кв|комнат[аеуы]|комн|офис|оф|помещение|пом|участок|уч|блок"
    r"|флигель|флигеле|флиг|фл|подъезд[ае]?|апартаменты|апарт|бокс|павильон|владение|вл"
)
_NUMBER = (
    rf"\d{{1,5}}(?:{_DASH}?[а-яёa-z](?!\w)|{_SPACE}+(?-i:[А-ЯЁA-Z])(?!\w))?"
    rf"(?:[-/‑–]\d{{1,4}}[а-яёa-z]?)?"
    rf"(?:(?:к|с|стр)\.?\d{{1,4}}[а-яё]?){{0,2}}(?![\w:/]|[.-]\d)"
)
_HOUSE = (
    rf"(?P<sep>{_SEP}|{_BREAK}(?=(?:{_HOUSE_TYPE})(?![а-яё])|№))"
    rf"(?P<kind>(?:{_HOUSE_TYPE})(?![а-яё])\.?{_GAP})?"
    rf"(?:№{_GAP})?(?P<number>{_NUMBER})"
)
_FRONT = re.compile(rf"{_GAP}(?:№{_GAP})?(?P<name>{_PLACE}){_HOUSE}", re.I)
_BACK = re.compile(_HOUSE, re.I)
_DETAIL = re.compile(
    rf"(?:{_SEP}|{_BREAK}(?!к\b(?!\.)|под\b(?!\.)|дом\b))"
    rf"(?:(?:{_UNIT}|дом)(?![а-яё])\.?{_GAP}(?:№{_GAP})?"
    rf"(?:{_NUMBER}|[а-яёa-z](?!\w)|[«\"][а-яёa-z][»\"])|\d{{1,3}}(?:-й)?{_SPACE}+(?:подъезд|этаж)\b)", re.I,
)
_DATE_OR_COUNT = re.compile(
    rf"{_SPACE}+(?:января|февраля|марта|апреля|мая|июня|июля|августа|сентября|октября"
    r"|ноября|декабря|лет|год[ау]?|градус\w*|дн\w*|час\w*|минут\w*|человек\w*|руб\w*|м|км)\b", re.I,
)

# Просматриваем небольшое окно перед улицей. Без пометы населённого
# пункта нельзя присоединять целиком предыдущую строку.
_CAPITAL = rf"[А-ЯЁ][А-ЯЁа-яё]{{1,35}}(?:{_DASH}[А-ЯЁа-яё]{{1,24}}){{0,3}}"
_PROPER = rf"{_CAPITAL}(?:{_SPACE}+{_CAPITAL}){{0,2}}"
_BEFORE_ROAD = re.compile(
    rf"(?<![\w@])(?!(?i:на|по|за|во|из|об|до|от|это|адрес)\b)"
    rf"(?:{_PROPER}|[0-9]{{1,4}}{_DASH}[а-яё]{{1,4}}|[0-9]{{1,3}}){_SPACE}+\Z"
)
_LOWER_BEFORE = re.compile(
    rf"(?:^|[\r\n,:;]|(?i:\b(?:адрес(?:у|ом)?|прописка|на|по|проживания|регистрации)\b)){_GAP}"
    rf"(?P<name>(?i:{_WORD})(?:{_SPACE}+(?i:{_WORD})){{0,2}}){_SPACE}+\Z"
)
_ADJECTIVE = re.compile(r"(?:ая|яя|ый|ий|ой|ую|ому|ом|ей|ое|ее|ые|ых|их)\Z",re.I)
_NON_NAME = re.compile(r"\b(?:адрес\w*|на|по|возле|дом|под|весь|через|этот|этой|эта|вся|эту|был\w*|до|от|из|для|мой|наш|моя|наша)\b",re.I)
_CITY_PREP = re.compile(
    rf"(?i:\b(?:в|из|городе|город|г\.){_SPACE}+)(?P<city>{_PROPER})"
    rf"{_SEP}(?i:на|по){_SPACE}+\Z"
)
_LOCALITY = re.compile(
    rf"(?<![\w@])(?:(?P<town>{_TOWN})|{_BLOCK})(?![а-яё])\.?{_GAP}(?P<name>{_PLACE}){_JOIN}\Z", re.I,
)
_BARE_CITY = re.compile(rf"(?<![\w@])(?P<city>{_PROPER}){_GAP},{_GAP}(?:(?:\r\n?|\n){_GAP})?\Z")
_REGION = re.compile(
    rf"(?<!\w)(?:{_PROPER}{_SPACE}+(?i:область|обл|район|р-н|край|респ(?:ублика)?|АО)\.?"
    rf"|(?i:респ(?:ублика)?|обл|район|р-н)\.?{_SPACE}+{_PROPER}){_JOIN}\Z"
)
_COUNTRY = re.compile(rf"(?<!\w)(?:Россия|РФ|Российская{_SPACE}+Федерация){_JOIN}\Z", re.I)
_POST = re.compile(rf"(?<![\w№-])[1-9]\d{{5}}{_JOIN}\Z")
_REFERENCE = re.compile(
    rf"(?:№|заказ\w*|заявк\w*|код|договор\w*|сч[её]т\w*|обращени\w*|накладн\w*){_GAP}\Z", re.I,
)
_CUE = re.compile(
    rf"\b(?:адрес(?:у|ом)?(?:{_SPACE}+(?:проживания|регистрации|доставки|прописки))?"
    rf"|место{_SPACE}+(?:жительства|регистрации)){_GAP}[:—–-]?{_GAP}", re.I,
)
_SHORT = re.compile(rf"(?:{_PROPER}{_GAP},{_GAP})?{_PROPER}(?i:{_HOUSE})")
_TOWN_STREET = re.compile(rf"{_GAP}{_PROPER}{_GAP},{_GAP}{_PROPER}(?i:{_HOUSE})")
_ORDINAL = re.compile(rf"\b\d{{1,3}}{_DASH}[а-яё]{{1,2}}{_SPACE}+\Z", re.I)
_PUBLIC_ADDRESS = re.compile(
    r"\b(?:мест[оае] проведения (?:[а-яё-]+ ){0,2}(?:семинара|конференции|выставки|съезда|мероприятия|олимпиады|концерта)"
    r"|(?:поставка|отгрузка|доставка партии) на склад|адрес склада|юридический адрес организации)"
    r"[ \t:—–-]*\Z",re.I,
)


def _town_name(marker: str, name: str, before: str) -> bool:
    # «П. М. Петров» и «2025 г.» не являются названиями населённых пунктов.
    if len(marker.rstrip(".")) == 1 and marker.isupper() and re.match(r"[А-ЯЁ]\.", name):
        return False
    if marker.lower().rstrip(".") == "г" and re.search(r"(?:19|20)\d\d\s*$", before):
        return False
    return bool(re.search("[А-ЯЁа-яё]{2}", name))


def _prefix(text: str, start: int, has_town: bool) -> int:
    """Расширяем найденный адрес до индекса, сохраняя смещения в исходнике."""
    left = max(0, start - 256)
    for _ in range(3):
        region = _REGION.search(text[left:start])
        if region:
            start = left + region.start()
            continue
        match = _LOCALITY.search(text[left:start])
        if not match:
            break
        if match["town"]:
            if not _town_name(match["town"], match["name"], text[left:left + match.start()]):
                break
            has_town = True
        start = left + match.start()
    # Город без пометы «г.» перед улицей. Не присоединять вводные слова.
    if not has_town:
        prep = _CITY_PREP.search(text[left:start])
        if prep:
            start = left + prep.start("city")
            has_town = True
    bare = None if has_town else _BARE_CITY.search(text[left:start])
    if bare and bare["city"].lower() not in {
        "здравствуйте", "спасибо", "адрес", "доставка", "курьер", "прошу", "телефон",
        "внимание", "пожалуйста", "привет", "добрый день", "получатель", "отправитель",
    }:
        before = text[left:left + bare.start()].rstrip()
        if not before or before[-1] in ":,;—–-(" or re.search(
            r"\b(?:в|из|на|адрес\w*|городе|проживаю|живу|\d{6})$", before, re.I
        ):
            start = left + bare.start()
    for pattern in (_REGION, _REGION, _COUNTRY, _POST, _COUNTRY):
        match = pattern.search(text[left:start])
        if match:
            if pattern is _POST and _REFERENCE.search(text[left:left + match.start()]):
                continue
            start = left + match.start()
    return start


def _end(text: str, house: re.Match) -> int | None:
    end = house.end()
    if not house["kind"] and _DATE_OR_COUNT.match(text, end):
        return None
    for _ in range(10):
        detail = _DETAIL.match(text, end)
        if not detail or _DATE_OR_COUNT.match(text, detail.end()):
            break
        end = detail.end()
    return end


def _before_road(text: str, start: int, house: re.Match) -> int | None:
    """Порядок «название — тип» с сохранением исходного регистра."""
    left = max(0, start - 112)
    context = text[left:start]
    name = _BEFORE_ROAD.search(context)
    if name:
        begin = left + name.start()
    else:
        # Для строчных названий обязательны явный контекст адреса, номер
        # дома с обозначением или подтверждение квартирой/корпусом.
        low = _LOWER_BEFORE.search(context)
        # При «..., адрес белый ...» разделитель перед полем подходит
        # раньше самого маркера адреса. Отступаем к последней подсказке.
        cues = list(_CUE.finditer(context))
        if cues:
            last = cues[-1]
            closer = _LOWER_BEFORE.search(context[last.end():])
            if closer and not _NON_NAME.search(closer["name"]):
                return left + last.end() + closer.start("name")
        if not low or _NON_NAME.search(low["name"]):
            return None
        signalled = bool(_CUE.search(context[:low.start("name")]))
        if not signalled and not (house["kind"] or _DETAIL.match(text,house.end())):
            return None
        if not signalled and not _ADJECTIVE.search(low["name"]):
            return None
        begin = left+low.start("name")
    ordinal = _ORDINAL.search(text[max(0,begin-16):begin])
    return begin-len(ordinal[0]) if ordinal else begin


def find_addresses(text: str) -> list[tuple[int, int, str]]:
    """Вернуть непересекающиеся полуинтервалы [начало, конец) категории ADDRESS."""
    spans = []
    for marker in _TYPES.finditer(text):
        start = marker.start()
        house = _FRONT.match(text, marker.end(), marker.end() + 140)
        # В «Кленовая улица дом 15» слово «дом» не является названием.
        if house and re.fullmatch(rf"(?:{_HOUSE_TYPE})\.?", house["name"], re.I):
            house = None
        if house:
            name = house["name"]
            if not house["kind"] and "," not in house["sep"]:
                if not marker[0].endswith(".") and not name[0].isupper() and not name[0].isdigit():
                    continue
                if re.fullmatch(r"(?:19|20)\d\d", house["number"]):
                    continue
                if any(w.islower() and w.isalpha() and w not in {"имени", "лет", "года", "памяти"}
                       for w in name.split()[1:]):
                    continue
            if marker["town"]:
                if not _town_name(marker["town"], name, text[max(0, start - 16):start]):
                    continue
                if not house["kind"] and "," not in house["sep"]:
                    continue
            if marker[0].lower().startswith("лини"):
                ordinal = _ORDINAL.search(text[max(0, start - 16):start])
                if ordinal:
                    start -= len(ordinal[0])
        elif not marker["town"]:
            house = _BACK.match(text, marker.end())
            if not house:
                continue
            begin = _before_road(text, start, house)
            if begin is None:
                continue
            start = begin
        else:
            house = _TOWN_STREET.match(text, marker.end())
            if not house:
                continue
        end = _end(text, house)
        if end is not None:
            spans.append((_prefix(text, start, bool(marker["town"])), end, "ADDRESS"))

    # Без обозначения улицы принимаем только варианты с адресным контекстом.
    for cue in _CUE.finditer(text):
        house = _SHORT.match(text, cue.end())
        if house and (house["kind"] or "," in house[0]):
            end = _end(text, house)
            if end is not None:
                spans.append((house.start(), end, "ADDRESS"))

    result = []
    for span in sorted(spans, key=lambda s: (s[0], -s[1])):
        if _PUBLIC_ADDRESS.search(text[max(0,span[0]-100):span[0]]):
            continue
        if not result or result[-1][1] <= span[0]:
            result.append(span)
    return result
