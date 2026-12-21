"""Проверки границ при разных записях имени и локальной модели."""
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import people


class Names(unittest.TestCase):
    def check(self, text, *expected, model=False):
        found = people.find_people(text, use_ner=model)
        end = 0
        for a, b, kind in found:
            self.assertEqual(kind, "PERSON")
            self.assertTrue(end <= a < b <= len(text))
            end = b
        self.assertEqual([text[a:b] for a, b, _ in found], list(expected))

    def test_orders_and_cases(self):
        for name in ("Сергей Данилович Шатров", "Селиванову Петру Ильичу",
                     "Зоей Львовной Сафоновой", "Яне Владимировиче Грачёве",
                     "Орловой Валерии Николаевне", "Шатрова Ольга Игоревна",
                     "Никите Яковлевичу Назарову", "Александра Ильича Чудова",
                     "КНЯЗЕВА ЮЛИЯ ВАСИЛЬЕВНА", "Анны-Марии Ветреной",
                     "Савельева‑Позднякова Людмила Олеговна"):
            with self.subTest(name=name):
                self.check(f"Запись «{name}» есть в списке.", name)

    def test_initials(self):
        for name in ("Сидоров А.В.", "Д. Е. Синельников", "А.И.Козлова",
                     "А. Гаврилова", "Гущину Я.", "П. И. Хан",
                     "Крылова-Светлова М. Ю.", "В.\u00a0Г.\u00a0Чернову"):
            with self.subTest(name=name):
                self.check(f"Сообщите {name}, что письмо получено.", name)

    def test_context(self):
        self.check("Ф. И. О. Бурова Вера Аркадьевна", "Бурова Вера Аркадьевна")
        self.check("ФИО: тихонова надежда викторовна", "тихонова надежда викторовна")
        self.check("Фамилия: Насир. Имя: Самир.", "Насир", "Самир")
        self.check("Письмо для Котовой, копия для Смирнова.", "Котовой", "Смирнова")
        self.check("Меня зовут Ирина. С уважением, Ирина.", "Ирина", "Ирина")
        self.check("Врач Наталья Петровна принимает с 10.", "Наталья Петровна")

    def test_repeat_and_unicode(self):
        self.check("📨 Мария Шумская, И.Ю. Вишневский.\nМария Шумская.",
                   "Мария Шумская", "И.Ю. Вишневский", "Мария Шумская")
        self.check("🔎 Анна\nБорис", "Анна", "Борис")
        self.check("📚 Справки получили Иванов Пётр и Ольга Шукшина.",
                   "Иванов Пётр", "Ольга Шукшина")

    def test_negative_controls(self):
        for text in ("", "Я работаю в ООО «Полярная Звезда».", "Ул. Льва Толстого, 20",
                     "ФИО: не указано. Телефон для связи отсутствует.",
                     "Отметить день рождения. Я один, нужна доставка.",
                     "Место сбора — площадь Александра Невского.",
                     "Адрес электронной почты Анна@example.org",
                     "Сборник «Теория Информации», 14 мая.",
                     "Надежда на успех. Вера в будущее.", "[ЛИЦО_1] ИНН: 1234"):
            with self.subTest(text=text):
                self.check(text)

    def test_missing_model_is_explicit(self):
        with patch.dict(sys.modules, natasha=None), \
                patch.object(people, "_tagger", None), patch.object(people, "_error", ""):
            self.assertFalse(people.ner_available())
            with self.assertRaisesRegex(RuntimeError, "Natasha"):
                people.find_people("Пример", True)
            self.assertIn("Natasha", people.ner_status())
            self.check("Иван Ильин", "Иван Ильин")

    def test_model_merges_and_loads_once(self):
        loads = []

        def infer(text):
            i = text.index("Громов")
            spans = [SimpleNamespace(start=i, stop=i + 6, type="PER"),
                     SimpleNamespace(start=0, stop=5, type="ORG")]
            if "Саркис" in text:
                j = text.index("Саркис")
                spans.append(SimpleNamespace(start=j, stop=j + 6, type="PER"))
            return SimpleNamespace(spans=spans)

        def build(embedding):
            loads.append(embedding)
            return infer

        local = SimpleNamespace(NewsEmbedding=object, NewsNERTagger=build)
        with patch.dict(sys.modules, natasha=local), \
                patch.object(people, "_tagger", None), patch.object(people, "_error", ""):
            self.check("Архив. Громов Иван Ильич.", "Громов Иван Ильич")
            self.assertEqual(loads, [])
            self.check("Архив. Громов Иван Ильич и Саркис.",
                       "Громов Иван Ильич", "Саркис", model=True)
            self.check("Архив. Громов Иван Ильич.", "Громов Иван Ильич", model=True)
            self.assertEqual(len(loads), 1)
            self.assertTrue(people.ner_available())


if __name__ == "__main__":
    unittest.main()
