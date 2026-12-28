#!/usr/bin/env python3
#
# Check the sections in the sidebar of the home pages of Moodle plugin repositories (Releases, Packages,
# Deployments) against the housekeeping configuration.
#
# Github does not offer an API for these settings, so the rendered home page is inspected. This only
# works for public repositories.

import os
import re
import sys
import urllib.error
import urllib.request

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', 'lib'))
from housekeeping import SERVER_URL, Check  # noqa: E402


def check_home_page_sections(check, repo):
    """Check the sections in the sidebar of the repository home page."""
    expected = check.config.get('home_page_sections', {}).get('all')
    if not expected:
        return
    request = urllib.request.Request('%s/%s' % (SERVER_URL, repo['full_name']), headers={'User-Agent': 'Mozilla/5.0'})
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            html = response.read().decode('utf-8', 'replace')
    except (urllib.error.URLError, OSError) as error:
        check.unverifiable(repo, 'The home page could not be fetched (%s).' % error)
        return
    sections = set(re.findall(r'sidebarSection[^>]*><h2[^>]*><span>([A-Za-z ]+)</span>', html))
    if 'About' not in sections:
        check.unverifiable(repo, 'The sidebar was not found in the home page, Github may have changed its markup.')
        return
    for key, title in (('releases', 'Releases'), ('packages', 'Packages'), ('deployments', 'Deployments')):
        if key not in expected:
            continue
        if expected[key] and title not in sections:
            check.deviation(repo, '%s is not shown, but should be.' % title)
        if not expected[key] and title in sections:
            check.deviation(repo, '%s is shown, but should not be.' % title)


def main():
    check = Check('Home page sections')
    for repo in check.repositories():
        check_home_page_sections(check, repo)
    return check.finish()


if __name__ == '__main__':
    sys.exit(main())
