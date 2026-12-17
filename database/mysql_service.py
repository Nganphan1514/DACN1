from contextlib import contextmanager
import json
import threading

import bcrypt
import psycopg2
from psycopg2 import OperationalError, pool
from psycopg2.extras import RealDictCursor

from config.app_config import DATABASE_URL
from config.logger import get_logger

logger = get_logger("postgres_service")


class PostgresService:

    def __init__(self, minconn=1, maxconn=10):
        self.pool = None
        self.minconn = minconn
        self.maxconn = maxconn
        self.lock = threading.RLock()
        if DATABASE_URL:
            self.connect()
        else:
            logger.warning("DATABASE_URL chua duoc cau hinh trong .env")

    def connect(self):
        if not DATABASE_URL:
            logger.error("Thieu DATABASE_URL (Supabase PostgreSQL) trong .env")
            self.pool = None
            return

        try:
            self.pool = pool.ThreadedConnectionPool(
                minconn=self.minconn,
                maxconn=self.maxconn,
                dsn=DATABASE_URL,
                connect_timeout=15,
            )
            logger.info("Supabase PostgreSQL Pool initialized (max=%s)", self.maxconn)

        except Exception as e:
            logger.error("Database Pool Error: %s", e)
            self.pool = None

    def _get_connection(self):
        if self.pool is None:
            with self.lock:
                if self.pool is None:
                    self.connect()
        if self.pool is None:
            raise OperationalError("Khong the ket noi toi Supabase PostgreSQL.")

        conn = self.pool.getconn()
        if conn.closed:
            self.pool.putconn(conn, close=True)
            conn = self.pool.getconn()
        conn.autocommit = True
        return conn

    def _release_connection(self, conn, broken=False):
        if conn is not None and self.pool is not None:
            try:
                self.pool.putconn(conn, close=broken)
            except Exception:
                pass

    def execute(self, query, values=None):
        conn = self._get_connection()
        broken = False
        try:
            sql = query.strip()
            is_insert = sql.upper().startswith("INSERT")
            if is_insert and "RETURNING" not in sql.upper():
                sql = sql.rstrip(";") + " RETURNING id"

            with conn.cursor(cursor_factory=RealDictCursor) as cursor:
                cursor.execute(sql, values)
                last_id = None
                if cursor.description is not None:
                    row = cursor.fetchone()
                    if row and "id" in row:
                        last_id = row["id"]

            class Result:
                pass

            result = Result()
            result.lastrowid = last_id
            return result
        except OperationalError:
            broken = True
            raise
        finally:
            self._release_connection(conn, broken=broken)

    def fetch_one(self, query, values=None):
        conn = self._get_connection()
        broken = False
        try:
            with conn.cursor(cursor_factory=RealDictCursor) as cursor:
                cursor.execute(query, values)
                row = cursor.fetchone()
                return dict(row) if row is not None else None
        except OperationalError:
            broken = True
            raise
        finally:
            self._release_connection(conn, broken=broken)

    def fetch_all(self, query, values=None):
        conn = self._get_connection()
        broken = False
        try:
            with conn.cursor(cursor_factory=RealDictCursor) as cursor:
                cursor.execute(query, values)
                rows = cursor.fetchall()
                return [dict(r) for r in rows]
        except OperationalError:
            broken = True
            raise
        finally:
            self._release_connection(conn, broken=broken)

    @contextmanager
    def transaction(self):
        """
        V3.0: Context manager thuc thi nhieu cau lenh trong 1 PostgreSQL transaction
        (tu dong commit khi thanh cong, rollback khi co ngoai le).
        """
        conn = self._get_connection()
        broken = False
        try:
            conn.autocommit = False
            with conn.cursor(cursor_factory=RealDictCursor) as cursor:
                yield cursor
            conn.commit()
        except OperationalError:
            broken = True
            try:
                conn.rollback()
            except Exception:
                pass
            raise
        except Exception:
            try:
                conn.rollback()
            except Exception:
                pass
            raise
        finally:
            if not broken:
                try:
                    conn.autocommit = True
                except Exception:
                    broken = True
            self._release_connection(conn, broken=broken)


# Giu ten class tuong thich nguoc
MySQLService = PostgresService

# ==========================
# INIT DB
# ==========================
db = PostgresService()


# CAC TRANG THAI HOP LE

TRANG_THAI_TAI_XE_HOP_LE = {
    "dang_lam",
    "nghi",
    "tam_khoa",
}

TRANG_THAI_XE_HOP_LE = {
    "hoat_dong",
    "bao_tri",
    "ngung",
}

TRANG_THAI_LICH_CHAY_HOP_LE = {
    "sap_chay",
    "dang_chay",
    "tam_ngung",
    "hoan_thanh",
    "da_huy",
}


def chuyen_int_hoac_none(gia_tri):
    """
    Chuyển dữ liệu từ form HTML thành int hoặc None.
    Tránh lỗi khóa ngoại khi select gửi chuỗi rỗng "".
    """

    if gia_tri in (None, "", "null", "None"):
        return None

    return int(gia_tri)

# AUTH / LOGIN

def hash_password(plain_password):
    return bcrypt.hashpw(
        plain_password.encode("utf-8"),
        bcrypt.gensalt()
    ).decode("utf-8")


def verify_password(plain_password, stored_password):
    if not plain_password or not stored_password:
        return False, False

    if stored_password.startswith(("$2a$", "$2b$", "$2y$")):
        try:
            matched = bcrypt.checkpw(
                plain_password.encode("utf-8"),
                stored_password.encode("utf-8")
            )
            return matched, False
        except ValueError:
            return False, False

    # Ho tro tai khoan cu luu plain-text va danh dau can nang cap sang bcrypt
    return stored_password == plain_password, True


class DatabaseUnavailableError(RuntimeError):
    """Loi khi khong the ket noi hoac truy van toi PostgreSQL."""


def kiem_tra_dang_nhap(ten_dang_nhap, mat_khau, raise_on_db_error=False):
    try:
        query = """
        SELECT id, ten_dang_nhap, mat_khau, vai_tro, trang_thai,
               cong_ty_id, chi_nhanh_id, doi_xe_id, token_version, ngay_tao
        FROM tai_khoan
        WHERE ten_dang_nhap=%s
        LIMIT 1
        """

        user = db.fetch_one(query, (ten_dang_nhap,))

        if not user:
            return None

        if user.get("trang_thai") == "khoa":
            return None

        matched, needs_upgrade = verify_password(mat_khau, user["mat_khau"])
        if not matched:
            return None

        # Tu dong ma hoa bcrypt cho tai khoan cu sau khi dang nhap dung
        if needs_upgrade:
            new_hash = hash_password(mat_khau)
            db.execute(
                "UPDATE tai_khoan SET mat_khau=%s WHERE id=%s",
                (new_hash, user["id"])
            )
            user["mat_khau"] = new_hash

        return user

    except Exception as e:
        print("Login error:", e)
        if raise_on_db_error:
            raise DatabaseUnavailableError("Không thể kết nối cơ sở dữ liệu.") from e
        return None


def lay_tai_xe_theo_tai_khoan_id(tai_khoan_id):
    try:
        query = """
        SELECT id, tai_khoan_id, ho_ten, so_dien_thoai, so_gplx,
               dia_chi, avatar, trang_thai, doi_xe_id, ngay_tao
        FROM tai_xe
        WHERE tai_khoan_id=%s
        LIMIT 1
        """
        return db.fetch_one(query, (tai_khoan_id,))
    except Exception as e:
        print("Lay tai xe theo tai khoan error:", e)
        return None


def lay_tai_khoan_theo_id(tai_khoan_id):

    try:

        query = """
        SELECT id, ten_dang_nhap, vai_tro, trang_thai,
               cong_ty_id, chi_nhanh_id, doi_xe_id, token_version, ngay_tao
        FROM tai_khoan
        WHERE id=%s
        """

        return db.fetch_one(query, (tai_khoan_id,))

    except Exception as e:

        print("Lay tai khoan error:", e)

        return None



# TAI XE

def tao_tai_xe_va_tai_khoan(
    ten_dang_nhap,
    mat_khau,
    ho_ten,
    so_dien_thoai=None,
    so_gplx=None,
    dia_chi=None,
    trang_thai="dang_lam",
    quan_ly_id=1,
    doi_xe_id=None,
    scope=None,
):
    """
    H4: Tao tai khoan + ho so tai xe trong CUNG MOT GIAO DICH (tranh tai khoan mo coi)
    va luu doi_xe_id/chi_nhanh_id/cong_ty_id theo pham vi nguoi tao.
    """

    try:
        ten_dang_nhap = (ten_dang_nhap or "").strip()
        mat_khau = (mat_khau or "").strip()
        ho_ten = (ho_ten or "").strip()
        trang_thai = (trang_thai or "dang_lam").strip()
        target_doi_xe_id = chuyen_int_hoac_none(doi_xe_id)

        if target_doi_xe_id is None and isinstance(scope, dict) and scope.get("doi_xe_id") is not None:
            target_doi_xe_id = int(scope["doi_xe_id"])

        if scope and target_doi_xe_id is not None:
            from core.ops_rules import co_quyen_trong_pham_vi

            if not co_quyen_trong_pham_vi(scope, lay_pham_vi_tu_doi_xe(target_doi_xe_id)):
                print("Khong co quyen tao tai xe cho doi xe ngoai pham vi")
                return None

        if not ten_dang_nhap:
            print("Ten dang nhap khong duoc de trong")
            return None

        if not mat_khau:
            print("Mat khau khong duoc de trong")
            return None

        if not ho_ten:
            print("Ho ten khong duoc de trong")
            return None

        if trang_thai not in TRANG_THAI_TAI_XE_HOP_LE:
            print("Trang thai tai xe khong hop le:", trang_thai)
            return None

        tai_khoan_da_ton_tai = db.fetch_one(
            """
            SELECT id
            FROM tai_khoan
            WHERE ten_dang_nhap=%s
            LIMIT 1
            """,
            (ten_dang_nhap,)
        )

        if tai_khoan_da_ton_tai:
            print("Ten dang nhap da ton tai")
            return None

        if so_gplx:
            gplx_da_ton_tai = db.fetch_one(
                """
                SELECT id
                FROM tai_xe
                WHERE so_gplx=%s
                LIMIT 1
                """,
                (so_gplx,)
            )

            if gplx_da_ton_tai:
                print("So GPLX da ton tai")
                return None

        mat_khau_hash = hash_password(mat_khau)
        org_scope = lay_pham_vi_tu_doi_xe(target_doi_xe_id) if target_doi_xe_id is not None else {
            "doi_xe_id": None,
            "chi_nhanh_id": scope.get("chi_nhanh_id") if isinstance(scope, dict) else None,
            "cong_ty_id": scope.get("cong_ty_id") if isinstance(scope, dict) else None,
        }

        with db.transaction() as cur:
            cur.execute(
                """
                INSERT INTO tai_khoan
                (
                    ten_dang_nhap,
                    mat_khau,
                    vai_tro,
                    trang_thai,
                    cong_ty_id,
                    chi_nhanh_id,
                    doi_xe_id
                )
                VALUES
                (%s, %s, 'tai_xe', 'hoat_dong', %s, %s, %s)
                RETURNING id
                """,
                (
                    ten_dang_nhap,
                    mat_khau_hash,
                    org_scope.get("cong_ty_id"),
                    org_scope.get("chi_nhanh_id"),
                    org_scope.get("doi_xe_id"),
                ),
            )
            tk_row = cur.fetchone()
            new_tk_id = tk_row["id"] if tk_row else None
            if not new_tk_id:
                raise RuntimeError("Khong tao duoc ban ghi tai_khoan")

            cur.execute(
                """
                INSERT INTO tai_xe
                (
                    tai_khoan_id,
                    ho_ten,
                    so_dien_thoai,
                    so_gplx,
                    dia_chi,
                    trang_thai,
                    doi_xe_id
                )
                VALUES
                (%s, %s, %s, %s, %s, %s, %s)
                RETURNING id
                """,
                (
                    new_tk_id,
                    ho_ten,
                    so_dien_thoai,
                    so_gplx,
                    dia_chi,
                    trang_thai,
                    org_scope.get("doi_xe_id"),
                ),
            )
            tx_row = cur.fetchone()
            new_tx_id = tx_row["id"] if tx_row else None
            if not new_tx_id:
                raise RuntimeError("Khong tao duoc ban ghi tai_xe")

        ghi_lich_su_thao_tac(
            nguoi_thuc_hien_id=quan_ly_id,
            vai_tro="quan_ly",
            hanh_dong="THEM_TAI_XE",
            bang_du_lieu="tai_xe",
            doi_tuong_id=new_tx_id,
            ghi_chu=f"Thêm tài xế {ho_ten}"
        )

        return new_tx_id

    except Exception as e:
        print("Tao tai xe error:", e)
        return None
def lay_tai_xe_theo_id(tai_xe_id):

    try:

        query = """
        SELECT id, tai_khoan_id, ho_ten, so_dien_thoai, so_gplx,
               dia_chi, avatar, trang_thai, doi_xe_id, ngay_tao
        FROM tai_xe
        WHERE id=%s
        """

        return db.fetch_one(query, (tai_xe_id,))

    except Exception as e:

        print("Lay tai xe error:", e)

        return None


def _build_org_scope_clause(scope, doi_xe_col="doi_xe_id"):
    """Helper dung chung bo loc pham vi to chuc (C1, C2, C3, H1)."""
    if not scope:
        return "1=1", []
    from database.org_service import build_scope_filter_sql

    return build_scope_filter_sql(scope, doi_xe_col=doi_xe_col)


def lay_danh_sach_tai_xe(scope=None):

    try:
        where_sql, params = _build_org_scope_clause(scope, doi_xe_col="doi_xe_id")
        query = f"""
        SELECT id, tai_khoan_id, ho_ten, so_dien_thoai, so_gplx,
               dia_chi, avatar, trang_thai, doi_xe_id, ngay_tao
        FROM tai_xe
        WHERE {where_sql}
        ORDER BY id DESC
        """

        return db.fetch_all(query, tuple(params))

    except Exception as e:

        print("Lay danh sach tai xe error:", e)

        return []


