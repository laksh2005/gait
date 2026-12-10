"""Pose adapter.

The rest of the pipeline only sees rows of {frame, time_s, landmark, x_px, y_px, likelihood}.
Any model that produces those rows can replace SuperAnimal without touching the pipeline.
We run SuperAnimal-Quadruped in Colab (colab/pose_superanimal.ipynb) and import its CSV here.
"""
import csv
import io
import json
from typing import Protocol

import numpy as np


class PoseAdapter(Protocol):
    model_info: dict

    def detect(self) -> list[dict]: ...


class CsvPoseAdapter:
    """Reads the landmark CSV written by the Colab notebook (plus its optional _pose_meta.json)."""

    def __init__(self, csv_text: str, meta_text: str | None = None):
        self.csv_text = csv_text
        meta = json.loads(meta_text) if meta_text else {}
        self.model_info = {
            "pose_model": meta.get("pose_model", "superanimal_quadruped hrnet_w32"),
            "pose_model_licence": meta.get(
                "pose_model_licence",
                "SuperAnimal-Quadruped weights: academic/non-commercial use only (DeepLabCut model card)"),
            "detector": meta.get("detector"),
            "deeplabcut_version": meta.get("deeplabcut_version"),
            "inference": "Colab GPU, imported as CSV",
        }

    def detect(self) -> list[dict]:
        rows = []
        for r in csv.DictReader(io.StringIO(self.csv_text)):
            rows.append({"frame": int(r["frame"]), "time_s": float(r["time_s"]), "landmark": r["landmark"],
                         "x_px": float(r["x_px"]), "y_px": float(r["y_px"]), "likelihood": float(r["likelihood"])})
        if not rows:
            raise ValueError("the landmark file has no rows")
        return rows


def to_arrays(rows: list[dict], n_frames: int) -> dict[str, np.ndarray]:
    """landmark name -> array (n_frames, 3) of x, y, likelihood. Frames the model skipped get likelihood 0."""
    out: dict[str, np.ndarray] = {}
    for r in rows:
        if r["frame"] >= n_frames:
            continue
        a = out.setdefault(r["landmark"], np.zeros((n_frames, 3)))
        a[r["frame"]] = (r["x_px"], r["y_px"], r["likelihood"])
    return out
