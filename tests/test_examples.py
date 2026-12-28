"""Validate the DOCX created by the emulated ARM agent and ONLYOFFICE 10."""

from pathlib import Path
from unittest import TestCase
from xml.etree import ElementTree
from zipfile import ZipFile


class ExampleTests(TestCase):
    def test_docx_with_two_vector_strokes(self):
        path = Path(__file__).resolve().parents[1] / "examples/wave.docx"
        with ZipFile(path) as docx:
            self.assertIsNone(docx.testzip())
            self.assertFalse(any(f.endswith("vbaProject.bin") for f in docx.namelist()))
            xml = ElementTree.fromstring(docx.read("word/document.xml"))
        self.assertEqual(len(xml.findall(".//{*}drawing")), 1)
        self.assertTrue(xml.find(".//{*}docPr").attrib["name"].startswith("Kopendraw_"))
        paths = xml.findall(".//{*}custGeom/{*}pathLst/{*}path")
        self.assertEqual(len(paths), 2)
        for path in paths:
            self.assertEqual(path.attrib["stroke"], "1")
            self.assertEqual(path.attrib["fill"], "none")
            self.assertTrue(path[0].tag.endswith("}moveTo"))
            self.assertEqual(len(path.findall("{*}lnTo")), 110)
        y = [[int(p.attrib["y"]) for p in path.findall(".//{*}pt")] for path in paths]
        self.assertLess(max(y[0]), min(y[1]))
        self.assertGreater(max(y[0]) - min(y[0]), 800000)
