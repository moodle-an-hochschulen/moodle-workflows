#!/usr/bin/env python3
#
# Check the releases of Moodle plugin repositories against the housekeeping configuration:
#
# * Changes which are listed as unreleased in CHANGES.md must not stay unreleased for longer than the
#   configured number of days.
# * The newest release tag of each Moodle release has to be released successfully by the release workflow.
#   This only applies to a public repository whose plugin is published in the Moodle Marketplace.
#
# Both rules look at the default branch and at every release branch whose content is checked. The newest
# release tag of a release branch is the newest tag of its Moodle release, e.g. the newest tag which starts
# with v5.2 on MOODLE_502_STABLE. The newest release tag of the default branch is the newest release tag of all.

import datetime
import os
import re
import sys
import urllib.parse

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', 'lib'))
from housekeeping import Check, release_number, show, unreadable  # noqa: E402

# The file which holds the changelog of a plugin, and the heading of its section for unreleased changes.
CHANGES_FILE = 'CHANGES.md'
UNRELEASED = 'Unreleased'
# The date of an entry of a release section: "* YYYY-MM-DD - Description".
CHANGES_DATE = re.compile(r'\*\s*([0-9]{4}-[0-9]{2}-[0-9]{2})\b')
# Github does not keep the runs of a workflow forever. So a release tag without any run of the release workflow
# is only reported if the tag is not older than this number of days.
RUN_EXPECTED_DAYS = 90


def today():
    """Return the current day."""
    return datetime.datetime.now(datetime.timezone.utc).date()


def parse_day(text):
    """Return the day which a text like 2026-12-10 or 2026-12-10T09:30:00Z names, or None."""
    try:
        return datetime.date.fromisoformat((text or '')[:10])
    except ValueError:
        return None


def version_key(tag):
    """Return a key to sort release tags like v5.3-r10 by their numbers."""
    return [int(number) for number in re.findall(r'[0-9]+', tag)]


def settings(check):
    """Return the configured number of days and the configured release workflow, each None if its rule is off."""
    expected = check.config.get('content', {}).get('releases') or {}
    if not isinstance(expected, dict):
        check.abort('`content.releases` in the configuration is not a mapping.')
    max_days = expected.get('unreleased_max_days')
    if max_days is not None and (isinstance(max_days, bool) or not isinstance(max_days, int) or max_days < 0):
        check.abort('`content.releases.unreleased_max_days` in the configuration is not a number of days.')
    workflow = expected.get('workflow')
    if workflow is not None and (not isinstance(workflow, str) or not workflow):
        check.abort('`content.releases.workflow` in the configuration is not the file name of a workflow.')
    return max_days, workflow


def newest_tags(check, repo):
    """Return the checked branches of the repository, each as (place, newest release tag or None), or None."""
    pattern = (check.config.get('content', {}).get('tags') or {}).get('release_pattern')
    status, tags = check.gh.get_all('repos/%s/tags' % repo['full_name'])
    if status != 200:
        check.unverifiable(repo, 'The tags are not readable. ' + unreadable(status))
        return None
    # Without a naming scheme for release tags, every tag is taken as a release.
    releases = [tag['name'] for tag in tags if not pattern or re.search(pattern, tag['name'])]
    found = []
    for place in check.places(repo):
        number = release_number(place.branch.name)
        own = [tag for tag in releases if number is None or tuple(version_key(tag)[:2]) == number]
        found.append((place, max(own, key=version_key) if own else None))
    return found


def unreleased_days(changes):
    """Return the days of the entries in the topmost section of CHANGES.md if it lists unreleased changes.

    The result is None if there is no such section or if it is empty, and a list of the days which could be read
    from its entries otherwise.
    """
    lines = None
    for line in changes.splitlines():
        match = re.match(r'###[ \t]+(.+?)[ \t]*$', line)
        if match and lines is not None:
            break
        if match:
            if match.group(1) != UNRELEASED:
                return None
            lines = []
        elif lines is not None:
            lines.append(line)
    # A line which is not indented starts an entry, an indented line continues the entry above it.
    entries = [line for line in lines or [] if line.strip() and line[0] not in ' \t']
    if not entries:
        return None
    dates = (CHANGES_DATE.match(line) for line in entries)
    return [day for day in (parse_day(match.group(1)) for match in dates if match) if day]


