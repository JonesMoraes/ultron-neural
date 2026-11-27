import base64
import datetime
import io
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import docx
import openpyxl


def _build_sample_docx_bytes() -> bytes:
    document = docx.Document()
    document.add_heading("Relatório Mensal", level=1)
    document.add_paragraph("Primeiro parágrafo com acentuação e valores: R$ 1.250,00.")
    table = document.add_table(rows=2, cols=2)
    table.cell(0, 0).text = "Item"
    table.cell(0, 1).text = "Status"
    table.cell(1, 0).text = "Servidor A"
    table.cell(1, 1).text = "Ativo"
    document.add_paragraph("Conclusão final do contrato.")
    buf = io.BytesIO()
    document.save(buf)
    return buf.getvalue()


def _build_sample_xlsx_bytes() -> bytes:
    wb = openpyxl.Workbook()
    ws1 = wb.active
    ws1.title = "Resumo"
    ws1.append(["Produto", "Quantidade", "Data", None, None])
    ws1.append(["Elo Neural", 10, datetime.date(2026, 11, 11), None])
    ws2 = wb.create_sheet("Custos")
    ws2.append(["Categoria", "Valor"])
    ws2.append(["Infraestrutura", 349.90])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _build_formula_xlsx_bytes() -> bytes:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Calculo"
    ws["A1"] = 15
    ws["B1"] = 25
    ws["C1"] = "=A1+B1"
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _build_large_xlsx_bytes(rows: int = 80) -> bytes:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Vendas"
    ws.append(["ID", "Descrição", "Valor"])
    for idx in range(rows):
        ws.append([idx + 1, f"Registro de movimentação comercial número {idx + 1}", idx * 10.5])
    ws2 = wb.create_sheet("ResumoAnual")
    ws2.append(["Total", 9999])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


