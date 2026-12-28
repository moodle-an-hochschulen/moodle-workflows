#!/usr/bin/env python3
#
# Shared code of the housekeeping checks in ../actions/housekeeping.
#
# Each of these checks is an action of its own, so that it runs as a step of its own in the
# moodle-housekeeper workflow (the check which a repository runs on itself) and in the moodle-janitor
# workflow (the check which an organization runs on its public repositories).
#
# Everything in here only reads. It never changes a repository or an organization.

import collections
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request

API_URL = os.environ.get('GITHUB_API_URL', 'https://api.github.com')
SERVER_URL = os.environ.get('GITHUB_SERVER_URL', 'https://github.com')


class Github:
    """A minimal client for the Github REST and GraphQL API."""

    def __init__(self, token):
        self.token = token

    def request(self, path, accept='application/vnd.github+json', raw=False):
        """Fetch the given API path or URL and return the HTTP status, the body and the headers.

        The body is decoded as JSON, unless the raw body is requested.
        """
        url = path if path.startswith('http') else API_URL + '/' + path.lstrip('/')
        request = urllib.request.Request(url, headers={
            'Accept': accept,
            'Authorization': 'Bearer ' + self.token,
            'X-GitHub-Api-Version': '2022-11-28',
            'User-Agent': 'moodle-housekeeping',
        })
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                body = response.read()
                return response.status, body if raw else self.decode(body), response.headers
        except urllib.error.HTTPError as error:
            body = error.read()
            return error.code, body if raw else self.decode(body), error.headers

    @staticmethod
    def decode(body):
        """Decode a response body as JSON, if there is any."""
        if not body:
            return None
        try:
            return json.loads(body)
        except ValueError:
            return None

    def get(self, path):
        """Fetch the given API path and return the HTTP status and the decoded body."""
        status, data, _ = self.request(path)
        return status, data

    def get_all(self, path):
        """Fetch all pages of a list and return the HTTP status of the last request and the items."""
        items = []
        separator = '&' if '?' in path else '?'
        url = path + separator + 'per_page=100'
        while url:
            status, data, headers = self.request(url)
            if status != 200 or not isinstance(data, list):
                return status, items
            items.extend(data)
            match = re.search(r'<([^>]+)>;\s*rel="next"', headers.get('Link', '') or '')
            url = match.group(1) if match else None
        return 200, items

    def get_file(self, repository, path, ref=None):
        """Fetch a file of the given repository (owner/name) and return the HTTP status and its content as text.

        Without a branch, tag or commit, the file is read from the default branch.
        """
        url = 'repos/%s/contents/%s' % (repository, urllib.parse.quote(path))
        if ref:
            url += '?ref=' + urllib.parse.quote(ref, safe='')
        status, body, _ = self.request(url, accept='application/vnd.github.raw+json', raw=True)
        if status != 200:
            return status, None
        return status, body.decode('utf-8', 'replace')

    def graphql(self, query, variables):
        """Run a GraphQL query and return the data, or None if the query failed.

        Why a query failed is written to the log of the step, as the caller only learns that it failed.
        """
        body = json.dumps({'query': query, 'variables': variables}).encode()
        request = urllib.request.Request(API_URL + '/graphql', data=body, headers={
            'Authorization': 'Bearer ' + self.token,
            'User-Agent': 'moodle-housekeeping',
        })
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                result = json.loads(response.read())
        except urllib.error.HTTPError as error:
            print('The GraphQL API answered with HTTP %s.' % error.code)
            return None
        except ValueError:
            print('The GraphQL API did not answer with JSON.')
            return None
        if result.get('errors'):
            for error in result['errors'][:5]:
                print('The GraphQL API reported for %s: %s (%s)'
                      % ('/'.join(str(part) for part in error.get('path') or ['the query']),
                         shorten(str(error.get('message')), 300), error.get('type')))
            return None
        return result.get('data')


# The sections of the configuration which a variant is able to replace values of. A check which reads one of these
# sections has to ask Check.config_for() for the configuration of the repository instead of using Check.config.
VARIANT_SECTIONS = ('access', 'housekeeper')

# The file of this collection which lists the Moodle releases. Its field "housekeeping" tells for each release
# branch whether the content of this branch is checked in the plugin repositories and which status the release has.
RELEASES_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'workflows', 'moodle-plugin-ci.matrix',
                             'matrix.json')
