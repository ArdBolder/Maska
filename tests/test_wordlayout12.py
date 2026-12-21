"""Многострочная замена в структуре DOCX, независимо от распознавателя."""
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from wordlayout import W, P, read_layout


def _result(text, *pairs):
    items = []
    start = 0
    out = ""
    for raw, marker in pairs:
        i = text.index(raw, start)
        out += text[start:i]
        start = i+len(raw)
        items.append(SimpleNamespace(start=i,end=start,left=len(out),right=len(out)+len(marker)))
        out += marker
    return SimpleNamespace(text=out+text[start:],items=items)


class MultilineWord(TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.source = Path(temp.name)/"in.docx"
        self.output = Path(temp.name)/"out.docx"

    def load(self, body):
        with ZipFile(self.source, "w") as z:
            z.writestr("word/document.xml",
                       f'<w:document xmlns:w="{W}"><w:body>{body}</w:body></w:document>')
        return read_layout(self.source)

    def check(self, layout, *pairs):
        result = _result(layout.text, *pairs)
        before = self.source.read_bytes()
        layout.export(self.output,result)
        self.assertEqual(self.source.read_bytes(),before)
        self.assertEqual(read_layout(self.output).text,result.text)
        with ZipFile(self.output) as z:
            xml = z.read("word/document.xml")
        for raw, marker in pairs:
            self.assertEqual(xml.count(marker.rstrip().encode()),1)
            for segment in raw.split():
                if len(segment)>4:
                    self.assertNotIn(segment.encode(),xml)
        return ET.fromstring(xml)

    def test_code_over_paragraphs(self):
        layout = self.load("""
            <w:p><w:r><w:rPr><w:b/></w:rPr><w:t>Код 📝 1245</w:t></w:r>
            <w:r><w:t>6789</w:t></w:r></w:p>
            <w:p><w:r><w:t>87452109, ответ до завтра.</w:t></w:r></w:p>""")
        root = self.check(layout,("12456789\n87452109","[КОД_1]\n"))
        self.assertEqual(len(root.findall(".//"+P+"p")),2)
        run = root.find(".//"+P+"r")
        self.assertIsNotNone(run.find(".//"+P+"b"))
        self.assertEqual(run.find(P+"t").text,"Код 📝 [КОД_1]")
        self.assertNotIn("6789",ET.tostring(root,encoding="unicode"))

    def test_address_soft_breaks_cells_and_next_item(self):
        layout = self.load("""
            <w:tbl><w:tr><w:tc><w:p><w:r><w:t>Адрес — посёлок Зелёный</w:t>
            <w:br/><w:t>улица Верхняя</w:t></w:r></w:p></w:tc>
            <w:tc><w:p><w:r><w:t>дом 28</w:t><w:tab/><w:t>квартира 4</w:t></w:r></w:p>
            <w:p><w:r><w:t>подъезд 3. Далее Петров.</w:t></w:r></w:p></w:tc>
            </w:tr></w:tbl>""")
        raw = "посёлок Зелёный\nулица Верхняя\tдом 28\tквартира 4\nподъезд 3"
        root = self.check(layout,(raw,"[АДРЕС_1]\n\t\t\n"),("Петров","[ЛИЦО_1]"))
        for tag,number in [("tc",2),("p",3),("tab",1),("br",1)]:
            self.assertEqual(len(root.findall(".//"+P+tag)),number)

    def test_consecutive_breaks_and_inline_text(self):
        layout = self.load("""
            <w:p><w:r><w:t>Начало AAAAA&#9;BBBBB</w:t><w:cr/></w:r></w:p>
            <w:p/><w:p><w:r><w:t>CCCCC — конец.</w:t></w:r></w:p>""")
        root = self.check(layout,("AAAAA\tBBBBB\n\n\nCCCCC","[СКРЫТО_1]\t\n\n\n"))
        self.assertIsNotNone(root.find(".//"+P+"cr"))
        self.assertEqual(len(root.findall(".//"+P+"p")),3)

    def test_wrong_separators_are_rejected(self):
        layout = self.load("""<w:p><w:r><w:t>AAAAA</w:t><w:tab/><w:t>BBBBB</w:t></w:r></w:p>
            <w:p><w:r><w:t>CCCCC</w:t></w:r></w:p>""")
        for marker in ("[КОД_1]","[КОД_1]\n","[КОД_1]\n\t","[КОД_1]\t\n\t"):
            with self.subTest(marker=marker):
                self.assertRaises(ValueError,layout.export,self.output,_result(layout.text,(layout.text,marker)))
                self.assertFalse(self.output.exists())
