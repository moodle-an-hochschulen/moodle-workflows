#!/usr/bin/env python3
#
# Check that the branches of Moodle plugin repositories are consistent with each other:
#
# * The default branch is a copy of the newest release branch which the repository has. The two branches
#   may only differ in the branch name of the badges in README.md and in the branches which the
#   plugin dependencies of the Moodle Plugin CI workflow are taken from.
# * The workflow files are the same on the default branch and on every release branch whose content is
#   checked. Only the plugin dependencies of the Moodle Plugin CI workflow may differ: in their branches,
#   and a release branch may lack dependencies which the default branch has.
#
# The housekeeping configuration switches each of these two rules on in content.consistency.

import os
import re
import sys
import urllib.parse

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', 'lib'))
from housekeeping import Check, Place, shorten, show_name, unreadable  # noqa: E402

README_FILE = 'README.md'
WORKFLOWS_FOLDER = '.github/workflows/'
# The workflow file which names the plugin dependencies.
CI_WORKFLOW = WORKFLOWS_FOLDER + 'moodle-plugin-ci.yml'
# The input of the Moodle Plugin CI workflow which lists the plugin dependencies, one per line as owner/name,branch.
DEPENDENCIES = re.compile(r'[ \t]+plugin-dependencies:[ \t]*(.*)$')
# The branch name in the link and in the image of a workflow badge.
BADGE_BRANCH = re.compile(r'(branch(?:=|%3A))[A-Za-z0-9_./-]+')
# The branch name in the address of a file of a repository which a badge reads, like version.php for the
# supported Moodle release. The address may be encoded, as it is passed to the badge service as parameter.
RAW_BRANCH = re.compile(r'(raw\.githubusercontent\.com(?:/|%2F)[^/%\s]+(?:/|%2F)[^/%\s]+(?:/|%2F))[A-Za-z0-9_.-]+(?=/|%2F)',
                        re.I)
# How many file names a finding lists at most.
MAX_FILES = 10


def read_tree(check, repo, branch, trees):
    """Return the files of a branch with the hashes of their content, or None if they are not readable."""
    if branch.name not in trees:
        status, data = check.gh.get('repos/%s/git/trees/%s?recursive=1' % (repo['full_name'],
                                                                         urllib.parse.quote(branch.name, safe='')))
        if status != 200 or not isinstance(data, dict):
            check.unverifiable(Place(repo, branch), 'The files are not readable. ' + unreadable(status))
            trees[branch.name] = None
        elif data.get('truncated'):
            check.unverifiable(Place(repo, branch), 'The branch has too many files to compare them.')
            trees[branch.name] = None
        else:
            trees[branch.name] = {entry['path']: entry['sha'] for entry in data.get('tree', []) if entry.get('type') != 'tree'}
    return trees[branch.name]


def without_badge_branch(text):
    """Return the lines of a README with the branch name of the badges blanked.

    These are the workflow badges and the badges which read a file of the repository from a branch.
    """
    lines = []
    for line in text.splitlines():
        if 'badge.svg' in line:
            line = BADGE_BRANCH.sub(r'\1[branch]', line)
        else:
            line = line.rstrip()
        if '![' in line:
            line = RAW_BRANCH.sub(r'\1[branch]', line)
        lines.append(line)
    return lines


def split_dependencies(text):
    """Split a workflow file into its lines apart from the plugin dependencies and the names of the dependencies."""
    rest, dependencies = [], []
    block_indent, blank = None, 0
    for line in text.splitlines():
        indent = len(line) - len(line.lstrip())
        if block_indent is not None:
            if not line.strip():
                blank += 1
                continue
            if indent > block_indent:
                dependencies.append(line.strip())
                blank = 0
                continue
            # Empty lines between the dependencies and the next input do not belong to the dependencies.
            rest.extend([''] * blank)
            block_indent, blank = None, 0
        match = DEPENDENCIES.match(line)
        if not match:
            rest.append(line.rstrip())
        elif match.group(1).strip().rstrip('-+') in ('', '|', '>'):
            block_indent, blank = indent, 0
        else:
            dependencies.append(match.group(1).strip().strip('"\''))
    names = [entry.split(',')[0].strip() for entry in dependencies if entry and not entry.startswith('#')]
    return rest, names


def first_difference(here, there):
    """Describe the first line in which two files differ."""
    for number, (left, right) in enumerate(zip(here, there), 1):
        if left != right:
            return 'First difference in line %d: "%s"' % (number, shorten(left.strip(), 80))
    longer = here if len(here) > len(there) else there
    return 'First difference in line %d: "%s"' % (min(len(here), len(there)) + 1,
                                                shorten(longer[min(len(here), len(there))].strip(), 80))


def read_both(check, place, default, path):
    """Read a file from the branch of the given place and from the default branch."""
    status, here = check.read(place, path)
    if status == 200:
        status, there = check.read(Place(place.repo, default), path)
    if status != 200:
        check.unverifiable(place, 'The file %s is not readable. %s' % (show_name(path), unreadable(status)))
        return None, None
    return here, there