def cap_nhat_tai_xe(tai_xe_id, ho_ten, so_dien_thoai, so_gplx, dia_chi, trang_thai):

    try:

        query = """
        UPDATE tai_xe
        SET
            ho_ten=%s,
            so_dien_thoai=%s,
            so_gplx=%s,
            dia_chi=%s,
            trang_thai=%s
        WHERE id=%s
        """

        db.execute(
            query,
            (
                ho_ten,
                so_dien_thoai,
                so_gplx,
                dia_chi,
                trang_thai,
                tai_xe_id,
            ),
        )

        return True

    except Exception as e:

        print("Cap nhat tai xe error:", e)

        return False



# XE

def tao_xe(
    bien_so,
    model=None,
    loai_xe=None,
    trang_thai="hoat_dong",
    ghi_chu=None,
    tai_xe_mac_dinh_id=None,
    quan_ly_id=1,
    doi_xe_id=None,
    scope=None,
):
    """
    H4: Admin them xe moi, gan doi_xe_id va kiem tra tai xe phu trach trong pham vi.
    """

    try:
        bien_so = (bien_so or "").strip()
        trang_thai = (trang_thai or "hoat_dong").strip()
        tai_xe_mac_dinh_id = chuyen_int_hoac_none(tai_xe_mac_dinh_id)
        target_doi_xe_id = chuyen_int_hoac_none(doi_xe_id)

        if target_doi_xe_id is None and isinstance(scope, dict) and scope.get("doi_xe_id") is not None:
            target_doi_xe_id = int(scope["doi_xe_id"])

        if scope and target_doi_xe_id is not None:
            from core.ops_rules import co_quyen_trong_pham_vi

            if not co_quyen_trong_pham_vi(scope, lay_pham_vi_tu_doi_xe(target_doi_xe_id)):
                print("Khong co quyen tao xe cho doi xe ngoai pham vi")
                return None

        if not bien_so:
            print("Bien so khong duoc de trong")
            return None

        if trang_thai not in TRANG_THAI_XE_HOP_LE:
            print("Trang thai xe khong hop le:", trang_thai)
            return None

        xe_da_ton_tai = db.fetch_one(
            """
            SELECT id
            FROM xe
            WHERE bien_so=%s
            LIMIT 1
            """,
            (bien_so,)
        )

        if xe_da_ton_tai:
            print("Bien so xe da ton tai")
            return None

        if tai_xe_mac_dinh_id is not None:
            tx_scope_sql, tx_scope_params = _build_org_scope_clause(scope, doi_xe_col="doi_xe_id")
            tai_xe = db.fetch_one(
                f"""
                SELECT id, doi_xe_id
                FROM tai_xe
                WHERE id=%s AND ({tx_scope_sql})
                LIMIT 1
                """,
                tuple([tai_xe_mac_dinh_id] + tx_scope_params),
            )

            if not tai_xe:
                print("Tai xe phu trach khong ton tai hoac ngoai pham vi")
                return None

        xe = db.execute(
            """
            INSERT INTO xe
            (
                bien_so,
                model,
                loai_xe,
                trang_thai,
                ghi_chu,
                tai_xe_mac_dinh_id,
                doi_xe_id
            )
            VALUES
            (%s,%s,%s,%s,%s,%s,%s)
            RETURNING id
            """,
            (
                bien_so,
                model,
                loai_xe,
                trang_thai,
                ghi_chu,
                tai_xe_mac_dinh_id,
                target_doi_xe_id,
            )
        )

        ghi_lich_su_thao_tac(
            nguoi_thuc_hien_id=quan_ly_id,
            vai_tro="quan_ly",
            hanh_dong="THEM_XE",
            bang_du_lieu="xe",
            doi_tuong_id=xe.lastrowid,
            ghi_chu=f"Thêm xe {bien_so}"
        )

        if tai_xe_mac_dinh_id is not None:
            them_ghi_chu(
                tai_xe_id=tai_xe_mac_dinh_id,
                quan_ly_id=quan_ly_id,
                noi_dung=f"Bạn được phân công phụ trách xe {bien_so}."
            )

        return xe.lastrowid

    except Exception as e:
        print("Tao xe error:", e)
        return None
def lay_xe_theo_id(xe_id):

    try:

        query = """
        SELECT id, bien_so, model, loai_xe, trang_thai, ghi_chu,
               tai_xe_mac_dinh_id, doi_xe_id, ngay_tao
        FROM xe
        WHERE id=%s
        """

        return db.fetch_one(query, (xe_id,))

    except Exception as e:

        print("Lay xe error:", e)

        return None


def lay_xe_theo_tai_xe(tai_xe_id):

    try:

        query = """
        SELECT id, bien_so, model, loai_xe, trang_thai, ghi_chu,
               tai_xe_mac_dinh_id, doi_xe_id, ngay_tao
        FROM xe
        WHERE tai_xe_mac_dinh_id=%s
        LIMIT 1
        """

        return db.fetch_one(query, (tai_xe_id,))

    except Exception as e:

        print("Lay xe theo tai xe error:", e)

        return None


def lay_danh_sach_xe():

    try:

        query = """
        SELECT id, bien_so, model, loai_xe, trang_thai, ghi_chu,
               tai_xe_mac_dinh_id, doi_xe_id, ngay_tao
        FROM xe
        ORDER BY id DESC
        """

        return db.fetch_all(query)

    except Exception as e:

        print("Lay danh sach xe error:", e)

        return []



# PHIEN LAI XE

def tao_phien_lai_xe(tai_xe_id, xe_id):
    """
    Mo phien lai xe an toan (P0-1):
    - Khong tao phien trung neu tai xe nay da co phien DANG_LAI / TAM_MAT_DAU tren cung xe.
    - Tu dong gan lich_chay_id dang chay hoac sap chay cua (tai_xe_id, xe_id).
    """
    try:
        phien_cu = db.fetch_one(
            """
            SELECT id, xe_id
            FROM phien_lai_xe
            WHERE tai_xe_id=%s
            AND trang_thai IN ('DANG_LAI', 'TAM_MAT_DAU')
            ORDER BY id DESC
            LIMIT 1
            """,
            (tai_xe_id,),
        )
        if phien_cu:
            if phien_cu.get("xe_id") == xe_id:
                reset_mat_dau(phien_cu["id"])
                return phien_cu["id"]
            # Dong phien cu tren xe khac truoc khi mo phien moi
            dong_phien_lai_xe(phien_cu["id"])

        lich_chay = db.fetch_one(
            """
            SELECT id
            FROM lich_chay
            WHERE tai_xe_id=%s
            AND xe_id=%s
            AND trang_thai IN ('DANG_THUC_HIEN', 'DA_XAC_NHAN', 'SAP_CHAY', 'dang_chay', 'sap_chay')
            ORDER BY CASE
                WHEN trang_thai IN ('DANG_THUC_HIEN', 'dang_chay') THEN 1
                WHEN trang_thai = 'DA_XAC_NHAN' THEN 2
                ELSE 3
            END, gio_bat_dau ASC
            LIMIT 1
            """,
            (tai_xe_id, xe_id),
        )
        lich_chay_id = lich_chay["id"] if lich_chay else None

        # V3.0: Tu dong gan chuyen_thuc_te_id neu xe va tai xe dang co chuyen DANG_CHAY
        chuyen_thuc_te_id = None
        try:
            ct = db.fetch_one(
                """
                SELECT id FROM chuyen_thuc_te
                WHERE tai_xe_id=%s AND xe_id=%s AND trang_thai='DANG_CHAY'
                ORDER BY id DESC LIMIT 1
                """,
                (tai_xe_id, xe_id),
            )
            if ct:
                chuyen_thuc_te_id = ct["id"]
        except Exception:
            chuyen_thuc_te_id = None

        try:
            query = """
            INSERT INTO phien_lai_xe
            (
                tai_xe_id,
                xe_id,
                lich_chay_id,
                chuyen_thuc_te_id
            )
            VALUES
            (%s,%s,%s,%s)
            """
            cursor = db.execute(query, (tai_xe_id, xe_id, lich_chay_id, chuyen_thuc_te_id))
        except Exception:
            query_legacy = """
            INSERT INTO phien_lai_xe
            (
                tai_xe_id,
                xe_id,
                lich_chay_id
            )
            VALUES
            (%s,%s,%s)
            """
            cursor = db.execute(query_legacy, (tai_xe_id, xe_id, lich_chay_id))
        return cursor.lastrowid

    except Exception as e:
        print("Loi tao phien:", e)
        return None


# ==========================
# LAY PHIEN DANG LAI
# ==========================
def lay_phien_dang_lai(tai_xe_id):

    try:

        sql = """
        SELECT
            p.id,
            p.tai_xe_id,
            p.xe_id,
            p.lich_chay_id,
            p.trang_thai,

            x.bien_so,

            l.tuyen_duong,
            l.gio_bat_dau

        FROM phien_lai_xe p

        LEFT JOIN xe x
        ON p.xe_id = x.id

        LEFT JOIN lich_chay l
        ON p.lich_chay_id = l.id

        WHERE
        p.tai_xe_id = %s
        AND p.trang_thai = 'DANG_LAI'

        ORDER BY p.id DESC
        LIMIT 1
        """

        return db.fetch_one(sql, (tai_xe_id,))

    except Exception as e:

        print("Loi lay phien:", e)

        return None


def cap_nhat_mat_dau(phien_id):

    try:

        query = """
        UPDATE phien_lai_xe
        SET
            thoi_diem_mat_dau=NOW(),
            trang_thai='TAM_MAT_DAU'
        WHERE id=%s
        AND thoi_diem_mat_dau IS NULL
        """

        db.execute(query, (phien_id,))

    except Exception as e:

        print("Cap nhat mat dau error:", e)


def reset_mat_dau(phien_id):

    try:

        query = """
        UPDATE phien_lai_xe
        SET
            thoi_diem_mat_dau=NULL,
            trang_thai='DANG_LAI'
        WHERE id=%s
        """

        db.execute(query, (phien_id,))

    except Exception as e:

        print("Reset mat dau error:", e)


def dong_phien_lai_xe(phien_id, ly_do_ket_thuc="MANUAL_STOP"):

    try:
        db.execute(
            "ALTER TABLE phien_lai_xe ADD COLUMN IF NOT EXISTS ly_do_ket_thuc VARCHAR(100) NULL"
        )
        query = """
        UPDATE phien_lai_xe
        SET
            ket_thuc=NOW(),
            tong_phut=ROUND(EXTRACT(EPOCH FROM (NOW() - bat_dau)) / 60.0),
            trang_thai='DA_KET_THUC',
            ly_do_ket_thuc=%s
        WHERE id=%s
        """

        db.execute(query, (ly_do_ket_thuc, phien_id))

    except Exception as e:

        print("Dong phien error:", e)



# AI DETECTION LOG

def save_detection_log(
    tai_xe_id=None,
    xe_id=None,
    status="TINH TAO",
    ear=0,
    mar=0,
    risk_score=0,
    lich_chay_id=None,
):

    try:

        query = """
        INSERT INTO nhat_ky_phat_hien
        (
            tai_xe_id,
            xe_id,
            lich_chay_id,
            ear,
            mar,
            risk_score,
            trang_thai
        )
        VALUES
        (%s,%s,%s,%s,%s,%s,%s)
        """

        values = (
            tai_xe_id,
            xe_id,
            lich_chay_id,
            ear,
            mar,
            risk_score,
            status,
        )

        db.execute(query, values)

        return True

    except Exception as e:

        print("Save detection error:", e)

        return False


def lay_detection_logs(limit=100):

    try:

        query = """
        SELECT id, tai_xe_id, xe_id, lich_chay_id, ear, mar, risk_score, trang_thai, thoi_gian
        FROM nhat_ky_phat_hien
        ORDER BY id DESC
        LIMIT %s
        """

        return db.fetch_all(query, (max(1, int(limit)),))

    except Exception as e:

        print("Lay detection logs error:", e)

        return []



# ANH CANH BAO

def luu_anh_canh_bao(
    tai_xe_id,
    xe_id,
    duong_dan_anh,
    lich_chay_id=None,
):

    try:

        query = """
        INSERT INTO anh_canh_bao
        (
            tai_xe_id,
            xe_id,
            lich_chay_id,
            duong_dan_anh
        )
        VALUES
        (%s,%s,%s,%s)
        """

        values = (
            tai_xe_id,
            xe_id,
            lich_chay_id,
            duong_dan_anh,
        )

        db.execute(query, values)

        print("Da luu anh canh bao")

        return True

    except Exception as e:

        print("Loi luu anh:", e)

        return False


def lay_anh_canh_bao(limit=50, scope=None):

    try:
        where_sql, params = _build_org_scope_clause(scope, doi_xe_col="t.doi_xe_id")
        query = f"""
        SELECT
            a.id, a.tai_xe_id, a.xe_id, a.lich_chay_id, a.duong_dan_anh, a.thoi_gian,
            t.ho_ten,
            x.bien_so
        FROM anh_canh_bao a
        LEFT JOIN tai_xe t
        ON a.tai_xe_id=t.id
        LEFT JOIN xe x
        ON a.xe_id=x.id
        WHERE {where_sql}
        ORDER BY a.id DESC
        LIMIT %s
        """

        return db.fetch_all(query, tuple(params + [max(1, int(limit))]))

    except Exception as e:

        print("Lay anh canh bao error:", e)

        return []



# UNKNOWN DRIVER

def luu_nguoi_la(xe_id, duong_dan_anh=None, ghi_chu=None):

    try:

        query = """
        INSERT INTO nguoi_la
        (
            xe_id,
            duong_dan_anh,
            ghi_chu
        )
        VALUES
        (%s,%s,%s)
        """

        db.execute(query, (xe_id, duong_dan_anh, ghi_chu))

        print("Da luu nguoi la")

        return True

    except Exception as e:

        print("Luu nguoi la error:", e)

        return False


def lay_nguoi_la(limit=100, scope=None):

    try:
        where_sql, params = _build_org_scope_clause(scope, doi_xe_col="x.doi_xe_id")
        query = f"""
        SELECT
            n.id, n.xe_id, n.duong_dan_anh, n.ghi_chu, n.thoi_gian,
            x.bien_so
        FROM nguoi_la n
        LEFT JOIN xe x
        ON n.xe_id=x.id
        WHERE {where_sql}
        ORDER BY n.id DESC
        LIMIT %s
        """

        return db.fetch_all(query, tuple(params + [max(1, int(limit))]))

    except Exception as e:

        print("Lay nguoi la error:", e)

        return []



