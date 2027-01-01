moodle-workflows
================

A collection of reusable GitHub Actions workflows for Moodle plugin development and release management used by Moodle an Hochschulen e.V.


Motivation for this collection
------------------------------

Managing GitHub Actions workflows across multiple Moodle plugin repositories can be tedious and error-prone. Each repository requires similar CI/CD pipelines for testing, code quality checks, and releases. When updates or improvements are needed, they must be applied to every repository individually.

This collection centralizes common workflows into reusable components, providing:

- **Consistency**: All plugin repositories use the same, tested workflows
- **Maintainability**: Updates only need to be made in one place
- **Best practices**: Incorporates Moodle community standards and recommendations
- **Automation**: Reduces manual configuration and potential errors


moodle-plugin-ci workflow
-------------------------

A comprehensive continuous integration workflow for Moodle plugins based on the [moodle-plugin-ci](https://github.com/moodlehq/moodle-plugin-ci) tool.

### Enhanced features beyond standard moodle-plugin-ci

- **Automatic Moodle branch detection** from the Moodle plugin repository branch or from the plugin's version.php file
- **Development leftover detection** to catch leftovers like *TODO* comments or unresolved merge conflicts
- **Plugin codebase completeness check** to make sure that the plugin ships the files which every Moodle plugin needs plus additional optional files on top
- **Language pack check** to warn about language packs other than English which should rather be managed in AMOS
- **Easy plugin dependency addition** for plugins that depend on other plugins
- **Split static and runtime jobs** to avoid running static tests unnecessarily on each PHP and database version
- **Single database testing** to run only PostgreSQL for plugins which do not interact with the Moodle database at all
- **Behat suite and tags selection** to select the theme and the tags to be used for running Behat tests
- **Behat timeout handling** to raise the Behat timeout if the plugin requires it
- **Behat parallelization** to split the Behat run across multiple parallel jobs, distributing the plugin's feature files by scenario count to shorten the overall runtime
- **Strict Behat result handling** to let the runtime tests fail if Behat silently skipped scenarios because of pending or undefined steps
- **Behat web server supervision** to restart the PHP web server automatically if it crashes during the Behat run, so that a single crash no longer fails the whole job
- **Behat web server workers** to serve the Behat site with several PHP web server processes, so that the site can make HTTP requests to its own wwwroot during a Behat scenario
- **Flaky Behat scenario reporting** to print a warning and to keep the Behat faildump if scenarios failed in the first attempt and only passed in the automatic rerun
- **Concurrency handling** to cancel running jobs if a new commit is pushed to the same branch
- **Non-code change skipping** to skip expensive static and runtime jobs for changes limited to configurable exact file paths (README/CHANGES files by default), while the pull request checks still run
- **Consecutive runtime testing** where the code is initially tested with the highest PHP version and Postgres only and the full matrix is only tested if that initial test was successful with the goal to save ressources
- **Additional services support** including Redis service for plugins that require caching or session storage as well as Docker Compose support for arbitrary backend services like LDAP containers
- **Pull request content validation** to automatically check PR content for required or forbidden text patterns, enforce ticket references, limit PR size, and exempt specific users from checks
- **Flexible error handling** for code quality checks with configurable continue-on-error behavior for phpcs and mustache lint steps
- **Organization-wide settings** to set workflow-wide parameters like the strict Behat result handling once as an organization variable instead of repeating them in the caller workflow of each plugin repository
- **Upstream-aware Mustache linting** which accepts Mustache Lint messages that a template inherits from the upstream template it was copied from or which are listed in a baseline file
- **Flexible pre-install script** for running a custom script before installing moodle-plugin-ci
- **Additional config.php lines** to add arbitrary lines to the Moodle config.php for the runtime tests, e.g. to override constants or to set config settings which cannot be set via the Moodle UI
- **Generic secrets support** to pass up to two username/password credential pairs from your repository secrets into the test environment

### Usage

Create a workflow file in your plugin repository at `.github/workflows/moodle-plugin-ci.yml`:

#### Basic setup (recommended)

```yaml
name: Moodle Plugin CI

on:
  push:
  pull_request:
  workflow_dispatch:
    inputs:
      moodle-core-branch:
        description: 'Moodle core branch to test against (if not provided, the branch will be auto-detected)'
        required: false
        type: string
  repository_dispatch:
    types: [moodle-plugin-ci]

jobs:
  moodle-plugin-ci:
    uses: moodle-an-hochschulen/moodle-workflows/.github/workflows/moodle-plugin-ci.yml@main
    with:
      moodle-core-branch: ${{ inputs.moodle-core-branch || github.event.client_payload.moodle-core-branch }}
```

#### Skipping non-code changes

For push and pull request events, preflight skips static checks, runtime tests, and runtime verification when every changed file matches a pattern in `non-code-paths`. This behaviour is enabled by default and can be disabled with `skip-non-code-changes: false` in the caller workflow or organization-wide with the `MOODLE_PLUGIN_CI_SKIP_NON_CODE_CHANGES` configuration variable (see below). Configured pull request content checks still run in the pull request job. Pull requests compare the complete branch diff from the merge base. Pushes to a branch compare the pushed commit with the commit of the last successful push run of the calling workflow on this branch, not only with the commit before the push. This way, a push which changes only non-code files does not hide the code changes of an earlier push whose run failed or was cancelled because of the concurrency handling. The workflow runs are read with the token of the workflow run, which needs no additional permissions for public repositories.

The default list contains these patterns:

```
/*.md
/*.txt
/.github/*.md
/.github/ISSUE_TEMPLATE/*
/.github/PULL_REQUEST_TEMPLATE/*
/docs/**
/pix/**/*.png
/pix/**/*.svg
/pix/**/*.jpg
/pix/**/*.gif
```

These are the Markdown and text files in the root directory of the plugin (like `README.md`, `CHANGES.md`, `UPGRADE.md` or `COPYING.txt`), the Markdown files, issue templates and pull request templates in the `.github` directory (but not the workflows in `.github/workflows`), all files in the `docs` directory and its subdirectories, and the images in the `pix` directory and all its subdirectories. Files with these extensions in other directories (like the test fixtures in `tests/fixtures`), configuration files and all other files run code tests unless they are matched by a pattern of the caller.

The patterns follow the style of `.gitignore` files. Technically, they are passed to git as [pathspecs with the glob magic](https://git-scm.com/docs/gitglossary) (see the entry "pathspec" there):

- A pattern with a slash at the beginning or in the middle is relative to the repository root, e.g. `/*.md` matches `README.md`, but not `docs/usage.md`, and `docs/*.md` matches `docs/usage.md`.
- A pattern without a slash matches files in all directories, e.g. `*.md` matches `README.md` and `docs/usage.md`.
- `*` and `?` never match a slash, i.e. they match within a single directory level only. Character classes like `[ab]` are supported as well.
- `**/` matches zero or more directories, e.g. `/pix/**/*.png` matches `pix/icon.png` and `pix/i/icon.png`. A trailing `/**` or a trailing slash matches everything below a directory, e.g. `/docs/**` and `/docs/` match `docs/usage.md` and `docs/img/screenshot.png`.
- Negations with `!` are not supported.
- The patterns are case-sensitive.

Override the list in the caller workflow:

```yaml
jobs:
  moodle-plugin-ci:
    uses: moodle-an-hochschulen/moodle-workflows/.github/workflows/moodle-plugin-ci.yml@main
    with:
      non-code-paths: |
        /*.md
        /*.txt
        /.github/*.md
        /.github/ISSUE_TEMPLATE/*
        /.github/PULL_REQUEST_TEMPLATE/*
        /docs/**
        /pix/**/*.png
        /pix/**/*.svg
        /pix/**/*.jpg
        /pix/**/*.gif
        /screenshots/**
```

This replaces the defaults; include every pattern you want to skip. Set `non-code-paths: ''` to run code tests for every diff. Deleted files always run code tests, even if they match a pattern in `non-code-paths`, as the plugin might require them (e.g. `README.md` with `codebase-check-completeness: extended`). Empty diffs run code tests as well, so you can still push an empty commit to run the code tests again. Manual/repository dispatches, tag pushes, pushes to a branch without a successful run yet, unreadable workflow runs (e.g. in private repositories without the `actions: read` permission), and unavailable diffs run code tests. Renames check both the old and new paths.

Unlike caller `paths-ignore`, this keeps the workflow running and produces successful preflight and skipped code-test checks for documentation-only changes.

#### More sophisticated setups

The following examples are meant to keep all lines of the basic setup above as all its parameters have its purpose.
However, if you know what you are doing, you are free to customize the setup beyond our examples, of course.

##### With plugin dependencies

```yaml
name: Moodle Plugin CI

on:
  [...]

jobs:
  moodle-plugin-ci:
    with:
      plugin-dependencies: |
        learnweb/moodle-tool_lifecycle,main
        learnweb/moodle-customfield_semester,main
```

##### With manual branch selection and Postgres-only testing

```yaml
name: Moodle Plugin CI

on:
  [...]

jobs:
  moodle-plugin-ci:
    with:
      moodle-core-branch: MOODLE_500_STABLE
      one-db-only: true
```

#### With Redis service and PHP extensions

```yaml
name: Moodle Plugin CI

on:
  [...]

jobs:
  moodle-plugin-ci:
    with:
      redis-enabled: true
      php-extensions: "redis"
```

#### With Docker Compose for starting an additional service

```yaml
name: Moodle Plugin CI

on:
  [...]

jobs:
  moodle-plugin-ci:
    with:
      docker-compose-file: "tests/fixtures/bitnami-openldap-docker-compose.yaml"
```

#### With pre-install script

```yaml
name: Moodle Plugin CI

on:
  [...]

jobs:
  moodle-plugin-ci:
    with:
      pre-install-script: |
        # Do this.
        touch plugin/foo
        # Do that.
        rm -f plugin/foo
```

#### With additional config.php lines

```yaml
name: Moodle Plugin CI

on:
  [...]

jobs:
  moodle-plugin-ci:
    with:
      extra-config: |
        define('THEME_DESIGNER_CACHE_LIFETIME', 0);
        $CFG->foo = 'bar';
```

#### With pull request content checks

```yaml
name: Moodle Plugin CI

on:
  [...]

jobs:
  moodle-plugin-ci:
    with:
      pr-check-diff-does-not-contain: "theme->settings->"
      pr-check-body-contains: "MDL-"
      pr-check-waived-users: "dependabot[bot]"
```

#### With extended plugin codebase completeness check

```yaml
name: Moodle Plugin CI

on:
  [...]

jobs:
  moodle-plugin-ci:
    with:
      codebase-check-completeness: extended
```

#### With muted language pack warning for an unpublished plugin

```yaml
name: Moodle Plugin CI

on:
  [...]

jobs:
  moodle-plugin-ci:
    with:
      codebase-check-languagepacks: false
```

#### With specific Behat suite

```yaml
name: Moodle Plugin CI

on:
  [...]

jobs:
  moodle-plugin-ci:
    with:
      behat-suite: "boost_union"
```

#### With increased Behat timeout

```yaml
name: Moodle Plugin CI

on:
  [...]

jobs:
  moodle-plugin-ci:
    with:
      behat-timeout: 3
```

#### With Behat tags filtering

```yaml
name: Moodle Plugin CI

on:
  [...]

jobs:
  moodle-plugin-ci:
    with:
      behat-tags: "@javascript"
```

#### With parallel Behat slices

```yaml
name: Moodle Plugin CI

on:
  [...]

jobs:
  moodle-plugin-ci:
    with:
      behat-slices: 4
```

#### With several Behat web server workers

```yaml
name: Moodle Plugin CI

on:
  [...]

jobs:
  moodle-plugin-ci:
    with:
      behat-webserver-workers: 4
```

#### With SCSS deprecations disabled

```yaml
name: Moodle Plugin CI

on:
  [...]

jobs:
  moodle-plugin-ci:
    with:
      scss-deprecations: false
```

#### With strict Behat result handling disabled

```yaml
name: Moodle Plugin CI

on:
  [...]

jobs:
  moodle-plugin-ci:
    with:
      behat-strict: false
```

#### With a tolerated number of code quality warnings

```yaml
name: Moodle Plugin CI

on:
  [...]

jobs:
  moodle-plugin-ci:
    with:
      phpcs-max-warnings: 3
      phpdoc-max-warnings: 12
      grunt-max-lint-warnings: 2
```

Please note: These parameters are meant to let a particular, known number of warnings pass in a plugin which cannot get rid of these warnings for good reasons. They are not meant to switch warnings off across the board. Set the value to the exact number of warnings which the plugin currently produces, so that any additional warning which appears later on still makes the workflow fail. Keep the value as low as possible and lower it again as soon as warnings have been fixed. A blanket high value defeats the purpose of these checks.

#### With continue-on-error for code quality checks

```yaml
name: Moodle Plugin CI

on:
  [...]

jobs:
  moodle-plugin-ci:
    with:
      phpcs-continue-on-error: true
      mustache-continue-on-error: true
```

### Available input parameters

| Parameter | Type | Required | Default | Configuration variable | Description |
|-----------|------|----------|---------|------------------------|-------------|
| `moodle-core-branch` | string | No | auto-detected | None | Run the tests on this Moodle core branch (if not provided, the branch will be auto-detected from current branch) |
| `plugin-dependencies` | string | No | - | None | List of plugin dependencies with repository and branch (use one dependency per line and separate repository and branch with a comma) |
| `one-db-only` | boolean | No | false | None | Use only PostgreSQL database instead of all configured databases |
| `max-parallel-verify` | number | No | unlimited | None | Maximum number of parallel jobs for the verify job (can be useful if you have really long running Behat tests and do not want to block too many runners at the same time) |
| `redis-enabled` | boolean | No | false | None | Start Redis service before running runtime tests |
| `php-extensions` | string | No | - | None | PHP extensions to install (e.g., "redis", "memcached", "redis,imagick") |
| `docker-compose-file` | string | No | - | None | Path to Docker Compose file (relative to plugin repository root) for starting an additional service |
| `pre-install-script` | string | No | - | None | Custom script to run before installing moodle-plugin-ci (multiline bash script) |
| `extra-config` | string | No | - | None | Additional lines to add to the Moodle config.php after installing moodle-plugin-ci (multiline, one PHP statement per line). The lines are added with `moodle-plugin-ci add-config` and apply to both the PHPUnit and the Behat runs. |
| `behat-suite` | string | No | - | None | The theme to be used for running Behat tests (e.g. "boost_union") |
| `behat-tags` | string | No | - | None | Behat tags to filter which Behat scenarios to run (e.g. "@javascript"). Separate multiple tags with a comma, but without any spaces in-between. |
| `behat-timeout` | number | No | - | None | Behat timeout multiplier (e.g. 3 for 3x timeout) |
| `behat-slices` | number | No | 1 | None | Number of parallel Behat slices to split the Behat run across (1 = no splitting). Each slice runs a subset of the plugin's Behat feature files in its own job, distributed by scenario count. |
| `behat-webserver-workers` | number | No | 1 | None | Number of worker processes of the PHP built-in web server which serves the Behat site (1 = a single process which handles one request at a time). Set it to more than 1 if the plugin lets the site make HTTP requests to its own wwwroot during a Behat scenario. |
| `behat-strict` | boolean | No | true | Supported | Let the runtime tests fail if Behat reports pending or undefined steps (which Behat itself does not treat as failures) |
| `pr-check-diff-contains` | string | No | - | None | Pull request diff must contain this text |
| `pr-check-diff-does-not-contain` | string | No | - | None | Pull request diff must not contain this text |
| `pr-check-body-contains` | string | No | - | None | Pull request body must contain this text |
| `pr-check-body-does-not-contain` | string | No | - | None | Pull request body must not contain this text |
| `pr-check-files-changed` | string | No | - | None | Number of files that must have changed in pull request |
| `pr-check-lines-changed` | string | No | - | None | Number of lines that must have changed in pull request |
| `pr-check-waived-users` | string | No | - | None | Comma-separated list of users exempt from pull request checks |
| `codebase-check-completeness` | string | No | standard | Supported | Which files the Plugin Codebase Completeness Checker requires: `standard`, `extended` or `off`. See below for the files which each value requires. |
| `codebase-check-completeness-casesensitive` | boolean | No | true | Supported | Let the Plugin Codebase Completeness Checker require the file names to match exactly (set to `false` to accept files which differ only in upper and lower case, e.g. `Readme.md` instead of `README.md`) |
| `codebase-check-languagepacks` | boolean | No | true | Supported | Let the Language Pack Checker print a warning if the plugin ships other language packs than the English one |
| `phpdoc-max-warnings` | number | No | 0 | None | Number of warnings which are tolerated in the Moodle PHPDoc Checker (phpdoc) step before it fails. |
| `grunt-max-lint-warnings` | number | No | 0 | None | Number of lint warnings which are tolerated in the Grunt step before it fails. |
| `phpcs-continue-on-error` | boolean | No | false | Supported | Continue on error for Moodle Code Checker (phpcs) |
| `phpcs-max-warnings` | number | No | 0 | None | Number of warnings which are tolerated in the Moodle Code Checker (phpcs) step before it fails. |
| `mustache-continue-on-error` | boolean | No | false | Supported | Continue on error for Mustache Lint |
| `scss-deprecations` | boolean | No | true | Supported | Include SCSS deprecation warnings in Behat tests |
| `skip-non-code-changes` | boolean | No | true | Supported | Skip the static checks, the runtime tests and the runtime verification if a push or pull request changes only files which match the `non-code-paths` patterns |
| `non-code-paths` | string | No | Root Markdown and text files, `.github` templates and Markdown files, `docs` directory, `pix` images | None | Newline-separated patterns of files which do not require code tests, in `.gitignore` style with `*`, `?` and `**` (a pattern with a slash is relative to the repository root, a pattern without a slash matches files in all directories). Replaces the default list. |

### Organization-wide settings via configuration variables

Most parameters of this workflow are specific to a particular plugin and belong into the caller workflow of the plugin repository. Some parameters however control the behaviour of the workflow as a whole and are rather a matter of organization policy than of the particular plugin. To avoid repeating these parameters in the caller workflow of each and every plugin repository, they can also be set via [configuration variables](https://docs.github.com/en/actions/how-tos/write-workflows/choose-what-workflows-do/use-variables) at the organization level for all plugin repositories at once.

| Input Parameter | Corresponding configuration variable | Default |
|-----------------|--------------------------------------|---------|
| `phpcs-continue-on-error` | `MOODLE_PLUGIN_CI_PHPCS_CONTINUE_ON_ERROR` | false |
| `mustache-continue-on-error` | `MOODLE_PLUGIN_CI_MUSTACHE_CONTINUE_ON_ERROR` | false |
| `scss-deprecations` | `MOODLE_PLUGIN_CI_SCSS_DEPRECATIONS` | true |
| `behat-strict` | `MOODLE_PLUGIN_CI_BEHAT_STRICT` | true |
| `codebase-check-completeness` | `MOODLE_PLUGIN_CI_CODEBASE_CHECK_COMPLETENESS` | standard |
| `codebase-check-completeness-casesensitive` | `MOODLE_PLUGIN_CI_CODEBASE_CHECK_COMPLETENESS_CASESENSITIVE` | true |
| `codebase-check-languagepacks` | `MOODLE_PLUGIN_CI_CODEBASE_CHECK_LANGUAGEPACKS` | true |
| `skip-non-code-changes` | `MOODLE_PLUGIN_CI_SKIP_NON_CODE_CHANGES` | true |

The effective value of each of these parameters is resolved in this order of precedence:

1. The input parameter which is passed in the caller workflow, if it deviates from the default value.
2. The configuration variable, if set. As usual in Github, a repository variable takes precedence over an organization variable with the same name.
3. The default value.

The allowed values of a configuration variable are the same as the allowed values of the corresponding input parameter, i.e. `true` and `false` for the boolean parameters and `off`, `standard` and `extended` for `codebase-check-completeness`. Any other value lets the preflight job fail with a clear error message. The preflight job also logs where the effective value of each of these parameters came from.

Please note: As these parameters have default values, Github does not let the workflow tell a parameter which has not been set in the caller workflow apart from a parameter which has been explicitly set to its default value. Both cases are therefore treated alike and let the configuration variable decide. If you want a single plugin repository to deviate from an organization variable and to run with the default value again, set a repository variable with the same name to the default value instead of setting the parameter in the caller workflow.

To set a configuration variable at the organization level, open your organization's settings, go to Secrets and variables, then Actions, switch to the Variables tab and create a new organization variable with the name from the table above and one of its allowed values. Make sure that the repository access of the variable covers your plugin repositories.

### Available secrets

| Secret | Required | Description |
|--------|----------|-------------|
| `GENERIC_USERNAME_1` | No | Generic secret to pass a username to the workflow, if needed |
| `GENERIC_PASSWORD_1` | No | Generic secret to pass a password to the workflow, if needed |
| `GENERIC_USERNAME_2` | No | Generic secret to pass another username to the workflow, if needed |
| `GENERIC_PASSWORD_2` | No | Generic secret to pass another password to the workflow, if needed |

### Automatic Moodle core branch detection

The workflow includes an intelligent Moodle core branch detection that works as follows:

1. **Explicit parameter**: If the `moodle-core-branch` parameter is provided, it is used directly
2. **Branch pattern matching**: If the current plugin branch matches the `MOODLE_XXX_STABLE` pattern, it is used as Moodle core branch as well
3. **Main branch handling**: If the current plugin branch is the `main` branch, the workflow searches for the highest available `MOODLE_XXX_STABLE` branch in the plugin repository and uses it as Moodle core branch
4. **version.php parsing**: When testing feature branches with arbitrary namings, the workflow parses the `$plugin->supported` array to determine the maximum supported Moodle version and uses this as Moodle core branch
5. **Moodle core fallback**: If no `$plugin->supported` line is found in version.php, the workflow queries the official Moodle core repository to determine the highest available `MOODLE_XXX_STABLE` branch and uses it as Moodle core branch as final fallback

### Additional services and PHP extensions

The workflow supports starting additional services that your plugin might need during testing:

#### Redis service
Set `redis-enabled: true` to start a Redis service that will be available at `localhost:6379`. This is useful for plugins that use Redis for caching or session storage.

#### Docker Compose service
For more complex service requirements, you can use the `docker-compose-file` parameter to start an additional service using Docker Compose. Specify the path to your Docker Compose file relative to your repository root (e.g., `'tests/fixtures/openldap-docker-compose.yaml'`). The service will be started before running the runtime tests (run and verify jobs) but not during static tests.

#### PHP extensions
Use the `php-extensions` parameter to install additional PHP extensions needed by your plugin. Specify multiple extensions separated by commas (e.g., `"redis,imagick,memcached"`). The extensions are installed using `shivammathur/setup-php@v2`.

### Pull request content validation

The workflow supports automated pull request content validation using the [github-pr-contains-action](https://github.com/JJ/github-pr-contains-action) action by JJ. These checks only apply to pull requests and run in a pull request job of their own after the preflight job. This job runs only once per workflow run, independently of the static checks and the runtime tests, and it also runs for pull requests which contain non-code changes only. A failing check marks the pull request job as failed, but it does not keep the static checks and the runtime tests from running. Please see JJ's documentation for additional details.

### Plugin codebase completeness check

The static checks include a Plugin Codebase Completeness Checker step which makes sure that the plugin ships the files which it needs. The `codebase-check-completeness` parameter controls which files are required:

- `standard` (the default) requires the files which every Moodle plugin needs:
  - `version.php`
  - `lang/en/<langfile>.php`, the English language file. The `<langfile>` is the plugin's frankenstyle component name which is read from `$plugin->component` in `version.php`. For activity modules, the language file is named after the module name without the `mod_` prefix, as Moodle expects it.
  - `classes/privacy/provider.php`, the privacy provider which Moodle's privacy API expects from every plugin.
  - `COPYING.txt`, the license file.
- `extended` requires these files on top. They are optional for Moodle plugins in general, but at least Moodle an Hochschulen wants to make sure that all of its plugins come with the same set of documentation files:
  - `CHANGES.md`
  - `README.md`
  - `UPGRADE.md`
- `off` skips the step altogether.

The step fails if any of the required files is missing from the plugin's root directory.

By default, the file names have to match the list exactly, including upper and lower case, as the Github runners use a case-sensitive file system. If you set `codebase-check-completeness-casesensitive: false` in your caller workflow, a file whose path differs from the list only in upper and lower case (e.g. `Readme.md` instead of `README.md`) is accepted as well. The workflow log then shows under which name the file was found.

The file lists are not hard-coded in the workflow but maintained in the [files.json](.github/actions/codebase-check/files.json) file of the bundled `codebase-check` action. The `{langfile}` placeholder in a file path is replaced with the name of the plugin's language file as described above.

Please note: The step only checks the plugin itself, not any subplugins which the plugin may contain.

### Language pack check

The static checks also include a Language Pack Checker step which prints a warning if the plugin ships other language packs than the English one in its `lang` directory. For published plugins, the translations are supposed to be managed in [AMOS](https://lang.moodle.org/) rather than being shipped with the plugin, where they would get out of sync with the AMOS translations sooner or later. The warning never fails the step.

If your plugin is not published and legitimately ships its own translations, you can mute this warning by setting `codebase-check-languagepacks: false` in your caller workflow.

### Mustache Lint with upstream templates and a baseline file

Theme plugins like Boost Union often copy Mustache templates from Moodle core or from other plugins and adapt them. These copies inherit all Mustache Lint messages of the upstream template, and fixing them in the copy would make the copy deviate from the upstream template. Additionally, some of the plugin's own templates may be fragments (e.g. single list items) which produce Mustache Lint messages for good reasons.

The workflow therefore checks in the preflight job if the plugin contains `.upstream` template files or a `.mustachelintbaseline` file. If it does, the Mustache Lint step is run with the bundled `mustache-lint` action which accepts Mustache Lint messages in two cases and only fails for all other messages:

- If a file with the same name plus the suffix `.upstream` (e.g. `templates/core/user_menu.mustache.upstream`) exists next to a template, the step lints this file as well. All messages which are also reported for the `.upstream` file are accepted for the template. The `.upstream` file is supposed to contain an unmodified copy of the upstream template.
- If the plugin contains a `.mustachelintbaseline` file in its root directory, all messages which are listed in this file are accepted. The file contains one message per line in the format `<template path>: <message>`, for example:

```
# The smart menu children templates render single menu items which are wrapped into a menu by the calling template.
templates/smartmenus-moremenu-children.mustache: WARNING: HTML Validation error: Element “li” not allowed as child of element “body” in this context.
```

The messages are compared without the line number and without the HTML or JavaScript extract in parentheses, as these depend on the template's example context. The normalized messages are printed in the workflow log, so you can copy them from there into the baseline file. Each message is counted, so if a template reports a message more often than its `.upstream` file or the baseline file, the step fails. Lines starting with `#` and empty lines in the baseline file are ignored, and baseline entries which do not match any message anymore make the step fail as well, so the baseline file always has to be kept up to date.

Please note: Partials which are included by an `.upstream` file are resolved in the same way as for the plugin's template, i.e. the plugin's own template overrides are used. Messages caused by such a partial are still reported for the partial itself.

If a plugin has neither `.upstream` files nor a `.mustachelintbaseline` file, the Mustache Lint step just runs `moodle-plugin-ci mustache` as usual.

### Passing secrets to the workflow

Some plugins require credentials during test execution, for example to connect to an external service such as an LDAP server or a third-party API. If you do not want to add these credentials into the plugin's PHPUnit test files or into the plugin's Behat feature files directly, you can add them to GitHub secrets and use these secrets in your GitHub Actions workflow afterwards.

The problem is that GitHub does not automatically pass secrets to a reusable workflow, at least not across GitHub organizations. Thus, you have to pass them actively within your workflow definition.

Against this background, this workflow supports passing up to two username/password pairs from your plugin repository secrets into the test environment via the four optional secrets `GENERIC_USERNAME_1`, `GENERIC_PASSWORD_1`, `GENERIC_USERNAME_2`, and `GENERIC_PASSWORD_2`.

These secrets are exposed as environment variables of the same name in both the runtime tests job and the runtime verification job. They are not available during static analysis.

#### Usage example to call the workflow with generic secrets

```yaml
name: Moodle Plugin CI

on:
  [...]

jobs:
  moodle-plugin-ci:
    uses: moodle-an-hochschulen/moodle-workflows/.github/workflows/moodle-plugin-ci.yml@main
    with:
      moodle-core-branch: ${{ inputs.moodle-core-branch || github.event.client_payload.moodle-core-branch }}
    secrets:
      GENERIC_USERNAME_1: ${{ secrets.MY_SERVICE_USERNAME }}
      GENERIC_PASSWORD_1: ${{ secrets.MY_SERVICE_PASSWORD }}
```

This example would pick the secrets `MY_SERVICE_USERNAME` and `MY_SERVICE_PASSWORD` from your plugin repository and pass them into the reusable workflow. There, inside your tests, the values are then available as the environment variables `GENERIC_USERNAME_1` and `GENERIC_PASSWORD_1` respectively.

While the names of `MY_SERVICE_USERNAME` and `MY_SERVICE_PASSWORD` are up to your choice and can be aligned to your needs, the names `GENERIC_USERNAME_1` and `GENERIC_PASSWORD_1` are fixed.

#### Using generic secrets in Behat step definitions

If you want to use the generic secrets in a Behat feature, you can create a custom Behat step.

In your plugin's Behat step definitions, read the secrets with PHP's `getenv()` function. It is recommended to validate that the variables are actually set and throw an `ExpectationException` with a clear message if they are not – otherwise Behat would silently use empty credentials and produce confusing test failures.

```php
/**
 * Sets the credentials for connecting to the external service.
 *
 * @Given /^I set the external service credentials$/
 * @return void
 */
public function i_set_the_external_service_credentials(): void {
    $username = getenv('GENERIC_USERNAME_1');
    $password = getenv('GENERIC_PASSWORD_1');

    if ($username === false || $username === '') {
        throw new ExpectationException(
            'GENERIC_USERNAME_1 is not set.',
            $this->getSession(),
        );
    }
    if ($password === false || $password === '') {
        throw new ExpectationException(
            'GENERIC_PASSWORD_1 is not set.',
            $this->getSession(),
        );
    }

    set_config('myservice_user', $username, 'local_myplugin');
    set_config('myservice_password', $password, 'local_myplugin');
}
```

### Behat parallelization

For plugins with a large Behat test suite, the overall runtime can be shortened by splitting the Behat run across several parallel jobs. Set `behat-slices` to the number of slices you want (e.g. `behat-slices: 4`); the default of `1` keeps the Behat run in a single job.

How it works:

1. Before installing the plugin, the workflow scans the plugin's `tests/behat/*.feature` files (including those of subplugins), counts the scenarios in each and distributes the files across the requested number of slices using a greedy, scenario-count-weighted algorithm. This keeps the slices balanced even when feature files differ a lot in size.
2. Each feature file gets an additional `@behat_slice_<n>` tag on its tag line. Because the distribution is deterministic, every slice job computes the exact same assignment.
3. The runtime test jobs (run and verify) are multiplied by the number of slices, and each slice job runs Behat filtered to its own `@behat_slice_<n>` tag. If you also provide `behat-tags`, your tags and the slice tag are combined so that both conditions must match.

Notes:

- The splitting happens per feature file, not per scenario. A single feature file always runs within one slice.
- If you configure more slices than the plugin has feature files, the surplus slice jobs will simply run no scenarios (and pass quickly). Choose a slice count that fits the number of feature files.
- Slicing applies to both the run and the verify job, so the total number of runtime jobs grows accordingly. Combine it with `max-parallel-verify` if you want to limit how many verify jobs run at the same time.

### Strict Behat result handling

Behat does not treat pending steps or undefined steps as failures. It just skips the rest of the affected scenario and exits with code 0, which lets the Behat step pass although the scenario has not really been tested. Such glitches can easily go unnoticed in the workflow log.

Typical causes are:

- A `the following "x" exist:` step which uses an entity that the plugin's Behat generator does not know. This happens, for example, when a scenario is backported to an older plugin branch whose generator does not provide the entity yet. Moodle reports this as a pending step with the message `"x" is not a known type of entity that can be generated`.
- A step without a matching step definition, which Behat reports as an undefined step.

The workflow therefore scans the Behat summary (e.g. `12 scenarios (11 passed, 1 pending)`) after the Behat run and fails the runtime tests if any pending or undefined steps were reported. The list of pending steps and the summary lines are printed in the workflow log.

This check is enabled by default. If your plugin intentionally contains pending or undefined steps, you can disable it by setting `behat-strict: false` in your caller workflow or by setting the `MOODLE_PLUGIN_CI_BEHAT_STRICT` configuration variable to `false` in your organization or repository. The Behat run itself is not changed by this setting, it only controls whether pending or undefined steps let the runtime tests fail.

### Behat web server supervision

moodle-plugin-ci runs the Behat tests against PHP's built-in web server (`php -S localhost:8000`). By default, it starts this server as a single process, discards its output and does not restart it if it dies. If the server crashes in the middle of a long Behat run, every remaining scenario fails with `Connection refused`, the automatic reruns of moodle-plugin-ci hit the dead server as well and the whole job is lost, although only a single scenario was actually affected by the crash.

The workflow therefore does not let moodle-plugin-ci start the servers. Instead, it starts Selenium itself (with the same options as moodle-plugin-ci) and runs the PHP web server in a supervisor loop which starts the server again immediately if it exits for whatever reason. A crash then only affects the scenario which was running at that moment, and this scenario is picked up by the automatic rerun.

The output of the PHP web server, including its exit codes, is written to a log file:

- After the Behat run, the workflow prints a warning if the web server had to be restarted, together with the exit codes and the last requests before each exit.
- If the Behat run fails or if the web server had to be restarted, the log file is uploaded as the `PHP web server log` artifact. In the second case this happens even if the job passed, so that the cause of the crash can be examined.

No configuration is needed for this, it is always active. If you set `MOODLE_BEHAT_SELENIUM_IMAGE` in your environment, it is respected just like moodle-plugin-ci does.

### Behat web server workers

By default, the PHP built-in web server which serves the Behat site is a single process which handles one request at a time. This is a problem for plugins which let the Moodle site make an HTTP request to its own wwwroot while it renders a page, e.g. to check if a URL of the plugin is available. The second request waits in the queue until the first request is done, but the first request waits for the second one. This deadlock is only resolved by the timeout of the second request, so the request fails and the Behat scenario can't pass, although it passes on a real webserver like Apache.

If your plugin needs such requests, set `behat-webserver-workers` to the number of worker processes you want (e.g. `behat-webserver-workers: 4`). The workflow then passes this number to the PHP web server as `PHP_CLI_SERVER_WORKERS`, so that several requests are served in parallel, like on a real webserver. The default of `1` keeps the single process.

Notes:

- With several workers, all Behat scenarios of the plugin are served in parallel. Moodle handles concurrent requests within the same session with its session locking, but you should watch the first runs for flaky scenarios which did not show up before.
- With several workers, the PHP web server consists of a main process and the given number of worker processes, which are forked from the main process. The main process accepts requests as well, so `behat-webserver-workers: 3` results in four processes which serve requests.

How the workers interact with the [Behat web server supervision](#behat-web-server-supervision):

- If the main process crashes, the worker processes exit as well. The supervisor loop restarts the server with the same number of workers, logs the exit code and counts the restart, just like with a single process.
- If a worker process crashes, the main process does not replace it. The server keeps running with one worker less, and as the server process as a whole did not exit, the supervisor loop neither restarts the server nor logs or counts the crash.
- If all worker processes have crashed, only the main process is left. The server then handles one request at a time again and requests which the site makes to its own wwwroot run into their timeout again, until the main process crashes as well and the supervisor loop restarts the whole server.

This behaviour is accepted as worker crashes should be rare and a run which has lost all its workers is still caught by the failing scenarios. If you see scenarios which make requests to the site's own wwwroot fail late in a long Behat run, consider raising the number of workers.

### Flaky Behat scenario reporting

moodle-plugin-ci reruns failed Behat scenarios automatically. If a scenario fails in the first attempt and passes in the rerun, the Behat step is green and the job passes. The job log then only holds the generic Behat error message of the first attempt together with a truncated HTML snippet of the page, and the Behat faildump with the screenshot and the full HTML of the failed step would normally be discarded because the job did not fail. This makes flaky scenarios hard to investigate.

The workflow therefore detects such reruns from the Behat output:

- After the Behat run, the workflow prints a warning if scenarios had to be rerun, together with the failed steps of the first attempt.
- If the Behat run fails or if scenarios had to be rerun, the faildump is uploaded as the `Behat Faildump` artifact. In the second case this happens even if the job passed, so that the screenshots and the HTML of the failed steps from the first attempt can be examined.

No configuration is needed for this, it is always active.

### CLI tool

For programmatic triggering of Moodle Plugin CI workflows – instead of having them triggered by pull requests and pushes or even manually through the Github actions GUI – you can use the provided CLI script to make Github API calls. This comes particularly handy when you want to trigger fresh build of multiple plugins after a new Moodle core minor / major version has been released.

#### Prerequisites

To use the script, you need a GitHub Personal Access Token with the following permissions on the targeted repository:

  - `actions:write`
  - `contents:write`
  - `metadata:read`

#### Basic usage

```bash
# Test on main plugin branch, auto-detect Moodle core branch
./cli/moodle-plugin-ci.sh -t THE_GITHUB_TOKEN -r theme_boost_union

# Test on main plugin branch and specific Moodle core branch
./cli/moodle-plugin-ci.sh -t THE_GITHUB_TOKEN -r theme_boost_union -c MOODLE_500_STABLE

# Test on specific plugin branch, auto-detect Moodle core branch
./cli/moodle-plugin-ci.sh -t THE_GITHUB_TOKEN -r theme_boost_union -p feature-branch

# Test on specific plugin branch and specific Moodle core branch
./cli/moodle-plugin-ci.sh -t THE_GITHUB_TOKEN -r theme_boost_union -c MOODLE_500_STABLE -p my-feature

# Using environment variable for GitHub token
export GITHUB_TOKEN=your_token_here
./cli/moodle-plugin-ci.sh -r theme_boost_union -p feature-branch

# Show help with all options
./cli/moodle-plugin-ci.sh -h
```


moodle-release workflow
----------------------

An automated release workflow for publishing Moodle plugins to the [Moodle Marketplace](https://marketplace.moodle.com/) based on Moodle HQ's [moodle-plugin-release](https://github.com/moodlehq/moodle-plugin-release) tool.

### Heads-up

Before you add this workflow to your plugin, you should note the following:

Since the [transition of the good old Moodle plugins directory to the Moodle Marketplace](https://moodle.com/news/moodle-marketplace-is-here/), this workflow does not provide an additional benefit to the official Moodle HQ solution anymore.

It is just kept and maintained as glue code to make sure that existing plugin repositories which already used this workflow to publish to the good old Moodle plugins directory do not have to update all of their Github action workflows.

If you intend to add this workflow to a new plugin, please consider using the [Moodle HQ workflow](https://github.com/moodlehq/moodle-plugin-release) directly instead.


### Usage

Create a workflow file in your plugin repository at `.github/workflows/moodle-release.yml`:

```yaml
name: Moodle Plugin Release

on:
  push:
    tags:
      - v*
  workflow_dispatch:
    inputs:
      tag:
        description: 'Git tag to be released'
        required: true

jobs:
  release:
    uses: moodle-an-hochschulen/moodle-workflows/.github/workflows/moodle-release.yml@main
    secrets:
      MOODLE_ORG_TOKEN: ${{ secrets.MOODLE_ORG_TOKEN }}
```

### Available parameters

| Parameter | Type | Required | Default | Description |
|-----------|------|----------|---------|-------------|
| `tag` | string | No | The tag from the triggering event | Git tag to be released. You normally do not need to set this: on a tag push as well as on a `workflow_dispatch` run with a `tag` input, the workflow picks the tag up on its own. |
| `release_notes` | string | No | - | Release notes to be published. You normally do not need to set this either, see the notes below about how the release notes are determined. |
| `plugin-name` | string | No | - | Deprecated and ignored, see the notes below. |

### Required Github actions secrets

| Secret | Description |
|--------|-------------|
| `MOODLE_ORG_TOKEN` | API token for Moodle Marketplace (see https://moodledev.io/general/community/plugincontribution/moodlemarketplaceapi#create-an-api-token for help) |

### Important note about the token naming

The Moodle HQ workflow to publish to the good old Moodle plugins directory required a `MOODLE_ORG_TOKEN` secret while the Moodle Marketplace requires a `MOODLE_MARKETPLACE_TOKEN` secret.

This workflow here continues to expect a `MOODLE_ORG_TOKEN` secret so that you do not have to change anything in your caller workflows.

That `MOODLE_ORG_TOKEN` secret from your plugin is mapped to the `MOODLE_MARKETPLACE_TOKEN` secret before calling the Moodle HQ tool.

### How to transition existing repositories to releasing to the Moodle Marketplace

If you have a plugin repository which used this workflow successfully before to publish to the good old Moodle plugins directory, these are the steps to transition your release process to the Moodle Marketplace:

* Login to the [Moodle Marketplace](https://marketplace.moodle.com/) with your Moodle Marketplace account (which has the rights to publish new releases of the particular plugin, of course).
* Go to the [Account security page](https://marketplace.moodle.com/account/security).
* Create a new token without an expiry date.
* Go to your Github repository's or organization's actions secrets management page.
* Update the value of the existing `MOODLE_ORG_TOKEN` secret and set the token which you just created in the Moodle Marketplace as its new content.
* (Sometime later) Try to publish a new release by pushing a new tag to Github.

### More things to know about the Moodle Marketplace release process

Compared to the previous release process which published to the good old Moodle plugins directory, the Moodle HQ tool works differently in some aspects which are relevant for your plugin repository:

* The plugin's frankenstyle name is not derived from the Github repository name anymore. It is read from the `$plugin->component` setting in the `version.php` file in the root of your plugin repository. Your repository does not have to follow the `moodle-<frankenstyle_pluginname>` naming convention anymore. Consequently, the `plugin-name` parameter of this workflow has become pointless. It is still accepted, but ignored, so that plugin repositories which set it do not break. You can remove it from your caller workflow at any time.
* Your ZIP package is not downloaded from Github anymore. It is built within the workflow run from the tagged code with `git archive`. If your repository ships a `.gitattributes` file with `export-ignore` entries, these files will not be part of the released ZIP package.
* The release notes are determined in this order: the `release_notes` parameter of this workflow if you set it, then the description of the Github release which belongs to the tag, then the first changelog file which exists in the root of your plugin (`CHANGES.md`, `CHANGES.txt`, `CHANGES.html`, `CHANGES`, `CHANGELOG.md`, `CHANGELOG.txt`, `CHANGELOG.html`, `CHANGELOG` or `UPGRADING.md`, matched regardless of upper and lower case). If none of these yields anything, the plugin version is published without any release notes. Please note that the changelog file is published as a whole, not just the section which belongs to the released version.


moodle-housekeeper workflow
---------------------------

A workflow which lets a Moodle plugin repository check itself against the housekeeping configuration of its organization and which fails if the repository deviates from it.

Plugin repositories which are maintained by the same organization should look alike: the same branch and tag naming, the same README structure, the same boilerplate texts. In reality, they drift apart over time. This workflow compares a plugin repository with the configuration and the README template of its organization regularly, so that such a drift does not go unnoticed.

### What is checked

The workflow reads the file `housekeeping.yml` from the housekeeping repository of the organization. Every check is a step of its own in the workflow run, so the run shows at a glance which checks failed. A failed check does not keep the remaining checks from running.

| Step | What is checked |
|------|-----------------|
| Check the branches | The repository only has branches which the configuration allows. A branch which is named after an issue is only allowed as long as this issue is open. |
| Check the consistency of the branches | The default branch is a copy of the newest release branch, and the workflow files are the same on all checked branches, see below. |
| Check the tags and the release information | All tags follow the naming scheme of release tags. The newest release tag is the release which `version.php` declares in `$plugin->release` and which the topmost release section in `CHANGES.md` describes. A leading `### Unreleased` section in `CHANGES.md` is skipped. A release branch is compared with the newest release tag of its Moodle release, so `MOODLE_502_STABLE` with the newest tag which starts with `v5.2`. In addition, `version.php` declares the Moodle release of its branch as the only supported one in `$plugin->supported`, so `[503, 503]` on `MOODLE_503_STABLE` and on the default branch of a repository whose newest release branch is this one. |
| Check the releases | Changes which `CHANGES.md` lists as unreleased do not stay unreleased for too long, and the newest release tag of each Moodle release has been released successfully by the release workflow, see below. |
| Check README.md against its template | `README.md` follows the template of the organization, see below. |
| Check UPGRADE.md against its template | `UPGRADE.md` follows the template of the organization, see below. |
| Check SECURITY.md against its template | `SECURITY.md` follows the template of the organization, see below. |
| Check CHANGES.md against its template | `CHANGES.md` follows the template of the organization, see below. |
| Check the entries in CHANGES.md | The release sections and the entries in `CHANGES.md` have the expected form, see below. |
| Check the caller workflows | The caller workflows of the repository are identical to the caller templates of this collection, see below. |
| Check the copied files | The files which every plugin ships as a copy of a template of this collection, like `COPYING.txt`, exist and are identical to their templates, see below. |

In a private repository, the workflow has three additional steps which check the repository settings which it is able to read, the topics and the issue labels. In public repositories, these steps are skipped, as the settings are covered by the moodle-janitor workflow there, which in turn is not able to look at private repositories.

Each check is an action of its own in the folder [.github/actions/housekeeping](.github/actions/housekeeping) of this collection.

For an example of a configuration, see the [housekeeping.yml of Moodle an Hochschulen e.V.](https://github.com/moodle-an-hochschulen/moodle-housekeeping/blob/main/housekeeping.yml).

### Which branches are checked

Apart from the first step, which looks at the names of all branches, the steps check the content of the default branch and of the release branches of the repository. Which release branches these are is not part of the housekeeping configuration of an organization. It is defined for all organizations in the file [matrix.json](.github/workflows/moodle-plugin-ci.matrix/matrix.json) of this collection, in the field `housekeeping` of each Moodle release:

| Value | Meaning |
|-------|---------|
| `stable` | The release is supported, its release branch is checked. |
| `security` | The release only gets security fixes, its release branch is checked. |
| `unsupported` | The release is not supported anymore, but its release branch is still checked. |
| `none` | The release branch is not checked. |
| `development` | The entry is the development branch of Moodle, which does not have a release branch in a plugin repository. |

A release branch which a repository does not have is not a deviation, as a plugin may have been started after a Moodle release or may have been dropped for the releases after it.

The report names the branches which a finding was found on, together with the value of the field `housekeeping` of their release, for example `MOODLE_501_STABLE` (security). A finding which several branches share is shown once, followed by these branches.

### How the releases are checked

The housekeeping configuration switches two rules on, each of them by its setting:

```yaml
content:
  releases:
    unreleased_max_days: 7
    workflow: moodle-release.yml
```

Both rules look at the default branch and at every checked release branch. The newest release tag of a release branch is the newest tag of its Moodle release, for example the newest tag which starts with `v5.2` on `MOODLE_502_STABLE`. The newest release tag of the default branch is the newest release tag of all.

With `unreleased_max_days`, changes must not stay unreleased for longer than this number of days:

* Changes only count as unreleased if `CHANGES.md` lists them in a topmost section `### Unreleased` and if there are commits on the branch after its newest release tag. So it is still possible to commit changes without adding them to `CHANGES.md`, for example changes to the workflow files. Such commits are never reported.
* The age is counted from the date of the oldest entry in the section `### Unreleased`. With 7 days, an entry from the 10th of December is reported from the 18th of December on.
* A branch which nothing has been released from yet is not checked.
* Every branch is checked on its own, and a single branch with changes which are unreleased for too long lets the step fail.

With `workflow`, the newest release tag of each Moodle release has to be released successfully by this workflow of the repository:

* The step looks for the runs of the workflow which were started for the tag. If one of them succeeded, the tag counts as released. If none of them succeeded, the step reports the result of the last run.
* To release a tag again after a failed run, run the failed jobs of this run again or start the workflow manually and choose the tag in "Use workflow from". A run which was started manually from a branch does not belong to the tag, even if the tag was entered as its input, and is not found by the step.
* A run which is still in progress is not reported.
* Github does not keep the runs of a workflow forever. So a tag without any run is only reported if the tag is not older than 90 days.
* Only the newest release tag of each Moodle release is checked, older tags are not looked at.
* Whether the release is really listed in the Moodle Marketplace afterwards is not checked.
* The rule only applies to a public repository whose plugin is published in the Moodle Marketplace. In a private repository and in a public repository whose plugin is not published there, it is skipped, as there is nothing to release. To learn whether a plugin is published, the step asks the Moodle Marketplace for the page of the plugin, like the comparison of `README.md` with its template does. If the Marketplace does not answer with a clear yes or no, the repository is reported as not checkable. The Marketplace is never asked for a private repository.

### How README.md, UPGRADE.md, SECURITY.md and CHANGES.md are compared with their templates

The housekeeping configuration names a template for each of these files. A template is a file like the one which it describes, with some additional markers:

* A part between a `==OPTIONAL==` line and a `==END OPTIONAL==` line is optional. This is either a whole section including its heading or a piece of text within a section.
* Alternative texts of a section are separated by `==OR==` lines.
* A part between a line like `==SINCE 503==` and a `==END SINCE==` line belongs to the template from this Moodle release on, and only from then on. The marker names the release like the release branch does, so `503` stands for Moodle 5.3 and its branch `MOODLE_503_STABLE`. Such a part is either a whole section including its heading or one or more paragraphs within a section. On the branches of this Moodle release and of newer ones, it is a part of the template like any other. On the branches of older Moodle releases, it must not exist: A section in it is reported if the file has it, whatever its text is, and a paragraph in it is reported if the section has it literally. A release branch belongs to the Moodle release which it is named after. The default branch belongs to the release of the newest release branch of the repository, as it is a copy of this branch. If the repository does not have any release branch, the part is expected on the default branch.
* A part between a line like `==PUBLISHED==` and the matching line `==END PUBLISHED==` only belongs to the template of some repositories. `PUBLISHED` stands for a public repository whose plugin is published in the Moodle Marketplace, `UNPUBLISHED` for a public repository whose plugin is not published there and `PRIVATE` for a private repository. A text which applies to two of them is written down once for each. This is how the README template has badges which only some repositories carry, like the one of the Moodle Marketplace, and how it has different texts on where the plugin is published. Unlike with alternative texts, the file cannot choose here: It has to contain the part which fits its repository. To learn whether the plugin of a public repository is published, the workflow asks the Moodle Marketplace for the page of the plugin, e.g. `https://marketplace.moodle.com/plugins/local_sandbox`. A plugin which has this page is published. If the Marketplace does not answer with a clear yes or no, the file is reported as not checkable. The Marketplace is never asked for a private repository, and it is only asked at all if the template has such parts.
* Text in square brackets like `[The motivation to write this plugin]` is a placeholder which is replaced individually in each plugin. The placeholders `[component_pluginname]`, `[organisation]` and `[branch]` stand for the plugin name (the repository name without the `moodle-` prefix), for the owner of the repository and for the branch which the file is on. So if the template has `[branch]` in the workflow badge of the README, the badge has to name `main` on the default branch and `MOODLE_503_STABLE` on this release branch.

For examples, see the [templates of Moodle an Hochschulen e.V.](https://github.com/moodle-an-hochschulen/moodle-housekeeping/tree/main/templates).

For each file, the workflow checks:

* that the file starts with the title of the template
* that all sections of the template which are not optional exist. A part of a template heading in square brackets is optional, so the template heading `How this plugin works [ / Pitfalls]` is matched by `How this plugin works` as well as by `How this plugin works / Pitfalls`.
* that the sections of the template appear in the order of the template. Additional sections which are not part of the template are allowed at any position.
* that a section whose template text does not contain any placeholder (apart from the plugin name, the owner and the branch) contains the paragraphs of the template text, or of one of its alternatives, literally and in the given order. Additional paragraphs are allowed. Sections with placeholders are not compared, as they are written individually for each plugin. The same applies to the introduction between the title and the first section.
* that a text which is not compared for this reason still contains the paragraphs of the template which name the branch. This is how the workflow badge is checked: It is part of the individually written introduction, but it has to name the branch which the file is on. The paragraph of the file has to be exactly the one of the template, so further badges next to the workflow badge are not allowed.
* that the introduction does not contain any image which the introduction of the template does not have. This is how a badge is found which was added in a paragraph of its own. If the paragraph with the badges itself is not the one of the template, this is reported once and its images are not listed again. Images in the sections are not looked at, as a section may show screenshots.

In a theme repository, the files may say `this theme` and `the theme` where the template says `this plugin` and `the plugin`, in headings as well as in texts. Furthermore, the section `Theme support` of the template is optional in a theme repository, as it describes which themes a plugin supports and a theme does not have anything to say there.

If one of the three files does not exist, the steps which check this file fail and report the missing file.

### How the entries in CHANGES.md are checked

Within `CHANGES.md`, the workflow additionally checks the release sections:

* A release section is headed by `### Unreleased`, which is only allowed as topmost section, or by `### ` and a release tag like `### v5.3-r1`.
* An entry of a release section has the form `* YYYY-MM-DD - Description of the change`. It may be continued in the following lines if these are indented.

The description may start with a category like `Bugfix: `, but the categories themselves are not checked. A wrong category would only be noticed here after it has been merged, so this belongs into the review of a pull request.

Existing changelogs do not have to be rewritten: The housekeeping configuration names a date, and the rules are applied from the top of the file down to the first release section which only has entries which are older than this date. This section and all sections below it are regarded as history.

### How the caller workflows are checked

The housekeeping configuration lists the caller workflows which every plugin repository has in `.github/workflows`. Each of them is compared with the caller template of the same name in the [templates folder](templates) of this collection. These templates are identical to the basic setups which are shown in the Usage sections of this document.

A caller workflow has to contain all lines of its template, in the same order and without anything in between. The only exception are the `with:` and `secrets:` blocks of a job: There, the caller may have additional lines, as a plugin may pass additional inputs and secrets to the workflow which it calls.

### How the copied files are checked

The housekeeping configuration lists the files which every plugin repository has in its root as an exact copy of a template, like `COPYING.txt` with the text of the GNU General Public License. Each of them is compared with the template of the same name in the [templates folder](templates) of this collection.

Such a file has to exist and it has to be identical to its template, including its line endings. If it is not, the report names the first line which differs.

### How the consistency of the branches is checked

The housekeeping configuration switches two rules on:

* The default branch is a copy of the newest release branch which the repository has. All files have to be identical, with two exceptions: The badges in `README.md` may name another branch, which applies to the workflow badge and to a badge which reads a file like `version.php` from a branch of the repository, and the plugin dependencies in the `plugin-dependencies` input of `.github/workflows/moodle-plugin-ci.yml` may be taken from other branches.
* The workflow files in `.github/workflows` are the same on the default branch and on all checked release branches. Here as well, the plugin dependencies in `moodle-plugin-ci.yml` may be taken from other branches. In addition, a release branch may lack dependencies which the default branch has, as an older version of a plugin may not have needed them yet.

Which branch a plugin dependency is taken from is not checked, as a dependency does not necessarily have a branch for every Moodle release.

### Things to know

* The workflow only reads. It reports deviations, but it never changes the repository.
* Every run checks all branches which are named above, regardless of the branch or tag which triggered it. Github only runs scheduled workflows from the default branch, so a release branch is not able to check itself regularly.
* The run for a release tag is started from the workflow file of the tagged commit. So the caller workflow file has to exist on the release branches as well, which the check of the caller workflows makes sure.
* Every check writes its part of the report to the summary of the workflow run. If a check finds at least one deviation or can not be carried out, its step fails and with it the workflow run.
* As long as a branch does not have any release tag, the release in its `version.php` and `CHANGES.md` is not checked.
* As long as a repository does not have any release branch, `$plugin->supported` in its `version.php` is not checked.
* The housekeeping repository has to be public, or the calling repository is not able to read it.
* The workflow does not run in forks. This is meant for the case that someone else forks your plugin repository, as the owner of such a fork does not have a housekeeping repository. However, a plugin repository of your organization which is itself a fork of another repository is skipped as well.
* Github disables scheduled workflows in public repositories after 60 days without repository activity. The workflow enables the calling workflow again on every scheduled run to prevent this.

### Usage

Create a workflow file in your plugin repository at `.github/workflows/moodle-housekeeper.yml`:

```yaml
name: Moodle Housekeeper

on:
  schedule:
    - cron: '0 3 * * 1'
      timezone: "Europe/Berlin"
  push:
    tags:
      - v*
  workflow_dispatch:

jobs:
  housekeeper:
    uses: moodle-an-hochschulen/moodle-workflows/.github/workflows/moodle-housekeeper.yml@main
    permissions:
      contents: read
      issues: read
      actions: write
```

The permissions are needed for:

| Permission | Needed for |
|------------|------------|
| `contents: read` | Reading the branches, the tags and the files of the repository. |
| `issues: read` | Looking up whether the issue which a branch is named after is still open, and reading the issue labels in a private repository. |
| `actions: write` | Enabling the calling workflow again on every scheduled run, see above, and reading the runs of the release workflow. |

If the organization also runs the moodle-janitor workflow, the janitor expects the caller workflow file in every Moodle plugin repository. It reports if the file is missing, if the workflow is disabled or if its last run did not succeed.

### Available input parameters

| Parameter | Type | Required | Default | Description |
|-----------|------|----------|---------|-------------|
| `housekeeping-repository` | string | No | `<owner>/moodle-housekeeping` | The repository which holds the housekeeping configuration, as owner/name. By default, this is the repository `moodle-housekeeping` of the owner of the calling repository. |
| `housekeeping-ref` | string | No | The default branch | The branch, tag or commit of the housekeeping repository to read the configuration from. |
| `config-file` | string | No | housekeeping.yml | Path to the housekeeping configuration within the housekeeping repository. |


moodle-janitor workflow
-----------------------

A workflow which checks the settings of all public Moodle plugin repositories of a Github organization against a housekeeping configuration and reports every deviation. It is the counterpart of the moodle-housekeeper workflow: A repository is not able to read most of its own settings with the token of a workflow run, so the settings are checked centrally for the whole organization.

Keeping the Github settings of many plugin repositories identical is hard: Settings are changed by hand, Github introduces new settings, and a new repository starts with defaults which differ from what the organization wants. This workflow compares the repositories with a configuration file regularly, so that such a drift does not go unnoticed.

### What is checked

The workflow reads the file `housekeeping.yml` from the repository which calls it and checks every public and non-archived Moodle plugin repository of the organization. Every check is a step of its own in the workflow run and covers all repositories, so the run shows at a glance which checks failed. A failed check does not keep the remaining checks from running.

| Step | What is checked |
|------|-----------------|
| Find the repositories which are under housekeeping | Nothing yet, this step collects the repositories for the following steps. |
| Check the security configuration of the organization | The code security configuration of the organization. |
| Check the repository settings | The general repository settings (features, merge options, default branch) and that the repository has a description. |
| Check the home page sections | The sections which are shown on the repository home page. |
| Check the topics | The required topics are set, there is no topic which is neither required nor optional, and a temporary topic is not set for longer than it is allowed (see below). |
| Check the Github Actions settings | The Github Actions settings. |
| Check the security settings | The security settings. |
| Check the rulesets and the branch protection | The rulesets for branches and tags, including the number of entries of their bypass lists (see below), and that classic branch protection rules do not exist anymore. |
| Check the access | The roles of the users who are entered directly at the repository and the roles of the teams which are entered at the repository. Each of them has a maximum role of its own in the configuration. The report only says how many users or teams exceed it and does not name them. Organization roles are not checked (see below). |
| Check the webhooks | The repository does not have any webhook, if the configuration forbids webhooks (see below). |
| Check the issue labels | The issue labels. |
| Check the housekeeper workflows | The repository contains the housekeeper workflow (see the moodle-housekeeper workflow above), it has not been disabled and its last run succeeded. For a failed run, the report names the steps which failed. |
| Check the protection of the housekeeping repository | This step does not look at the plugin repositories, but at the repository which runs the workflow: Its default branch can only be changed by admins, and the environment which holds the private key of the housekeeping Github App only accepts this branch. See the section about registering the housekeeping Github App below. |

A repository is under housekeeping if it carries the topic or contains the housekeeper workflow file which are named in the configuration.

Each check is an action of its own in the folder [.github/actions/housekeeping](.github/actions/housekeeping) of this collection.

For an example of a configuration, see the [housekeeping.yml of Moodle an Hochschulen e.V.](https://github.com/moodle-an-hochschulen/moodle-housekeeping/blob/main/housekeeping.yml).

### How the topics are checked

The required topics have to be set, and a topic which is neither required nor optional is reported. A topic can be temporary, which means that it is only allowed in the early days of a plugin:

```yaml
topics:
  optional:
    - wip
    - unproven
  temporary:
    wip:
      months_after_first_release: 0
    unproven:
      months_after_first_release: 3
```

* A release is a tag which follows the naming scheme of release tags in `content.tags.release_pattern`. The first release is the oldest of these tags.
* With `months_after_first_release: 0`, the topic is only allowed as long as the repository does not have any release tag. In the example above, a repository with the topic `wip` is reported as soon as its plugin has been released.
* With a higher number, the topic is allowed until this number of months has passed since the first release. In the example above, a repository whose first release tag is from the 10th of December and which still carries the topic `unproven` is reported from the 10th of March on.
* A plain tag does not know when it was set, so the date of the commit which it points to is taken instead. Only a tag which was set with a message of its own (an annotated tag) is taken with its own date.
* A temporary topic still has to be listed as required or optional to be allowed at all.

### How the bypass lists of the rulesets are checked

Github only tells a token which is allowed to change a ruleset who is on its bypass list. The housekeeping Github App is only allowed to read, so the workflow just learns how many entries a bypass list has. It reports if a bypass list has more or less entries than the configuration expects, but it is not able to notice if an entry was replaced by another one. In the check of the housekeeping repository, a bypass list with a single entry is taken as the repository admin role. The report says so whenever this limitation applies.

### How the access is checked

The check of the access only looks at the users and teams which are entered at the single repository. It does not look at organization roles like `all_repo_write`, which an organization owner can assign to a user or a team and which grant a role in all repositories of the organization at once. It does not look at the organization owners either, who are always admins of all repositories. So a user or a team may have a higher role in a repository than the configuration allows without the workflow reporting it. Who holds an organization role is shown in the settings of your organization in the Organization roles section under Role assignments.

### How the webhooks are checked

The webhooks are only checked if the configuration forbids them:

```yaml
webhooks:
  allowed: false
```

* With this setting, every webhook of a repository is a deviation, whether it is active or not.
* Without the `webhooks` section or with `allowed: true`, the step does not read the webhooks and reports that it did not check them.
* The URL of a webhook may contain a secret, so the report only says how many webhooks a repository has and not where they point to.
* The housekeeping Github App needs the repository permission Webhooks for this check, see the section about registering the housekeeping Github App below. Without this permission, the step reports for every repository that it could not be checked.
* Webhooks of the organization are not checked.

### Variants of the configuration

The configuration is the same for all repositories of the organization and does not name single repositories. If a group of repositories needs other values, add a variant to the configuration. A variant names a topic, and for the repositories which carry this topic, its values replace the values of the same sections of the configuration:

```yaml
access:
  teams_max_role: triage

housekeeper:
  mode: enforce

variants:
  - topic: wip
    access:
      teams_max_role: admin
    housekeeper:
      mode: report
```

Variants currently only support the sections `access` and `housekeeper`. A variant with another section lets the checks end with an error instead of ignoring it silently. The topic of a variant has to be allowed in the `topics` section as well.

The setting `housekeeper.mode` says what the findings of the step "Check the housekeeper workflows" mean. With `enforce`, which is the default, they are deviations. With `report`, they are shown in the report and marked as reported only, but they do not let the step fail. In the example above, a repository with the topic `wip` whose housekeeper workflow is missing, disabled, has not run yet or failed in its last run does not let the moodle-janitor workflow fail. The moodle-housekeeper workflow itself does not know such an exception, it fails in the repository as in every other one.

### Things to know

* The workflow only reads. It reports deviations, but it never changes a repository or the organization.
* The workflow only looks at public repositories. Private repositories are neither read nor mentioned in the report, so the workflow can run in a public repository.
* The report does not contain the names of users. If users are entered directly at a repository with a higher role than allowed, only their number is reported.
* Github does not offer an API for the sections on the repository home page. They are checked by inspecting the rendered home page, which may stop working when Github changes its markup. In this case, the check is reported as not being carried out.
* A check which could not be carried out, for example because the Github App lacks a permission, lets the workflow fail just like a deviation.
* Github disables scheduled workflows in public repositories after 60 days without repository activity. The workflow enables the calling workflow again on every scheduled run to prevent this.

### Usage

Each organization needs a repository of its own which holds the housekeeping configuration, by convention named `moodle-housekeeping`. This repository has to be public if the plugin repositories should read the configuration as well.

Create a workflow file in this repository at `.github/workflows/moodle-janitor.yml`:

```yaml
name: Moodle Janitor

on:
  schedule:
    - cron: '0 4 * * 1'
      timezone: "Europe/Berlin"
  workflow_dispatch:

jobs:
  janitor:
    uses: moodle-an-hochschulen/moodle-workflows/.github/workflows/moodle-janitor.yml@main
    permissions:
      contents: read
      actions: write
    secrets:
      HOUSEKEEPING_APP_PRIVATE_KEY: ${{ secrets.HOUSEKEEPING_APP_PRIVATE_KEY }}
```

The permissions are the permissions of the workflow run within the calling repository itself, they do not grant anything in the plugin repositories:

| Permission | Needed for |
|------------|------------|
| `contents: read` | Reading the housekeeping configuration from the calling repository. |
| `actions: write` | Enabling the calling workflow again on every scheduled run, see above. |

### Available input parameters

| Parameter | Type | Required | Default | Description |
|-----------|------|----------|---------|-------------|
| `environment` | string | No | housekeeping | Name of the environment in the calling repository which holds the configuration variable and the secret of the housekeeping Github App. |
| `config-file` | string | No | housekeeping.yml | Path to the housekeeping configuration in the calling repository. |

### Required configuration variables and secrets

| Name | Kind | Description |
|------|------|-------------|
| `HOUSEKEEPING_APP_CLIENT_ID` | Configuration variable | The client ID of the housekeeping Github App of the organization. |
| `HOUSEKEEPING_APP_PRIVATE_KEY` | Secret | The private key of the housekeeping Github App of the organization. |

Both belong into an environment of the calling repository, see the next section. The secret has to be passed in the caller workflow as shown above, even though it is stored as an environment secret.

### Registering the housekeeping Github App

The workflow needs to read settings which are only visible to repository admins. It gets this access from a Github App which only has read permissions. Each organization registers a Github App of its own, so that the private key of one organization never grants access to another one.

Register the Github App:

* Open the settings of your organization, go to Developer settings, then GitHub Apps, and click New GitHub App.
* Set a GitHub App name. It has to be unique across Github, for example `<your organization> Moodle Housekeeping`.
* Set the Homepage URL to the URL of your `moodle-housekeeping` repository.
* In the Webhook section, uncheck Active.
* In the Permissions section, set these repository permissions and leave all others at No access:

| Repository permission | Access | Needed for |
|-----------------------|--------|------------|
| Actions | Read-only | The state and the last run of the housekeeper workflow, the environment of the housekeeping repository |
| Administration | Read-only | Github Actions settings, security settings, classic branch protection rules |
| Contents | Read-only | Whether the repository contains the housekeeper workflow file, the release tags of a repository which carries a temporary topic |
| Issues | Read-only | The issue labels |
| Metadata | Read-only | Repository settings, topics, rulesets, directly entered users |
| Webhooks | Read-only | The webhooks of the repository. Only needed if the configuration forbids webhooks |

* Set this organization permission and leave all others at No access:

| Organization permission | Access | Needed for |
|-------------------------|--------|------------|
| Administration | Read-only | The code security configuration of the organization |

* For "Where can this GitHub App be installed?", choose Only on this account.
* Click Create GitHub App.
* On the page of the new Github App, note the Client ID.
* Scroll down to Private keys and click Generate a private key. A `.pem` file is downloaded.
* Go to Install App and install the Github App in your organization for All repositories.

Store the credentials in your `moodle-housekeeping` repository:

* Open the settings of the repository, go to Environments and create a new environment named `housekeeping`.
* For Deployment branches and tags, choose Selected branches and tags and add the branch `main`. This makes sure that only workflow runs on the `main` branch get access to the private key.
* Add an environment variable `HOUSEKEEPING_APP_CLIENT_ID` with the Client ID of the Github App as value.
* Add an environment secret `HOUSEKEEPING_APP_PRIVATE_KEY` with the whole content of the `.pem` file as value.
* Delete the `.pem` file from your computer.

Protect the `main` branch of your `moodle-housekeeping` repository, as everyone who is allowed to change the workflow on the `main` branch is able to use the private key:

* Open the settings of the repository, go to Rules, then Rulesets, and create a new branch ruleset.
* Set the Enforcement status to Active.
* Add the Repository admin role to the Bypass list and do not add anyone else.
* As Target branches, include the default branch.
* Enable the rules Restrict updates, Restrict deletions and Block force pushes.

The workflow checks in its last step that the `main` branch is protected this way and that the environment only accepts this branch. The expected protection is fixed in the workflow and can not be changed in the housekeeping configuration.

Finally, add the caller workflow from the Usage section and start it once manually on the Actions tab of the repository to verify the setup.

### The report

Every check writes its part of the report to the summary of the workflow run, with the deviations grouped by repository. If a check finds deviations or can not be carried out, its step fails and with it the workflow run. The workflow does not create issues or any other notifications on its own, Github notifies about the failed run according to your notification settings.

Please note that the report is as public as the repository which calls the workflow.


Bug and problem reports / Support requests
------------------------------------------

This workflow collection is carefully developed and thoroughly tested, but bugs and problems can always appear.

Please report bugs and problems on GitHub:
https://github.com/moodle-an-hochschulen/moodle-workflows/issues

We will do our best to solve your problems, but please note that due to limited resources we can't always provide per-case support.


Feature proposals
-----------------

Due to limited resources, the functionality of these workflows is primarily implemented for our own local needs and published as-is to the community. We are aware that members of the community will have other needs and would love to see them solved by these workflows.

Please issue feature proposals on GitHub:
https://github.com/moodle-an-hochschulen/moodle-workflows/issues

Please create pull requests on GitHub:
https://github.com/moodle-an-hochschulen/moodle-workflows/pulls

We are always interested to read about your feature proposals or even get a pull request from you, but please accept that we can handle your issues only as feature _proposals_ and not as feature _requests_.


Moodle release support
----------------------

These workflows are maintained to support current and LTS releases of Moodle. The CI matrix configuration is regularly updated to include new PHP versions and Moodle releases. With every Moodle release, the field `housekeeping` in this configuration is updated as well, see the moodle-housekeeper workflow above.


Maintainers
-----------

These workflows are maintained by\
Moodle an Hochschulen e.V.


Copyright
---------

The copyright of these workflows is held by\
Moodle an Hochschulen e.V.

Individual copyrights of individual developers are tracked in Git commits.


Credits
-------

This workflow collection and the Moodle plugin automation as a whole would not have been possible by the groundwork of Moodle HQ.

In addition to that, this collection was highly inspired by previous work and similar collections by [Catalyst IT](https://github.com/catalyst/catalyst-moodle-workflows), [University of Münster](https://github.com/learnweb/moodle-workflows-learnweb) and the [Moodle-Opencast Community](https://github.com/Opencast-Moodle/moodle-workflows-opencast)
