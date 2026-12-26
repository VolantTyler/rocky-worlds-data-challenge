import json
import unittest
from pathlib import Path

DATA = Path(__file__).resolve().parents[1] / "dashboard" / "src" / "data"


class StoriesMatchDataTests(unittest.TestCase):
    """A story quotes numbers, so it must be reread whenever its data changes."""

    @classmethod
    def setUpClass(cls):
        cls.summary = json.loads((DATA / "rockyWorldsSummary.json").read_text(encoding="utf-8"))
        cls.stories = json.loads((DATA / "stories.json").read_text(encoding="utf-8"))

    def test_every_target_story_matches_the_data(self):
        for target in self.summary["targets"]:
            with self.subTest(target=target["id"]):
                basis = self.stories["targets"][target["id"]]["basis"]
                self.assertEqual(basis["combinedPpm"], (target["combinedDepth"] or {}).get("ppm"))
                self.assertEqual(basis["ownPpm"], (target["ownDepth"] or {}).get("ppm"))

    def test_every_eclipse_story_matches_the_data(self):
        for target in self.summary["targets"]:
            for eclipse in target["eclipses"]:
                with self.subTest(target=target["id"], eclipse=eclipse["id"]):
                    basis = self.stories["eclipses"][target["id"]][eclipse["id"]]["basis"]
                    self.assertEqual(basis["version"], eclipse["version"])
                    self.assertEqual(basis["ppm"], eclipse["publishedDepth"]["ppm"])

    def test_eclipse_stories_match_our_own_visit_fits(self):
        report = DATA.parents[2] / "data" / "reports" / "gj3929b_image_fit.json"
        visits = json.loads(report.read_text(encoding="utf-8"))["eachVisit"]
        for visit in visits:
            if visit["method"] != "exponential":
                continue
            with self.subTest(eclipse=visit["id"]):
                basis = self.stories["eclipses"]["gj3929b"][visit["id"]]["basis"]
                self.assertEqual(basis["ownPpm"], visit["depthPpm"])

    def test_every_story_has_all_parts_and_known_sources(self):
        observations = list(self.stories["targets"].values())
        for eclipses in self.stories["eclipses"].values():
            observations.extend(eclipses.values())
        for story in observations:
            with self.subTest(story=story["headline"]):
                for part in ("story", "fits", "helps", "disagrees", "sources"):
                    self.assertTrue(story[part])
        for story in [self.stories["overview"], *observations]:
            self.assertLessEqual(set(story["sources"]), set(self.stories["sources"]))


if __name__ == "__main__":
    unittest.main()
