#!/usr/bin/env python3
#
# Find the public Moodle plugin repositories of a Github organization which are under housekeeping.
#
# A repository is under housekeeping if it carries the topic or contains the marker file which the
# housekeeping configuration names. Private repositories are neither read nor mentioned, archived
# repositories are skipped unless the configuration includes them.
#
# The marker file is the caller of the moodle-housekeeper workflow. The workflow collection contains
# the reusable moodle-housekeeper workflow itself at the very same path. This file is not a caller,
# so it does not put the repository of the workflow collection under housekeeping.
#
# The repositories are handed over to the following checks as the step output "repositories".
#
# Expected environment variables, in addition to the ones of all housekeeping checks:
#   ORG  The name of the organization

import os
import re
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', 'lib'))
from housekeeping import Check, show, unreadable  # noqa: E402


def main():
    check = Check('Repositories')
    org = check.require('ORG')
    scope = check.config.get('scope', {})
    marker_file = scope.get('marker_file')
    expected_topic = scope.get('expected_topic')

    # Only public repositories are requested, private repositories are never touched.
    status, repos = check.gh.get_all('orgs/%s/repos?type=public' % org)
    if status != 200:
        check.abort('The repositories of %s could not be listed (HTTP %s).' % (org, status))

    found = []
    for repo in sorted(repos, key=lambda r: r['name']):
        if repo.get('visibility') != 'public' or repo.get('private'):
            continue
        if repo.get('archived') and not scope.get('include_archived', False):
            continue
        if expected_topic and expected_topic in (repo.get('topics') or []):
            found.append(repo['full_name'])
        elif marker_file:
            status, content = check.gh.get_file(repo['full_name'], marker_file)
            if status == 200:
                if not re.search(r'^\s*workflow_call\s*:', content, re.MULTILINE):
                    found.append(repo['full_name'])
            elif status != 404:
                check.unverifiable(repo, 'The file %s is not readable. %s' % (show(marker_file), unreadable(status)))
    if not found:
        check.abort('There is no public repository of %s which is under housekeeping.' % org)

    for full_name in found:
        print(full_name)
    output = os.environ.get('GITHUB_OUTPUT')
    if output:
        with open(output, 'a', encoding='utf-8') as handle:
            handle.write('repositories=%s\n' % ' '.join(found))

    check.multiple = True
    check.heading = '# Housekeeping report for ' + org
    check.introduction = '%d public repositories are checked.' % len(found)
    check.quiet = True
    return check.finish()


if __name__ == '__main__':
    sys.exit(main())
