"""Creates a tiny fake textbook (PDF) and a screenshot (PNG) to test against."""
from pathlib import Path

import pymupdf

FIX = Path(__file__).parent / "fixtures"
FIX.mkdir(exist_ok=True)

doc = pymupdf.open()
p1 = doc.new_page()
p1.insert_text((72, 72), "3.6.7 Loops", fontsize=14)
p1.insert_text((72, 100), "Do-while, while, and for loops are built from conditional jumps.", fontsize=11)
p2 = doc.new_page()
p2.insert_text((72, 72), "3.6.8 Switch Statements", fontsize=14)
p2.insert_text((72, 100), "A switch statement can be compiled using a jump table.", fontsize=11)
p2.get_pixmap(dpi=200).save(FIX / "ch3_sample.png")  # a "screenshot" with no text layer
doc.save(FIX / "ch3_sample.pdf")
print("fixtures written to", FIX)
