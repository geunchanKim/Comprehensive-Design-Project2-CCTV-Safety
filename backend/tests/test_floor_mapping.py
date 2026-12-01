import os
from uuid import uuid4
from types import SimpleNamespace

os.environ.setdefault("DATABASE_URL", "sqlite:///./test_cctv.db")

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient

from backend.database import Base, SessionLocal, engine
from backend.main import app
from backend.models import Camera
from backend.floor_mapping import camera_floor_mapping

client = TestClient(app)


def setup_module():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)


@pytest.fixture
def scene():
    key = dict(session_id="floor-" + uuid4().hex, calibration_profile="basic", algorithm="baseline")
    config = {"map": {"coordinate_frame_id": "floor-world", "bounds": {
        "x_min": -1.5, "x_max": 4.5, "y_min": -4, "y_max": 3}},
        "zones": {"coordinate_frame_id": "floor-world", "zones": []}}
    assert client.put("/dashboard/configuration", params=key, json=config).status_code == 201
    for camera_id in ("cam1", "cam2"):
        register(key, camera_id)
    return key, config


def register(key, camera_id="cam1", **changes):
    body = {"session_id": key["session_id"], "calibration_profile": key["calibration_profile"],
            "method": "unity-gt", "image_size": [1920, 1080],
            "K": [[1000, 0, 960], [0, 1100, 540], [0, 0, 1]],
            "dist": [0.1, -0.02, 0.001, 0.002, 0], "rvec": [0.2, -0.1, 0.3],
            "tvec": [0, 0, 5], "reproj_error_px": 0, **changes}
    response = client.put(f"/cameras/{camera_id}/calibration", json=body)
    assert response.status_code == 200, response.text
    return body


def test_mapping_matches_pinhole_projection_and_round_trip(scene):
    key, config = scene
    response = client.get("/dashboard/floor-mapping", params=key)
    assert response.status_code == 200, response.text
    assert response.headers["cache-control"] == "no-store"
    data = response.json()
    assert data["coordinate_frame_id"] == config["map"]["coordinate_frame_id"]
    assert data["map_bounds"] == config["map"]["bounds"]
    assert data["image_size"] == [1920, 1080]
    assert data["check_points"] == [] and data["distortion_corrected"] is False
    assert set(data["cameras"]) == {"cam1", "cam2"}
    points = np.array([[0., 0., 0.], [1., -2., 0.], [3., 1., 0.]])
    body = register(key)
    expected, _ = cv2.projectPoints(points, np.array(body["rvec"]), np.array(body["tvec"], dtype=float),
                                    np.array(body["K"], dtype=float), np.zeros(5))
    for camera_id, mapping in data["cameras"].items():
        assert mapping["image"] == f"{camera_id}.jpg"
        forward = np.array(mapping["floor_to_image"])
        inverse = np.array(mapping["image_to_floor"])
        pixels = (forward @ np.column_stack((points[:, :2], np.ones(3))).T).T
        assert (pixels[:, 2] > 0).all()
        pixels /= pixels[:, 2:]
        np.testing.assert_allclose(pixels[:, :2], expected.reshape(-1, 2))
        floor = (inverse @ pixels.T).T
        assert (floor[:, 2] > 0).all()
        np.testing.assert_allclose(floor[:, :2] / floor[:, 2:], points[:, :2], atol=1e-12)


def test_recalibration_is_read_without_cache_and_does_not_change_zones(scene):
    key, _ = scene
    before = client.get("/dashboard/floor-mapping", params=key).json()
    zones = client.get("/dashboard/zones", params=key)
    register(key, tvec=[1, 2, 6])
    after = client.get("/dashboard/floor-mapping", params=key).json()
    assert before["cameras"]["cam1"] != after["cameras"]["cam1"]
    assert before["cameras"]["cam2"] == after["cameras"]["cam2"]
    saved = client.get("/dashboard/zones", params=key)
    assert saved.json() == zones.json() and saved.headers["etag"] == zones.headers["etag"]


def test_condition_isolation_and_precise_profile(scene):
    key, config = scene
    for changes in ({"session_id": "missing"}, {"algorithm": "improved"}, {"calibration_profile": "precise"}):
        assert client.get("/dashboard/floor-mapping", params={**key, **changes}).status_code == 404
    precise = {**key, "calibration_profile": "precise"}
    assert client.put("/dashboard/configuration", params=precise, json=config).status_code == 201
    assert client.get("/dashboard/floor-mapping", params=precise).status_code == 404
    register(precise, tvec=[1, 2, 6])
    data = client.get("/dashboard/floor-mapping", params=precise).json()
    basic = client.get("/dashboard/floor-mapping", params=key).json()
    assert set(data["cameras"]) == {"cam1"}
    assert data["cameras"]["cam1"] != basic["cameras"]["cam1"]
    assert not data["distortion_corrected"]


@pytest.mark.parametrize("change", ["singular", "size"])
def test_invalid_calibration_returns_conflict(scene, change):
    key, _ = scene
    with SessionLocal() as db:
        camera = db.get(Camera, (key["session_id"], "cam1", "basic"))
        if change == "singular":
            camera.translation_vector = [0, 0, 0]
        else:
            camera.image_width = 1280
        db.commit()
    assert client.get("/dashboard/floor-mapping", params=key).status_code == 409


def test_nonfinite_calibration_is_rejected_without_database_write():
    # Infinity is invalid PostgreSQL JSON; exercise the numerical guard directly.
    camera = SimpleNamespace(id="cam1", intrinsic_matrix=np.eye(3).tolist(),
                             rotation_matrix=np.eye(3).tolist(),
                             translation_vector=[float("inf"), 0, 1])
    with pytest.raises(ValueError, match="camera cam1 has no valid invertible floor mapping"):
        camera_floor_mapping(camera)


def test_condition_validation_and_environment_defaults(scene, monkeypatch):
    key, _ = scene
    assert client.get("/dashboard/floor-mapping", params={"session_id": key["session_id"]}).status_code == 422
    assert client.get("/dashboard/floor-mapping", params={**key, "algorithm": "invalid"}).status_code == 422
    for name in ("SESSION_ID", "CALIBRATION_PROFILE", "ALGORITHM"):
        monkeypatch.delenv("DASHBOARD_" + name, raising=False)
    assert client.get("/dashboard/floor-mapping").status_code == 503
    for name, value in key.items():
        monkeypatch.setenv("DASHBOARD_" + name.upper(), value)
    assert client.get("/dashboard/floor-mapping").status_code == 200
