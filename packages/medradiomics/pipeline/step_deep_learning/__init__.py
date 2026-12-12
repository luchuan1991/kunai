"""Deep learning backbone configuration, training, and feature extraction."""


def extract_deep_features_from_manifest(*args, **kwargs):
    from .extract_deep_features import extract_deep_features_from_manifest as implementation

    return implementation(*args, **kwargs)


def build_deep_explainability(*args, **kwargs):
    from .deep_explainability import build_deep_explainability as implementation

    return implementation(*args, **kwargs)


def load_deep_feature_summary(*args, **kwargs):
    from .extract_deep_features import load_deep_feature_summary as implementation

    return implementation(*args, **kwargs)


def default_training_preset_id(*args, **kwargs):
    from .train_deep_model import default_training_preset_id as implementation

    return implementation(*args, **kwargs)


def load_deep_training_summary(*args, **kwargs):
    from .train_deep_model import load_deep_training_summary as implementation

    return implementation(*args, **kwargs)


def public_training_config(*args, **kwargs):
    from .train_deep_model import public_training_config as implementation

    return implementation(*args, **kwargs)


def resolve_training_preset_config(*args, **kwargs):
    from .train_deep_model import resolve_training_preset_config as implementation

    return implementation(*args, **kwargs)


def train_deep_model_from_manifest(*args, **kwargs):
    from .train_deep_model import train_deep_model_from_manifest as implementation

    return implementation(*args, **kwargs)


def training_preset_by_id(*args, **kwargs):
    from .train_deep_model import training_preset_by_id as implementation

    return implementation(*args, **kwargs)


def training_presets_for_task(*args, **kwargs):
    from .train_deep_model import training_presets_for_task as implementation

    return implementation(*args, **kwargs)


__all__ = [
    "build_deep_explainability",
    "extract_deep_features_from_manifest",
    "default_training_preset_id",
    "load_deep_feature_summary",
    "load_deep_training_summary",
    "public_training_config",
    "resolve_training_preset_config",
    "train_deep_model_from_manifest",
    "training_preset_by_id",
    "training_presets_for_task",
]
