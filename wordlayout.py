"""Импорт Word с картой видимого текста. При записи строится новый пакет OOXML.

В результате нет исходных ZIP-элементов. Оставляем только явно разрешённые
элементы разметки Word, переносим каждый отображаемый символ через карту.
"""
from __future__ import annotations

from copy import deepcopy
from io import BytesIO
from pathlib import Path
import re
import xml.etree.ElementTree as ET
from zipfile import ZipFile, BadZipFile, ZIP_DEFLATED

from documents import P, W, MAX

R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
REL = "http://schemas.openxmlformats.org/package/2006/relationships"
CT = "http://schemas.openxmlformats.org/package/2006/content-types"
CONTENT = "application/vnd.openxmlformats-officedocument.wordprocessingml."
RID = "{" + R + "}id"
SPACE = "{http://www.w3.org/XML/1998/namespace}space"
ET.register_namespace("w", W)
ET.register_namespace("r", R)

# Разрешённые потомки контейнеров. Встроенные объекты, инструкции полей,
# история правок, коды ссылок и произвольные XML-атрибуты не копируются.
_CHILDREN = {
    "body": {"p", "tbl", "sectPr"},
    "hdr": {"p", "tbl"}, "ftr": {"p", "tbl"},
    "tbl": {"tblPr", "tblGrid", "tr"},
    "tr": {"trPr", "tc", "tblPrEx"}, "tc": {"tcPr", "p", "tbl"},
    "p": {"pPr", "r"}, "r": {"rPr", "t", "tab", "br", "cr", "noBreakHyphen"},
}
_UNWRAP = {"ins", "moveTo", "hyperlink", "smartTag", "customXml", "sdt", "sdtContent", "fldSimple", "dir", "bdo"}
_PROPS = set("""
docDefaults rPrDefault pPrDefault pPr rPr tblPr trPr tcPr tblPrEx tblGrid gridCol
basedOn next link qFormat uiPriority semiHidden unhideWhenUsed tblStylePr
pStyle rStyle tblStyle keepNext keepLines pageBreakBefore widowControl numPr
ilvl numId suppressLineNumbers pBdr top bottom left right insideH insideV between
start end bar shd tabs tab suppressAutoHyphens bidi contextualSpacing
snapToGrid spacing ind jc textAlignment outlineLvl mirrorIndents
rFonts b bCs i iCs caps smallCaps strike dstrike outline shadow emboss imprint
color w kern position sz szCs highlight u bdr vertAlign rtl cs
tblW tblCellSpacing tblInd tblBorders tblLayout tblCellMar tblLook
tblStyleRowBandSize tblStyleColBandSize cantSplit trHeight tblHeader tcW gridSpan
vMerge hMerge tcBorders noWrap tcMar textDirection tcFitText vAlign hideMark
gridBefore gridAfter wBefore wAfter
sectPr type pgSz pgMar pgBorders pgNumType cols col titlePg docGrid
headerReference footerReference evenAndOddHeaders mirrorMargins defaultTabStop
abstractNum multiLevelType lvl numFmt lvlRestart suff lvlText lvlJc num
abstractNumId lvlOverride startOverride
""".split())
_STYLE_REFS = {"basedOn", "next", "link", "pStyle", "rStyle", "tblStyle"}
# Свойства со свободным текстом (например, имя стиля) обрабатываются особо.
_FONTS = {s.lower(): s for s in (
    "Times New Roman", "Arial", "Arial Narrow", "Calibri", "Calibri Light", "Cambria",
    "Cambria Math", "Aptos", "Aptos Display", "Aptos Narrow", "Courier New", "Consolas",
    "Segoe UI", "Verdana", "Tahoma", "Georgia", "Garamond", "Trebuchet MS", "Symbol",
    "Wingdings", "Book Antiqua", "Comic Sans MS", "Century Gothic", "Open Sans", "Roboto",
    "Liberation Serif", "Liberation Sans", "DejaVu Sans", "Noto Sans", "Noto Serif",
)}
_BUILTIN_STYLE = re.compile(
    r"Normal|DefaultParagraphFont|TableNormal|TableGrid|NoList|Title|Subtitle|Caption|Header|Footer|"
    r"Heading[1-9](?:Char)?|List(?:Paragraph|Bullet|Number|Continue)?[2-5]?|BodyText[23]?|"
    r"TOC[1-9]|Quote|IntenseQuote|Strong|Emphasis|Hyperlink")
