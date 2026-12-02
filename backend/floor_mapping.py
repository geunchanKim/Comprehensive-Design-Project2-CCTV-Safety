"""Pinhole homographies between image pixels and the world Z=0 plane."""
from typing import Literal

import numpy as np
from pydantic import Field

try:
    from .dashboard import ContractModel, MapBounds
except ImportError:
    from dashboard import ContractModel, MapBounds


Matrix3 = tuple[tuple[float, float, float], tuple[float, float, float], tuple[float, float, float]]


class CameraFloorMapping(ContractModel):
    image: str
    image_to_floor: Matrix3
    floor_to_image: Matrix3


class FloorMapping(ContractModel):
    coordinate_frame_id: str
    calibration: str
    image_size: tuple[int, int]
    map_bounds: MapBounds
    cameras: dict[str, CameraFloorMapping]
    check_points: list[dict] = Field(default_factory=list)
    distortion_corrected: Literal[False] = False


def camera_floor_mapping(camera):
    """Keep physical scale/sign: homogeneous w is camera depth (or its inverse)."""
    try:
        k = np.asarray(camera.intrinsic_matrix, dtype=float).reshape(3, 3)
        rotation = np.asarray(camera.rotation_matrix, dtype=float).reshape(3, 3)
        translation = np.asarray(camera.translation_vector, dtype=float).reshape(3)
        if not all(np.isfinite(value).all() for value in (k, rotation, translation)):
            raise ValueError("non-finite calibration")
        forward = k @ np.column_stack((rotation[:, :2], translation))
        if not np.isfinite(forward).all():
            raise ValueError("non-finite homography")
        inverse = np.linalg.inv(forward)
        if not np.isfinite(inverse).all():
            raise ValueError("non-finite inverse homography")
    except (ValueError, TypeError, np.linalg.LinAlgError) as exc:
        raise ValueError(f"camera {camera.id} has no valid invertible floor mapping") from exc
    return CameraFloorMapping(image=f"{camera.id}.jpg", image_to_floor=inverse.tolist(),
                              floor_to_image=forward.tolist())
