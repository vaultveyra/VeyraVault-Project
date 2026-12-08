#!/usr/bin/env python3
"""Unit tests for safe insertion after the disposable Engine Gradle plugins block."""

import sys
import unittest
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))

from prepare_security_fixture_workspace import insert_guard_after_plugins_block  # noqa: E402


GUARD = """def securityFixtureHostStorePassword = rootProject.findProperty("securityFixtureHostStorePassword")
if (!(securityFixtureHostStorePassword instanceof String) || securityFixtureHostStorePassword.trim().isEmpty()) {
    throw new GradleException("Missing ephemeral securityFixtureHostStorePassword")
}
"""

PLUGIN_BLOCK = """plugins {
    alias(libs.plugins.android.application)
    alias(libs.plugins.jetbrains.kotlin.android)
}"""

VALID_BUILD_FILE = PLUGIN_BLOCK + """

android {
    namespace 'top.niunaijun.blackboxa'
}
"""


class PluginsBlockInsertionTest(unittest.TestCase):
    def test_guard_is_inserted_after_plugins_and_before_android(self):
        updated = insert_guard_after_plugins_block(VALID_BUILD_FILE, GUARD)
        guard_index = updated.index("def securityFixtureHostStorePassword =")
        android_index = updated.index("android {")
        self.assertLess(updated.index("plugins {"), guard_index)
        self.assertLess(guard_index, android_index)
        self.assertTrue(updated.startswith(PLUGIN_BLOCK + "\n\n"))
        self.assertEqual(updated.count("def securityFixtureHostStorePassword ="), 1)

    def test_original_plugins_block_is_preserved_byte_for_byte(self):
        updated = insert_guard_after_plugins_block(VALID_BUILD_FILE, GUARD)
        self.assertTrue(updated.startswith(PLUGIN_BLOCK))
        self.assertEqual(
            updated[:len(PLUGIN_BLOCK)],
            PLUGIN_BLOCK,
        )

    def test_braces_inside_comments_and_quoted_values_do_not_end_block(self):
        source = """plugins {
    id("fixture.plugin") // a comment containing }
    id("fixture.other") /* block comment containing } */
    id("fixture.literal")
}
    
android {
    namespace 'synthetic.fixture'
}
"""
        updated = insert_guard_after_plugins_block(source, GUARD)
        self.assertLess(
            updated.index("def securityFixtureHostStorePassword ="),
            updated.index("android {"),
        )
        self.assertIn('id("fixture.other") /* block comment containing } */', updated)

    def test_missing_leading_plugins_block_fails_closed(self):
        with self.assertRaises(RuntimeError):
            insert_guard_after_plugins_block("// plugins {} is only a comment\nandroid {\n}", GUARD)

    def test_unmatched_plugins_brace_fails_closed(self):
        with self.assertRaises(RuntimeError):
            insert_guard_after_plugins_block('plugins {\n    id("fixture")\n\nandroid {\n}', GUARD)

    def test_non_plugins_statement_between_plugins_and_android_fails_closed(self):
        source = PLUGIN_BLOCK + '\napply plugin: "unexpected"\n\nandroid {\n}\n'
        with self.assertRaises(RuntimeError):
            insert_guard_after_plugins_block(source, GUARD)

    def test_duplicate_guard_insertion_fails_closed(self):
        updated = insert_guard_after_plugins_block(VALID_BUILD_FILE, GUARD)
        with self.assertRaises(RuntimeError):
            insert_guard_after_plugins_block(updated, GUARD)


if __name__ == "__main__":
    unittest.main(verbosity=2)
