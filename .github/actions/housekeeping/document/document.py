#!/usr/bin/env python3
#
# Check a Markdown file of Moodle plugin repositories, like README.md, against its template from the
# housekeeping repository of the organization.
#
# The template of a file is named in the housekeeping configuration in content.<name>.template, where
# <name> is the file name in lower case and without its extension, e.g. content.readme.template for
# README.md. The path of the template is relative to the folder of the housekeeping configuration.
#
# The file is read from every branch of the repository whose content is checked. A file which does not exist
# is reported as a deviation.
#
# Expected environment variables, in addition to the ones of all housekeeping checks:
#   DOCUMENT  The path of the file to check within the repository, e.g. README.md

import os
import re
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', 'lib'))
from housekeeping import Check, plugin_type, release_of, shorten, show, unreadable  # noqa: E402

# The marker lines which the templates of the housekeeping repository use.
OPTIONAL_START = '==OPTIONAL=='
OPTIONAL_END = '==END OPTIONAL=='
ALTERNATIVE = '==OR=='
# A part which only applies from a Moodle release on starts with a line like ==SINCE 503==, which names
# the release like the release branch MOODLE_503_STABLE does.
SINCE_START = re.compile(r'==SINCE ([0-9]+)==')
SINCE_END = '==END SINCE=='
# A part which only applies to some repositories starts with a line which names them, like ==PUBLISHED==, and
# ends with a line like ==END PUBLISHED==. PUBLISHED is a public repository whose plugin is published in the
# Moodle Marketplace, UNPUBLISHED is a public repository whose plugin is not, and PRIVATE is a private repository.
PUBLICATION_START = re.compile(r'==(PUBLISHED|UNPUBLISHED|PRIVATE)==')
PUBLICATION_END = re.compile(r'==END (?:PUBLISHED|UNPUBLISHED|PRIVATE)==')

# A placeholder in a template like [component_pluginname], but not a Markdown link like [text](url).
PLACEHOLDER = re.compile(r'\[[^\]\n]*\](?!\()')
# An image in a Markdown text, like a badge, written in Markdown or as HTML element.
IMAGE = re.compile(r'!\[[^\]]*\]\([^)]*\)|<img\b[^>]*>', re.I)
# The heading of the template section which says which themes a plugin supports. A theme does not need this section.
THEME_SUPPORT_HEADING = 'Theme support'


def normalize(text):
    """Collapse all whitespace of a text."""
    return re.sub(r'\s+', ' ', text).strip()


def paragraphs(text):
    """Split a text into its paragraphs."""
    return [normalize(paragraph) for paragraph in re.split(r'\n[ \t]*\n', text) if paragraph.strip()]


def images(text):
    """Return the images of a text."""
    return [normalize(image) for image in IMAGE.findall(text)]


def is_underline(lines, index):
    """Tell whether the given line is a second-level heading which is underlined by the next line."""
    line = lines[index]
    return (index + 1 < len(lines) and re.fullmatch(r'-{3,}[ \t]*', lines[index + 1]) is not None
            and line.strip() != '' and not line.startswith(('|', '*', '-', '>', '#', ' ', '\t')))


def split_sections(text):
    """Split a Markdown document into the part before the first second-level heading and its sections.

    Returns the preamble and a list of (heading, body) pairs. Headings within code blocks are ignored.
    """
    lines = text.splitlines()
    sections = []
    heading, body, in_code = None, [], False
    index = 0
    while index < len(lines):
        line = lines[index]
        if line.startswith('```'):
            in_code = not in_code
        found, skip = None, 1
        if not in_code:
            if is_underline(lines, index):
                found, skip = line.strip(), 2
            elif re.match(r'##[ \t]+\S', line):
                found = line[2:].strip().rstrip('#').strip()
        if found is not None:
            sections.append((heading, '\n'.join(body)))
            heading, body = found, []
            index += skip
            continue
        body.append(line)
        index += 1
    sections.append((heading, '\n'.join(body)))
    return sections[0][1], sections[1:]


def split_title(preamble):
    """Split the part before the first section into the title, underlined with equals signs, and the rest."""
    lines = preamble.splitlines()
    while lines and not lines[0].strip():
        lines.pop(0)
    if len(lines) >= 2 and re.fullmatch(r'=+[ \t]*', lines[1]):
        return lines[0].strip(), '\n'.join(lines[2:])
    return None, '\n'.join(lines)


