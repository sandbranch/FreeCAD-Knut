"""Fetch the BTLx 2.3.1 schema (design2machine) and the X3D 3.3 schema it
includes (web3d.org, with its own includes and the W3C xmldsig schema)
into tests/out/ for validation, rewriting their remote locations to the
local copies. Nothing of it is stored in the repository. schema_path()
returns the local BTLx schema, or None when it cannot be fetched."""
import os
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "out", "btlx_schema")
FILES = (
    ("BTLx_2_3_1.xsd", "https://www.design2machine.com/btlx/BTLx_2_3_1.xsd"),
    ("x3d-3.3.xsd", "https://www.web3d.org/specifications/x3d-3.3.xsd"),
    ("x3d-3.3-Web3dExtensionsPublic.xsd",
     "https://www.web3d.org/specifications/x3d-3.3-Web3dExtensionsPublic.xsd"),
    ("x3d-3.3-Web3dExtensionsPrivate.xsd",
     "https://www.web3d.org/specifications/x3d-3.3-Web3dExtensionsPrivate.xsd"),
    ("xmldsig-core-schema.xsd",
     "http://www.w3.org/TR/2002/REC-xmldsig-core-20020212/xmldsig-core-schema.xsd"),
)


def schema_path():
    os.makedirs(OUT, exist_ok=True)
    for name, url in FILES:
        path = os.path.join(OUT, name)
        if os.path.exists(path):
            continue
        try:
            with urllib.request.urlopen(url, timeout=60) as r:
                text = r.read().decode("utf-8")
        except Exception:
            return None
        for other, ourl in FILES:
            text = text.replace(ourl, other)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)
    return os.path.join(OUT, FILES[0][0])


def validate(xml_text):
    """(ok, errors) against the schema; (None, [...]) when it cannot be
    fetched; raises ImportError without lxml."""
    from lxml import etree
    path = schema_path()
    if path is None:
        return None, ["schema not available"]
    schema = etree.XMLSchema(etree.parse(path))
    doc = etree.fromstring(xml_text.encode("utf-8"))
    ok = schema.validate(doc)
    return ok, [str(e) for e in schema.error_log]
