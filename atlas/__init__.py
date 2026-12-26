"""Project Atlas Tracker community stat-tracking core."""

import sys

__version__ = "1.2.7"

# The sports entrypoints verify this module even though it loads before their import hook.
_INITIALIZER_CODE = sys._getframe().f_code