# The values of the field "housekeeping" whose branches are checked. The report shows them as they are.
CHECKED_RELEASES = ('stable', 'security', 'unsupported')
# The values of the field "housekeeping" whose branches are not checked: releases which are out of scope and the
# development branch of Moodle, which does not have a release branch in a plugin repository.
UNCHECKED_RELEASES = ('none', 'development')
# The name of a release branch.
RELEASE_BRANCH = re.compile(r'^MOODLE_([0-9]+)_STABLE$')

# The page of a plugin in the Moodle Marketplace, with the name of the plugin like local_sandbox. A plugin which has
# this page is published there.
MARKETPLACE_URL = 'https://marketplace.moodle.com/plugins/%s'

# A branch of a repository: its name and how the report calls it.
Branch = collections.namedtuple('Branch', 'name label')
# A branch of a repository as the place which a finding belongs to.
Place = collections.namedtuple('Place', 'repo branch')


def release_of(digits):
    """Return the Moodle release which the given digits of a branch name stand for as (major, minor).

    503 is (5, 3), 405 is (4, 5), 310 is (3, 10) and 39 is (3, 9).
    """
    split = len(digits) - 2 if len(digits) > 2 else 1
    return int(digits[:split]), int(digits[split:] or 0)


def release_number(branch):
    """Return the Moodle release of a release branch as (major, minor), or None if it is not a release branch.

    MOODLE_503_STABLE is (5, 3), MOODLE_405_STABLE is (4, 5), MOODLE_310_STABLE is (3, 10) and MOODLE_39_STABLE is (3, 9).
    """
    match = RELEASE_BRANCH.match(branch)
    return release_of(match.group(1)) if match else None


def marketplace_status(component):
    """Return the HTTP status which the Moodle Marketplace answers with for the page of a plugin, or None without answer.

    The request does not carry the token, and it is only made for plugins of public repositories.
    """
    request = urllib.request.Request(MARKETPLACE_URL % urllib.parse.quote(component, safe=''), method='HEAD',
                                     headers={'User-Agent': 'moodle-housekeeping'})
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            return response.status
    except urllib.error.HTTPError as error:
        return error.code
    except OSError:
        return None