def heading_pattern(heading, component):
    """Build the pattern which a heading of a file has to match to be a heading of the template.

    A part of the template heading in square brackets is optional, e.g. "How this plugin works [ / Pitfalls]".
    """
    parts = re.split(r'\s*\[([^\]]*)\]', heading.replace('[component_pluginname]', component))
    pattern = ''
    for index, part in enumerate(parts):
        if index % 2:
            pattern += r'(?:\s*' + re.escape(part.strip()) + ')?'
        else:
            pattern += re.escape(part.strip())
    return re.compile(pattern)


def names_publication(text):
    """Tell whether a template has parts which only apply to some repositories."""
    return any(PUBLICATION_START.fullmatch(line.strip()) for line in text.splitlines())


def apply_publication(lines, publication):
    """Return the lines of a template which apply to a repository whose plugin is published in the given way.

    The plugin is 'published' (a public repository, published in the Moodle Marketplace), 'unpublished' (a public
    repository, not published there) or 'private' (a private repository). A part between a line like
    ==PUBLISHED== and a ==END PUBLISHED== line only belongs to the template of the repositories which the line names.
    The parts for the other repositories are dropped, as are the marker lines themselves.
    """
    kept, keep = [], True
    for line in lines:
        marker = line.strip()
        start = PUBLICATION_START.fullmatch(marker)
        if start:
            keep = publication.upper() == start.group(1)
        elif PUBLICATION_END.fullmatch(marker):
            keep = True
        elif keep:
            kept.append(line)
    return kept


def apply_since(lines, release):
    """Split the lines of a template into those which apply to the given Moodle release and the parts which do not yet.

    A part between a line like ==SINCE 503== and a ==END SINCE== line belongs to the template from this Moodle
    release on, here Moodle 5.3, and only from then on. It is kept for this release and for newer ones, also
    if the release is not known. For an older release it is taken out and returned separately, as a file
    must not contain it there. The marker lines themselves are always dropped.

    Returns the kept lines and a list of the parts which were taken out, each with the heading of the section
    which it stands in (None before the first section), the Moodle release which it belongs to the template
    from as (major, minor) and its lines.
    """
    kept, parts, part = [], [], None
    for line in lines:
        start = SINCE_START.fullmatch(line.strip())
        if start:
            part = None
            since = release_of(start.group(1))
            if release is not None and release < since:
                sections = split_sections('\n'.join(kept))[1]
                part = (sections[-1][0] if sections else None, since, [])
                parts.append(part)
        elif line.strip() == SINCE_END:
            part = None
        elif part:
            part[2].append(line)
        else:
            kept.append(line)
    return kept, parts


def show_release(release):
    """Return a Moodle release, given as (major, minor), like it is written."""
    return '%d.%d' % release


