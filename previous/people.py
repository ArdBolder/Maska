"""Поиск ФИО в русском тексте. Все границы относятся к исходной строке.

Правила работают без библиотек. Опциональная модель Natasha использует
только локальные веса и загружается при первом запросе с use_ner=True.
"""
from __future__ import annotations

import re
from importlib.util import find_spec
from threading import Lock


def _given_names() -> set[str]:
    """Частые имена и их падежные формы, включая формы для двойных имён."""
    groups = [
        ("александр антон артем артур арсен борис вадим валентин валерий "
         "василий виктор виталий владимир владислав вячеслав геннадий георгий глеб "
         "григорий даниил данил денис дмитрий егор евгений иван игнат игорь кирилл "
         "константин леонид максим марк марат матвей михаил мирон николай олег "
         "роман руслан святослав семен сергей станислав степан тимофей тимур федор "
         "филипп эдуард юрий яков ян ярослав анатолий алексей андрей архип аркадий "
         "артемий никита илья елисей захар богдан савелий рафаэль владлен "
         "данила назар иосиф роберт герман альберт анвар родион макар "
         "ефим батыр раиль максимилиан трофим герасим рафик "
         "шамиль лука ростислав серафим борислав питер "
         "авдей азат айдар аким амир арам арман арсений афанасий "
         "баир бехруз викентий вениамин виссарион всеволод гавриил геворг давид "
         "даниэль данис дамир демид демьян добрыня ермолай ефрем зиновий илларион "
         "ильдар имран ираклий искандер ислам камиль карен ким климент кузьма "
         "лаврентий лазарь леон леонтий михаэль мунар назарий наиль нариман "
         "нестор никифор никон орест оскар прохор радмир рамиль рашид "
         "ринат ричард рудольф рустам савва салим самат самир "
         "слава спиридон тарас тагир тимерлан тихон фаддей феликс "
         "филарет фома фарид харитон эльдар эмиль эммануил эрнест юлиан янек яромир "
         "азиз ахмед залиф саид рустем бекзод нурлан олжас хайдар хамза"),
        ("агата александра алена алина алиса алла анастасия ангелина анна антонина "
         "анфиса валентина валерия вера вероника виктория виолетта галина дарья "
         "диана евгения екатерина елена елизавета жанна зинаида зоя инга инна ирина "
         "карина кира кристина ксения лариса лидия лилия лиза людмила маргарита "
         "марина мария мила надежда наталья наталия нина оксана ольга полина рада "
         "раиса римма светлана софья софия таисия тамара татьяна ульяна яна юлия "
         "элина эльвира ярослава нелли анжела эвелина саша маша даша катя "
         "петя ваня миша женя оля юля алеша сережа коля лена таня наташа "
         "майя милана марья варвара злата алевтина алия марьяна анита олеся "
         "аврора аглая агнесса ада аделина аида айгуль аксинья альбина амелия "
         "амина анжелика ариадна арина ася белла василиса василина "
         "вилена владислава гаянэ гелена гюзель дина дора евдокия евфросинья "
         "есения ева евангелина жасмин жозефина заира зарина земфира зухра "
         "изабелла илария илона ия каролина клара лада лейла лина "
         "лия луиза ляйсан магдалена мариам марфа мелания милена мирослава "
         "моника муза наиля нелля нино нонна рамина регина розалия рубина сабина "
         "саида серафима снежана стася стелла сузанна тамила фатима "
         "мадина руфина диляра азалия амалия гюльнара айдана "
         "феврония христина эльза эмилия эмма эрика юлиана юна янина ясмина")
    ]
    names = set("лев льва льву львом льве павел павла павлу павлом павле петр "
                "петра петру петром петре любовь любови любовью".split())
    for name in " ".join(groups).split():
        names.add(name)
        if name.endswith("а"):
            root, ends = name[:-1], "у е ой ою"
            ends += " и" if root[-1] in "гкхжшчщ" else " ы"
        elif name.endswith("я"):
            root, ends = name[:-1], "и ю е ей ею"
        elif name in ("айгуль", "гюзель"):
            root, ends = name[:-1], "и ью"
        elif name.endswith(("ь", "й")):
            root, ends = name[:-1], "я ю е и ем"
        elif name.endswith(("и", "э", "о")):
            continue
        else:
            root, ends = name, "а у е ом"
        names.update(root + ending for ending in ends.split())
    return names


