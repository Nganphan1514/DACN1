"""
Repository xac thuc & tai khoan (boc tang database).
"""

from database.mysql_service import (
    DatabaseUnavailableError,
    kiem_tra_dang_nhap,
    lay_tai_xe_theo_tai_khoan_id,
)
from database.org_service import doi_mat_khau_tai_khoan, lay_pham_vi_tai_khoan


class AuthRepository:
    def __init__(
        self,
        *,
        login_fn=None,
        get_driver_by_account_fn=None,
        get_account_scope_fn=None,
        change_password_fn=None,
    ):
        self._login_fn = login_fn or kiem_tra_dang_nhap
        self._get_driver_by_account_fn = get_driver_by_account_fn or lay_tai_xe_theo_tai_khoan_id
        self._get_account_scope_fn = get_account_scope_fn or lay_pham_vi_tai_khoan
        self._change_password_fn = change_password_fn or doi_mat_khau_tai_khoan

    def verify_credentials(self, ten_dang_nhap, mat_khau, raise_on_db_error=True):
        return self._login_fn(ten_dang_nhap, mat_khau, raise_on_db_error=raise_on_db_error)

    def get_driver_by_account_id(self, tai_khoan_id):
        return self._get_driver_by_account_fn(tai_khoan_id)

    def get_account_scope(self, tai_khoan_id):
        return self._get_account_scope_fn(tai_khoan_id)

    def change_password(self, tai_khoan_id, mat_khau_cu, mat_khau_moi):
        return self._change_password_fn(
            tai_khoan_id=tai_khoan_id,
            mat_khau_cu=mat_khau_cu,
            mat_khau_moi=mat_khau_moi,
        )


__all__ = ["AuthRepository", "DatabaseUnavailableError"]
