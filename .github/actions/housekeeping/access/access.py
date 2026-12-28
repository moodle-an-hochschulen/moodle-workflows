#!/usr/bin/env python3
#
# Check the roles of the users and of the teams who are entered at Moodle plugin repositories against the
# housekeeping configuration.
#
# The report may be public and teams may be secret, so only the number of users and teams is reported and
# not their names.

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', 'lib'))
from housekeeping import Check, show, unreadable  # noqa: E402

# The ranks of the repository roles, to compare a role with the allowed maximum.
# The API calls the read role pull and the write role push.
ROLE_RANKS = {'read': 1, 'pull': 1, 'triage': 2, 'moderate': 3, 'write': 4, 'push': 4, 'maintain': 5, 'admin': 6}

# The kinds of entries of a repository: The key of the allowed maximum in the configuration, the API path
# which lists the entries, the field of an entry which holds the name of its role and the wording for the report.
ENTRIES = (
    ('direct_collaborators_max_role', 'collaborators?affiliation=direct', 'role_name', 'directly entered user(s)'),
    ('teams_max_role', 'teams', 'permission', 'team(s)'),
)


def rank(role, permissions):
    """Return the rank of the role of an entry."""
    if role in ROLE_RANKS:
        return ROLE_RANKS[role]
    # A role with an unknown name is a custom role. It is ranked by the highest standard role which it includes.
    included = [ROLE_RANKS[name] for name, granted in (permissions or {}).items() if granted and name in ROLE_RANKS]
    return max(included, default=max(ROLE_RANKS.values()))


def check_access(check, repo):
    """Check the users and the teams who are entered at the repository."""
    for key, path, field, wording in ENTRIES:
        maximum = check.config_for(repo).get('access', {}).get(key)
        if not maximum:
            continue
        if maximum not in ROLE_RANKS:
            check.abort('The role %s in `access.%s` of the configuration is unknown.' % (show(maximum), key))
        status, entries = check.gh.get_all('repos/%s/%s' % (repo['full_name'], path))
        if status != 200:
            check.unverifiable(repo, unreadable(status))
            continue
        # The log shows how many entries the token was able to see, as a token may not be shown all of them.
        print('  %d %s read.' % (len(entries), wording))
        above = [e for e in entries if rank(e.get(field), e.get('permissions')) > ROLE_RANKS[maximum]]
        if above:
            check.deviation(repo, '%d %s have a higher role than %s.' % (len(above), wording, show(maximum)))


def main():
    check = Check('Access')
    for repo in check.repositories():
        check_access(check, repo)
    return check.finish()


if __name__ == '__main__':
    sys.exit(main())
