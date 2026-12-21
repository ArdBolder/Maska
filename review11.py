"""Подсказки второго прохода. Оцениваются только реально видимые символы."""
import re
from birthdates import DATES, HINT, UNRELATED, NONPERSON
from structured import DASHES

# Сначала идут новые открытия и возможные реквизиты, затем уточнения.
URGENT = ("Восстановлено вручную", "Открытая категория", "Возможная дата рождения",
          "Возможное обращение", "Часть фамилии", "Проверьте реквизиты",
          "Часть имени", "Часть адреса", "Возможный контакт", "Личное поле",
          "Возможное отчество", "Длинный номер", "Значение повторяется")
PERSON = r"[А-ЯЁ][а-яё]{1,32}(?:-[А-ЯЁ][а-яё]{1,32})?"
WORDS = re.compile(r"\b"+PERSON+r"(?: +"+PERSON+r"){1,2}\b")
SURNAME = re.compile(r"\b[А-ЯЁ][а-яё-]{1,36}(?:ович|евич|овна|евна|ская|ский|ова|ева|ова|ов|ев|ин|ина|енко|цкая|цкий|дзе|швили)\b")
PATRONYM = re.compile(r"(?i:\b[а-яё-]{2,30}(?:ович|евич|ьевич|овн|евн|ичн)(?:ем|ом|ой|а|у|е|ы)?\b)")
ADDR = re.compile(r"(?i:\b(?:ул\.|улица|пер\.|переулок|проспект|бульвар|наб\.|шоссе|мкр\.|дер\.|пос\.|кв\.|корп\.|флигель|подъезд|"
                  r"дом|д\.(?! *р\.)|подъезд|стр\.|строение|корпус|комн\.|квартира|участок)[ \t]*"
                  r"(?:\d+[а-яё]?|[а-яё-]{2,30})(?: +[а-яё-]{2,28})?)")
CONTACT = re.compile(r"(?<![\w.])(?:[\w.%+-]{1,74}(?: +(?=@ *[\w-]+\.[\w-]{2,}))?)?@ *[\w.-]{2,90}(?<![.-])")
NUM = re.compile(r"(?<!\d)\+?\(?\d(?:[() ./-]{0,3}\d){5,20}(?!\d)")
FIELD = re.compile(
    r"(?i:\b(?:зовут|фамили[яю]|инициалы|имя|отчество|фио|ф\.и\.о\.|подпись|"
    r"представитель|получатель|мои данные|клиент|заявитель|пациент|подписант|студент)"
    r"[\t :№=-]{1,9})(?P<x>[\w-]{2,30}(?: +[А-ЯЁ][а-яё-]{1,30}){0,2})")
DIGIT_FIELD = re.compile(r"(?i:\b(?:паспорт\w*|снилс|инн|моб\.?|тел\.?|телефон\w*|серия|код доступа|номер полиса)"
                         r"[\t :№=-]{1,9})(?P<x>[+(\d][0-9 ()/.-]{2,30}\d)")
STOP = set(("передана это к кому добрый день здравствуйте спасибо сегодня завтра мой моя меня нам "
            "пожалуйста она он новый была было личный паспорт почта телефон адрес отправитель "
            "заявитель дата прошу получатель подпись фио инн снилс прилагаю заявка номер "
            "указано другой повторно изменено тест ошибок готова где когда только подтвердите").split())
BUSINESS = re.compile(r"(?i:\b(?:заказ\w*|заявк\w*|плат[её]ж\w*|артикул\w*|договор\w*|квитанци\w*|"
                      r"билет\w*|стенд\w*|посылк\w*|служебн\w*|отправлени\w*|сч[её]т\w*|накладн\w*)[ №:-]*$)")


def _person_part(t, a,b):
    prefix = re.search(r"\b(?:де(?: ла)?|дель|фон|ван(?: дер)?|аль) +$", t[max(0,a-18):a], re.I)
    if prefix:
        yield a-len(prefix[0]),a,"Часть фамилии"
    left = re.search(r"\b("+PERSON+r")[ \t]+$",t[max(0,a-46):a])
    if left and left[1].casefold() not in STOP:
        yield a-len(left[0]),a-len(left[0])+len(left[1]),"Часть имени"
    right = re.match(r"[ \t]+("+PERSON+r")\b", t[b:b+46])
    if right and right[1].casefold() not in STOP:
        yield b+right.start(1),b+right.end(1),"Часть имени"