class TestOfficeExtractor(unittest.TestCase):
    def test_extract_word_preserves_headings_paragraphs_and_tables_in_order(self):
        import office_extractor

        raw = _build_sample_docx_bytes()
        text = office_extractor.extract_word_text(raw, "contrato.docx")

        self.assertIn("# Relatório Mensal", text)
        self.assertIn("Primeiro parágrafo com acentuação e valores: R$ 1.250,00.", text)
        self.assertIn("| Item | Status |", text)
        self.assertIn("| Servidor A | Ativo |", text)
        self.assertIn("Conclusão final do contrato.", text)
        self.assertLess(text.index("Primeiro parágrafo"), text.index("Servidor A"))
        self.assertLess(text.index("Servidor A"), text.index("Conclusão final"))

    def test_extract_excel_reads_multiple_sheets_and_dates(self):
        import office_extractor

        raw = _build_sample_xlsx_bytes()
        text = office_extractor.extract_excel_text(raw, "financeiro.xlsx")

        self.assertIn("## Aba: Resumo", text)
        self.assertIn("| Produto | Quantidade | Data |", text)
        self.assertIn("| Elo Neural | 10 | 2026-11-11 |", text)
        self.assertIn("## Aba: Custos", text)
        self.assertIn("| Infraestrutura | 349.9 |", text)

    def test_extract_excel_falls_back_to_formulas_if_uncached(self):
        import office_extractor

        raw = _build_formula_xlsx_bytes()
        text = office_extractor.extract_excel_text(raw, "formulas.xlsx")

        self.assertIn("15", text)
        self.assertIn("25", text)
        self.assertIn("=A1+B1", text)

    def test_extract_excel_appends_explicit_truncation_warning_when_exceeding_limit(self):
        import office_extractor

        raw = _build_large_xlsx_bytes(rows=120)
        text = office_extractor.extract_excel_text(raw, "grande.xlsx", max_chars=450)

        self.assertIn("truncad", text.lower())
        self.assertIn("ResumoAnual", text)

    def test_extract_word_truncates_with_warning(self):
        import office_extractor

        doc = docx.Document()
        for i in range(40):
            doc.add_paragraph(f"Parágrafo extenso de número {i} com bastante conteúdo de texto.")
        buf = io.BytesIO()
        doc.save(buf)

        text = office_extractor.extract_word_text(buf.getvalue(), "extenso.docx", max_chars=300)
        self.assertIn("truncad", text.lower())

    def test_corrupted_office_files_return_clean_warning_without_raising(self):
        import office_extractor

        bad_docx = office_extractor.extract_word_text(b"not-a-valid-zip-docx", "quebrado.docx")
        bad_xlsx = office_extractor.extract_excel_text(b"not-a-valid-zip-xlsx", "quebrado.xlsx")

        self.assertIn("Não foi possível ler", bad_docx)
        self.assertIn("Não foi possível ler", bad_xlsx)

    def test_legacy_doc_and_xls_return_guidance_instead_of_binary_garbage(self):
        import office_extractor

        handled_doc, msg_doc = office_extractor.extract_office_attachment(b"\xd0\xcf\x11\xe0\xa1\xb1", "antigo.doc")
        handled_xls, msg_xls = office_extractor.extract_office_attachment(b"\xd0\xcf\x11\xe0\xa1\xb1", "antigo.xls")

        self.assertTrue(handled_doc)
        self.assertTrue(handled_xls)
        self.assertIn(".docx", msg_doc)
        self.assertIn(".xlsx", msg_xls)
        self.assertNotIn("\ufffd", msg_doc)

    def test_extract_xlsm_macro_enabled_workbook_reads_data(self):
        import office_extractor

        raw = _build_sample_xlsx_bytes()
        handled, text = office_extractor.extract_office_attachment(
            raw,
            filename="fluxo_macro.xlsm",
            mime="application/vnd.ms-excel.sheet.macroenabled.12",
        )
        self.assertTrue(handled)
        self.assertIn("## Aba: Resumo", text)
        self.assertIn("Elo Neural", text)
        self.assertIn("Infraestrutura", text)

    def test_extract_rtf_reads_portuguese_accents_unicode_tables_and_ignores_metadata(self):
        import office_extractor

        sample_rtf = (
            b"{\\rtf1\\ansi\\ansicpg1252\\deff0"
            b"{\\fonttbl{\\f0\\fnil\\fcharset0 Calibri;}}"
            b"{\\colortbl ;\\red0\\green0\\blue0;}"
            b"{\\*\\generator Msftedit 5.41;}"
            b"{\\info{\\author Autor Oculto}}"
            b"\\uc1\\pard Relat\\'f3rio de Produ\\'e7\\'e3o\\par\n"
            b"Contrato \\{Especial\\} n\\u186? 42 \\endash  A\\u231?\\u227?o R$ 1.500,00\\par\n"
            b"Coluna A\\tab Coluna B\\par\n"
            b"{\\pict\\pngblip 89504e470d0a1a0a}\\par}"
        )
        handled, text = office_extractor.extract_office_attachment(
            sample_rtf,
            filename="contrato_cliente.rtf",
            mime="application/rtf",
        )
        self.assertTrue(handled)
        self.assertIn("Relatório de Produção", text)
        self.assertIn("Contrato {Especial} nº 42 – Ação", text)
        self.assertIn("Coluna A\tColuna B", text)
        self.assertNotIn("Calibri", text)
        self.assertNotIn("Msftedit", text)
        self.assertNotIn("Autor Oculto", text)
        self.assertNotIn("89504e47", text)
        self.assertNotIn("{\\rtf1", text)

    def test_extract_rtf_handles_empty_corrupt_and_truncation_cleanly(self):
        import office_extractor

        empty_msg = office_extractor.extract_rtf_text(b"", "vazio.rtf")
        self.assertIn("vazio", empty_msg.lower())

        bad_msg = office_extractor.extract_rtf_text(b"isto nao e rtf valido", "quebrado.rtf")
        self.assertIn("Não foi possível ler", bad_msg)

        long_body = ("Clausula extensa de fornecimento comercial numero 99. \\par\n" * 30).encode("ascii")
        long_rtf = b"{\\rtf1\\ansi\\ansicpg1252 " + long_body + b"}"
        truncated_msg = office_extractor.extract_rtf_text(long_rtf, "extenso.rtf", max_chars=260)
        self.assertIn("truncad", truncated_msg.lower())