# GHI CHU

def them_ghi_chu(tai_xe_id, quan_ly_id, noi_dung):

    try:

        query = """
        INSERT INTO ghi_chu
        (
            tai_xe_id,
            quan_ly_id,
            noi_dung
        )
        VALUES
        (%s,%s,%s)
        """

        db.execute(
            query,
            (
                tai_xe_id,
                quan_ly_id,
                noi_dung,
            ),
        )

        return True

    except Exception as e:

        print("Them ghi chu error:", e)

        return False


def lay_ghi_chu(tai_xe_id):

    try:

        query = """
        SELECT id, tai_xe_id, quan_ly_id, noi_dung, da_doc, thoi_gian
        FROM ghi_chu
        WHERE tai_xe_id=%s
        ORDER BY id DESC
        """

        return db.fetch_all(query, (tai_xe_id,))

    except Exception as e:

        print("Lay ghi chu error:", e)

        return []


def danh_dau_da_doc(ghi_chu_id, tai_xe_id=None, scope=None):

    try:

        if tai_xe_id is not None:
            query = """
            UPDATE ghi_chu
            SET da_doc=TRUE
            WHERE id=%s AND tai_xe_id=%s
            RETURNING id
            """
            res = db.execute(query, (ghi_chu_id, int(tai_xe_id)))
            return bool(res.lastrowid)

        if scope:
            scope_sql, scope_params = _build_org_scope_clause(scope, doi_xe_col="tx.doi_xe_id")
            query = f"""
            UPDATE ghi_chu gc
            SET da_doc=TRUE
            WHERE gc.id=%s
              AND EXISTS (
                  SELECT 1 FROM tai_xe tx
                  WHERE tx.id = gc.tai_xe_id
                    AND ({scope_sql})
              )
            RETURNING gc.id
            """
            res = db.execute(query, tuple([ghi_chu_id] + scope_params))
            return bool(res.lastrowid)

        query = """
        UPDATE ghi_chu
        SET da_doc=TRUE
        WHERE id=%s
        RETURNING id
        """
        res = db.execute(query, (ghi_chu_id,))
        return bool(res.lastrowid)

    except Exception as e:

        print("Danh dau da doc error:", e)

        return False



# AUDIT LOG

def ghi_lich_su_thao_tac(
    nguoi_thuc_hien_id,
    vai_tro,
    hanh_dong,
    bang_du_lieu,
    doi_tuong_id=None,
    ghi_chu=None,
    du_lieu_truoc=None,
    du_lieu_sau=None,
    ly_do=None,
):
    """
    Ghi nhat ky kiem toan (Audit Log).
    Ho tro them du_lieu_truoc/du_lieu_sau (JSONB) va ly_do theo dac ta V3.0,
    tu dong loai bo truong nhay cam (mat_khau, token, vector_khuon_mat).
    """
    def _sanitize(payload):
        if payload is None:
            return None
        if isinstance(payload, dict):
            hidden = {"mat_khau", "password", "token", "vector_khuon_mat", "access_token"}
            cleaned = {
                k: v for k, v in payload.items()
                if str(k).lower() not in hidden
            }
            return json.dumps(cleaned, ensure_ascii=False, default=str)
        return json.dumps(payload, ensure_ascii=False, default=str)

    truoc_json = _sanitize(du_lieu_truoc)
    sau_json = _sanitize(du_lieu_sau)

    try:
        query = """
        INSERT INTO
        lich_su_thao_tac
        (
            nguoi_thuc_hien_id,
            vai_tro,
            hanh_dong,
            bang_du_lieu,
            doi_tuong_id,
            ghi_chu,
            du_lieu_truoc,
            du_lieu_sau,
            ly_do
        )
        VALUES
        (%s,%s,%s,%s,%s,%s,%s::jsonb,%s::jsonb,%s)
        """
        db.execute(
            query,
            (
                nguoi_thuc_hien_id,
                vai_tro,
                hanh_dong,
                bang_du_lieu,
                doi_tuong_id,
                ghi_chu,
                truoc_json,
                sau_json,
                ly_do,
            ),
        )
        return True
    except Exception:
        # Fallback tuong thich nguoc neu DB chua chay migration V3 bo sung 3 cot moi
        try:
            query_legacy = """
            INSERT INTO
            lich_su_thao_tac
            (
                nguoi_thuc_hien_id,
                vai_tro,
                hanh_dong,
                bang_du_lieu,
                doi_tuong_id,
                ghi_chu
            )
            VALUES
            (%s,%s,%s,%s,%s,%s)
            """
            db.execute(
                query_legacy,
                (
                    nguoi_thuc_hien_id,
                    vai_tro,
                    hanh_dong,
                    bang_du_lieu,
                    doi_tuong_id,
                    ly_do or ghi_chu,
                ),
            )
            return True
        except Exception as e:
            print("Audit log error:", e)
            return False



# REALTIME MONITOR

def lay_xe_dang_hoat_dong():

    try:

        query = """
        SELECT
            p.id AS phien_id,
            p.trang_thai,
            p.bat_dau,
            p.tong_phut,

            x.id AS xe_id,
            x.bien_so,

            t.id AS tai_xe_id,
            t.ho_ten,

            n.risk_score,
            n.trang_thai
            AS ai_status

        FROM phien_lai_xe p

        LEFT JOIN xe x
        ON p.xe_id=x.id

        LEFT JOIN tai_xe t
        ON p.tai_xe_id=t.id

        LEFT JOIN
        (
            SELECT nk.id, nk.tai_xe_id, nk.risk_score, nk.trang_thai
            FROM nhat_ky_phat_hien nk
            WHERE nk.id IN (
                SELECT MAX(id)
                FROM nhat_ky_phat_hien
                GROUP BY tai_xe_id
            )
        ) n
        ON p.tai_xe_id=n.tai_xe_id

        WHERE
        p.trang_thai!='DA_KET_THUC'

        ORDER BY p.id DESC
        """

        return db.fetch_all(query)

    except Exception as e:

        print("Realtime monitor error:", e)

        return []



# ANALYTICS

def thong_ke_buon_ngu():

    try:

        query = """
        SELECT
            DATE(thoi_gian)
            AS ngay,

            COUNT(*) AS tong

        FROM nhat_ky_phat_hien

        WHERE
        trang_thai='BUON NGU'

        GROUP BY
        DATE(thoi_gian)

        ORDER BY
        ngay DESC
        """

        return db.fetch_all(query)

    except Exception as e:

        print("Thong ke buon ngu error:", e)

        return []


def top_tai_xe_nguy_co():

    try:

        query = """
        SELECT
            t.ho_ten,
            COUNT(*) AS tong_lan

        FROM nhat_ky_phat_hien n

        JOIN tai_xe t
        ON n.tai_xe_id=t.id

        WHERE
        n.trang_thai='BUON NGU'

        GROUP BY
        n.tai_xe_id, t.ho_ten

        ORDER BY
        tong_lan DESC

        LIMIT 10
        """

        return db.fetch_all(query)

    except Exception as e:

        print("Top tai xe nguy co error:", e)

        return []


# ==========================
# DRIVER DASHBOARD
# ==========================
def lay_dashboard_tai_xe(tai_xe_id):

    try:

        sql = """
        SELECT
            tx.id,
            tx.ho_ten,

            x.id AS xe_id,
            x.bien_so,

            lc.id AS lich_id,
            lc.tuyen_duong,
            lc.gio_bat_dau,
            lc.trang_thai

        FROM tai_xe tx

        LEFT JOIN lich_chay lc
        ON tx.id = lc.tai_xe_id

        LEFT JOIN xe x
        ON lc.xe_id = x.id

        WHERE tx.id = %s

        ORDER BY
            CASE
                WHEN LOWER(lc.trang_thai) IN ('dang_chay', 'dang_thuc_hien', 'tam_ngung') THEN 1
                WHEN LOWER(lc.trang_thai) IN ('sap_chay', 'cho_xac_nhan', 'da_xac_nhan')
                     AND lc.gio_bat_dau >= CURRENT_TIMESTAMP THEN 2
                WHEN LOWER(lc.trang_thai) IN ('sap_chay', 'cho_xac_nhan', 'da_xac_nhan') THEN 3
                ELSE 4
            END,
            CASE WHEN LOWER(lc.trang_thai) IN ('sap_chay', 'cho_xac_nhan', 'da_xac_nhan')
                      AND lc.gio_bat_dau >= CURRENT_TIMESTAMP THEN lc.gio_bat_dau END ASC NULLS LAST,
            lc.gio_bat_dau DESC NULLS LAST,
            lc.id DESC
        LIMIT 1

        """

        return db.fetch_one(sql, (tai_xe_id,))

    except Exception as e:

        print("Dashboard error:", e)


        return None
# ==========================
# LAY LICH CHAY TAI XE
# ==========================
def lay_lich_chay_tai_xe(tai_xe_id):

    try:

        sql = """
        SELECT
            lc.id,
            lc.tuyen_duong,
            lc.gio_bat_dau,
            lc.gio_ket_thuc,
            lc.trang_thai,

            x.bien_so

        FROM lich_chay lc

        LEFT JOIN xe x
        ON lc.xe_id = x.id

        WHERE lc.tai_xe_id=%s

        ORDER BY lc.gio_bat_dau DESC
        """

        return db.fetch_all(sql, (tai_xe_id,))

    except Exception as e:

        print("Loi lay lich:", e)


        return []
# ==========================
# LAY THONG BAO TAI XE
# ==========================
def lay_thong_bao_tai_xe(tai_xe_id):

    try:

        sql = """
        SELECT
            gc.id,
            gc.noi_dung,
            gc.da_doc,
            gc.thoi_gian AS created_at,
            gc.thoi_gian,

            tk.ten_dang_nhap
            AS quan_ly

        FROM ghi_chu gc

        LEFT JOIN tai_khoan tk
        ON gc.quan_ly_id = tk.id

        WHERE gc.tai_xe_id=%s

        ORDER BY gc.id DESC
        """

        return db.fetch_all(sql, (tai_xe_id,))

    except Exception as e:

        print("Loi thong bao:", e)

        return []


# ==========================
# LAY PROFILE TAI XE
# ==========================
def lay_profile_tai_xe(
    tai_xe_id
):

    try:

        sql = """
        SELECT
            tx.id,
            tx.ho_ten,
            tx.so_dien_thoai,
            tx.so_gplx,
            tx.dia_chi,
            tx.avatar,
            tx.trang_thai,

            x.bien_so,
            x.model

        FROM tai_xe tx

        LEFT JOIN xe x
        ON x.tai_xe_mac_dinh_id =
        tx.id

        WHERE tx.id=%s

        LIMIT 1
        """

        return db.fetch_one(
            sql,
            (
                tai_xe_id,
            )
        )

    except Exception as e:

        print(
            "Profile error:",
            e
        )

        return None


def lay_trang_thai_xac_thuc_ho_so_tai_xe(tai_xe_id):
    try:
        return db.fetch_one(
            """
            SELECT
                tx.id AS tai_xe_id, tx.doi_xe_id, dx.chi_nhanh_id, cn.cong_ty_id,
                CASE WHEN tk.id IS NULL THEN 'unlinked' ELSE tk.trang_thai END AS login_account_status,
                tk.doi_xe_id AS account_team_id,
                tk.chi_nhanh_id AS account_branch_id,
                tk.cong_ty_id AS account_company_id,
                EXISTS (
                    SELECT 1
                    FROM du_lieu_khuon_mat km
                    WHERE km.tai_xe_id = tx.id AND km.trang_thai = 'hoat_dong'
                ) AS face_registered
            FROM tai_xe tx
            LEFT JOIN tai_khoan tk ON tx.tai_khoan_id = tk.id
            LEFT JOIN doi_xe dx ON tx.doi_xe_id = dx.id
            LEFT JOIN chi_nhanh cn ON dx.chi_nhanh_id = cn.id
            WHERE tx.id = %s
            """,
            (tai_xe_id,),
        )
    except Exception:
        logger.exception("Loi lay trang thai xac thuc ho so tai xe")
        return None


# ==========================
# CAP NHAT PROFILE
# ==========================
def cap_nhat_profile_tai_xe(tai_xe_id, so_dien_thoai, dia_chi):

    try:

        sql = """
        UPDATE tai_xe
        SET
            so_dien_thoai=%s,
            dia_chi=%s
        WHERE id=%s
        """

        db.execute(sql, (so_dien_thoai, dia_chi, tai_xe_id))

        return True

    except Exception as e:

        print("Update profile error:", e)

        return False
import json


# ==========================
# LUU VECTOR KHUON MAT
# ==========================
def luu_vector_khuon_mat(tai_xe_id, embedding, do_tin_cay=1.0, replace_existing=True, mo_ta=None):
    try:
        if replace_existing:
            db.execute(
                "DELETE FROM du_lieu_khuon_mat WHERE tai_xe_id=%s",
                (tai_xe_id,),
            )

        vec_list = embedding.tolist() if hasattr(embedding, "tolist") else list(embedding)

        sql_insert = """
        INSERT INTO du_lieu_khuon_mat
        (
            tai_xe_id,
            vector_khuon_mat,
            do_tin_cay,
            mo_ta
        )
        VALUES
        (%s,%s,%s,%s)
        """

        db.execute(sql_insert, (tai_xe_id, json.dumps(vec_list), do_tin_cay, mo_ta))
        print("Da luu vector khuon mat")
        return True

    except Exception as e:
        print("Loi luu vector:", e)
        return False