def signals(source, items):
    """Закрытые фрагменты — барьеры для распознавания, без сдвига индексов."""
    text = source.translate(DASHES)
    parts=[]
    stop=0
    for x in items:
        parts.extend((text[stop:x.start],"\0"*(x.end-x.start)))
        stop=x.end
    parts.append(text[stop:])
    t="".join(parts)
    # Отдельный консервативный поиск без требования словарной формы.
    for m in re.finditer(r"(?i:\b(?:добрый (?:день|вечер)|доброе утро|привет|на связи|"
                         r"пишет|передайте|оформлено на|это я|меня зовут|зовут меня))"
                         r"[,!:\s—-]{1,7}(?i:это +)?([А-ЯЁа-яё][а-яё-]{1,32})\b",t):
        if m[1].casefold() not in STOP|{'это','документы','письмо','заявление','данные','мне','меня',
                                        'ответ','запрос','сообщение','копию','справку','посылку'}:
            yield m.start(1),m.end(1),"Возможное обращение"
    for m in re.finditer(r"(?m)^(?:[«(] *)?([А-ЯЁ][а-яё-]{1,30})(?=, +[а-яё])",t):
        if m[1].casefold() not in STOP|{'здравствуйте','пожалуйста','извините','подскажите','скажите','уточните'}:
            yield m.start(1),m.end(1),"Возможное обращение"
    for m in re.finditer(r"(?i:\b(?:паспорт\w*|страховой номер|код|идентификатор)\b)"
                         r"[^\d\0;\n]{0,24}(\d(?:[\s./-]{0,3}\d){5,19})(?!\d)",t):
        yield m.start(1),m.end(1),"Проверьте реквизиты"
    for item in items:
        if item.label=="PERSON":
            yield from _person_part(t,item.start,item.end)
        if item.label=="ADDRESS":
            match=re.search(r"(?:[А-ЯЁ][а-яё-]{2,32}|\d{6}) *, *$",t[max(0,item.start-45):item.start])
            if match and match[0].split(",")[0].lower() not in STOP:
                yield item.start-len(match[0]),item.start,"Часть адреса"

    calendar = bytearray(len(t))
    for m in DATES.finditer(t):
        i,j=m.span()
        before,after=t[max(i-48,0):i],t[j:j+62]
        if m["year"] and (re.search(r"\d[ .-]?$",before) or re.match(r"[ .-]?\d",after)):
            continue
        calendar[i:j]=b"\1"*(j-i)
        nearby=re.split(r"[\0;]|\.\s+",before)[-1]
        context=nearby+" "+re.split(r"[\0;\n]|\.\s+",after)[0]
        if HINT.search(context) and not NONPERSON.search(context) and not UNRELATED.search(nearby):
            yield i,j,"Возможная дата рождения"
        elif not UNRELATED.search(nearby[-23:]) and not m["year"]:
            yield i,j,"Проверьте назначение даты"
        elif m["year"] and re.search(r"\b(?:год|годом|в|род\w*)[ :_-]*$",before,re.I):
            yield i,j,"Проверьте год"

    for m in NUM.finditer(t):
        a,b=m.span()
        # Не склеиваем номер с соседними датами. Удаляем покрытые края.
        while a<b and (calendar[a] or t[a] in " .-/"):
            a+=1
        while b>a and (calendar[b-1] or t[b-1] in " .-/"):
            b-=1
        if sum(s.isdigit() for s in t[a:b])>=6:
            reason="Служебный номер" if BUSINESS.search(t[max(0,a-34):a]) else "Длинный номер"
            yield a,b,reason
    for pattern,reason in [(CONTACT,"Возможный контакт"),(ADDR,"Часть адреса"),
                           (WORDS,"Возможное имя"),(SURNAME,"Возможная фамилия"),
                           (PATRONYM,"Возможное отчество"),(FIELD,"Личное поле"),
                           (DIGIT_FIELD,"Личное поле")]:
        for m in pattern.finditer(t):
            a,b=m.span("x") if "x" in m.groupdict() else m.span()
            if pattern is WORDS and "\t" in source[a:b]:
                continue
            if t[a:b].casefold() not in STOP:
                yield a,b,reason


def merge_flags(t,candidates):
    # Пропущенный реквизит приоритетнее общих признаков.
    groups=[]
    for a,b,why in sorted(candidates):
        if b<=a:
            continue
        if groups and a<groups[-1][1]:
            i,j,r=groups[-1]
            if (why.startswith(URGENT),b-a) > (r.startswith(URGENT),j-i):
                r=why
            groups[-1]=(i,max(j,b),r)
        else:
            groups.append((a,b,why))
    return sorted(groups,key=lambda x:(not x[2].startswith(URGENT),x[0]))
