import unittest
from engine import Session, detect, redact

class Extensions(unittest.TestCase):
    def assert_group(self,t,k,expected):
        self.assertEqual([t[a:b] for a,b,c in detect(t) if k==c],expected,t)

    def test_short_dates(self):
        for cue in ["д/р", "д.р.", "Д-Р", "дата рожения", "дату рождения", "день, месяц и год рождения"]:
            for date in ("07.05.78","8/2/1977","15 11 2008","1 2 1990","1990 11 02"):
                self.assert_group(cue+" "+date, "DATE",[date])

    def test_year_in_words(self):
        for date in ("семьдесят третьем","тысяча девятьсот тридцать седьмом",
                     "две тысячи девятом", "двухтысячном"):
            self.assert_group("Он родился в "+date+" году.","DATE",[date])
        self.assert_group("План составлен в семьдесят третьем году.", "DATE",[])

    def test_date_order(self):
        self.assert_group("Родился 1972 г., 25 октября.","DATE",["1972 г., 25 октября"])
        self.assert_group("Родилась 11 мая 1946 года, в паспорте указано 10 мая 1946 года.",
                          "DATE",["11 мая 1946","10 мая 1946"])
        self.assert_group("Родился 08.04.1961, в паспорте указана дата выдачи 04.08.2020.",
                          "DATE",["08.04.1961"])
        self.assert_group("Курьер 1969 года рождения, записан к врачу на 14.03.2025.",
                          "DATE",["1969"])
        self.assert_group("День рождения издательства 13.03.2024.", "DATE",[])

    def test_compact_number_formats(self):
        for n in ("0000 1111 2222 3333","0000.1111.2222.3333","00001111\n22223333","0000-1111-\u00a02222-3333"):
            self.assert_group("Личный идентификатор:\n"+n,"CODE",[n])
        self.assert_group("Первая заявка 00001111\n22223333","CODE",[])
        self.assert_group("Номер партии 0000.1111.2222.3333","CODE",[])
        self.assert_group("Паспорт РФ 00 31/123456", "PASSPORT",["00 31/123456"])
        self.assert_group("Серия/номер: 0011 / 123456", "PASSPORT",["0011 / 123456"])
        self.assert_group("Паспорт изделия 0031 123456", "PASSPORT",[])
        self.assert_group("Личный код 11112222333344445", "CODE",[])

    def test_names(self):
        self.assert_group("привет, это костя, я вам писал", "PERSON", ["костя"])
        self.assert_group("Заявитель де Романов Илья Витальевич.", "PERSON",["де Романов Илья Витальевич"])
        self.assert_group("Добрый вечер, Маруся!", "PERSON",["Маруся"])
        self.assert_group("Сведения о заявителе: Кулиш Мирослав Тимофеевич.", "PERSON",
                          ["Кулиш Мирослав Тимофеевич"])
        self.assert_group("Поля из анкеты. Вера в будущее.", "PERSON",[])

    def test_addresses(self):
        self.assert_group("Домашний адрес: синий переулок д 9 кв 1", "ADDRESS",["синий переулок д 9 кв 1"])
        self.assert_group("Живу в Красноярске на улице Весенней, 4, флигель 2.","ADDRESS",
                          ["Красноярске на улице Весенней, 4, флигель 2"])
        self.assert_group("Курьеру: г. Листоград,\nул. Песчаная, д. 15,\nкв. 4.\nДата 24.07.2002.",
                          "ADDRESS",["г. Листоград,\nул. Песчаная, д. 15,\nкв. 4"])

    def test_render_soft_breaks(self):
        s=Session("Код 00001111\n22223333. Контакт test@example.org.")
        self.assertEqual(s.render().text,"Код [КОД_1]. Контакт [ПОЧТА_1].")
        r=s.render(keep_breaks=True)
        self.assertEqual(r.text,"Код [КОД_1]\n. Контакт [ПОЧТА_1].")
        self.assertEqual(r.text[r.items[1].left:r.items[1].right],"[ПОЧТА_1]")

if __name__=="__main__":
    unittest.main()
