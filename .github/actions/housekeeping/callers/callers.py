#!/usr/bin/env python3
#
# Check the caller workflows of Moodle plugin repositories against the caller templates which ship
# with this collection in the templates folder.
#
# The housekeeping configuration lists the caller workflows which every plugin repository has.
# The files are read from every branch of the repository whose content is checked.

import os
import re
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', 'lib'))
from housekeeping import Check, shorten, show, unreadable  # noqa: E402

# The folder with the caller templates in the root of this collection.
CALLER_TEMPLATES = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', '..', 'templates')


def compare_caller(template, caller):
    """Compare a caller workflow with its template and describe the first difference, or return None.

    All lines of the template have to be in the caller, in the same order and without anything in between.
    The only exception are the with: and secrets: blocks of a job, there the caller may have additional lines,
    as it may pass additional inputs and secrets to the workflow which it calls.
    """
    expected = template.rstrip().splitlines()
    pointer = 0
    free_indent = None
    for number, line in enumerate(caller.rstrip().splitlines(), 1):
        line = line.rstrip()
        indent = len(line) - len(line.lstrip())
        if free_indent is not None and line and indent <= free_indent:
            free_indent = None
        if re.fullmatch(r'[ \t]+(with|secrets):', line):
            free_indent = indent
        if pointer < len(expected) and line == expected[pointer].rstrip():
            pointer += 1
        elif free_indent is None:
            if pointer < len(expected) and line.strip() == expected[pointer].strip():
                return 'Line %d is indented differently than in the caller template: "%s"' % (number, shorten(line.strip(), 80))
            return 'Line %d is not part of the caller template: "%s"' % (number, shorten(line.strip(), 80))
    if pointer < len(expected):
        return 'This line of the caller template is missing: "%s"' % shorten(expected[pointer].strip(), 80)
    return None


def check_callers(check, place):
    """Check the caller workflows on a branch of the repository against the caller templates."""
    callers = check.config.get('content', {}).get('workflows', {}).get('callers')
    if not callers:
        return
    for caller in callers:
        path = '.github/workflows/' + caller
        try:
            with open(os.path.join(CALLER_TEMPLATES, caller), encoding='utf-8') as handle:
                template = handle.read()
        except OSError:
            check.unverifiable(place, 'There is no caller template named %s.' % show(caller))
            continue
        status, content = check.read(place, path)
        if status == 404:
            check.deviation(place, 'The file %s is missing.' % show(path))
            continue
        if status != 200:
            check.unverifiable(place, 'The file %s is not readable. %s' % (show(path), unreadable(status)))
            continue
        difference = compare_caller(template, content)
        if difference:
            check.deviation(place, '%s: %s' % (show(path), difference))


def main():
    check = Check('Caller workflows')
    for repo in check.repositories():
        for place in check.places(repo):
            check_callers(check, place)
    return check.finish()


if __name__ == '__main__':
    sys.exit(main())
