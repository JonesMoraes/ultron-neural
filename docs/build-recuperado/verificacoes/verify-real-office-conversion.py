from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from docx import Document
from openpyxl import Workbook
from pptx import Presentation
import pymupdf

from extra_skills import converter_office_para_pdf

with TemporaryDirectory(dir=Path.cwd(),prefix='conversion-test-') as folder:
    root=Path(folder)
    document=Document()
    document.add_paragraph('ULTRON Word conversion')
    document.save(root/'word.docx')
    workbook=Workbook()
    workbook.active['A1']='ULTRON Excel conversion'
    workbook.save(root/'excel.xlsx')
    workbook.close()
    slides=Presentation()
    slide=slides.slides.add_slide(slides.slide_layouts[5])
    slide.shapes.title.text='ULTRON PowerPoint conversion'
    slides.save(root/'slides.pptx')
    with patch('tool_policy.authorize_path',side_effect=lambda value:Path(value).resolve()):
        for name, label in [('word.docx','Word'),('excel.xlsx','Excel'),('slides.pptx','PowerPoint')]:
            source=root/name
            output=source.with_suffix('.pdf')
            original=sha256(source.read_bytes()).digest()
            try:
                converter_office_para_pdf(str(source),str(output))
                with pymupdf.open(output) as pdf:
                    assert len(pdf) == 1 and f'ULTRON {label} conversion' in pdf[0].get_text()
                    pix=pdf[0].get_pixmap()
                    assert min(pix.samples)<200
                assert sha256(source.read_bytes()).digest()==original
                print(f'{label}: PDF real, texto legível e original preservado.',flush=True)
            except Exception as error:
                print(f'{label}: {type(error).__name__}: {error}',flush=True)
                raise
