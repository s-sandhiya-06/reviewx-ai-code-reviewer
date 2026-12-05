import unittest

from app.services.diff_service import extract_changed_lines


class TestExtractChangedLines(unittest.TestCase):

    def test_additions_only(self):
        patch = (
            "@@ -0,0 +1,3 @@\n"
            "+import os\n"
            "+\n"
            "+os.system('ls')\n"
        )
        self.assertEqual(extract_changed_lines(patch), {1, 2, 3})

    def test_deletions_do_not_increment_new_line_numbers(self):
        patch = (
            "@@ -5,4 +5,3 @@\n"
            " def verify(pw):\n"
            "-    old_one = 1\n"
            "-    old_two = 2\n"
            "+    new_one = 1\n"
            "     return new_one\n"
        )
        self.assertEqual(extract_changed_lines(patch), {6})

    def test_deletions_only_returns_empty_set(self):
        patch = (
            "@@ -10,3 +10,1 @@\n"
            " keep_line()\n"
            "-removed_1()\n"
            "-removed_2()\n"
        )
        self.assertEqual(extract_changed_lines(patch), set())

    def test_context_lines_and_no_newline_marker(self):
        patch = (
            r"""@@ -1,4 +1,5 @@
 line_1 = True
 line_2 = True
+added_at_3 = True
 line_4 = True
\ No newline at end of file
+added_at_5 = True"""
        )
        self.assertEqual(extract_changed_lines(patch), {3, 5})

    def test_multiple_hunks(self):
        patch = (
            "--- a/app/service.py\n"
            "+++ b/app/service.py\n"
            "@@ -10,3 +10,4 @@ def first():\n"
            "     a = 1\n"
            "+    b = 2\n"
            "     c = 3\n"
            "+    d = 4\n"
            "@@ -25,2 +26,3 @@ def second():\n"
            "     x = 10\n"
            "-    y = 20\n"
            "+    y = 21\n"
            "+    z = 30\n"
        )
        self.assertEqual(extract_changed_lines(patch), {11, 13, 27, 28})

    def test_empty_missing_and_invalid_patches(self):
        self.assertEqual(extract_changed_lines(""), set())
        self.assertEqual(extract_changed_lines("   \n  "), set())
        self.assertEqual(extract_changed_lines(None), set())
        self.assertEqual(extract_changed_lines("not a valid diff\n+looks like addition"), set())
        self.assertEqual(extract_changed_lines("@@ invalid hunk @@\n+line"), set())


if __name__ == "__main__":
    unittest.main(verbosity=2)
