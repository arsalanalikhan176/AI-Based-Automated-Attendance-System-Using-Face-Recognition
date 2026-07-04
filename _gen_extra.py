"""Append 3 more pages (Gantt, Full-Dress Use Case, ER Diagram) to FYP_Diagrams.drawio."""
import xml.dom.minidom as M

FILE = "FYP_Diagrams.drawio"


def esc(s):
    return (s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
             .replace('"', "&quot;"))


def box(i, v, x, y, w, h, style):
    return (f'<mxCell id="{i}" value="{esc(v)}" style="{style}" vertex="1" parent="1">'
            f'<mxGeometry x="{x}" y="{y}" width="{w}" height="{h}" as="geometry"/></mxCell>')


def raw(i, v, x, y, w, h, style):
    # value passed already-escaped (so embedded <br>/<b> survive as HTML)
    return (f'<mxCell id="{i}" value="{v}" style="{style}" vertex="1" parent="1">'
            f'<mxGeometry x="{x}" y="{y}" width="{w}" height="{h}" as="geometry"/></mxCell>')


def edge(i, s, t, v, style):
    return (f'<mxCell id="{i}" value="{esc(v)}" style="{style}" edge="1" parent="1" '
            f'source="{s}" target="{t}"><mxGeometry relative="1" as="geometry"/></mxCell>')


def page(name, pid, cells):
    return (f'<diagram name="{esc(name)}" id="{pid}">'
            f'<mxGraphModel dx="900" dy="640" grid="1" gridSize="10" guides="1" '
            f'tooltips="1" connect="1" arrows="1" fold="1" page="1" pageScale="1" '
            f'pageWidth="1169" pageHeight="900" math="0" shadow="0"><root>'
            f'<mxCell id="0"/><mxCell id="1" parent="0"/>'
            + "".join(cells) + "</root></mxGraphModel></diagram>")


TITLE = "text;html=1;fontSize=16;fontStyle=1;align=left;"
pages = []

# =====================================================================
# 11. GANTT CHART (Effort Estimation)
# =====================================================================
c = [box("t", "Fig 1.4 — Project Schedule / Effort Estimation (Gantt Chart)", 40, 20, 900, 30, TITLE)]
leftX, leftW = 40, 220
wx0, ww, wh = 260, 64, 30
hdrY, rowY0, rowH = 70, 100, 36
WEEKS = 12
# header
c.append(box("gh", "Task / Week", leftX, hdrY, leftW, wh, "rounded=0;html=1;fillColor=#6c8ebf;fontColor=#ffffff;fontStyle=1;"))
for w in range(1, WEEKS + 1):
    c.append(box(f"w{w}", f"W{w}", wx0 + (w - 1) * ww, hdrY, ww, wh,
                 "rounded=0;html=1;fillColor=#dae8fc;strokeColor=#6c8ebf;fontSize=10;"))
tasks = [
    ("Requirement Analysis", 1, 2, "#d5e8d4", "#82b366"),
    ("System Design &amp; Diagrams", 2, 3, "#d5e8d4", "#82b366"),
    ("Database &amp; Auth Setup", 3, 5, "#dae8fc", "#6c8ebf"),
    ("Face Recognition Module", 4, 7, "#dae8fc", "#6c8ebf"),
    ("Admin &amp; Student Portals", 6, 9, "#ffe6cc", "#d79b00"),
    ("Gate Kiosk &amp; Face Enrollment", 8, 10, "#ffe6cc", "#d79b00"),
    ("Testing &amp; Tuning", 10, 11, "#f8cecc", "#b85450"),
    ("Deployment &amp; Documentation", 11, 12, "#e1d5e7", "#9673a6"),
]
for idx, (name, s, e, fill, stroke) in enumerate(tasks):
    ry = rowY0 + idx * rowH
    c.append(box(f"tl{idx}", name, leftX, ry, leftW, rowH,
                 "rounded=0;html=1;fillColor=#f5f5f5;align=left;spacingLeft=8;fontSize=11;"))
    # row backdrop across all weeks
    c.append(box(f"rb{idx}", "", wx0, ry, WEEKS * ww, rowH,
                 "rounded=0;html=1;fillColor=none;strokeColor=#e0e0e0;"))
    bx = wx0 + (s - 1) * ww
    bw = (e - s + 1) * ww
    c.append(box(f"bar{idx}", f"W{s}-W{e}", bx, ry + 7, bw, rowH - 14,
                 f"rounded=1;html=1;fillColor={fill};strokeColor={stroke};fontSize=10;"))
c.append(box("gnote", "Note: weeks are indicative; bars show each phase's planned duration. "
             "Replace with your team's actual dates for the thesis.",
             leftX, rowY0 + len(tasks) * rowH + 16, 980, 30,
             "text;html=1;fontSize=11;fontColor=#666666;align=left;"))
pages.append(page("11. Gantt Chart", "gantt", c))

