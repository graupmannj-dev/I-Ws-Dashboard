"""Reproducibility checks for the fixed historical humanitarian example only."""
import csv
from decimal import Decimal
from pathlib import Path
import unittest


class HistoricalUNHCRReferenceTest(unittest.TestCase):
    def test_fixed_reference(self):
        path = (Path(__file__).resolve().parents[1] / "docs" / "research"
                / "unhcr_global_displacement_2019_2024.csv")
        with path.open(encoding="utf-8", newline="") as handle:
            rows = list(csv.DictReader(handle))
        self.assertEqual([row["year"] for row in rows],
                         [str(year) for year in range(2019, 2025)])
        self.assertEqual({row["source_vintage"] for row in rows}, {"2026-11-17"})
        self.assertEqual({row["source_url"] for row in rows},
                         {"https://www.unhcr.org/figures-at-a-glance"})
        values = [Decimal(row["displaced_people_millions"]) for row in rows]
        self.assertEqual(values, list(map(Decimal, (
            "78.38", "81.49", "88.23", "107.22", "116.36", "123.25"))))
        self.assertEqual([b-a for a, b in zip(values, values[1:])],
                         list(map(Decimal, ("3.11", "6.74", "18.99", "9.14", "6.89"))))
        self.assertEqual(values[-1]-values[0], Decimal("44.87"))
        pct = (100*(values[-1]/values[0]-1)).quantize(Decimal("0.01"))
        self.assertEqual(pct, Decimal("57.25"))
        self.assertEqual(values[-2]-Decimal("117.3"), Decimal("-0.94"))


if __name__ == "__main__":
    unittest.main()
