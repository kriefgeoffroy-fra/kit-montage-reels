"""Person mask with u2net_human_seg (onnxruntime). mask(frame_bgr) -> float32 HxW in [0,1]."""
import os
import numpy as np
import cv2
import onnxruntime as ort

_MODEL = os.environ.get("U2NET", os.path.expanduser("~/models/u2net_human_seg.onnx"))
_sess = None
_MEAN = np.array([0.485, 0.456, 0.406], dtype=np.float32)
_STD = np.array([0.229, 0.224, 0.225], dtype=np.float32)


def _session():
    global _sess
    if _sess is None:
        so = ort.SessionOptions()
        so.intra_op_num_threads = 2
        so.inter_op_num_threads = 1
        _sess = ort.InferenceSession(_MODEL, so, providers=["CPUExecutionProvider"])
    return _sess


def person_mask(frame_bgr, size=320, feather=3):
    h, w = frame_bgr.shape[:2]
    sess = _session()
    rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
    small = cv2.resize(rgb, (size, size), interpolation=cv2.INTER_AREA).astype(np.float32) / 255.0
    x = (small - _MEAN) / _STD
    x = np.transpose(x, (2, 0, 1))[None]
    name = sess.get_inputs()[0].name
    out = sess.run(None, {name: x})[0][0, 0]
    out = (out - out.min()) / (out.max() - out.min() + 1e-6)
    m = cv2.resize(out, (w, h), interpolation=cv2.INTER_LINEAR)
    if feather:
        m = cv2.GaussianBlur(m, (0, 0), feather)
    return np.clip(m, 0, 1).astype(np.float32)