# =====================================================================
# 12. FULL-DRESS USE CASE (table)
# =====================================================================
c = [box("t", "Table 4.1 — Full-Dress Use Case: Mark Attendance", 40, 20, 900, 30, TITLE)]
lx, lw, rx, rw = 40, 220, 260, 820
y = 70
LH = "rounded=0;html=1;fillColor=#6c8ebf;fontColor=#ffffff;fontStyle=1;align=left;spacingLeft=8;verticalAlign=top;whiteSpace=wrap;"
RV = "rounded=0;html=1;fillColor=#ffffff;strokeColor=#6c8ebf;align=left;spacingLeft=8;verticalAlign=top;whiteSpace=wrap;"
rows = [
    ("Use Case", "UC-01: Mark Attendance", 30),
    ("Scope", "Face Recognition Attendance System", 30),
    ("Level", "User goal", 30),
    ("Primary Actor", "Camera / Recognition subsystem (acting on behalf of the Student)", 30),
    ("Stakeholders &amp; Interests",
     "&lt;b&gt;Student&lt;/b&gt; – wants an accurate, fair 'present' record.&lt;br&gt;"
     "&lt;b&gt;Admin/Teacher&lt;/b&gt; – wants reliable, tamper-resistant attendance and reports.&lt;br&gt;"
     "&lt;b&gt;Institution&lt;/b&gt; – needs an auditable attendance record.", 80),
    ("Preconditions",
     "Student account exists and a face is enrolled; the model is trained; the camera is online; "
     "the kiosk page is authorized via its token.", 50),
    ("Success Guarantee (Postconditions)",
     "Exactly one attendance row exists for the student for the day, with the correct On-time/Late "
     "status; an on-screen confirmation is shown.", 50),
    ("Main Success Scenario",
     "1. Student faces the camera at the gate/kiosk.&lt;br&gt;"
     "2. System captures a frame and detects a face.&lt;br&gt;"
     "3. System normalizes the face (equalize + resize) and predicts identity with LBPH.&lt;br&gt;"
     "4. Match distance is within the threshold; identity resolves to a student.&lt;br&gt;"
     "5. System verifies the student is not already marked today.&lt;br&gt;"
     "6. System computes status (On-time/Late) from the school-timing cutoff and saves the record.&lt;br&gt;"
     "7. System shows a confirmation with the student's name and time.", 150),
    ("Extensions (Alternate Flows)",
     "2a. No face detected → keep scanning.&lt;br&gt;"
     "4a. Distance ≥ threshold → label 'Unknown'; no record created.&lt;br&gt;"
     "5a. Already marked today → skip (no duplicate).&lt;br&gt;"
     "6a. Admin later applies a Manual Correction (with a required reason).&lt;br&gt;"
     "*a. Camera offline → kiosk shows a notice; edge client retries.", 120),
    ("Special Requirements",
     "Near real-time recognition per frame; kiosk served over HTTPS/token; consistent face "
     "normalization on both training and prediction.", 50),
    ("Technology &amp; Data Variations",
     "Camera: USB index or RTSP/IP-camera URL. Database: SQLite (default) or MySQL.", 40),
    ("Frequency of Occurrence", "High — once per student per day.", 30),
]
for i, (lbl, val, h) in enumerate(rows):
    c.append(raw(f"lc{i}", lbl, lx, y, lw, h, LH))
    c.append(raw(f"rc{i}", val, rx, y, rw, h, RV))
    y += h
pages.append(page("12. Full-Dress Use Case", "fulldress", c))

# =====================================================================
# 13. ER DIAGRAM (database)
# =====================================================================
c = [box("t", "ER Diagram — Database Schema", 40, 20, 700, 30, TITLE)]
ENT = "rounded=0;whiteSpace=wrap;html=1;fillColor=#e1d5e7;strokeColor=#9673a6;align=left;verticalAlign=top;spacingLeft=6;"

users = ("&lt;b&gt;USERS&lt;/b&gt;&lt;hr size=\"1\"&gt;"
         "&lt;u&gt;username : VARCHAR&lt;/u&gt;  (PK)&lt;br&gt;"
         "password : VARCHAR&lt;br&gt;role : VARCHAR&lt;br&gt;name : VARCHAR&lt;br&gt;"
         "email : VARCHAR&lt;br&gt;phone : VARCHAR&lt;br&gt;must_change : INT")
c.append(raw("eU", users, 120, 110, 260, 200, ENT))

att = ("&lt;b&gt;ATTENDANCE&lt;/b&gt;&lt;hr size=\"1\"&gt;"
       "&lt;u&gt;id : INT&lt;/u&gt;  (PK, auto)&lt;br&gt;"
       "name : VARCHAR  (FK → USERS.name)&lt;br&gt;"
       "date : VARCHAR(10)&lt;br&gt;time : VARCHAR(8)&lt;br&gt;"
       "status : VARCHAR  (On-time/Late)&lt;br&gt;note : VARCHAR&lt;br&gt;source : VARCHAR")
c.append(raw("eA", att, 660, 110, 290, 200, ENT))

c.append(edge("rel", "eU", "eA", "records   1 : N",
              "edgeStyle=entityRelationEdgeStyle;html=1;rounded=0;"
              "startArrow=ERone;startFill=0;endArrow=ERmany;endFill=0;"))
c.append(box("ernote",
             "Logical relationship: one USER (student) has many ATTENDANCE rows, linked by the "
             "student's name. The app enforces one row per (name, date) via a UNIQUE constraint. "
             "Tables are auto-created by SQLAlchemy on SQLite or MySQL.",
             120, 360, 830, 60, "text;html=1;fontSize=11;fontColor=#666666;align=left;whiteSpace=wrap;"))
pages.append(page("13. ER Diagram", "erd", c))

# ---- insert before </mxfile> ----
with open(FILE, "r", encoding="utf-8") as f:
    content = f.read()
content = content.replace("</mxfile>", "".join(pages) + "</mxfile>")
with open(FILE, "w", encoding="utf-8") as f:
    f.write(content)

M.parseString(content)
doc = M.parseString(content)
print("Pages now:", len(doc.getElementsByTagName("diagram")))
for p in doc.getElementsByTagName("diagram"):
    print(" -", p.getAttribute("name"))
