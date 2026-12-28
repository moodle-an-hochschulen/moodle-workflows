#!/usr/bin/env python3
#
# Check the security settings of public Moodle plugin repositories against the housekeeping configuration.

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', 'lib'))
from housekeeping import Check, show, unreadable  # noqa: E402


def check_security(check, repo):
    """Check the security settings of the repository."""
    expected = check.config.get('security', {}).get('public')
    if not expected:
        return
    base = 'repos/' + repo['full_name']

    if 'configuration_status' in expected:
        wanted = check.config['security'].get('configuration', {}).get('name')
        status, data = check.gh.get(base + '/code-security-configuration')
        if status == 200 and isinstance(data, dict):
            actual_name = (data.get('configuration') or {}).get('name')
            if actual_name != wanted:
                check.deviation(repo, 'The attached security configuration is %s instead of %s.'
                                % (show(actual_name), show(wanted)))
            elif data.get('status') != expected['configuration_status']:
                check.deviation(repo, 'The security configuration %s has the status %s instead of %s. '
                                'Attach it to the repository again.'
                                % (show(wanted), show(data.get('status')), show(expected['configuration_status'])))
        elif status in (204, 404):
            check.deviation(repo, 'The security configuration %s is not attached.' % show(wanted))
        else:
            check.unverifiable(repo, 'The security configuration is not readable. ' + unreadable(status))

    analysis = repo.get('security_and_analysis')
    for key in ('secret_scanning', 'secret_scanning_push_protection', 'dependabot_security_updates'):
        if key not in expected:
            continue
        if not isinstance(analysis, dict) or key not in analysis:
            check.unverifiable(repo, 'The setting %s is not readable with this token.' % key)
            continue
        enabled = analysis[key].get('status') == 'enabled'
        if enabled != expected[key]:
            check.deviation(repo, '%s is %s.' % (key, 'enabled' if enabled else 'disabled'))

    if 'dependabot_alerts' in expected:
        status, _ = check.gh.get(base + '/vulnerability-alerts')
        if status not in (204, 404):
            check.unverifiable(repo, 'The setting dependabot_alerts is not readable. ' + unreadable(status))
        elif (status == 204) != expected['dependabot_alerts']:
            check.deviation(repo, 'dependabot_alerts is %s.' % ('enabled' if status == 204 else 'disabled'))

    if 'private_vulnerability_reporting' in expected:
        status, data = check.gh.get(base + '/private-vulnerability-reporting')
        if status != 200 or not isinstance(data, dict):
            check.unverifiable(repo, 'The setting private_vulnerability_reporting is not readable. ' + unreadable(status))
        elif bool(data.get('enabled')) != expected['private_vulnerability_reporting']:
            check.deviation(repo, 'private_vulnerability_reporting is %s.'
                            % ('enabled' if data.get('enabled') else 'disabled'))


def main():
    check = Check('Security settings')
    for repo in check.repositories():
        check_security(check, repo)
    return check.finish()


if __name__ == '__main__':
    sys.exit(main())
