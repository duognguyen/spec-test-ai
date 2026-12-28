---
name: chuan-hoa-test-case-spec-test-ai
description: Dùng khi cần sinh danh sách Test Case mới từ một đoạn đặc tả SRS/nghiệp vụ hoặc rà soát, chuẩn hóa danh sách Test Case nháp theo đúng cấu trúc và quy ước của dự án spec-test-ai (schema GeneratedTestcaseItem, giới hạn cột DB models/test_case.py, phân loại test_type và priority). KHÔNG dùng để sửa mã nguồn Python/FastAPI, KHÔNG dùng để viết unit test pytest cho backend, KHÔNG dùng để tách section tài liệu SRS hay chạy gọi API trực tiếp.
---

# Các bước
1. **Xác định chế độ làm việc, phạm vi dữ liệu và cách chạy độc lập:**
   - **Chế độ chạy độc lập ngoài repo `spec-test-ai`:** Mọi đường dẫn `backend/app/...` kèm số dòng bên dưới là nguồn quy ước tham chiếu từ repo `spec-test-ai` (nhánh `main`, commit `c87870f`). Khi chạy ở một dự án khác không có các file này, AI **vẫn thực thi bình thường** theo bộ quy tắc tự đủ trong skill này (không dừng báo lỗi thiếu file, không yêu cầu chạy Python/Pydantic thật nếu không có mã nguồn).
   - **Chế độ sinh mới (từ đoạn đặc tả SRS / tài liệu nghiệp vụ):** Chỉ sinh Test Case cho phần chức năng mục tiêu (tối đa `max_cases`, mặc định `6` theo `GenerateTestcaseRequest.max_cases_per_section` ở `backend/app/schemas/test_case.py#L21` và `generate_testcases_for_section` ở `backend/app/services/ai_service.py#L80`). Nếu người dùng cung cấp thêm phần "Ngữ cảnh chung / Global Context", chỉ đọc để hiểu quy tắc và phân quyền, không sinh Test Case riêng cho phần tham chiếu (`backend/app/services/ai_service.py#L92, #L109`).
   - **Chế độ rà soát & chuẩn hóa (từ danh sách Test Case nháp):** Kiểm tra từng Test Case theo Bước 2 và Bước 3, ghi nhận cụ thể các lỗi sai/thiếu rồi xuất lại danh sách đã chuẩn hóa.

2. **Kiểm tra và chuẩn hóa đủ 8 trường bắt buộc của `GeneratedTestcaseItem`** (`backend/app/schemas/test_case.py#L5-L13`) cùng giới hạn cột DB (`backend/app/models/test_case.py#L12-L21`):
   - `module` (`str`, ≤ 150 ký tự): Tên ngắn gọn của module/chức năng.
   - `title` (`str`, ≤ 300 ký tự): Tiêu đề rõ ý, không trùng lặp sau khi chuẩn hóa `strip().lower()` (`backend/app/services/ai_service.py#L124`).
   - `test_type` (`str`, ≤ 50 ký tự): Chỉ nhận đúng 1 trong 3 giá trị `"Functional"`, `"Boundary"`, `"Negative"` (`backend/app/services/ai_service.py#L110-L113`).
   - `preconditions` (`str`): Điều kiện tiên quyết cụ thể; nếu không có thì ghi `"Không có"`, không để `null` để khớp kiểu `str` bắt buộc của `GeneratedTestcaseItem` (`backend/app/schemas/test_case.py#L9`).
   - `test_data` (`str` — **bắt buộc là chuỗi phẳng, KHÔNG xuất dạng JSON object `{...}` hay mảng `[...]`**): Ghi giá trị đầu vào cụ thể (nhất là giá trị biên min, max, min-1, max+1 và giá trị sai), phân cách bằng dấu `;`, không viết chung chung kiểu "dữ liệu hợp lệ" (`backend/app/services/ai_service.py#L115`).
   - `steps` (`List[str]`): Mảng các bước thao tác cụ thể theo thứ tự để tester làm theo được ngay (`backend/app/services/ai_service.py#L116`, `backend/app/models/test_case.py#L18`).
   - `expected_result` (`str`): Kết quả mong đợi kiểm chứng được (mã HTTP, thông báo lỗi, trạng thái phê duyệt hoặc lưu DB).
   - `priority` (`str`, ≤ 30 ký tự): Chỉ nhận đúng 1 trong 3 giá trị `"High"`, `"Medium"`, `"Low"` (`backend/app/services/ai_service.py#L114`) theo tiêu chí chuẩn sau:
     - `"High"`: Luồng chính cốt lõi (Happy Path), quy tắc tài chính/phân quyền/bảo mật, ngưỡng biên quan trọng hoặc lỗi làm sai lệch dữ liệu/nghiệp vụ nghiêm trọng.
     - `"Medium"`: Luồng phụ (Alternative Flow), giá trị biên thứ cấp, kiểm tra định dạng/thông báo lỗi tiêu chuẩn không làm hỏng dữ liệu.
     - `"Low"`: Kịch bản hiếm gặp, chi tiết hiển thị/nhãn phụ hoặc lỗi trải nghiệm nhỏ ít ảnh hưởng nghiệp vụ chính.

