#!/usr/bin/env python3
"""
main_server.py

Entry point for the BonTie TCP server.

Usage:
    python main_server.py

The server listens on 127.0.0.1:12345 by default (see shared/config.py).
Press Ctrl+C to stop.
"""

from server.server_main import main

if __name__ == "__main__":
    main()