class Check:
    """One housekeeping check, which runs as a step of its own in a workflow.

    It reads the environment and the housekeeping configuration, hands out the repositories to check,
    collects the findings and finally writes its section of the report.

    Expected environment variables:
      GH_TOKEN      The token to read the repositories with
      CONFIG_FILE   The path to the housekeeping configuration (housekeeping.yml). The templates which
                    the configuration names are looked up relative to the folder of this file.
                    A check which does not use the configuration does not expect this variable.
      REPOSITORIES  The repositories to check as owner/name, separated by whitespace (optional, the
                    default is GITHUB_REPOSITORY)

    Exit codes of a check:
      0  The check passed
      1  At least one deviation was found or at least one part of the check could not be carried out
      2  The check could not run at all
    """

    def __init__(self, title, configured=True):
        self.title = title
        # The heading of the section which this check writes into the report.
        self.heading = '## ' + title
        # A text which is always shown below the heading.
        self.introduction = None
        # A text which is shown at the end of the section, to say what this check was not able to look at.
        self.limitation = None
        # A check which only collects something for the following checks does not confirm that there are no deviations.
        self.quiet = False
        # The findings, each as the repository (or None for the organization), the label of the branch (or None if
        # the finding does not belong to a single branch) and the text.
        self.deviations = []
        self.unverified = []
        # Findings which are shown in the report, but which do not let the check fail.
        self.notes = []
        self.multiple = False
        self.releases = None
        self.branch_names = {}
        self.publications = {}
        self.gh = Github(self.require('GH_TOKEN'))
        # A check whose expectations are fixed in its code does not read the housekeeping configuration.
        self.config = {}
        self.config_dir = None
        if configured:
            config_file = self.require('CONFIG_FILE')
            try:
                self.config = load_config(config_file)
            except (OSError, ValueError, subprocess.SubprocessError) as error:
                self.abort('The configuration %s could not be read: %s' % (config_file, error))
            if not isinstance(self.config, dict):
                self.abort('The configuration %s is empty or not a mapping.' % config_file)
            self.config_dir = os.path.dirname(os.path.abspath(config_file))
            self.validate_variants()

    def abort(self, text):
        """End the check because it can not run at all."""
        print('::error title=%s::%s' % (self.title, text))
        sys.exit(2)

    def require(self, variable):
        """Return the value of an environment variable which this check can not run without."""
        value = os.environ.get(variable)
        if not value:
            self.abort('The environment variable %s is required.' % variable)
        return value

    def validate_variants(self):
        """End the check if the variants of the configuration contain something which would silently be ignored."""
        variants = self.config.get('variants') or []
        if not isinstance(variants, list):
            self.abort('`variants` in the configuration is not a list.')
        for variant in variants:
            if not isinstance(variant, dict) or not isinstance(variant.get('topic'), str):
                self.abort('A variant in the configuration does not name its topic.')
            for section in variant:
                if section != 'topic' and section not in VARIANT_SECTIONS:
                    self.abort('The variant for the topic %s in the configuration contains the section %s. Variants '
                               'only support these sections: %s' % (show(variant['topic']), show(section),
                                                                    ', '.join(VARIANT_SECTIONS)))

    def config_for(self, repo):
        """Return the configuration which applies to the given repository.

        The variants for the topics which the repository carries replace values of the general configuration.
        """
        config = self.config
        for variant in self.config.get('variants') or []:
            if variant['topic'] in (repo.get('topics') or []):
                config = merge(config, {section: values for section, values in variant.items() if section != 'topic'})
        return config

    def repositories(self):
        """Hand out the repositories to check, as Github delivers them."""
        names = (os.environ.get('REPOSITORIES') or os.environ.get('GITHUB_REPOSITORY') or '').split()
        if not names:
            self.abort('The environment variable REPOSITORIES is required.')
        self.multiple = len(names) > 1
        for full_name in names:
            print('Checking %s ...' % full_name)
            status, repo = self.gh.get('repos/' + full_name)
            if status != 200 or not isinstance(repo, dict):
                self.unverifiable(full_name, 'The repository is not readable. ' + unreadable(status))
                continue
            yield repo

    def publication(self, repo):
        """Tell how the plugin of a repository is published, and the HTTP status of the Moodle Marketplace if it was asked.

        The plugin of a private repository is 'private'. The plugin of a public repository is 'published' if it has a
        page in the Moodle Marketplace and 'unpublished' if the Marketplace does not know it. If the Marketplace
        did not tell, it is None. The Marketplace is asked once for each repository, and never for a private one,
        so the name of a private repository does not leave Github.
        """
        if repo.get('private') or repo.get('visibility', 'public') != 'public':
            return 'private', None
        name = repo['full_name']
        if name not in self.publications:
            status = marketplace_status(re.sub(r'^moodle-', '', repo['name']))
            self.publications[name] = ({200: 'published', 404: 'unpublished'}.get(status), status)
        return self.publications[name]

    def checked_releases(self):
        """Return the release branches whose content is checked, each with the status of its release."""
        if self.releases is None:
            try:
                with open(RELEASES_FILE, encoding='utf-8') as handle:
                    entries = json.load(handle)
            except (OSError, ValueError) as error:
                self.abort('The list of the Moodle releases %s could not be read: %s' % (RELEASES_FILE, error))
            self.releases = {}
            for branch, entry in entries.items():
                status = entry.get('housekeeping') if isinstance(entry, dict) else None
                if status in CHECKED_RELEASES:
                    self.releases[branch] = status
                elif status not in UNCHECKED_RELEASES:
                    self.abort('The entry %s in the list of the Moodle releases has the housekeeping status %s. '
                               'Allowed are: %s' % (show(branch), show(status),
                                                    ', '.join(list(CHECKED_RELEASES) + list(UNCHECKED_RELEASES))))
        return self.releases

    def release_branches(self, repo):
        """Return the names of all release branches of the repository, newest first, or None if they are not readable."""
        name = repo['full_name']
        if name not in self.branch_names:
            status, branches = self.gh.get_all('repos/%s/branches' % name)
            if status != 200:
                self.unverifiable(repo, 'The branches are not readable. ' + unreadable(status))
                self.branch_names[name] = None
            else:
                names = [branch['name'] for branch in branches if release_number(branch['name'])]
                self.branch_names[name] = sorted(names, key=release_number, reverse=True)
        return self.branch_names[name]

    def branch(self, repo, name):
        """Return the given branch of the repository together with its label for the report."""
        if name == repo.get('default_branch'):
            return Branch(name, '%s (default branch)' % show_name(name))
        status = self.checked_releases().get(name)
        return Branch(name, '%s (%s)' % (show_name(name), status or 'not checked otherwise'))

    def branches(self, repo):
        """Return the branches of the repository whose content is checked.

        These are the default branch and, newest first, the release branches which the repository has and which
        the list of the Moodle releases marks as to be checked. If the branches are not readable, this is recorded
        and only the default branch is returned.
        """
        releases = self.checked_releases()
        names = [name for name in self.release_branches(repo) or [] if name in releases]
        return [self.branch(repo, name) for name in [repo['default_branch']] + names]

    @staticmethod
    def subject(where):
        """Return what a finding belongs to and the label of its branch.

        A finding belongs to a repository (given as Github delivers it or as owner/name), to a single branch of
        a repository (given as a Place) or to the organization as a whole (None).
        """
        if isinstance(where, Place):
            return where.repo['full_name'], where.branch.label
        return where['full_name'] if isinstance(where, dict) else where, None

    def deviation(self, where, text):
        """Record that a repository, one of its branches or the organization deviates from the configuration."""
        self.deviations.append(self.subject(where) + (text,))

    def unverifiable(self, where, text):
        """Record that a part of the check could not be carried out."""
        self.unverified.append(self.subject(where) + ('Could not be checked. ' + text,))

    def note(self, where, text):
        """Record a finding which is shown in the report, but which does not let the check fail."""
        self.notes.append(self.subject(where) + ('Reported only: ' + text,))

    def moodle_release(self, place):
        """Return the Moodle release which the branch of the given place belongs to as (major, minor), or None.

        A release branch belongs to the release which it is named after. The default branch is a copy of the
        newest release branch of the repository, so it belongs to the release of this one. If the repository
        does not have any release branch, the release is not known.
        """
        branch = self.release_branch_of(place)
        return release_number(branch) if branch else None

    def release_branch_of(self, place):
        """Return the name of the release branch which the branch of the given place belongs to, or None.

        This is the branch itself if it is a release branch, and the newest release branch of the
        repository for any other branch, i.e. for the default branch.
        """
        if release_number(place.branch.name):
            return place.branch.name
        releases = self.release_branches(place.repo)
        return releases[0] if releases else None

    def read(self, place, path):
        """Fetch a file from the branch of the given place and return the HTTP status and its content as text."""
        return self.gh.get_file(place.repo['full_name'], path, ref=place.branch.name)

    def places(self, repo):
        """Hand out the branches of the repository whose content is checked, as places to record findings for."""
        for branch in self.branches(repo):
            print('  %s' % branch.label.replace('`', ''))
            yield Place(repo, branch)

    @staticmethod
    def render(findings, indent):
        """Return the report lines for the findings of one repository.

        A finding which belongs to branches is shown once, followed by all branches which it was found on.
        """
        lines = []
        branches = collections.OrderedDict()
        for _, label, text in findings:
            if label is None:
                lines.append(indent + '* ' + text)
            else:
                branches.setdefault(text, []).append(label)
        for text, labels in branches.items():
            lines.append(indent + '* ' + text)
            lines.append(indent + '    * Found on: ' + ', '.join(labels))
        return lines

    def finish(self):
        """Write the section of this check into the report and return the exit code."""
        failures = self.deviations + self.unverified
        findings = failures + self.notes
        lines = [self.heading, '']
        if self.introduction:
            lines.extend([self.introduction, ''])
        if not findings and not self.quiet:
            lines.extend(['No deviations.', ''])
        # The findings which do not belong to a single repository come first.
        lines.extend(self.render([finding for finding in findings if finding[0] is None], ''))
        subjects = sorted(set(finding[0] for finding in findings if finding[0] is not None))
        for subject in subjects:
            own = [finding for finding in findings if finding[0] == subject]
            if self.multiple:
                lines.append('* [%s](%s/%s)' % (subject.split('/')[-1], SERVER_URL, subject))
                lines.extend(self.render(own, '    '))
            else:
                lines.extend(self.render(own, ''))
        if findings:
            lines.append('')
        if self.limitation:
            lines.extend([self.limitation, ''])
        write_report('\n'.join(lines))
        reported = ' %d finding(s) are only reported and do not let this check fail.' % len(self.notes) if self.notes else ''
        if not failures:
            if reported:
                print('::notice title=%s::%s' % (self.title, reported.strip()))
            return 0
        message = '%d deviation(s) found, %d check(s) could not be carried out.' % (len(self.deviations), len(self.unverified))
        if self.multiple:
            message += ' Repositories concerned: %d.' % len(set(finding[0] for finding in failures if finding[0] is not None))
        print('::error title=%s::%s' % (self.title, message + reported))
        return 1


