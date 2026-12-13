import unittest

from core.cleaner import summarize_selection


class CleanerSelectionTests(unittest.TestCase):
    def test_partial_empty_and_unchecked_selections(self):
        files = [{"path": "a", "size": 20}, {"path": "b", "size": 30}]
        data = {"available": True, "file_list": files}
        results = {
            "Partial": dict(data, selected_paths={"b"}),
            "Empty": dict(data, selected_paths=set()),
            "Unchecked": data,
        }
        self.assertEqual(
            summarize_selection(results, {"Partial", "Empty"}),
            ({"Partial": (1, 30), "Empty": (0, 0), "Unchecked": (2, 50)}, 1, 30),
        )

    def test_unavailable_and_managed_categories_are_excluded(self):
        names = ("Recycle Bin", "Browser Cache", "DirectX Shader Cache", "Missing")
        results = {
            name: {"available": name != "Missing", "file_list": [{"path": "a", "size": 20}]}
            for name in names
        }
        self.assertEqual(summarize_selection(results, set(names)), ({}, 0, 0))