_NUM_ATTR = set("""
w h top bottom left right header footer gutter start end before after line
space sz pos hanging firstLine firstLineChars hangingChars leftChars rightChars
beforeLines afterLines num linePitch charSpace ilvl abstractNumId numId
""".split())
_OPTIONS = set("""
auto nil none 0 1 true false on off single double dotted dashed dashSmallGap
dotDash dotDotDash triple thick wave thickThinSmallGap thinThickSmallGap
thinThickMediumGap thickThinMediumGap threeDEmboss threeDEngrave inset outset
left right start end center both justify distribute num decimal bar clear
exact atLeast default atMost thick fixed autofit pct dxa continuous restart
large off first even normal oddPage evenPage nextPage nextColumn
portrait landscape top bottom middle baseline subscript superscript
page column textWrapping all text horizontal vertical
lrTb tbRl btLr lrTbV tbRlV tbLrV lines linesAndChars snapToChars
paragraph character table numbering firstRow lastRow firstCol lastCol
band1Vert band2Vert band1Horz band2Horz nwCell neCell swCell seCell wholeTable
multilevel singleLevel hybridMultilevel bullet upperRoman lowerRoman upperLetter lowerLetter
decimalZero ordinal cardinalText ordinalText russianLower russianUpper tab space nothing
dot hyphen underscore heavy light black blue cyan green magenta red yellow white darkBlue
darkCyan darkGreen darkMagenta darkRed darkYellow darkGray lightGray
majorAscii minorAscii majorHAnsi minorHAnsi majorEastAsia minorEastAsia majorBidi minorBidi
""".split())
_TOKEN_ATTR = set("""
val type orient lineRule hRule leader clear firstRow lastRow firstColumn lastColumn
noHBand noVBand equalWidth sep beforeAutospacing afterAutospacing color fill
asciiTheme hAnsiTheme eastAsiaTheme cstheme fmt display offsetFrom
""".split())
_NUMBER = re.compile(r"-?\d{1,7}(?:\.\d{1,3}%)?")
_HEX = re.compile(r"[\da-fA-F]{4}(?:[\da-fA-F]{2})?")


def _name(el):
    return el.tag[len(P):] if el.tag.startswith(P) else ""


def _on(node):
    return node is not None and node.get(P+"val") not in {"0","off","false"}


def _attributes(el, kind, styles):
    """Копируем числовые, логические и известные перечислимые параметры."""
    attrs = {}
    for key, value in el.attrib.items():
        if not key.startswith(P):
            continue
        name = key[len(P):]
        if kind in _STYLE_REFS and name == "val":
            if value in styles:
                attrs[key] = styles[value]
        elif kind == "lvlText" and name == "val":
            # Не допускаем произвольных подписей в маске нумерованного списка.
            attrs[key] = value if re.fullmatch(r"(?:%[1-9]|[(). /–—•·\-:\uf0b7]){1,25}",value) else "•"
        elif kind == "rFonts" and name in {"ascii","hAnsi","cs","eastAsia"}:
            if value.lower() in _FONTS:
                attrs[key] = _FONTS[value.lower()]
        elif name in _NUM_ATTR and _NUMBER.fullmatch(value):
            attrs[key] = value
        elif name in _TOKEN_ATTR and (value in _OPTIONS or _NUMBER.fullmatch(value)
                or name in {"color","fill","val"} and _HEX.fullmatch(value)):
            attrs[key] = value
    return attrs


def _hidden(rpr):
    return rpr is not None and any(_on(rpr.find(P+k)) for k in ("vanish","webHidden","specVanish"))


