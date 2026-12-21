from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from zipfile import ZipFile
from documents import load_text, save_text, W
from engine import redact

class FileTests(TestCase):
    def setUp(self):
        temp=TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.dir=Path(temp.name)

    def test_unicode_and_spaces(self):
        for ext in ("txt","docx"):
            p=self.dir/("Результат."+ext)
            data='Справка  № 001\n\n«Учёт»\t<&>\t  👩‍💻\n'
            save_text(p,data)
            self.assertEqual(data,load_text(p))
            with self.assertRaises(FileExistsError):
                save_text(p,"замена")
            self.assertEqual(data,load_text(p))

    def test_flatten_and_strip(self):
        raw=self.dir/"анкета.docx"
        with ZipFile(raw,"w") as z:
            z.writestr("word/document.xml", f'''<w:document xmlns:w="{W}"><w:body>
              <w:p><w:r><w:t>abc@exam</w:t></w:r><w:r><w:t>ple.org</w:t></w:r>
              <w:del><w:r><w:t>секрет</w:t></w:r></w:del></w:p>
              <w:tbl><w:tr><w:tc><w:p><w:r><w:t>Тел.</w:t></w:r></w:p></w:tc>
              <w:tc><w:p><w:r><w:t>+7 (000) 222-03-23</w:t></w:r></w:p></w:tc>
              </w:tr></w:tbl></w:body></w:document>''')
            z.writestr("word/comments.xml","секрет")
            z.writestr("docProps/core.xml","секрет")
        self.assertEqual(load_text(raw),"abc@example.org\nТел.\t+7 (000) 222-03-23")
        result=self.dir/"ответ.docx"
        save_text(result,redact(load_text(raw)))
        self.assertEqual(load_text(result),"[ПОЧТА_1]\nТел.\t[ТЕЛ_1]")
        with ZipFile(result) as z:
            self.assertEqual(len(z.namelist()),3)
            self.assertFalse(any(b"example" in z.read(f) or "секрет".encode() in z.read(f)
                                 or b"222-03" in z.read(f) for f in z.namelist()))

    def test_bad_docx(self):
        p=self.dir/"скан.docx"
        p.write_bytes(b"no")
        self.assertRaises(ValueError,load_text,p)
        with ZipFile(p,"w") as z:
            z.writestr("word/document.xml",'<m/>')
        self.assertRaises(ValueError,load_text,p)

    def test_text_formats(self):
        p=self.dir/"пример.txt"
        for enc in ("cp1251","utf-16","utf-8-sig"):
            p.write_bytes("Тест\r\nтекста".encode(enc))
            self.assertEqual(load_text(p),"Тест\nтекста")
        self.assertRaises(ValueError,save_text,self.dir/"пример.pdf","проверка")
