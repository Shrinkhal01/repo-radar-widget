"""
Tests for radar.py.  Run:  python3 -m unittest -v test_radar.py

They build small throwaway git repos in a temp folder (one per case)
and use a fake GitHub answer, so no internet and no real repos are touched.
"""

import datetime
import json
import os
import subprocess
import tempfile
import unittest
from unittest import mock

import radar

GIT_ENV = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t",
               GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t")


def git(*args, cwd):
    subprocess.run(["git", *args], cwd=cwd, env=GIT_ENV, check=True, capture_output=True)


def new_repo(folder, name):
    path = os.path.join(folder, name)
    os.makedirs(path)
    git("init", "-q", "-b", "main", cwd=path)
    with open(os.path.join(path, "readme.md"), "w") as f:
        f.write("hi\n")
    git("add", ".", cwd=path)
    git("commit", "-qm", "first", cwd=path)
    return path


def add_remote(path, remotes, name):
    bare = os.path.join(remotes, name + ".git")
    git("init", "-q", "--bare", "-b", "main", bare, cwd=remotes)
    git("remote", "add", "origin", bare, cwd=path)
    git("push", "-q", "-u", "origin", "main", cwd=path)
    return bare


class LocalRepoTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        base = cls.tmp.name
        cls.root = os.path.join(base, "Shrinkhal-Github")
        remotes = os.path.join(base, "remotes")
        os.makedirs(cls.root)
        os.makedirs(remotes)

        clean = new_repo(cls.root, "clean-repo")
        add_remote(clean, remotes, "clean-repo")

        dirty = new_repo(cls.root, "dirty-repo")
        add_remote(dirty, remotes, "dirty-repo")
        with open(os.path.join(dirty, "readme.md"), "a") as f:
            f.write("edit\n")
        with open(os.path.join(dirty, "new file.py"), "w") as f:
            f.write("x\n")

        ahead = new_repo(cls.root, "ahead-repo")
        add_remote(ahead, remotes, "ahead-repo")
        with open(os.path.join(ahead, "readme.md"), "a") as f:
            f.write("more\n")
        git("commit", "-qam", "second", cwd=ahead)

        behind = new_repo(cls.root, "behind-repo")
        bare = add_remote(behind, remotes, "behind-repo")
        other = os.path.join(base, "other-clone")
        git("clone", "-q", "-b", "main", bare, other, cwd=base)
        with open(os.path.join(other, "readme.md"), "a") as f:
            f.write("from github\n")
        git("commit", "-qam", "remote change", cwd=other)
        git("push", "-q", "origin", "main", cwd=other)
        git("fetch", "-q", cwd=behind)

        new_repo(cls.root, "local-repo")                      # no remote at all
        os.makedirs(os.path.join(cls.root, "Projects"))
        new_repo(os.path.join(cls.root, "Projects"), "nested-repo")   # 2 levels deep
        os.makedirs(os.path.join(cls.root, "just-a-folder"))           # not a repo

        cls.report = radar.build_report(cls.root, use_github=False)
        cls.by_name = {r["name"]: r for r in cls.report["repos"]}

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_finds_all_repos_including_nested(self):
        self.assertEqual(sorted(self.by_name), sorted(
            ["clean-repo", "dirty-repo", "ahead-repo", "behind-repo", "local-repo", "nested-repo"]))

    def test_states(self):
        self.assertEqual(self.by_name["clean-repo"]["state"], "clean")
        self.assertEqual(self.by_name["dirty-repo"]["state"], "changed")
        self.assertEqual(self.by_name["ahead-repo"]["state"], "unpushed")
        self.assertEqual(self.by_name["behind-repo"]["state"], "behind")
        self.assertEqual(self.by_name["local-repo"]["state"], "local")

    def test_relative_path_for_nested(self):
        self.assertEqual(self.by_name["nested-repo"]["rel"], os.path.join("Projects", "nested-repo"))

    def test_counts(self):
        dirty = self.by_name["dirty-repo"]
        self.assertEqual(dirty["changed"], 1)
        self.assertEqual(dirty["untracked"], 1)   # the file with a space in its name
        self.assertEqual(self.by_name["ahead-repo"]["ahead"], 1)
        self.assertEqual(self.by_name["behind-repo"]["behind"], 1)
        self.assertFalse(self.by_name["local-repo"]["has_remote"])

    def test_summary_and_order(self):
        self.assertEqual(self.report["summary"], {"repos": 6, "attention": 5})
        self.assertEqual(self.report["repos"][0]["name"], "ahead-repo")    # most urgent first
        self.assertEqual(self.report["repos"][-1]["name"], "clean-repo")

    def test_github_skipped_cleanly(self):
        self.assertFalse(self.report["github"]["ok"])
        self.assertIsNone(self.by_name["clean-repo"]["stars"])

    def test_json_is_written_whole(self):
        out = os.path.join(self.tmp.name, "out", "radar.json")
        radar.write_json(self.report, out)
        with open(out) as f:
            self.assertEqual(json.load(f)["summary"]["repos"], 6)
        self.assertFalse(os.path.exists(out + ".tmp"))