class _Import:
    def __init__(self, z):
        self.z = z
        self.budget = 26_000_000
        self.parts = {}
        self.headers = {}
        self.styles = {}
        self.hidden_styles = set()
        self.targets = {}
        self.omitted = False

    def xml(self, path, optional=False):
        if optional and path not in self.z.NameToInfo:
            return None
        size = self.z.getinfo(path).file_size
        self.budget -= size
        if size > 16_000_000 or self.budget < 0:
            raise ValueError("Слишком большой объём XML в DOCX.")
        raw = self.z.read(path)
        if b"<!DOCTYPE" in raw.replace(b"\x00", b"").upper():
            raise ValueError("Документы Word с DTD не поддерживаются.")
        return ET.fromstring(raw)

    def prop(self, el, depth=0):
        if depth > 52:
            raise ValueError("Слишком сложное оформление документа.")
        name = _name(el)
        if name not in _PROPS:
            return None
        if name in ("headerReference","footerReference"):
            target = self.targets.get(el.get(RID))
            if target is None or not target.startswith(name[:-9]):
                return None
            if target not in self.headers:
                self.headers[target] = name[:-9]+str(len(self.headers)+1)+".xml"
            role = el.get(P+"type")
            return ET.Element(P+name, {RID:_rid(self.headers[target]),
                                      P+"type":role if role in {"even","first"} else "default"})
        attrs = _attributes(el,name,self.styles)
        if name in _STYLE_REFS and P+"val" not in attrs:
            return None
        if P+"val" in el.attrib and not attrs and name not in {"b","i","bCs","iCs","keepNext"}:
            return None
        dst = ET.Element(P+name,attrs)
        for c in el:
            sub = self.prop(c,depth+1)
            if sub is not None:
                dst.append(sub)
        return dst

    def style_part(self, root):
        """Переименовываем пользовательские стили и все обращения к ним."""
        dest = ET.Element(P+"styles")
        desc = {}
        for s in root.findall(P+"style"):
            sid = s.get(P+"styleId")
            if sid and sid not in desc:
                desc[sid] = s
                self.styles[sid] = sid if _BUILTIN_STYLE.fullmatch(sid) else f"SafeStyle{len(desc)}"
        for sid,src in desc.items():
            cur = src
            for _ in range(30):
                if _hidden(cur.find(P+"rPr")):
                    self.hidden_styles.add(sid)
                    break
                prev = cur.find(P+"basedOn")
                if prev is None or prev.get(P+"val") not in desc:
                    break
                cur = desc[prev.get(P+"val")]
        defaults = root.find(P+"docDefaults")
        if defaults is not None:
            dest.append(self.prop(defaults))
        for sid,s in desc.items():
            safe = self.styles[sid]
            kind = s.get(P+"type","paragraph")
            if kind not in ("paragraph","character","table","numbering"):
                continue
            attrs = {P+"type":kind,P+"styleId":safe}
            if s.get(P+"default") in ("1","true","on"):
                attrs[P+"default"]="1"
            style = ET.SubElement(dest,P+"style",attrs)
            # Встроенные стили сохраняют стандартные имена Word.
            title = re.sub(r"([a-z])([A-Z0-9])",r"\1 \2",safe)
            if safe.startswith("Heading"):
                title = title.lower()
            ET.SubElement(style,P+"name",{P+"val":title})
            for c in s:
                sub = self.prop(c)
                if sub is not None:
                    style.append(sub)
        self.parts["styles.xml"] = dest

    def read(self):
        main = self.xml("word/document.xml")
        body = main.find(P+"body")
        if body is None:
            raise ValueError("Не найден основной текст Word.")
        rels = self.xml("word/_rels/document.xml.rels", True)
        if rels is not None:
            for rel in rels:
                target = rel.get("Target","").removeprefix("/word/")
                if rel.get("TargetMode","Internal") == "Internal" and re.fullmatch(r"(?:header|footer)\d{1,6}\.xml",target):
                    if "word/"+target in self.z.NameToInfo:
                        self.targets[rel.get("Id","")] = target

        styles = self.xml("word/styles.xml", True)
        if styles is not None:
            self.style_part(styles)
        for name, kinds in (("settings",{"evenAndOddHeaders","mirrorMargins","defaultTabStop"}),
                            ("numbering",{"abstractNum","num"})):
            src = self.xml("word/"+name+".xml", True)
            if src is not None:
                dst = ET.Element(P+name)
                for node in src:
                    if _name(node) in kinds:
                        dst.append(self.prop(node))
                if len(dst):
                    self.parts[name+".xml"] = dst
        doc = ET.Element(P+"document")
        self.content(body,ET.SubElement(doc,P+"body"))
        self.parts["document.xml"] = doc
        for original,safe in list(self.headers.items()):
            src = self.xml("word/"+original)
            dst = ET.Element(P+("hdr" if safe.startswith("header") else "ftr"))
            self.content(src,dst)
            self.parts[safe] = dst
        return WordLayout(self.parts,self.omitted)

    def content(self,src,dst,depth=0):
        if depth > 80:
            raise ValueError("Слишком сложная структура Word.")
        parent = _name(dst)
        field = None
        for el in src:
            name = _name(el)
            if name in _UNWRAP:
                if name == "fldSimple" and _pagecode(el.get(P+"instr","")):
                    _page(dst,_pagecode(el.get(P+"instr","")))
                else:
                    self.content(el,dst,depth+1)
                continue
            if name not in _CHILDREN[parent]:
                if name in {"drawing","pict","object","footnoteReference","endnoteReference","altChunk","txbxContent"}:
                    self.omitted = True
                continue
            if name in {"p","r"}:
                props = el.find(P+name+"Pr")
                ref = props.find(P+name+"Style") if props is not None else None
                if ref is not None and ref.get(P+"val") in self.hidden_styles:
                    self.omitted = True
                    continue
                if name == "r":
                    if _hidden(props):
                        self.omitted = True
                        continue
                    fld = el.find(P+"fldChar")
                    field_kind = fld.get(P+"fldCharType") if fld is not None else None
                    if field_kind=="begin":
                        field = ""
                    elif field_kind=="separate" and field is not None:
                        code = _pagecode(field)
                        field = None if not code else code
                        if code:
                            _page(dst,code)
                    elif field_kind=="end":
                        field = None
                    elif field is not None:
                        instruction = el.find(P+"instrText")
                        if instruction is not None:
                            field += (instruction.text or "")[:128]
                        continue
            if name in _CHILDREN:
                child = ET.SubElement(dst,P+name)
                self.content(el,child,depth+1)
                if name=="tc" and (not len(child) or _name(child[-1])!="p"):
                    ET.SubElement(child,P+"p")
            elif name in ("t","noBreakHyphen"):
                val = "‑" if name=="noBreakHyphen" else (el.text or "")
                ET.SubElement(dst,P+"t",{SPACE:"preserve"}).text = val.replace("\r\n","\n").replace("\r","\n")
            elif name in ("br","cr","tab"):
                ET.SubElement(dst,P+name,_attributes(el,name,self.styles))
            else:
                node = self.prop(el)
                if node is not None:
                    dst.append(node)


