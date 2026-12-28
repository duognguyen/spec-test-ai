---
description: Quy ước kiến trúc, tên bảng/cột thực tế và nguyên tắc làm việc từng bước cho dự án AI-Driven QA & Test Management (SpecTest AI / ai-qa-manager).
---

# Quy ước Dự án `ai-qa-manager` (SpecTest AI)

## 1. Nguyên tắc làm việc bắt buộc
- **Đi từng bước nhỏ, giữ quyền kiểm soát cho người dùng:** Không tự ý tạo/sửa hàng loạt file hoặc code vượt quá bước hiện tại trừ khi người dùng yêu cầu trực tiếp.
- **Giải thích trước — Code sau:** Luôn giải thích ngắn gọn luồng chạy và mục đích từng file/API mới bằng tiếng Việt, đối chiếu khái niệm với Spring Boot khi cần.
- **Chỉ sang bước tiếp theo** sau khi người dùng xác nhận đã hiểu và test xong bước hiện tại.

## 2. Tech Stack & Hạ tầng thực tế
- **Backend:** Python FastAPI + SQLAlchemy (sync) + Pydantic v2 + `pgvector` + `google-genai` SDK (`from google import genai`).
- **Database:** PostgreSQL 16 + `pgvector` chạy qua Docker Compose:
  - Container: `ai_qa_postgres` | User: `qa_user` | DB: `ai_qa_db` | Port: `5432`
  - Driver SQLAlchemy: `postgresql+psycopg://...` (cấu hình trong `backend/.env`).
- **AI Config:** Đọc `GEMINI_API_KEY` và `GEMINI_MODEL` từ `backend/.env` (tuyệt đối không hardcode key; tránh mặc định model trả phí có hạn mức Free Tier = 0).
- **Frontend (sắp triển khai):** Next.js (App Router) + TypeScript + Tailwind CSS.

## 3. Cấu trúc Backend & Quy ước tên thật của Codebase
```text
backend/app/
├── main.py          # Khởi tạo FastAPI, init_pgvector(), Base.metadata.create_all(), gắn routers
├── database.py      # engine, SessionLocal, Base, init_pgvector(), get_db()
├── models/          # Entity SQLAlchemy (mỗi bảng 1 file + bắt buộc import trong models/__init__.py)
├── schemas/         # Pydantic DTO Request/Response (Response dùng ConfigDict(from_attributes=True))
├── routers/         # FastAPI APIRouter (tương đương Controller)
└── services/        # Nghiệp vụ nặng: srs_parser.py, ai_service.py, excel_service.py
```

### Các tên bảng/cột/endpoint đặc thù đang dùng (KHÔNG tự ý đổi tên gây lệch):
- Bảng `projects` (`models/project.py`) — Router prefix `/api/projects`.
- Bảng `srs_documents` (`models/srs_document.py`) — cột ngày tạo là **`upload_at`** (không phải `uploaded_at`); đường dẫn upload/list là `/api/project/{project_id}/srs`.
- Bảng `srs_sections` (`models/srs_section.py`) — lưu các mục tách từ SRS (`parent_id`, `level`, `order_index`, `char_count`, `is_global_context`, `source_type`, `content_hash`). Ngân sách Global Context tối đa **8.000 ký tự**.
- Bảng **`test_case`** *(số ít!)* (`models/test_case.py`) — có `srs_section_id` (`nullable=True`, `ON DELETE SET NULL`), `test_data`, `steps` (`JSON`).
  - Schema AI: `GeneratedTestcaseList` dùng khóa số ít **`test_case`**; `TestcaseUpdate` viết chữ `c` thường.
- Bảng `generation_jobs` (`models/generation_job.py`) — theo dõi tiến độ chạy nền `BackgroundTasks` (`GET /api/jobs/{job_id}`).

## 4. Lưu ý kỹ thuật quan trọng
- `Base.metadata.create_all(bind=engine)` chỉ tạo bảng mới, **không tự thêm cột vào bảng cũ** $\rightarrow$ khi thêm cột mới vào bảng đã tồn tại, luôn cung cấp kèm lệnh `docker exec -it ai_qa_postgres psql ... ALTER TABLE ...`.
- Mọi hàm chạy nền trong FastAPI `BackgroundTasks` **phải tự mở `SessionLocal()` riêng** và `db.close()` trong `finally`.
- Không xóa file `backend/app/models/__init__.py` vì nó đăng ký tất cả Entity cho `Base.metadata`.