def merge(general, variant):
    """Return the general values with the values of a variant laid over them.

    Mappings are merged key by key, every other value of the variant replaces the general value as a whole.
    """
    if not isinstance(general, dict) or not isinstance(variant, dict):
        return variant
    merged = dict(general)
    for key, value in variant.items():
        merged[key] = merge(general[key], value) if key in general else value
    return merged


def show(value):
    """Render a value for the report."""
    return '`' + json.dumps(value, ensure_ascii=False) + '`'


def show_name(name):
    """Render a name like the one of a branch or a file for the report."""
    return '`%s`' % name


def shorten(text, length=140):
    """Shorten a text for the report."""
    return text if len(text) <= length else text[:length - 1].rstrip() + '…'


def unreadable(status):
    """Describe why an API request did not deliver the expected data."""
    return 'The API answered with HTTP %s, the token probably lacks a permission.' % status


BYPASS_COUNT_QUERY = '''
query($owner: String!, $name: String!, $id: Int!) {
  repository(owner: $owner, name: $name) { ruleset(databaseId: $id) { bypassActors { totalCount } } }
}'''

# What a check says in its report if it only learned the number of entries of a bypass list.
BYPASS_LIMITATION = ('Github only tells a token which is allowed to change a ruleset who is on its bypass list. '
                     'With this token, only the number of entries of the bypass lists could be checked.')