def read_template(text, component, organization, branch, release, publication='published'):
    """Read a template for the given plugin, owner, branch, Moodle release of this branch and publication of the plugin.

    Returns its title, the alternative texts of its introduction and a list of its sections, each with
    its heading, the pattern for the heading in a file, whether the section is optional and its
    alternative texts as lists of paragraphs. The alternative texts are None if the text has to be
    written individually for each plugin, i.e. if it contains placeholders.

    A paragraph which names the branch, like the one with the workflow badge, is the exception: It is
    returned separately for the introduction and for each section, as it is expected even within a text
    which is written individually.

    The images of the introduction, i.e. the badges, are returned separately as well, as the introduction
    of a file must not contain any other image. They are None if one of them contains a placeholder.

    The template marks optional parts with ==OPTIONAL== and ==END OPTIONAL== lines. Such a part is either
    a whole section including its heading or a piece of text within a section. Alternative texts within a
    section are separated by ==OR== lines.

    A part between a line like ==PUBLISHED== and the matching line like ==END PUBLISHED== only belongs to the
    template of the repositories which the line names: PUBLISHED for a public repository whose
    plugin is published in the Moodle Marketplace, UNPUBLISHED for a public repository whose plugin is not, and
    PRIVATE for a private repository. This is how the template has different badges for them.

    A part between a line like ==SINCE 503== and a ==END SINCE== line belongs to the template from this
    Moodle release on, and only from then on. For an older release, the template does not contain it.
    Instead, its sections are returned as sections which must not exist, each with its heading, the pattern
    for the heading and the release which it belongs to the template from. Its paragraphs outside of such a
    section are returned as paragraphs which must not exist, for the introduction and for each section.
    """
    lines, unreleased = apply_since(apply_publication(text.splitlines(), publication), release)
    kept, optional_headings = [], set()
    index = 0
    while index < len(lines):
        if lines[index].strip() != OPTIONAL_START:
            kept.append(lines[index])
            index += 1
            continue
        end = index + 1
        while end < len(lines) and lines[end].strip() != OPTIONAL_END:
            end += 1
        block = lines[index + 1:end]
        headings = [block[i].strip() for i in range(len(block)) if is_underline(block, i)]
        if headings:
            # The optional part is a whole section, keep it and remember that it is optional.
            optional_headings.update(headings)
            kept.extend(block)
        # Otherwise the optional part is a piece of text within a section. It is dropped,
        # as a file may always contain more text than the template.
        index = end + 1

    def alternatives(body):
        """Return the alternative texts of a section, or None if the section contains placeholders."""
        body = body.replace('[component_pluginname]', component).replace('[organisation]', organization)
        body = body.replace('[branch]', branch)
        texts = [paragraphs(text) for text in re.split(r'^[ \t]*' + re.escape(ALTERNATIVE) + r'[ \t]*$', body, flags=re.M)]
        fixed = all(not PLACEHOLDER.search(paragraph) for text in texts for paragraph in text)
        return texts if fixed else None

    def branch_paragraphs(body):
        """Return the paragraphs of a text which name the branch and which do not contain any other placeholder."""
        body = body.replace('[component_pluginname]', component).replace('[organisation]', organization)
        named = [paragraph.replace('[branch]', branch) for paragraph in paragraphs(body) if '[branch]' in paragraph]
        return [paragraph for paragraph in named if not PLACEHOLDER.search(paragraph)]

    def known_images(body):
        """Return the images of a text, or None if one of them contains a placeholder."""
        body = body.replace('[component_pluginname]', component).replace('[organisation]', organization)
        body = body.replace('[branch]', branch)
        found = images(body)
        # An image with a placeholder as alternative text, like ![[Alt text]](image.png), is not read as an image.
        complete = len(found) == len(re.findall(r'!\[|<img\b', body, flags=re.I))
        return found if complete and not any(PLACEHOLDER.search(image) for image in found) else None

    # The parts which do not belong to the template yet: whole sections, and paragraphs within a kept section.
    unreleased_sections, unreleased_paragraphs = [], {}
    for enclosing, since, part in unreleased:
        part = [line for line in part if line.strip() not in (OPTIONAL_START, OPTIONAL_END, ALTERNATIVE)]
        loose, parts = split_sections('\n'.join(part))
        loose = loose.replace('[component_pluginname]', component).replace('[organisation]', organization)
        for paragraph in paragraphs(loose.replace('[branch]', branch)):
            if not PLACEHOLDER.search(paragraph):
                unreleased_paragraphs.setdefault(enclosing, []).append((paragraph, since))
        for heading, _ in parts:
            unreleased_sections.append({'heading': heading, 'pattern': heading_pattern(heading, component), 'since': since})

    preamble, parts = split_sections('\n'.join(kept))
    title, introduction = split_title(preamble)
    sections = []
    for heading, body in parts:
        sections.append({
            'heading': heading,
            'pattern': heading_pattern(heading, component),
            'optional': heading in optional_headings,
            'alternatives': alternatives(body),
            'branch_paragraphs': branch_paragraphs(body),
            'unreleased_paragraphs': unreleased_paragraphs.get(heading, []),
        })
    return {
        'title': title.replace('[component_pluginname]', component) if title else None,
        'introduction': alternatives(introduction),
        'introduction_branch_paragraphs': branch_paragraphs(introduction),
        'introduction_unreleased_paragraphs': unreleased_paragraphs.get(None, []),
        'introduction_images': known_images(introduction),
        'sections': sections,
        'unreleased_sections': unreleased_sections,
    }


