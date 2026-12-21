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
_DASH = r"[-‑–]"
_ROAD = (
    rf"улиц[аеуы]|ул|переул(?:ок|ке|ка)|пер|проспект[ае]?|просп|пр{_DASH}?кт|пр{_DASH}?т"
    rf"|проезд[ае]?|пр{_DASH}д|пр|набережн(?:ая|ой|ую)|наб|бульвар[ае]?|бул|б{_DASH}р"
    rf"|шоссе|ш(?=\.)|площад[ьи]|пл|тупик|туп|линия|линии|алле[яиею]|тракт|спуск|дорога"
)
_BLOCK = rf"микрорайон[ае]?|мкр(?:{_DASH}?н)?|м{_DASH}рн?|квартал|кв{_DASH}л|снт|днт|днп|территория"
_TOWN = (
    rf"город|г|пос[её]лок|пос|пгт|п\.{_GAP}г\.{_GAP}т|р\.{_GAP}п|рп|деревня|дер|[дспх](?=\.)"
    rf"|село|станица|ст{_DASH}ца|хутор|аул|рабочий{_SPACE}+пос[её]лок"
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
    r"|этаж|эт|квартира|квартире|кв|комната|комн|офис|оф|помещение|пом|участок|уч|блок"
)
_NUMBER = (
    rf"\d{{1,5}}(?:{_DASH}?[а-яёa-z](?!\w)|{_SPACE}+(?-i:[А-ЯЁA-Z])(?!\w))?"
    rf"(?:[-/‑–]\d{{1,4}}[а-яёa-z]?)?"
    rf"(?:(?:к|с|стр)\.?\d{{1,4}}[а-яё]?){{0,2}}(?![\w:/]|[.-]\d)"
)
_HOUSE = (
    rf"(?P<sep>{_SEP})(?P<kind>(?:{_HOUSE_TYPE})(?![а-яё])\.?{_GAP})?"
    rf"(?:№{_GAP})?(?P<number>{_NUMBER})"
)
_FRONT = re.compile(rf"{_GAP}(?:№{_GAP})?(?P<name>{_PLACE}){_HOUSE}", re.I)
_BACK = re.compile(_HOUSE, re.I)
_DETAIL = re.compile(
    rf"{_SEP}(?:(?:{_UNIT}|дом)(?![а-яё])\.?{_GAP}(?:№{_GAP})?"
    rf"(?:{_NUMBER}|[а-яёa-z](?!\w)|[«\"][а-яёa-z][»\"])|\d{{1,3}}(?:-й)?{_SPACE}+(?:подъезд|этаж)\b)", re.I,
)
_DATE_OR_COUNT = re.compile(
    rf"{_SPACE}+(?:января|февраля|марта|апреля|мая|июня|июля|августа|сентября|октября"
    r"|ноября|декабря|лет|год[ау]?|градус\w*|дн\w*|час\w*|минут\w*|человек\w*|руб\w*|м|км)\b", re.I,
)

# Просматриваем только небольшое окно перед улицей. Точка в сокращении
# допустима, переход на другую строку или захват соседнего предложения — нет.
_CAPITAL = rf"[А-ЯЁ][А-ЯЁа-яё]{{1,35}}(?:{_DASH}[А-ЯЁа-яё]{{1,24}}){{0,3}}"
_PROPER = rf"{_CAPITAL}(?:{_SPACE}+{_CAPITAL}){{0,2}}"
_BEFORE_ROAD = re.compile(
    rf"(?<![\w@])(?!(?i:на|по|за|во|из|об|до|от|это|адрес)\b)"
    rf"(?:{_PROPER}|[0-9]{{1,4}}{_DASH}[а-яё]{{1,4}}|[0-9]{{1,3}}){_SPACE}+\Z"
)
_LOCALITY = re.compile(
    rf"(?<![\w@])(?:(?P<town>{_TOWN})|{_BLOCK})(?![а-яё])\.?{_GAP}(?P<name>{_PLACE}){_SEP}\Z", re.I,
)
_BARE_CITY = re.compile(rf"(?<![\w@])(?P<city>{_PROPER}){_GAP},{_GAP}\Z")
_REGION = re.compile(
    rf"(?<!\w)(?:{_PROPER}{_SPACE}+(?i:область|обл|район|р-н|край|респ(?:ублика)?|АО)\.?"
    rf"|(?i:респ(?:ублика)?|обл|район|р-н)\.?{_SPACE}+{_PROPER}){_SEP}\Z"
)
_COUNTRY = re.compile(rf"(?<!\w)(?:Россия|РФ|Российская{_SPACE}+Федерация){_SEP}\Z", re.I)
_POST = re.compile(rf"(?<![\w№-])[1-9]\d{{5}}{_SEP}\Z")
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


def find_addresses(text: str) -> list[tuple[int, int, str]]:
    """Вернуть непересекающиеся полуинтервалы [начало, конец) категории ADDRESS."""
    spans = []
    for marker in _TYPES.finditer(text):
        start = marker.start()
        house = _FRONT.match(text, marker.end(), marker.end() + 140)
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
            left = max(0, start - 90)
            name = _BEFORE_ROAD.search(text[left:start])
            if not name:
                continue
            start = left + name.start()
            ordinal = _ORDINAL.search(text[max(0, start - 16):start])
            if ordinal:
                start -= len(ordinal[0])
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
        if not result or result[-1][1] <= span[0]:
            result.append(span)
    return result
