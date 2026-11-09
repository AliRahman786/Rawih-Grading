"""
Utility for generating minimal, structurally valid sample PDF bytes for automated testing.
Produces:
1. Valid text-based Arabic PDF.
2. Partially accepted PDF (mixed pages with one blank page).
3. Image-only / textless PDF (rejected).
4. Corrupted file bytes (rejected).
5. Oversized or tiny file.
"""
import zlib


def create_minimal_pdf_bytes(pages_text: list[str]) -> bytes:
    """
    Constructs a structurally valid multi-page PDF byte string with embedded text content streams.
    """
    objects = []
    
    # Obj 1: Catalog
    objects.append(b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n")
    
    # Kids array reference
    num_pages = len(pages_text)
    kids_refs = " ".join([f"{3 + i * 2} 0 R" for i in range(num_pages)])
    
    # Obj 2: Pages dictionary
    objects.append(f"2 0 obj\n<< /Type /Pages /Kids [{kids_refs}] /Count {num_pages} >>\nendobj\n".encode("ascii"))
    
    obj_id = 3
    for text in pages_text:
        # Encode text in stream
        content_stream = b"BT\n/F1 12 Tf\n100 700 Td\n"
        if text:
            # Escape parentheses and backslashes
            escaped = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
            # UTF-8 encoded text inside Tj
            content_stream += f"({escaped}) Tj\n".encode("utf-8")
        content_stream += b"ET\n"
        
        stream_len = len(content_stream)
        
        # Page object
        page_obj = f"{obj_id} 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents {obj_id + 1} 0 R >>\nendobj\n"
        objects.append(page_obj.encode("ascii"))
        
        # Content stream object
        stream_obj = f"{obj_id + 1} 0 obj\n<< /Length {stream_len} >>\nstream\n".encode("ascii") + content_stream + b"\nendstream\nendobj\n"
        objects.append(stream_obj)
        
        obj_id += 2

    # Build xref table
    header = b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n"
    offsets = [0]
    body = b""
    
    current_offset = len(header)
    for obj in objects:
        offsets.append(current_offset)
        body += obj
        current_offset += len(obj)
        
    xref_offset = len(header) + len(body)
    total_objs = len(offsets)
    
    xref = f"xref\n0 {total_objs}\n0000000000 65535 f \n".encode("ascii")
    for offset in offsets[1:]:
        xref += f"{offset:010d} 00000 n \n".encode("ascii")
        
    trailer = f"trailer\n<< /Size {total_objs} /Root 1 0 R >>\nstartxref\n{xref_offset}\n%%EOF\n".encode("ascii")
    
    return header + body + xref + trailer


def create_image_only_pdf_bytes() -> bytes:
    """
    Produces a valid PDF containing /Type /Page and graphics/images but ZERO text layer (BT ... ET).
    """
    catalog = b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n"
    pages = b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n"
    page = b"3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R >>\nendobj\n"
    
    # Graphic commands only: rectangle and stroke (no text, simulates scanned image layer)
    graphic_stream = b"q\n10 10 200 200 re\nf\nQ\n"
    stream_obj = f"4 0 obj\n<< /Length {len(graphic_stream)} >>\nstream\n".encode("ascii") + graphic_stream + b"\nendstream\nendobj\n"
    
    header = b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n"
    objects = [catalog, pages, page, stream_obj]
    
    offsets = [0]
    body = b""
    current_offset = len(header)
    for obj in objects:
        offsets.append(current_offset)
        body += obj
        current_offset += len(obj)
        
    xref_offset = len(header) + len(body)
    total_objs = len(offsets)
    
    xref = f"xref\n0 {total_objs}\n0000000000 65535 f \n".encode("ascii")
    for offset in offsets[1:]:
        xref += f"{offset:010d} 00000 n \n".encode("ascii")
        
    trailer = f"trailer\n<< /Size {total_objs} /Root 1 0 R >>\nstartxref\n{xref_offset}\n%%EOF\n".encode("ascii")
    
    return header + body + xref + trailer
