from __future__ import annotations

import subprocess
import tempfile
import unittest
from pathlib import Path

from knowledge_base.store import (
    check_database,
    check_repository_freshness,
    commit_detail,
    connect,
    feature_detail,
    feature_rows,
    repository_manifest_hash,
    search,
    sync_repository,
    tracked_files,
    write_catalog_review,
)

REPOSITORY = Path(__file__).resolve().parents[2]
CATALOG = REPOSITORY / "knowledge_base/catalog/features.json"


class KnowledgeStoreTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.temporary_directory = tempfile.TemporaryDirectory()
        root = Path(cls.temporary_directory.name)
        cls.database = root / "knowledge.db"
        cls.report = root / "CURRENT_STATUS.md"
        cls.first_sync = sync_repository(REPOSITORY, cls.database, CATALOG, cls.report)
        cls.second_sync = sync_repository(REPOSITORY, cls.database, CATALOG, cls.report)

    @classmethod
    def tearDownClass(cls) -> None:
        cls.temporary_directory.cleanup()

    def test_catalog_has_completed_and_remaining_work(self) -> None:
        status = self.first_sync["feature_status"]
        self.assertGreater(status.get("done", 0), 0)
        self.assertGreater(status.get("partial", 0), 0)
        self.assertGreater(status.get("deferred", 0), 0)

    def test_second_sync_does_not_reindex_unchanged_sources(self) -> None:
        stats = self.second_sync["sync"]["stats"]
        self.assertEqual(stats["sources"].get("added", 0), 0)
        self.assertEqual(stats["sources"].get("changed", 0), 0)
        self.assertEqual(stats["features"].get("added", 0), 0)
        self.assertEqual(stats["features"].get("changed", 0), 0)

    def test_feature_resolves_version_tests_and_evidence(self) -> None:
        with connect(self.database, readonly=True) as connection:
            feature = feature_detail(connection, "AUTH-SCOPE-LIFECYCLE")
        self.assertIsNotNone(feature)
        assert feature is not None
        self.assertEqual(
            feature["completion_commit"],
            "7262db6341d18de686661b2a093c28f45189e100",
        )
        relation_types = {item["edge_type"] for item in feature["relations"]}
        self.assertIn("implemented_in", relation_types)
        self.assertIn("verified_by", relation_types)
        self.assertIn("accepted_by", relation_types)

    def test_partial_features_are_filterable(self) -> None:
        with connect(self.database, readonly=True) as connection:
            partial = feature_rows(connection, status="partial")
        self.assertTrue(partial)
        self.assertTrue(all(item["status"] == "partial" for item in partial))
        self.assertIn("REAL-WECHAT-REVIEW", {item["feature_id"] for item in partial})

    def test_completed_utilities_is_filterable(self) -> None:
        with connect(self.database, readonly=True) as connection:
            completed = feature_rows(connection, status="done")
        self.assertIn("UTILITIES", {item["feature_id"] for item in completed})

    def test_chinese_full_text_search_returns_login_knowledge(self) -> None:
        with connect(self.database, readonly=True) as connection:
            results = search(connection, "微信登录", limit=20)
        self.assertTrue(results)
        self.assertTrue(any("微信" in item["title"] or "微信" in item["snippet"] for item in results))

    def test_core_graph_relations_exist(self) -> None:
        with connect(self.database, readonly=True) as connection:
            counts = {
                relation: connection.execute(
                    "SELECT count(*) FROM graph_edges "
                    "WHERE edge_type=? AND deleted_at IS NULL",
                    (relation,),
                ).fetchone()[0]
                for relation in ("implemented_in", "tested_by", "calls_api", "changes")
            }
        for relation, count in counts.items():
            self.assertGreater(count, 0, relation)

    def test_commit_paths_preserve_utf8_names(self) -> None:
        with connect(self.database, readonly=True) as connection:
            commit = commit_detail(connection, "7262db6")
        self.assertIsNotNone(commit)
        assert commit is not None
        paths = {item["path"] for item in commit["files"]}
        self.assertIn("05-后端接口设计.md", paths)
        self.assertFalse(any(path.startswith('"') for path in paths))

    def test_database_integrity_check_passes(self) -> None:
        with connect(self.database, readonly=True) as connection:
            result = check_database(connection)
        self.assertTrue(result["ok"], result["failures"])


