#!/usr/bin/env python3
#
# Check that Moodle plugin repositories contain the housekeeper workflow, that it is enabled and that
# its last run succeeded.
#
# The housekeeper workflow is the check which a repository runs on itself. It covers what can not be
# seen from outside, so its result is taken over into the report of the organization.
#
# The housekeeping configuration says in housekeeper.mode what a finding of this check means: With "enforce",
# which is the default, it is a deviation. With "report", it is shown in the report, but it does not let the
# check fail.

import os
import sys
import urllib.parse

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', 'lib'))
from housekeeping import Check, show, unreadable  # noqa: E402


# The modes of this check and how each of them records a finding.
MODES = {'enforce': Check.deviation, 'report': Check.note}


def failed_steps(check, base, run):
    """Return the names of the steps which failed in the given workflow run, as far as they are readable."""
    status, data = check.gh.get('%s/actions/runs/%s/jobs?per_page=100' % (base, run.get('id')))
    if status != 200 or not isinstance(data, dict):
        return []
    return [step.get('name') for job in data.get('jobs') or [] for step in job.get('steps') or []
            if step.get('conclusion') == 'failure']


def check_workflow(check, repo, workflow_file):
    """Check the housekeeper workflow of the repository."""
    mode = (check.config_for(repo).get('housekeeper') or {}).get('mode', 'enforce')
    if mode not in MODES:
        check.abort('The mode %s in `housekeeper.mode` of the configuration is unknown. Allowed are: %s'
                    % (show(mode), ', '.join(MODES)))

    def finding(text):
        MODES[mode](check, repo, text)

    base = 'repos/' + repo['full_name']
    status, _ = check.gh.get('%s/contents/%s' % (base, urllib.parse.quote(workflow_file)))
    if status == 404:
        finding('The repository does not contain the file %s yet.' % show(workflow_file))
        return
    if status != 200:
        check.unverifiable(repo, 'The file %s is not readable. %s' % (show(workflow_file), unreadable(status)))
        return
    status, data = check.gh.get(base + '/actions/workflows?per_page=100')
    if status != 200 or not isinstance(data, dict):
        check.unverifiable(repo, 'The workflows are not readable. ' + unreadable(status))
        return
    workflows = [workflow for workflow in data.get('workflows', []) if workflow.get('path') == workflow_file]
    if not workflows:
        finding('The file %s exists, but Github does not know it as a workflow.' % show(workflow_file))
        return
    workflow = workflows[0]
    if workflow.get('state') != 'active':
        finding('The workflow %s has the state %s. Enable it again.'
                % (show(workflow_file), show(workflow.get('state'))))
        return
    status, runs = check.gh.get('%s/actions/workflows/%s/runs?status=completed&per_page=1' % (base, workflow['id']))
    if status != 200 or not isinstance(runs, dict):
        check.unverifiable(repo, 'The runs of the workflow are not readable. ' + unreadable(status))
        return
    if not runs.get('workflow_runs'):
        finding('The workflow %s has not run yet.' % show(workflow_file))
        return
    run = runs['workflow_runs'][0]
    if run.get('conclusion') != 'success':
        steps = failed_steps(check, base, run)
        finding('The [last run](%s) of the workflow ended with %s.%s'
                % (run.get('html_url'), show(run.get('conclusion')),
                   ' Failed steps: %s.' % ', '.join(steps) if steps else ''))


def main():
    check = Check('Housekeeper workflow')
    workflow_file = check.config.get('scope', {}).get('marker_file')
    for repo in check.repositories():
        if workflow_file:
            check_workflow(check, repo, workflow_file)
    return check.finish()


if __name__ == '__main__':
    sys.exit(main())