def contains_in_order(haystack, needles):
    """Count how many of the needles are found in the haystack in the given order, stopping at the first miss."""
    position = 0
    for count, needle in enumerate(needles):
        try:
            position = haystack.index(needle, position) + 1
        except ValueError:
            return count
    return len(needles)


def missing_text(actual, alternatives):
    """Return the first paragraph of the best fitting alternative which the actual text lacks, or None."""
    actual = paragraphs(actual)
    matched = [contains_in_order(actual, alternative) for alternative in alternatives]
    if any(count == len(alternative) for count, alternative in zip(matched, alternatives)):
        return None
    best = max(range(len(alternatives)), key=lambda i: matched[i])
    return shorten(alternatives[best][matched[best]])


def missing_paragraph(actual, expected):
    """Return the first of the expected paragraphs which is not a paragraph of the actual text, or None.

    The paragraph has to be exactly the one of the template, so a workflow badge with further badges next to it
    does not count.
    """
    actual = paragraphs(actual)
    for paragraph in expected:
        if paragraph not in actual:
            return shorten(paragraph)
    return None


def additional_images(actual, expected, reported=False):
    """Return the images of the actual text which are not among the expected images.

    This is how a badge is found which a file has in addition to the badges of the template. Without
    expected images to compare with (None), nothing is returned.

    If the paragraph with the badges has been reported already as it is not the one of the template, the
    first paragraph of the actual text which has images is taken for it and its images are not returned
    again. So a badge which names a wrong branch is one finding and not two.
    """
    if expected is None:
        return []
    found = []
    for paragraph in paragraphs(actual):
        here = images(paragraph)
        if here and reported:
            reported = False
        else:
            found.extend(shorten(image) for image in here if image not in expected)
    return found


def unreleased_text(actual, unreleased):
    """Return the paragraphs of the actual text which the template only has from a newer Moodle release on.

    Each one is returned shortened and with this Moodle release.
    """
    actual = paragraphs(actual)
    return [(shorten(paragraph), since) for paragraph, since in unreleased if paragraph in actual]


def longest_ordered(positions):
    """Return the indexes of the longest strictly increasing subsequence of the given positions."""
    best = []
    for index, position in enumerate(positions):
        candidates = [chain for chain in best if positions[chain[-1]] < position]
        longest = max(candidates, key=len) if candidates else []
        best.append(longest + [index])
    return set(max(best, key=len)) if best else set()


