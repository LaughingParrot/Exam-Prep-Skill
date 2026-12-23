"""How a run fails: a UserError is a problem in the inputs, and cli() prints it without a traceback."""

import sys


class UserError(Exception):
    """A problem in the inputs (config, readings, files) that the user or the model must fix. Printed without a
    traceback."""


def cli(main):
    """Run a command-line entry point: a UserError prints as one message and exits with status 2. Output is UTF-8
    whatever the console's own encoding is, so titles in any script can be printed."""
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, 'reconfigure'):
            stream.reconfigure(encoding='utf-8', errors='replace')
    try:
        main()
    except UserError as e:
        print(f'ERROR: {e}', file=sys.stderr)
        sys.exit(2)