def luu_nhieu_vector_khuon_mat(tai_xe_id, embeddings, do_tin_cay=1.0, mo_ta="Dang ky tu web"):
    try:
        if not embeddings:
            return False

        db.execute(
            "DELETE FROM du_lieu_khuon_mat WHERE tai_xe_id=%s",
            (tai_xe_id,),
        )

        sql_insert = """
        INSERT INTO du_lieu_khuon_mat
        (
            tai_xe_id,
            vector_khuon_mat,
            do_tin_cay,
            mo_ta
        )
        VALUES
        (%s,%s,%s,%s)
        """

        for idx, embedding in enumerate(embeddings, start=1):
            vec_list = embedding.tolist() if hasattr(embedding, "tolist") else list(embedding)
            db.execute(
                sql_insert,
                (tai_xe_id, json.dumps(vec_list), do_tin_cay, f"{mo_ta} #{idx}"),
            )

        return True

    except Exception as e:
        print("Loi luu nhieu vector:", e)
        return False


def lay_trang_thai_khuon_mat(tai_xe_id):
    try:
        sql = """
        SELECT
            COUNT(*) AS so_mau,
            MAX(ngay_tao) AS cap_nhat_cuoi
        FROM du_lieu_khuon_mat
        WHERE tai_xe_id=%s
        AND trang_thai='hoat_dong'
        """
        row = db.fetch_one(sql, (tai_xe_id,))
        so_mau = int(row["so_mau"]) if row and row.get("so_mau") else 0
        cap_nhat = row.get("cap_nhat_cuoi") if row else None
        return {
            "da_dang_ky": so_mau > 0,
            "so_mau": so_mau,
            "cap_nhat_cuoi": str(cap_nhat) if cap_nhat else None,
        }
    except Exception as e:
        print("Loi lay trang thai khuon mat:", e)
        return {
            "da_dang_ky": False,
            "so_mau": 0,
            "cap_nhat_cuoi": None,
        }


def lay_trang_thai_khuon_mat_danh_sach(tai_xe_ids):
    try:
        return db.fetch_all(
            """
            SELECT
                tx.id AS tai_xe_id, tx.doi_xe_id, dx.chi_nhanh_id, cn.cong_ty_id,
                EXISTS (
                    SELECT 1
                    FROM du_lieu_khuon_mat km
                    WHERE km.tai_xe_id = tx.id AND km.trang_thai = 'hoat_dong'
                ) AS da_dang_ky
            FROM tai_xe tx
            LEFT JOIN doi_xe dx ON tx.doi_xe_id = dx.id
            LEFT JOIN chi_nhanh cn ON dx.chi_nhanh_id = cn.id
            WHERE tx.id = ANY(%s)
            """,
            (tai_xe_ids,),
        )
    except Exception:
        logger.exception("Loi lay trang thai khuon mat theo danh sach tai xe")
        return []


# ==========================
# LUU ANH KHUON MAT
# ==========================
def luu_anh_khuon_mat(tai_xe_id, image_bytes):

    try:

        sql = """
        INSERT INTO
        anh_khuon_mat
        (
            tai_xe_id,
            du_lieu_anh
        )
        VALUES
        (%s,%s)
        """

        db.execute(sql, (tai_xe_id, image_bytes))

        print("Da luu anh khuon mat")

        return True

    except Exception as e:

        print("Loi luu anh:", e)

        return False


# ==========================
# LOAD VECTOR KHUON MAT
# ==========================
def lay_du_lieu_khuon_mat():

    try:

        sql = """
        SELECT id, tai_xe_id, vector_khuon_mat, do_tin_cay, trang_thai, mo_ta, ngay_tao
        FROM du_lieu_khuon_mat
        WHERE trang_thai=
        'hoat_dong'
        """

        return db.fetch_all(sql)

    except Exception as e:

        print("Loi load vector:", e)

        return []


# ==========================
# KIEM TRA DA DANG KY MAT
# ==========================
def da_dang_ky_khuon_mat(tai_xe_id):

    try:

        sql = """
        SELECT id
        FROM du_lieu_khuon_mat
        WHERE tai_xe_id=%s
        LIMIT 1
        """

        result = db.fetch_one(sql, (tai_xe_id,))

        return result is not None

    except Exception as e:

        print("Loi check face:", e)

        return False

        
# BAO CAO SU CO

def tao_bao_cao_su_co(
    tai_xe_id,
    xe_id,
    lich_chay_id,
    tieu_de,
    loai_su_co,
    noi_dung,
    hinh_anh=None
):
    try:
        sql = """
        INSERT INTO bao_cao_su_co
        (
            tai_xe_id,
            xe_id,
            lich_chay_id,
            tieu_de,
            loai_su_co,
            noi_dung,
            hinh_anh
        )
        VALUES (%s,%s,%s,%s,%s,%s,%s)
        """

        db.execute(sql, (
            tai_xe_id,
            xe_id,
            lich_chay_id,
            tieu_de,
            loai_su_co,
            noi_dung,
            hinh_anh
        ))

        return True

    except Exception as e:
        print("Tao bao cao su co error:", e)
        return False


def lay_bao_cao_su_co_tai_xe(tai_xe_id):
    try:
        sql = """
        SELECT
            bc.*,
            tx.ho_ten,
            x.bien_so,
            lc.tuyen_duong
        FROM bao_cao_su_co bc
        LEFT JOIN tai_xe tx ON bc.tai_xe_id = tx.id
        LEFT JOIN xe x ON bc.xe_id = x.id
        LEFT JOIN lich_chay lc ON bc.lich_chay_id = lc.id
        WHERE bc.tai_xe_id = %s
        ORDER BY bc.id DESC
        """

        return db.fetch_all(sql, (tai_xe_id,))

    except Exception as e:
        print("Lay bao cao tai xe error:", e)
        return []


TRANG_THAI_BAO_CAO_HOP_LE = {"CHO_XU_LY", "DANG_XU_LY", "DA_XU_LY", "TU_CHOI"}


def lay_tat_ca_bao_cao_su_co(scope=None, limit=200, before_id=None):
    try:
        where_sql, params = _build_org_scope_clause(scope, doi_xe_col="tx.doi_xe_id")
        cursor_clause = ""
        if before_id is not None:
            cursor_clause = " AND bc.id < %s"
            params.append(int(before_id))

        sql = f"""
        SELECT
            bc.id, bc.tai_xe_id, bc.xe_id, bc.lich_chay_id, bc.tieu_de,
            bc.loai_su_co, bc.noi_dung, bc.hinh_anh, bc.trang_thai,
            bc.phan_hoi_quan_ly, bc.thoi_gian,
            tx.ho_ten,
            x.bien_so,
            lc.tuyen_duong
        FROM bao_cao_su_co bc
        LEFT JOIN tai_xe tx ON bc.tai_xe_id = tx.id
        LEFT JOIN xe x ON bc.xe_id = x.id
        LEFT JOIN lich_chay lc ON bc.lich_chay_id = lc.id
        WHERE ({where_sql}){cursor_clause}
        ORDER BY bc.id DESC
        LIMIT %s
        """

        return db.fetch_all(sql, tuple(params + [max(1, min(200, int(limit)))]))

    except Exception as e:
        print("Lay tat ca bao cao error:", e)
        return []


def cap_nhat_trang_thai_bao_cao(
    bao_cao_id,
    trang_thai,
    phan_hoi_quan_ly=None,
    scope=None,
):
    try:
        if not isinstance(trang_thai, str) or trang_thai.strip() not in TRANG_THAI_BAO_CAO_HOP_LE:
            return False
        trang_thai_clean = trang_thai.strip()

        if scope:
            scope_sql, scope_params = _build_org_scope_clause(scope, doi_xe_col="tx.doi_xe_id")
            sql = f"""
            UPDATE bao_cao_su_co bc
            SET
                trang_thai = %s,
                phan_hoi_quan_ly = %s
            WHERE bc.id = %s
              AND EXISTS (
                  SELECT 1 FROM tai_xe tx
                  WHERE tx.id = bc.tai_xe_id
                    AND ({scope_sql})
              )
            RETURNING bc.id
            """
            res = db.execute(sql, tuple([trang_thai_clean, phan_hoi_quan_ly, bao_cao_id] + scope_params))
        else:
            sql = """
            UPDATE bao_cao_su_co
            SET
                trang_thai = %s,
                phan_hoi_quan_ly = %s
            WHERE id = %s
            RETURNING id
            """
            res = db.execute(sql, (trang_thai_clean, phan_hoi_quan_ly, bao_cao_id))

        return bool(res.lastrowid)

    except Exception as e:
        print("Cap nhat bao cao error:", e)
        return False



# DRIVER HISTORY / VIOLATIONS

def lay_lich_su_vi_pham_tai_xe(tai_xe_id):
    try:
        sql = """
        SELECT
            nk.*,
            x.bien_so
        FROM nhat_ky_phat_hien nk
        LEFT JOIN xe x ON nk.xe_id = x.id
        WHERE nk.tai_xe_id = %s
        AND nk.trang_thai IN ('MET MOI', 'BUON NGU')
        ORDER BY nk.id DESC
        """

        return db.fetch_all(sql, (tai_xe_id,))

    except Exception as e:
        print("Lay lich su vi pham tai xe error:", e)
        return []


def lay_lich_su_chay_tai_xe(tai_xe_id):
    try:
        sql = """
        SELECT
            p.*,
            x.bien_so,
            lc.tuyen_duong
        FROM phien_lai_xe p
        LEFT JOIN xe x ON p.xe_id = x.id
        LEFT JOIN lich_chay lc ON p.lich_chay_id = lc.id
        WHERE p.tai_xe_id = %s
        ORDER BY p.id DESC
        """

        return db.fetch_all(sql, (tai_xe_id,))

    except Exception as e:
        print("Lay lich su chay tai xe error:", e)
        return []



# ADMIN DASHBOARD

def lay_admin_dashboard(scope=None):
    try:
        tx_where, tx_params = _build_org_scope_clause(scope, doi_xe_col="doi_xe_id")
        xe_where, xe_params = _build_org_scope_clause(scope, doi_xe_col="doi_xe_id")
        join_tx_where, join_tx_params = _build_org_scope_clause(scope, doi_xe_col="tx.doi_xe_id")

        tong_tai_xe = db.fetch_one(f"""
            SELECT COUNT(*) AS tong
            FROM tai_xe
            WHERE {tx_where}
        """, tuple(tx_params))

        tong_xe = db.fetch_one(f"""
            SELECT COUNT(*) AS tong
            FROM xe
            WHERE {xe_where}
        """, tuple(xe_params))

        xe_dang_hoat_dong = db.fetch_one(f"""
            SELECT COUNT(*) AS tong
            FROM phien_lai_xe p
            LEFT JOIN tai_xe tx ON p.tai_xe_id = tx.id
            WHERE p.trang_thai != 'DA_KET_THUC'
              AND ({join_tx_where})
        """, tuple(join_tx_params))

        canh_bao_hom_nay = db.fetch_one(f"""
            SELECT COUNT(*) AS tong
            FROM nhat_ky_phat_hien nk
            LEFT JOIN tai_xe tx ON nk.tai_xe_id = tx.id
            WHERE nk.thoi_gian::date = CURRENT_DATE
              AND nk.trang_thai IN ('MET MOI', 'BUON NGU')
              AND ({join_tx_where})
        """, tuple(join_tx_params))

        bao_cao_chua_xu_ly = db.fetch_one(f"""
            SELECT COUNT(*) AS tong
            FROM bao_cao_su_co bc
            LEFT JOIN tai_xe tx ON bc.tai_xe_id = tx.id
            WHERE bc.trang_thai = 'CHO_XU_LY'
              AND ({join_tx_where})
        """, tuple(join_tx_params))

        xe_live = db.fetch_all(f"""
            SELECT
                p.id AS phien_id,
                p.trang_thai AS trang_thai_phien,
                p.bat_dau,
                tx.ho_ten,
                x.bien_so,
                nk.trang_thai AS ai_status,
                nk.risk_score,
                nk.thoi_gian
            FROM phien_lai_xe p
            LEFT JOIN tai_xe tx ON p.tai_xe_id = tx.id
            LEFT JOIN xe x ON p.xe_id = x.id
            LEFT JOIN (
                SELECT n1.id, n1.tai_xe_id, n1.trang_thai, n1.risk_score, n1.thoi_gian
                FROM nhat_ky_phat_hien n1
                INNER JOIN (
                    SELECT tai_xe_id, MAX(id) AS max_id
                    FROM nhat_ky_phat_hien
                    GROUP BY tai_xe_id
                ) n2 ON n1.id = n2.max_id
            ) nk ON nk.tai_xe_id = p.tai_xe_id
            WHERE p.trang_thai != 'DA_KET_THUC'
              AND ({join_tx_where})
            ORDER BY p.id DESC
            LIMIT 10
        """, tuple(join_tx_params))

        canh_bao_moi = db.fetch_all(f"""
            SELECT
                nk.id, nk.tai_xe_id, nk.xe_id, nk.ear, nk.mar, nk.risk_score,
                nk.trang_thai, nk.thoi_gian,
                tx.ho_ten,
                x.bien_so
            FROM nhat_ky_phat_hien nk
            LEFT JOIN tai_xe tx ON nk.tai_xe_id = tx.id
            LEFT JOIN xe x ON nk.xe_id = x.id
            WHERE nk.trang_thai IN ('MET MOI', 'BUON NGU')
              AND ({join_tx_where})
            ORDER BY nk.id DESC
            LIMIT 10
        """, tuple(join_tx_params))

        bao_cao_moi = db.fetch_all(f"""
            SELECT
                bc.id, bc.tai_xe_id, bc.xe_id, bc.tieu_de, bc.loai_su_co,
                bc.trang_thai, bc.thoi_gian,
                tx.ho_ten,
                x.bien_so
            FROM bao_cao_su_co bc
            LEFT JOIN tai_xe tx ON bc.tai_xe_id = tx.id
            LEFT JOIN xe x ON bc.xe_id = x.id
            WHERE ({join_tx_where})
            ORDER BY bc.id DESC
            LIMIT 10
        """, tuple(join_tx_params))

        return {
            "tong_tai_xe": tong_tai_xe["tong"] if tong_tai_xe else 0,
            "tong_xe": tong_xe["tong"] if tong_xe else 0,
            "xe_dang_hoat_dong": xe_dang_hoat_dong["tong"] if xe_dang_hoat_dong else 0,
            "canh_bao_hom_nay": canh_bao_hom_nay["tong"] if canh_bao_hom_nay else 0,
            "bao_cao_chua_xu_ly": bao_cao_chua_xu_ly["tong"] if bao_cao_chua_xu_ly else 0,
            "xe_live": xe_live,
            "canh_bao_moi": canh_bao_moi,
            "bao_cao_moi": bao_cao_moi,
        }

    except Exception as e:
        print("Lay admin dashboard error:", e)
        return {
            "tong_tai_xe": 0,
            "tong_xe": 0,
            "xe_dang_hoat_dong": 0,
            "canh_bao_hom_nay": 0,
            "bao_cao_chua_xu_ly": 0,
            "xe_live": [],
            "canh_bao_moi": [],
            "bao_cao_moi": [],
        }
    
