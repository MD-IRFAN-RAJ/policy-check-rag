from pathlib import Path


def pdf_escape(text: str) -> str:
    return text.replace('\\', '\\\\').replace('(', '\\(').replace(')', '\\)')


def build_pdf(lines: list[str]) -> bytes:
    content_lines = [
        "BT",
        "/F1 16 Tf",
        "72 760 Td",
        f"({pdf_escape(lines[0])}) Tj",
        "0 -28 Td",
        "/F1 12 Tf",
    ]

    for line in lines[1:]:
        content_lines.append(f"({pdf_escape(line)}) Tj")
        content_lines.append("0 -20 Td")

    content_lines.append("ET")
    content_stream = "\n".join(content_lines).encode("ascii")

    objects = []
    objects.append(b"<< /Type /Catalog /Pages 2 0 R >>")
    objects.append(b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>")
    objects.append(
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
        b"/Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>"
    )
    objects.append(
        b"<< /Length " + str(len(content_stream)).encode("ascii") + b" >>\nstream\n"
        + content_stream
        + b"\nendstream"
    )
    objects.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")

    pdf = bytearray()
    pdf.extend(b"%PDF-1.4\n")

    offsets = [0]
    for i, obj in enumerate(objects, start=1):
        offsets.append(len(pdf))
        pdf.extend(f"{i} 0 obj\n".encode("ascii"))
        pdf.extend(obj)
        pdf.extend(b"\nendobj\n")

    xref_start = len(pdf)
    pdf.extend(f"xref\n0 {len(objects) + 1}\n".encode("ascii"))
    pdf.extend(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        pdf.extend(f"{off:010d} 00000 n \n".encode("ascii"))

    trailer = (
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\n"
        f"startxref\n{xref_start}\n%%EOF\n"
    )
    pdf.extend(trailer.encode("ascii"))

    return bytes(pdf)


def main() -> None:
    out_path = Path("policies/sample_policy.pdf")
    out_path.parent.mkdir(parents=True, exist_ok=True)

    lines = [
        "Company Security Policy - Sample",
        "1. Do not share passwords or API keys.",
        "2. Customer data must not leave approved systems.",
        "3. Do not include personal data in public channels.",
        "4. Use respectful, non-harassing language.",
    ]

    out_path.write_bytes(build_pdf(lines))
    print(f"Created: {out_path}")


if __name__ == "__main__":
    main()
