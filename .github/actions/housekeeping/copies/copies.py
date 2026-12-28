#!/usr/bin/env python3
#
# Check the files of Moodle plugin repositories which have to be copies of a template which ships with
# this collection in the templates folder, like COPYING.txt.
#
# The housekeeping configuration lists these files. Each of them has to exist in the root of the plugin
# and has to be identical to the template of the same name. The files are read from every branch of the
# repository whose content is checked.

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', 'lib'))
from housekeeping import Check, shorten, show, unreadable  # noqa: E402

# The folder with the templates in the root of this collection.
TEMPLATES = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', '..', 'templates')


def compare_copy(template, copy):
    """Compare a file with its template and describe the first difference, or return None if they are identical."""
    if copy == template:
        return None
    expected, actual = template.splitlines(), copy.splitlines()
    for number, (wanted, line) in enumerate(zip(expected, actual), start=1):
        if line != wanted:
            return 'Line %d differs from the template. It is "%s", but the template has "%s".' % (
                number, shorten(line.strip(), 80), shorten(wanted.strip(), 80))
    if len(actual) > len(expected):
        return 'The file has %d more line(s) than the template, starting with line %d: "%s"' % (
            len(actual) - len(expected), len(expected) + 1, shorten(actual[len(expected)].strip(), 80))
    if len(actual) < len(expected):
        return 'The file ends after line %d, the template has %d more line(s), starting with: "%s"' % (
            len(actual), len(expected) - len(actual), shorten(expected[len(actual)].strip(), 80))
    return 'The file only differs from the template in its line endings or in the line break at its end.'


def check_copies(check, place):
    """Check the files on a branch of the repository which have to be copies of a template."""
    for name in check.config.get('content', {}).get('copies') or []:
        try:
            # The line endings are kept as they are, as the file has to be identical to the template.
            with open(os.path.join(TEMPLATES, name), encoding='utf-8', newline='') as handle:
                template = handle.read()
        except OSError:
            check.unverifiable(place, 'There is no template named %s.' % show(name))
            continue
        status, content = check.read(place, name)
        if status == 404:
            check.deviation(place, 'The file %s is missing.' % show(name))
            continue
        if status != 200:
            check.unverifiable(place, 'The file %s is not readable. %s' % (show(name), unreadable(status)))
            continue
        difference = compare_copy(template, content)
        if difference:
            check.deviation(place, '%s: %s' % (show(name), difference))


def main():
    check = Check('Copied files')
    for repo in check.repositories():
        for place in check.places(repo):
            check_copies(check, place)
    return check.finish()


if __name__ == '__main__':
    sys.exit(main())
