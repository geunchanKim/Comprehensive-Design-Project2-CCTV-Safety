"""
시연 영상용 재생: 11/25 녹화 한 장면을 새 세션으로 데모 서버에 원래 속도로 다시 보낸다

하는 일 (장면 하나당)
  1. 새 세션 이름 정하기: <장소>-1125-<장면>-<시도>-v<N> 중 서버에 아직 없는 첫 번호
  2. 그 장면 캘리브레이션(basic·precise)과 화면 지도 등록 (--zones 를 주면 위험구역도)
  3. edge/realtime.py 로 녹화 폴더를 녹화 때 시각대로 재생하며 전송 (보호구 v2)
     박스를 그린 카메라 영상도 이 노트북 8081 포트로 내보낸다 (주소는 실행하면 출력, edge/video_stream.py)
  4. 화면(성윤)에 넣을 VITE_* 값과 전송 요약 출력

사용 예 (ai 폴더에서):
    python tools/demo_replay.py s25/t3                      # DIY실 s25 t3
    python tools/demo_replay.py s40/t1 --place corridor     # 복도
    python tools/demo_replay.py s25/t3 --prepare-only       # 세션 등록만 (화면을 먼저 열어 두고 싶을 때)
    python tools/demo_replay.py s25/t3 --session classroom-1125-s25-t3-v3 --skip-prepare   # 등록한 세션으로 재생만
    python tools/demo_replay.py s20/t2 --zones tools/demo_zones/classroom-s20-t2.json   # 위험구역 포함
    python tools/demo_replay.py s25/t3 --video-host 192.168.0.10     # 관제 화면을 다른 노트북에서 열 때 (이 노트북 IP)
    python tools/demo_replay.py s25/t3 --relay-url https://cctv.example.com   # 중계 서버로도 영상 보내기 (전체 흐리게)

위험구역 파일은 docs/specs/risk-zones.md 형식이고, 좌표는 서버 바닥 좌표(m)다. coordinate_frame_id 는 <장소>-1125-xy.
중계 서버 토큰은 환경변수 VIDEO_UPLOAD_TOKEN 으로만 넣는다. 방법과 주의점은 ai/README.md 와 edge/video_push.py.
세션은 한 번만 쓸 수 있다. 다시 찍으려면 그냥 다시 실행하면 다음 번호(-v3, -v4 …)로 만든다.
"""

import argparse
import json
import subprocess
import sys
from pathlib import Path

import requests

AI = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(AI / "edge"))
from bundle import SESSION_RE  # noqa: E402
from video_push import add_relay_args, check_relay_args, read_upload_token  # noqa: E402

SERVER = "http://121.182.60.2:32132"
PPE_V2 = "runs/ppe_v2/weights/last.pt"
PLACES = {   # 장소: (녹화 폴더, 세션 앞부분, 기본 캘리브레이션, 지도 범위)
    "classroom": ("runs/real/classroom-1125", "classroom-1125", "calibration/output/calib-classroom-1125.json",
                  {"x_min": -1.5, "x_max": 4.5, "y_min": -4, "y_max": 3}),
    "corridor": ("runs/real/corridor-1125", "classroom-1125", "calibration/output/calib-corridor-1125.json",
                 {"x_min": -1, "x_max": 3, "y_min": -4, "y_max": 6}),
}
# cam1이 calib2 뒤에 돌아가서, s20 t1만 calib2로 찍혔다 (docs/shoot-results-1125.md 3번)
CALIB_OVERRIDE = {("classroom", "s20/t1"): "calibration/output/calib-classroom-1125-calib2.json"}


def scene_parts(scene: str) -> tuple[str, str]:
    s, t = scene.strip("/").split("/")
    if not (s.startswith("s") and t.startswith("t")):
        raise SystemExit(f"장면은 s25/t3 형식이에요: {scene}")
    return s, t