# ADMIN - QUAN LY TAI XE

def cap_nhat_tai_xe_va_thong_bao(
    tai_xe_id,
    ho_ten,
    so_dien_thoai,
    so_gplx,
    dia_chi,
    trang_thai,
    quan_ly_id=1,
    scope=None,
):
    try:
        ho_ten = (ho_ten or "").strip()
        trang_thai = (trang_thai or "").strip()

        if not ho_ten:
            print("Ho ten khong duoc de trong")
            return False

        if trang_thai not in TRANG_THAI_TAI_XE_HOP_LE:
            print("Trang thai tai xe khong hop le:", trang_thai)
            return False

        # H2: Khong ghi de so_gplx neu client gui rong hoac chuoi da che (co dau '*')
        clean_gplx = None
        if isinstance(so_gplx, str) and so_gplx.strip() and "*" not in so_gplx:
            clean_gplx = so_gplx.strip()

        scope_sql, scope_params = _build_org_scope_clause(scope, doi_xe_col="doi_xe_id")
        sql = f"""
        UPDATE tai_xe
        SET
            ho_ten=%s,
            so_dien_thoai=%s,
            so_gplx=COALESCE(%s, so_gplx),
            dia_chi=%s,
            trang_thai=%s
        WHERE id=%s
          AND ({scope_sql})
        RETURNING id
        """

        res = db.execute(
            sql,
            tuple([
                ho_ten,
                so_dien_thoai,
                clean_gplx,
                dia_chi,
                trang_thai,
                tai_xe_id,
            ] + scope_params),
        )
        if not res.lastrowid:
            return False

        them_ghi_chu(
            tai_xe_id=tai_xe_id,
            quan_ly_id=quan_ly_id,
            noi_dung="Thông tin cá nhân của bạn đã được quản lý cập nhật."
        )

        ghi_lich_su_thao_tac(
            nguoi_thuc_hien_id=quan_ly_id,
            vai_tro="quan_ly",
            hanh_dong="CAP_NHAT_TAI_XE",
            bang_du_lieu="tai_xe",
            doi_tuong_id=tai_xe_id,
            ghi_chu=f"Cập nhật thông tin tài xế ID {tai_xe_id}"
        )

        return True

    except Exception as e:
        print("Cap nhat tai xe va thong bao error:", e)
        return False
    
# ADMIN - QUAN LY XE

def cap_nhat_xe(
    xe_id,
    bien_so,
    model=None,
    loai_xe=None,
    trang_thai="hoat_dong",
    ghi_chu=None,
    tai_xe_mac_dinh_id=None,
    quan_ly_id=1,
    scope=None,
):
    """
    C2: Admin sua thong tin xe va tai xe phu trach trong dung pham vi to chuc (scope).
    """

    try:
        bien_so = (bien_so or "").strip()
        trang_thai = (trang_thai or "").strip()
        tai_xe_mac_dinh_id = chuyen_int_hoac_none(tai_xe_mac_dinh_id)

        if not bien_so:
            print("Bien so khong duoc de trong")
            return False

        if trang_thai not in TRANG_THAI_XE_HOP_LE:
            print("Trang thai xe khong hop le:", trang_thai)
            return False

        scope_sql, scope_params = _build_org_scope_clause(scope, doi_xe_col="doi_xe_id")
        xe_cu = db.fetch_one(
            f"""
            SELECT id, bien_so, model, loai_xe, trang_thai, ghi_chu, tai_xe_mac_dinh_id, doi_xe_id
            FROM xe
            WHERE id=%s AND ({scope_sql})
            LIMIT 1
            """,
            tuple([xe_id] + scope_params),
        )

        if not xe_cu:
            print("Khong tim thay xe hoac xe ngoai pham vi quan ly")
            return False

        xe_trung_bien_so = db.fetch_one(
            """
            SELECT id
            FROM xe
            WHERE bien_so=%s
            AND id<>%s
            LIMIT 1
            """,
            (
                bien_so,
                xe_id,
            )
        )

        if xe_trung_bien_so:
            print("Bien so xe da ton tai")
            return False

        if tai_xe_mac_dinh_id is not None:
            tai_xe = db.fetch_one(
                f"""
                SELECT id
                FROM tai_xe
                WHERE id=%s AND ({scope_sql})
                LIMIT 1
                """,
                tuple([tai_xe_mac_dinh_id] + scope_params),
            )

            if not tai_xe:
                print("Tai xe phu trach khong ton tai hoac ngoai pham vi quan ly")
                return False

        res = db.execute(
            f"""
            UPDATE xe
            SET
                bien_so=%s,
                model=%s,
                loai_xe=%s,
                trang_thai=%s,
                ghi_chu=%s,
                tai_xe_mac_dinh_id=%s
            WHERE id=%s AND ({scope_sql})
            RETURNING id
            """,
            tuple([
                bien_so,
                model,
                loai_xe,
                trang_thai,
                ghi_chu,
                tai_xe_mac_dinh_id,
                xe_id,
            ] + scope_params),
        )
        if not res.lastrowid:
            return False

        ghi_lich_su_thao_tac(
            nguoi_thuc_hien_id=quan_ly_id,
            vai_tro="quan_ly",
            hanh_dong="CAP_NHAT_XE",
            bang_du_lieu="xe",
            doi_tuong_id=xe_id,
            ghi_chu=f"Cập nhật xe {bien_so}"
        )

        tai_xe_cu_id = xe_cu.get("tai_xe_mac_dinh_id")

        if tai_xe_cu_id != tai_xe_mac_dinh_id:
            if tai_xe_cu_id is not None:
                them_ghi_chu(
                    tai_xe_id=tai_xe_cu_id,
                    quan_ly_id=quan_ly_id,
                    noi_dung=f"Bạn không còn phụ trách xe {xe_cu['bien_so']}."
                )

            if tai_xe_mac_dinh_id is not None:
                them_ghi_chu(
                    tai_xe_id=tai_xe_mac_dinh_id,
                    quan_ly_id=quan_ly_id,
                    noi_dung=f"Bạn được phân công phụ trách xe {bien_so}."
                )

        return True

    except Exception as e:
        print("Cap nhat xe error:", e)
        return False

def lay_danh_sach_xe_admin(scope=None):
    try:
        where_sql, params = _build_org_scope_clause(scope, doi_xe_col="x.doi_xe_id")
        sql = f"""
        SELECT
            x.id, x.bien_so, x.model, x.loai_xe, x.trang_thai,
            x.ghi_chu, x.tai_xe_mac_dinh_id, x.doi_xe_id, x.ngay_tao,
            tx.ho_ten AS ten_tai_xe_mac_dinh
        FROM xe x
        LEFT JOIN tai_xe tx ON x.tai_xe_mac_dinh_id = tx.id
        WHERE ({where_sql})
        ORDER BY x.id DESC
        """

        return db.fetch_all(sql, tuple(params))

    except Exception as e:
        print("Lay danh sach xe admin error:", e)
        return []
    
# ADMIN - QUAN LY LICH CHAY


# ADMIN - QUAN LY LICH CHAY

def tao_lich_chay(
    tai_xe_id,
    xe_id,
    tuyen_duong,
    gio_bat_dau,
    gio_ket_thuc=None,
    quan_ly_id=1
):
    """
    Tạo lịch chạy mới.

    Chỉ cho phép:
    - tài xế đang làm việc
    - xe đang hoạt động
    """

    try:
        tuyen_duong = (tuyen_duong or "").strip()

        if not tai_xe_id:
            print("Chua chon tai xe")
            return None

        if not xe_id:
            print("Chua chon xe")
            return None

        if not tuyen_duong:
            print("Tuyen duong khong duoc de trong")
            return None

        if not gio_bat_dau:
            print("Gio bat dau khong duoc de trong")
            return None

        tai_xe = db.fetch_one(
            """
            SELECT id, ho_ten, trang_thai
            FROM tai_xe
            WHERE id=%s
            LIMIT 1
            """,
            (tai_xe_id,)
        )

        if not tai_xe:
            print("Khong tim thay tai xe")
            return None

        if tai_xe["trang_thai"] != "dang_lam":
            print("Tai xe khong o trang thai dang lam")
            return None

        xe = db.fetch_one(
            """
            SELECT id, bien_so, trang_thai
            FROM xe
            WHERE id=%s
            LIMIT 1
            """,
            (xe_id,)
        )

        if not xe:
            print("Khong tim thay xe")
            return None

        if xe["trang_thai"] != "hoat_dong":
            print("Xe khong o trang thai hoat dong")
            return None

        # P0-1: Chan tao lich trung khung gio cho cung xe hoac cung tai xe
        if kiem_tra_trung_lich_chay(tai_xe_id, xe_id, gio_bat_dau, gio_ket_thuc):
            print("Trung khung gio lich chay cho tai xe hoac xe nay")
            return None

        cursor = db.execute(
            """
            INSERT INTO lich_chay
            (
                tai_xe_id,
                xe_id,
                tuyen_duong,
                gio_bat_dau,
                gio_ket_thuc,
                trang_thai
            )
            VALUES
            (%s,%s,%s,%s,%s,'CHO_XAC_NHAN')
            """,
            (
                tai_xe_id,
                xe_id,
                tuyen_duong,
                gio_bat_dau,
                gio_ket_thuc
            )
        )

        them_ghi_chu(
            tai_xe_id=tai_xe_id,
            quan_ly_id=quan_ly_id,
            noi_dung=(
                f"Bạn được phân công lịch chạy mới: "
                f"{tuyen_duong}, bắt đầu lúc {gio_bat_dau}."
            )
        )

        ghi_lich_su_thao_tac(
            nguoi_thuc_hien_id=quan_ly_id,
            vai_tro="quan_ly",
            hanh_dong="TAO_LICH_CHAY",
            bang_du_lieu="lich_chay",
            doi_tuong_id=cursor.lastrowid,
            ghi_chu=(
                f"Tạo lịch chạy cho tài xế ID {tai_xe_id}, "
                f"xe ID {xe_id}"
            )
        )

        return cursor.lastrowid

    except Exception as e:
        print("Tao lich chay error:", e)
        return None


def lay_tat_ca_lich_chay():
    try:
        sql = """
        SELECT
            lc.*,
            tx.ho_ten,
            x.bien_so
        FROM lich_chay lc
        LEFT JOIN tai_xe tx
            ON lc.tai_xe_id = tx.id
        LEFT JOIN xe x
            ON lc.xe_id = x.id
        ORDER BY lc.gio_bat_dau DESC
        """

        return db.fetch_all(sql)

    except Exception as e:
        print("Lay tat ca lich chay error:", e)
        return []


def cap_nhat_lich_chay(
    lich_id,
    tai_xe_id,
    xe_id,
    tuyen_duong,
    gio_bat_dau,
    gio_ket_thuc,
    trang_thai,
    quan_ly_id=1
):
    """
    Cập nhật lịch chạy.

    Lịch đã hủy không được kích hoạt lại.
    Muốn hủy lịch phải dùng hàm xoa_lich_chay().
    """

    try:
        trang_thai_raw = (trang_thai or "").strip()
        tuyen_duong = (tuyen_duong or "").strip()

        legacy_to_v3 = {
            "sap_chay": "CHO_XAC_NHAN",
            "dang_chay": "DANG_THUC_HIEN",
            "tam_ngung": "CHO_XAC_NHAN",
            "hoan_thanh": "HOAN_THANH",
            "da_huy": "DA_HUY",
        }
        trang_thai = legacy_to_v3.get(trang_thai_raw.lower(), trang_thai_raw.upper())

        trang_thai_duoc_cap_nhat = {
            "CHO_XAC_NHAN",
            "DA_XAC_NHAN",
            "BI_TU_CHOI",
            "DANG_THUC_HIEN",
            "HOAN_THANH",
            "KET_THUC_NGOAI_LE",
        }

        if trang_thai not in trang_thai_duoc_cap_nhat:
            print("Trang thai lich chay khong hop le:", trang_thai)
            return False

        if not tuyen_duong:
            print("Tuyen duong khong duoc de trong")
            return False

        lich_cu = db.fetch_one(
            """
            SELECT id, tai_xe_id, xe_id, doi_xe_id, tuyen_duong,
                   gio_bat_dau, gio_ket_thuc, trang_thai, ghi_chu
            FROM lich_chay
            WHERE id=%s
            LIMIT 1
            """,
            (lich_id,)
        )

        if not lich_cu:
            print("Khong tim thay lich chay")
            return False

        if str(lich_cu["trang_thai"] or "").upper() == "DA_HUY":
            print("Lich da huy, khong the cap nhat lai")
            return False

        # Nếu lịch chuẩn bị chạy hoặc đang chạy,
        # tài xế và xe bắt buộc phải còn hoạt động.
        if trang_thai in {"CHO_XAC_NHAN", "DA_XAC_NHAN", "DANG_THUC_HIEN"}:
            tai_xe = db.fetch_one(
                """
                SELECT id
                FROM tai_xe
                WHERE id=%s
                AND trang_thai='dang_lam'
                LIMIT 1
                """,
                (tai_xe_id,)
            )

            if not tai_xe:
                print("Tai xe khong san sang lam viec")
                return False

            xe = db.fetch_one(
                """
                SELECT id
                FROM xe
                WHERE id=%s
                AND trang_thai='hoat_dong'
                LIMIT 1
                """,
                (xe_id,)
            )

            if not xe:
                print("Xe khong o trang thai hoat dong")
                return False

            trung_lich = kiem_tra_trung_lich_chay(
                tai_xe_id=tai_xe_id,
                xe_id=xe_id,
                gio_bat_dau=gio_bat_dau,
                gio_ket_thuc=gio_ket_thuc,
                bo_qua_lich_id=lich_id,
            )
            if trung_lich:
                print(f"Trung lich chay khi cap nhat ID {lich_id}")
                return False

        db.execute(
            """
            UPDATE lich_chay
            SET
                tai_xe_id=%s,
                xe_id=%s,
                tuyen_duong=%s,
                gio_bat_dau=%s,
                gio_ket_thuc=%s,
                trang_thai=%s
            WHERE id=%s
            """,
            (
                tai_xe_id,
                xe_id,
                tuyen_duong,
                gio_bat_dau,
                gio_ket_thuc,
                trang_thai,
                lich_id
            )
        )

        them_ghi_chu(
            tai_xe_id=tai_xe_id,
            quan_ly_id=quan_ly_id,
            noi_dung=(
                f"Lịch chạy tuyến {tuyen_duong} đã được cập nhật. "
                f"Trạng thái mới: {trang_thai}."
            )
        )

        ghi_lich_su_thao_tac(
            nguoi_thuc_hien_id=quan_ly_id,
            vai_tro="quan_ly",
            hanh_dong="CAP_NHAT_LICH_CHAY",
            bang_du_lieu="lich_chay",
            doi_tuong_id=lich_id,
            ghi_chu=(
                f"Cập nhật lịch chạy ID {lich_id}: "
                f"{trang_thai}"
            )
        )

        return True

    except Exception as e:
        print("Cap nhat lich chay error:", e)
        return False


