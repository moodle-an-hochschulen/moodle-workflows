#!/usr/bin/env python3
#
# Check the general settings of Moodle plugin repositories (features, merge options, default branch,
# description) against the housekeeping configuration.
#
# Expected environment variables, in addition to the ones of all housekeeping checks:
#   SKIP_UNREADABLE  Whether settings which the token is not able to read are skipped silently ("true")
#                    instead of being reported as not checkable ("false", the default)

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', 'lib'))
from housekeeping import Check, show  # noqa: E402


# The REST API only delivers these settings to tokens with write access to the repository. The GraphQL API
# delivers them, under these names, to every token which is able to read the repository.
GRAPHQL_SETTINGS = {
    'allow_squash_merge': 'squashMergeAllowed',
    'allow_merge_commit': 'mergeCommitAllowed',
    'allow_rebase_merge': 'rebaseMergeAllowed',
    'allow_auto_merge': 'autoMergeAllowed',
    'allow_update_branch': 'allowUpdateBranch',
    'delete_branch_on_merge': 'deleteBranchOnMerge',
    'squash_merge_commit_title': 'squashMergeCommitTitle',
    'squash_merge_commit_message': 'squashMergeCommitMessage',
    'merge_commit_title': 'mergeCommitTitle',
    'merge_commit_message': 'mergeCommitMessage',
}


def read_via_graphql(check, repo, keys):
    """Return the given settings of the repository as far as the GraphQL API delivers them."""
    fields = [GRAPHQL_SETTINGS[key] for key in keys if key in GRAPHQL_SETTINGS]
    if not fields:
        return {}
    data = check.gh.graphql('query($owner: String!, $name: String!) { repository(owner: $owner, name: $name) { %s } }'
                            % ' '.join(fields), {'owner': repo['owner']['login'], 'name': repo['name']})
    if data is None or not data.get('repository'):
        return {}
    return {key: data['repository'][GRAPHQL_SETTINGS[key]] for key in keys
            if key in GRAPHQL_SETTINGS and data['repository'].get(GRAPHQL_SETTINGS[key]) is not None}


def check_settings(check, repo, skip_unreadable):
    """Check the general settings of the repository."""
    visibility = 'private' if repo.get('private') else 'public'
    expected = dict(check.config.get('repository', {}).get('all', {}))
    expected.update(check.config.get('repository', {}).get(visibility, {}))
    missing = [key for key in expected if key not in repo]
    if missing:
        repo = dict(repo, **read_via_graphql(check, repo, missing))
    for key, value in expected.items():
        if key not in repo:
            if not skip_unreadable:
                check.unverifiable(repo, 'The setting %s is not readable with this token.' % key)
            continue
        actual = repo[key]
        # Github delivers an empty homepage either as empty string or as null.
        if key == 'homepage' and actual is None:
            actual = ''
        if actual != value:
            check.deviation(repo, '%s is %s instead of %s.' % (key, show(actual), show(value)))
    # Settings which have to be set, whatever their value is.
    for key in check.config.get('repository', {}).get('required', []):
        if not str(repo.get(key) or '').strip():
            check.deviation(repo, '%s is empty.' % key)


def main():
    check = Check('Repository settings')
    skip_unreadable = os.environ.get('SKIP_UNREADABLE', 'false') == 'true'
    for repo in check.repositories():
        check_settings(check, repo, skip_unreadable)
    return check.finish()


if __name__ == '__main__':
    sys.exit(main())