def check_document(check, place, path, template_path):
    """Check a Markdown file on a branch of the repository against its template.

    The file has to start with the title of the template and it has to contain all sections of the
    template which are not optional, in the order of the template. It may contain additional sections.
    A section (or the introduction before the first section) whose template text does not contain any
    placeholder has to contain the paragraphs of the template text (or of one of its alternatives)
    literally and in order. It may contain additional paragraphs. A text with placeholders only has to
    contain the paragraphs of the template which name the branch. The introduction must not contain any
    image which the introduction of the template does not have, so additional badges are reported.

    A section or a paragraph which the template only has from a Moodle release on is treated like any other
    part of the template on the branches of this release and of newer ones. On the branches of older
    releases, it must not exist.
    """
    repo = place.repo
    name = repo['name']
    status, document = check.read(place, path)
    if status == 404:
        check.deviation(place, 'The file is missing.')
        return
    if status != 200:
        check.unverifiable(place, unreadable(status))
        return
    if not template_path:
        return
    try:
        with open(os.path.join(check.config_dir, template_path), encoding='utf-8') as handle:
            text = handle.read()
    except OSError as error:
        check.unverifiable(place, 'The template %s is not readable (%s).' % (show(template_path), error))
        return
    publication = 'published'
    if names_publication(text):
        publication, status = check.publication(repo)
        if publication is None:
            check.unverifiable(place, 'The Moodle Marketplace did not tell whether the plugin is published there (%s), '
                               'so it is not known which parts of the template apply.'
                               % ('HTTP %s' % status if status else 'no answer'))
            return
    template = read_template(text, re.sub(r'^moodle-', '', name), repo['owner']['login'], place.branch.name,
                             check.moodle_release(place), publication)
    # A theme may call itself a theme where the template says plugin.
    if plugin_type(name) == 'theme':
        document = re.sub(r'\b(this|This|the|The) theme\b', r'\1 plugin', document)

    preamble, parts = split_sections(document)
    title, introduction = split_title(preamble)
    if template['title'] and not PLACEHOLDER.search(template['title']) and title != template['title']:
        check.deviation(place, 'The file does not start with the title %s, underlined with equals signs.'
                        % show(template['title']))
    badges_reported = False
    if template['introduction']:
        missing = missing_text(introduction, template['introduction'])
        if missing:
            check.deviation(place, 'The introduction below the title does not contain this text of the template: "%s"' % missing)
    else:
        missing = missing_paragraph(introduction, template['introduction_branch_paragraphs'])
        if missing:
            check.deviation(place, 'The introduction below the title does not contain this text of the template, which '
                            'names the branch %s: "%s"' % (show(place.branch.name), missing))
            present = paragraphs(introduction)
            badges_reported = any(images(paragraph) for paragraph in template['introduction_branch_paragraphs']
                                  if paragraph not in present)
    for paragraph, since in unreleased_text(introduction, template['introduction_unreleased_paragraphs']):
        check.deviation(place, 'The introduction below the title contains this text of the template, which only belongs '
                        'to the file from Moodle %s on: "%s"' % (show_release(since), paragraph))
    for image in additional_images(introduction, template['introduction_images'], badges_reported):
        check.deviation(place, 'The introduction below the title contains this image, which is not part of the '
                        'template: "%s"' % image)

    # Find the template section of each section of the file.
    sections = template['sections']
    # A theme does not have to say which themes it supports.
    if plugin_type(name) == 'theme':
        sections = [dict(section, optional=True) if section['heading'] == THEME_SUPPORT_HEADING else section
                    for section in sections]
    found = {}
    sequence = []
    for heading, body in parts:
        for index, section in enumerate(sections):
            if section['pattern'].fullmatch(heading) and index not in found:
                found[index] = body
                sequence.append(index)
                break
        else:
            for section in template['unreleased_sections']:
                if section['pattern'].fullmatch(heading):
                    check.deviation(place, 'The section %s must not exist, as it only belongs to the file from Moodle %s on.'
                                    % (show(section['heading']), show_release(section['since'])))
                    break

    for index, section in enumerate(sections):
        if index not in found and not section['optional']:
            check.deviation(place, 'The section %s is missing.' % show(section['heading']))

    ordered = longest_ordered(sequence)
    for position, index in enumerate(sequence):
        if position in ordered:
            continue
        before = [sections[i]['heading'] for i in sorted(found) if i < index]
        expected = 'after the section %s' % show(before[-1]) if before else 'as first section'
        check.deviation(place, 'The section %s is not at the position which the template defines. It is expected %s.'
                        % (show(sections[index]['heading']), expected))

    for index in sorted(found):
        for paragraph, since in unreleased_text(found[index], sections[index]['unreleased_paragraphs']):
            check.deviation(place, 'The section %s contains this text of the template, which only belongs to the file '
                            'from Moodle %s on: "%s"' % (show(sections[index]['heading']), show_release(since), paragraph))
        if sections[index]['alternatives'] is None:
            missing = missing_paragraph(found[index], sections[index]['branch_paragraphs'])
            if missing:
                check.deviation(place, 'The section %s does not contain this text of the template, which names the '
                                'branch %s: "%s"' % (show(sections[index]['heading']), show(place.branch.name), missing))
            continue
        missing = missing_text(found[index], sections[index]['alternatives'])
        if missing:
            check.deviation(place, 'The section %s does not contain this text of the template: "%s"'
                            % (show(sections[index]['heading']), missing))


def main():
    path = os.environ.get('DOCUMENT') or ''
    check = Check(path or 'Document')
    check.require('DOCUMENT')
    key = os.path.splitext(os.path.basename(path))[0].lower()
    template_path = (check.config.get('content', {}).get(key) or {}).get('template')
    for repo in check.repositories():
        for place in check.places(repo):
            check_document(check, place, path, template_path)
    return check.finish()


if __name__ == '__main__':
    sys.exit(main())
