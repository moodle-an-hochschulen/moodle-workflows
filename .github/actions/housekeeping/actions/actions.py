#!/usr/bin/env python3
#
# Check the Github Actions settings of Moodle plugin repositories against the housekeeping configuration.

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', 'lib'))
from housekeeping import Check, show, unreadable  # noqa: E402


def check_actions(check, repo):
    """Check the Github Actions settings of the repository."""
    expected = check.config.get('actions', {}).get('all')
    if not expected:
        return
    actual = {}
    for path in ('actions/permissions', 'actions/permissions/workflow'):
        status, data = check.gh.get('repos/%s/%s' % (repo['full_name'], path))
        if status != 200 or not isinstance(data, dict):
            check.unverifiable(repo, unreadable(status))
            return
        actual.update(data)
    for key, value in expected.items():
        if actual.get(key) != value:
            check.deviation(repo, '%s is %s instead of %s.' % (key, show(actual.get(key)), show(value)))


def main():
    check = Check('Github Actions settings')
    for repo in check.repositories():
        check_actions(check, repo)
    return check.finish()


if __name__ == '__main__':
    sys.exit(main())
