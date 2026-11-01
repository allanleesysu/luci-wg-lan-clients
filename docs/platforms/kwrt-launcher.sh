#!/bin/sh
# Private app runtime; no changes to system Python or core libraries.
export PYTHONHOME=/opt/wgclients-python/usr
export LD_LIBRARY_PATH=/opt/wgclients-python/usr/lib
exec /opt/wgclients-python/usr/bin/python3 /usr/libexec/wgclients.py "$@"
