"""Interpretation engine: encoding inputs, decoding outputs and verifying computations.

This subpackage may depend on :mod:`storagexx.physics`, never the reverse. Every decoder
written here should be counted as part of the computing system's cost when benchmarking
(BLUEPRINT.md section 10): if the decoder does the work, the physics did not.

Planned modules:

* ``encoding`` — map numerical inputs onto field configurations.
* ``decoding`` — map measured states back to numbers.
* ``verification`` — compare decoded results against an independent reference.
"""