def _pagecode(instruction):
    m = re.fullmatch(r"\s*(PAGE|NUMPAGES)(?:\s+\\\*\s+(?:MERGEFORMAT|ARABIC))*\s*",instruction,re.I)
    return m[1].upper() if m else ""


def _page(dst,code):
    # Пересоздаём только безопасные системные поля без исходной инструкции.
    f = ET.SubElement(dst,P+"fldSimple",{P+"instr":" "+code+" ",P+"dirty":"true"})
    ET.SubElement(ET.SubElement(f,P+"r"),P+"t").text = "1"


def _stream(node):
    """Пары (узел, текст). У структурных разделителей нет собственного узла."""
    name = _name(node)
    if name=="r":
        for runpart in node:
            typ = _name(runpart)
            if typ=="t" and runpart.text:
                yield runpart,runpart.text
            elif typ in {"br","cr","tab"}:
                yield runpart,"\t" if typ=="tab" else "\n"
        return
    sep = {"body":"\n","hdr":"\n","ftr":"\n","tc":"\n","tbl":"\n","tr":"\t"}.get(name)
    first = True
    for part in node:
        if _name(part) not in _CHILDREN:
            continue
        if not first and sep:
            yield None,sep
        first = False
        yield from _stream(part)


def _flow(parts):
    yield from _stream(parts["document.xml"].find(P+"body"))
    for root in parts.values():
        if _name(root) in {"hdr","ftr"}:
            chunks = list(_stream(root))
            if chunks:
                yield None,"\n"
                yield from chunks


def _project(parts):
    return "".join(raw for _,raw in _flow(parts))


def _edits(source,result):
    """Разделители остаются в исходных узлах Word. Метка нужна один раз."""
    last = 0
    for span in result.items:
        a,b = span.start,span.end
        if not (last<=a<b<=len(source) and 0<=span.left<span.right<=len(result.text)):
            raise ValueError("Некорректные границы замены.")
        last = b
        raw = source[a:b]
        token = result.text[span.left:span.right]
        marker = token.rstrip("\n\t")
        if not marker or re.search(r"[\n\t]",marker) or raw[0] in "\n\t":
            raise ValueError("Начните выделение с текста внутри абзаца или ячейки.")
        if token[len(marker):] != "".join(re.findall(r"[\n\t]",raw)):
            raise ValueError("Границы строк в замене изменились. Заново обработайте исходный DOCX или сохраните TXT.")
        # Пропускаем структурные переходы, w:br, w:cr, w:tab и разделители
        # внутри w:t. У последующих участков стираем только содержимое.
        for part in re.finditer(r"[^\n\t]+",raw):
            yield a+part.start(), a+part.end(), marker
            marker = ""