_NAMES = _given_names()
_TOKEN = re.compile(
    r"(?<![\w@‐‑-])(?:[Фф]\.[ \t]*[Ии]\.[ \t]*[Оо]\.|[А-Яа-яЁё]\.|"
    r"[А-Яа-яЁё]{2,}(?:[‐‑-][А-Яа-яЁё]{2,})*(?![\w@‐‑-]))"
)
_PATRONYM = re.compile(r"(?:[а-я]{2,}(?:вич|ьич|ич)(?:а|у|ем|ом|е)?|"
                       r"[а-я]{2,}(?:вн|ичн)(?:а|ы|е|ой|у|ою))$")
_STRONG_PATRONYM = re.compile(
    r"[а-я]{2,}(?:(?:[ое]вич|ьич)(?:а|у|ем|ом|е)?|(?:[ое]вн|ичн)(?:а|ы|е|ой|у|ою))$"
)
_PARTICLES = {"оглы", "оглу", "улы", "кызы", "кизи", "уулу"}
_FAMILY = re.compile(
    r"[а-я]{2,}(?:(?:ов|ев|ин|ын)(?:а|е|у|ым|ом|ой|ою|ы)?|"
    r"(?:ск|цк)(?:ий|ая|ого|ому|им|ом|ой|ую|ою)|"
    r"енко|ко|ук|юк|ич|ых|их|ян|янц|швили|дзе|ман|берг|штейн|оглы|кызы|оглу)$"
)
_CUE = re.compile(
    r"\b(?:ф\.?\s*и\.?\s*о\.?|фамилия|отчество|имя|имени|именем|"
    r"зовут(?: меня)?|студент(?:ка|а|у)?|сотрудник(?:а|у)?|"
    r"заявитель(?:ница)?|пациент(?:ка)?|представитель|клиент(?:ка)?|"
    r"отправитель|получатель|руководитель|автор|подпись|исполнитель|"
    r"подписал[аи]?|директор|доктор|врач|преподаватель|контактное лицо|"
    r"граждан(?:ин|ка|ину|ина)|ответственн(?:ый|ая)|пассажир|"
    r"мать|отец|сын|дочь|брат|сестра|с уважением|(?<![‐‑-])я|представляюсь|"
    r"получател(?:ю|я)|заявител(?:ю|я)|проживающ(?:ий|ая)|"
    r"плательщик|поручитель|пациент(?:у|а)|педагог|доверитель|"
    r"подписант|анкета заполнена на|обратиться к|связаться с|"
    r"доверенн(?:ое лицо|ого лица)|подопечн(?:ый|ая)|реб[её]нок|малыш)"
    r"[ \t\u00a0,:=–—-]*$", re.I
)
_FIELD_CUE = re.compile(
    r"\b(?:ф\.?\s*и\.?\s*о\.?|фамили[яю]|отчество|имя|"
    r"подпись|получатель|отправитель|"
    r"заявитель|клиент|пассажир|контактное лицо|гражданин|гражданка)"
    r"[ \t\u00a0]*[:=–—-][ \t\u00a0]*$|"
    r"\b(?:зовут(?: меня)?|с уважением)[ \t\u00a0,:=–—-]+$", re.I
)
_CHANGE_CUE = re.compile(
    r"\bфамил\w{1,5}[^;\n]{0,60}\b(?:прежняя|нынешняя|старая|новая|"
    r"ранее|раньше|теперь|была|стала|до брака|после брака)\s*[:=–—-]*\s*$", re.I
)
_SURNAME_CUE = re.compile(
    r"\b(?:для|кому|выдан[оа]?|выдать|от|к|у|с|передать|"
    r"передайте|г-н|г-жа|товарищ|тов\.)[ \t\u00a0:–—-]+$", re.I
)
_PLACE = re.compile(
    r"\b(?:г|город|пос|поселок|дер|деревня|ул|улица|улице|проспект|просп|"
    r"пр-т|пр|пл|площадь|переулок|пер|бульвар|мкр|набережная|наб|"
    r"аллея|шоссе|село|район|снт|ооо|оао|ао|пао|завод|банк|"
    r"парк|метро|станция)\.?[ \t\u00a0:«\"]*$", re.I
)
_STOP = set("""
    фио фамилия фамилии имя имени отчество гражданин гражданка сотрудник студент студентка
    автор заявитель получатель отправитель исполнитель водитель руководитель представитель
    пациент клиент доктор врач преподаватель директор контактное лицо подпись отдел помощник
    паспорт снилс инн номер адрес почта тел телефон дата рождение рождения договор счет
    заявка заказ россия рф москва город улица дом площадь проспект банк университет
    ооо оао пао снт ии внимание заявление прошу спасибо привет здравствуйте добрый вечер
    доброе утро день это для вам меня мне новый новая сведения оплата передача данные
    копия мой моя его ваше ваш наш ваша мои наши без при или как все под про нет один
    да до из от на по об за не мы вы он она они кто что будет чтобы когда я
    бабушка дедушка прадедушка мать отец сын дочь брат сестра семья уважаемый уважаемая
    так тот этот эта такое поэтому пусть если там уже еще же сам свою дату даты
    было была был были есть может нужен нужно требуется туда тут сейчас сегодня завтра
    приедет просил написал говорит работает сообщила сказал сказала родился родилась
    поступил приехал пришел всегда можно нужно ли но или вчера года год люди лицо
    только указано указан указана отсутствует неизвестно уточняется пусто прежняя
    предыдущая оказалась накладная файл файла клиента ребенка заявителя пассажира
    регистрации отчества лица пользователя получателя контакта сотрудника
    фамилию фамилий пожалуйста выдан выдала выдано обратитесь
    пример подпишите свяжитесь квартира новое записи доставка организация справка
    компания ответственное ответственная ответственный господин госпожа карточка
    передано передал передала получил получила направлено направил направила адресат
    подписал подписала подписано отправлено отправил отправила составил составила
    коллега недавно контакт абонент звонок звонит пишет просит
    зовут подтверждено одобрено получено здесь список встретил встретила
""".split())
_AMBIGUOUS = set("любовь любви любовью вера веры вере веру верой надежда надежду надежды "
                 "надежде надеждой лев льва роман романа роману рада марта марка лилия "
                 "аврора слава славы славе славу славой лада муза миле мила питер "
                 "питера питере роза ева мая майю майе майя мир".split())


