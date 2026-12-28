#!/usr/bin/env python3
#
# Check that the repository which runs the moodle-janitor workflow protects the private key of the
# housekeeping Github App of the organization.
#
# The private key is stored in an environment of this repository. Everyone who is able to change the
# workflow on a branch which this environment accepts is able to use the private key. So the default
# branch has to be protected against changes by others than admins, and the environment has to be
# restricted to the default branch.
#
# The expected protection is fixed in here. It is not taken from the housekeeping configuration, as
# the configuration is stored in the very repository to protect.
#
# Expected environment variables, in addition to GH_TOKEN and REPOSITORIES of all housekeeping checks:
#   ENVIRONMENT  The name of the environment which holds the private key

import os
import sys
import urllib.parse

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', 'lib'))
from housekeeping import BYPASS_LIMITATION, Check, bypass_list, show, unreadable  # noqa: E402

# The rules which have to be active for the default branch: Nobody may push to it, merge into it,
# rewrite its history or delete it, unless they are allowed to bypass the rule.
REQUIRED_RULES = ('update', 'non_fast_forward', 'deletion')

# The ID which Github uses for the repository role admin in the bypass list of a ruleset.
ADMIN_ROLE_ACTOR_ID = 5


def admins_only(actor):
    """Return whether the given entry of a bypass list only lets admins bypass."""
    if actor.get('actor_type') == 'OrganizationAdmin':
        return True
    return actor.get('actor_type') == 'RepositoryRole' and actor.get('actor_id') == ADMIN_ROLE_ACTOR_ID


def read_ruleset(check, repo, ruleset_id):
    """Return the name of the given ruleset and whether only admins may bypass it (None if this is not readable)."""
    status, ruleset = check.gh.get('repos/%s/rulesets/%s' % (repo['full_name'], ruleset_id))
    if status != 200 or not isinstance(ruleset, dict):
        return 'with the ID %s' % ruleset_id, None
    name = show(ruleset.get('name'))
    actors, count = bypass_list(check.gh, repo, ruleset)
    if count is None:
        return name, None
    if actors is None:
        # Who is on the bypass list is not readable with this token. A bypass list with a single entry is taken
        # as the admin role, a longer one can not be judged.
        check.limitation = BYPASS_LIMITATION + ' A bypass list with a single entry is taken as the repository admin role.'
        return name, True if count <= 1 else None
    return name, all(admins_only(actor) for actor in actors)


def check_branch(check, repo):
    """Check that the default branch may only be changed by admins.

    The rules may be spread over several rulesets, and the same rule may be part of more than one
    ruleset. A rule protects the branch if at least one of its rulesets can only be bypassed by admins.
    """
    branch = repo['default_branch']
    status, rules = check.gh.get_all('repos/%s/rules/branches/%s'
                                     % (repo['full_name'], urllib.parse.quote(branch, safe='')))
    if status != 200:
        check.unverifiable(repo, 'The rules for the branch %s are not readable. %s' % (show(branch), unreadable(status)))
        return
    rulesets = {}
    for rule in rules:
        if rule.get('type') in REQUIRED_RULES and rule.get('ruleset_id') not in rulesets:
            rulesets[rule['ruleset_id']] = read_ruleset(check, repo, rule['ruleset_id'])
    missing, bypassable, unknown, concerned = [], [], [], set()
    for rule_type in REQUIRED_RULES:
        sources = [rulesets[rule['ruleset_id']] for rule in rules if rule.get('type') == rule_type]
        if not sources:
            missing.append(rule_type)
        elif any(state is True for _, state in sources):
            continue
        elif any(state is None for _, state in sources):
            unknown.append(rule_type)
            concerned.update(name for name, state in sources if state is None)
        else:
            bypassable.append(rule_type)
            concerned.update(name for name, _ in sources)
    if missing:
        check.deviation(repo, 'The branch %s is not protected by a ruleset with the rule(s) %s. Everyone with write '
                              'access to the repository is able to change the workflow and to use the private key.'
                        % (show(branch), ', '.join(show(rule_type) for rule_type in missing)))
    if bypassable:
        check.deviation(repo, 'The rule(s) %s for the branch %s can be bypassed by others than admins. Check the bypass '
                              'list of the ruleset(s) %s.'
                        % (', '.join(show(rule_type) for rule_type in bypassable), show(branch),
                           ', '.join(sorted(concerned))))
    if unknown:
        check.unverifiable(repo, 'Who is able to bypass the rule(s) %s for the branch %s: The bypass list of the '
                                 'ruleset(s) %s is not readable with this token.'
                           % (', '.join(show(rule_type) for rule_type in unknown), show(branch),
                              ', '.join(sorted(concerned))))


def check_environment(check, repo, environment):
    """Check that the environment which holds the private key only accepts the default branch."""
    branch = repo['default_branch']
    label = 'The environment %s' % show(environment)
    base = 'repos/%s/environments/%s' % (repo['full_name'], urllib.parse.quote(environment, safe=''))
    status, data = check.gh.get(base)
    if status == 404:
        check.deviation(repo, '%s does not exist.' % label)
        return
    if status != 200 or not isinstance(data, dict):
        check.unverifiable(repo, '%s is not readable. %s' % (label, unreadable(status)))
        return
    policy = data.get('deployment_branch_policy')
    advice = 'Restrict it to the branch %s, so that only workflow runs on this branch get the private key.' % show(branch)
    if policy is None:
        check.deviation(repo, '%s accepts all branches and tags. %s' % (label, advice))
        return
    if not policy.get('custom_branch_policies'):
        check.deviation(repo, '%s accepts all protected branches instead of selected branches. %s' % (label, advice))
        return
    status, data = check.gh.get(base + '/deployment-branch-policies?per_page=100')
    if status != 200 or not isinstance(data, dict):
        check.unverifiable(repo, 'The branches and tags which the environment %s accepts are not readable. %s'
                           % (show(environment), unreadable(status)))
        return
    accepted = [(entry.get('type') or 'branch', entry.get('name')) for entry in data.get('branch_policies', [])]
    if ('branch', branch) not in accepted:
        check.deviation(repo, '%s does not accept the branch %s.' % (label, show(branch)))
    for kind, name in accepted:
        if (kind, name) != ('branch', branch):
            check.deviation(repo, '%s also accepts the %s %s. %s' % (label, kind, show(name), advice))


def main():
    check = Check('Protection of the housekeeping repository', configured=False)
    environment = check.require('ENVIRONMENT')
    for repo in check.repositories():
        check_branch(check, repo)
        check_environment(check, repo, environment)
    return check.finish()


if __name__ == '__main__':
    sys.exit(main())
