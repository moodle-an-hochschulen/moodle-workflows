#!/usr/bin/env python3
#
# Check the topics of Moodle plugin repositories against the housekeeping configuration: The required
# topics have to be set, other topics than the required and the optional ones are not allowed, and a
# temporary topic is only allowed until the given number of months after the first release of the plugin.

import datetime
import os
import re
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', 'lib'))
from housekeeping import Check, plugin_type, show  # noqa: E402

# The tags of a repository, each with the date when it was set. A tag which was set with a message of its own
# (an annotated tag) knows this date. A plain tag does not, so the date of the commit which it points to is taken.
TAGS_QUERY = '''query($owner: String!, $name: String!, $cursor: String) {
  repository(owner: $owner, name: $name) {
    refs(refPrefix: "refs/tags/", first: 100, after: $cursor) {
      pageInfo { hasNextPage endCursor }
      nodes {
        name
        target {
          ... on Commit { committedDate }
          ... on Tag { tagger { date } target { ... on Commit { committedDate } } }
        }
      }
    }
  }
}'''


def now():
    """Return the current time."""
    return datetime.datetime.now(datetime.timezone.utc)


def parse_date(text):
    """Return the time which Github names in a text like 2026-12-10T09:30:00Z, or None."""
    if not text:
        return None
    try:
        date = datetime.datetime.fromisoformat(text.replace('Z', '+00:00'))
    except ValueError:
        return None
    return date if date.tzinfo else date.replace(tzinfo=datetime.timezone.utc)


def add_months(date, months):
    """Return the time the given number of months later. The 30th of November plus three months is the 28th of February."""
    index = date.year * 12 + date.month - 1 + months
    year, month = index // 12, index % 12 + 1
    following = datetime.date(year + month // 12, month % 12 + 1, 1)
    last_day = (following - datetime.timedelta(days=1)).day
    return date.replace(year=year, month=month, day=min(date.day, last_day))


def version_key(tag):
    """Return a key to sort release tags like v5.3-r10 by their numbers."""
    return [int(number) for number in re.findall(r'[0-9]+', tag)]


def release_tags(check, repo):
    """Return the release tags of the repository as a list of (name, date), or None if they are not readable.

    The date of a tag is None if Github does not tell it.
    """
    pattern = (check.config.get('content', {}).get('tags') or {}).get('release_pattern')
    variables = {'owner': repo['owner']['login'], 'name': repo['name'], 'cursor': None}
    releases = []
    while True:
        data = check.gh.graphql(TAGS_QUERY, variables)
        refs = ((data or {}).get('repository') or {}).get('refs')
        if not refs:
            return None
        for node in refs.get('nodes') or []:
            # Without a naming scheme for release tags, every tag is taken as a release.
            if pattern and not re.search(pattern, node['name']):
                continue
            target = node.get('target') or {}
            date = (target.get('tagger') or {}).get('date') or target.get('committedDate') \
                or (target.get('target') or {}).get('committedDate')
            releases.append((node['name'], parse_date(date)))
        if not refs['pageInfo']['hasNextPage']:
            return releases
        variables['cursor'] = refs['pageInfo']['endCursor']


def temporary_topics(check):
    """Return the temporary topics of the configuration, each with the number of months after the first release."""
    temporary = (check.config.get('topics') or {}).get('temporary') or {}
    if not isinstance(temporary, dict):
        check.abort('`topics.temporary` in the configuration is not a mapping of topics.')
    limits = {}
    for topic, rule in temporary.items():
        months = rule.get('months_after_first_release') if isinstance(rule, dict) else None
        if isinstance(months, bool) or not isinstance(months, int) or months < 0:
            check.abort('The temporary topic %s in the configuration does not name `months_after_first_release` as a '
                        'number of months.' % show(topic))
        limits[topic] = months
    return limits


def check_temporary(check, repo, limits):
    """Check that the repository does not carry a temporary topic for longer than it is allowed."""
    carried = [topic for topic in repo.get('topics') or [] if topic in limits]
    if not carried:
        return
    releases = release_tags(check, repo)
    if releases is None:
        check.unverifiable(repo, 'The tags are not readable, so it is unknown if these topics are still allowed: %s'
                           % ', '.join(show(topic) for topic in carried))
        return
    # As long as the plugin has not been released, every temporary topic is allowed.
    if not releases:
        return
    dated = [(date, name) for name, date in releases if date]
    for topic in carried:
        months = limits[topic]
        if months == 0:
            first = min(dated)[1] if len(dated) == len(releases) else min((name for name, _ in releases), key=version_key)
            check.deviation(repo, 'The topic %s is not allowed anymore, as it is only allowed until the first release '
                            'and the repository has the release tag %s.' % (show(topic), show(first)))
            continue
        # A release tag whose date is unknown may be older than the oldest one whose date is known. But if even
        # this one is too old, the topic is not allowed anymore anyway.
        if dated and now() >= add_months(min(dated)[0], months):
            date, first = min(dated)
            check.deviation(repo, 'The topic %s is not allowed anymore, as it is only allowed until %d %s after the '
                            'first release and the first release tag %s is from %s.'
                            % (show(topic), months, 'month' if months == 1 else 'months', show(first),
                               date.astimezone(datetime.timezone.utc).strftime('%Y-%m-%d')))
        elif len(dated) != len(releases):
            check.unverifiable(repo, 'Github does not tell the date of all release tags, so it is unknown if the topic '
                               '%s is still allowed.' % show(topic))


def check_topics(check, repo, limits):
    """Check the topics of the repository."""
    expected = check.config.get('topics')
    if not expected:
        return
    name = repo['name']
    topics = repo.get('topics') or []
    required = []
    for topic in expected.get('required', []):
        if '{plugintype}' in topic:
            if not plugin_type(name):
                check.deviation(repo, 'The repository name does not follow the scheme '
                                'moodle-{plugintype}_{pluginname}, so the plugin type topic can not be determined.')
                continue
            topic = topic.replace('{plugintype}', plugin_type(name))
        required.append(topic)
    for topic in required:
        if topic not in topics:
            check.deviation(repo, 'The topic %s is missing.' % show(topic))
    if not expected.get('allow_additional', True):
        allowed = set(required) | set(expected.get('optional', []))
        for topic in topics:
            if topic not in allowed:
                check.deviation(repo, 'The topic %s is not allowed.' % show(topic))
    check_temporary(check, repo, limits)


def main():
    check = Check('Topics')
    limits = temporary_topics(check)
    for repo in check.repositories():
        check_topics(check, repo, limits)
    return check.finish()


if __name__ == '__main__':
    sys.exit(main())
