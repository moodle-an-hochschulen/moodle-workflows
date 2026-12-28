#!/usr/bin/env python3
#
# Check the tags of Moodle plugin repositories against the housekeeping configuration: All tags have to
# follow the naming scheme of release tags, and the newest release tag has to be the release which the
# files of the plugin name.
#
# The files are read from every branch of the repository whose content is checked. A release branch is
# compared with the newest release tag of its Moodle release, e.g. MOODLE_502_STABLE with the newest tag
# which starts with v5.2, and the default branch with the newest release tag of all.
#
# In addition, version.php has to declare the Moodle release of its branch as the only supported one.

import os
import re
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', 'lib'))
from housekeeping import RELEASE_BRANCH, Check, release_number, show, unreadable  # noqa: E402

# The files which were already reported as missing, as (repository, branch, path).
REPORTED_MISSING = set()


def report_missing(check, place, path):
    """Report once that a file is missing on a branch, however many rules need the file."""
    key = (place.repo['full_name'], place.branch.name, path)
    if key not in REPORTED_MISSING:
        REPORTED_MISSING.add(key)
        check.deviation(place, 'The file %s is missing.' % show(path))


def supported_in_version_php(content):
    """Return the Moodle releases which version.php declares as supported, as (lowest, highest), or None."""
    match = re.search(r'^\s*\$plugin->supported\s*=\s*(?:\[|array\s*\()\s*([0-9]+)\s*,\s*([0-9]+)\s*,?\s*(?:\]|\))', content, re.M)
    return (int(match.group(1)), int(match.group(2))) if match else None


def release_in_version_php(content):
    """Return the release which version.php declares."""
    match = re.search(r'^\s*\$plugin->release\s*=\s*[\'"]([^\'"]*)[\'"]', content, re.M)
    return match.group(1) if match else None


def release_in_changes_md(content):
    """Return the topmost release heading of CHANGES.md, skipping a section with unreleased changes."""
    for heading in re.findall(r'^###[ \t]+(.+?)[ \t]*$', content, re.M):
        if heading.lower() != 'unreleased':
            return heading
    return None


# How the newest release is read from the files which have to be consistent with the newest release tag.
RELEASE_READERS = {'version.php': release_in_version_php, 'CHANGES.md': release_in_changes_md}


def version_key(tag):
    """Return a key to sort release tags like v5.3-r10 by their numbers."""
    return [int(number) for number in re.findall(r'[0-9]+', tag)]


def check_tags(check, repo):
    """Check the names of the tags and that the newest release is the one which the files of the plugin name."""
    expected = check.config.get('content', {}).get('tags')
    if not expected or not expected.get('release_pattern'):
        return
    status, tags = check.gh.get_all('repos/%s/tags' % repo['full_name'])
    if status != 200:
        check.unverifiable(repo, 'The tags are not readable. ' + unreadable(status))
        return
    releases = []
    for tag in sorted(t['name'] for t in tags):
        if re.search(expected['release_pattern'], tag):
            releases.append(tag)
        else:
            check.deviation(repo, 'The tag %s does not follow the naming scheme of release tags.' % show(tag))
    for path in expected.get('consistent_with', []):
        if path not in RELEASE_READERS:
            check.unverifiable(repo, 'There is no rule how to read the release from the file %s.' % show(path))
    for place in check.places(repo):
        number = release_number(place.branch.name)
        # The release tags of a release branch start with the numbers of its Moodle release.
        own = [tag for tag in releases if number is None or tuple(version_key(tag)[:2]) == number]
        # As long as nothing has been released from a branch, there is nothing which its files could be consistent with.
        if own:
            check_release(check, place, max(own, key=version_key), expected.get('consistent_with', []))


def check_release(check, place, newest, paths):
    """Check that the files on a branch name the newest release tag of this branch."""
    for path in paths:
        if path not in RELEASE_READERS:
            continue
        status, content = check.read(place, path)
        if status == 404:
            report_missing(check, place, path)
            continue
        if status != 200:
            check.unverifiable(place, 'The file %s is not readable. %s' % (show(path), unreadable(status)))
            continue
        release = RELEASE_READERS[path](content)
        if release is None:
            check.deviation(place, 'The file %s does not name a release, but the newest release tag of this branch is %s.'
                            % (show(path), show(newest)))
        elif release != newest:
            check.deviation(place, 'The file %s names the release %s, but the newest release tag of this branch is %s.'
                            % (show(path), show(release), show(newest)))


def check_supported(check, repo):
    """Check that version.php declares the Moodle release of its branch as the only supported one.

    On MOODLE_503_STABLE, this is $plugin->supported = [503, 503]. The default branch belongs to the newest
    release branch of the repository. A repository without any release branch is not checked.
    """
    if not check.config.get('content', {}).get('version', {}).get('supported_is_release_of_branch'):
        return
    for place in check.places(repo):
        branch = check.release_branch_of(place)
        if not branch:
            continue
        number = int(RELEASE_BRANCH.match(branch).group(1))
        expected = '[%d, %d]' % (number, number)
        status, content = check.read(place, 'version.php')
        if status == 404:
            report_missing(check, place, 'version.php')
            continue
        if status != 200:
            check.unverifiable(place, 'The file %s is not readable. %s' % (show('version.php'), unreadable(status)))
            continue
        supported = supported_in_version_php(content)
        if supported is None:
            check.deviation(place, 'The file %s does not declare the supported Moodle releases in `$plugin->supported`, '
                            'but %s is expected, as the branch belongs to %s.' % (show('version.php'), show(expected), show(branch)))
        elif supported != (number, number):
            check.deviation(place, 'The file %s declares the supported Moodle releases %s, but %s is expected, as the '
                            'branch belongs to %s.' % (show('version.php'), show('[%d, %d]' % supported), show(expected), show(branch)))


def main():
    check = Check('Tags and release information')
    for repo in check.repositories():
        check_tags(check, repo)
        check_supported(check, repo)
    return check.finish()


if __name__ == '__main__':
    sys.exit(main())
