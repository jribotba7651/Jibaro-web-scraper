"""
PDF converter module for converting HTML to PDF using ReportLab (robust, pure Python).
"""

import os
import tempfile
from pathlib import Path
from bs4 import BeautifulSoup, NavigableString
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm, inch
from reportlab.lib.colors import HexColor
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle,
    PageBreak, ListFlowable, ListItem
)
from reportlab.lib.enums import TA_LEFT, TA_CENTER, TA_JUSTIFY
from reportlab.lib import colors
import re

import config


def log(message: str):
    """Print a timestamped log message."""
    from datetime import datetime
    timestamp = datetime.now().strftime("%H:%M:%S")
    print(f"[{timestamp}] PDF: {message}")


class PDFConverter:
    """Converts HTML content to PDF files using ReportLab."""

    def __init__(self, output_dir: str):
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.temp_dir = tempfile.mkdtemp(prefix="webscraper_")

        # Setup styles
        self.styles = getSampleStyleSheet()
        self._setup_custom_styles()

    def _add_style_safe(self, style: ParagraphStyle):
        """Add a style only if it doesn't already exist in the stylesheet."""
        if style.name not in self.styles.byName:
            self.styles.add(style)

    def _setup_custom_styles(self):
        """Setup custom paragraph styles for different HTML elements."""
        # Source header style
        self._add_style_safe(ParagraphStyle(
            name='SourceHeader',
            parent=self.styles['Normal'],
            fontSize=8,
            textColor=HexColor('#666666'),
            spaceAfter=12,
            borderWidth=0,
            borderColor=HexColor('#dddddd'),
            borderPadding=5,
        ))

        # Title style
        self._add_style_safe(ParagraphStyle(
            name='Title1',
            parent=self.styles['Heading1'],
            fontSize=16,
            spaceAfter=12,
            spaceBefore=6,
            textColor=HexColor('#1a1a1a'),
        ))

        # H2 style
        self._add_style_safe(ParagraphStyle(
            name='Heading2Custom',
            parent=self.styles['Heading2'],
            fontSize=14,
            spaceAfter=10,
            spaceBefore=12,
            textColor=HexColor('#2a2a2a'),
        ))

        # H3 style
        self._add_style_safe(ParagraphStyle(
            name='Heading3Custom',
            parent=self.styles['Heading3'],
            fontSize=12,
            spaceAfter=8,
            spaceBefore=10,
            textColor=HexColor('#3a3a3a'),
        ))

        # Body text style - use 'BodyTextCustom' to avoid conflict with built-in 'BodyText'
        self._add_style_safe(ParagraphStyle(
            name='BodyTextCustom',
            parent=self.styles['Normal'],
            fontSize=10,
            spaceAfter=8,
            spaceBefore=2,
            leading=14,
            alignment=TA_JUSTIFY,
        ))

        # List item style
        self._add_style_safe(ParagraphStyle(
            name='ListItemStyle',
            parent=self.styles['Normal'],
            fontSize=10,
            spaceAfter=4,
            leftIndent=20,
            bulletIndent=10,
        ))

        # Table cell style
        self._add_style_safe(ParagraphStyle(
            name='TableCell',
            parent=self.styles['Normal'],
            fontSize=9,
            leading=11,
        ))

        # Table header style
        self._add_style_safe(ParagraphStyle(
            name='TableHeader',
            parent=self.styles['Normal'],
            fontSize=9,
            leading=11,
            textColor=colors.white,
        ))

    def _clean_text(self, text: str) -> str:
        """Clean text for PDF rendering."""
        if not text:
            return ""
        # Remove extra whitespace
        text = re.sub(r'\s+', ' ', text).strip()
        # Escape special XML characters
        text = text.replace('&', '&amp;')
        text = text.replace('<', '&lt;')
        text = text.replace('>', '&gt;')
        return text

    def _extract_main_content(self, soup: BeautifulSoup) -> BeautifulSoup:
        """Extract the main content area from HTML."""
        # Remove unwanted elements
        for tag in soup.find_all(["script", "style", "iframe", "noscript",
                                   "svg", "canvas", "video", "audio", "form",
                                   "input", "button", "select", "textarea",
                                   "nav", "header", "footer", "aside"]):
            tag.decompose()

        # Remove by class/id patterns
        for selector in [".sidebar", ".menu", ".navigation", ".ad", ".ads",
                         ".comments", ".cookie", ".popup", ".modal",
                         "[role='navigation']", ".social", ".share"]:
            for tag in soup.select(selector):
                tag.decompose()

        # Try to find main content container
        main_content = None
        for selector in ["main", "article", ".content", ".main-content",
                         "#content", "#main", ".post", ".entry",
                         "[role='main']", ".article-body", ".post-content"]:
            main_content = soup.select_one(selector)
            if main_content:
                log(f"  Contenido principal: <{selector}>")
                return main_content

        # Fallback to body
        body = soup.find("body")
        if body:
            return body
        return soup

    def _parse_table(self, table_tag) -> list:
        """Parse an HTML table into ReportLab Table data."""
        rows = []

        # Get all rows (from thead, tbody, or directly)
        all_rows = table_tag.find_all("tr")

        for tr in all_rows:
            row = []
            cells = tr.find_all(["th", "td"])
            for cell in cells:
                text = self._clean_text(cell.get_text(strip=True))
                # Determine style based on cell type
                if cell.name == "th":
                    p = Paragraph(text, self.styles['TableHeader'])
                else:
                    p = Paragraph(text, self.styles['TableCell'])
                row.append(p)
            if row:
                rows.append(row)

        return rows

    def _create_table(self, table_data: list) -> Table | None:
        """Create a ReportLab Table from parsed data."""
        if not table_data or not table_data[0]:
            return None

        # Calculate column widths (distribute evenly with max width)
        num_cols = max(len(row) for row in table_data)
        available_width = A4[0] - 2 * inch  # Page width minus margins
        col_width = available_width / num_cols

        # Ensure all rows have same number of columns
        normalized_data = []
        for row in table_data:
            while len(row) < num_cols:
                row.append(Paragraph("", self.styles['TableCell']))
            normalized_data.append(row[:num_cols])

        table = Table(normalized_data, colWidths=[col_width] * num_cols)

        # Style the table
        style = TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), HexColor('#4a4a4a')),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
            ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
            ('FONTSIZE', (0, 0), (-1, -1), 9),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
            ('TOPPADDING', (0, 0), (-1, -1), 6),
            ('LEFTPADDING', (0, 0), (-1, -1), 6),
            ('RIGHTPADDING', (0, 0), (-1, -1), 6),
            ('GRID', (0, 0), (-1, -1), 0.5, HexColor('#cccccc')),
            ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, HexColor('#f9f9f9')]),
        ])
        table.setStyle(style)

        return table

    def _html_to_flowables(self, content: BeautifulSoup, url: str) -> list:
        """Convert HTML content to ReportLab flowables (paragraphs, tables, etc.)."""
        flowables = []

        # Add source header
        source_text = f"<b>Source:</b> {self._clean_text(url)}"
        flowables.append(Paragraph(source_text, self.styles['SourceHeader']))
        flowables.append(Spacer(1, 10))

        # Get title
        title = content.find("title") or content.find("h1")
        if title:
            title_text = self._clean_text(title.get_text(strip=True))
            if title_text:
                flowables.append(Paragraph(title_text, self.styles['Title1']))
                flowables.append(Spacer(1, 8))

        # Process content elements
        processed_tables = set()

        for element in content.find_all(["h1", "h2", "h3", "h4", "p", "ul", "ol", "table", "div"]):
            try:
                # Skip if this element is inside an already-processed table
                if element.find_parent("table") and id(element.find_parent("table")) in processed_tables:
                    continue

                if element.name in ["h1", "h2"]:
                    text = self._clean_text(element.get_text(strip=True))
                    if text and len(text) > 1:
                        style = 'Title1' if element.name == "h1" else 'Heading2Custom'
                        flowables.append(Paragraph(text, self.styles[style]))
                        flowables.append(Spacer(1, 4))

                elif element.name in ["h3", "h4"]:
                    text = self._clean_text(element.get_text(strip=True))
                    if text and len(text) > 1:
                        flowables.append(Paragraph(text, self.styles['Heading3Custom']))
                        flowables.append(Spacer(1, 2))

                elif element.name == "p":
                    text = self._clean_text(element.get_text(strip=True))
                    if text and len(text) > 5:
                        flowables.append(Paragraph(text, self.styles['BodyTextCustom']))

                elif element.name in ["ul", "ol"]:
                    items = []
                    for li in element.find_all("li", recursive=False):
                        text = self._clean_text(li.get_text(strip=True))
                        if text:
                            items.append(ListItem(
                                Paragraph(text, self.styles['ListItemStyle']),
                                bulletColor=HexColor('#333333')
                            ))
                    if items:
                        bullet_type = 'bullet' if element.name == "ul" else '1'
                        flowables.append(ListFlowable(items, bulletType=bullet_type))
                        flowables.append(Spacer(1, 6))

                elif element.name == "table":
                    if id(element) not in processed_tables:
                        processed_tables.add(id(element))
                        table_data = self._parse_table(element)
                        if table_data:
                            table = self._create_table(table_data)
                            if table:
                                flowables.append(Spacer(1, 8))
                                flowables.append(table)
                                flowables.append(Spacer(1, 8))

                elif element.name == "div":
                    # Only process divs that have direct text content
                    direct_text = ''.join(
                        str(child) for child in element.children
                        if isinstance(child, NavigableString)
                    ).strip()
                    if direct_text and len(direct_text) > 20:
                        text = self._clean_text(direct_text)
                        flowables.append(Paragraph(text, self.styles['BodyTextCustom']))

            except Exception as e:
                log(f"  ⚠ Error procesando <{element.name}>: {e}")
                continue

        # Ensure we have at least some content
        if len(flowables) <= 2:  # Only source header and spacer
            log(f"  ⚠ Poco contenido encontrado, extrayendo todo el texto...")
            all_text = self._clean_text(content.get_text(strip=True))
            if all_text:
                # Split into paragraphs by double newlines
                paragraphs = all_text.split('\n\n')
                for para in paragraphs:
                    para = para.strip()
                    if para and len(para) > 10:
                        flowables.append(Paragraph(para, self.styles['BodyTextCustom']))

        return flowables

    def convert_to_pdf(self, url: str, html_content: str,
                       soup: BeautifulSoup, index: int) -> Path | None:
        """
        Convert HTML content to a PDF file.

        Args:
            url: The source URL
            html_content: Raw HTML content
            soup: Parsed BeautifulSoup object
            index: Page index for filename

        Returns:
            Path to the created PDF file, or None if conversion failed.
        """
        log(f"Convirtiendo a PDF: página {index}")
        try:
            # Extract main content
            content = self._extract_main_content(soup.copy())

            # Generate PDF filename
            pdf_filename = f"page_{index:04d}.pdf"
            pdf_path = Path(self.temp_dir) / pdf_filename

            log(f"  Generando PDF con ReportLab...")

            # Create PDF document
            doc = SimpleDocTemplate(
                str(pdf_path),
                pagesize=A4,
                rightMargin=15*mm,
                leftMargin=15*mm,
                topMargin=15*mm,
                bottomMargin=15*mm
            )

            # Convert HTML to flowables
            flowables = self._html_to_flowables(content, url)

            if not flowables:
                log(f"  ⚠ No se pudo extraer contenido")
                return None

            # Build PDF
            doc.build(flowables)

            # Check file size
            pdf_size = pdf_path.stat().st_size
            log(f"  ✓ PDF creado: {pdf_size:,} bytes ({pdf_size/1024:.1f} KB)")

            if pdf_size < 500:
                log(f"  ⚠ PDF muy pequeño, puede estar incompleto")

            return pdf_path

        except Exception as e:
            log(f"  ✗ ERROR en conversión: {type(e).__name__}: {e}")
            import traceback
            log(f"  {traceback.format_exc()}")
            return None

    def get_temp_dir(self) -> str:
        """Return the temporary directory path."""
        return self.temp_dir

    def cleanup(self):
        """Clean up temporary files."""
        import shutil
        try:
            shutil.rmtree(self.temp_dir, ignore_errors=True)
        except Exception:
            pass
