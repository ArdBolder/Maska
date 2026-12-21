import unittest
from birthdates import dates_in_context
from engine import Session, detect, redact
from review11 import URGENT


class BirthTests(unittest.TestCase):
    def test_reverse_order(self):
        for d in ("1994.08.23","1994/8/23","1994-08-23","23.VIII.1994","23 авг. 1994",
                  "двадцать третьего августа 1994 года","23 августа","1994",
                  "первого мая тысяча девятьсот девяносто пятого года"):
            for template in ("Дата рождения — {}","{} (д. р.)","{} — именно в этот день он родился"):
                t=template.format(d)
                with self.subTest(t=t):
                    self.assertEqual([t[a:b] for a,b,k in detect(t) if k=="DATE"],[d])

    def test_correction(self):
        t="Дата рождения: 12/03/1985. Исправьте на 03.12.1985. Дата выдачи 04.09.2023."
        self.assertEqual(redact(t),"Дата рождения: [ДАТА_1]. Исправьте на [ДАТА_2]. Дата выдачи 04.09.2023.")

    def test_ordinary_dates(self):
        for t in ("На плане 1987 года стоит дата 1987.10.01.",
                  "День рождения компании 18 мая 2000 года. Начало в 10 часов.",
                  "Встреча 05.04.2018, а он родился 04.08.1985.",
                  "Срок регистрации 01.02.2003. Дата рождения 1990-08-08."):
            dates=[t[a:b] for a,b,k in detect(t) if k=="DATE"]
            self.assertFalse(any(d in dates for d in ("1987","1987.10.01","18 мая 2000 года","05.04.2018","01.02.2003")))

    def test_year_and_month(self):
        self.assertEqual(redact("Родилась в 1989 году."),"Родилась в [ДАТА_1] году.")
        self.assertEqual(redact("рожд. 1900/08/16."),"рожд. [ДАТА_1].")
        self.assertEqual(redact("06.07.1893 г.р."),"[ДАТА_1] г.р.")

    def test_unusual_order(self):
        t=("На плане 1990 года отмечено 6 ноября. Код 0000111122223333. "
           "1981.02.13 День владислава ярославовича, в этот день он родился. "
           "Связь по номеру 000 2223344.\nДень рождения 18.03.1895 у Владислава Ярославовича.")
        out=redact(t)
        self.assertEqual(out.count("[ЛИЦО_1]"),2)
        self.assertEqual(out.count("[ДАТА_"),2)
        self.assertIn("1990 года отмечено 6 ноября.",out)
        self.assertIn("[КОД_1]",out)
        self.assertIn("[ТЕЛ_1]",out)


class AlertsAndCodes(unittest.TestCase):
    def test_pseudonym(self):
        text="Псевдоним @demo_mask."
        r=Session(text).render()
        self.assertEqual([text[a:b] for a,b,_ in r.source_flags],["@demo_mask"])

    def test_codes(self):
        for s in ("0000111122223333","0000 1111 2222 3333","0000-1111-2222-3333"):
            self.assertEqual(redact("Мой код "+s),"Мой код [КОД_1]")
        t="Заказ № 0000111122223333."
        r=Session(t).render()
        self.assertEqual(r.text,t)
        self.assertTrue(r.flags)

    def test_priority_and_case(self):
        session=Session("Праздник 4 мая. Файл для Анны Петровны, почта a@example.org.")
        session.enabled.remove("EMAIL")
        r=session.render()
        self.assertTrue(r.flags[0][2].startswith(URGENT))
        self.assertEqual(r.urgent,1)
        self.assertEqual(r.text[slice(*r.flags[0][:2])],"a@example.org")
        self.assertGreaterEqual(len(r.flags),2)
        for (start,end,_),(i,j,_) in zip(r.flags,r.source_flags):
            self.assertEqual(r.text[start:end],session.source[i:j])

    def test_no_field_labels_left(self):
        r=Session("СНИЛС 112-233-445 95. ИНН 500100732259. Тел. +7 000 123-45-67.").render()
        self.assertEqual(r.flags,[])

    def test_no_reveal_on_unchecking(self):
        s=Session("Личный код 0000 1111 2222 3333")
        s.change(11,len(s.source))
        s.enabled.remove("CODE")
        self.assertNotIn("1111",s.render().text)
        s.undo()
        self.assertGreater(s.render().urgent,0)
