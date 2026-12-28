#!/usr/bin/env python3
#
# Check the issue labels of Moodle plugin repositories against the housekeeping configuration.

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', 'lib'))
from housekeeping import Check, show, unreadable  # noqa: E402


def check_labels(check, repo):
    """Check the issue labels of the repository."""
    expected = check.config.get('labels')
    if not expected:
        return
    status, labels = check.gh.get_all('repos/%s/labels' % repo['full_name'])
    if status != 200:
        check.unverifiable(repo, unreadable(status))
        return
    actual = {label['name']: label for label in labels}
    for wanted in expected.get('required', []):
        label = actual.get(wanted['name'])
        if not label:
            check.deviation(repo, 'The label %s is missing.' % show(wanted['name']))
            continue
        if str(label.get('color', '')).lower() != str(wanted['color']).lower():
            check.deviation(repo, 'The label %s has the color %s instead of %s.'
                            % (show(wanted['name']), show(label.get('color')), show(str(wanted['color']))))
        if (label.get('description') or '') != wanted.get('description', ''):
            check.deviation(repo, 'The label %s has a different description.' % show(wanted['name']))
    if not expected.get('allow_additional', True):
        for extra in sorted(set(actual) - set(label['name'] for label in expected.get('required', []))):
            check.deviation(repo, 'The label %s is not allowed.' % show(extra))


def main():
    check = Check('Issue labels')
    for repo in check.repositories():
        check_labels(check, repo)
    return check.finish()


if __name__ == '__main__':
    sys.exit(main())
