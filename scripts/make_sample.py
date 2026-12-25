"""Generate the redistributable sample PDF from the original notes."""
import json
from pathlib import Path
from reportlab.pdfgen import canvas
from reportlab.lib.utils import simpleSplit
root = Path(__file__).resolve().parents[1]
canvas_ = canvas.Canvas(str(root / "samples/programming_notes.pdf"), invariant=1)
canvas_.setTitle("CodeForge-AI - Original Programming Notes")
for index, (title, body) in enumerate(json.loads((root / "samples/notes.json").read_text()), 1):
    canvas_.setFont("Helvetica-Bold", 20)
    canvas_.drawString(54, 770, title)
    canvas_.setFont("Helvetica", 12)
    for line_number, line in enumerate(simpleSplit(body, "Helvetica", 12, 490)):
        canvas_.drawString(54, 725-line_number*20, line)
    canvas_.setFont("Helvetica", 9)
    canvas_.drawString(54, 50, f"CodeForge-AI original sample notes | MIT License | Page {index}")
    canvas_.showPage()
canvas_.save()
