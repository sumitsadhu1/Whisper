"""
Document Utils
==============
Utilities for reading Word and PDF documents.
"""

import re
from typing import Optional


def extract_docx_text(file) -> str:
    """Extract text from Word document."""
    try:
        from docx import Document
        doc = Document(file)
        text_parts = []
        for para in doc.paragraphs:
            text = para.text.strip()
            if text:
                text_parts.append(text)
        return "\n\n".join(text_parts)
    except ImportError:
        return "[Error: python-docx not installed]"
    except Exception as e:
        return f"[Error reading DOCX: {str(e)[:50]}]"


def extract_pdf_text(file) -> str:
    """Extract text from PDF document."""
    try:
        from PyPDF2 import PdfReader
        reader = PdfReader(file)
        text_parts = []
        for page in reader.pages:
            text = page.extract_text()
            if text:
                text_parts.append(text.strip())
        return "\n\n".join(text_parts)
    except ImportError:
        return "[Error: PyPDF2 not installed]"
    except Exception as e:
        return f"[Error reading PDF: {str(e)[:50]}]"


def extract_image_suggestion(response: str) -> tuple[str, Optional[str]]:
    """Extract [SUGGEST_IMAGE: description] tag from response."""
    pattern = r'\[SUGGEST_IMAGE:\s*([^\]]+)\]'
    match = re.search(pattern, response)
    
    if match:
        image_prompt = match.group(1).strip()
        cleaned = re.sub(pattern, '\n\n🎨 **AI suggests generating an image** (see below)', response)
        return cleaned, image_prompt
    
    # Alternative patterns
    alt_patterns = [
        r'\[IMAGE:\s*([^\]]+)\]',
        r'\[GENERATE:\s*([^\]]+)\]',
        r'\[CREATE_IMAGE:\s*([^\]]+)\]',
    ]
    
    for alt_pattern in alt_patterns:
        alt_match = re.search(alt_pattern, response, re.IGNORECASE)
        if alt_match:
            image_prompt = alt_match.group(1).strip()
            cleaned = re.sub(alt_pattern, '\n\n🎨 **AI suggests generating an image** (see below)', 
                           response, flags=re.IGNORECASE)
            return cleaned, image_prompt
    
    return response, None
