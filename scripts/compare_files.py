"""Compare DISTRIBUTOR_AGREEMENT.pdf vs .docx content."""
import os
import re
import sys
from difflib import SequenceMatcher

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'backend'))

pdf_path = 'sample_contracts/files/DISTRIBUTOR_AGREEMENT.pdf'
docx_path = 'sample_contracts/files/DISTRIBUTOR_AGREEMENT.docx'

print(f'PDF:  {os.path.getsize(pdf_path):,} bytes')
print(f'DOCX: {os.path.getsize(docx_path):,} bytes')

# DOCX text
from docx import Document
doc = Document(docx_path)
docx_text = '\n'.join(p.text for p in doc.paragraphs if p.text.strip())

# PDF text
pdf_text = ''
try:
    import pdfplumber
    with pdfplumber.open(pdf_path) as p:
        pdf_text = '\n'.join(page.extract_text() or '' for page in p.pages)
except Exception:
    try:
        import fitz
        doc2 = fitz.open(pdf_path)
        pdf_text = '\n'.join(page.get_text() for page in doc2)
    except Exception:
        print('Could not extract PDF text')

print(f'\nPDF  extracted text: {len(pdf_text):,} chars')
print(f'DOCX extracted text: {len(docx_text):,} chars')

print(f'\nPDF first 200:  {repr(pdf_text[:200])}')
print(f'DOCX first 200: {repr(docx_text[:200])}')

# Normalize whitespace and compare
pdf_norm = re.sub(r'\s+', ' ', pdf_text).strip()
docx_norm = re.sub(r'\s+', ' ', docx_text).strip()
ratio = SequenceMatcher(None, pdf_norm[:5000], docx_norm[:5000]).ratio()
print(f'\nFirst-5000-chars similarity: {ratio:.1%}')
ratio_full = SequenceMatcher(None, pdf_norm, docx_norm).ratio()
print(f'Full-text similarity: {ratio_full:.1%}')
