#!/usr/bin/env python3
#
# Check the protection of the branches and tags of public Moodle plugin repositories against the
# housekeeping configuration: the rulesets including their bypass lists, and that classic branch
# protection rules do not exist anymore.

import os
import sys
import urllib.parse

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', 'lib'))
from housekeeping import BYPASS_LIMITATION, Check, bypass_list, show, unreadable  # noqa: E402

# The IDs which Github uses for the repository roles in the bypass list of a ruleset.
ROLE_ACTOR_IDS = {'maintain': 2, 'write': 4, 'admin': 5}


def resolve_users(check):
    """Look up the IDs of the users who are named in the bypass lists of the rulesets."""
    user_ids = {}
    for ruleset in check.config.get('rulesets', {}).get('public') or []:
        for actor in ruleset.get('bypass', []):
            login = actor.get('user')
            if not login or login in user_ids:
                continue
            status, data = check.gh.get('users/' + login)
            if status == 200 and isinstance(data, dict):
                user_ids[login] = data['id']
            else:
                check.unverifiable(None, 'The user %s from the bypass list was not found.' % show(login))
    return user_ids


def check_classic_branch_protection(check, repo):
    """Check that the repository does not have classic branch protection rules anymore."""
    if check.config.get('branch_protection', {}).get('classic') != 'absent':
        return
    status, _ = check.gh.get('repos/%s/branches/%s/protection'
                             % (repo['full_name'], urllib.parse.quote(repo['default_branch'], safe='')))
    if status == 200:
        check.deviation(repo, 'The branch %s still has a classic branch protection rule.' % show(repo['default_branch']))
        return
    if status != 404:
        check.unverifiable(repo, 'The classic branch protection rules are not readable. ' + unreadable(status))
        return
    data = check.gh.graphql('query($owner: String!, $name: String!) { repository(owner: $owner, name: $name) '
                            '{ branchProtectionRules(first: 100) { nodes { pattern } } } }',
                            {'owner': repo['owner']['login'], 'name': repo['name']})
    if data is None or not data.get('repository'):
        check.unverifiable(repo, 'The classic branch protection rules are not readable via GraphQL.')
        return
    for rule in data['repository']['branchProtectionRules']['nodes']:
        check.deviation(repo, 'There is still a classic branch protection rule for the pattern %s.' % show(rule['pattern']))


def check_rulesets(check, repo, user_ids):
    """Check the rulesets of the repository."""
    expected = check.config.get('rulesets', {}).get('public')
    if expected is None:
        return
    base = 'repos/%s/rulesets' % repo['full_name']
    status, rulesets = check.gh.get_all(base + '?includes_parents=false')
    if status != 200:
        check.unverifiable(repo, 'The rulesets are not readable. ' + unreadable(status))
        return
    actual = {ruleset['name']: ruleset for ruleset in rulesets}
    for extra in sorted(set(actual) - set(ruleset['name'] for ruleset in expected)):
        check.deviation(repo, 'The ruleset %s is not part of the configuration.' % show(extra))
    for wanted in expected:
        label = 'Ruleset %s' % show(wanted['name'])
        if wanted['name'] not in actual:
            check.deviation(repo, '%s is missing.' % label)
            continue
        status, ruleset = check.gh.get('%s/%s' % (base, actual[wanted['name']]['id']))
        if status != 200 or not isinstance(ruleset, dict):
            check.unverifiable(repo, '%s is not readable. %s' % (label, unreadable(status)))
            continue
        for key in ('target', 'enforcement'):
            if ruleset.get(key) != wanted[key]:
                check.deviation(repo, '%s: %s is %s instead of %s.' % (label, key, show(ruleset.get(key)), show(wanted[key])))
        refs = (ruleset.get('conditions') or {}).get('ref_name') or {}
        if sorted(refs.get('include', [])) != sorted(wanted['include']):
            check.deviation(repo, '%s: It applies to %s instead of %s.'
                            % (label, show(sorted(refs.get('include', []))), show(sorted(wanted['include']))))
        if refs.get('exclude'):
            check.deviation(repo, '%s: It excludes %s.' % (label, show(refs['exclude'])))
        actual_rules = {rule['type']: rule.get('parameters') or {} for rule in ruleset.get('rules', [])}
        wanted_rules = {rule['type']: rule.get('parameters') or {} for rule in wanted['rules']}
        for rule in sorted(set(wanted_rules) - set(actual_rules)):
            check.deviation(repo, '%s: The rule %s is missing.' % (label, show(rule)))
        for rule in sorted(set(actual_rules) - set(wanted_rules)):
            check.deviation(repo, '%s: The rule %s is not part of the configuration.' % (label, show(rule)))
        for rule in sorted(set(actual_rules) & set(wanted_rules)):
            for key, value in wanted_rules[rule].items():
                if actual_rules[rule].get(key) != value:
                    check.deviation(repo, '%s: The rule %s has %s set to %s instead of %s.'
                                    % (label, show(rule), key, show(actual_rules[rule].get(key)), show(value)))
        actors, count = bypass_list(check.gh, repo, ruleset)
        if count is None:
            check.unverifiable(repo, '%s: The bypass list is not readable with this token.' % label)
            continue
        if actors is None:
            check.limitation = BYPASS_LIMITATION
            if count != len(wanted.get('bypass', [])):
                check.deviation(repo, '%s: The bypass list has %d entries instead of %d.'
                                % (label, count, len(wanted.get('bypass', []))))
            continue
        wanted_bypass = set()
        for actor in wanted.get('bypass', []):
            if 'role' in actor:
                wanted_bypass.add(('RepositoryRole', ROLE_ACTOR_IDS[actor['role']]))
            elif actor['user'] in user_ids:
                wanted_bypass.add(('User', user_ids[actor['user']]))
        actual_bypass = set((actor['actor_type'], actor['actor_id']) for actor in actors)
        if actual_bypass != wanted_bypass:
            check.deviation(repo, '%s: The bypass list is %s instead of %s.'
                            % (label, show(sorted(map(list, actual_bypass))), show(sorted(map(list, wanted_bypass)))))
        for actor in actors:
            if actor.get('bypass_mode') != 'always':
                check.deviation(repo, '%s: A bypass actor has the mode %s instead of "always".'
                                % (label, show(actor.get('bypass_mode'))))


def main():
    check = Check('Rulesets and branch protection')
    user_ids = resolve_users(check)
    for repo in check.repositories():
        check_classic_branch_protection(check, repo)
        check_rulesets(check, repo, user_ids)
    return check.finish()


if __name__ == '__main__':
    sys.exit(main())