def xoa_lich_chay(lich_id, quan_ly_id=1):
    """
    Hủy lịch nhưng không xóa dữ liệu.

    Trạng thái cuối cùng là da_huy.
    """

    try:
        lich = db.fetch_one(
            """
            SELECT id, tai_xe_id, xe_id, doi_xe_id, tuyen_duong,
                   gio_bat_dau, gio_ket_thuc, trang_thai, ghi_chu
            FROM lich_chay
            WHERE id=%s
            LIMIT 1
            """,
            (lich_id,)
        )

        if not lich:
            print("Khong tim thay lich chay")
            return False

        # Tránh ghi thông báo và lịch sử lặp lại
        # nếu admin bấm hủy nhiều lần.
        if str(lich["trang_thai"] or "").upper() == "DA_HUY":
            return True

        db.execute(
            """
            UPDATE lich_chay
            SET trang_thai='DA_HUY'
            WHERE id=%s
            """,
            (lich_id,)
        )

        them_ghi_chu(
            tai_xe_id=lich["tai_xe_id"],
            quan_ly_id=quan_ly_id,
            noi_dung=(
                f"Lịch chạy tuyến "
                f"{lich['tuyen_duong']} đã bị hủy."
            )
        )

        ghi_lich_su_thao_tac(
            nguoi_thuc_hien_id=quan_ly_id,
            vai_tro="quan_ly",
            hanh_dong="HUY_LICH_CHAY",
            bang_du_lieu="lich_chay",
            doi_tuong_id=lich_id,
            ghi_chu=f"Hủy lịch chạy ID {lich_id}"
        )

        return True

    except Exception as e:
        print("Xoa lich chay error:", e)
        return False
    
# ADMIN - ANALYTICS

def lay_admin_analytics(scope=None):
    try:
        where_sql, params = _build_org_scope_clause(scope, doi_xe_col="tx.doi_xe_id")
        p_tuple = tuple(params)

        tong_canh_bao = db.fetch_one(f"""
            SELECT COUNT(*) AS tong
            FROM nhat_ky_phat_hien nk
            LEFT JOIN tai_xe tx ON nk.tai_xe_id = tx.id
            WHERE nk.trang_thai IN ('MET MOI', 'BUON NGU')
              AND ({where_sql})
        """, p_tuple)

        tong_buon_ngu = db.fetch_one(f"""
            SELECT COUNT(*) AS tong
            FROM nhat_ky_phat_hien nk
            LEFT JOIN tai_xe tx ON nk.tai_xe_id = tx.id
            WHERE nk.trang_thai = 'BUON NGU'
              AND ({where_sql})
        """, p_tuple)

        tong_met_moi = db.fetch_one(f"""
            SELECT COUNT(*) AS tong
            FROM nhat_ky_phat_hien nk
            LEFT JOIN tai_xe tx ON nk.tai_xe_id = tx.id
            WHERE nk.trang_thai = 'MET MOI'
              AND ({where_sql})
        """, p_tuple)

        tong_bao_cao_su_co = db.fetch_one(f"""
            SELECT COUNT(*) AS tong
            FROM bao_cao_su_co bc
            LEFT JOIN tai_xe tx ON bc.tai_xe_id = tx.id
            WHERE ({where_sql})
        """, p_tuple)

        buon_ngu_theo_ngay = db.fetch_all(f"""
            SELECT
                DATE(nk.thoi_gian) AS ngay,
                COUNT(*) AS tong
            FROM nhat_ky_phat_hien nk
            LEFT JOIN tai_xe tx ON nk.tai_xe_id = tx.id
            WHERE nk.trang_thai = 'BUON NGU'
              AND ({where_sql})
            GROUP BY DATE(nk.thoi_gian)
            ORDER BY ngay ASC
        """, p_tuple)

        met_moi_theo_ngay = db.fetch_all(f"""
            SELECT
                DATE(nk.thoi_gian) AS ngay,
                COUNT(*) AS tong
            FROM nhat_ky_phat_hien nk
            LEFT JOIN tai_xe tx ON nk.tai_xe_id = tx.id
            WHERE nk.trang_thai = 'MET MOI'
              AND ({where_sql})
            GROUP BY DATE(nk.thoi_gian)
            ORDER BY ngay ASC
        """, p_tuple)

        top_tai_xe = db.fetch_all(f"""
            SELECT
                tx.id,
                tx.ho_ten,
                COUNT(*) AS tong_canh_bao,
                SUM(CASE WHEN nk.trang_thai = 'BUON NGU' THEN 1 ELSE 0 END) AS so_lan_buon_ngu,
                SUM(CASE WHEN nk.trang_thai = 'MET MOI' THEN 1 ELSE 0 END) AS so_lan_met_moi
            FROM nhat_ky_phat_hien nk
            LEFT JOIN tai_xe tx ON nk.tai_xe_id = tx.id
            WHERE nk.trang_thai IN ('MET MOI', 'BUON NGU')
              AND ({where_sql})
            GROUP BY nk.tai_xe_id, tx.id, tx.ho_ten
            ORDER BY tong_canh_bao DESC
            LIMIT 10
        """, p_tuple)

        bao_cao_su_co_theo_loai = db.fetch_all(f"""
            SELECT
                bc.loai_su_co,
                COUNT(*) AS tong
            FROM bao_cao_su_co bc
            LEFT JOIN tai_xe tx ON bc.tai_xe_id = tx.id
            WHERE ({where_sql})
            GROUP BY bc.loai_su_co
            ORDER BY tong DESC
        """, p_tuple)

        return {
            "tong_canh_bao": tong_canh_bao["tong"] if tong_canh_bao else 0,
            "tong_buon_ngu": tong_buon_ngu["tong"] if tong_buon_ngu else 0,
            "tong_met_moi": tong_met_moi["tong"] if tong_met_moi else 0,
            "tong_bao_cao_su_co": tong_bao_cao_su_co["tong"] if tong_bao_cao_su_co else 0,
            "buon_ngu_theo_ngay": buon_ngu_theo_ngay,
            "met_moi_theo_ngay": met_moi_theo_ngay,
            "top_tai_xe": top_tai_xe,
            "bao_cao_su_co_theo_loai": bao_cao_su_co_theo_loai,
        }

    except Exception as e:
        print("Lay admin analytics error:", e)
        return {
            "tong_canh_bao": 0,
            "tong_buon_ngu": 0,
            "tong_met_moi": 0,
            "tong_bao_cao_su_co": 0,
            "buon_ngu_theo_ngay": [],
            "met_moi_theo_ngay": [],
            "top_tai_xe": [],
            "bao_cao_su_co_theo_loai": [],
        }



# KIEM TRA TAI XE CO DUOC PHAN CONG DUNG XE KHONG

def kiem_tra_tai_xe_duoc_phan_cong_xe(tai_xe_id, xe_id):
    try:
        # Cách 1: Kiểm tra tài xế mặc định của xe
        sql_xe = """
        SELECT id
        FROM xe
        WHERE id = %s
        AND tai_xe_mac_dinh_id = %s
        LIMIT 1
        """

        result_xe = db.fetch_one(sql_xe, (xe_id, tai_xe_id))

        if result_xe:
            return True

        # Cách 2: Kiểm tra theo lịch chạy đã xác nhận / đang chạy (V3.0 + tương thích ngược)
        sql_lich = """
        SELECT id
        FROM lich_chay
        WHERE xe_id = %s
        AND tai_xe_id = %s
        AND trang_thai IN ('DA_XAC_NHAN', 'SAP_CHAY', 'DANG_THUC_HIEN', 'dang_chay', 'sap_chay')
        LIMIT 1
        """

        result_lich = db.fetch_one(sql_lich, (xe_id, tai_xe_id))

        if result_lich:
            return True

        return False

    except Exception as e:
        print("Loi kiem tra tai xe duoc phan cong xe:", e)
        return False


# EXPO PUSH NOTIFICATION TOKENS

def _ensure_push_token_table():
    db.execute(
        """
        CREATE TABLE IF NOT EXISTS thiet_bi_thong_bao (
            id SERIAL PRIMARY KEY,
            tai_khoan_id INT NOT NULL REFERENCES tai_khoan(id) ON DELETE CASCADE,
            vai_tro VARCHAR(20) NOT NULL,
            expo_push_token VARCHAR(255) UNIQUE NOT NULL,
            nen_tang VARCHAR(30) DEFAULT 'unknown',
            cap_nhat_cuoi TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
        """
    )


def luu_expo_push_token(tai_khoan_id, vai_tro, expo_push_token, nen_tang="unknown"):
    try:
        if not expo_push_token:
            return False
        _ensure_push_token_table()
        db.execute(
            """
            INSERT INTO thiet_bi_thong_bao
            (tai_khoan_id, vai_tro, expo_push_token, nen_tang, cap_nhat_cuoi)
            VALUES (%s, %s, %s, %s, NOW())
            ON CONFLICT (expo_push_token)
            DO UPDATE SET
                tai_khoan_id = EXCLUDED.tai_khoan_id,
                vai_tro = EXCLUDED.vai_tro,
                nen_tang = EXCLUDED.nen_tang,
                cap_nhat_cuoi = NOW()
            """,
            (tai_khoan_id, vai_tro, expo_push_token, nen_tang),
        )
        return True
    except Exception as e:
        print("Luu expo push token error:", e)
        return False


def xoa_expo_push_token(expo_push_token, tai_khoan_id=None):
    try:
        if not expo_push_token:
            return False
        _ensure_push_token_table()
        if tai_khoan_id is not None:
            db.execute(
                "DELETE FROM thiet_bi_thong_bao WHERE expo_push_token=%s AND tai_khoan_id=%s",
                (expo_push_token, int(tai_khoan_id)),
            )
        else:
            db.execute(
                "DELETE FROM thiet_bi_thong_bao WHERE expo_push_token=%s",
                (expo_push_token,),
            )
        return True
    except Exception as e:
        print("Xoa expo push token error:", e)
        return False


def lay_pham_vi_tai_xe(tai_xe_id):
    """Tra ve pham vi to chuc (doi_xe_id, chi_nhanh_id, cong_ty_id) cua tai xe tu DB."""
    if tai_xe_id is None:
        return {"doi_xe_id": None, "chi_nhanh_id": None, "cong_ty_id": None}
    try:
        row = db.fetch_one(
            """
            SELECT tx.doi_xe_id, dx.chi_nhanh_id, cn.cong_ty_id
            FROM tai_xe tx
            LEFT JOIN doi_xe dx ON tx.doi_xe_id = dx.id
            LEFT JOIN chi_nhanh cn ON dx.chi_nhanh_id = cn.id
            WHERE tx.id = %s
            LIMIT 1
            """,
            (int(tai_xe_id),),
        )
        if row:
            return {
                "doi_xe_id": row.get("doi_xe_id"),
                "chi_nhanh_id": row.get("chi_nhanh_id"),
                "cong_ty_id": row.get("cong_ty_id"),
            }
    except Exception:
        pass
    return {"doi_xe_id": None, "chi_nhanh_id": None, "cong_ty_id": None}


def lay_pham_vi_anh_snapshot(filename):
    """
    C3: Tra pham vi to chuc cua anh snapshot (tu anh_canh_bao, su_kien_canh_bao hoac nguoi_la)
    de kiem tra quyen truy cap cua nhom quan tri theo dung cong ty/chi nhanh/doi xe.
    """
    if not filename:
        return None
    like_pattern = f"%{filename}"
    try:
        row = db.fetch_one(
            """
            SELECT acb.tai_xe_id, tx.doi_xe_id, dx.chi_nhanh_id, cn.cong_ty_id
            FROM anh_canh_bao acb
            LEFT JOIN tai_xe tx ON acb.tai_xe_id = tx.id
            LEFT JOIN doi_xe dx ON tx.doi_xe_id = dx.id
            LEFT JOIN chi_nhanh cn ON dx.chi_nhanh_id = cn.id
            WHERE acb.duong_dan_anh LIKE %s
            ORDER BY acb.id DESC
            LIMIT 1
            """,
            (like_pattern,),
        )
        if row:
            return row

        row = db.fetch_one(
            """
            SELECT sk.tai_xe_id,
                   COALESCE(sk.doi_xe_id, tx.doi_xe_id) AS doi_xe_id,
                   dx.chi_nhanh_id,
                   cn.cong_ty_id
            FROM su_kien_canh_bao sk
            LEFT JOIN tai_xe tx ON sk.tai_xe_id = tx.id
            LEFT JOIN doi_xe dx ON COALESCE(sk.doi_xe_id, tx.doi_xe_id) = dx.id
            LEFT JOIN chi_nhanh cn ON dx.chi_nhanh_id = cn.id
            WHERE sk.duong_dan_anh LIKE %s
            ORDER BY sk.id DESC
            LIMIT 1
            """,
            (like_pattern,),
        )
        if row:
            return row

        row = db.fetch_one(
            """
            SELECT NULL AS tai_xe_id, x.doi_xe_id, dx.chi_nhanh_id, cn.cong_ty_id
            FROM nguoi_la nl
            LEFT JOIN xe x ON nl.xe_id = x.id
            LEFT JOIN doi_xe dx ON x.doi_xe_id = dx.id
            LEFT JOIN chi_nhanh cn ON dx.chi_nhanh_id = cn.id
            WHERE nl.duong_dan_anh LIKE %s
            ORDER BY nl.id DESC
            LIMIT 1
            """,
            (like_pattern,),
        )
        return row
    except Exception:
        return None


