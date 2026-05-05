"""
Document Parser Module
======================
Handles reading and extracting plain text from .txt, .docx, and .pdf files.
Provides text preprocessing (lowercasing, whitespace normalization).

Complexity:
    - Text extraction: O(n) where n = file size
    - Preprocessing: O(n) where n = text length
"""

import os
import re


def parse_document(filepath):
    """
    Parse a document file and return its plain text content.
    
    Supports:
        - .txt  → direct UTF-8 read
        - .docx → python-docx paragraph extraction
        - .pdf  → PyPDF2 page-by-page text extraction
    
    Args:
        filepath (str): Absolute or relative path to the document.
    
    Returns:
        str: Extracted plain text content.
    
    Raises:
        ValueError: If the file extension is not supported.
        FileNotFoundError: If the file does not exist.
    """
    if not os.path.exists(filepath):
        raise FileNotFoundError(f"File not found: {filepath}")

    ext = os.path.splitext(filepath)[1].lower()

    if ext == '.txt':
        return _parse_txt(filepath)
    elif ext == '.docx':
        return _parse_docx(filepath)
    elif ext == '.pdf':
        return _parse_pdf(filepath)
    else:
        raise ValueError(f"Unsupported file format: {ext}. Supported: .txt, .docx, .pdf")


def _parse_txt(filepath):
    """Read a plain text file with UTF-8 encoding."""
    with open(filepath, 'r', encoding='utf-8', errors='ignore') as f:
        return f.read()


def _parse_docx(filepath):
    """Extract text from a .docx file using python-docx."""
    try:
        from docx import Document
    except ImportError:
        raise ImportError("python-docx is required for .docx files. Install with: pip install python-docx")

    doc = Document(filepath)
    paragraphs = [para.text for para in doc.paragraphs if para.text.strip()]
    return '\n'.join(paragraphs)


def _parse_pdf(filepath):
    """Extract text from a PDF file using PyPDF2."""
    try:
        from PyPDF2 import PdfReader
    except ImportError:
        raise ImportError("PyPDF2 is required for .pdf files. Install with: pip install PyPDF2")

    reader = PdfReader(filepath)
    pages = []
    for page in reader.pages:
        text = page.extract_text()
        if text:
            pages.append(text)
    return '\n'.join(pages)


def preprocess(text):
    """
    Preprocess text for comparison:
        1. Convert to lowercase
        2. Remove special characters (keep alphanumeric and spaces)
        3. Normalize whitespace (collapse multiple spaces/newlines)
        4. Strip leading/trailing whitespace

    Args:
        text (str): Raw text content.

    Returns:
        str: Cleaned text ready for algorithm processing.
    
    Time Complexity: O(n) where n = len(text)
    Space Complexity: O(n) for the output string
    """
    text = text.lower()
    # Keep letters, digits, and whitespace
    text = re.sub(r'[^a-z0-9\s]', ' ', text)
    # Collapse multiple whitespace into single space
    text = re.sub(r'\s+', ' ', text)
    return text.strip()


def get_lines_map(text):
    """
    Build a character-offset → line-number mapping for the original text.
    Used to report line numbers for matching passages.

    Args:
        text (str): Original (unprocessed) text.

    Returns:
        list: A list where index i gives the line number of character i.
    
    Time Complexity: O(n) where n = len(text)
    """
    lines = text.split('\n')
    char_to_line = []
    for line_num, line in enumerate(lines, start=1):
        char_to_line.extend([line_num] * (len(line) + 1))  # +1 for the newline char
    return char_to_line
