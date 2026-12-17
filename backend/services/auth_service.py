"""
Service xu ly nghiep vu xac thuc, tao JWT payload, thong tin /me va doi mat khau.
"""

from flask_jwt_extended import create_access_token

from backend.repositories.auth_repository import AuthRepository, DatabaseUnavailableError
from core.ops_rules import ROLE_LABELS, lay_menu_theo_vai_tro, lay_quyen_theo_vai_tro


class AuthService:
    def __init__(self, repository=None):
        self.repository = repository or AuthRepository()

    def login(self, ten_dang_nhap, mat_khau):
        """
        Xac thuc nguoi dung va tao (token, user_payload).
        Nem DatabaseUnavailableError neu DB khong kha dung.
        Tra ve (None, None) neu sai thong tin dang nhap hoac tai khoan bi khoa.
        """
        user = self.repository.verify_credentials(ten_dang_nhap, mat_khau, raise_on_db_error=True)
        if not user:
            return None, None

        tai_xe_id = None
        doi_xe_id = user.get("doi_xe_id")
        if user["vai_tro"] == "tai_xe":
            tai_xe = self.repository.get_driver_by_account_id(user["id"])
            if tai_xe:
                tai_xe_id = tai_xe["id"]
                if doi_xe_id is None:
                    doi_xe_id = tai_xe.get("doi_xe_id")

        token_version = int(user.get("token_version") or 1)
        user_payload = {
            "id": user["id"],
            "ten_dang_nhap": user["ten_dang_nhap"],
            "vai_tro": user["vai_tro"],
            "vai_tro_label": ROLE_LABELS.get(user["vai_tro"], user["vai_tro"]),
            "tai_xe_id": tai_xe_id,
            "cong_ty_id": user.get("cong_ty_id"),
            "chi_nhanh_id": user.get("chi_nhanh_id"),
            "doi_xe_id": doi_xe_id,
            "tv": token_version,
            "scope": {
                "cong_ty_id": user.get("cong_ty_id"),
                "chi_nhanh_id": user.get("chi_nhanh_id"),
                "doi_xe_id": doi_xe_id,
            },
            "permissions": lay_quyen_theo_vai_tro(user["vai_tro"]),
            "menu": lay_menu_theo_vai_tro(user["vai_tro"]),
        }

        token = create_access_token(
            identity=str(user["id"]),
            additional_claims={
                "ten_dang_nhap": user["ten_dang_nhap"],
                "vai_tro": user["vai_tro"],
                "tai_xe_id": tai_xe_id,
                "cong_ty_id": user.get("cong_ty_id"),
                "chi_nhanh_id": user.get("chi_nhanh_id"),
                "doi_xe_id": doi_xe_id,
                "tv": token_version,
            },
        )
        return token, user_payload

    def get_current_profile(self, current_user):
        fresh = self.repository.get_account_scope(current_user["id"]) or current_user
        role_val = fresh.get("vai_tro", current_user.get("vai_tro"))
        cty_id = fresh.get("cong_ty_id", current_user.get("cong_ty_id"))
        cn_id = fresh.get("chi_nhanh_id", current_user.get("chi_nhanh_id"))
        dx_id = fresh.get("doi_xe_id", current_user.get("doi_xe_id"))
        return {
            "id": fresh.get("id", current_user["id"]),
            "ten_dang_nhap": fresh.get("ten_dang_nhap", current_user.get("ten_dang_nhap")),
            "vai_tro": role_val,
            "vai_tro_label": ROLE_LABELS.get(role_val, ""),
            "tai_xe_id": fresh.get("tai_xe_id", current_user.get("tai_xe_id")),
            "cong_ty_id": cty_id,
            "chi_nhanh_id": cn_id,
            "doi_xe_id": dx_id,
            "scope": {
                "cong_ty_id": cty_id,
                "chi_nhanh_id": cn_id,
                "doi_xe_id": dx_id,
            },
            "permissions": lay_quyen_theo_vai_tro(role_val),
            "menu": lay_menu_theo_vai_tro(role_val),
        }

    def change_password(self, tai_khoan_id, mat_khau_cu, mat_khau_moi):
        return self.repository.change_password(
            tai_khoan_id=tai_khoan_id,
            mat_khau_cu=mat_khau_cu,
            mat_khau_moi=mat_khau_moi,
        )


__all__ = ["AuthService", "DatabaseUnavailableError"]
