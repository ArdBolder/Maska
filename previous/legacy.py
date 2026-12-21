"""Локальный прототип. Вход — обычный текст, результат требует ручной проверки."""
import re
from collections import Counter

NAMES = dict(PERSON="ЛИЦО", DATE="ДАТА", PASSPORT="ПАСПОРТ", PHONE="ТЕЛ",
             ADDRESS="АДРЕС", EMAIL="ПОЧТА", SNILS="СНИЛС")
MODES = ("A", "B", "C")
word = r"[А-ЯЁ][а-яё]{1,}(?:-[А-ЯЁ][а-яё]+)?"
surname = r"[А-ЯЁ][а-яё]{1,}(?:ов|ев|ёв|ин|ын|их|ых|ко|ук|ич|ск|цк)(?:а|у|е|ым|ом|ой|ий|ая|ого|ому|ую|ою|ы)?"
initials = r"[А-ЯЁ]\.[ \t]*[А-ЯЁ]\."
patronym = r"[А-ЯЁ][а-яё]+(?:(?:вич|ьич)(?:а|у|ем|ом|е)?|(?:вн|ичн)(?:а|ы|е|ой|у|ою))"
month = r"(?:января|февраля|марта|апреля|мая|июня|июля|августа|сентября|октября|ноября|декабря)"
city = r"(?:(?:(?:г\.?|город)[ \t]+)?[А-ЯЁ][а-яё-]+(?:[ \t]+[А-ЯЁ][а-яё-]+)?,?[ \t]+)?"
road = r"(?:ул\.?|улица|пер\.?|переулок|пр-?т\.?|проспект|просп\.?|шоссе|б-р|пл\.?)"
number = r"\d+[а-яё]?(?:/\d+)?"
house = rf"(?:д\.?|дом)?[ \t]*{number}(?:,?[ \t]*(?:корпус|корп\.?|к\.|стр\.)[ \t]*{number})?(?:,?[ \t]*(?:кв\.?|квартира|комн\.)[ \t]*{number})?"
addr = rf"{city}(?i:{road})(?![а-яё])[ \t]*[А-ЯЁа-яё0-9-]+(?:[ \t]+[А-ЯЁа-яё0-9-]+){{0,3}}?,?[ \t]+(?i:{house})"
common = [
 ("EMAIL", r"(?<![\w.+-])[\w.+-]+@[\w-]+(?:\.[\w-]+)+"),
 ("SNILS", r"(?<!\d)\d{3}[- ]?\d{3}[- ]?\d{3}[- ]?\d{2}(?!\d)"),
 ("PHONE", r"(?<!\d)(?:\+7|8)[ -]?(?:\(\d{3}\)|\d{3})[ -]?\d{3}[ -]?\d{2}[ -]?\d{2}(?!\d)"),
 ("PASSPORT", r"(?<!\d)\d{2} ?\d{2} *(?:№ *)?\d{6}(?!\d)"),
 ("DATE", r"(?<!\d)\d{1,2}[./-]\d{1,2}[./-](?:19|20)\d{2}(?!\d)"),
 ("ADDRESS", rf"г\. {word}, ул\. {word}, д\. \d+(?:, кв\. \d+)?\b"),
 ("PERSON", rf"\b{word} +{word} +{patronym}\b")
]
extra = [
 ("DATE", r"\b(?:19|20)\d{2}-\d{2}-\d{2}\b"),
 ("PERSON", rf"\b{word} +{initials}|\b{initials} *{word}\b"),
 ("PERSON", rf"\b(?:{surname} +{word}|{word} +{surname})\b"),
 ("DATE", rf"\b\d{{1,2}} +(?i:{month}) +(?:19|20)\d{{2}}(?: года)?\b"),
 ("ADDRESS", rf"\b{addr}\b"),
 ("PHONE", r"(?<!\d)(?:7[ -]?)?(?:\(\d{3}\)|\d{3})[ -]?\d{3}[ -]?\d{2}[ -]?\d{2}(?!\d)"),
 ("PASSPORT", r"(?<!\d)\d{2} ?\d{2}[ ,]*(?i:номер|№|N) *\d{6}(?!\d)"),
 ("PERSON", r"\b[А-ЯЁ]{3,} +[А-ЯЁ]{2,} +[А-ЯЁ]{2,}(?:ВИЧ|ВНА|ИЧНА)\b")
]
rules = [(label,re.compile(p)) for label,p in common+extra]
hints = {"PHONE":r"тел(?:ефон\w*)?\.?|моб\w*|связ\w*|звон\w*|контакт\w*",
         "PASSPORT":r"паспорт\w*|серия|серии",
         "SNILS":r"снилс|страховой номер"}
def detect(text, mode="C"):
    """Возвращает непересекающиеся интервалы (начало, конец, тип)."""
    if mode not in MODES:
        raise ValueError(mode)
    found = []
    for rank,(label,pattern) in enumerate(rules):
        if mode=="A" and rank>=len(common):
            break
        for match in pattern.finditer(text):
            i,j=match.span()
            weight=0
            if mode=="C":
                left=text[max(0,i-42):i].lower().split("\n")[-1]
                right=text[j:j+20].lower()
                if label=="DATE":
                    if not (re.search(r"(?:рожд\w*(?: +[а-яё]+)?|родил(?:ся|ась)|родивш\w*|д\.? *р\.?)[\s:—–,=-]*(?:в )?$",left)
                            or re.match(r"\s*(?:г\.? *р\.|года рождения|рождения)",right)):
                        continue
                if label in hints:
                    if re.search(r"\b(?:"+hints[label]+r")[\s№:—–,=.-]*$",left):
                        weight=2
                    elif re.search(r"\b(?:заказ\w*|договор\w*|сч[её]т\w*|заявк\w*|билет\w*|артикул\w*|код\w*|накладн\w*|плат[её]ж\w*|обращени\w*|регистраци\w*|анкет\w*|номер бланка|инвентарный номер|запис\w*|лицевой счёт|транзакци\w*|квитанци\w*|сделк\w*|отправлени\w*)[\s№:—–,=.-]*$",left):
                        continue
            found.append((-weight,i-j,rank,i,j,label))
    used=set()
    spans=[]
    for _,_,_,i,j,label in sorted(found):
        if used.isdisjoint(range(i,j)):
            spans.append((i,j,label))
            used.update(range(i,j))
    return sorted(spans)

def redact(text,mode="C"):
    parts=[]
    last=0
    keys={}
    counts=Counter()
    for i,j,label in detect(text,mode):
        key=(label,text[i:j])
        if key not in keys:
            counts[label]+=1
            keys[key]=f"[{NAMES[label]}_{counts[label]}]"
        parts.extend((text[last:i],keys[key]))
        last=j
    return "".join(parts)+text[last:]

if __name__=="__main__":
    import argparse
    from pathlib import Path
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("input",type=Path,help="Файл TXT в UTF-8")
    cli.add_argument("--mode",choices=MODES,default="C")
    cli.add_argument("--out",type=Path,help="Новый файл для сохранения результата")
    args=cli.parse_args()
    result=redact(args.input.read_text(encoding="utf-8-sig"),args.mode)
    if args.out:
        with args.out.open("x",encoding="utf-8") as f:
            f.write(result)
    else:
        print(result)