class SmallFunctionTests(unittest.TestCase):
    def test_github_slug(self):
        self.assertEqual(radar.github_slug("git@github.com:Shrinkhal01/ForgeLens.git"), "Shrinkhal01/ForgeLens")
        self.assertEqual(radar.github_slug("https://github.com/Shrinkhal01/ForgeLens\n"), "Shrinkhal01/ForgeLens")
        self.assertIsNone(radar.github_slug("https://gitlab.com/x/y.git"))

    def test_parse_status(self):
        text = "# branch.head main\n# branch.upstream origin/main\n# branch.ab +2 -1\n" \
               "1 .M N... 100644 100644 100644 a a src/app.py\n? notes.txt\n"
        info = radar.parse_status(text)
        self.assertEqual((info["ahead"], info["behind"], info["changed"], info["untracked"]), (2, 1, 1, 1))

    def test_streak(self):
        today = datetime.date(2026, 12, 16)
        counts = {"2026-12-16": 0, "2026-12-15": 3, "2026-12-14": 1, "2026-12-13": 0, "2026-12-12": 9}
        self.assertEqual(radar.streak_days(counts, today), 2)     # today 0 -> counts from yesterday
        counts["2026-12-16"] = 4
        self.assertEqual(radar.streak_days(counts, today), 3)


class GitHubParseTests(unittest.TestCase):
    def test_parse_fake_answer(self):
        days = []
        for i in range(10):
            day = datetime.date(2026, 12, 16) - datetime.timedelta(days=i)
            days.append({"date": day.isoformat(), "contributionCount": 2 if i < 4 else 1})
        fake = {"data": {"viewer": {
            "login": "Shrinkhal01",
            "followers": {"totalCount": 12},
            "publicRepos": {"totalCount": 30},
            "repositories": {"nodes": [
                {"nameWithOwner": "Shrinkhal01/ForgeLens", "stargazerCount": 5, "forkCount": 1,
                 "issues": {"totalCount": 2}, "pullRequests": {"totalCount": 1},
                 "defaultBranchRef": {"target": {"statusCheckRollup": {"state": "FAILURE"}}}},
                {"nameWithOwner": "Shrinkhal01/notes", "stargazerCount": 0, "forkCount": 0,
                 "issues": {"totalCount": 0}, "pullRequests": {"totalCount": 0},
                 "defaultBranchRef": {"target": {"statusCheckRollup": None}}},
                {"nameWithOwner": "Shrinkhal01/empty", "stargazerCount": 1, "forkCount": 0,
                 "issues": {"totalCount": 0}, "pullRequests": {"totalCount": 0},
                 "defaultBranchRef": None},
            ]},
            "contributionsCollection": {"contributionCalendar": {
                "totalContributions": 400, "weeks": [{"contributionDays": days}]}},
        }}}
        g = radar.parse_github(fake, datetime.date(2026, 12, 16))
        self.assertEqual(g["streak_days"], 10)
        self.assertEqual(g["contributions_7d"], 2 * 4 + 1 * 3)
        self.assertEqual(g["total_stars"], 6)
        self.assertEqual(g["followers"], 12)
        self.assertEqual(g["repos"]["shrinkhal01/forgelens"]["ci"], "fail")
        self.assertIsNone(g["repos"]["shrinkhal01/notes"]["ci"])
        self.assertIsNone(g["repos"]["shrinkhal01/empty"]["ci"])