def compare_readme(check, place, default):
    """Check that the README of a branch only differs from the one of the default branch in the branch of the badges."""
    here, there = read_both(check, place, default, README_FILE)
    if here is None:
        return
    here, there = without_badge_branch(here), without_badge_branch(there)
    if here != there:
        check.deviation(place, 'The file %s differs from the default branch in more than the branch name of the '
                        'badges. %s' % (show_name(README_FILE), first_difference(here, there)))


def compare_ci_workflow(check, place, default, complete):
    """Check that the Moodle Plugin CI workflow of a branch only differs from the default branch in its plugin dependencies.

    The branches which the dependencies are taken from may always differ. If the branch does not have to be a
    complete copy of the default branch, it may also lack dependencies which the default branch has.
    """
    here, there = read_both(check, place, default, CI_WORKFLOW)
    if here is None:
        return
    (here, own), (there, expected) = split_dependencies(here), split_dependencies(there)
    if here != there:
        check.deviation(place, 'The workflow file %s differs from the default branch in more than its plugin '
                        'dependencies. %s' % (show_name(CI_WORKFLOW), first_difference(here, there)))
    additional = [name for name in own if name not in expected]
    missing = [name for name in expected if name not in own]
    if additional:
        check.deviation(place, 'The workflow file %s names plugin dependencies which the default branch does not '
                        'have: %s' % (show_name(CI_WORKFLOW), ', '.join(show_name(name) for name in additional)))
    if complete and missing:
        check.deviation(place, 'The workflow file %s lacks plugin dependencies which the default branch has: %s'
                        % (show_name(CI_WORKFLOW), ', '.join(show_name(name) for name in missing)))


def list_files(paths):
    """Render a list of file names for a finding."""
    shown = ', '.join(show_name(path) for path in paths[:MAX_FILES])
    return shown + (' and %d more' % (len(paths) - MAX_FILES) if len(paths) > MAX_FILES else '')


def compare_copy(check, place, default, here, there):
    """Check that a branch is a copy of the default branch."""
    differing = sorted(path for path in set(here) | set(there) if here.get(path) != there.get(path))
    for path, compare in ((README_FILE, compare_readme), (CI_WORKFLOW, lambda *args: compare_ci_workflow(*args, True))):
        if path in differing and path in here and path in there:
            differing.remove(path)
            compare(check, place, default)
    if differing:
        check.deviation(place, 'The default branch %s is not a copy of this branch. %d file(s) differ or exist on one '
                        'of the two branches only: %s' % (show_name(default.name), len(differing), list_files(differing)))


def compare_workflows(check, place, default, here, there):
    """Check that a branch has the same workflow files as the default branch."""
    for path in sorted(path for path in set(here) | set(there) if path.startswith(WORKFLOWS_FOLDER)):
        if path not in here:
            check.deviation(place, 'The workflow file %s of the default branch is missing.' % show_name(path))
        elif path not in there:
            check.deviation(place, 'The workflow file %s does not exist on the default branch.' % show_name(path))
        elif here[path] == there[path]:
            continue
        elif path == CI_WORKFLOW:
            compare_ci_workflow(check, place, default, False)
        else:
            check.deviation(place, 'The workflow file %s differs from the default branch.' % show_name(path))


def check_consistency(check, repo):
    """Check that the branches of the repository are consistent with each other."""
    rules = check.config.get('content', {}).get('consistency') or {}
    copy_rule = rules.get('default_branch_is_copy_of_newest_release_branch')
    workflows_rule = rules.get('same_workflows_on_all_branches')
    if not copy_rule and not workflows_rule:
        return
    branches = check.branches(repo)
    default, checked = branches[0], branches[1:]
    releases = check.release_branches(repo)
    if releases is None:
        return
    newest = check.branch(repo, releases[0]) if releases else None
    if not check.multiple:
        check.introduction = 'The content of these branches is checked: %s.' % ', '.join(branch.label for branch in branches)
        if newest:
            check.introduction += ' The newest release branch of the repository is %s.' % show_name(newest.name)
    trees = {}
    there = read_tree(check, repo, default, trees)
    if there is None:
        return
    if copy_rule and newest:
        here = read_tree(check, repo, newest, trees)
        if here is not None:
            compare_copy(check, Place(repo, newest), default, here, there)
    if workflows_rule:
        for branch in checked:
            # The newest release branch has already been compared with the default branch as a whole.
            if copy_rule and newest and branch.name == newest.name:
                continue
            here = read_tree(check, repo, branch, trees)
            if here is not None:
                compare_workflows(check, Place(repo, branch), default, here, there)


def main():
    check = Check('Consistency of the branches')
    for repo in check.repositories():
        check_consistency(check, repo)
    return check.finish()


if __name__ == '__main__':
    sys.exit(main())
