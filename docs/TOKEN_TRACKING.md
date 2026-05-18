# Token Usage Tracking

Hệ thống theo dõi việc sử dụng token API và ước tính chi phí cho PaperBanana.

## Tính năng

- ✅ Theo dõi tự động tất cả các API calls
- ✅ Hỗ trợ tất cả providers: Gemini, OpenAI, Anthropic Claude, OpenRouter
- ✅ Ước tính chi phí dựa trên bảng giá mới nhất
- ✅ Thống kê chi tiết theo Agent, Model, Provider
- ✅ Lưu lịch sử sử dụng vào file JSON
- ✅ Hiển thị trực quan trong Streamlit UI

## Cách sử dụng

### 1. Trong Streamlit Demo (`demo.py`)

Token tracking được tự động kích hoạt khi chạy demo:

```bash
streamlit run demo.py
```

**Xem thống kê:**
- Sau khi generate candidates xong, click vào "📊 Token Usage Statistics" để xem chi tiết
- Thống kê bao gồm:
  - Tổng số API calls
  - Input/Output tokens
  - Ước tính chi phí (USD)
  - Phân tích theo Agent (Retriever, Planner, Stylist, Visualizer, Critic)
  - Phân tích theo Model

**Lưu dữ liệu:**
- Token usage tự động được lưu vào `results/demo/token_usage_*.json`

### 2. Trong Command Line (`main.py`)

Khi chạy main.py, token tracking tự động hoạt động:

```bash
python main.py --exp_mode dev_full
```

**Kết quả:**
- In ra console một bảng tóm tắt đầy đủ khi hoàn thành
- Lưu vào file JSON tại `results/PaperBananaBench_diagram/token_usage_*.json`

### 3. Sử dụng Token Tracker trực tiếp trong code

```python
from utils.token_tracker import get_tracker, record_usage

# Lấy tracker instance
tracker = get_tracker()

# Record một API call thủ công (nếu cần)
record_usage(
    model_name="gemini-3.1-pro-preview",
    provider="gemini",
    agent_name="planner",
    input_tokens=1000,
    output_tokens=500
)

# Xem thống kê
stats = tracker.get_stats()
print(f"Total tokens: {stats.total_tokens}")
print(f"Total cost: ${stats.total_cost_usd:.4f}")

# In summary chi tiết
tracker.print_summary()

# Lưu vào file
from pathlib import Path
tracker.save_to_file(Path("my_token_usage.json"))

# Reset tracking (xóa tất cả records)
tracker.reset()
```

## Cấu trúc dữ liệu

### File JSON Output

```json
{
  "summary": {
    "total_calls": 10,
    "total_tokens": 50000,
    "total_cost_usd": 0.125
  },
  "records": [
    {
      "timestamp": "2026-04-09T10:30:45.123456",
      "model_name": "gemini-3.1-pro-preview",
      "provider": "gemini",
      "agent_name": "planner",
      "input_tokens": 2500,
      "output_tokens": 1000,
      "total_tokens": 3500,
      "cost_usd": 0.00875,
      "error": false,
      "error_message": ""
    }
  ]
}
```

### TokenStats Object

```python
@dataclass
class TokenStats:
    total_calls: int                    # Tổng số API calls
    total_input_tokens: int             # Tổng input tokens
    total_output_tokens: int            # Tổng output tokens
    total_tokens: int                   # Tổng tokens
    total_cost_usd: float               # Tổng chi phí (USD)
    failed_calls: int                   # Số calls bị lỗi
    by_model: Dict[str, Dict]           # Thống kê theo model
    by_agent: Dict[str, Dict]           # Thống kê theo agent
    by_provider: Dict[str, Dict]        # Thống kê theo provider
```

## Bảng giá (Pricing)

Token tracker sử dụng bảng giá ước tính sau (USD per 1M tokens):

| Model | Input | Output |
|-------|-------|--------|
| gemini-3.1-pro-preview | $1.25 | $5.00 |
| gemini-3.1-flash-preview | $0.15 | $0.60 |
| gpt-4o | $2.50 | $10.00 |
| gpt-4o-mini | $0.15 | $0.60 |
| claude-3-5-sonnet | $3.00 | $15.00 |
| claude-3-haiku | $0.25 | $1.25 |

**Lưu ý:** Giá có thể thay đổi. Cập nhật trong `utils/token_tracker.py` nếu cần.

## Tùy chỉnh

### Cập nhật bảng giá

Mở `utils/token_tracker.py` và chỉnh sửa dictionary `PRICING`:

```python
class TokenTracker:
    PRICING = {
        "your-model-name": {"input": 1.0, "output": 5.0},
        # ... thêm models khác
    }
```

### Tắt/Bật tracking

```python
from utils.token_tracker import get_tracker

tracker = get_tracker()

# Tắt tracking
tracker.disable()

# Bật lại
tracker.enable()

# Kiểm tra trạng thái
if tracker.is_enabled():
    print("Tracking is enabled")
```

### Xem console output mẫu

```
================================================================================
TOKEN USAGE SUMMARY
================================================================================

📊 Overall Statistics:
  Total API Calls: 15
  Failed Calls: 0
  Input Tokens: 25,340
  Output Tokens: 8,760
  Total Tokens: 34,100
  Estimated Cost: $0.0854

🔌 By Provider:
  gemini:
    Calls: 15, Tokens: 34,100, Cost: $0.0854

🤖 By Agent:
  planner:
    Calls: 2, Tokens: 5,200, Cost: $0.0130
  visualizer:
    Calls: 2, Tokens: 18,400, Cost: $0.0460
  critic:
    Calls: 6, Tokens: 10,500, Cost: $0.0264

🔧 By Model:
  gemini-3.1-pro-preview:
    Calls: 10, In: 20,000, Out: 6,000, Cost: $0.0550
  gemini-3.1-flash-image-preview:
    Calls: 5, In: 5,340, Out: 2,760, Cost: $0.0304
================================================================================
```

## Troubleshooting

### Token count không chính xác

- Một số providers không trả về token count trong response
- Tracker sẽ skip recording nếu không có dữ liệu token
- Kiểm tra xem API response có chứa `usage_metadata` hoặc `usage` không

### Chi phí ước tính sai

- Bảng giá có thể đã thay đổi
- Cập nhật `PRICING` dictionary trong `utils/token_tracker.py`
- OpenRouter có thể có giá khác nhau cho cùng model

### File JSON không được tạo

- Kiểm tra quyền ghi vào thư mục `results/`
- Đảm bảo đường dẫn file hợp lệ
- Xem console logs để biết lỗi chi tiết

## Tích hợp vào các agents khác

Nếu bạn tạo agent mới, hãy đảm bảo sử dụng `error_context` parameter:

```python
response_list = await generation_utils.call_model_with_retry_async(
    model_name=self.model_name,
    contents=contents,
    config=config,
    error_context="my_custom_agent"  # Tên agent của bạn
)
```

Parameter `error_context` sẽ được dùng làm `agent_name` trong token tracking.

## Đóng góp

Nếu bạn muốn cải thiện token tracking:

1. Thêm hỗ trợ cho providers mới
2. Cập nhật bảng giá
3. Thêm visualization mới trong Streamlit
4. Tối ưu hóa performance

Mọi đóng góp đều được chào đón!