def bypass_list(gh, repo, ruleset):
    """Return the bypass list of a ruleset, as the REST API delivered it, and the number of its entries.

    Github only tells a token which is allowed to change the ruleset who is on its bypass list. Every
    other token only learns, via the GraphQL API, how many entries the list has. For such a token the
    list is None, and the number is None as well if not even this is readable.
    """
    if ruleset.get('bypass_actors') is not None:
        return ruleset['bypass_actors'], len(ruleset['bypass_actors'])
    data = gh.graphql(BYPASS_COUNT_QUERY, {'owner': repo['owner']['login'], 'name': repo['name'], 'id': ruleset.get('id')})
    try:
        return None, int(data['repository']['ruleset']['bypassActors']['totalCount'])
    except (KeyError, TypeError, ValueError):
        print('The GraphQL API did not deliver the bypass list of the ruleset %s of %s.'
              % (show(ruleset.get('name')), repo['full_name']))
        return None, None


def load_config(config_file):
    """Read the housekeeping configuration from a YAML or a JSON file.

    Python does not ship a YAML parser, so a YAML file is read with PyYAML if it is installed
    and converted with the yq command line tool otherwise.
    """
    if config_file.endswith('.json'):
        with open(config_file, encoding='utf-8') as handle:
            return json.load(handle)
    try:
        import yaml
    except ImportError:
        converted = subprocess.run(['yq', '-o=json', '.', config_file], check=True, capture_output=True, text=True)
        return json.loads(converted.stdout)
    with open(config_file, encoding='utf-8') as handle:
        return yaml.safe_load(handle)


def write_report(markdown):
    """Print a part of the report and append it to the summary of the workflow run."""
    print()
    print(markdown)
    summary = os.environ.get('GITHUB_STEP_SUMMARY')
    if summary:
        with open(summary, 'a', encoding='utf-8') as handle:
            handle.write(markdown + '\n')


def plugin_type(name):
    """Return the plugin type from a repository name like moodle-{plugintype}_{pluginname}, or None."""
    match = re.match(r'^moodle-([a-z]+)_[a-z0-9_]+$', name)
    return match.group(1) if match else None
