"""Интервалы в символах Python, [начало, конец). Сеанс живёт только в памяти."""
from bisect import bisect_right
from collections import Counter
from dataclasses import dataclass
import os
import re
os.environ["OPENBLAS_NUM_THREADS"] = "1"
from structured import find_structured, check_inn, check_snils, DASHES
from review11 import signals, merge_flags, URGENT
from addresses import find_addresses
from people import find_people
import legacy

LABELS = dict(PERSON="ФИО", ADDRESS="Адрес", PHONE="Телефон", EMAIL="Почта",
              DATE="Дата рождения", PASSPORT="Паспорт", SNILS="СНИЛС", INN="ИНН", CODE="Код 16 цифр")
TOKENS = legacy.NAMES | {"CODE": "КОД", "INN": "ИНН", "MANUAL": "СКРЫТО"}
MODES = dict(D="Правила + Natasha", R="Новые правила", C="C · Контекст", B="B · Расширенный", A="A · Базовый")
Span = tuple[int,int,str]
MAX_LENGTH = 100_000


def detect(text: str, mode="R") -> list[Span]:
    if len(text) > MAX_LENGTH:
        raise ValueError("За один раз можно обработать до 100 000 знаков. Разделите текст.")
    if mode in legacy.MODES:
        return legacy.detect(text, mode)
    if mode not in MODES:
        raise ValueError("Неизвестный режим")
    if not text.strip():
        return []
    people = find_people(text, mode == "D")
    matches = list(find_structured(text)) + people
    names = {a:b for a,b,_ in people if " " in text[a:b]}
    for a,b,k in find_addresses(text):
        # В строке «Иван Петров, ул. ...» получатель может быть принят за город.
        end = names.get(a)
        if end and end < b and (gap := re.match(r"\s*,\s*", text[end:b])):
            a = end + gap.end()
        matches.append((a,b,k))
    # Длинное совпадение получает приоритет. При пересечении двух фрагментов
    # не оставляем неприкрытый хвост только из-за расхождения границ.
    out = []
    for a,b,k in sorted(set(matches), key=lambda s:(s[0], -s[1])):
        if out and a < out[-1][1]:
            i,j,old = out[-1]
            if b > j:
                out[-1] = (i,b,k if (b-a > j-i) else old)
        else:
            out.append((a,b,k))
    return out


@dataclass(frozen=True)
class Item:
    start: int
    end: int
    label: str
    left: int
    right: int
    checksum: bool | None = None


@dataclass
class Result:
    text: str
    items: list[Item]
    flags: list[Span]     # Координаты в выведенном тексте.
    source_flags: list[Span]

    @property
    def urgent(self):
        return sum(msg.startswith(URGENT) for a,b,msg in self.flags)

    @property
    def counts(self):
        return Counter(x.label for x in self.items)


class Session:
    """Исходник, кэш распознавания, список ручных решений и снятие последнего решения."""
    def __init__(self, text, mode="R"):
        self.source = text
        self.mode = mode
        self.automatic = detect(text, mode)
        self.enabled = set(LABELS)
        self.actions = []

    def change(self, a, b, hide=True):
        if not (0 <= a < b <= len(self.source)) or not self.source[a:b].strip():
            raise ValueError("Выделите фрагмент исходного текста.")
        if hide:
            self.actions.append((a,b,True))
        else:
            items = [s for s in self.selected() if s[0] < b and s[1] > a]
            if not items:
                raise ValueError("Выберите уже скрытый фрагмент.")
            self.actions.append((items[0][0],items[-1][1],False))

    def undo(self):
        if self.actions:
            self.actions.pop()

    def selected(self):
        spans = [s for s in self.automatic if s[2] in self.enabled]
        for a,b,hide in self.actions:
            # Укрытие части уже скрытого значения не должно раскрыть его остаток.
            overlap = [(i,j,k) for i,j,k in spans if i < b and j > a]
            spans = [(i,j,k) for i,j,k in spans if i >= b or j <= a]
            if hide:
                spans.append((min([a]+[x[0] for x in overlap]),
                              max([b]+[x[1] for x in overlap]), "MANUAL"))
                spans.sort()
        return spans

    def render(self, keep_breaks=False):
        t = self.source
        reserved = set(re.findall(r"\[[А-ЯЁ]+_\d+\]", t))
        parts, items, lookup = [], [], {}
        cnt = Counter()
        last = pos = 0
        for a,b,k in self.selected():
            raw = t[a:b]
            key = k,(" ".join(raw.casefold().split()) if k=="PERSON" else raw)
            if key not in lookup:
                while True:
                    cnt[k] += 1
                    token = f"[{TOKENS[k]}_{cnt[k]}]"
                    if token not in reserved:
                        break
                lookup[key] = token
            token = lookup[key]
            if keep_breaks:
                # При экспорте в Word переносы и границы ячеек должны сохраниться
                # даже внутри одной многострочной замены.
                token += "".join(c for c in raw if c in "\t\n")
            parts.extend((t[last:a],token))
            pos += a-last
            valid = None
            if k in ("SNILS","INN"):
                valid = (check_inn if k=="INN" else check_snils)(raw.translate(DASHES))
            items.append(Item(a,b,k,pos,pos+len(token),valid))
            last = b
            pos += len(token)
        parts.append(t[last:])
        text = "".join(parts)
        candidates = list(signals(t, items))
        # Для отключённых категорий и восстановленных фрагментов предупреждаем
        # даже тогда, когда эвристика второго прохода не знает эту форму.
        candidates.extend((i,j,"Открытая категория · "+LABELS[k])
                          for i,j,k in self.automatic if k not in self.enabled)
        candidates.extend((i,j,"Восстановлено вручную") for i,j,h in self.actions if not h)
        src, dst = [], []
        ends = [s.end for s in items]
        for a,b,reason in merge_flags(t,candidates):
            n = bisect_right(ends,a)
            while a < b:
                offset = items[n-1].right-items[n-1].end if n else 0
                limit = min(b,items[n].start) if n < len(items) else b
                if limit > a and t[a:limit].strip(" ()-+,.№\r\n\t"):
                    src.append((a,limit,reason))
                    dst.append((a+offset,limit+offset,reason))
                if n == len(items) or limit == b:
                    break
                a = items[n].end
                n += 1
        return Result(text,items,dst,src)


def redact(text, mode="R"):
    return Session(text, mode).render().text
