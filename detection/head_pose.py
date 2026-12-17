import cv2
import numpy as np

# Mo hinh khuon mat 3D chuan (don vi mm, he toa do OpenCV: +X phai, +Y xuong, +Z tien vao camera)
# Tuong ung 6 landmark MediaPipe: [1 (mui), 199 (cam), 33 (duoi mat trai), 263 (duoi mat phai), 61 (khoe mieng trai), 291 (khoe mieng phai)]
_LANDMARK_IDS = (1, 199, 33, 263, 61, 291)
_MODEL_POINTS_3D = np.array(
    [
        (0.0, 0.0, 0.0),          # 1: Nose tip
        (0.0, 63.6, -12.5),       # 199: Chin
        (-43.3, -32.7, -26.0),    # 33: Left eye outer corner
        (43.3, -32.7, -26.0),     # 263: Right eye outer corner
        (-28.9, 28.9, -24.1),     # 61: Left mouth corner
        (28.9, 28.9, -24.1),      # 291: Right mouth corner
    ],
    dtype=np.float64,
)


def get_head_pose(face_landmarks, w, h):
    pitch, yaw, _, _ = get_head_pose_angles(face_landmarks, w, h)
    return pitch, yaw


def get_head_pose_angles(face_landmarks, w, h):
    """Return model pitch/yaw followed by pitch/yaw relative to the lens."""
    try:
        face_2d = np.array(
            [
                [face_landmarks.landmark[idx].x * w, face_landmarks.landmark[idx].y * h]
                for idx in _LANDMARK_IDS
            ],
            dtype=np.float64,
        )

        focal_length = float(w)
        cam_matrix = np.array(
            [[focal_length, 0.0, w / 2.0], [0.0, focal_length, h / 2.0], [0.0, 0.0, 1.0]],
            dtype=np.float64,
        )
        dist_matrix = np.zeros((4, 1), dtype=np.float64)

        success, rot_vec, trans_vec = cv2.solvePnP(
            _MODEL_POINTS_3D,
            face_2d,
            cam_matrix,
            dist_matrix,
            flags=cv2.SOLVEPNP_ITERATIVE,
        )
        if not success or not np.isfinite(trans_vec).all() or trans_vec[2, 0] <= 0:
            return (0.0, 0.0, 0.0, 0.0)

        rmat, _ = cv2.Rodrigues(rot_vec)
        angles, _, _, _, _, _ = cv2.RQDecomp3x3(rmat)

        # Trong he toa do +Y xuong: cui dau xuong lam rmat xoay am quanh truc X -> dao dau de pitch > 0 la cui dau
        pitch = round(float(-angles[0]), 2)
        yaw = round(float(angles[1]), 2)
        # The face model's +Z axis points into the head. When the driver
        # faces the lens, that axis aligns with the lens-to-face ray.
        face_x, face_y, face_z = rmat[:, 2]
        ray_x, ray_y, ray_z = trans_vec[:, 0]
        camera_pitch = np.degrees(
            np.arctan2(face_y, np.hypot(face_x, face_z))
            - np.arctan2(ray_y, np.hypot(ray_x, ray_z))
        )
        camera_yaw = np.degrees(
            np.arctan2(face_x * ray_z - face_z * ray_x, face_x * ray_x + face_z * ray_z)
        )
        return (pitch, yaw, round(float(camera_pitch), 2), round(float(camera_yaw), 2))
    except Exception as e:
        print("Loi head pose:", e)
        return (0.0, 0.0, 0.0, 0.0)
