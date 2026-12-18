"""Resolve historical prediction artifacts without encoding a model identity."""
from pathlib import Path


def prediction_file(preferred):
    path = Path(preferred)
    if path.exists():
        return str(path)
    pattern = "predictions_single_llm*.csv" if "single_llm" in path.name else "predictions*.csv"
    candidates = [p for p in path.parent.glob(pattern) if "combined" not in p.name]
    if len(candidates) == 1:
        return str(candidates[0])
    if len(candidates) > 1:
        raise ValueError(f"Multiple prediction artifacts in {path.parent}; explicitly name or copy the intended one to {path.name}")
    return str(path)
