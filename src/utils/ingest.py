import docx
import pdfplumber
import pytesseract
from PIL import Image
import time
import io
import os
import logging

# --- SILENCE PDFMINER NOISE ---
# This prevents "P0 invalid float" warnings from cluttering your console
logging.getLogger("pdfminer").setLevel(logging.ERROR)

def format_table_to_markdown(table_data):
    """
    Helper: Convert a list of lists (table) into a Markdown formatted string.
    """
    if not table_data:
        return ""
    
    # Filter out empty rows/None values
    cleaned_table = [[str(cell) if cell is not None else "" for cell in row] for row in table_data]
    
    if not cleaned_table:
        return ""

    # Create Markdown Table
    try:
        # 1. Header
        markdown = "\n" + "| " + " | ".join(cleaned_table[0]) + " |\n"
        # 2. Separator
        markdown += "| " + " | ".join(["---"] * len(cleaned_table[0])) + " |\n"
        # 3. Rows
        for row in cleaned_table[1:]:
            markdown += "| " + " | ".join(row) + " |\n"
        return markdown + "\n"
    except Exception:
        return ""

def perform_ocr_on_image(image_obj):
    try:
        # Convert to PIL Image if it isn't already
        if not isinstance(image_obj, Image.Image):
            image_obj = Image.open(io.BytesIO(image_obj))
        
        # Hardcode path if necessary (Uncomment next line if on Windows and Tesseract isn't in PATH)
        # pytesseract.pytesseract.tesseract_cmd = r'C:\Program Files\Tesseract-OCR\tesseract.exe'
        
        text = pytesseract.image_to_string(image_obj)
        return text.strip()
    except Exception as e:
        # Fails silently to keep ingestion moving
        return ""

def extract_text_from_pdf(path):
    print("\n========== EXTRACT PDF (Text + Tables + OCR) ==========")
    start = time.time()
    
    full_text = []

    try:
        with pdfplumber.open(path) as pdf:
            print(f"📄 Pages: {len(pdf.pages)}")
            
            for i, page in enumerate(pdf.pages):
                page_content = []
                print(f"  ➤ Processing Page {i+1}...")

                try:
                    # 1. Extract Standard Text
                    # 'layout=True' can be unstable with complex PDFs, so we default to standard
                    text = page.extract_text() or ""
                    if text:
                        page_content.append(text)

                    # 2. Extract Tables
                    # We wrap this specifically because complex color patterns often break table detection
                    try:
                        tables = page.extract_tables()
                        if tables:
                            print(f"    Found {len(tables)} table(s)")
                            for table in tables:
                                table_md = format_table_to_markdown(table)
                                page_content.append(f"\n[TABLE DATA]:\n{table_md}")
                    except Exception as e:
                        print(f"    ⚠️ Table extraction skipped for page {i+1}: {e}")

                    # 3. OCR / Image Processing
                    # Only try this if we have images and are not just seeing background vector graphics
                    if page.images and len(page.images) < 10: # Skip if too many small images (icons)
                        print(f"    Found {len(page.images)} image(s)...")
                        for img_dict in page.images:
                            try:
                                # Safe cropping
                                x0 = max(0, img_dict['x0'])
                                top = max(0, img_dict['top'])
                                x1 = min(page.width, img_dict['x1'])
                                bottom = min(page.height, img_dict['bottom'])
                                
                                if x1 - x0 < 50 or bottom - top < 50: continue # Skip tiny images

                                cropped_page = page.crop((x0, top, x1, bottom))
                                # Lower resolution to 200 to speed up and reduce errors
                                img_obj = cropped_page.to_image(resolution=200).original
                                ocr_text = perform_ocr_on_image(img_obj)
                                
                                if len(ocr_text) > 10: 
                                    page_content.append(f"\n[IMAGE CONTENT]:\n{ocr_text}")
                            except Exception:
                                continue

                    # Fallback: Scanned Page Check
                    if len(text) < 50 and not page_content:
                        print("    Low text detected. Attempting full-page OCR...")
                        try:
                            im = page.to_image(resolution=200)
                            ocr_text = perform_ocr_on_image(im.original)
                            page_content.append(ocr_text)
                        except Exception:
                            pass

                    full_text.append("\n".join(page_content))

                except Exception as e:
                    print(f"  ❌ Error reading Page {i+1}: {e} (Skipping page)")
                    continue

    except Exception as e:
        print(f"❌ Critical PDF Error: {e}")
        return ""

    print(f"📌 Done PDF extraction in {time.time()-start:.2f}s")
    return "\n\n".join(full_text)

def extract_text_from_docx(path):
    print("\n========== EXTRACT DOCX (Text + Tables) ==========")
    start = time.time()

    print(f"🔍 DEBUG: Extraction starting for path: {path}")
    if not os.path.exists(path):
        print(f"❌ DEBUG: Path does NOT exist: {path}")
    else:
        size = os.path.getsize(path)
        print(f"✅ DEBUG: Path exists. Size: {size} bytes")
        if size > 4:
            with open(path, 'rb') as f:
                header = f.read(4)
                print(f"🔍 DEBUG: File Header: {header}")
                if header != b'PK\x03\x04':
                    print("⚠️ WARNING: File does not start with ZIP signature (PK).")

    try:
        doc = docx.Document(path)
        full_text = []

        # 1. Paragraphs
        for p in doc.paragraphs:
            if p.text.strip():
                full_text.append(p.text)

        # 2. Tables
        if doc.tables:
            print(f"    Found {len(doc.tables)} tables")
            for table in doc.tables:
                data = []
                for row in table.rows:
                    text_row = [cell.text.strip() for cell in row.cells]
                    data.append(text_row)
                
                table_md = format_table_to_markdown(data)
                full_text.append(f"\n[TABLE DATA]:\n{table_md}")

        print(f"📌 DOCX extracted in {time.time()-start:.2f}s")
        return "\n".join(full_text)
    except Exception as e:
        print(f"❌ DOCX Error: {e}")
        return ""

def extract_text_from_txt(file_stream):
    print("\n========== EXTRACT TXT ==========")
    start = time.time()
    try:
        data = file_stream.read()
        text = data.decode("utf-8", errors="ignore")
        print(f"📌 TXT extracted in {time.time()-start:.2f}s")
        return text
    except Exception as e:
        print(f"❌ TXT Error: {e}")
        return ""