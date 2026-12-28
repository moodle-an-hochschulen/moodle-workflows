#!/usr/bin/env python3
#
# Check that Moodle plugin repositories only have branches which the housekeeping configuration allows.
# A branch which is named after an issue is only allowed as long as this issue is open.

import os
import re
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', 'lib'))
from housekeeping import Check, show, unreadable  # noqa: E402


def check_branches(check, repo):
    """Check that the repository only has branches which the configuration allows."""
    allowed = check.config.get('content', {}).get('branches', {}).get('allowed')
    if allowed is None:
        return
    status, branches = check.gh.get_all('repos/%s/branches' % repo['full_name'])
    if status != 200:
        check.unverifiable(repo, unreadable(status))
        return
    for branch in sorted(b['name'] for b in branches):
        if branch == repo.get('default_branch'):
            continue
        matches = [(rule, re.search(rule['pattern'], branch)) for rule in allowed]
        matches = [(rule, match) for rule, match in matches if match]
        if not matches:
            check.deviation(repo, 'The branch %s does not match any of the allowed branch names.' % show(branch))
            continue
        rule, match = matches[0]
        if rule.get('requires_open_issue'):
            check_branch_issue(check, repo, branch, match.group(1))


def check_branch_issue(check, repo, branch, number):
    """Check that the issue which a branch is named after exists and is still open."""
    status, issue = check.gh.get('repos/%s/issues/%s' % (repo['full_name'], number))
    if status in (404, 410):
        check.deviation(repo, 'The branch %s is named after the issue #%s which does not exist.' % (show(branch), number))
    elif status != 200 or not isinstance(issue, dict):
        check.unverifiable(repo, 'The issue #%s of the branch %s is not readable. %s'
                           % (number, show(branch), unreadable(status)))
    elif 'pull_request' in issue:
        check.deviation(repo, 'The branch %s is named after #%s which is a pull request and not an issue.'
                        % (show(branch), number))
    elif issue.get('state') != 'open':
        check.deviation(repo, 'The branch %s still exists although the issue #%s is closed. Delete the branch.'
                        % (show(branch), number))


def main():
    check = Check('Branches')
    for repo in check.repositories():
        check_branches(check, repo)
    return check.finish()


if __name__ == '__main__':
    sys.exit(main())
