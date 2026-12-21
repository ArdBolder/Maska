"""Проверка с помощью стандартной библиотеки, без Word и модели распознавания."""
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase
import xml.etree.ElementTree as ET
from zipfile import ZipFile
from wordlayout import W, P, R, REL, read_layout


def _result(source, *replacements):
    result = ""
    pos = 0
    items = []
    for raw, token in replacements:
        start = source.index(raw,pos)
        end = start+len(raw)
        result += source[pos:start]
        items.append(SimpleNamespace(start=start,end=end,left=len(result),right=len(result)+len(token)))
        result += token
        pos = end
    return SimpleNamespace(items=items,text=result+source[pos:])


class TestWordLayout(TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name)/"Исходник.docx"
        self.out = Path(temp.name)/"Выгрузка.docx"

    def make(self, body, parts=None):
        with ZipFile(self.path,"w") as z:
            z.writestr("word/document.xml",f'<w:document xmlns:w="{W}" xmlns:r="{R}"><w:body>{body}</w:body></w:document>')
            for name,xml in (parts or {}).items():
                z.writestr(name,xml)
        return read_layout(self.path)

    def test_format_with_split_runs_and_multiple_edits(self):
        layout = self.make('''
            <w:p><w:pPr><w:jc w:val="center"/></w:pPr>
            <w:r><w:rPr><w:b/><w:color w:val="224466"/></w:rPr><w:t>📄 Эл. почта abc@exa</w:t></w:r>
            <w:r><w:rPr><w:i/></w:rPr><w:t>mple</w:t></w:r>
            <w:r><w:rPr><w:u w:val="single"/></w:rPr><w:t>.org или b@example.org, тел. 0000000.</w:t></w:r></w:p>
            <w:sectPr><w:pgSz w:w="11906" w:h="16838"/><w:pgMar w:left="1030" w:right="1030"/></w:sectPr>''')
        src = self.path.read_bytes()
        res = _result(layout.text,("abc@example.org","[ПОЧТА_1]"), ("b@example.org","[ПОЧТА_2]"),("0000000","[ТЕЛ_1]"))
        layout.export(self.out,res)
        self.assertEqual(src,self.path.read_bytes())
        self.assertEqual(read_layout(self.out).text,res.text)
        with ZipFile(self.out) as z:
            xml = z.read("word/document.xml")
            self.assertFalse(any(v in xml for v in (b"abc@",b"b@",b"mple",b"0000000")))
            root = ET.fromstring(xml)
            self.assertEqual(root.find(".//"+P+"jc").get(P+"val"),"center")
            self.assertEqual(root.find(".//"+P+"pgMar").get(P+"left"),"1030")
            self.assertEqual(root.find(".//"+P+"t").text,"📄 Эл. почта [ПОЧТА_1]")
            self.assertIsNotNone(root.find(".//"+P+"b"))
            self.assertIsNotNone(root.find(".//"+P+"u"))
        self.assertRaises(FileExistsError,layout.export,self.out,res)
        another = self.path.with_name("Другая.docx")
        layout.export(another,_result(layout.text))
        self.assertEqual(read_layout(another).text,layout.text)

    def test_headers_tables_list_and_styles(self):
        parts = {
            "word/_rels/document.xml.rels":f'''<Relationships xmlns="{REL}">
            <Relationship Id="rId1" Type="{R}/header" Target="header5.xml"/>
            <Relationship Id="rId7" Type="{R}/footer" Target="/word/footer3.xml"/>
            <Relationship Id="rId8" Type="{R}/image" TargetMode="External" Target="https://example.org/private"/>
            </Relationships>''',
            "word/header5.xml":f'<w:hdr xmlns:w="{W}"><w:p><w:r><w:t>Шапка 204688</w:t></w:r></w:p></w:hdr>',
            "word/footer3.xml":f'''<w:ftr xmlns:w="{W}"><w:p><w:r><w:t>Контакты 567400</w:t></w:r>
            <w:fldSimple w:instr=" PAGE "><w:r><w:t>99</w:t></w:r></w:fldSimple></w:p></w:ftr>''',
            "word/styles.xml":f'''<w:styles xmlns:w="{W}"><w:style w:styleId="privateName" w:type="paragraph">
            <w:name w:val="privateName"/><w:rPr><w:sz w:val="26"/></w:rPr></w:style></w:styles>''',
            "word/numbering.xml":f'''<w:numbering xmlns:w="{W}">
            <w:abstractNum w:abstractNumId="1"><w:lvl w:ilvl="0"><w:numFmt w:val="decimal"/>
            <w:lvlText w:val="%1."/></w:lvl></w:abstractNum>
            <w:num w:numId="2"><w:abstractNumId w:val="1"/></w:num></w:numbering>''',
        }
        layout = self.make('''
            <w:p><w:pPr><w:pStyle w:val="privateName"/><w:numPr><w:numId w:val="2"/></w:numPr></w:pPr>
            <w:r><w:t>Запись</w:t></w:r></w:p><w:tbl><w:tr>
            <w:tc><w:p><w:r><w:t>Номер</w:t></w:r></w:p></w:tc>
            <w:tc><w:p><w:r><w:t>401233</w:t></w:r></w:p></w:tc></w:tr></w:tbl>
            <w:sectPr><w:headerReference r:id="rId1" w:type="default"/>
            <w:footerReference r:id="rId7" w:type="default"/></w:sectPr>''',parts)
        self.assertEqual(layout.text,"Запись\nНомер\t401233\nШапка 204688\nКонтакты 567400")
        res = _result(layout.text,("401233","[1]"),("204688","[2]"),("567400","[3]"))
        layout.export(self.out,res)
        self.assertEqual(read_layout(self.out).text,res.text)
        with ZipFile(self.out) as z:
            data = b"\n".join(z.read(p) for p in z.namelist())
            for value in (b"private",b"401233",b"204688",b"567400"):
                self.assertNotIn(value,data)
            for value in (b"tbl",b"headerReference",b"footerReference",b" PAGE ",b"%1.",b"SafeStyle",b"26"):
                self.assertIn(value,data)

    def test_hidden_metadata_and_reviews(self):
        parts = {"word/media/private.png":"private","customXml/item1.xml":"private",
                 "word/comments.xml":"private","docProps/core.xml":"private"}
        layout = self.make('''
            <w:p w:rsidR="private"><w:r><w:t>Слово</w:t></w:r>
            <w:hyperlink r:id="private"><w:r><w:t> ссылка</w:t></w:r></w:hyperlink>
            <w:r><w:instrText> INCLUDETEXT private </w:instrText></w:r>
            <w:r><w:rPr><w:vanish/></w:rPr><w:t>private</w:t></w:r>
            <w:ins w:author="private"><w:r><w:t> принято</w:t></w:r></w:ins>
            <w:del w:author="private"><w:r><w:delText>private</w:delText></w:r></w:del>
            <w:r><w:drawing><w:t>private</w:t></w:drawing></w:r></w:p>''',parts)
        self.assertEqual(layout.text,"Слово ссылка принято")
        layout.export(self.out,_result(layout.text))
        with ZipFile(self.out) as z:
            self.assertEqual(len(z.namelist()),3)
            self.assertFalse(any(b"private" in z.read(p) for p in z.namelist()))

    def test_guard_mismatched_text_and_structure(self):
        layout = self.make("<w:p><w:r><w:t>Ян</w:t></w:r></w:p><w:p><w:r><w:t>Юг</w:t></w:r></w:p>")
        self.assertRaises(ValueError,layout.export,self.out,_result(layout.text,(layout.text,"[1]")))
        self.assertRaises(ValueError,layout.export,self.out,_result("Другой текст"))
        self.assertFalse(self.out.exists())

    def test_empty_or_unsupported(self):
        self.assertRaises(ValueError,self.make,"<w:p/>")
        with ZipFile(self.path,"w") as z:
            z.writestr("word/document.xml",'<!DOCTYPE t><x/>')
        self.assertRaises(ValueError,read_layout,self.path)
