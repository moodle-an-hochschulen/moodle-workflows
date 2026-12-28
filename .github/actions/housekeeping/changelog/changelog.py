#!/usr/bin/env python3
#
# Check the release sections and their entries in the CHANGES.md of Moodle plugin repositories against
# the housekeeping configuration.
#
# The file is read from every branch of the repository whose content is checked. A file which does not exist
# is reported as a deviation.
# Whether the file follows its template is not checked here.

import os
import re
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', 'lib'))
from housekeeping import Check, shorten, show, unreadable  # noqa: E402

# The file which holds the changelog of a plugin.
CHANGES_FILE = 'CHANGES.md'
# An entry of a release section: "* YYYY-MM-DD - Description". A category in front of the description
# like "Bugfix: " is part of the description and is deliberately not checked.
CHANGES_ENTRY = re.compile(r'\* [0-9]{4}-[0-9]{2}-[0-9]{2} - \S.*')
# Anything which starts like an entry, to read its date even if the entry is malformed.
CHANGES_DATE = re.compile(r'\*\s*([0-9]{4}-[0-9]{2}-[0-9]{2})\b')


def check_changelog(check, place):
    """Check the release sections and their entries in the CHANGES.md of a branch.

    The rules are applied from the top of the file down to the first release section which only has
    entries which are older than the configured date. This section and everything below it is history.
    """
    content = check.config.get('content', {})
    since = str((content.get('changes') or {}).get('entries_since') or '')
    if not since:
        return
    release_pattern = (content.get('tags') or {}).get('release_pattern')
    status, changes = check.read(place, CHANGES_FILE)
    if status == 404:
        check.deviation(place, 'The file %s is missing.' % show(CHANGES_FILE))
        return
    if status != 200:
        check.unverifiable(place, unreadable(status))
        return

    # Split the file into its release sections, remembering the line numbers.
    sections = []
    for number, line in enumerate(changes.splitlines(), 1):
        match = re.match(r'###[ \t]+(.+?)[ \t]*$', line)
        if match:
            sections.append({'heading': match.group(1), 'number': number, 'lines': []})
        elif sections:
            sections[-1]['lines'].append((number, line))

    for position, section in enumerate(sections):
        unreleased = section['heading'] == 'Unreleased'
        dates = [match.group(1) for match in (CHANGES_DATE.match(line) for _, line in section['lines']) if match]
        if dates and max(dates) < since:
            break
        if unreleased and position > 0:
            check.deviation(place, 'Line %d: The section %s is only allowed as topmost section.'
                            % (section['number'], show(section['heading'])))
        elif not unreleased and release_pattern and not re.search(release_pattern, section['heading']):
            check.deviation(place, 'Line %d: The heading %s is neither %s nor a release tag.'
                            % (section['number'], show(section['heading']), show('Unreleased')))
        in_entry = False
        for number, line in section['lines']:
            if not line.strip():
                continue
            # An indented line continues the entry above it.
            if in_entry and line[0] in ' \t':
                continue
            in_entry = CHANGES_ENTRY.fullmatch(line.rstrip()) is not None
            if not in_entry:
                check.deviation(place, 'Line %d is not an entry of the form %s: "%s"'
                                % (number, show('* YYYY-MM-DD - Description'), shorten(line.strip(), 80)))


def main():
    check = Check('Entries in ' + CHANGES_FILE)
    for repo in check.repositories():
        for place in check.places(repo):
            check_changelog(check, place)
    return check.finish()


if __name__ == '__main__':
    sys.exit(main())
