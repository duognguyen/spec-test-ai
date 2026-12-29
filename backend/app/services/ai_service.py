import os
import re
import time
from typing import List
from fastapi import HTTPException
from google import genai
from google.genai import types

from app.schemas.test_case import GeneratedTestcaseItem, GeneratedTestcaseList

PROMPT_TOTAL_BUDGET = 12000
MIN_SECTION_BUDGET = 3000


def _get_client() -> genai.Client:
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise HTTPException(status_code=500, detail="Chưa cấu hình GEMINI_API_KEY")
    return genai.Client(api_key=api_key)


def _split_into_subchunks(text: str, max_chars: int) -> List[str]:
    """Chia 1 section quá dài thành nhiều sub-chunk theo đoạn văn, giữ overlap 1 đoạn cuối."""
    if len(text) <= max_chars:
        return [text]

    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    chunks: List[str] = []
    current: List[str] = []
    current_len = 0

    for p in paragraphs:
        if current_len + len(p) > max_chars and current:
            chunks.append("\n\n".join(current))
            # Giữ lại 1 đoạn cuối làm overlap ngữ cảnh nếu đoạn đó không quá lớn
            overlap = [current[-1]] if len(current[-1]) < max_chars // 3 else []
            current = overlap + [p]
            current_len = sum(len(x) for x in current)
        else:
            current.append(p)
            current_len += len(p) + 2

    if current:
        chunks.append("\n\n".join(current))
    return chunks


def _call_gemini_with_retry(prompt: str, max_retries: int = 2) -> GeneratedTestcaseList:
    """Gọi Gemini với Structured Output và tự thử lại nếu gặp lỗi tạm thời (503/429)."""
    client = _get_client()
    model_name = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")

    last_error = None
    for attempt in range(max_retries + 1):
        try:
            response = client.models.generate_content(
                model=model_name,
                contents=prompt,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    response_schema=GeneratedTestcaseList,
                    temperature=0.2,
                ),
            )
            if response.parsed:
                return response.parsed
            if not response.text:
                raise ValueError("Gemini không trả về nội dung JSON hợp lệ")
            return GeneratedTestcaseList.model_validate_json(response.text)
        except Exception as e:
            last_error = e
            err_str = str(e)
            if (
                "503" in err_str
                or "429" in err_str
                or "RESOURCE_EXHAUSTED" in err_str
            ) and attempt < max_retries:
                time.sleep(2 * (attempt + 1))
                continue
            raise last_error


def generate_testcases_for_section(
    section_heading: str,
    section_content: str,
    global_context: str = "",
    max_cases: int = 6,
) -> List[GeneratedTestcaseItem]:
    """Sinh Test Case cho 1 section cụ thể, có kèm Global Context và tự sub-chunk nếu dài."""
    # Ngân sách động cho nội dung section
    section_budget = max(MIN_SECTION_BUDGET, PROMPT_TOTAL_BUDGET - len(global_context))
    subchunks = _split_into_subchunks(section_content, max_chars=section_budget)

    all_items: List[GeneratedTestcaseItem] = []
    existing_titles: List[str] = []

    for idx, chunk in enumerate(subchunks, start=1):
        ref_block = (
            f"=== PHẦN THAM CHIẾU / NGỮ CẢNH CHUNG (CHỈ ĐỌC ĐỂ HIỂU QUY TẮC & PHÂN QUYỀN, KHÔNG SINH TEST CASE CHO PHẦN NÀY) ===\n{global_context}\n\n"
            if global_context
            else ""
        )
        dedup_block = (
            "Các tiêu đề Test Case ĐÃ SINH trước đó (KHÔNG lặp lại các trường hợp này):\n- "
            + "\n- ".join(existing_titles)
            + "\n\n"
            if existing_titles
            else ""
        )

        prompt = f"""
Bạn là một chuyên gia kiểm thử phần mềm (Senior QA Engineer).
Hãy thiết kế tối đa {max_cases} Test Case chất lượng cao bằng tiếng Việt CHỈ cho mục được chỉ định bên dưới.

Yêu cầu bắt buộc:
1. Chỉ sinh Test Case cho "PHẦN CẦN SINH TEST CASE", tận dụng thông tin phân quyền/thuật ngữ từ "PHẦN THAM CHIẾU" nếu liên quan.
2. Phủ đầy đủ 3 loại kiểm thử (ghi đúng giá trị vào trường test_type):
   - "Functional": Luồng chính (Happy Path) và luồng phụ (Alternative Flow).
   - "Boundary": Phân tích giá trị biên (Boundary Value Analysis — min, max, min-1, max+1...).
   - "Negative": Ngoại lệ, sai phân quyền, dữ liệu sai định dạng, bỏ trống trường bắt buộc.
3. Trường priority chỉ nhận: "High", "Medium", "Low".
4. Trường test_data phải nêu rõ giá trị đầu vào cụ thể (nhất là giá trị biên và giá trị sai).
5. Các bước thực hiện (steps) cụ thể từng bước để tester làm theo được ngay.

{dedup_block}{ref_block}=== PHẦN CẦN SINH TEST CASE: {section_heading} (Đoạn {idx}/{len(subchunks)}) ===
{chunk}
"""
        result = _call_gemini_with_retry(prompt)
        for item in result.test_case:
            # Lọc trùng tiêu đề cơ bản giữa các sub-chunk
            if item.title.strip().lower() not in {t.lower() for t in existing_titles}:
                all_items.append(item)
                existing_titles.append(item.title.strip())

    return all_items