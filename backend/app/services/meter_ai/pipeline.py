"""
Embedded YOLOv8 + CRNN Meter Reader Pipeline for Flowmeter & Hour Meter (HM).
Uses the trained checkpoints copied from meter-ai into backend/ai_models/:
  - ai_models/meter_v1/best.pt               (YOLOv8 object detector)
  - ai_models/flowmeter_sequence/best.pt     (TotalizerCRNN 8-digit sequence reader)
  - ai_models/hm_sequence/best.pt            (HourMeterCRNN sequence reader)
  - ai_models/flowmeter_digit_classifier/best.pt (Optional backup classifier)
"""
from __future__ import annotations

import logging
from pathlib import Path
from tempfile import NamedTemporaryFile
import threading
import time
from typing import Any

from app.core.config import get_settings

logger = logging.getLogger(__name__)

CLASS_NAMES = {
    0: "flowmeter_counter",
    1: "flowmeter_totalizer",
    2: "hour_meter_display",
}
YOLO_IMAGE_SIZE = 640
YOLO_CONFIDENCE = 0.20
YOLO_IOU = 0.45
CROP_PADDING = 5
IMAGENET_MEAN = [0.485, 0.456, 0.406]
IMAGENET_STD = [0.229, 0.224, 0.225]


def _normalize_numeric(val: Any) -> float | None:
    if val is None or isinstance(val, bool):
        return None
    if isinstance(val, (int, float)):
        return float(val)
    text = str(val).strip().replace(",", "").replace(" ", "")
    text = text.replace("L", "").replace("l", "").replace("H", "").replace("h", "")
    if not text:
        return None
    try:
        return float(text)
    except ValueError:
        return None