class TestOfficeIntegrationWithChatAndTools(unittest.TestCase):
    def setUp(self):
        import elo_config
        import elo_tools

        self._elo_config = elo_config
        self._elo_tools = elo_tools
        self._tmp_dir = tempfile.TemporaryDirectory()
        self._env_patch = unittest.mock.patch.dict(os.environ, {"ELO_DATA_DIR": self._tmp_dir.name})
        self._env_patch.start()
        elo_config.save_config({
            "permissions": {"files": True},
            "allowed_paths": [self._tmp_dir.name],
        })
        elo_tools.set_latest_uploaded_document(None)

    def tearDown(self):
        self._elo_tools.set_latest_uploaded_document(None)
        self._env_patch.stop()
        self._tmp_dir.cleanup()

    def test_process_chat_attachment_reads_docx_and_updates_latest_document(self):
        import chatbot_gemini_text

        raw = _build_sample_docx_bytes()
        att = {
            "name": "contrato_cliente.docx",
            "type": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            "size": len(raw),
            "data": (
                "data:application/vnd.openxmlformats-officedocument.wordprocessingml.document;base64,"
                + base64.b64encode(raw).decode("utf-8")
            ),
        }
        part, prompt = chatbot_gemini_text.process_chat_attachment("Resuma este Word", att)
        self.assertIsNone(part)
        self.assertIn("Relatório Mensal", prompt)
        self.assertIn("| Servidor A | Ativo |", prompt)
        self.assertIn("Resuma este Word", prompt)
        self.assertNotIn("PK\x03\x04", prompt)

        latest = self._elo_tools.get_latest_uploaded_document_data()
        self.assertIsNotNone(latest)
        self.assertEqual(latest["name"], "contrato_cliente.docx")
        self.assertIn("Servidor A", latest["summary"])

    def test_process_chat_attachment_reads_xlsx_and_updates_latest_document(self):
        import chatbot_gemini_text

        raw = _build_sample_xlsx_bytes()
        att = {
            "name": "planilha_caixa.xlsx",
            "type": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            "size": len(raw),
            "data": (
                "data:application/vnd.openxmlformats-officedocument.spreadsheetml.sheet;base64,"
                + base64.b64encode(raw).decode("utf-8")
            ),
        }
        part, prompt = chatbot_gemini_text.process_chat_attachment("", att)
        self.assertIsNone(part)
        self.assertIn("## Aba: Resumo", prompt)
        self.assertIn("Elo Neural", prompt)
        self.assertIn("## Aba: Custos", prompt)
        self.assertIn("Infraestrutura", prompt)
        self.assertNotIn("PK\x03\x04", prompt)

    def test_process_chat_attachment_legacy_doc_returns_clear_guidance(self):
        import chatbot_gemini_text

        fake_doc = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1legado"
        att = {
            "name": "relatorio_antigo.doc",
            "type": "application/msword",
            "size": len(fake_doc),
            "data": base64.b64encode(fake_doc).decode("utf-8"),
        }
        part, prompt = chatbot_gemini_text.process_chat_attachment("Leia isso", att)
        self.assertIsNone(part)
        self.assertIn("97–2003", prompt)
        self.assertIn(".docx", prompt)

    def test_read_file_tool_reads_local_docx_and_xlsx_inside_allowed_path(self):
        docx_path = Path(self._tmp_dir.name) / "nota.docx"
        xlsx_path = Path(self._tmp_dir.name) / "tabela.xlsx"
        docx_path.write_bytes(_build_sample_docx_bytes())
        xlsx_path.write_bytes(_build_sample_xlsx_bytes())

        word_out = self._elo_tools.read_file(str(docx_path))
        self.assertIn("Relatório Mensal", word_out)
        self.assertIn("Servidor A", word_out)
        self.assertNotIn("Não foi possível decodificar", word_out)

        excel_out = self._elo_tools.read_file(str(xlsx_path))
        self.assertIn("Aba: Resumo", excel_out)
        self.assertIn("Elo Neural", excel_out)
        self.assertNotIn("Não foi possível decodificar", excel_out)

    def test_read_file_and_chat_attachment_support_rtf(self):
        import chatbot_gemini_text

        rtf_bytes = (
            b"{\\rtf1\\ansi\\ansicpg1252"
            b"{\\fonttbl{\\f0 Arial;}}"
            b"Cl\\'e1usula de Garantias \\u8212? Entrega Imediata.\\par"
            b"Valor acordado: R\\$ 980,00.}"
        )
        rtf_path = Path(self._tmp_dir.name) / "acordo.rtf"
        rtf_path.write_bytes(rtf_bytes)

        tool_out = self._elo_tools.read_file(str(rtf_path))
        self.assertIn("Cláusula de Garantias — Entrega Imediata.", tool_out)
        self.assertNotIn("\\fonttbl", tool_out)
        self.assertNotIn("Arial", tool_out)

        att = {
            "name": "acordo.rtf",
            "type": "application/rtf",
            "size": len(rtf_bytes),
            "data": "data:application/rtf;base64," + base64.b64encode(rtf_bytes).decode("utf-8"),
        }
        part, prompt = chatbot_gemini_text.process_chat_attachment("", att)
        self.assertIsNone(part)
        self.assertIn("Cláusula de Garantias — Entrega Imediata.", prompt)
        self.assertIn("3 a 5 linhas", prompt.lower())
        latest = self._elo_tools.get_latest_uploaded_document_data()
        self.assertIsNotNone(latest)
        self.assertEqual(latest["name"], "acordo.rtf")


    def test_empty_user_text_on_office_and_pdf_requests_concise_summary_while_keeping_full_context(self):
        import chatbot_gemini_text

        docx_raw = _build_sample_docx_bytes()
        docx_att = {
            "name": "pesquisa_extensa.docx",
            "type": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            "size": len(docx_raw),
            "data": base64.b64encode(docx_raw).decode("utf-8"),
        }
        part_doc, prompt_doc = chatbot_gemini_text.process_chat_attachment("", docx_att)
        self.assertIsNone(part_doc)
        self.assertIn("Servidor A", prompt_doc)
        self.assertIn("mini-resumo", prompt_doc.lower())
        self.assertIn("3 a 5 linhas", prompt_doc.lower())

        fake_pdf = b"%PDF-1.4\n%%EOF"
        pdf_att = {
            "name": "contrato.pdf",
            "type": "application/pdf",
            "size": len(fake_pdf),
            "data": base64.b64encode(fake_pdf).decode("utf-8"),
        }
        part_pdf, prompt_pdf = chatbot_gemini_text.process_chat_attachment("", pdf_att)
        self.assertIsNotNone(part_pdf)
        self.assertIn("contrato.pdf", prompt_pdf)
        self.assertIn("PDF", prompt_pdf)
        self.assertIn("3 a 5 linhas", prompt_pdf.lower())

        txt_att = {
            "name": "notas.md",
            "type": "text/markdown",
            "size": 18,
            "data": base64.b64encode(b"# Titulo\nConteudo").decode("utf-8"),
        }
        part_txt, prompt_txt = chatbot_gemini_text.process_chat_attachment("", txt_att)
        self.assertIsNone(part_txt)
        self.assertIn("Conteudo", prompt_txt)
        self.assertIn("3 a 5 linhas", prompt_txt.lower())

    def test_explicit_user_question_is_preserved_without_short_summary_cap(self):
        import chatbot_gemini_text

        docx_raw = _build_sample_docx_bytes()
        docx_att = {
            "name": "pesquisa.docx",
            "type": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            "size": len(docx_raw),
            "data": base64.b64encode(docx_raw).decode("utf-8"),
        }
        _, prompt = chatbot_gemini_text.process_chat_attachment("Faça uma análise detalhada completa", docx_att)
        self.assertIn("Faça uma análise detalhada completa", prompt)
        self.assertNotIn("3 a 5 linhas", prompt.lower())


if __name__ == "__main__":
    unittest.main()
