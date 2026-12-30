import hashlib
import io
import re
from collections import Counter
from dataclasses import dataclass

from docx import Document
from docx.table import Table
from docx.text.paragraph import Paragraph
from fastapi import HTTPException
from pypdf import PdfReader

MIN_SECTION_CHARS = 800
FALLBACK_CHUNK_SIZE = 12000


@dataclass
class ParsedSection:
    order_index: int
    heading: str
    content: str
    level: int  # 0 = Mở đầu / fallback, 1..3 = heading
    parent_index: int | None  # order_index của mục cha (map sang parent_id khi lưu DB)
    source_type: str  # 'docx_heading' | 'regex' | 'fallback_chunk'
    is_global_context: bool = False

    @property
    def char_count(self) -> int:
        return len(self.content)

    @property
    def content_hash(self) -> str:
        raw = f"{self.heading}\n{self.content}".encode()
        return hashlib.sha256(raw).hexdigest()


# ---------- 1. TIỆN ÍCH CHUYỂN BẢNG DOCX & LỌC HEADER/FOOTER PDF ----------


def _table_to_markdown(table: Table) -> str:
    """Chuyển bảng Word (validation, mã lỗi, phân quyền) sang Markdown table."""
    rows = []
    for row in table.rows:
        cells = [
            re.sub(r"\s+", " ", cell.text.strip()).replace("|", "\\|")
            for cell in row.cells
        ]
        if any(cells):
            rows.append(cells)

    if not rows:
        return ""

    col_count = max(len(r) for r in rows)
    normalized = [r + [""] * (col_count - len(r)) for r in rows]

    lines = [
        "| " + " | ".join(normalized[0]) + " |",
        "| " + " | ".join(["---"] * col_count) + " |",
    ]
    for r in normalized[1:]:
        lines.append("| " + " | ".join(r) + " |")
    return "\n".join(lines)


def _normalize_header_footer(line: str) -> str:
    """Chuẩn hóa số trang để phát hiện header/footer lặp lại (VD: 'Trang 5/80' -> 'Trang #/#')."""
    return re.sub(r"\d+", "#", line.strip())


def _extract_pdf_text(content: bytes) -> str:
    """Đọc PDF theo từng trang và tự lọc header/footer xuất hiện ở > 50% số trang."""
    reader = PdfReader(io.BytesIO(content))
    pages_lines: list[list[str]] = []
    for page in reader.pages:
        text = page.extract_text() or ""
        lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
        pages_lines.append(lines)

    num_pages = len(pages_lines)
    repeating_edges = set()
    if num_pages >= 3:
        edge_counter = Counter()
        for lines in pages_lines:
            edges = set(_normalize_header_footer(ln) for ln in (lines[:2] + lines[-2:]))
            edge_counter.update(edges)
        repeating_edges = {
            pattern
            for pattern, count in edge_counter.items()
            if count > num_pages * 0.5
        }

    cleaned_pages = []
    for lines in pages_lines:
        kept = [
            ln for ln in lines if _normalize_header_footer(ln) not in repeating_edges
        ]
        cleaned_pages.append("\n".join(kept))

    return "\n\n".join(cleaned_pages).strip()


# ---------- 2. TÁCH SECTION TỪ DOCX (LẤY CẢ PARAGRAPH & TABLE ĐÚNG THỨ TỰ) ----------


def _parse_docx_with_headings(content: bytes) -> tuple[str, list[dict] | None]:
    """
    Trả về (raw_text, raw_sections_or_None).
    Nếu DOCX có dùng Word Heading style -> tách trực tiếp (source_type='docx_heading').
    Nếu DOCX không dùng Heading style -> trả None để chuyển sang tách bằng regex.
    """
    doc = Document(io.BytesIO(content))
    blocks: list[tuple[str, int, str]] = []  # (type: 'heading'|'text', level, text)
    has_real_heading = False

    for child in doc.element.body.iterchildren():
        if child.tag.endswith("}p"):
            p = Paragraph(child, doc)
            text = p.text.strip()
            if not text:
                continue
            style_name = (p.style.name if p.style else "") or ""
            # Bỏ qua mục lục tự động của Word
            if style_name.upper().startswith("TOC"):
                continue
            m = re.match(r"Heading\s*(\d+)", style_name, re.IGNORECASE)
            if m:
                level = min(3, max(1, int(m.group(1))))
                has_real_heading = True
                blocks.append(("heading", level, text))
            else:
                blocks.append(("text", 0, text))
        elif child.tag.endswith("}tbl"):
            md_table = _table_to_markdown(Table(child, doc))
            if md_table:
                blocks.append(("text", 0, md_table))

    raw_text = "\n\n".join(b[2] for b in blocks).strip()
    if not has_real_heading:
        return raw_text, None

    sections: list[dict] = []
    current = {"heading": "Mở đầu", "level": 0, "parts": [], "is_global": True}

    for kind, level, text in blocks:
        if kind == "heading":
            if current["parts"] or current["level"] > 0:
                sections.append(current)
            current = {"heading": text, "level": level, "parts": [], "is_global": False}
        else:
            current["parts"].append(text)

    if current["parts"] or current["level"] > 0:
        sections.append(current)

    return raw_text, sections


