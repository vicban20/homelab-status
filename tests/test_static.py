import os
import re
import unittest

INDEX = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                     "homelab_status", "static", "status.html")
HOME = os.path.join(os.path.dirname(INDEX), "home.html")


class IndexHtmlTests(unittest.TestCase):
    def setUp(self):
        with open(INDEX, encoding="utf-8") as f:
            self.html = f.read()

    def test_index_references_api_and_has_no_external_resources(self):
        self.assertIn("/api/status", self.html)
        self.assertIsNone(re.search(r"https?://", self.html), "no debe cargar nada de fuera")
        self.assertIsNone(re.search(r"\d+\.\d+\.\d+\.\d+", self.html), "sin IPs")

    def test_data_is_painted_with_textcontent_not_innerhtml(self):
        self.assertIn("textContent", self.html)
        self.assertNotIn("innerHTML", self.html)

    def test_spanish_states_present(self):
        for text in ("Todo en marcha", "Comprobando", "sin datos", "Sin conexión", "caído"):
            self.assertIn(text, self.html)

    def test_cards_show_waiting_state_during_first_round(self):
        self.assertIn("function renderServices(list, checking)", self.html)
        self.assertIn("renderServices(last.services, last.checking)", self.html)
        self.assertIn("card wait", self.html)

    def test_shows_extra_disks_and_last_backup(self):
        for text in ("extra_disks", "last_backup", "Última copia de fotos"):
            self.assertIn(text, self.html)

    def test_declares_utf8_spanish_and_viewport(self):
        self.assertIn('<html lang="es"', self.html)
        self.assertIn('charset="utf-8"', self.html.lower())
        self.assertIn("viewport", self.html)


class HomeHtmlTests(unittest.TestCase):
    def setUp(self):
        with open(HOME, encoding="utf-8") as f:
            self.html = f.read()

    def test_home_safe_and_self_contained(self):
        self.assertIsNone(re.search(r"https?://", self.html), "no debe cargar nada de fuera")
        self.assertIsNone(re.search(r"\d+\.\d+\.\d+\.\d+", self.html.replace("<svg", "<x")), "sin IPs")
        self.assertNotIn("innerHTML", self.html)
        self.assertIn("textContent", self.html)

    def test_home_has_tiles_and_texts(self):
        for text in ("Mi homelab", ":2283", ":8096", ":3000", ":8090", "/estado", "Apagar PC",
                     "¿Apagar el Mini PC?", "Cancelar apagado", "El PC se está apagando",
                     "No se pudo apagar", "No se pudo cancelar", "X-Homelab", "location.hostname",
                     "prefers-reduced-motion"):
            with self.subTest(text=text):
                self.assertIn(text, self.html)


if __name__ == "__main__":
    unittest.main()
