"""Check the local environment without client photos, model downloads or a server."""
import json
import sys
import tempfile
from pathlib import Path

import cv2
import numpy as np
import onnxruntime as ort
import PIL
from onnxruntime.datasets import get_example


def run_check():
    root = Path(__file__).parent
    print("Python", sys.version.split()[0], "OpenCV", cv2.__version__, "NumPy",
          np.__version__, "Pillow", PIL.__version__, "ORT", ort.__version__)
    sys.path.insert(0, str(root / "app"))
    import engine, local_ai, precision  # noqa: F401
    missing = [name for name in json.loads((root / "assets.json").read_text())
               if not (root / "app" / name).is_file()]
    print("Missing local assets:", missing)
    model = get_example("mul_1.onnx")
    cpu = ort.InferenceSession(model, providers=["CPUExecutionProvider"])
    node = cpu.get_inputs()[0]
    feed = {node.name: np.arange(np.prod(node.shape), dtype=np.float32).reshape(node.shape)}
    expected = cpu.run(None, feed)[0]
    if "DmlExecutionProvider" not in ort.get_available_providers():
        raise RuntimeError("CPU OK, DML provider not found")
    with tempfile.TemporaryDirectory() as tmp:
        options = ort.SessionOptions()
        options.enable_mem_pattern = False
        options.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
        options.enable_profiling = True
        options.profile_file_prefix = str(Path(tmp) / "test")
        session = ort.InferenceSession(model, options,
                                       providers=["DmlExecutionProvider", "CPUExecutionProvider"])
        try:
            actual = session.run(None, feed)[0]
        finally:
            profile = Path(session.end_profiling())
        events = json.loads(profile.read_text(encoding="utf8"))
    np.testing.assert_allclose(actual, expected, rtol=1e-5, atol=1e-6)
    providers = {e["args"].get("provider") for e in events if e.get("cat") == "Node"}
    if "DmlExecutionProvider" not in providers:
        raise RuntimeError(f"DML execution not confirmed: {providers}")
    print("PASS: ORT sample CPU and DML outputs match. Garment models not tested.")


if __name__ == "__main__":
    run_check()