# ---------- 3. TÁCH SECTION BẰNG REGEX + HEURISTIC (PDF / MD / TXT / DOCX KHÔNG STYLE) ----------


def _is_toc_line(line: str) -> bool:
    """Nhận diện dòng Mục lục (kết thúc bằng dấu chấm dẫn tới số trang hoặc khoảng trắng + số trang)."""
    if re.search(r"\.{3,}\s*\d+\s*$", line):
        return True
    if re.match(r"^\d+(\.\d+)*\.?\s+.+\s{2,}\d+\s*$", line):
        return True
    return False


def _detect_heading_level(line: str, has_multilevel: bool) -> int | None:
    """Heuristic phân biệt Heading thật với dòng liệt kê bước ('1. Nhập email')."""
    s = line.strip()
    if not s or len(s) > 120:
        return None
    if s.endswith((".", ":", ",", ";")):
        return None
    if _is_toc_line(s):
        return None

    # Markdown heading (#, ##, ###)
    md = re.match(r"^(#{1,3})\s+(.+)", s)
    if md:
        return len(md.group(1))

    # Đánh số nhiều cấp (2.1, 2.1.3) -> độ tin cậy cao
    multi = re.match(r"^(\d+(?:\.\d+)+)\.?\s+\S+", s)
    if multi:
        depth = len(multi.group(1).split("."))
        return min(3, depth)

    # Từ khóa cấu trúc rõ ràng (CHƯƠNG 1, PHẦN 2, UC-01)
    if re.match(r"^(?:CHƯƠNG|PHẦN|CHAPTER|SECTION|UC[-_]\d+)\b", s, re.IGNORECASE):
        return 1

    # Đánh số 1 cấp (1. TỔNG QUAN) -> chỉ nhận khi viết HOA hoặc cả file không có đánh số nhiều cấp
    single = re.match(r"^(\d+)\.\s+(.+)", s)
    if single:
        title_part = single.group(2).strip()
        letters = [ch for ch in title_part if ch.isalpha()]
        upper_ratio = (
            (sum(1 for ch in letters if ch.isupper()) / len(letters)) if letters else 0
        )
        if upper_ratio >= 0.7 or (not has_multilevel and len(s) <= 80):
            return 1

    return None


def _parse_text_by_regex(raw_text: str) -> list[dict]:
    lines = raw_text.splitlines()

    # Loại bỏ các dòng thuộc phần Mục lục (TOC)
    filtered_lines: list[str] = []
    in_toc_block = False
    for ln in lines:
        stripped = ln.strip()
        if re.match(r"^(MỤC LỤC|TABLE OF CONTENTS)$", stripped, re.IGNORECASE):
            in_toc_block = True
            continue
        if _is_toc_line(stripped):
            continue
        if in_toc_block:
            # Thoát khỏi khối Mục lục khi gặp dòng dài hoặc hết kiểu dòng ngắn
            if len(stripped) > 100:
                in_toc_block = False
            elif stripped == "":
                continue
            else:
                in_toc_block = False
        filtered_lines.append(ln)

    has_multilevel = any(
        re.match(r"^\d+(?:\.\d+)+\.?\s+\S+", ln.strip())
        and not _is_toc_line(ln.strip())
        for ln in filtered_lines
    )

    sections: list[dict] = []
    current = {"heading": "Mở đầu", "level": 0, "parts": [], "is_global": True}
    found_any_heading = False

    for ln in filtered_lines:
        level = _detect_heading_level(ln, has_multilevel)
        if level is not None:
            found_any_heading = True
            if current["parts"] or current["level"] > 0:
                sections.append(current)
            clean_heading = re.sub(r"^#{1,3}\s+", "", ln.strip())
            current = {
                "heading": clean_heading,
                "level": level,
                "parts": [],
                "is_global": False,
            }
        else:
            if ln.strip():
                current["parts"].append(ln)

    if current["parts"] or current["level"] > 0:
        sections.append(current)

    if not found_any_heading:
        return []

    # Nếu cùng 1 heading xuất hiện 2 lần (do lọt mục lục), bỏ bản đầu rỗng/ngắn
    seen = {}
    deduped = []
    for sec in sections:
        key = sec["heading"].strip().lower()
        body_len = len("\n".join(sec["parts"]).strip())
        if key in seen and seen[key]["body_len"] < 50:
            deduped.remove(seen[key]["ref"])
        seen[key] = {"body_len": body_len, "ref": sec}
        deduped.append(sec)

    return deduped


# ---------- 4. GỘP MỤC RỖNG / NHỎ (< 800 KÝ TỰ) & FALLBACK CHUNK ----------