def lay_danh_sach_push_token(vai_tro="quan_ly", vai_tro_list=None, doi_xe_id=None):
    """
    C2: Lay danh sach Expo Push Token theo dung pham vi to chuc & trang thai tai khoan.
    - Chi gui cho tai khoan ton tai va dang 'hoat_dong' (bo nhanh tk.id IS NULL).
    - Khi thieu doi_xe_id (khong xac dinh pham vi) -> chi gui cho admin_he_thong, KHONG phat cheo cong ty.
    """
    try:
        _ensure_push_token_table()
        roles = list(vai_tro_list) if vai_tro_list else [vai_tro]
        placeholders = ", ".join(["%s"] * len(roles))
        params = list(roles)

        if doi_xe_id is not None:
            sql = f"""
            SELECT DISTINCT tb.expo_push_token
            FROM thiet_bi_thong_bao tb
            INNER JOIN tai_khoan tk ON tb.tai_khoan_id = tk.id
            LEFT JOIN doi_xe dx ON dx.id = %s
            LEFT JOIN chi_nhanh cn ON dx.chi_nhanh_id = cn.id
            WHERE tk.trang_thai = 'hoat_dong'
              AND tk.vai_tro IN ({placeholders})
              AND (
                tk.vai_tro = 'admin_he_thong'
                OR tk.doi_xe_id = %s
                OR (tk.doi_xe_id IS NULL AND dx.chi_nhanh_id IS NOT NULL AND tk.chi_nhanh_id = dx.chi_nhanh_id)
                OR (tk.doi_xe_id IS NULL AND tk.chi_nhanh_id IS NULL AND cn.cong_ty_id IS NOT NULL AND tk.cong_ty_id = cn.cong_ty_id)
              )
            """
            rows = db.fetch_all(sql, tuple([int(doi_xe_id)] + params + [int(doi_xe_id)]))
        else:
            sql = f"""
            SELECT DISTINCT tb.expo_push_token
            FROM thiet_bi_thong_bao tb
            INNER JOIN tai_khoan tk ON tb.tai_khoan_id = tk.id
            WHERE tk.trang_thai = 'hoat_dong'
              AND tk.vai_tro = 'admin_he_thong'
              AND tk.vai_tro IN ({placeholders})
            """
            rows = db.fetch_all(sql, tuple(params))

        return [r["expo_push_token"] for r in rows if r.get("expo_push_token")]
    except Exception as e:
        print("Lay danh sach push token error:", e)
        return []


# P0-1: KIEM TRA TRUNG LICH CHAY (CHONG PHAN CONG CHONG LAN XE / TAI XE)

def kiem_tra_trung_lich_chay(
    tai_xe_id,
    xe_id,
    gio_bat_dau,
    gio_ket_thuc=None,
    bo_qua_lich_id=None,
):
    try:
        sql = """
        SELECT id
        FROM lich_chay
        WHERE trang_thai IN ('sap_chay', 'dang_chay', 'tam_ngung')
        AND (tai_xe_id = %s OR xe_id = %s)
        AND gio_bat_dau < COALESCE(%s::timestamp, %s::timestamp + INTERVAL '4 hours')
        AND COALESCE(gio_ket_thuc, gio_bat_dau + INTERVAL '4 hours') > %s::timestamp
        """
        params = [tai_xe_id, xe_id, gio_ket_thuc, gio_bat_dau, gio_bat_dau]

        if bo_qua_lich_id is not None:
            sql += " AND id != %s"
            params.append(bo_qua_lich_id)

        sql += " LIMIT 1"
        row = db.fetch_one(sql, tuple(params))
        return row is not None
    except Exception as e:
        print("Kiem tra trung lich chay error:", e)
        return False


# P0-2: VONG DOI SU KIEN CANH BAO (UUID IDEMPOTENCY)

TRANG_THAI_CANH_BAO_HOP_LE = {
    "MOI",
    "DA_TIEP_NHAN",
    "DANG_XU_LY",
    "DA_DONG",
    "CANH_BAO_SAI",
}


def _ensure_alert_event_table():
    db.execute(
        """
        CREATE TABLE IF NOT EXISTS su_kien_canh_bao (
            id SERIAL PRIMARY KEY,
            event_id VARCHAR(64) UNIQUE NOT NULL,
            tai_xe_id INT NULL REFERENCES tai_xe(id) ON DELETE SET NULL,
            xe_id INT NULL REFERENCES xe(id) ON DELETE SET NULL,
            phien_id INT NULL REFERENCES phien_lai_xe(id) ON DELETE SET NULL,
            nguon VARCHAR(30) DEFAULT 'vehicle_camera',
            loai_canh_bao VARCHAR(50) NOT NULL,
            muc_do VARCHAR(20) DEFAULT 'CAO',
            noi_dung TEXT,
            duong_dan_anh VARCHAR(255) NULL,
            risk_score INT DEFAULT 0,
            trang_thai VARCHAR(30) DEFAULT 'MOI'
                CHECK (trang_thai IN ('MOI', 'DA_TIEP_NHAN', 'DANG_XU_LY', 'DA_DONG', 'CANH_BAO_SAI')),
            nguoi_xu_ly_id INT NULL REFERENCES tai_khoan(id) ON DELETE SET NULL,
            ghi_chu_xu_ly TEXT NULL,
            thoi_gian_xay_ra TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            thoi_gian_xu_ly TIMESTAMP NULL
        )
        """
    )


from core.ops_rules import (
    ALERT_ALLOWED_TRANSITIONS,
    kiem_tra_chuyen_trang_thai_canh_bao,
    phan_loai_suc_khoe_thiet_bi,
)


_alert_table_ready = False
_device_table_ready = False


def _resolve_doi_xe_id(xe_id=None, tai_xe_id=None):
    """Suy ra doi_xe_id tu xe hoac tai_xe de du lieu V3 khong bi NULL doi_xe_id."""
    try:
        if xe_id is not None:
            row = db.fetch_one("SELECT doi_xe_id FROM xe WHERE id = %s LIMIT 1", (int(xe_id),))
            if row and row.get("doi_xe_id") is not None:
                return int(row["doi_xe_id"])
        if tai_xe_id is not None:
            row = db.fetch_one("SELECT doi_xe_id FROM tai_xe WHERE id = %s LIMIT 1", (int(tai_xe_id),))
            if row and row.get("doi_xe_id") is not None:
                return int(row["doi_xe_id"])
    except Exception:
        pass
    return None


def tao_su_kien_canh_bao(
    event_id,
    loai_canh_bao,
    noi_dung,
    tai_xe_id=None,
    xe_id=None,
    phien_id=None,
    nguon="vehicle_camera",
    muc_do="CAO",
    duong_dan_anh=None,
    risk_score=0,
    device_id=None,
    occurred_at=None,
    payload_version="1.0",
    doi_xe_id=None,
    chuyen_thuc_te_id=None,
):
    global _alert_table_ready
    try:
        if not _alert_table_ready:
            _ensure_alert_event_table()
            db.execute("ALTER TABLE su_kien_canh_bao ADD COLUMN IF NOT EXISTS device_id VARCHAR(100) NULL")
            db.execute("ALTER TABLE su_kien_canh_bao ADD COLUMN IF NOT EXISTS occurred_at TIMESTAMP WITH TIME ZONE NULL")
            db.execute("ALTER TABLE su_kien_canh_bao ADD COLUMN IF NOT EXISTS payload_version VARCHAR(16) DEFAULT '1.0'")
            db.execute("ALTER TABLE su_kien_canh_bao ADD COLUMN IF NOT EXISTS doi_xe_id INT NULL")
            db.execute("ALTER TABLE su_kien_canh_bao ADD COLUMN IF NOT EXISTS chuyen_thuc_te_id INT NULL")
            _alert_table_ready = True

        resolved_doi_xe_id = doi_xe_id if doi_xe_id is not None else _resolve_doi_xe_id(xe_id=xe_id, tai_xe_id=tai_xe_id)
        resolved_trip_id = chuyen_thuc_te_id
        if resolved_trip_id is None and (xe_id is not None or tai_xe_id is not None):
            try:
                trip_row = db.fetch_one(
                    """
                    SELECT id, doi_xe_id FROM chuyen_thuc_te
                    WHERE trang_thai = 'DANG_CHAY'
                      AND ((%s IS NOT NULL AND xe_id = %s) OR (%s IS NOT NULL AND tai_xe_id = %s))
                    ORDER BY id DESC LIMIT 1
                    """,
                    (xe_id, xe_id, tai_xe_id, tai_xe_id),
                )
                if trip_row:
                    resolved_trip_id = trip_row.get("id")
                    if resolved_doi_xe_id is None and trip_row.get("doi_xe_id") is not None:
                        resolved_doi_xe_id = int(trip_row["doi_xe_id"])
            except Exception:
                pass

        res = db.execute(
            """
            INSERT INTO su_kien_canh_bao
            (
                event_id, payload_version, device_id, tai_xe_id, xe_id, phien_id,
                doi_xe_id, chuyen_thuc_te_id,
                nguon, loai_canh_bao, muc_do, noi_dung,
                duong_dan_anh, risk_score, occurred_at, trang_thai
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 'MOI')
            ON CONFLICT (event_id) DO NOTHING
            RETURNING id
            """,
            (
                event_id,
                payload_version,
                device_id,
                tai_xe_id,
                xe_id,
                phien_id,
                resolved_doi_xe_id,
                resolved_trip_id,
                nguon,
                loai_canh_bao,
                muc_do,
                noi_dung,
                duong_dan_anh,
                risk_score,
                occurred_at,
            ),
        )
        return res.lastrowid
    except Exception as e:
        print("Tao su kien canh bao error:", e)
        return None


def lay_pham_vi_tu_doi_xe(doi_xe_id):
    """H1: Tra pham vi 3 cap (doi_xe_id, chi_nhanh_id, cong_ty_id) tu doi_xe_id."""
    if doi_xe_id is None:
        return {"doi_xe_id": None, "chi_nhanh_id": None, "cong_ty_id": None}
    try:
        row = db.fetch_one(
            """
            SELECT dx.id AS doi_xe_id, dx.chi_nhanh_id, cn.cong_ty_id
            FROM doi_xe dx
            LEFT JOIN chi_nhanh cn ON dx.chi_nhanh_id = cn.id
            WHERE dx.id = %s
            LIMIT 1
            """,
            (int(doi_xe_id),),
        )
        if row:
            return {
                "doi_xe_id": row.get("doi_xe_id"),
                "chi_nhanh_id": row.get("chi_nhanh_id"),
                "cong_ty_id": row.get("cong_ty_id"),
            }
    except Exception:
        pass
    return {"doi_xe_id": int(doi_xe_id), "chi_nhanh_id": None, "cong_ty_id": None}


