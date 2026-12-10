import unittest
from app import build_lookup

class ToolkitTest(unittest.TestCase):
    def test_lookup_filters_raw_fields_and_keeps_names_and_portraits(self):
        result = build_lookup({'units': {'TFT17_X':'棋子甲'}, 'traits':{'TFT17_Y':'羁绊甲'}, 'items':{'TFT17_Z':'装备甲'}, 'portraits':{'TFT17_X':4}, 'other':{'x':'secret'}})
        self.assertEqual(result['units'], [['TFT17_X','棋子甲',4]])
        self.assertEqual(result['items'], [['TFT17_Z','装备甲']])
        self.assertEqual(result['traits'], [['TFT17_Y','羁绊甲']])
        self.assertNotIn('other',result)