def calibration_for(place: str, scene: str, given: str | None) -> Path:
    path = AI / (given or CALIB_OVERRIDE.get((place, scene)) or PLACES[place][2])
    if not path.exists():
        raise SystemExit(f"캘리브레이션 파일이 없어요: {path}")
    return path


def session_unused(server: str, session: str) -> bool:
    if (AI / "runs" / "edge" / session).exists():
        return False
    params = {"session_id": session, "calibration_profile": "basic", "algorithm": "f-cd"}
    # 지도만 등록한 세션(--prepare-only)도 snapshot은 204라서, 지도 등록 여부를 zones로 따로 본다 (없으면 404)
    if requests.get(f"{server}/dashboard/zones", timeout=8, params=params).status_code != 404:
        return False
    return requests.get(f"{server}/dashboard/snapshot", timeout=8, params=params).status_code == 204


def next_session(server: str, prefix: str, scene: str) -> str:
    s, t = scene_parts(scene)
    for n in range(2, 100):
        session = f"{prefix}-{s}-{t}-v{n}"
        if session_unused(server, session):
            return session
    raise SystemExit("빈 세션 번호를 못 찾았어요")


def map_frame(place: str) -> str:
    return f"{place}-1125-xy"


def load_zones(path: str | None, frame: str) -> dict:
    """위험구역 파일을 읽는다. 없으면 빈 구역. 좌표계가 지도와 다르면 세션을 만들기 전에 멈춘다"""
    if not path:
        return {"coordinate_frame_id": frame, "zones": []}
    file = Path(path).expanduser()
    file = file if file.is_absolute() else AI / file
    if not file.exists():
        raise SystemExit(f"위험구역 파일이 없어요: {file}")
    zones = json.loads(file.read_text(encoding="utf-8"))
    if zones.get("coordinate_frame_id") != frame:
        raise SystemExit(f"위험구역 좌표계가 지도와 달라요: {zones.get('coordinate_frame_id')} (지도 {frame})")
    if not zones.get("zones"):
        raise SystemExit(f"위험구역 파일에 구역이 없어요: {file}")
    return zones


