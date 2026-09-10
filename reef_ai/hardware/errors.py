"""Hardware failure signalling.

A field station must fail loudly. A missing capture device, an unsupported
sample rate or an unknown driver name is an error that stops the cycle — never
a reason to quietly substitute a mock, which would fill the database with
simulation data labelled as field data.
"""

from __future__ import annotations


class HardwareError(RuntimeError):
    """A physical device is missing, misconfigured, or failed mid-operation."""
