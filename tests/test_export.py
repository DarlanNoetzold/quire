import asyncio
import json
import os
import tempfile
import unittest
from unittest.mock import patch
from urllib.parse import urlsplit

from app import api, db, export


class ExportRenderTests(unittest.TestCase):
    def test_bibtex_entry_uses_type_specific_field_and_escapes(self):
        bib = export.gerar_bibtex([{
            "titulo": "Quantum  Key   Distribution",
            "autores": json.dumps(["Darlan Noetzold", "Valderi Leithardt"]),
            "ano": 2024,
            "tipo_origem": "anais_congresso",
            "classificacao": "IEEE & CO",
            "doi": "https://doi.org/10.1000/xyz_1",
            "acesso_aberto": 1,
        }])

        self.assertIn("@inproceedings{Noetzold2024-Quantu,", bib)
        self.assertIn("year = {2024}", bib)
        self.assertIn("author = {Noetzold, Darlan and Leithardt, Valderi}", bib)
        self.assertIn("booktitle = {IEEE \\& CO}", bib)
        self.assertIn("doi = {10.1000/xyz_1}", bib)
        self.assertIn("note = {Open access}", bib)

    def test_bibtex_falls_back_to_misc_without_authors(self):
        bib = export.gerar_bibtex([{"titulo": "Untyped", "autores": "[]"}])

        self.assertIn("@misc{anon-Untype,", bib)

    def test_markdown_renders_metadata_summary_and_tags(self):
        md = export.artigo_markdown({
            "titulo": "Adaptive middleware",
            "autores": json.dumps(["Darlan Noetzold"]),
            "ano": 2025,
            "fonte": "arxiv",
            "doi": "10.1000/abc",
            "resumo_llm": json.dumps({"key_results": "Latency dropped 12%"}),
            "tags": json.dumps(["pqc", "iot"]),
        })

        self.assertTrue(md.startswith("# Adaptive middleware"))
        self.assertIn("*Darlan Noetzold · 2025 · Source: arxiv*", md)
        self.assertIn("### Key Results", md)
        self.assertIn("Latency dropped 12%", md)
        self.assertIn("`pqc` `iot`", md)

    def test_markdown_handles_broken_json_fields(self):
        md = export.artigo_markdown({"titulo": "Broken", "autores": "not-json", "tags": "{"})

        self.assertIn("# Broken", md)
        self.assertNotIn("## Authors", md)
        self.assertNotIn("## Tags", md)

    def test_montar_exportacao_maps_formats(self):
        artigos = [{"titulo": "One", "autores": "[]"}]

        self.assertEqual(export.montar_exportacao("bibtex", artigos)[1:], ("application/x-bibtex", "quire.bib"))
        self.assertEqual(export.montar_exportacao("json", artigos)[1:], ("application/json", "quire.json"))
        self.assertEqual(
            export.montar_exportacao("markdown", artigos)[1:],
            ("text/markdown; charset=utf-8", "quire-biblioteca.md"),
        )
        with self.assertRaises(ValueError):
            export.montar_exportacao("ris", artigos)

    def test_empty_library_markdown_placeholder(self):
        self.assertEqual(export.biblioteca_markdown([]), "_Empty library._")


class ExportApiTests(unittest.TestCase):
    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory()
        self.db_patch = patch("app.db.DB_PATH", os.path.join(self.tempdir.name, "export.db"))
        self.db_patch.start()
        db.init_db()

    def tearDown(self):
        self.db_patch.stop()
        self.tempdir.cleanup()

    def request(self, path):
        async def run():
            parsed = urlsplit(path)
            messages = [{"type": "http.request", "body": b"", "more_body": False}]
            sent = []

            async def receive():
                return messages.pop(0) if messages else {"type": "http.disconnect"}

            async def send(message):
                sent.append(message)

            await api.app({
                "type": "http", "asgi": {"version": "3.0", "spec_version": "2.3"},
                "http_version": "1.1", "method": "GET", "scheme": "http",
                "path": parsed.path, "raw_path": parsed.path.encode(),
                "query_string": parsed.query.encode(), "root_path": "",
                "headers": [(b"host", b"test")],
                "client": ("127.0.0.1", 12345), "server": ("test", 80),
            }, receive, send)
            start = next(m for m in sent if m["type"] == "http.response.start")
            content = b"".join(m.get("body", b"") for m in sent if m["type"] == "http.response.body")
            return start["status"], dict(start["headers"]), content

        return asyncio.run(run())

    def test_export_endpoint_serves_bibtex_and_markdown(self):
        db.add_artigo({"fonte": "manual", "titulo": "Exported study", "ano": 2024, "autores": "[]"})

        status, headers, content = self.request("/api/export?formato=bibtex")
        self.assertEqual(status, 200)
        self.assertEqual(headers[b"content-type"], b"application/x-bibtex")
        self.assertIn(b"@misc{anon2024-Export", content)

        status, headers, content = self.request("/api/export?formato=markdown")
        self.assertEqual(status, 200)
        self.assertIn(b"# Exported study", content)

    def test_export_endpoint_rejects_unknown_format(self):
        status, _headers, content = self.request("/api/export?formato=ris")

        self.assertEqual(status, 400)
        self.assertIn(b"Unknown format", content)


if __name__ == "__main__":
    unittest.main()