def _finalize_sections(
    raw_sections: list[dict], source_type: str
) -> list[ParsedSection]:
    """Loại bỏ/gộp mục rỗng & mục nhỏ (< 800 ký tự), đồng thời gán level + parent_index."""
    cleaned = []
    pending_parent_heading: str | None = None
    pending_parent_level: int | None = None
    for sec in raw_sections:
        content = "\n\n".join(sec["parts"]).strip()

        # Mục Mở đầu rỗng -> bỏ qua
        if sec["level"] == 0 and not content:
            continue

        # Mục cha rỗng (VD: Heading 1 chỉ chứa tiêu đề chương) -> gắn tên chương vào mục con kế tiếp
        if not content:
            pending_parent_heading = (
                f"{pending_parent_heading} > {sec['heading']}"
                if pending_parent_heading
                else sec["heading"]
            )
            pending_parent_level = (
                min(pending_parent_level, sec["level"])
                if pending_parent_level is not None
                else sec["level"]
            )
            continue

        heading = sec["heading"]
        level = sec["level"]
        if pending_parent_heading:
            heading = f"{pending_parent_heading} > {heading}"
            level = min(level, pending_parent_level)
            pending_parent_heading = None
            pending_parent_level = None

        cleaned.append(
            {
                "heading": heading[:500],
                "level": level,
                "content": content,
                "is_global": sec["is_global"],
            }
        )

    # Gộp các mục quá nhỏ (< MIN_SECTION_CHARS) vào mục trước đó (trừ mục Mở đầu)
    merged: list[dict] = []
    for item in cleaned:
        if (
            merged
            and item["level"] > 1
            and not item["is_global"]
            and not merged[-1]["is_global"]
            and len(item["content"]) < MIN_SECTION_CHARS
            and len(merged[-1]["content"]) + len(item["content"]) <= FALLBACK_CHUNK_SIZE
        ):
            merged[-1]["content"] += f"\n\n### {item['heading']}\n{item['content']}"
        else:
            merged.append(item)

    # Tính parent_index theo phân cấp level (stack)
    result: list[ParsedSection] = []
    stack: list[tuple[int, int]] = []  # (level, order_index)

    for idx, item in enumerate(merged, start=1):
        lvl = item["level"]
        parent_idx = None
        if lvl > 0:
            while stack and stack[-1][0] >= lvl:
                stack.pop()
            if stack:
                parent_idx = stack[-1][1]
            stack.append((lvl, idx))

        result.append(
            ParsedSection(
                order_index=idx,
                heading=item["heading"],
                content=item["content"],
                level=lvl,
                parent_index=parent_idx,
                source_type=source_type,
                is_global_context=item["is_global"],
            )
        )

    return result


def _fallback_chunk_text(
    raw_text: str, chunk_size: int = FALLBACK_CHUNK_SIZE
) -> list[ParsedSection]:
    """Dự phòng (Hướng 1): chia theo đoạn văn ~12.000 ký tự khi tài liệu không tách được heading."""
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", raw_text) if p.strip()]
    chunks: list[str] = []
    current_parts: list[str] = []
    current_len = 0

    for p in paragraphs:
        if current_len + len(p) > chunk_size and current_parts:
            chunks.append("\n\n".join(current_parts))
            current_parts = [p]
            current_len = len(p)
        else:
            current_parts.append(p)
            current_len += len(p) + 2

    if current_parts:
        chunks.append("\n\n".join(current_parts))

    return [
        ParsedSection(
            order_index=idx,
            heading=f"Phần {idx} (Tự động chia đoạn)",
            content=chunk,
            level=0,
            parent_index=None,
            source_type="fallback_chunk",
            is_global_context=False,
        )
        for idx, chunk in enumerate(chunks, start=1)
    ]


# ---------- 5. HÀM CHÍNH GỌI TỪ ROUTER ----------


def parse_srs_file(
    filename: str | None, content: bytes
) -> tuple[str, list[ParsedSection]]:
    """Đọc file SRS, trả về (raw_text, danh_sach_sections)."""
    if not filename or "." not in filename:
        raise HTTPException(
            status_code=400, detail="Tên file không hợp lệ hoặc thiếu phần mở rộng"
        )
    ext = filename.lower().rsplit(".", 1)[-1]

    if ext == "docx":
        raw_text, docx_sections = _parse_docx_with_headings(content)
        if not raw_text:
            raise HTTPException(
                status_code=400, detail="File DOCX không có nội dung văn bản"
            )
        if docx_sections:
            sections = _finalize_sections(docx_sections, source_type="docx_heading")
            if sections:
                return raw_text, sections
        # DOCX không dùng Heading style -> fallback qua regex
        regex_sections = _parse_text_by_regex(raw_text)
        if regex_sections:
            sections = _finalize_sections(regex_sections, source_type="regex")
            if sections:
                return raw_text, sections
        return raw_text, _fallback_chunk_text(raw_text)

    if ext == "pdf":
        raw_text = _extract_pdf_text(content)
    elif ext in ("txt", "md"):
        raw_text = content.decode("utf-8", errors="ignore").strip()
    else:
        raise HTTPException(
            status_code=400, detail="Chỉ hỗ trợ file .pdf, .docx, .txt hoặc .md"
        )

    if not raw_text:
        raise HTTPException(status_code=400, detail="File không có nội dung văn bản")

    regex_sections = _parse_text_by_regex(raw_text)
    if regex_sections:
        sections = _finalize_sections(regex_sections, source_type="regex")
        if sections:
            return raw_text, sections

    return raw_text, _fallback_chunk_text(raw_text)
