import os
from typing import Optional
from fastapi import HTTPException
from google import genai
from google.genai import types

from app.schemas.test_case import GeneratedTestcaseList

def _get_client() -> genai.Client:
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise HTTPException(status_code=500, detail="Chua cau hinh GEMINI_API_KEY")
    return genai.Client(api_key=api_key)

def generate_testcase_from_srs(srs_text: str, focus_feature: Optional[str]= None, max_cases: int = 10) -> GeneratedTestcaseList:
    client= _get_client()
    model_name = os.getenv("GEMINI_MODEL", "gemini-4-hydrogen")
    focus_note =(
        f"Tập trung vào chức năng :{focus_feature}"
        if focus_feature
        else "Phân tích toàn bộ các chức năng chính trong tài liệu."
    )

    prompt = f"""
Bạn là một chuyên gia kiểm thử phần mềm (Senior QA Engineer).
Hãy đọc kỹ tài liệu đặc tả yêu cầu (SRS) dưới đây và thiết kế tối đa {max_cases} Test Case chất lượng cao bằng tiếng Việt.

Yêu cầu bắt buộc:
1. {focus_note}
2. Phủ đầy đủ 3 loại kiểm thử (ghi đúng giá trị vào trường test_type):
   - "Functional": Luồng chính (Happy Path) và luồng phụ (Alternative Flow).
   - "Boundary": Phân tích giá trị biên (Boundary Value Analysis — min, max, min-1, max+1...).
   - "Negative": Trường hợp ngoại lệ, dữ liệu sai định dạng, bỏ trống trường bắt buộc.
3. Trường priority chỉ nhận một trong 3 giá trị: "High", "Medium", "Low".
4. Các bước thực hiện (steps) phải cụ thể, rõ ràng từng bước để tester làm theo được ngay.

--- NỘI DUNG TÀI LIỆU SRS ---
{srs_text[:25000]}
"""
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
        return GeneratedTestcaseList.model_validate_json(response.text)
    
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"lỗi khi gọi Gemini API: {str(e)}")
    