class RepositoryFreshnessTest(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.repository = Path(self.temporary_directory.name)
        subprocess.run(["git", "init", "-q"], cwd=self.repository, check=True)
        subprocess.run(
            ["git", "config", "user.email", "knowledge-test@example.invalid"],
            cwd=self.repository,
            check=True,
        )
        subprocess.run(
            ["git", "config", "user.name", "Knowledge Test"],
            cwd=self.repository,
            check=True,
        )
        self.catalog = self.repository / "knowledge_base/catalog/features.json"
        self.quality_baseline = (
            self.repository / "knowledge_base/catalog/quality-baseline.json"
        )
        self.review = self.repository / "knowledge_base/catalog/review.json"
        self.report = self.repository / "knowledge_base/reports/CURRENT_STATUS.md"
        self.source = self.repository / "frontend/src/example.ts"
        self.catalog.parent.mkdir(parents=True)
        self.report.parent.mkdir(parents=True)
        self.source.parent.mkdir(parents=True)
        self.catalog.write_text('{"features": []}\n', encoding="utf-8")
        self.quality_baseline.write_text(
            '{"missing_completion_commit": [], "missing_evidence": [], '
            '"missing_tests": []}\n',
            encoding="utf-8",
        )
        self.review.write_text(
            '{"version": 1, "reviewed_at": null, "reason": null, '
            '"impacted_paths": []}\n',
            encoding="utf-8",
        )
        self.report.write_text("placeholder\n", encoding="utf-8")
        self.source.write_text("export const value = 1\n", encoding="utf-8")
        subprocess.run(["git", "add", "."], cwd=self.repository, check=True)
        subprocess.run(
            ["git", "commit", "-qm", "test: initial fixture"],
            cwd=self.repository,
            check=True,
        )

    def tearDown(self) -> None:
        self.temporary_directory.cleanup()

    def write_fresh_report(self) -> None:
        manifest = repository_manifest_hash(self.repository, self.catalog)
        self.report.write_text(
            f"# Status\n\n- 清单哈希：`{manifest}`\n",
            encoding="utf-8",
        )

    def test_source_change_makes_committed_report_stale(self) -> None:
        self.write_fresh_report()
        self.assertTrue(
            check_repository_freshness(
                self.repository,
                self.catalog,
                self.report,
                base_ref="HEAD",
            )["ok"]
        )

        self.source.write_text("export const value = 2\n", encoding="utf-8")

        result = check_repository_freshness(
            self.repository,
            self.catalog,
            self.report,
            base_ref="HEAD",
        )
        self.assertFalse(result["ok"])
        self.assertIn("status report manifest is stale", result["failures"])

    def test_product_change_requires_catalog_review_even_after_report_refresh(
        self,
    ) -> None:
        self.source.write_text("export const value = 2\n", encoding="utf-8")
        self.write_fresh_report()

        result = check_repository_freshness(
            self.repository,
            self.catalog,
            self.report,
            base_ref="HEAD",
        )

        self.assertFalse(result["ok"])
        self.assertIn("product changes are missing catalog review", result["failures"])
        self.assertEqual(
            result["catalog_review"]["impacted_paths"], ["frontend/src/example.ts"]
        )

    def test_generated_report_is_not_part_of_manifest(self) -> None:
        self.write_fresh_report()
        first = repository_manifest_hash(self.repository, self.catalog)
        self.report.write_text("regenerated report\n", encoding="utf-8")
        second = repository_manifest_hash(self.repository, self.catalog)
        self.assertEqual(first, second)

    def test_staged_manifest_ignores_concurrent_unstaged_content(self) -> None:
        self.source.write_text("export const value = 2\n", encoding="utf-8")
        subprocess.run(
            ["git", "add", "frontend/src/example.ts"],
            cwd=self.repository,
            check=True,
        )
        staged_tree = subprocess.run(
            ["git", "write-tree"],
            cwd=self.repository,
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()
        staged_manifest = repository_manifest_hash(
            self.repository,
            self.catalog,
            treeish=staged_tree,
        )
        self.source.write_text("export const value = 3\n", encoding="utf-8")

        self.assertEqual(
            staged_manifest,
            repository_manifest_hash(
                self.repository,
                self.catalog,
                treeish=staged_tree,
            ),
        )
        self.assertNotEqual(
            staged_manifest,
            repository_manifest_hash(self.repository, self.catalog),
        )

    def test_staged_manifest_skips_undecodable_text_file(self) -> None:
        invalid = self.repository / "invalid.md"
        invalid.write_bytes(b"\x81")
        subprocess.run(["git", "add", "invalid.md"], cwd=self.repository, check=True)
        staged_tree = subprocess.run(
            ["git", "write-tree"],
            cwd=self.repository,
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()

        manifest = repository_manifest_hash(
            self.repository,
            self.catalog,
            treeish=staged_tree,
        )

        self.assertRegex(manifest, r"^[0-9a-f]{64}$")

    def test_explicit_review_allows_product_change_without_catalog_edit(self) -> None:
        self.source.write_text("export const value = 2\n", encoding="utf-8")
        write_catalog_review(
            self.repository,
            self.review,
            "Only internal refactoring; feature status and paths are unchanged.",
            base_ref="HEAD",
        )
        self.write_fresh_report()

        result = check_repository_freshness(
            self.repository,
            self.catalog,
            self.report,
            base_ref="HEAD",
        )

        self.assertTrue(result["ok"], result["failures"])
        self.assertTrue(result["catalog_review"]["explicit_review_matches"])

    def test_new_done_feature_without_traceability_fails_quality_gate(self) -> None:
        self.catalog.write_text(
            '{"features": [{"id": "NEW", "title": "New", "area": "Test", '
            '"status": "done", "summary": "New feature"}]}\n',
            encoding="utf-8",
        )
        self.write_fresh_report()

        result = check_repository_freshness(
            self.repository,
            self.catalog,
            self.report,
            base_ref="HEAD",
        )

        self.assertFalse(result["ok"])
        self.assertIn("catalog traceability quality regressed", result["failures"])
        self.assertEqual(
            result["catalog_quality"]["regressions"]["missing_completion_commit"],
            ["NEW"],
        )

    def test_quality_baseline_cannot_expand_to_hide_new_gap(self) -> None:
        self.catalog.write_text(
            '{"features": [{"id": "NEW", "title": "New", "area": "Test", '
            '"status": "done", "summary": "New feature"}]}\n',
            encoding="utf-8",
        )
        self.quality_baseline.write_text(
            '{"missing_completion_commit": ["NEW"], "missing_evidence": ["NEW"], '
            '"missing_tests": ["NEW"]}\n',
            encoding="utf-8",
        )
        self.write_fresh_report()

        result = check_repository_freshness(
            self.repository,
            self.catalog,
            self.report,
            base_ref="HEAD",
        )

        self.assertFalse(result["ok"])
        self.assertEqual(
            result["catalog_quality"]["baseline_expansions"][
                "missing_completion_commit"
            ],
            ["NEW"],
        )


class TrackedFilesTest(unittest.TestCase):
    def test_worktree_sources_include_staged_and_skip_untracked_or_deleted_paths(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as directory:
            repository = Path(directory)
            subprocess.run(["git", "init", "-q"], cwd=repository, check=True)
            deleted = repository / "deleted.md"
            staged = repository / "staged.md"
            untracked = repository / "untracked.md"
            ignored = repository / "ignored.md"
            deleted.write_text("deleted", encoding="utf-8")
            staged.write_text("staged", encoding="utf-8")
            untracked.write_text("untracked", encoding="utf-8")
            ignored.write_text("ignored", encoding="utf-8")
            (repository / ".gitignore").write_text("ignored.md\n", encoding="utf-8")
            subprocess.run(
                ["git", "add", "deleted.md", "staged.md", ".gitignore"],
                cwd=repository,
                check=True,
            )
            deleted.unlink()

            self.assertEqual(tracked_files(repository), ["staged.md"])


if __name__ == "__main__":
    unittest.main()