def prepare(server: str, session: str, calib: Path, bounds: dict, place: str, zones: dict):
    cal = json.loads(calib.read_text(encoding="utf-8"))
    for cam in ("cam1", "cam2"):
        for profile in ("basic", "precise"):
            r = requests.put(f"{server}/cameras/{cam}/calibration", json={**cal[cam][profile], "session_id": session}, timeout=10)
            if r.status_code >= 300:
                raise SystemExit(f"캘리브레이션 등록 실패 {cam}/{profile}: {r.status_code} {r.text[:200]}")
    r = requests.put(f"{server}/dashboard/configuration", timeout=10,
                     params={"session_id": session, "calibration_profile": "basic", "algorithm": "f-cd"},
                     json={"map": {"coordinate_frame_id": map_frame(place), "bounds": bounds}, "zones": zones})
    if r.status_code not in (200, 201):
        raise SystemExit(f"화면 지도 등록 실패: {r.status_code} {r.text[:200]}")


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    p.add_argument("scene", help="녹화 장면, 예: s25/t3")
    p.add_argument("--place", choices=PLACES, default="classroom")
    p.add_argument("--server", default=SERVER)
    p.add_argument("--session", help="세션 이름 (없으면 다음 -vN 자동)")
    p.add_argument("--calib", help="캘리브레이션 파일 (ai 기준 경로, 없으면 장면 기본값)")
    p.add_argument("--zones", help="위험구역 JSON (ai 기준 경로, 없으면 구역 없이 등록)")
    p.add_argument("--video-port", type=int, default=8081, help="카메라 영상 포트 (0 = 끄기)")
    p.add_argument("--video-host", default="127.0.0.1", help="영상을 열 주소. 다른 노트북에서 보려면 이 노트북 IP (인증 없음)")
    add_relay_args(p)
    p.add_argument("--ppe-weights", default=PPE_V2)
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--prepare-only", action="store_true", help="세션 등록만 하고 재생하지 않음")
    mode.add_argument("--skip-prepare", action="store_true", help="이미 등록한 세션으로 재생만 (--session 필수)")
    a = p.parse_args()
    if a.skip_prepare and not a.session:
        p.error("--skip-prepare requires --session for an already prepared session")

    relay_url = check_relay_args(a)                # 세션은 한 번만 쓸 수 있으니 등록하기 전에 확인
    if relay_url and not a.prepare_only:
        read_upload_token()                        # 값은 환경변수 그대로 realtime.py 에 넘어간다 (명령에는 넣지 않음)
    folder, prefix, _, bounds = PLACES[a.place]
    rec = AI / folder / a.scene
    if not (rec / "cam1").exists() or not (rec / "cam2").exists():
        raise SystemExit(f"녹화가 없어요: {rec}")
    if a.skip_prepare and a.zones:
        raise SystemExit("위험구역은 세션을 등록할 때만 넣을 수 있어요. --zones 를 빼거나 --skip-prepare 없이 실행하세요")
    zones = load_zones(a.zones, map_frame(a.place))
    health = requests.get(f"{a.server}/health", timeout=8).json()
    if health.get("live_algorithm") != "f-cd":
        raise SystemExit(f"서버 실시간 알고리즘이 f-cd가 아니에요: {health.get('live_algorithm')}")
    session = a.session or next_session(a.server, prefix, a.scene)
    if not SESSION_RE.fullmatch(session):
        raise SystemExit(f"세션 이름 형식이 서버 규칙과 달라요: {session}")
    calib = calibration_for(a.place, a.scene, a.calib)
    if not a.skip_prepare:
        if not session_unused(a.server, session):
            raise SystemExit(f"이미 쓴 세션이에요: {session}. --session 없이 실행하면 다음 번호로 만들어요")
        prepare(a.server, session, calib, bounds, a.place, zones)

    print(f"서버 {a.server} (commit {health.get('commit')}) | 장면 {a.place} {a.scene} | 캘리브레이션 {calib.name}", flush=True)
    if zones["zones"]:
        print("위험구역: " + ", ".join(f"{z['name']} ({z['zone_id']})" for z in zones["zones"]), flush=True)
    print("화면(성윤) 설정:")
    print(f"  VITE_BACKEND_URL={a.server}\n  VITE_SESSION_ID={session}\n  VITE_CALIBRATION_PROFILE=basic\n  VITE_ALGORITHM=f-cd", flush=True)
    if relay_url:
        print(f"  VIDEO_RELAY_URL={relay_url}\n  VIDEO_VIEW_TOKEN=(성윤이 가진 보기용 토큰)\n"
              "  VITE_CAMERA_STREAMS=" + ",".join(f"{cam}=/video/{cam}.mjpg" for cam in ("cam1", "cam2")), flush=True)
    elif a.video_port:
        print("  VITE_CAMERA_STREAMS=" + ",".join(f"{cam}=http://{a.video_host}:{a.video_port}/{cam}.mjpg"
                                                   for cam in ("cam1", "cam2")), flush=True)
    if a.prepare_only:
        return
    cmd = [sys.executable, "edge/realtime.py", "--cam1", str(rec / "cam1"), "--cam2", str(rec / "cam2"),
           "--no-save", "--send", "--server", a.server, "--session", session,
           "--ppe", "--ppe-weights", a.ppe_weights,
           "--video-port", str(a.video_port), "--video-host", a.video_host]
    if relay_url:
        cmd += ["--relay-url", relay_url] + (["--relay-clear"] if a.relay_clear else [])
    print("재생 시작:", " ".join(cmd[1:]), flush=True)
    raise SystemExit(subprocess.run(cmd, cwd=AI).returncode)


if __name__ == "__main__":
    main()
