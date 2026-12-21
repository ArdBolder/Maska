import unittest
from engine import Session, detect, redact, LABELS
from structured import check_inn, check_snils

class DetectionTests(unittest.TestCase):
    def test_known_checksum(self):
        self.assertTrue(check_snils("112-233-445 95"))
        self.assertFalse(check_snils("112-233-445 96"))
        self.assertIsNone(check_snils("001-001-998 00"))
        self.assertTrue(check_inn("7707083893"))
        self.assertTrue(check_inn("500100732259"))
        self.assertFalse(check_inn("500100732258"))
        self.assertFalse(check_inn("500100732249"))
        self.assertFalse(check_inn("bad data"))

    def test_invalid_numbers_are_protected(self):
        t = "ИНН 500100732258, СНИЛС 112-233-445 96, паспорт 00 31 № 052314."
        res=Session(t).render()
        self.assertEqual(res.text,"ИНН [ИНН_1], СНИЛС [СНИЛС_1], паспорт [ПАСПОРТ_1].")
        self.assertEqual([i.checksum for i in res.items],[False,False,None])

    def test_dates(self):
        for part in ["дата рождения:\n06.07.2000","Род. 02/12/99","родились 12 января 1997 г.",
                     "2000-10-10 года рождения","Д.р. 31.12.1986", "21.03.2004 г. р."]:
            self.assertIn("[ДАТА_1]",redact(part),part)
        s = "Дата рождения 15.08.2000, поступление 11.09.2016. Срок подачи 01-03-2026."
        self.assertEqual(redact(s),s.replace("15.08.2000","[ДАТА_1]"))

    def test_numeric(self):
        s="В заказе № 80242350340 код не приходит на 8-000-457-09-12."
        self.assertEqual(redact(s),"В заказе № 80242350340 код не приходит на [ТЕЛ_1].")
        self.assertEqual(redact("Тел. +7\u00a0(000)\u00a0572‑65‑50 доб. 333."),"Тел. [ТЕЛ_1].")
        self.assertEqual(redact("СНИЛС 80012345678, тел. 80012345678"),"СНИЛС [СНИЛС_1], тел. [ТЕЛ_1]")

    def test_stable_placeholders(self):
        s="[ПОЧТА_1] o.test+3@example.org и o.test+3@example.org."
        self.assertEqual(redact(s),"[ПОЧТА_1] [ПОЧТА_2] и [ПОЧТА_2].")

    def test_person_and_address(self):
        s = "Сергей Данилович Шатров, ул. Длинных Мостов, д. 4, корп. А, кв. 123."
        self.assertEqual(redact(s),"[ЛИЦО_1], [АДРЕС_1].")

    def test_boundaries(self):
        self.assertEqual(detect(""),[])
        self.assertRaises(ValueError,detect,"x"*100_001)
        self.assertRaises(ValueError,detect,"текст","bad")

class DecisionTests(unittest.TestCase):
    def test_all_modes(self):
        t="Почта office@example.org, второй адрес office@example.org."
        for m in "ABCR":
            self.assertEqual(redact(t,m).count("[ПОЧТА_1]"),2)

    def test_manual_and_undo(self):
        source="🔹 Мой код QXZ. Контакт mail@example.org."
        s=Session(source)
        original=s.render()
        s.change(source.index("QXZ"),source.index("QXZ")+3)
        r=s.render()
        self.assertNotIn("QXZ",r.text)
        x=r.items[1]
        s.change(x.start+1,x.end-2,False)
        r=s.render()
        self.assertIn("mail@example.org",r.text)
        self.assertTrue(any(a<=x.start<b for a,b,_ in r.source_flags))
        s.undo()
        s.undo()
        self.assertEqual(s.render(),original)

    def test_broaden_manual_mask(self):
        s=Session("Поле 01 abc@example.org 09")
        s.change(5,13)
        self.assertEqual(s.render().text,"Поле [СКРЫТО_1] 09")
        self.assertRaises(ValueError,s.change,-1,2)
        self.assertRaises(ValueError,s.change,1,2,False)

    def test_filter_and_warning_coordinates(self):
        s=Session("🔹 test@example.org, тел. +7 000 444 06 01, открытая дата 01.09.2020")
        s.enabled=set(LABELS)-{"PHONE"}
        r=s.render()
        self.assertIn("+7 000",r.text)
        self.assertNotIn("@",r.text)
        self.assertGreaterEqual(len(r.flags),2)
        for (a,b,_),(c,d,_) in zip(r.source_flags,r.flags):
            self.assertEqual(s.source[a:b],r.text[c:d])
        s.enabled.add("PHONE")
        self.assertNotIn("+7 000",s.render().text)

    def test_restoring_one_occurrence(self):
        s=Session("mail@example.org, mail@example.org")
        s.change(0,1,False)
        self.assertEqual(s.render().text,"mail@example.org, [ПОЧТА_1]")

if __name__=="__main__":
    unittest.main()
