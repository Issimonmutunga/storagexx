"""Interpretation engine: encoding inputs, decoding outputs and verifying computations.

This subpackage may depend on :mod:`storagexx.physics`, never the reverse. Every decoder
written here should be counted as part of the computing system's cost when benchmarking
(BLUEPRINT.md section 10): if the decoder does the work, the physics did not.
"""

from storagexx.interpretation.decoding import LockInDecoder, RatiometricDecoder
from storagexx.interpretation.encoding import AmplitudeEncoding
from storagexx.interpretation.verification import ErrorStats, error_stats, is_linear

__all__ = [
    "AmplitudeEncoding",
    "ErrorStats",
    "LockInDecoder",
    "RatiometricDecoder",
    "error_stats",
    "is_linear",
]
