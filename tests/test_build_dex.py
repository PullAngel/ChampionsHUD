#!/usr/bin/env python3
"""Tests de build_dex.py: la capa de datos propia de Champions. Sin red."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
import build_dex as bd  # noqa: E402


class TestTeambuilder(unittest.TestCase):
    def test_deshace_el_escape_del_literal(self):
        js = r"""// x
exports.BattleTeambuilderTable = JSON.parse('{"a":"Farfetch\'d","b":"di\\"jo"}');"""
        self.assertEqual(bd.parse_teambuilder(js), {"a": "Farfetch'd", "b": 'di"jo'})


class TestItems(unittest.TestCase):
    JS = ('exports.BattleItems = {absolitez:{name:"Absolite Z",spritenum:499,'
          'megaStone:{Absol:"Absol-Mega-Z"},itemUser:["Absol"]},'
          'quickclaw:{onFractionalPriorityPriority:-2,name:"Quick Claw",fling:{basePower:80}},'
          'leftovers:{name:"Leftovers"}};')

    def test_nombre_y_piedra(self):
        it = bd.parse_items(self.JS)
        self.assertEqual(it["absolitez"], {"name": "Absolite Z", "mega": [("Absol", "Absol-Mega-Z")]})
        self.assertEqual(it["quickclaw"]["name"], "Quick Claw")
        self.assertEqual(it["leftovers"], {"name": "Leftovers", "mega": []})


class TestLearnsets(unittest.TestCase):
    def test_la_mega_hereda_y_floette_mega_sale_de_eternal(self):
        ls = {"absol": {"nightslash": "9a"}, "floetteeternal": {"moonblast": "9a"}}
        self.assertEqual(bd.learnset_de("absolmega", {"baseSpecies": "Absol"}, ls), {"nightslash"})
        self.assertEqual(bd.learnset_de("floettemega", {"baseSpecies": "Floette",
                         "requiredItem": "Floettite", "battleOnly": "Floette-Eternal"}, ls), {"moonblast"})

    def test_pp(self):
        # Wish pasó a mostrar 8 PP en el juego: 5 de base.
        self.assertEqual([bd.pp_champions({"pp": p}) for p in (5, 10, 15, 20, 35)], [8, 12, 16, 20, 20])
        self.assertEqual(bd.pp_champions({"pp": 1, "noPPBoosts": True}), 1)


if __name__ == "__main__":
    unittest.main()