def luu_su_kien_canh_bao_chi_tiet(
    event_id,
    loai_canh_bao,
    noi_dung,
    tai_xe_id=None,
    xe_id=None,
    phien_id=None,
    nguon="vehicle_camera",
    muc_do="CAO",
    duong_dan_anh=None,
    risk_score=0,
    device_id=None,
    occurred_at=None,
    payload_version="1.0",
    doi_xe_id=None,
    chuyen_thuc_te_id=None,
):
    """
    C1 & H1: Phan biet ro ket qua ghi su kien va tra kem pham vi to chuc 3 cap:
    - created: da commit ban ghi moi
    - duplicate_same_owner: trung event_id cung chu so huu (tai_xe_id hoac xe_id+device_id)
    - duplicate_other_owner: trung event_id nhung thuoc chu so huu khac
    - error: loi DB (giu lai tren outbox de thu lai)
    """
    global _alert_table_ready
    try:
        if not _alert_table_ready:
            _ensure_alert_event_table()
            db.execute("ALTER TABLE su_kien_canh_bao ADD COLUMN IF NOT EXISTS device_id VARCHAR(100) NULL")
            db.execute("ALTER TABLE su_kien_canh_bao ADD COLUMN IF NOT EXISTS occurred_at TIMESTAMP WITH TIME ZONE NULL")
            db.execute("ALTER TABLE su_kien_canh_bao ADD COLUMN IF NOT EXISTS payload_version VARCHAR(16) DEFAULT '1.0'")
            db.execute("ALTER TABLE su_kien_canh_bao ADD COLUMN IF NOT EXISTS doi_xe_id INT NULL")
            db.execute("ALTER TABLE su_kien_canh_bao ADD COLUMN IF NOT EXISTS chuyen_thuc_te_id INT NULL")
            _alert_table_ready = True

        resolved_doi_xe_id = doi_xe_id if doi_xe_id is not None else _resolve_doi_xe_id(xe_id=xe_id, tai_xe_id=tai_xe_id)
        resolved_trip_id = chuyen_thuc_te_id
        if resolved_trip_id is None and (xe_id is not None or tai_xe_id is not None):
            try:
                trip_row = db.fetch_one(
                    """
                    SELECT id, doi_xe_id FROM chuyen_thuc_te
                    WHERE trang_thai = 'DANG_CHAY'
                      AND ((%s IS NOT NULL AND xe_id = %s) OR (%s IS NOT NULL AND tai_xe_id = %s))
                    ORDER BY id DESC LIMIT 1
                    """,
                    (xe_id, xe_id, tai_xe_id, tai_xe_id),
                )
                if trip_row:
                    resolved_trip_id = trip_row.get("id")
                    if resolved_doi_xe_id is None and trip_row.get("doi_xe_id") is not None:
                        resolved_doi_xe_id = int(trip_row["doi_xe_id"])
            except Exception:
                pass

        res = db.execute(
            """
            INSERT INTO su_kien_canh_bao
            (
                event_id, payload_version, device_id, tai_xe_id, xe_id, phien_id,
                doi_xe_id, chuyen_thuc_te_id,
                nguon, loai_canh_bao, muc_do, noi_dung,
                duong_dan_anh, risk_score, occurred_at, trang_thai
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 'MOI')
            ON CONFLICT (event_id) DO NOTHING
            RETURNING id
            """,
            (
                event_id,
                payload_version,
                device_id,
                tai_xe_id,
                xe_id,
                phien_id,
                resolved_doi_xe_id,
                resolved_trip_id,
                nguon,
                loai_canh_bao,
                muc_do,
                noi_dung,
                duong_dan_anh,
                risk_score,
                occurred_at,
            ),
        )
        if res.lastrowid:
            scope_3 = lay_pham_vi_tu_doi_xe(resolved_doi_xe_id)
            return {
                "status": "created",
                "id": res.lastrowid,
                "doi_xe_id": scope_3.get("doi_xe_id"),
                "chi_nhanh_id": scope_3.get("chi_nhanh_id"),
                "cong_ty_id": scope_3.get("cong_ty_id"),
            }

        existing = db.fetch_one(
            "SELECT id, tai_xe_id, xe_id, device_id, doi_xe_id FROM su_kien_canh_bao WHERE event_id = %s LIMIT 1",
            (event_id,),
        )
        if not existing:
            return {"status": "error", "id": None, "doi_xe_id": None, "chi_nhanh_id": None, "cong_ty_id": None}

        existing_tx = existing.get("tai_xe_id")
        same_owner = False
        if tai_xe_id is not None:
            same_owner = existing_tx is not None and int(existing_tx) == int(tai_xe_id)
        else:
            # Canh bao chua nhan dien tai xe (vd NGUOI_LA): doi chieu xe_id va device_id
            ex_xe = existing.get("xe_id")
            ex_dev = existing.get("device_id")
            xe_match = xe_id is not None and ex_xe is not None and int(ex_xe) == int(xe_id)
            dev_match = bool(device_id) and bool(ex_dev) and str(ex_dev) == str(device_id)
            if xe_id is not None and device_id:
                same_owner = xe_match and dev_match
            else:
                same_owner = xe_match or dev_match

        if same_owner:
            scope_3 = lay_pham_vi_tu_doi_xe(existing.get("doi_xe_id"))
            return {
                "status": "duplicate_same_owner",
                "id": existing.get("id"),
                "doi_xe_id": scope_3.get("doi_xe_id"),
                "chi_nhanh_id": scope_3.get("chi_nhanh_id"),
                "cong_ty_id": scope_3.get("cong_ty_id"),
            }
        return {"status": "duplicate_other_owner", "id": None, "doi_xe_id": None, "chi_nhanh_id": None, "cong_ty_id": None}
    except Exception as e:
        print("Luu su kien canh bao chi tiet error:", e)
        return {"status": "error", "id": None, "doi_xe_id": None, "chi_nhanh_id": None, "cong_ty_id": None}


def lay_danh_sach_su_kien_canh_bao(trang_thai=None, limit=50, scope=None):
    try:
        _ensure_alert_event_table()
        scope_sql, scope_params = _build_org_scope_clause(
            scope,
            doi_xe_col="COALESCE(sk.doi_xe_id, tx.doi_xe_id)",
        )
        sql = f"""
        SELECT
            sk.*,
            tx.ho_ten,
            x.bien_so,
            tk.ten_dang_nhap AS nguoi_xu_ly
        FROM su_kien_canh_bao sk
        LEFT JOIN tai_xe tx ON sk.tai_xe_id = tx.id
        LEFT JOIN xe x ON sk.xe_id = x.id
        LEFT JOIN tai_khoan tk ON sk.nguoi_xu_ly_id = tk.id
        WHERE ({scope_sql})
        """
        params = list(scope_params)
        if trang_thai and trang_thai in TRANG_THAI_CANH_BAO_HOP_LE:
            sql += " AND sk.trang_thai = %s"
            params.append(trang_thai)

        sql += " ORDER BY sk.id DESC LIMIT %s"
        params.append(int(limit))
        return db.fetch_all(sql, tuple(params))
    except Exception as e:
        print("Lay danh sach su kien canh bao error:", e)
        return []


def cap_nhat_trang_thai_su_kien_canh_bao(
    canh_bao_id,
    trang_thai,
    nguoi_xu_ly_id,
    ghi_chu_xu_ly=None,
    expected_status=None,
    scope=None,
):
    try:
        if trang_thai not in TRANG_THAI_CANH_BAO_HOP_LE:
            return False
        _ensure_alert_event_table()
        scope_sql, scope_params = _build_org_scope_clause(
            scope,
            doi_xe_col="COALESCE(sk.doi_xe_id, tx.doi_xe_id)",
        )
        hien_tai = db.fetch_one(
            f"""
            SELECT sk.id, sk.trang_thai
            FROM su_kien_canh_bao sk
            LEFT JOIN tai_xe tx ON sk.tai_xe_id = tx.id
            WHERE sk.id = %s AND ({scope_sql})
            LIMIT 1
            """,
            tuple([canh_bao_id] + scope_params),
        )
        if not hien_tai:
            return False

        current_status = hien_tai.get("trang_thai")
        if expected_status and current_status != expected_status:
            return False
        if not kiem_tra_chuyen_trang_thai_canh_bao(current_status, trang_thai):
            return False

        upd_scope_sql, upd_scope_params = _build_org_scope_clause(
            scope,
            doi_xe_col="COALESCE(sk.doi_xe_id, (SELECT tx2.doi_xe_id FROM tai_xe tx2 WHERE tx2.id = sk.tai_xe_id))",
        )
        res = db.execute(
            f"""
            UPDATE su_kien_canh_bao sk
            SET
                trang_thai = %s,
                nguoi_xu_ly_id = %s,
                ghi_chu_xu_ly = COALESCE(%s, ghi_chu_xu_ly),
                thoi_gian_xu_ly = NOW()
            WHERE sk.id = %s
              AND sk.trang_thai = %s
              AND ({upd_scope_sql})
            RETURNING sk.id
            """,
            tuple([trang_thai, nguoi_xu_ly_id, ghi_chu_xu_ly, canh_bao_id, current_status] + upd_scope_params),
        )
        if not res.lastrowid:
            return False

        ghi_lich_su_thao_tac(
            nguoi_thuc_hien_id=nguoi_xu_ly_id,
            vai_tro="quan_ly",
            hanh_dong=f"XU_LY_CANH_BAO_{trang_thai}",
            bang_du_lieu="su_kien_canh_bao",
            doi_tuong_id=canh_bao_id,
            ghi_chu=ghi_chu_xu_ly or f"Chuyển trạng thái {current_status} -> {trang_thai}",
        )
        return True
    except Exception as e:
        print("Cap nhat canh bao error:", e)
        return False


# P0-3 + P0+ REV-13: QUAN LY THIET BI CAMERA & HEARTBEAT (3 MUC HEALTH)

def _ensure_device_table():
    db.execute(
        """
        CREATE TABLE IF NOT EXISTS thiet_bi_camera (
            id SERIAL PRIMARY KEY,
            device_id VARCHAR(100) UNIQUE NOT NULL,
            xe_id INT NULL REFERENCES xe(id) ON DELETE SET NULL,
            ten_thiet_bi VARCHAR(150),
            nguon_camera VARCHAR(255),
            fps DOUBLE PRECISION DEFAULT 0,
            camera_ok BOOLEAN DEFAULT TRUE,
            trang_thai_hoat_dong VARCHAR(50) DEFAULT 'DANG_CHAY',
            active_driver_id INT NULL REFERENCES tai_xe(id) ON DELETE SET NULL,
            active_phien_id INT NULL REFERENCES phien_lai_xe(id) ON DELETE SET NULL,
            outbox_pending INT DEFAULT 0,
            dead_letter_count INT DEFAULT 0,
            lan_cuoi_ket_noi TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
        """
    )
    db.execute("ALTER TABLE thiet_bi_camera ADD COLUMN IF NOT EXISTS active_driver_id INT NULL")
    db.execute("ALTER TABLE thiet_bi_camera ADD COLUMN IF NOT EXISTS active_phien_id INT NULL")
    db.execute("ALTER TABLE thiet_bi_camera ADD COLUMN IF NOT EXISTS outbox_pending INT DEFAULT 0")
    db.execute("ALTER TABLE thiet_bi_camera ADD COLUMN IF NOT EXISTS dead_letter_count INT DEFAULT 0")


def cap_nhat_heartbeat_thiet_bi(
    device_id,
    xe_id=None,
    ten_thiet_bi=None,
    nguon_camera="0",
    fps=0.0,
    camera_ok=True,
    trang_thai_hoat_dong="DANG_CHAY",
    active_driver_id=None,
    active_phien_id=None,
    outbox_pending=0,
    dead_letter_count=0,
    doi_xe_id=None,
):
    global _device_table_ready
    try:
        if not _device_table_ready:
            _ensure_device_table()
            db.execute("ALTER TABLE thiet_bi_camera ADD COLUMN IF NOT EXISTS doi_xe_id INT NULL")
            _device_table_ready = True

        resolved_doi_xe_id = doi_xe_id if doi_xe_id is not None else _resolve_doi_xe_id(xe_id=xe_id, tai_xe_id=active_driver_id)
        db.execute(
            """
            INSERT INTO thiet_bi_camera
            (
                device_id, xe_id, doi_xe_id, ten_thiet_bi, nguon_camera,
                fps, camera_ok, trang_thai_hoat_dong,
                active_driver_id, active_phien_id,
                outbox_pending, dead_letter_count, lan_cuoi_ket_noi
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, NOW())
            ON CONFLICT (device_id)
            DO UPDATE SET
                xe_id = EXCLUDED.xe_id,
                doi_xe_id = COALESCE(EXCLUDED.doi_xe_id, thiet_bi_camera.doi_xe_id),
                ten_thiet_bi = COALESCE(EXCLUDED.ten_thiet_bi, thiet_bi_camera.ten_thiet_bi),
                nguon_camera = EXCLUDED.nguon_camera,
                fps = EXCLUDED.fps,
                camera_ok = EXCLUDED.camera_ok,
                trang_thai_hoat_dong = EXCLUDED.trang_thai_hoat_dong,
                active_driver_id = EXCLUDED.active_driver_id,
                active_phien_id = EXCLUDED.active_phien_id,
                outbox_pending = EXCLUDED.outbox_pending,
                dead_letter_count = EXCLUDED.dead_letter_count,
                lan_cuoi_ket_noi = NOW()
            """,
            (
                device_id,
                xe_id,
                resolved_doi_xe_id,
                ten_thiet_bi or device_id,
                str(nguon_camera),
                float(fps or 0.0),
                bool(camera_ok),
                trang_thai_hoat_dong,
                active_driver_id,
                active_phien_id,
                int(outbox_pending or 0),
                int(dead_letter_count or 0),
            ),
        )
        return True
    except Exception as e:
        print("Cap nhat heartbeat error:", e)
        return False


def lay_danh_sach_thiet_bi_camera(online_timeout_seconds=60, scope=None):
    try:
        _ensure_device_table()
        where_sql, params = _build_org_scope_clause(scope, doi_xe_col="COALESCE(tb.doi_xe_id, x.doi_xe_id)")
        rows = db.fetch_all(
            f"""
            SELECT
                tb.id, tb.device_id, tb.xe_id, tb.ten_thiet_bi, tb.nguon_camera,
                tb.fps, tb.camera_ok, tb.trang_thai_hoat_dong,
                tb.active_driver_id, tb.active_phien_id,
                tb.outbox_pending, tb.dead_letter_count, tb.lan_cuoi_ket_noi,
                x.bien_so,
                tx.ho_ten,
                EXTRACT(EPOCH FROM (NOW() - tb.lan_cuoi_ket_noi)) AS seconds_since_seen
            FROM thiet_bi_camera tb
            LEFT JOIN xe x ON tb.xe_id = x.id
            LEFT JOIN tai_xe tx ON tb.active_driver_id = tx.id
            WHERE ({where_sql})
            ORDER BY tb.lan_cuoi_ket_noi DESC
            """,
            tuple(params),
        )
        for row in rows:
            secs = float(row.get("seconds_since_seen") or 9999)
            health = phan_loai_suc_khoe_thiet_bi(
                seconds_since_seen=secs,
                camera_ok=row.get("camera_ok", True),
                fps=row.get("fps", 0.0),
                outbox_pending=row.get("outbox_pending", 0),
                dead_letter_count=row.get("dead_letter_count", 0),
                online_timeout_seconds=online_timeout_seconds,
            )
            row["health_status"] = health
            row["online"] = health != "OFFLINE"
            row["seconds_since_seen"] = int(max(0, secs))
        return rows
    except Exception as e:
        print("Lay danh sach thiet bi error:", e)
        return []


def kiem_tra_quyen_xem_anh_snapshot(filename, tai_xe_id):
    """P0+ REV-07: Kiem tra tai xe co so huu anh snapshot hay khong."""
    if not filename or not tai_xe_id:
        return False
    pattern = f"%{filename}"
    try:
        row1 = db.fetch_one(
            "SELECT id FROM anh_canh_bao WHERE tai_xe_id=%s AND duong_dan_anh LIKE %s LIMIT 1",
            (tai_xe_id, pattern),
        )
        if row1:
            return True
        row2 = db.fetch_one(
            "SELECT id FROM su_kien_canh_bao WHERE tai_xe_id=%s AND duong_dan_anh LIKE %s LIMIT 1",
            (tai_xe_id, pattern),
        )
        return row2 is not None
    except Exception:
        return False


# P0-5: KIEM TRA TAI KHOAN CON HOAT DONG (THU HOI JWT/SESSION KHI KHOA)

def kiem_tra_tai_khoan_hoat_dong(tai_khoan_id):
    try:
        row = db.fetch_one(
            "SELECT trang_thai FROM tai_khoan WHERE id=%s LIMIT 1",
            (tai_khoan_id,),
        )
        if not row:
            return False
        return row.get("trang_thai") != "khoa"
    except Exception:
        # Neu DB tam loi mang khong khoa nham user dang hop le
        return True
