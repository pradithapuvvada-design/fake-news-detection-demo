"""Word-level explanations (FR-005). Delegates to the active classifier so SHAP is only
imported when the transformer model is in use."""
from app.ml.classifier import get_classifier
from app.schemas.analysis import ShapToken


def explain(text: str) -> list[ShapToken]:
    return get_classifier().explain(text)
