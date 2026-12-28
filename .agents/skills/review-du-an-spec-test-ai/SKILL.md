---
name: review-du-an-spec-test-ai
description: >-
  Dùng khi người dùng yêu cầu review code, rà soát lỗi, kiểm tra chất lượng một file,
  một module vừa viết hoặc toàn bộ dự án ai-qa-manager (FastAPI + SQLAlchemy + pgvector + Gemini + Next.js).
  Trả về báo cáo phân loại rõ mức độ (Bắt buộc sửa / Nên sửa / Đạt chuẩn) kèm file, số dòng và hướng dẫn sửa chi tiết.
  KHÔNG tự ý chỉnh sửa mã nguồn khi người dùng chỉ yêu cầu review, và KHÔNG dùng để sinh hay chuẩn hóa nội dung Test Case từ SRS.
---

# Quy trình Review Dự án `ai-qa-manager` (SpecTest AI)

Khi được yêu cầu review code (toàn dự án, một module hoặc các file vừa chỉnh sửa), thực hiện lần lượt **5 bước rà soát** sau bằng cách đọc trực tiếp các file liên quan trong `backend/` (và `frontend/` nếu có):

## Bước 1: Xác định phạm vi review
- Nếu người dùng chỉ định file/module cụ thể (ví dụ `bug_router.py`, `Bước 5`, `Module 3`) $\rightarrow$ đọc đúng các file thuộc module đó cùng các file liên quan trực tiếp (`models/`, `schemas/`, `services/`, `routers/`, `main.py`).
- Nếu yêu cầu review toàn dự án $\rightarrow$ quét danh sách file trong `backend/app/` (bỏ qua `venv/` và `__pycache__/`) và `frontend/src/` (nếu có), đọc theo từng tầng `models` $\rightarrow$ `schemas` $\rightarrow$ `services` $\rightarrow$ `routers` $\rightarrow$ `main.py`.

## Bước 2: Rà soát đồng bộ 3 tầng (`models/` ↔ `schemas/` ↔ `routers/`)
Kiểm tra kỹ các lỗi rất hay phát sinh trong dự án này:
1. **Lệch tên trường giữa Entity và DTO:** Đối chiếu từng thuộc tính trong `models/*.py` với `schemas/*.py` (ví dụ `filename` vs `file_name`, `is_global_context` vs `is_global_content`, `upload_at` vs `uploaded_at`, `coverage_percent` vs `covered_percent`, `preconditions` vs `precondition`).
2. **Pydantic v2 Config:** Mọi `*Response` schema trả về từ SQLAlchemy Model phải có `model_config = ConfigDict(from_attributes=True)`.
3. **Đăng ký Model & Router:**
   - Mọi file model mới trong `models/` đã được import vào `backend/app/models/__init__.py` chưa?
   - Mọi router mới trong `routers/` đã được `app.include_router(...)` trong `backend/app/main.py` chưa?
4. **Cú pháp FastAPI Decorator:** Mọi `@router.get`, `@router.post`, `@router.patch`, `@router.delete` bắt buộc có đối số `path` đầu tiên (dù là `""`).

## Bước 3: Rà soát Database, SQLAlchemy & `pgvector`
1. **Định nghĩa cột & Khóa ngoại:**
   - Khóa chính dùng `primary_key=True` (tránh gõ nhầm `key=True`).
   - `ForeignKey(...)` trỏ đúng tên bảng thực tế (`projects.id`, `srs_documents.id`, `srs_sections.id`, `test_case.id`, `bug_reports.id`) và viết đúng chính tả `ondelete="CASCADE"` / `"SET NULL"`.
   - Nếu thêm cột mới vào bảng đã tồn tại $\rightarrow$ nhắc kiểm tra đã chạy `ALTER TABLE` trong PostgreSQL chưa.
2. **Truy vấn & Transaction:**
   - `.filter(...)` phải truyền biểu thức so sánh (`Model.col == val`), không truyền `col=val` hay truyền nguyên class Model.
   - Dùng `outerjoin` (LEFT JOIN) khi join qua khóa ngoại `nullable=True`.
   - Trong `BackgroundTasks`, tuyệt đối không dùng lại `db` của request; phải tự tạo `db = SessionLocal()` và đóng trong `finally`, có `db.rollback()` khi bắt exception.
3. **Vector Search (`pgvector`):**
   - Số chiều `Vector(dim)` trong Model phải khớp 100% với số chiều trả về từ Embedding model.
   - Truy vấn tìm tương đồng phải lọc đúng `project_id` (`WHERE project_id = ...`) và chuyển đổi chính xác giữa Cosine Distance (`<=>`) và Similarity (`1 - distance`).

## Bước 4: Rà soát Nghiệp vụ QA, AI Service & Bảo mật
1. **Kết nối AI (`services/ai_service.py`):**
   - Dùng đúng `genai.Client(...)` (chữ `C` hoa), không hardcode `GEMINI_API_KEY` trong code hay commit `.env`.
   - Structured Output khớp chính xác Pydantic schema (`GeneratedTestcaseList.test_case` v.v.).
   - Có xử lý lỗi/retry cho lỗi tạm thời (`503 UNAVAILABLE`, `429`) và không làm treo HTTP request khi xử lý nhiều mục.
2. **Bảo mật & Toàn vẹn dữ liệu:**
   - Kiểm tra tồn tại `project_id` / `srs_id` (trả `404` nếu không có).
   - Kiểm tra các ID con (ví dụ `section_ids`, `duplicate_of_id`) có thực sự thuộc đúng `srs_id` / `project_id` cha hay không.
   - Kiểm soát ngân sách (Global Context `<= 8000` ký tự; `io.BytesIO` phải gọi `buffer.seek(0)` trước khi trả `StreamingResponse`).
3. **Frontend (nếu có):** Kiểm tra đã bật `CORSMiddleware` ở Backend, xử lý trạng thái `loading` / lỗi khi gọi AI, không lộ API Key ở client.

## Bước 5: Trình bày Báo cáo Review chuẩn 3 mức
Luôn xuất báo cáo ngắn gọn, rõ ràng bằng tiếng Việt theo đúng cấu trúc:

1. **Tổng quan phạm vi đã review:** Liệt kê các file đã kiểm tra và chấm điểm nhanh tình trạng hiện tại (VD: *Ổn định / Có lỗi cần sửa trước khi chạy*).
2. **Mức 1 — Bắt buộc sửa (Lỗi gây crash, sai dữ liệu hoặc lỗ hổng bảo mật):**
   - Ghi rõ `[tên_file](file:///...)` + số dòng + nguyên nhân + đoạn code gợi ý sửa.
3. **Mức 2 — Nên cải thiện (Chất lượng code, edge case QA, hiệu năng, dễ bảo vệ đồ án):**
   - Gợi ý gọn nhẹ, thực tế cho phạm vi đồ án MVP (tránh over-engineering).
4. **Mức 3 — Các điểm đã làm tốt:**
   - Nêu ngắn gọn những phần đã đạt chuẩn kiến trúc/nghiệp vụ để người dùng tự tin nắm vững.

## Giới hạn
- **CHỈ ĐỌC & BÁO CÁO:** Không tự ý chỉnh sửa file mã nguồn khi người dùng chỉ yêu cầu review. Chỉ sửa file sau khi người dùng xem báo cáo và xác nhận đồng ý.
- Luôn giữ giọng văn rõ ràng, giải thích "vì sao lỗi" để người dùng hiểu bản chất và tự sửa được.
