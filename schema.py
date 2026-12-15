"""Shared columns and validity checks for training and local prediction."""

import numpy as np

FLOW_FEATURES = (
    "Flow Duration",
    "Total Fwd Packets",
    "Total Backward Packets",
    "Total Length of Fwd Packets",
    "Total Length of Bwd Packets",
    "Fwd Packet Length Max",
    "Bwd Packet Length Max",
    "Flow Bytes/s",
    "Flow Packets/s",
    "Flow IAT Mean",
    "SYN Flag Count",
    "ACK Flag Count",
)
PORT = "Destination Port"
WINDOW = "Init_Win_bytes_forward"
FEATURES = (*FLOW_FEATURES, PORT, WINDOW)
LABEL = "Label"
RAW_LABELS = {"BENIGN": 0, "FTP-Patator": 1, "SSH-Patator": 1}
SEED = 252


def invalid_cells(frame):
    """Identify invalid values in a frame ordered by FEATURES."""
    values = frame.loc[:, list(FEATURES)].to_numpy(dtype="float64")
    # Reject NaN, infinities and negative values by default.
    invalid = ~np.isfinite(values) | (values < 0)
    for column, minimum in ((PORT, 0), (WINDOW, -1)):
        # The source uses -1 when the initial TCP window is unavailable.
        i = FEATURES.index(column)
        x = values[:, i]
        # Replace the default mask so only the window can be -1. Both fields must be integers.
        invalid[:, i] = ~np.isfinite(x) | (x < minimum) | (x > 65535) | (x != np.floor(x))
    return invalid