def check_unreleased(check, place, newest, max_days):
    """Check that the changes which CHANGES.md lists as unreleased on a branch are not too old.

    Changes only count as unreleased if they are listed in CHANGES.md and if there are commits on the branch
    after its newest release tag. A branch which nothing has been released from yet is not checked.
    """
    if not newest:
        return
    status, changes = check.read(place, CHANGES_FILE)
    # A missing file is reported by the checks of CHANGES.md.
    if status == 404:
        return
    if status != 200:
        check.unverifiable(place, 'The file %s is not readable. %s' % (show(CHANGES_FILE), unreadable(status)))
        return
    days = unreleased_days(changes)
    if days is None:
        return
    if not days:
        check.unverifiable(place, 'The entries in the section %s of %s do not carry a date, so it is unknown how long '
                           'these changes have been unreleased.' % (show(UNRELEASED), show(CHANGES_FILE)))
        return
    oldest = min(days)
    if (today() - oldest).days <= max_days:
        return
    repo = place.repo
    status, compared = check.gh.get('repos/%s/compare/%s...%s' % (repo['full_name'], urllib.parse.quote(newest, safe=''),
                                                                urllib.parse.quote(place.branch.name, safe='')))
    if status != 200 or not isinstance(compared, dict):
        check.unverifiable(place, 'The commits after the release tag %s are not readable. %s' % (show(newest), unreadable(status)))
        return
    if not compared.get('ahead_by'):
        return
    check.deviation(place, 'The section %s in %s lists changes since %s which were committed after the newest release %s and '
                    'which have not been released yet. Changes have to be released within %d day(s).'
                    % (show(UNRELEASED), show(CHANGES_FILE), oldest.isoformat(), show(newest), max_days))


def check_released(check, place, newest, workflow):
    """Check that the release workflow succeeded for the newest release tag of a branch."""
    repo = place.repo
    status, data = check.gh.get('repos/%s/actions/workflows/%s/runs?branch=%s&per_page=100'
                                % (repo['full_name'], urllib.parse.quote(workflow, safe=''), urllib.parse.quote(newest, safe='')))
    if status != 200 or not isinstance(data, dict):
        check.unverifiable(place, 'The runs of the workflow %s for the release tag %s are not readable. %s'
                           % (show(workflow), show(newest), unreadable(status)))
        return
    # The runs are delivered newest first. A run belongs to the tag if it was started for the tag: by pushing
    # the tag, by running its failed jobs again or by starting the workflow manually with the tag as its ref.
    runs = [run for run in data.get('workflow_runs') or [] if run.get('head_branch') == newest]
    if any(run.get('conclusion') == 'success' for run in runs):
        return
    if any(run.get('status') != 'completed' for run in runs):
        print('    The workflow %s is still running for %s.' % (workflow, newest))
        return
    if runs:
        check.deviation(place, 'The workflow %s did not succeed for the newest release tag %s. Its last run from %s ended with %s.'
                        % (show(workflow), show(newest), (runs[0].get('created_at') or '')[:10], show(runs[0].get('conclusion'))))
        return
    # Without any run, the tag is only expected to have one as long as Github certainly still keeps its runs.
    status, commit = check.gh.get('repos/%s/commits/%s' % (repo['full_name'], urllib.parse.quote(newest, safe='')))
    day = None
    if status == 200 and isinstance(commit, dict):
        day = parse_day(((commit.get('commit') or {}).get('committer') or {}).get('date'))
    if day is None:
        check.unverifiable(place, 'There is no run of the workflow %s for the newest release tag %s, and the date of the tag '
                           'is not readable. %s' % (show(workflow), show(newest), unreadable(status)))
    elif (today() - day).days <= RUN_EXPECTED_DAYS:
        check.deviation(place, 'There is no run of the workflow %s for the newest release tag %s, which is from %s.'
                        % (show(workflow), show(newest), day.isoformat()))
    else:
        print('    No run of the workflow %s for %s from %s, which is too old to expect one.' % (workflow, newest, day.isoformat()))


def check_releases(check, repo, max_days, workflow):
    """Check the releases of the repository."""
    found = newest_tags(check, repo)
    if found is None:
        return
    if max_days is not None:
        for place, newest in found:
            check_unreleased(check, place, newest, max_days)
    if workflow is None:
        return
    # Only a plugin which is published in the Moodle Marketplace is released there by the release workflow.
    publication, status = check.publication(repo)
    if publication == 'private':
        print('  The repository is private, so its release tags are not expected to be released.')
        return
    if publication == 'unpublished':
        print('  The plugin is not published in the Moodle Marketplace, so its release tags are not expected to be released.')
        return
    if publication is None:
        check.unverifiable(repo, 'The Moodle Marketplace did not tell whether the plugin is published there (%s), so it is '
                           'not known whether its release tags are expected to be released.'
                           % ('HTTP %s' % status if status else 'no answer'))
        return
    # The default branch shares its newest release tag with the newest release branch. The tag is looked at once,
    # and a finding is recorded for the release branch.
    seen = set()
    for place, newest in sorted(found, key=lambda item: item[0].branch.name == repo.get('default_branch')):
        if newest and newest not in seen:
            seen.add(newest)
            check_released(check, place, newest, workflow)


def main():
    check = Check('Releases')
    max_days, workflow = settings(check)
    if max_days is None and workflow is None:
        check.introduction = 'The configuration does not contain any rule for the releases, so they were not checked.'
        check.quiet = True
        return check.finish()
    for repo in check.repositories():
        check_releases(check, repo, max_days, workflow)
    return check.finish()


if __name__ == '__main__':
    sys.exit(main())
