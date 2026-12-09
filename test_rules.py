import unittest
from analysis import describe
class Recognition(unittest.TestCase):
 def test_heading_beats_incidental_invoice_reference(self):
  a=describe('angebot.txt','Angebot zur Fotobegleitung\nDie Rechnung folgt nach der Hochzeit.')
  self.assertEqual(a['kind'],'Angebot');self.assertEqual(a['proposedName'],'angebot.txt');self.assertEqual(a['typeConfidence'],'hoch')
  b=describe('agb.txt','ALLGEMEINE GESCHÄFTSBEDINGUNGEN\nRechnungen sind binnen 14 Tagen zahlbar.')
  self.assertEqual(b['kind'],'AGB')
 def test_no_type_from_isolated_body_word(self):
  self.assertEqual(describe('notizen.txt','Notizen zum Gespräch\nWir besprechen ein Angebot und eine Rechnung.')['kind'],'Datei')
 def test_dates_and_conflicts_are_explained(self):
  a=describe('scan123.txt','Notenbeleg\nAusstellungsdatum: 13-07-2026')
  self.assertEqual(a['date'],'2026-07-13');self.assertEqual(a['kind'],'Zeugnis')
  conflict=describe('2026-12-01 Rechnung.pdf','Rechnung\nRechnungsdatum: 03.12.2026')
  self.assertEqual(conflict['date'],'2026-12-03');self.assertTrue(any('weicht' in w for w in conflict['warnings']))
  self.assertEqual(conflict['proposedName'],'2026-12-01 Rechnung.pdf')
  self.assertIsNone(describe('scan.txt','Termine: 01.12.2026 oder 02.12.2026')['date'])
if __name__=='__main__':unittest.main()
