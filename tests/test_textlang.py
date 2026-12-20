"""Telling Parakeet's transcripts apart by language."""

import unittest

from lilt.models import PARAKEET_LANGUAGES
from lilt.textlang import detect

SENTENCES = {
    "en": "I love this song but I don't understand the words.",
    "es": "Me encanta esta canción, pero no entiendo la letra.",
    "pt": "Eu gosto muito desta música, mas não entendo a letra.",
    "it": "Questa canzone mi ricorda l'estate al mare con i miei amici.",
    "fr": "J'adore cette chanson, mais je ne comprends pas les paroles.",
    "de": "Ich höre dieses Lied jeden Morgen auf dem Weg zur Arbeit.",
    "nl": "Ik hou van dit liedje, maar ik begrijp de woorden niet.",
    "pl": "Bardzo lubię tę piosenkę, ale nie rozumiem słów.",
    "cs": "Tuhle písničku mám moc rád, ale nerozumím slovům.",
    "sk": "Túto pesničku mám veľmi rád, ale nerozumiem slovám.",
    "hr": "Jako volim ovu pjesmu, ali ne razumijem riječi.",
    "sl": "Zelo mi je všeč ta pesem, ampak ne razumem besed.",
    "da": "Jeg elsker denne sang, men jeg forstår ikke ordene.",
    "sv": "Jag älskar den här låten, men jag förstår inte orden.",
    "fi": "Rakastan tätä laulua, mutta en ymmärrä sanoja.",
    "et": "Ma armastan seda laulu, aga ma ei saa sõnadest aru.",
    "hu": "Nagyon szeretem ezt a dalt, de nem értem a szöveget.",
    "ro": "Îmi place foarte mult acest cântec, dar nu înțeleg versurile.",
    "lv": "Man ļoti patīk šī dziesma, bet es nesaprotu vārdus.",
    "lt": "Man labai patinka ši daina, bet aš nesuprantu žodžių.",
    "mt": "Inħobb ħafna din il-kanzunetta, imma ma nifhimx il-kliem.",
    "el": "Μου αρέσει πολύ αυτό το τραγούδι, αλλά δεν καταλαβαίνω τους στίχους.",
    "ru": "Мне очень нравится эта песня, но я не понимаю слов.",
    "uk": "Мені дуже подобається ця пісня, але я не розумію слів.",
    "bg": "Много харесвам тази песен, но не разбирам думите.",
}


class DetectTests(unittest.TestCase):
    def test_every_parakeet_language_is_recognised(self) -> None:
        self.assertEqual(set(SENTENCES), set(PARAKEET_LANGUAGES))
        for code, sentence in SENTENCES.items():
            with self.subTest(code):
                self.assertEqual(detect(sentence, PARAKEET_LANGUAGES)[0], code)

    def test_nothing_to_go_on(self) -> None:
        self.assertEqual(detect("Okay.", PARAKEET_LANGUAGES), ("", 0.0, {}))
        self.assertEqual(detect("", PARAKEET_LANGUAGES), ("", 0.0, {}))

    def test_ties_are_unsure(self) -> None:
        _language, probability, candidates = detect("Как дела?", PARAKEET_LANGUAGES)
        self.assertLessEqual(probability, 0.5)
        self.assertEqual(set(candidates), {"ru", "bg"})

    def test_candidates_limit_the_answer(self) -> None:
        language, _, _ = detect(SENTENCES["sk"], frozenset({"cs", "pl"}))
        self.assertIn(language, {"cs", "pl"})

    def test_script_rules_out_other_alphabets(self) -> None:
        _, _, candidates = detect(SENTENCES["ru"], PARAKEET_LANGUAGES)
        self.assertLessEqual(set(candidates), {"ru", "uk", "bg"})


if __name__ == "__main__":
    unittest.main()