FAKE_GH = r"""#!/usr/bin/env python3
# Pretends to be `gh api graphql`: profile first, then 2 pages of repos.
import json, sys
args = " ".join(sys.argv)
def repo(name):
    return {"nameWithOwner": "Shrinkhal01/" + name, "stargazerCount": 1, "forkCount": 0,
            "issues": {"totalCount": 0}, "pullRequests": {"totalCount": 0}, "defaultBranchRef": None}
if "contributionsCollection" in args:
    print(json.dumps({"data": {"viewer": {"login": "Shrinkhal01", "followers": {"totalCount": 3},
        "publicRepos": {"totalCount": 3}, "contributionsCollection": {"contributionCalendar":
        {"totalContributions": 5, "weeks": [{"contributionDays": [{"date": "2026-12-16", "contributionCount": 5}]}]}}}}}))
elif "after=page2" in args:
    print(json.dumps({"data": {"viewer": {"repositories": {"pageInfo": {"hasNextPage": False, "endCursor": None},
        "nodes": [repo("c")]}}}}))
else:
    print(json.dumps({"data": {"viewer": {"repositories": {"pageInfo": {"hasNextPage": True, "endCursor": "page2"},
        "nodes": [repo("a"), repo("b")]}}}}))
"""


class FetchGitHubTests(unittest.TestCase):
    def test_pages_are_joined(self):
        with tempfile.TemporaryDirectory() as folder:
            gh = os.path.join(folder, "gh")
            with open(gh, "w") as f:
                f.write(FAKE_GH)
            os.chmod(gh, 0o755)
            data, error = radar.fetch_github(gh)
            self.assertIsNone(error)
            g = radar.parse_github(data, datetime.date(2026, 12, 16))
            self.assertEqual(sorted(g["repos"]), ["shrinkhal01/a", "shrinkhal01/b", "shrinkhal01/c"])
            self.assertEqual(g["total_stars"], 3)
            self.assertEqual(g["streak_days"], 1)

    def test_missing_gh(self):
        data, error = radar.fetch_github(None)
        self.assertIsNone(data)
        self.assertIn("not installed", error)


class GitHubCacheTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.now = datetime.datetime.now().astimezone()

    def tearDown(self):
        self.tmp.cleanup()

    def previous(self, minutes_ago):
        fetched = self.now - datetime.timedelta(minutes=minutes_ago)
        return {"github": {"ok": True, "login": "Shrinkhal01", "fetched_at": fetched.isoformat(), "repos": {}}}

    def test_fresh_stats_are_reused(self):
        with mock.patch.object(radar, "fetch_github") as fetch:
            report = radar.build_report(self.tmp.name, previous=self.previous(5), github_every=30)
            fetch.assert_not_called()
        self.assertTrue(report["github"]["cached"])
        self.assertEqual(report["github"]["login"], "Shrinkhal01")

    def test_old_stats_are_fetched_again(self):
        with mock.patch.object(radar, "fetch_github", return_value=(None, "offline")) as fetch:
            report = radar.build_report(self.tmp.name, previous=self.previous(45), github_every=30)
            fetch.assert_called_once()
        self.assertFalse(report["github"]["ok"])

    def test_zero_means_always_fetch(self):
        with mock.patch.object(radar, "fetch_github", return_value=(None, "offline")) as fetch:
            radar.build_report(self.tmp.name, previous=self.previous(1), github_every=0)
            fetch.assert_called_once()


if __name__ == "__main__":
    unittest.main()
