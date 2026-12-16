"""Reading names out of control-file values."""

# Qualifies a variable with the dataset it comes from, so one layer can draw
# from several: ``lower: MODEL::PM25``.
REF_SEPARATOR = "::"


def split_ref(ref: str, default_dataset: str | None = None) -> tuple[str | None, str]:
    """Resolve a variable reference into its dataset and its variable.

    Shorthand, read at config time, so nothing downstream handles the
    separator — a layer naming one dataset folds straight into ``dataset:``
    and ``var:``.

    Parameters
    ----------
    ref : str
        ``"VAR"`` or ``"DATASET::VAR"``.
    default_dataset : str | None
        Used when the reference names no dataset — the layer's own.

    Returns
    -------
    tuple[str | None, str]
        Dataset name, None when neither the reference nor the default gives
        one, and the bare variable name.
    """
    dataset, separator, var = ref.partition(REF_SEPARATOR)
    return (dataset, var) if separator else (default_dataset, ref)