def _word(token: str) -> str:
    return token.lower().replace("ё", "е").replace("‐", "-").replace("‑", "-")


def _stop(word: str) -> bool:
    return (word in _STOP or word.startswith("ф.") and len(word) > 2
            or word.endswith(("ите", "йте", "ьте")) and word not in _NAMES)


def _candidates(text: str):
    """Предлагать конкурирующие границы, в том числе обе записи ФИО."""
    tokens = list(_TOKEN.finditer(text))
    for i, token in enumerate(tokens):
        start = token.start()
        left = text[max(0, start - 84):start]
        first = _word(token[0])
        if _stop(first) or _PLACE.search(left):
            continue
        field = bool(_FIELD_CUE.search(left) or _CHANGE_CUE.search(left))
        cue = field or bool(_CUE.search(left))
        words, initials, names, families, patronyms, lowercase = [], [], [], [], [], []
        for item in tokens[i:i+4]:
            raw = item[0]
            word = _word(raw)
            if words:
                gap = text[end:item.start()]
                if not (gap and all(c in " \t\u00a0\u202f" for c in gap)
                        or not gap and initials[-1]):
                    break
                if _stop(word):
                    break
            end = item.end()
            words.append(word)
            initials.append(word.endswith("."))
            names.append(all(part in _NAMES for part in word.split("-")))
            families.append(bool(_FAMILY.fullmatch(word.rsplit("-", 1)[-1])))
            patronyms.append(bool(_PATRONYM.fullmatch(word)))
            lowercase.append(raw.islower())
            # В строчном тексте не присоединять соседний глагол или существительное.
            # Обычного суффикса «-ич» для такого решения недостаточно.
            marked = any(lowercase)
            # Русская запись составных отчеств: Айдана Мурат кызы,
            # Ахметов Эльдар Рустам оглы. Учитываем маркер только в конце.
            if word in _PARTICLES:
                if (len(words) in (3, 4) and not any(initials)
                        and (not any(lowercase[:-1]) or field or names[0] or families[0])
                        and (len(words) == 3 or families[0] or field)):
                    yield 11 + len(words), start, end
                break
            if len(words) == 4:
                break
            if len(words) == 2 and not any(initials):
                if _STRONG_PATRONYM.fullmatch(words[1]) and len(words[0]) > 1:
                    yield 8, start, end
                if marked and ((names[0] and families[1]) or (names[1] and families[0])):
                    yield 6, start, end

            if len(words) == 3:
                if initials in ([True, True, False], [False, True, True]):
                    # Наличие фамильного суффикса разрешает двусмысленность
                    # в «Спросите И. А. Орлова» и при обратном порядке.
                    surname_index = 2 if initials[0] else 0
                    if words[:2] == ["д.", "р."] and not cue and marked:
                        continue
                    if not marked or families[surname_index] or field:
                        yield 8 + int(families[surname_index]), start, end
                elif not any(initials) and (
                    patronyms[2] and (names[1] or families[0] or cue)
                    and (not lowercase[0] or families[0] or field)
                    or patronyms[1] and (names[0] or families[2] or cue)
                    and (not lowercase[2] or families[2])
                ):
                    # Три слова подряд могут начинаться с должности.
                    # Предпочтительна тройка со знакомой формой фамилии.
                    family = families[0] if patronyms[2] else families[2]
                    yield 10 + int(family), start, end
            elif len(words) == 2:
                if any(initials):
                    idx = 1 if initials[0] else 0
                    if (not initials[idx] and (families[idx] or names[idx] or cue)
                            and (not marked or field)):
                        yield 5, start, end
                elif not marked and (patronyms[1] or names[0] or names[1] and families[0]
                                     or cue or families[1] and _SURNAME_CUE.search(left)):
                    yield 6, start, end
            elif not initials[0]:
                if (names[0] and (cue or not marked and word not in _AMBIGUOUS)
                        or not marked and families[0] and _SURNAME_CUE.search(left)
                        or field or cue and (raw[0].isupper() or families[0] or patronyms[0])):
                    yield 1, start, end


