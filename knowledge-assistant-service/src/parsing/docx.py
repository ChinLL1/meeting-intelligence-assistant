"""Read Word .docx transcripts (Teams and Google Meet downloads) into numbered turns.

A .docx file is a zip archive, and the text of the document is one XML file inside it,
word/document.xml. In that XML each <w:p> is a paragraph, <w:t> holds a piece of text,
<w:br/> is a line break inside a paragraph and <w:tab/> a tab.

This module only gets the lines of text out. A line break starts a new line exactly as a
new paragraph does, so the result reads the same whichever one an export uses. The lines
are then parsed like any other text transcript (txt.parse_lines).
"""

import io
import zipfile
from xml.etree import ElementTree
from xml.sax.saxutils import escape

from .txt import parse_lines

# every Word tag carries this namespace: <w:p> is really {namespace}p
W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
# a small zip can unpack to something enormous; refuse before reading it into memory
MAX_XML_BYTES = 50 * 1024 * 1024


def docx_lines(data: bytes) -> list[str]:
    """Return the document's text as lines, in reading order.

    Paragraphs inside tables are included. Raises ValueError for a file that is not a
    .docx (not a zip, no word/document.xml, or broken XML), or one that unpacks too large.
    """
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            info = archive.getinfo("word/document.xml")
            if info.file_size > MAX_XML_BYTES:
                raise ValueError("document is too large to read")
            root = ElementTree.fromstring(archive.read(info))
    except (zipfile.BadZipFile, KeyError, ElementTree.ParseError):
        raise ValueError("not a valid .docx file") from None

    lines = []
    for paragraph in root.iter(W + "p"):
        text = ""
        for node in paragraph.iter():
            if node.tag == W + "t":
                text += node.text or ""
            elif node.tag in (W + "br", W + "cr"):
                text += "\n"
            elif node.tag == W + "tab":
                text += "\t"
        lines.extend(text.split("\n"))
    return lines


def parse_docx(data: bytes) -> list[dict]:
    """Parse the bytes of a .docx transcript into turns {index, speaker, content, start, end}."""
    return parse_lines(docx_lines(data))


def _docx(*paragraphs: str) -> bytes:
    """Build a minimal .docx with one paragraph per string; "\\n" becomes a line break."""
    body = ""
    for paragraph in paragraphs:
        runs = "<w:r><w:br/></w:r>".join(
            f'<w:r><w:t xml:space="preserve">{escape(line)}</w:t></w:r>'
            for line in paragraph.split("\n")
        )
        body += f"<w:p>{runs}</w:p>"
    xml = (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
           f'<w:document xmlns:w="{W[1:-1]}"><w:body>{body}</w:body></w:document>')

    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("word/document.xml", xml)
    return buffer.getvalue()


def self_check() -> None:
    """local test on small .docx files built in memory."""
    # Teams: name, time and speech in one paragraph, separated by line breaks
    teams = _docx(
        "Weekly Sync-20250417_162900-Meeting Transcript",
        "April 17, 2025, 4:29PM",
        "Sydney Smith (She/Her) started transcription",
        "Sarah Hakim   0:59\nAlright, it is time to start.\nSo welcome everyone.",
        "Sydney Smith (She/Her)   1:43\nBudget & timeline <draft> are next.",
        "Sydney Smith (She/Her) stopped transcription",
    )
    assert docx_lines(teams)[3:6] == [
        "Sarah Hakim   0:59", "Alright, it is time to start.", "So welcome everyone."]
    turns = parse_docx(teams)
    assert [(t["speaker"], t["content"], t["start"]) for t in turns] == [
        ("Sarah Hakim", "Alright, it is time to start. So welcome everyone.", 59.0),
        ("Sydney Smith (She/Her)", "Budget & timeline <draft> are next.", 103.0),
    ], turns

    # the same transcript with the header and the speech in separate paragraphs reads the same
    split = _docx("Sarah Hakim   0:59", "Alright, it is time to start.", "So welcome everyone.",
                  "Sydney Smith (She/Her)   1:43", "Budget & timeline <draft> are next.")
    assert [(t["speaker"], t["content"]) for t in parse_docx(split)] == [
        (t["speaker"], t["content"]) for t in turns]

    # Google Meet: one "Name: text" paragraph per turn, under a title block
    meet = _docx("Chain sync (2023-09-05 09:00 GMT-7) - Transcript", "Attendees",
                 "Artur Troian, Tyler Wright", "Transcript", "00:00:00",
                 "Tyler Wright: Welcome everybody.", "Artur Troian: Hi everyone.",
                 "Meeting ended after 00:07:49 👋")
    assert [(t["speaker"], t["content"]) for t in parse_docx(meet)] == [
        ("Tyler Wright", "Welcome everybody."), ("Artur Troian", "Hi everyone.")]

    # text split across several runs (Word does this for bold names) is joined back up
    runs = ('<w:p><w:r><w:rPr><w:b/></w:rPr><w:t xml:space="preserve">Sarah Hakim   </w:t></w:r>'
            "<w:r><w:t>0:59</w:t></w:r><w:r><w:br/><w:t>Hello.</w:t></w:r></w:p>")
    xml = f'<w:document xmlns:w="{W[1:-1]}"><w:body>{runs}</w:body></w:document>'
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("word/document.xml", xml)
    assert docx_lines(buffer.getvalue()) == ["Sarah Hakim   0:59", "Hello."]

    # not a zip, a zip that is not a Word document, and broken XML are all rejected
    not_word = io.BytesIO()
    with zipfile.ZipFile(not_word, "w") as archive:
        archive.writestr("notes.txt", "hello")
    broken = io.BytesIO()
    with zipfile.ZipFile(broken, "w") as archive:
        archive.writestr("word/document.xml", "<w:document>")
    for data in (b"**Meeting transcript**", not_word.getvalue(), broken.getvalue()):
        try:
            docx_lines(data)
        except ValueError as error:
            assert "not a valid .docx" in str(error), error
        else:
            raise AssertionError("an invalid .docx should raise ValueError")

    print("parse_docx passed all checks")


if __name__ == "__main__":
    self_check()
