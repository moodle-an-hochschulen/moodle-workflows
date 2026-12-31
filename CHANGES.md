moodle-workflows
================

Changes
-------

### Rolling release

* 2026-12-31 - Move the Pull request content checker from the static checks into a pull request job of its own which runs once after the preflight job, also for pull requests without code changes, and which does not keep the code tests from running if it fails
* 2026-12-31 - Skip expensive CI jobs for non-code-only changes with a bundled change detection action which compares pushes with the last successful run on the branch, which can be disabled with the skip-non-code-changes parameter or configuration variable and which considers the Markdown and text files in the root directory, the Markdown files and templates in the .github directory, the files in the docs directory and the images in the pix directory as non-code files by default, resolves #5
* 2026-12-26 - Add the moodle-housekeeper workflow which lets a Moodle plugin repository check its branches, tags, release information, README.md, UPGRADE.md, CHANGES.md and caller workflows on its default branch and its release branches against the housekeeping configuration and the templates of its organization
* 2026-12-26 - Add the moodle-janitor workflow which checks the settings of all public Moodle plugin repositories of an organization against a housekeeping configuration and reports every deviation
* 2026-11-14 - Add the behat-webserver-workers parameter to serve the Behat site with several PHP web server worker processes, so that the site can make HTTP requests to its own wwwroot during a Behat scenario, resolves #28
* 2026-10-08 - Add a Plugin Codebase Completeness Checker step to the static checks which fails if the plugin lacks version.php, its English language file, its privacy provider or COPYING.txt and which optionally requires the CHANGES.md, README.md and UPGRADE.md files as well, resolves #12
* 2026-10-08 - Add a Language Pack Checker step which warns about language packs other than English, resolves #12
* 2026-10-06 - Allow the phpcs-continue-on-error, mustache-continue-on-error, scss-deprecations and behat-strict parameters to be set organization-wide via configuration variables, resolves #24
* 2026-10-05 - Let all runtime test matrix jobs run to completion even if one of them fails, so that the Behat faildumps of all slices are available, and cancel the remaining verify matrix jobs instead if one of them fails
* 2026-10-05 - Fail the preflight job with a clear error message if the detected Moodle core branch is not configured in matrix.json
* 2026-10-05 - Add Moodle 5.3 to matrix.json
* 2026-10-05 - Use ubuntu-22.04 instead of ubuntu-latest for preflight job for the sake of consistency
* 2026-10-05 - Adopt suggested changes from upstream gha.dist.yml
* 2026-10-05 - Print a warning and upload the Behat faildump if Behat scenarios failed in the first attempt and only passed in the automatic rerun, resolves #23
* 2026-10-04 - Add option to add additional lines to the Moodle config.php for the runtime tests, resolves #22
* 2026-10-04 - Intermediate fix to let the Mustache Lint step run ESLint on the JS in Mustache templates on Moodle 5.1+ again until https://github.com/moodlehq/moodle-plugin-ci/issues/400 is fixed, resolves #21
* 2026-10-03 - Run the PHP web server for Behat in a supervisor loop which restarts it if it crashes and keeps its log, resolves #19
* 2026-10-03 - Add option to let the runtime tests fail if Behat reports pending or undefined steps (enabled by default), resolves #18
* 2026-10-02 - Accept Mustache Lint messages which are inherited from .upstream template files or listed in a .mustachelintbaseline file, resolves #17
* 2026-09-23 - Deduplicate runtime test steps in `run` and `verify` jobs via YAML anchors and aliases
* 2026-09-23 - Update moodle-release workflow to support the new notes parameter of the HQ GHA workflow
* 2026-09-18 - Update moodle-release workflow to use the new Moodle Marketplace API
               ACTION REQUIRED: If you use this workflow in your Moodle plugin repos, have a look at https://github.com/moodle-an-hochschulen/moodle-workflows#moodle-release-workflow for understanding the necessary transition steps
* 2026-09-14 - Add options to tolerate a known number of warnings in the Moodle Code Checker, Moodle PHPDoc Checker and Grunt steps
* 2026-06-12 - Add option to split the Behat run across multiple parallel slices
* 2026-06-09 - Add possibility to pass secrets to the workflow
* 2025-10-24 - Add Moodle core repository branch detection as final fallback to automatic branch detection
* 2025-10-24 - Add option to run a custom script before installing moodle-plugin-ci
* 2025-10-23 - Add option to select the tags to be used for running Behat tests
* 2025-10-21 - Add option to disable SCSS deprecations in Behat tests
* 2025-10-20 - Add option to raise the Behat timeout if the plugin requires it
* 2025-10-20 - Add options to continue on error within the Moodle Codechecker and the Mustache Lint steps
* 2025-10-20 - Add option to select the theme to be used for running Behat tests
* 2025-10-20 - Add options for pull request content validation
* 2025-10-20 - Add option to start additonal service with Docker Compose for runtime tests
* 2025-10-19 - Add option to start Redis for runtime tests
* 2025-10-14 - Initial version