_lock = Lock()
_tagger = None
_error = ""


def ner_available() -> bool:
    """Лёгкая проверка наличия пакета. Веса проверяются при первом запуске."""
    if _error:
        return False
    if _tagger is not None:
        return True
    try:
        return find_spec("natasha") is not None
    except (ImportError, ValueError, OSError):
        return False


def ner_status() -> str:
    if _error:
        return _error
    if _tagger is not None:
        return "Модель Natasha загружена"
    if ner_available():
        return "Natasha установлена, загрузка при первом запуске"
    return "Natasha не установлена в этом окружении Python"


def _model_spans(text: str):
    global _tagger, _error
    with _lock:
        if _tagger is None:
            try:
                from natasha import NewsEmbedding, NewsNERTagger
                _tagger = NewsNERTagger(NewsEmbedding())
                _error = ""
            except Exception as exc:
                _error = ("Не удалось загрузить локальную модель Natasha "
                          f"({type(exc).__name__}). Проверьте установку или отключите модель.")
                raise RuntimeError(_error) from exc
        # Ограничить память на длинных документах, по возможности делить по строкам.
        found = []
        pos = 0
        while pos < len(text):
            stop = min(pos + 4096, len(text))
            if stop < len(text):
                split = text.rfind("\n", pos + 2048, stop)
                if split == -1:
                    split = text.rfind(" ", pos + 2048, stop)
                if split != -1:
                    stop = split + 1
            chunk = text[pos:stop]
            if chunk.strip():
                try:
                    for span in _tagger(chunk).spans:
                        if span.type == "PER":
                            found.append((pos + span.start, pos + span.stop))
                except Exception as exc:
                    raise RuntimeError("Natasha не смогла обработать текст. "
                                       "Попробуйте выключить модель.") from exc
            pos = stop
    return found


def find_people(text: str, use_ner: bool = False) -> list[tuple[int, int, str]]:
    """Отсортированные непересекающиеся интервалы [start, end), тип PERSON."""
    proposals = list(_candidates(text))
    if use_ner:
        for start, end in _model_spans(text):
            fragment = text[start:end].strip()
            if not fragment or _PLACE.search(text[max(0, start - 50):start]):
                continue
            if re.fullmatch(r"(?:д\.\s*р|г\.\s*р|т\.\s*д)\.?", fragment, re.I):
                continue
            if _stop(_word(fragment.split()[0])) or "\n" in fragment:
                continue
            proposals.append((7 if " " in fragment else 3, start, end))
    # Сначала полные ФИО, затем инициалы и пары, в конце одиночные слова.
    taken = bytearray(len(text))
    result = []
    for _, start, end in sorted(proposals, key=lambda p: (-p[0], p[1], -p[2])):
        if not any(taken[start:end]):
            taken[start:end] = b"\x01" * (end - start)
            result.append((start, end, "PERSON"))
    return sorted(result)