class MeterAIService:
    """Lazy-loading singleton inference engine for Flowmeter & Hour Meter photos."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._initialized = False
        self._load_error: str | None = None
        self._device: str = "cpu"
        self._detector = None
        self._flow_model = None
        self._hm_model = None
        self._transform = None

    @property
    def models_dir(self) -> Path:
        return get_settings().ai_models_path

    def model_files_status(self) -> dict[str, Any]:
        root = self.models_dir
        files = {
            "yolo_detector": root / "meter_v1" / "best.pt",
            "flowmeter_sequence": root / "flowmeter_sequence" / "best.pt",
            "hm_sequence": root / "hm_sequence" / "best.pt",
            "flowmeter_digit_classifier": root / "flowmeter_digit_classifier" / "best.pt",
        }
        details = {}
        for key, path in files.items():
            exists = path.is_file()
            details[key] = {
                "present": exists,
                "path": str(path),
                "size_mb": round(path.stat().st_size / 1048576, 2) if exists else 0.0,
            }
        return details

    def get_status(self) -> dict[str, Any]:
        files = self.model_files_status()
        deps_ok = True
        missing_deps: list[str] = []
        for pkg in ("torch", "torchvision", "ultralytics", "cv2"):
            try:
                __import__(pkg)
            except Exception:
                deps_ok = False
                missing_deps.append(pkg)

        core_ready = (
            files["yolo_detector"]["present"]
            and files["flowmeter_sequence"]["present"]
            and files["hm_sequence"]["present"]
        )
        return {
            "engine": "Meter-AI-Embedded-YOLOv8-CRNN",
            "ready": bool(core_ready and deps_ok),
            "loaded_in_memory": self._initialized and self._load_error is None,
            "device": self._device,
            "dependencies_installed": deps_ok,
            "missing_dependencies": missing_deps,
            "load_error": self._load_error,
            "models": files,
        }

    def _ensure_loaded(self) -> bool:
        if self._initialized:
            return self._load_error is None

        with self._lock:
            if self._initialized:
                return self._load_error is None

            try:
                import torch
                from torchvision import transforms
                from ultralytics import YOLO
                from app.services.meter_ai.crnn_models import HourMeterCRNN, TotalizerCRNN

                device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
                self._device = str(device)

                yolo_path = self.models_dir / "meter_v1" / "best.pt"
                flow_path = self.models_dir / "flowmeter_sequence" / "best.pt"
                hm_path = self.models_dir / "hm_sequence" / "best.pt"

                if not yolo_path.is_file():
                    raise FileNotFoundError(f"YOLO model not found: {yolo_path}")

                self._detector = YOLO(str(yolo_path))

                if flow_path.is_file():
                    flow_model = TotalizerCRNN(num_classes=11, pretrained=False).to(device)
                    ckpt = torch.load(flow_path, map_location=device, weights_only=False)
                    state = ckpt["model_state_dict"] if isinstance(ckpt, dict) and "model_state_dict" in ckpt else ckpt
                    flow_model.load_state_dict(state)
                    flow_model.eval()
                    self._flow_model = flow_model

                if hm_path.is_file():
                    hm_model = HourMeterCRNN(pretrained=False).to(device)
                    ckpt = torch.load(hm_path, map_location=device, weights_only=False)
                    state = ckpt["model_state_dict"] if isinstance(ckpt, dict) and "model_state_dict" in ckpt else ckpt
                    hm_model.load_state_dict(state)
                    hm_model.eval()
                    self._hm_model = hm_model

                self._transform = transforms.Compose([
                    transforms.ToPILImage(),
                    transforms.ToTensor(),
                    transforms.Normalize(mean=IMAGENET_MEAN, std=IMAGENET_STD),
                ])
                self._load_error = None
                self._initialized = True
                logger.info("MeterAIService loaded YOLOv8 + CRNN models on %s", self._device)
                return True
            except Exception as exc:
                self._load_error = str(exc)
                self._initialized = True
                logger.warning("MeterAIService failed to load embedded models: %s", exc)
                return False

    def _crop(self, image, box: tuple[int, int, int, int]):
        h, w = image.shape[:2]
        x1, y1, x2, y2 = box
        x1 = max(0, x1 - CROP_PADDING)
        y1 = max(0, y1 - CROP_PADDING)
        x2 = min(w, x2 + CROP_PADDING)
        y2 = min(h, y2 + CROP_PADDING)
        if x2 <= x1 or y2 <= y1:
            return None
        return image[y1:y2, x1:x2]

    def _detect_boxes(self, image_path: str) -> list[dict[str, Any]]:
        results = self._detector.predict(
            source=image_path,
            imgsz=YOLO_IMAGE_SIZE,
            conf=YOLO_CONFIDENCE,
            iou=YOLO_IOU,
            verbose=False,
        )
        detections: list[dict[str, Any]] = []
        if not results or results[0].boxes is None:
            return detections
        for box in results[0].boxes:
            cls_id = int(box.cls[0].item())
            conf = float(box.conf[0].item())
            x1, y1, x2, y2 = map(int, box.xyxy[0].tolist())
            detections.append({
                "class_id": cls_id,
                "class_name": CLASS_NAMES.get(cls_id, f"unknown_{cls_id}"),
                "detection_confidence": round(conf, 4),
                "box": (x1, y1, x2, y2),
            })
        return detections

    def _recognize_flowmeter_crop(self, crop) -> dict[str, Any]:
        import cv2
        import torch
        from app.services.meter_ai.crnn_models import TotalizerCRNN

        if self._flow_model is None or crop is None or crop.size == 0:
            return {"value": None, "confidence": 0.0, "status": "model_not_ready"}

        resized = cv2.resize(crop, (192, 48), interpolation=cv2.INTER_CUBIC)
        rgb = cv2.cvtColor(resized, cv2.COLOR_BGR2RGB)
        tensor = self._transform(rgb).unsqueeze(0).to(torch.device(self._device))

        with torch.no_grad():
            logits = self._flow_model(tensor)
            probs = torch.softmax(logits, dim=2)
            max_probs, _ = torch.max(probs, dim=2)
            avg_conf = float(max_probs.mean().item())
            decoded = TotalizerCRNN.decode_predictions(logits)
            pred_str = decoded[0] if decoded else ""

        if len(pred_str) < 8 and pred_str.isdigit():
            pred_str = pred_str.zfill(8)

        is_valid = len(pred_str) == 8 and pred_str.isdigit()
        return {
            "value": pred_str if pred_str else None,
            "numeric_value": _normalize_numeric(pred_str),
            "confidence": round(avg_conf, 4),
            "status": "success" if is_valid else "low_quality_read",
            "valid": is_valid,
        }

    def _preprocess_hm_strip(self, disp):
        import cv2

        dh, dw = disp.shape[:2]
        if dh < 5 or dw < 5:
            return None
        aspect = dw / float(dh)
        if aspect >= 2.2:
            strip = disp[0 : int(dh * 0.46), int(dw * 0.08) : int(dw * 0.86)]
        elif 1.4 <= aspect < 2.2:
            strip = disp[int(dh * 0.25) : int(dh * 0.75), 0 : int(dw * 0.82)]
        else:
            strip = disp[int(dh * 0.30) : int(dh * 0.70), 0 : int(dw * 0.84)]

        if strip is None or strip.size == 0 or strip.shape[0] < 3 or strip.shape[1] < 3:
            strip = disp

        resized = cv2.resize(strip, (256, 64), interpolation=cv2.INTER_AREA)
        lab = cv2.cvtColor(resized, cv2.COLOR_BGR2LAB)
        l_ch, a_ch, b_ch = cv2.split(lab)
        clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(4, 4))
        l_ch = clahe.apply(l_ch)
        return cv2.cvtColor(cv2.merge((l_ch, a_ch, b_ch)), cv2.COLOR_LAB2BGR)

    def _recognize_hm_crop(self, crop) -> dict[str, Any]:
        import cv2
        import torch
        from app.services.meter_ai.crnn_models import HourMeterCRNN

        if self._hm_model is None or crop is None or crop.size == 0:
            return {"value": None, "confidence": 0.0, "status": "model_not_ready"}

        processed = self._preprocess_hm_strip(crop)
        if processed is None:
            return {"value": None, "confidence": 0.0, "status": "invalid_crop"}

        device = torch.device(self._device)
        rgb = cv2.cvtColor(processed, cv2.COLOR_BGR2RGB)
        tensor = self._transform(rgb).unsqueeze(0).to(device)

        with torch.no_grad():
            logits = self._hm_model(tensor)
            decoded = HourMeterCRNN.decode_predictions(logits)
            pred_str = decoded[0] if decoded else ""

            if not pred_str:
                full_resized = cv2.resize(crop, (256, 64), interpolation=cv2.INTER_AREA)
                rgb_full = cv2.cvtColor(full_resized, cv2.COLOR_BGR2RGB)
                logits = self._hm_model(self._transform(rgb_full).unsqueeze(0).to(device))
                decoded = HourMeterCRNN.decode_predictions(logits)
                pred_str = decoded[0] if decoded else ""

            probs = torch.softmax(logits, dim=2)
            max_probs, _ = torch.max(probs, dim=2)
            avg_conf = float(max_probs.mean().item())

        clean = pred_str.replace(".", "")
        is_valid = bool(pred_str and clean.isdigit() and pred_str.count(".") <= 1)
        return {
            "value": pred_str if pred_str else None,
            "numeric_value": _normalize_numeric(pred_str),
            "confidence": round(avg_conf, 4),
            "status": "success" if is_valid else "low_quality_read",
            "valid": is_valid,
        }

    def read_flowmeter_path(self, image_path: str | Path) -> dict[str, Any]:
        t0 = time.perf_counter()
        path = Path(image_path)
        if not path.is_file():
            return {
                "success": False,
                "status": "file_not_found",
                "engine": "Meter-AI-Embedded-YOLOv8-CRNN",
                "extracted_value": None,
                "totalizer": None,
                "counter": None,
                "latency_ms": 0.0,
                "message": f"Image not found: {path}",
            }

        if not self._ensure_loaded():
            return {
                "success": False,
                "status": "engine_unavailable",
                "engine": "Meter-AI-Embedded-YOLOv8-CRNN",
                "extracted_value": None,
                "totalizer": None,
                "counter": None,
                "latency_ms": round((time.perf_counter() - t0) * 1000, 1),
                "message": self._load_error or "Embedded AI models unavailable",
            }

        import cv2

        image = cv2.imread(str(path))
        if image is None:
            return {
                "success": False,
                "status": "invalid_image",
                "engine": "Meter-AI-Embedded-YOLOv8-CRNN",
                "extracted_value": None,
                "totalizer": None,
                "counter": None,
                "latency_ms": round((time.perf_counter() - t0) * 1000, 1),
                "message": "Unable to decode image file.",
            }

        detections = self._detect_boxes(str(path))
        tot_cands = [d for d in detections if d["class_name"] == "flowmeter_totalizer"]
        cnt_cands = [d for d in detections if d["class_name"] == "flowmeter_counter"]

        best_tot = max(tot_cands, key=lambda d: d["detection_confidence"]) if tot_cands else None
        best_cnt = max(cnt_cands, key=lambda d: d["detection_confidence"]) if cnt_cands else None

        tot_res = None
        if best_tot:
            rec = self._recognize_flowmeter_crop(self._crop(image, best_tot["box"]))
            tot_res = {
                "value": rec["value"],
                "numeric_value": rec.get("numeric_value"),
                "detection_confidence": best_tot["detection_confidence"],
                "recognition_confidence": rec["confidence"],
                "valid": rec.get("valid", False),
                "status": rec["status"],
                "box": list(best_tot["box"]),
            }

        cnt_res = None
        if best_cnt:
            rec = self._recognize_flowmeter_crop(self._crop(image, best_cnt["box"]))
            cnt_res = {
                "value": rec["value"],
                "numeric_value": rec.get("numeric_value"),
                "detection_confidence": best_cnt["detection_confidence"],
                "recognition_confidence": rec["confidence"],
                "valid": rec.get("valid", False),
                "status": rec["status"],
                "box": list(best_cnt["box"]),
            }

        extracted = (
            tot_res["numeric_value"]
            if tot_res and tot_res.get("numeric_value") is not None
            else (cnt_res["numeric_value"] if cnt_res else None)
        )
        rec_conf = (
            tot_res["recognition_confidence"]
            if tot_res
            else (cnt_res["recognition_confidence"] if cnt_res else 0.0)
        )
        latency_ms = round((time.perf_counter() - t0) * 1000, 1)

        return {
            "success": extracted is not None,
            "status": "success" if (best_tot or best_cnt) else "not_detected",
            "engine": "Meter-AI-Embedded-YOLOv8-CRNN",
            "extracted_value": extracted,
            "confidence": rec_conf,
            "totalizer": tot_res,
            "counter": cnt_res,
            "detections_count": len(detections),
            "latency_ms": latency_ms,
            "message": None if extracted is not None else "Flowmeter totalizer was not clearly detected.",
        }

    def read_hm_path(
        self,
        image_path: str | Path,
        previous_hm: float | None = None,
    ) -> dict[str, Any]:
        t0 = time.perf_counter()
        path = Path(image_path)
        if not path.is_file():
            return {
                "success": False,
                "status": "file_not_found",
                "engine": "Meter-AI-Embedded-YOLOv8-CRNN",
                "value": None,
                "extracted_value": None,
                "unit": "h",
                "detection_confidence": 0.0,
                "recognition_confidence": 0.0,
                "valid": False,
                "latency_ms": 0.0,
                "message": f"Image not found: {path}",
            }

        if not self._ensure_loaded():
            return {
                "success": False,
                "status": "engine_unavailable",
                "engine": "Meter-AI-Embedded-YOLOv8-CRNN",
                "value": None,
                "extracted_value": None,
                "unit": "h",
                "detection_confidence": 0.0,
                "recognition_confidence": 0.0,
                "valid": False,
                "latency_ms": round((time.perf_counter() - t0) * 1000, 1),
                "message": self._load_error or "Embedded AI models unavailable",
            }

        import cv2

        image = cv2.imread(str(path))
        if image is None:
            return {
                "success": False,
                "status": "invalid_image",
                "engine": "Meter-AI-Embedded-YOLOv8-CRNN",
                "value": None,
                "extracted_value": None,
                "unit": "h",
                "detection_confidence": 0.0,
                "recognition_confidence": 0.0,
                "valid": False,
                "latency_ms": round((time.perf_counter() - t0) * 1000, 1),
                "message": "Unable to decode image file.",
            }

        detections = self._detect_boxes(str(path))
        hm_cands = [d for d in detections if d["class_name"] == "hour_meter_display"]

        if not hm_cands:
            return {
                "success": False,
                "status": "not_detected",
                "engine": "Meter-AI-Embedded-YOLOv8-CRNN",
                "value": None,
                "extracted_value": None,
                "unit": "h",
                "detection_confidence": 0.0,
                "recognition_confidence": 0.0,
                "valid": False,
                "latency_ms": round((time.perf_counter() - t0) * 1000, 1),
                "message": "Hour meter display not detected in image.",
            }

        scored = []
        for cand in hm_cands:
            rec = self._recognize_hm_crop(self._crop(image, cand["box"]))
            x1, y1, x2, y2 = cand["box"]
            area = max(0, (x2 - x1) * (y2 - y1))
            score = (
                cand["detection_confidence"] * 0.35
                + rec["confidence"] * 0.45
                + min(0.20, (area / 100000.0) * 0.15)
            )
            scored.append((score, cand, rec))

        scored.sort(key=lambda item: item[0], reverse=True)
        _, best_cand, best_rec = scored[0]
        val_num = best_rec.get("numeric_value")
        valid = bool(best_rec.get("valid") and val_num is not None and best_rec["confidence"] >= 0.70)
        message = None
        status = best_rec["status"]

        if val_num is not None and previous_hm is not None and val_num < previous_hm:
            valid = False
            status = "decreased"
            message = f"Detected HM ({val_num}) is lower than previous HM ({previous_hm})."

        return {
            "success": val_num is not None,
            "status": status,
            "engine": "Meter-AI-Embedded-YOLOv8-CRNN",
            "value": best_rec["value"],
            "extracted_value": val_num,
            "unit": "h",
            "detection_confidence": best_cand["detection_confidence"],
            "recognition_confidence": best_rec["confidence"],
            "valid": valid,
            "box": list(best_cand["box"]),
            "latency_ms": round((time.perf_counter() - t0) * 1000, 1),
            "message": message,
        }

    def read_bytes(
        self,
        content: bytes,
        meter_type: str = "flowmeter",
        suffix: str = ".jpg",
        previous_hm: float | None = None,
    ) -> dict[str, Any]:
        tmp_path: Path | None = None
        try:
            with NamedTemporaryFile(suffix=suffix, delete=False) as tf:
                tf.write(content)
                tmp_path = Path(tf.name)
            if "flow" in meter_type.lower():
                return self.read_flowmeter_path(tmp_path)
            return self.read_hm_path(tmp_path, previous_hm=previous_hm)
        finally:
            if tmp_path is not None:
                tmp_path.unlink(missing_ok=True)


meter_ai_service = MeterAIService()
