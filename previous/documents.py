"""Импорт основного текста и экспорт нового файла без исходного контейнера."""
from io import BytesIO
from pathlib import Path
from xml.etree import ElementTree as ET
from xml.sax.saxutils import escape
from zipfile import BadZipFile, ZipFile, ZIP_DEFLATED
import re

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
P = "{" + W + "}"
MAX = 100_000


def _extract(doc):
    """Включаем основной текст и ячейки в порядке чтения. Не разыменовываем ссылки."""
    if len(doc) > 16_000_000 or b"<!DOCTYPE" in doc.replace(b"\x00", b"").upper():
        raise ValueError("Слишком большой или неподдерживаемый XML в DOCX.")
    body = ET.fromstring(doc).find(P+"body")
    if body is None:
        raise ValueError("Не найден основной текст документа.")
    skip = {P+k for k in ("del","moveFrom","drawing","pict","object","txbxContent","instrText")}
    def collect(node, depth=0):
        if depth > 80:
            raise ValueError("Слишком сложная структура DOCX.")
        if node.tag in skip:
            return ""
        if node.tag == P+"t":
            return node.text or ""
        if node.tag in (P+"br",P+"cr"):
            return "\n"
        if node.tag == P+"tab":
            return "\t"
        if node.tag == P+"noBreakHyphen":
            return "‑"
        value = "".join(collect(c,depth+1) for c in node)
        if node.tag == P+"p":
            return value+"\n"
        if node.tag == P+"tc":
            return value.removesuffix("\n")+"\t"
        if node.tag == P+"tr":
            return value.removesuffix("\t")+"\n"
        return value
    return collect(body).removesuffix("\n")


def load_text(path):
    path = Path(path)
    ext = path.suffix.lower()
    if ext == ".txt":
        if path.stat().st_size > 4*MAX+4:
            raise ValueError("Слишком большой TXT. Разделите его на части.")
        data = path.read_bytes()
        try:
            text = data.decode("utf-16" if data.startswith((b"\xff\xfe",b"\xfe\xff")) else "utf-8-sig")
        except UnicodeError:
            text = data.decode("cp1251")
    elif ext == ".docx":
        try:
            with ZipFile(path) as z:
                if z.getinfo("word/document.xml").file_size > 16_000_000:
                    raise ValueError("Слишком большой основной раздел DOCX.")
                text = _extract(z.read("word/document.xml"))
        except (KeyError, BadZipFile, ET.ParseError, RuntimeError, NotImplementedError) as error:
            raise ValueError("Не удалось открыть DOCX. Проверьте формат и наличие пароля.") from error
    else:
        raise ValueError("Поддерживаются только DOCX и TXT.")
    text = text.replace("\r\n","\n").replace("\r","\n")
    if not text.strip():
        raise ValueError("Нет доступного текста. Модуль не распознаёт сканы и изображения.")
    if len(text)>MAX or "\x00" in text:
        raise ValueError("Нужен текст длиной до 100 000 знаков без нулевых символов.")
    return text


def _new_docx(text):
    if re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]", text):
        raise ValueError("Текст содержит недопустимые символы Word. Используйте TXT.")
    text = text.replace("\r\n","\n").replace("\r","\n")
    paragraphs = []
    for line in text.split("\n"):
        parts = ['<w:t xml:space="preserve">'+escape(piece)+'</w:t>' for piece in line.split("\t")]
        paragraphs.append('<w:p><w:r>' + '<w:tab/>'.join(parts) + '</w:r></w:p>')
    body = (f'<w:document xmlns:w="{W}"><w:body>' + ''.join(paragraphs)
            + '<w:sectPr><w:pgSz w:w="11906" w:h="16838"/>'
            + '<w:pgMar w:top="1134" w:bottom="1134" w:left="1134" w:right="1134"/>'
            + '</w:sectPr></w:body></w:document>')
    buf = BytesIO()
    with ZipFile(buf,"w",ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml",
          '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
          '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
          '<Default Extension="xml" ContentType="application/xml"/>'
          '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
          '</Types>')
        z.writestr("_rels/.rels",
          '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
          '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>'
          '</Relationships>')
        z.writestr("word/document.xml",body)
    return buf.getvalue()


def save_text(path,text):
    path = Path(path)
    if not text.strip():
        raise ValueError("Нечего сохранять.")
    if path.suffix.lower()==".docx":
        payload = _new_docx(text)
    elif path.suffix.lower()==".txt":
        payload = text.encode("utf-8")
    else:
        raise ValueError("Укажите расширение .docx или .txt.")
    with path.open("xb") as f:
        f.write(payload)
