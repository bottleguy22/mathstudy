from __future__ import annotations

import unittest

from core.pdf_exporter import sanitize_pdf_filename


class PdfExporterTests(unittest.TestCase):
    def test_blank_export_name_uses_vellum_default(self) -> None:
        self.assertEqual(sanitize_pdf_filename(""), "vellum_notebook.pdf")

    def test_nonempty_export_name_gets_vellum_prefix(self) -> None:
        self.assertEqual(sanitize_pdf_filename("Notas de cálculo"), "vellum_Notas_de_c_lculo.pdf")

    def test_existing_vellum_prefix_is_not_duplicated(self) -> None:
        self.assertEqual(sanitize_pdf_filename("vellum_notes.pdf"), "vellum_notes.pdf")


if __name__ == "__main__":
    unittest.main()
