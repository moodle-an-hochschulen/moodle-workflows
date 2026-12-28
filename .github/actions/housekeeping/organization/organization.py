#!/usr/bin/env python3
#
# Check the code security configuration of a Github organization against the housekeeping configuration.
#
# Expected environment variables, in addition to the ones of all housekeeping checks:
#   ORG  The name of the organization

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', 'lib'))
from housekeeping import Check, show, unreadable  # noqa: E402


def check_security_configuration(check, org):
    """Check the code security configuration of the organization."""
    expected = check.config.get('security', {}).get('configuration')
    if not expected:
        return
    status, configurations = check.gh.get_all('orgs/%s/code-security/configurations' % org)
    if status != 200:
        check.unverifiable(None, unreadable(status))
        return
    found = [c for c in configurations if c.get('name') == expected['name'] and c.get('target_type') == 'organization']
    if not found:
        check.deviation(None, 'There is no configuration named %s.' % show(expected['name']))
        return
    actual = found[0]
    for key in ('description', 'enforcement'):
        if key in expected and actual.get(key) != expected[key]:
            check.deviation(None, '%s is %s instead of %s.' % (key, show(actual.get(key)), show(expected[key])))
    for key, value in expected.get('settings', {}).items():
        if actual.get(key) != value:
            check.deviation(None, '%s is %s instead of %s.' % (key, show(actual.get(key)), show(value)))
    if 'default_for_new_repos' in expected:
        status, defaults = check.gh.get('orgs/%s/code-security/configurations/defaults' % org)
        if status != 200 or not isinstance(defaults, list):
            check.unverifiable(None, 'The defaults for new repositories are not readable. ' + unreadable(status))
        else:
            default = [d.get('default_for_new_repos') for d in defaults
                       if (d.get('configuration') or {}).get('id') == actual.get('id')]
            if default != [expected['default_for_new_repos']]:
                check.deviation(None, 'The configuration is not the default for new %s repositories.'
                                % expected['default_for_new_repos'])


def main():
    check = Check('Security configuration of the organization')
    check_security_configuration(check, check.require('ORG'))
    return check.finish()


if __name__ == '__main__':
    sys.exit(main())
