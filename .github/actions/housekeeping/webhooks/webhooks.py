#!/usr/bin/env python3
#
# Check that Moodle plugin repositories do not have any webhook, if the housekeeping configuration forbids them.
#
# The report may be public and the URL of a webhook may contain a secret, so only the number of webhooks is
# reported and not where they point to.

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', 'lib'))
from housekeeping import Check, unreadable  # noqa: E402


def webhooks_forbidden(check):
    """Return whether the configuration forbids webhooks. Without the setting, the webhooks are not checked."""
    expected = check.config.get('webhooks')
    if expected is None:
        return False
    if not isinstance(expected, dict) or not isinstance(expected.get('allowed', True), bool):
        check.abort('`webhooks.allowed` in the configuration is neither true nor false.')
    return not expected.get('allowed', True)


def check_webhooks(check, repo):
    """Check that the repository does not have any webhook."""
    status, hooks = check.gh.get_all('repos/%s/hooks' % repo['full_name'])
    if status != 200:
        check.unverifiable(repo, unreadable(status))
        return
    # The log shows how many webhooks the token was able to see.
    print('  %d webhook(s) read.' % len(hooks))
    if hooks:
        active = len([hook for hook in hooks if hook.get('active')])
        check.deviation(repo, 'The repository has %d webhook(s), %d of them active, but webhooks are not allowed.'
                        % (len(hooks), active))


def main():
    check = Check('Webhooks')
    if not webhooks_forbidden(check):
        check.introduction = 'The configuration does not forbid webhooks, so they were not checked.'
        check.quiet = True
        return check.finish()
    for repo in check.repositories():
        check_webhooks(check, repo)
    return check.finish()


if __name__ == '__main__':
    sys.exit(main())