def _apply(parts,result):
    """Заменяем интервалы на границах Unicode. Метка принимает стиль первого знака."""
    spans = _edits(_project(parts),result)
    item = next(spans,None)
    pos = 0
    for node,s in list(_flow(parts)):
        limit = pos+len(s)
        cursor = pos
        chunks = []
        while item is not None and item[0] < limit:
            a,b,token = item
            if node is None:
                raise ValueError("Одна замена пересекает абзацы или ячейки. Скрывайте их отдельно или сохраните TXT.")
            if a>=pos:
                chunks.extend([s[cursor-pos:a-pos],token])
            cursor = b
            if cursor>limit:
                break
            item = next(spans,None)
        if cursor>pos:
            chunks.append(s[cursor-pos:])
            node.tag = P+"t"
            node.attrib = {SPACE:"preserve"}
            node.text = "".join(chunks)
        pos = limit
    if item is not None or _project(parts)!=result.text:
        raise ValueError("Текст Word изменился. Откройте исходный файл заново или сохраните TXT.")


def _rid(name):
    return "rId"+name.split(".")[0]


def _xml(root):
    return ET.tostring(root,encoding="utf-8",xml_declaration=True)


def _package(parts):
    """Новый список связей и содержимого. Ни одна связь не ведёт наружу."""
    buf = BytesIO()
    main = ET.Element("Relationships",xmlns=REL)
    ET.SubElement(main,"Relationship",Id="rId1",Type=R+"/officeDocument",Target="word/document.xml")
    links = ET.Element("Relationships",xmlns=REL)
    types = ET.Element("Types",xmlns=CT)
    ET.SubElement(types,"Default",Extension="rels",ContentType="application/vnd.openxmlformats-package.relationships+xml")
    ET.SubElement(types,"Default",Extension="xml",ContentType="application/xml")
    with ZipFile(buf,"w",ZIP_DEFLATED) as z:
        for name,root in parts.items():
            typ = re.sub(r"\d*\.xml$","",name)
            suffix = "document.main" if typ=="document" else typ
            ET.SubElement(types,"Override",PartName="/word/"+name,ContentType=CONTENT+suffix+"+xml")
            if typ!="document":
                ET.SubElement(links,"Relationship",Id=_rid(name),Type=R+"/"+typ,Target=name)
            z.writestr("word/"+name,_xml(root))
        z.writestr("_rels/.rels",_xml(main))
        if len(links):
            z.writestr("word/_rels/document.xml.rels",_xml(links))
        z.writestr("[Content_Types].xml",_xml(types))
    return buf.getvalue()


class WordLayout:
    def __init__(self,parts,omitted):
        self._parts = parts
        self.text = _project(parts)
        if not self.text.strip():
            raise ValueError("Нет доступного текста. Для сканов требуется распознавание изображений.")
        if len(self.text)>MAX:
            raise ValueError("Документ содержит более 100 000 знаков. Разделите его на части.")
        count = sum(_name(p) in {"hdr","ftr"} and any(_stream(p)) for p in parts.values())
        self.notes = "DOCX с оформлением. " + (f"Колонтитулы в конце ({count}). " if count else "")
        self.notes += ("Есть пропущенные объекты. " if omitted else "") + "Без изображений, сносок, комментариев и вложений."

    def export(self,path,result):
        path = Path(path)
        if path.suffix.lower()!=".docx":
            raise ValueError("Для сохранения оформления укажите расширение .docx.")
        if not result.text.strip():
            raise ValueError("Нет текста для сохранения.")
        parts = deepcopy(self._parts)
        _apply(parts,result)
        payload = _package(parts)
        with path.open("xb") as out:
            out.write(payload)


def read_layout(path) -> WordLayout:
    """В памяти остаётся очищенный каркас разметки, исходный файл закрывается."""
    try:
        with ZipFile(path) as z:
            return _Import(z).read()
    except (BadZipFile,ET.ParseError,KeyError,RuntimeError,NotImplementedError,LookupError) as exc:
        raise ValueError("Не удалось прочитать DOCX. Проверьте формат и наличие пароля.") from exc
