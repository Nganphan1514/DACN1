"""
DACN1 - P0-01: Chinh sach quyet dinh nhan dien khuon mat tai xe.

Nguyen tac nghiem thu:
- Chi chup anh nguoi la khi xac dinh ro co khuon mat ngoai danh sach tai xe da dang ky.
- Tai xe da dang ky van la nguoi trong danh sach du dang lai xe khac voi phan cong.
- Khong dung phan cong xe lam tieu chi xac dinh nguoi la.
- Khong suy ra nguoi la khi khong thay mat, anh mo, ket qua chua on dinh hoac loi tai danh sach.
"""


def evaluate_recognition_window(
    auth_hits,
    auth_driver_names,
    min_hits,
    clear_unmatched_hits=0,
    directory_error=False,
):
    """
    Pure function danh gia ket qua cua so quet nhan dien khuon mat.

    Tra ve dict:
      - decision: "REGISTERED_DRIVER" | "CONFIRMED_STRANGER" | "INCONCLUSIVE"
      - driver_id: int | None
      - driver_name: str | None
      - should_capture_stranger: bool
      - reason: str
    """
    if directory_error:
        return {
            "decision": "INCONCLUSIVE",
            "driver_id": None,
            "driver_name": None,
            "should_capture_stranger": False,
            "reason": "Lỗi tải danh sách tài xế đã đăng ký, tiếp tục quan sát.",
        }

    if auth_hits:
        best_driver_id = max(auth_hits, key=auth_hits.get)
        best_hits = int(auth_hits.get(best_driver_id, 0) or 0)
        best_name = (auth_driver_names or {}).get(best_driver_id) or f"Tài xế #{best_driver_id}"

        if best_hits >= int(min_hits):
            return {
                "decision": "REGISTERED_DRIVER",
                "driver_id": int(best_driver_id),
                "driver_name": best_name,
                "should_capture_stranger": False,
                "reason": f"Đã nhận diện tài xế trong danh sách đăng ký: {best_name}.",
            }

        return {
            "decision": "INCONCLUSIVE",
            "driver_id": None,
            "driver_name": None,
            "should_capture_stranger": False,
            "reason": f"Kết quả nhận diện chưa ổn định ({best_hits}/{min_hits}), tiếp tục quan sát.",
        }

    if int(clear_unmatched_hits or 0) >= int(min_hits):
        return {
            "decision": "CONFIRMED_STRANGER",
            "driver_id": None,
            "driver_name": None,
            "should_capture_stranger": True,
            "reason": f"Xác định khuôn mặt ngoài danh sách đã đăng ký ({clear_unmatched_hits} khung hình rõ nét).",
        }

    return {
        "decision": "INCONCLUSIVE",
        "driver_id": None,
        "driver_name": None,
        "should_capture_stranger": False,
        "reason": "Chưa đủ dữ liệu khuôn mặt rõ nét để kết luận, tiếp tục quan sát.",
    }