3. **Kiểm tra độ phủ và quy ước đóng gói của `spec-test-ai`:**
   - Bảo đảm danh sách phủ đủ cả 3 nhóm `Functional`, `Boundary`, `Negative`. Nếu ở chế độ rà soát phát hiện thiếu nhóm nào, báo rõ và đề xuất bổ sung Test Case cho nhóm thiếu.
   - Khối JSON đầu ra phải khớp chính xác schema `GeneratedTestcaseList` (`backend/app/schemas/test_case.py#L15-L16`): object gốc có đúng 1 khóa số ít `"test_case"` chứa mảng các object 8 trường. *(Lưu ý kỹ thuật: giữ nguyên tên khóa số ít `"test_case"` dù giá trị là mảng nhiều phần tử để khớp tuyệt đối với trường `test_case: List[GeneratedTestcaseItem]` trong `backend/app/schemas/test_case.py#L16` và `result.test_case` ở `backend/app/services/ai_service.py#L122`; đổi thành `"test_cases"` sẽ gây lỗi parse ở backend.)*
   - Không tự thêm `code` hay `status` vào object JSON vì router tự gán `code="TC-001..."` và `status="Draft"` khi lưu DB (`backend/app/routers/test_case_router.py#L80, #L89`); chỉ dùng `TC-001...` và `"Draft"` ở bảng tóm tắt cho người đọc.

4. **Trình bày kết quả theo đúng 3 phần kiểm tra được:**
   - **Phần 1 – Bảng rà soát lỗi / Thống kê độ phủ:** Liệt kê lỗi đã phát hiện (nếu rà soát nháp) và đếm số lượng `Functional` / `Boundary` / `Negative`.
   - **Phần 2 – JSON chuẩn `GeneratedTestcaseList`:** Hợp lệ cú pháp JSON (khóa gốc `"test_case"`, `test_data` là chuỗi `str` phẳng), sẵn sàng xác thực với Pydantic khi chạy trong `spec-test-ai`.
   - **Phần 3 – Ghi chú điểm chưa rõ:** Nếu đặc tả thiếu thông tin biên, mã lỗi hoặc điều kiện nghiệp vụ, ghi thẳng `"chưa rõ trong đặc tả"`, tuyệt đối không tự suy đoán.

# Ví dụ mẫu đầu ra
```markdown
### Phần 1 – Bảng rà soát lỗi / Thống kê độ phủ
- Functional: 1 | Boundary: 1 | Negative: 1 (Tổng: 3/3)

### Phần 2 – JSON chuẩn `GeneratedTestcaseList`
{
  "test_case": [
    {
      "module": "Demo Thanh toán",
      "title": "Từ chối yêu cầu vượt hạn mức biên (max + 1)",
      "test_type": "Boundary",
      "preconditions": "Tài khoản nhân viên ở trạng thái hoạt động, hạn mức tối đa 1000",
      "test_data": "user_role=Staff; amount=1001; currency=VND",
      "steps": [
        "Nhập số tiền 1001 vào biểu mẫu đề nghị.",
        "Nhấn nút Gửi phê duyệt và quan sát phản hồi hệ thống."
      ],
      "expected_result": "Hệ thống từ chối yêu cầu và hiển thị thông báo vượt hạn mức 1000.",
      "priority": "High"
    }
  ]
}

### Phần 3 – Ghi chú điểm chưa rõ
- Nội dung câu thông báo lỗi chính xác và mã HTTP trả về khi vượt hạn mức: chưa rõ trong đặc tả.
```

# Giới hạn
- KHÔNG tự sửa file mã nguồn Python/FastAPI, không tạo hoặc chỉnh sửa file trong dự án khi chỉ được yêu cầu sinh hoặc chuẩn hóa Test Case.
- KHÔNG tự bịa giá trị ngoài tập hợp lệ của `test_type` (`Functional`, `Boundary`, `Negative`) và `priority` (`High`, `Medium`, `Low`), không thêm trường ngoài 8 trường của `GeneratedTestcaseItem` vào khối JSON, và không xuất `test_data` thành JSON object lồng nhau.
- KHÔNG sinh Test Case cho phần "Ngữ cảnh chung / Global Context" nếu người dùng đánh dấu đó là phần tham chiếu.
- KHÔNG đưa dữ liệu nhạy cảm thật (API key, token, mật khẩu thật, thông tin cá nhân/khách hàng) vào `test_data` — luôn dùng dữ liệu giả hoặc đã ẩn danh.
