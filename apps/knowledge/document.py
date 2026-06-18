from typing import Optional
import io
import re

from apps.core.logging_config import get_logger

logger = get_logger("knowledge.document")


class DocumentParser:
    @staticmethod
    def extract_text(file_content: bytes, filename: str) -> str:
        filename_lower = filename.lower()

        if filename_lower.endswith('.txt') or filename_lower.endswith('.md'):
            return file_content.decode('utf-8', errors='ignore')

        elif filename_lower.endswith('.html') or filename_lower.endswith('.htm'):
            return DocumentParser._extract_html(file_content)

        elif filename_lower.endswith('.pdf'):
            return DocumentParser._extract_pdf(file_content)

        elif filename_lower.endswith('.docx'):
            return DocumentParser._extract_docx(file_content)

        elif filename_lower.endswith('.csv'):
            return file_content.decode('utf-8', errors='ignore')

        else:
            try:
                return file_content.decode('utf-8', errors='ignore')
            except:
                return str(file_content)

    @staticmethod
    def _extract_html(content: bytes) -> str:
        text = content.decode('utf-8', errors='ignore')
        text = re.sub(r'<script[^>]*>.*?</script>', '', text, flags=re.DOTALL)
        text = re.sub(r'<style[^>]*>.*?</style>', '', text, flags=re.DOTALL)
        text = re.sub(r'<[^>]+>', ' ', text)
        text = re.sub(r'\s+', ' ', text)
        return text.strip()

    @staticmethod
    def _extract_pdf(content: bytes) -> str:
        try:
            from pypdf import PdfReader
            pdf_file = io.BytesIO(content)
            reader = PdfReader(pdf_file)
            text = ""
            for page in reader.pages:
                text += page.extract_text() + "\n\n"
            return text
        except ImportError:
            logger.warning("pypdf not installed, falling back to raw bytes")
            return f"[PDF Content - {len(content)} bytes]"

    @staticmethod
    def _extract_docx(content: bytes) -> str:
        try:
            from docx import Document
            doc_file = io.BytesIO(content)
            doc = Document(doc_file)
            text = ""
            for para in doc.paragraphs:
                text += para.text + "\n"
            return text
        except ImportError:
            logger.warning("python-docx not installed, falling back to raw bytes")
            return f"[DOCX Content - {len(content)} bytes]"

    @staticmethod
    def clean_text(text: str) -> str:
        text = re.sub(r'\r\n', '\n', text)
        text = re.sub(r'\n{3,}', '\n\n', text)
        text = re.sub(r'[ \t]+', ' ', text)
        text = text.strip()
        return text

    @staticmethod
    def get_metadata(filename: str, content: bytes) -> dict:
        return {
            "filename": filename,
            "file_size": len(content),
            "file_type": DocumentParser._get_file_type(filename),
            "encoding": "utf-8"
        }

    @staticmethod
    def _get_file_type(filename: str) -> str:
        ext = filename.rsplit('.', 1)[-1].lower() if '.' in filename else ''
        type_map = {
            'txt': 'text',
            'md': 'markdown',
            'html': 'html',
            'htm': 'html',
            'pdf': 'pdf',
            'docx': 'docx',
            'csv': 'csv',
            'json': 'json',
        }
        return type_map.get(ext, 'unknown')
