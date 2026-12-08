# Replace Fraunces' curled capital J with a plain J built from the font's own U.
# Needs: pip install fonttools brotli skia-pathops
# Usage: python3 scripts/plain-j.py <in.woff2> <out.woff2> 0.5 270   (run on the original Google Fonts files)
import sys
from fontTools.ttLib import TTFont
from fontTools.pens.recordingPen import RecordingPen
from fontTools.pens.transformPen import TransformPen
from fontTools.pens.pointInsidePen import PointInsidePen
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.pens.cu2quPen import Cu2QuPen
from fontTools.pens.boundsPen import BoundsPen
import pathops

src, out, k, hook = sys.argv[1], sys.argv[2], float(sys.argv[3]), float(sys.argv[4])
t = TTFont(src); gs = t.getGlyphSet()
adv = t["hmtx"]["U"][0]
# 1. Mirror U so its thick stem is on the right.
p = pathops.Path(); pen = p.getPen(glyphSet=gs)
gs["U"].draw(TransformPen(pen, (-1, 0, 0, 1, adv, 0)))
p.simplify()
def inside(x, y):
    ip = PointInsidePen(None, (x, y)); p.draw(ip); return ip.getResult()
# stems at y=700
row = [x for x in range(0, adv) if inside(x, 700)]
runs = []; s = row[0]; prev = row[0]
for x in row[1:]:
    if x != prev + 1: runs.append((s, prev)); s = x
    prev = x
runs.append((s, prev))
(thinL, thinR), (stemL, stemR) = runs[0], runs[-1]
# 2. Remove the thin left stem above the hook height.
rect = pathops.Path(); rp = rect.getPen()
rp.moveTo((-100, hook)); rp.lineTo((-100, 2000)); rp.lineTo(((thinR + stemL) // 2, 2000)); rp.lineTo(((thinR + stemL) // 2, hook)); rp.closePath()
j = pathops.op(p, rect, pathops.PathOp.DIFFERENCE)
# 3. Pull the bowl in toward the stem (stem and serifs keep their shape).
rec = RecordingPen(); j.draw(rec)
def fx(pt):
    x, y = pt
    return (x if x >= stemL else stemL - (stemL - x) * k, y)
rec2 = RecordingPen()
for op, args in rec.value:
    getattr(rec2, op)(*[fx(a) for a in args])
bp = BoundsPen(None); rec2.replay(bp); xmin, ymin, xmax, ymax = bp.bounds
lsb_target = 100
tt = TTGlyphPen(None)
rec2.replay(TransformPen(Cu2QuPen(tt, 1.0, reverse_direction=False), (1, 0, 0, 1, lsb_target - xmin, 0)))
g = tt.glyph(); t["glyf"]["J"] = g
g.recalcBounds(t["glyf"])
t["hmtx"]["J"] = (int(round(xmax - xmin + lsb_target + 111)), g.xMin)
t["maxp"].recalc(t); t.save(out)
print("stems", runs, "J bounds", g.xMin, g.yMin, g.xMax, g.yMax, "adv", t["hmtx"]["J"])
