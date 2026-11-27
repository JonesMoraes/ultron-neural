import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from openpyxl import load_workbook
import pymupdf

class OfficeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(dir=Path.cwd())
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        auth = patch('tool_policy.authorize_path', side_effect=lambda p: Path(p).resolve())
        auth.start()
        self.addCleanup(auth.stop)

    def test_xlsx_create_and_edit(self):
        from office_workflows import criar_planilha_excel, editar_planilha_excel
        first, edited = self.root/'base.xlsx', self.root/'edit.xlsx'
        criar_planilha_excel(str(first), '{"Gastos":[["Categoria","Valor"],["Mercado",100],["Total","=SUM(B2:B2)"]]}')
        editar_planilha_excel(str(first), str(edited), '{"Gastos":{"B2":125}}')
        for path, amount in [(first, 100), (edited, 125)]:
            book = load_workbook(path)
            self.assertEqual(book['Gastos']['B2'].value, amount)
            self.assertEqual(book['Gastos']['B3'].value, '=SUM(B2:B2)')
            self.assertTrue(book['Gastos']['A1'].font.bold)
            book.close()
        with self.assertRaises(FileExistsError):
            criar_planilha_excel(str(first), '{"Dados":[[1]]}')

    def test_pdf_merge_separate_and_export_table(self):
        from office_workflows import juntar_pdfs, separar_paginas_pdf, extrair_tabelas_pdf_para_excel
        from pypdf import PdfReader
        first, second = self.root/'a.pdf', self.root/'b.pdf'
        for path, label in [(first,'First'), (second,'Second')]:
            with pymupdf.open() as pdf:
                page = pdf.new_page()
                for x in (50,150,250):
                    page.draw_line((x,50),(x,110))
                for y in (50,80,110):
                    page.draw_line((50,y),(250,y))
                for text, point in [('Item',(60,70)),('Valor',(160,70)),(label,(60,100)),('42',(160,100))]:
                    page.insert_text(point,text)
                pdf.save(path)
        joined, split, workbook = self.root/'joined.pdf', self.root/'split.pdf', self.root/'tables.xlsx'
        import json
        juntar_pdfs(json.dumps([str(first),str(second)]), str(joined))
        separar_paginas_pdf(str(joined), '2', str(split))
        self.assertEqual(len(PdfReader(joined).pages),2)
        self.assertIn('Second',PdfReader(split).pages[0].extract_text())
        extrair_tabelas_pdf_para_excel(str(split),str(workbook))
        book = load_workbook(workbook)
        self.assertEqual(book.active['A2'].value,'Second')
        self.assertEqual([cell.value for cell in book.active[2] if cell.value is not None], ['Second', '42'])
        book.close()

if __name__ == '__main__':
    unittest.main()

